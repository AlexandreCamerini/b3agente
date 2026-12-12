---
quick_id: 261211-psj
status: complete
type: quick
branch: claude/motor-decisao-ordens
build_alvo: F10-20261211-06
files_modified:
  - server/app/frescor.py                         # novo
  - server/app/brapi.py
  - server/app/yahoo.py
  - server/app/candle_provider.py
  - server/app/agent.py
  - server/app/pending_orders.py
  - server/app/skill_ref.py
  - server/app/main.py
  - server/tests/relogio_pregao.py
  - server/tests/test_frescor.py                  # novo
  - server/tests/test_frescor_getter.py           # novo
  - server/tests/test_frescor_ciclo.py            # novo
  - server/tests/test_frescor_pendentes.py        # novo
  - server/tests/test_vencimento_pos_fechamento.py # novo
  - server/tests/test_health_laco.py              # novo
  - server/tests/test_push_marco_nao_executado.py # guardião: +motivo
  - server/tests/test_execucao_fora_pregao.py     # guardião V1–V4: nota datada
  - server/tests/test_agent_options.py            # guardião: getter de candles
  - server/tests/test_opcoes_lastreadas_vencimento.py # guardião: getter de candles
  - docs/adr/005-fechamento-por-expiracao.md      # adendo datado no FIM
  - web/src/persistence.js
  - web/tests/test_execucao_fora_pregao.mjs       # guardião C6/C7: nota datada
  - web/src/version.js                            # via scripts/bump.sh
must_haves:
  truths:
    - "Uma venda automática de stop/alvo (A1) ou uma ordem pendente (P1) nunca executa com cotação sem carimbo, de pregão anterior ou mais velha que B3_MOTOR_MAX_IDADE_COTACAO_S (default 900 s)."
    - "O marco ou a pendente barrados continuam armados, sem consumir o teto e sem gastar o intervalo do usuário de forma diferente do caso sem cotação. O Diário registra o motivo com a idade e a fonte, e stop/alvo geram push `cotacao_atrasada` 1x/dia pelo funil do 261211-nex."
    - "No dia do vencimento, nenhuma opção (A3/A4) é liquidada antes de pregao.FECHAMENTO (16:55). O intrínseco usa o fechamento diário do ativo-objeto NA DATA DO VENCIMENTO. Sem esse candle, nada é liquidado."
    - "O vencimento não consome o teto maxOpsDia persistido."
    - "/api/health responde HTTP 200 sempre, com ok/build de antes e mais lacoVivo, heartbeatHaS e degradado."
  artifacts:
    - path: server/app/frescor.py
      provides: "avaliar(as_of, agora, max_idade_s) puro + carimbo_epoch + agora_brt + max_idade_s"
    - path: server/tests/test_frescor_getter.py
      provides: "guardião: nenhuma cotação sai de get_quotes_exclusive sem 'frescor'"
  key_links:
    - from: candle_provider.get_quotes_exclusive
      to: frescor.avaliar
      via: "anexa q['frescor'] numa CÓPIA em todo caminho de retorno"
    - from: agent._run_cycle_inner (A1)
      to: agent._marco_nao_executado(motivo='cotacao_atrasada')
      via: "gate depois do modo, antes de lastro/teto"
    - from: agent._avaliar_opcoes
      to: snapshot_getter(underlying)
      via: "fechamento do candle diário com date == expiration"
---

# Motor 0.5: segurança mínima de execução antes do pregão de 14/12

Origem:
- Plano aprovado do Motor: `~/.claude/plans/nifty-skipping-bird-of-659da74a-bb2e-4660-aa0d-5c918b2a5599.md`, §5 item 0.5.
- `DECISIONS.md`, entrada de 2026-12-11: Q2 fixa o limiar de 900 s; Q4 pede a quick antes de segunda.

Só backend, mais o espelho de paridade do vencimento no `deviceStore`.
- Merge e deploy ficam com o Alex.
- Não rodar `publicar-web.sh` nem `entregar.sh`.
- Não editar `.planning/STATE.md`.
- Não usar `gsd-sdk state.*`.

## Objetivo

Fechar três incidentes de produção:

1. **11/12 10:05:47.** O ciclo vendeu 500 RENT3 a 27,16, que era o fechamento de 10/12. A venda saiu antes do primeiro negócio do dia, porque a cotação não tinha carimbo e o portão só olha o relógio.
2. **Vencimento.** O sistema registrou "COMPRA a R$ 0,00" às 10:00 do próprio dia do vencimento. O spot veio do `underlyingPrice` da cadeia de opções, que às 10:00 é o fechamento da véspera.
3. **`/api/health` estático.** O heartbeat do laço existe, mas nenhum monitor o vê.

## Risco nº 1 (ler antes de tudo)

O atraso da brapi gratuita nunca foi medido em pregão (ADR-008, `docs/MEDICAO-Brapi-2026-08-11.md`).
- Se o carimbo `regularMarketTime` da brapi ficar 15 min ou mais atrás do relógio, todo stop fica enfileirado o dia inteiro.
- Com o Yahoo, que tem 15,0 min constantes (ADR-001), isso é certo: a cotação do backup quase sempre passa de 900 s.
- A válvula é a env `B3_MOTOR_MAX_IDADE_COTACAO_S`, lida ao vivo. Não precisa de deploy, só de restart do Railway pela env.
- A medição do pregão de 14/12 sai do Diário e do obslog. Por isso todo bloqueio grava `idadeS`, `asOf` e `fonte`, e toda venda executada grava `asOf` e `idadeCotacaoS` no evento (aditivo).

Ordem das tarefas: se a execução parar no meio, o que já entrou protege o pregão de 14/12.
- Tarefas 1–4: R1 no servidor (A1+P1).
- Tarefa 5: R7 no servidor.
- Tarefa 6: health.
- Tarefa 7: espelho web.
- Tarefa 8: bump.

## Decisões de desenho

D-1, frescor puro em `server/app/frescor.py`.
- O módulo é puro e sem I/O. Importa só `os`, `datetime` e `pregao`.
- `carimbo_epoch(v) -> int|None`:
  - int/float > 0 viram int; bool vira None;
  - string só de dígitos vira int;
  - string ISO é lida por `datetime.fromisoformat(v.replace("Z", "+00:00"))`;
  - ISO sem fuso vira None, fail-closed, porque o fuso é ambíguo;
  - qualquer outra coisa vira None.
- `max_idade_s() -> int` lê `B3_MOTOR_MAX_IDADE_COTACAO_S` ao vivo a cada chamada. Valor ausente, não inteiro ou ≤ 0 vira 900.
- `agora_brt() -> datetime` é o ponto único do relógio do frescor, monkeypatchável. O `candle_provider` chama `frescor.agora_brt()`. Nunca importar `agent` daí, para não criar ciclo de import.
- `avaliar(as_of, agora, max_idade_s=None) -> dict`:
  - devolve `{ok, motivo, idadeS, asOf, maxIdadeS}`;
  - `asOf` é ISO BRT (`2026-12-11T18:00:00-03:00`) ou None;
  - `agora` sem fuso é tratado como BRT;
  - `max_idade_s=None` usa `max_idade_s()`.
- Ordem das regras:
  1. `as_of is None` → `ok False`, `motivo "sem_carimbo"`, `idadeS None`, `asOf None`.
  2. Data BRT do `as_of` ≠ data BRT de `agora`, ou (hora, minuto) do `as_of` < `pregao.ABERTURA` → `ok False`, `"fora_do_pregao_corrente"`.
  3. `agora − as_of > max` → `ok False`, `"cotacao_atrasada"`.
  4. Senão, `ok True` e `motivo None`.
- `idadeS = max(0, int(agora − as_of))`. Um carimbo no futuro (relógio torto) conta como idade 0. Isso fica declarado no docstring, sem motivo novo.

D-2, carimbo retido de forma aditiva.
- Os três mapeadores ganham `"asOf": frescor.carimbo_epoch(...)`. Nenhuma chave existente muda:
  - `brapi._map_quote` usa `r.get("regularMarketTime")`, ISO;
  - `yahoo._map_quote_row` usa `row.get("regularMarketTime")`, epoch;
  - `yahoo._quote_chart` usa `meta.get("regularMarketTime")`, epoch.
- Como o mapeamento acontece antes da gravação no cache, o `asOf` viaja também nas cotações em cache. É o carimbo da cotação, não do fetch.
- Valores das fixtures reais:
  - brapi `2026-12-11T21:00:00.000Z` vira `1797022800`, que é 18:00 BRT;
  - Yahoo chart `1797023149` é 18:05:49 BRT.

D-3, `frescor` em TODA cotação do getter do ciclo.
- Renomear o corpo atual de `get_quotes_exclusive` para `_get_quotes_exclusive_bruto`, com a mesma assinatura e os mesmos três caminhos de retorno: yahoo-only, brapi/cache sem fallback e backup Yahoo.
- O `get_quotes_exclusive` público chama o bruto, lê `agora = frescor.agora_brt()` uma vez e devolve `{t: {**q, "frescor": frescor.avaliar(q.get("asOf"), agora)}}` para cada `q` dict. Valor que não é dict passa intacto.
- A CÓPIA é obrigatória. A cotação cacheada em `brapi._quote_cache` e `yahoo._quote_cache` nunca pode ganhar `frescor`, porque congelaria o veredito do momento do fetch.
- O marcador sem preço também ganha `frescor`, com `sem_carimbo`. É inócuo, porque o ciclo pula `price None` antes.
- Guardião: nenhuma cotação sai sem `"frescor"`.

D-4, contrato de compatibilidade.
- Cotação SEM a chave `frescor`, como os testes antigos que injetam `{price}`, mantém o comportamento atual. O gate é só `isinstance(q.get("frescor"), dict) and q["frescor"].get("ok") is False`.
- Comentário obrigatório no gate, citando que o getter de produção sempre anexa e que o guardião de D-3 trava isso.

D-5, gate A1 em `_run_cycle_inner`.
- `fr_ok = not (isinstance(q.get("frescor"), dict) and q["frescor"].get("ok") is False)`, calculado logo depois de `price`.
- Se `not fr_ok`, o ciclo pula os AJUSTES persistidos derivados do preço: gestão/breakeven, trailing (`store.set_position(stop=…)`) e alvo dinâmico (`store.set_position(alvo=…)`).
  - Justificativa: nenhum marco do usuário muda por cotação de outro pregão. O incidente RENT3 mostra que 27,16 às 10:05 era o fechamento de véspera.
  - `_gatilho_saida` segue sendo calculado, só para saber se o marco foi tocado e avisar.
- Ponto do gate de execução: logo DEPOIS de `if par["mode"] != "executar": … continue` e ANTES do bloco `livre = store.qty_livre(pos)` (lastro) e dos tetos. Lastro e teto fariam afirmações sobre um rompimento medido em dado velho.
- Ação do gate:
  - acrescenta o ticker a `adiados`;
  - `events.extend(_aviso_diario(conn, scope, "avisoCotacaoAtrasada", f"{tipo}:{t}", t, texto))`, com `tipo` igual a `"stop"`/`"alvo"`;
  - em cada evento devolvido, e só com `ag.get("serverEnabled")` (mesmo padrão do nex), põe `ev["naoExecutado"] = _marco_nao_executado(tipo, "cotacao_atrasada", t, price, None, q.get("source"))`;
  - `continue`.
- Não chamar `store.sell`, não `_bump_ops`, não `executed += 1`.
- Diário com dedupe 1x/dia por (ticker, marco) pelo `_aviso_diario`. Sem dedupe seria um warn a cada 5 min a manhã inteira. O push já tem o dedupe próprio do nex, por `ticker|tipo|motivo`.
- Texto PT-BR do warn: a frase do motivo vem SÓ de `frescor.frase(fr, fonte) -> str` (ver D-7; não criar helper de frase em `agent.py`), sem placeholder cru e sem `None` impresso:
  - `sem_carimbo`: "a fonte ({fonte}) não informou o horário da cotação";
  - `fora_do_pregao_corrente`: "a cotação ({fonte}) é de {dd/mm HH:MM}, anterior ao pregão de hoje";
  - `cotacao_atrasada`: "a cotação ({fonte}) tem {N} min, acima do limite de {M} min".
  - Fonte ausente vira "fonte não informada".
  - Frase completa: "{t} com {stop atingido|alvo atingido} (cotação R$ {preco}), mas {frase}. Nenhuma venda simulada foi feita: o {stop|alvo} segue armado e o ciclo tenta de novo com cotação do pregão atual. Este aviso aparece uma vez por dia."
- Diag do ciclo, aditivo: `"cotacaoAtrasada": [t …]` lista TODA posição com `price` não-None e `fr_ok` False, calculada junto de `sem_cotacao`. Os tickers NÃO entram em `semCotacao`, porque isso dispararia `_push_sem_cotacao`, um segundo push, e o resumo diria "não avaliados".
- Resumo da passada:
  - se `cotacaoAtrasada` não estiver vazia, acrescenta " · cotação fora do pregão atual/atrasada: {t (motivo, fonte)}; … — stop/alvo dessas posições não executam até chegar cotação nova; tento de novo no próximo ciclo";
  - a linha vira `kind "warn"`;
  - o ramo `elif not events:` NÃO pode dizer "Nenhum stop/alvo atingido" quando houver `cotacaoAtrasada`;
  - `obslog.log("agent", "cotação atrasada: …", level="warn", …)` com motivo, idade e fonte por ticker.
- Venda executada: o evento `kind:"buy"` ganha `"asOf": fr.get("asOf"), "idadeCotacaoS": fr.get("idadeS")` quando houver `frescor`. É aditivo e serve de medição para o risco nº 1. O `text` fica byte-idêntico.

D-6, scheduler.
- No bloco M4 de `scheduler_loop`, a passada com `r.get("cotacaoAtrasada")` também faz `LAST_USER_RUN[uid] = _ult`: não consome o intervalo, como o caso sem cotação.
- NÃO chama `_push_sem_cotacao`.
- `_tick["atrasadas"]` soma `len(r["cotacaoAtrasada"])`.
- A linha `tick:` ganha ` atrasadas=N` no FIM e sobe para `warn` se N > 0. O guardião `test_tick_de_pregao_loga_resumo` usa substring, então continua valendo.

D-7, pendentes (P1).
- Em `pending_orders.executar_pendentes`, depois de validar `preco` (numérico > 0) e ANTES do `with ORDER_LOCK` de aplicação:
  - se `payload.get("frescor")` for dict com `ok is False`, faz `eventos.extend(_aviso_pendente_atrasada(conn, user_id, registro, fr, fonte))`;
  - em seguida, `raise OrdemPendenteErro("Cotação fora do pregão atual/atrasada (…) — ordem segue pendente.")`.
- O `except` existente já mantém a ordem e grava `ultimaTentativaEm`/`ultimoErro`. Não cancela, não devolve caixa, não restaura posição.
- `_aviso_pendente_atrasada`:
  - helper novo no próprio `pending_orders.py`, que não importa `agent`;
  - molde de `agent._aviso_diario`, com kv `avisoPendenteAtrasada` e chave `order_id`, 1x/dia BRT, dedupe best-effort;
  - evento `{"time", "kind": "warn", "t": t, "text": …}` SEM `tag`, para o funil de push das pendentes (`_executou`/`_cancelou`) nunca disparar com ele;
  - texto: "Ordem pendente de {compra|venda} ({qty} {t}) não executada: {frase da D-5}. Ela segue pendente e o sistema tenta de novo no próximo ciclo. Este aviso aparece uma vez por dia."
- A frase da D-5 vai para um helper reusável.
  - Escolha: mover a função pura de frase para `frescor.py` como `frescor.frase(fr, fonte) -> str`. Assim `agent` e `pending_orders` a importam sem ciclo.
  - Datas e horas no formato BRT `%d/%m %H:%M`; minutos por `round(idadeS/60)`.

D-8, push `cotacao_atrasada`.
- `skill_ref.PUSH_CORPOS_NAO_EXECUTADO` ganha a chave `"cotacao_atrasada"` nos dois modos, só com `{preco}` e `{marco}` e sem inventar número.
- O exemplo do brief tem 112 chars com preço de 4 dígitos. Usar:
  - operador: "Cotação {preco} atingiu o {marco}, mas o dado está atrasado. A venda simulada espera cotação do pregão atual." (110 com R$ 1.234,56)
  - educacional: "A cotação de {preco} atingiu o {marco}, mas está atrasada. Nada foi vendido: aguarda cotação do pregão atual." (110)
- O executor mede com Python antes de gravar. Se passar de 110, encurta mantendo "cotação" e "o {marco}".
- `push_corpo_nao_executado` não muda. O motivo não tem `{limite}`, e o funil do nex não muda.
- `agent.py` continua com EXATAMENTE 2 chamadas `skill_ref.push_titulo(`, por causa do guardião `test_push_payload`. Nenhuma chamada nova.

D-9, R7: preço de referência do vencimento. A escolha é o candle diário, porque o carimbo da cadeia não serve:
- **Por que não `underlyingPrice` com carimbo.**
  - O scheduler NÃO roda depois de 16:55 (`agent.py:1962`, portão `in_market_hours`).
  - A liquidação no servidor acontece, portanto, no 1º ciclo do pregão seguinte, ou num ciclo manual depois do fechamento (`/api/cycle`, run-now, ciclo imediato).
  - Às 10:00 do dia seguinte, o `underlyingPrice` é o spot do DIA SEGUINTE, não o fechamento do vencimento. Um portão por carimbo o recusaria para sempre, e a posição nunca liquidaria se ninguém abrisse o app entre 16:55 e 23:59 do vencimento.
  - Além disso, carimbar a cadeia exigiria mexer em 3 provedores: `options_provider_yahoo`, `options_provider_mydata` (`dt_pregao`) e `mock`.
- **Escolhido:** o fechamento do candle DIÁRIO do ativo-objeto com `date == expiration`, lido pelo `snapshot_getter(underlying)` que o ciclo já recebe.
  - Em produção é `main._snapshot_para_trailing` → `technical_snapshot.get` → `candle_cache.load` → `candle_provider.get_history`, o mesmo STU e a mesma fonte. Não há fonte nova (ADR-020).
  - Os candles do STU mantêm `date` (`indicators.sanitize_candles`). O diário não descarta a vela em formação (`technical_snapshot._descarta_barra_em_formacao`).
  - `candle_cache.merge_candles` sobrescreve a mesma `date` com o delta de 1mo ("fresco vence"). Por isso o candle do vencimento é revalidado pelo provedor no delta seguinte, mesmo depois de nascer de spot dobrado (`atualiza_vela_do_dia`).
- **Helper puro `fechamento_do_dia(candles, data) -> float|None`:** devolve o `close` numérico > 0 do candle com `date == data`, senão None.
- **Helper assíncrono `_fechamento_vencimento(snapshot_getter, underlying, expiration, cache) -> float|None`:**
  - `cache` é um dict por chamada de `_avaliar_opcoes`, chaveado por underlying, com no máximo 1 snapshot por ativo-objeto por ciclo;
  - `snapshot_getter` None, exceção, retorno None ou candle ausente → None;
  - só é chamado para posições JÁ filtradas como liquidáveis. Não usa `ctxs`, porque o ativo-objeto pode não estar em carteira.
- **Fail-closed.** Com `ref is None`:
  - nada é liquidado;
  - `events.extend(_aviso_diario(conn, scope, "avisoVencimentoSemFechamento", "venc:" + pos["id"], underlying, texto))`, com texto "Vencimento de {id} ({underlying}): o fechamento de {dd/mm} do ativo-objeto ainda não está disponível. Nada foi liquidado; o sistema tenta de novo no próximo ciclo. Este aviso aparece uma vez por dia.";
  - `continue`.
- **ADR-004 preservado.** O gate `payload` + `providerStatus == "ok"` continua ANTES, sem mudança. O `spot` da cadeia deixa de ser usado no intrínseco do vencimento.
- **Rótulos.** `motivo "vencimento"` e `origem "sistema"` não mudam, porque `store.liquidar_lastreada_vencida`/`close_option_vencida` não são tocados.
- **Evento.** O evento de liquidação ganha `"referencia": {"tipo": "fechamento_diario", "data": expiration, "preco": ref}`, aditivo. O `text` não muda.

D-10, R7: horário.
- **Helper puro `vencimento_liquidavel(expiration: str, agora: datetime) -> bool`:**
  - `expiration < data(agora)` → True;
  - `== data(agora)` → `(agora.hour, agora.minute) >= pregao.FECHAMENTO`, que vale (16, 55);
  - `> data(agora)` → False.
- **`_avaliar_opcoes`** lê `_agora = _agora_brt()` uma vez no topo, como o corte atual por `ABERTURA`, para `fixar_instante` seguir valendo.
- **Ramo `somente_vencimento`.** O filtro vira `p.get("expiration") and vencimento_liquidavel(str(p["expiration"]), _agora)`. Continua ANTES do provedor: zero cota gasta às 09:30, e o V4 trava isso.
- **No laço:**
  - `venceu = bool(exp) and str(exp) <= hoje`;
  - `liquidavel = venceu and vencimento_liquidavel(...)`.
- **Lastreada:** `if not liquidavel: continue`. Isso inclui o dia do vencimento antes do fechamento, e lastreada nunca tem stop/alvo (D-1 da Fase 14).
- **Legado:** `if liquidavel: <liquida>; continue`.
  - No dia do vencimento, dentro do pregão, a opção legada cai no caminho normal de stop/alvo de prêmio, porque o contrato negocia até o fechamento.
  - Manter a string exata `if somente_vencimento:\n            continue` antes de `nivel_trailing(` e `store.sell_option(`, por causa do guardião estático de `test_fase3_operador.py:317`.
- **Chamada de `_avaliar_opcoes`.** Ela ganha o kwarg `snapshot_getter=None`, e as duas chamadas em `_run_cycle_inner` passam `snapshot_getter=snapshot_getter`. O guardião `test_portao_de_pregao_antes_de_qualquer_execucao_no_ciclo` procura `snapshot_getter(` (com parêntese) depois do portão. O kwarg `snapshot_getter=snapshot_getter` não casa, e não se pode escrever `snapshot_getter(` dentro de `_run_cycle_inner` antes do portão.
- **Consequência declarada.** No servidor, a liquidação passa a ocorrer no 1º ciclo do pregão seguinte, ou num ciclo manual depois das 16:55 do vencimento. O registro no `history` fica com o horário desse ciclo, e a referência fica no evento.

D-11, R7: o vencimento sai do teto persistido.
- O D2 de `docs/plano-operador-entrada-e-modos.md` trata só da entrada automática, que compartilha o `maxOpsDia`. Nenhuma decisão de produto cobre o vencimento: o 14-CONTEXT não fala de teto, e o `_bump_ops` da lastreada era só prescrição do 14-04-PLAN, espelhando o legado.
- O vencimento é evento de calendário, não ordem (o próprio comentário do 261013-vai diz isso, e o ADR-005 também).
- Agora que ele roda às 10:00 do dia seguinte, consumir o teto bloquearia stop real o dia inteiro.
- Decisão: REMOVER `_bump_ops` dos ramos A3 e A4, com comentário datado 2026-12-11 citando o 14-04-PLAN como prescrição superada.
- Manter `executed += 1`, porque os guardiões exigem `executed == 1` e o contador `executadas=` do tick o usa.
- Resíduo declarado: no MESMO ciclo, o `executed` local ainda reduz a folga de A2/A5, porque `_ops_today(ag) + executed`. Isso erra para o lado conservador e nunca passa do teto. Fica anotado e não muda.

D-12, ADR-005.
- O ADR diz "se `hoje >= expiration`, liquida". A regra nova refina isso: no próprio dia, só depois de `pregao.FECHAMENTO`; preço pelo fechamento diário do vencimento.
- Registrar como `## Adendo 2026-12-11 (quick 261211-psj)` ACRESCENTADO no fim do arquivo, sem editar o corpo.
- O adendo cita o ADR-028, futuro, como lugar da semântica completa.

D-13, `/api/health` aditivo.
- **Helper `agent.saude_laco(conn, interval_s=None) -> dict`:**
  - extraído de `status_snapshot`;
  - devolve `{"atBRT", "haS", "pregaoAbertoNoTick", "lacoVivo"}`, com a mesma lógica `hb_ha_s < intervalo*2.5`;
  - lê só kv, sem rede.
- **`status_snapshot`** passa a montar `"heartbeat"` a partir dele. O payload fica byte-idêntico, e um teste compara.
- **Rota `health`:**
  - mantém `{"ok": True, "build": SERVER_BUILD_ID}` e acrescenta `lacoVivo`, `heartbeatHaS` e `degradado`;
  - a leitura fica toda num `try/except Exception`; na falha, `lacoVivo None` e `heartbeatHaS None`;
  - o pregão sai de `agent_mod.in_market_hours()`, também dentro do try; na falha, False;
  - `degradado = bool(pregao and lacoVivo is not True)`. A falha de leitura dentro do pregão também degrada, para falhar alto; o docstring diz isso;
  - HTTP 200 SEMPRE, porque o Railway o usa como healthcheck.
  - A rota chama o helper PELO MÓDULO: `agent_mod.saude_laco(_conn)` e `agent_mod.in_market_hours()`, nunca `from .agent import saude_laco`. Os testes da Tarefa 6 fazem monkeypatch de `agent_mod.saude_laco`, e um import por nome faria o patch não valer: o teste passaria a correr contra o heartbeat real do laço e ficaria instável.

D-14, paridade web.
- **`deviceStore.cycle` / `avaliarOpcoesLocal`** em `web/src/persistence.js` (~2305–2400). Mesma regra de horário e de preço:
  - constante `FECHAMENTO_PREGAO = "16:55"`, com comentário "espelho de pregao.FECHAMENTO";
  - helper `vencimentoLiquidavel(expiration, hoje, hm)`: `expiration < hoje || (expiration === hoje && hm !== null && hm >= FECHAMENTO_PREGAO)`;
  - aplicado no filtro `somenteVencimento` (troca `hm < "10:00"`), no ramo lastreado e no ramo legado. No dia do vencimento, dentro do pregão, o legado cai no stop/alvo de prêmio, como no servidor.
- **Referência:** `await api.technicals(underlying)`, depois `candles.find(c => c.date === expiration)`, depois `close` numérico > 0. Cache por underlying no ciclo.
  - Falha ou ausência → não liquida e empurra o warn "Vencimento de {id} ({underlying}): o fechamento de {dd/mm} do ativo-objeto ainda não está disponível. Nada foi liquidado; o app tenta de novo no próximo ciclo."
  - Esse warn não tem dedupe, porque o ciclo local só roda sem sessão e o login é obrigatório. Fica registrado como limitação.
- **`chain.providerStatus === "ok"`** continua exigido (ADR-004).
- **O `deviceStore` não tem `_bump_ops`** (o ADR-005 já registra a divergência). Nada a espelhar.
- **Não se toca no A1 local** (frescor no cliente). É limitação.

D-15, bump.
- `web/src` muda, então: `bash scripts/bump.sh F10-20261211-06`. Ele só edita `web/src/version.js`.
- O `SERVER_BUILD_ID` em `server/app/main.py` é editado À MÃO para `"F10-20261211-06"`. Quem sincroniza é o `entregar.sh`, que é proibido aqui.
- O comentário novo vai PREPENDED, e o texto atual inteiro é preservado após `HISTORICO (entrega anterior, F10-20261211-05): `.
- O `server/web_dist` NÃO é reconstruído. O front novo só sai com `publicar-web.sh`, que fica com o Alex.

## Tarefas (TDD, atômicas, nesta ordem)

Python: `PY=/Users/acamerini/dev/borisv2/server/.venv/bin/python`. Os testes rodam de `/Users/acamerini/dev/borisv2/.claude/worktrees/great-bhabha-8c8a06/server`.

Cada tarefa segue o ciclo:
1. escrever o teste;
2. rodar e ver FALHAR;
3. implementar;
4. ver PASSAR;
5. commit atômico no branch atual, com `test(261211-psj): …` ou `feat(261211-psj): …`.

Sem push e sem merge.

### Tarefa 1: `frescor.py` puro

- **Arquivos:** `server/app/frescor.py` (novo) e `server/tests/test_frescor.py` (novo).
- **Testes vermelhos** em `test_frescor.py`:
  - `carimbo_epoch`:
    - `"2026-12-11T21:00:00.000Z"` → 1797022800;
    - `1797023149` → 1797023149;
    - `"1797023149"` → int;
    - `None`, `""`, `True`, `"2026-12-11T21:00:00"` (sem fuso) e `"lixo"` → None.
  - `avaliar`:
    - None → `{ok False, motivo "sem_carimbo", idadeS None, asOf None}`;
    - RENT3: `as_of` = 10/12 17:07 BRT e `agora` = 11/12 10:05:47 BRT → `"fora_do_pregao_corrente"`;
    - `as_of` = 11/12 09:58 e `agora` = 11/12 10:03 → `"fora_do_pregao_corrente"` (pré-abertura);
    - `as_of` = 11/12 10:00:00 e `agora` = 11/12 10:16 (961 s) → `"cotacao_atrasada"` com `idadeS` 961;
    - `as_of` = 10:10 e `agora` = 10:12 → `ok True`, `motivo None`, `idadeS` 120, `asOf` termina em `-03:00`;
    - fixture brapi real: `asOf` do mapeamento a `agora` 11/12 18:05 BRT → `ok True`, idade 300;
    - carimbo no futuro → `ok True`, `idadeS` 0;
    - `agora` sem fuso é tratado como BRT.
  - `max_idade_s`:
    - env ausente → 900;
    - `"60"` → 60;
    - `"0"`, `"-5"`, `"abc"` → 900;
    - lido ao vivo: `monkeypatch.setenv` entre duas chamadas muda o resultado.
  - `avaliar(..., max_idade_s=60)` respeita o parâmetro.
  - `frase(fr, fonte)`:
    - nunca contém `None`, `{` ou `}`;
    - `fonte None` → "fonte não informada";
    - formato `dd/mm HH:MM` em `fora_do_pregao_corrente`.
- **Implementação:** conforme D-1 e D-7 (frase).
- **Verificação:** `cd …/server && $PY -m pytest tests/test_frescor.py -q`.

### Tarefa 2: carimbo nos mapeadores e frescor em todo retorno do getter do ciclo

- **Arquivos:** `server/app/brapi.py`, `server/app/yahoo.py`, `server/app/candle_provider.py`, `server/tests/relogio_pregao.py` e `server/tests/test_frescor_getter.py` (novo).
- **Testes vermelhos** em `test_frescor_getter.py`:
  - `brapi._map_quote(fixture["results"][0])["asOf"] == 1797022800`, com as chaves antigas intactas: `t, name, price, change, previousClose, currency`.
  - `yahoo._quote_chart` com o `_yfetch` monkeypatchado, devolvendo a fixture chart → `asOf == 1797023149`.
  - `yahoo._map_quote_row({... "regularMarketTime": 1797023149})["asOf"] == 1797023149`; sem o campo → `asOf None`.
  - **Guardião:** nenhuma cotação sai de `get_quotes_exclusive` sem `"frescor"`, nos quatro caminhos:
    - (a) `source="yahoo"`;
    - (b) brapi com sucesso (fake `_fetch_json` com `regularMarketTime`);
    - (c) brapi em cache (2ª chamada);
    - (d) backup Yahoo, com `monkeypatch.setenv("B3_AGENT_FALLBACK_YAHOO","1")`, porque o conftest o desliga, e o marcador sem preço (fallback 0).
  - Em todos: `isinstance(q["frescor"], dict)`.
  - O cache NÃO é contaminado: depois da chamada, `"frescor" not in brapi._quote_cache[symbol][1]`.
  - O veredito usa o relógio injetado: com `frescor.agora_brt` fixado em 11/12 10:05 e `asOf` de 10/12 17:00 → `frescor.ok False`, `"fora_do_pregao_corrente"`.
- **Implementação:**
  - D-2 e D-3;
  - em `relogio_pregao.injetar_data`, acrescentar `monkeypatch.setattr(frescor, "agora_brt", lambda: instante)`, com uma linha de docstring datada 2026-12-11. Isso é aditivo: só os testes que já fixam data passam a avaliar o frescor no mesmo instante.
- **Verificação:** `$PY -m pytest tests/test_frescor_getter.py tests/test_candle_provider.py tests/test_execucao_fora_pregao.py -q`.

### Tarefa 3: gate A1 no ciclo, push `cotacao_atrasada` e scheduler

- **Arquivos:** `server/app/agent.py`, `server/app/skill_ref.py`, `server/tests/test_frescor_ciclo.py` (novo) e `server/tests/test_push_marco_nao_executado.py` (guardião, acréscimo).
- **Testes vermelhos** em `test_frescor_ciclo.py`:
  - **Base:**
    - fixture `abrir_pregao` + `injetar_data(QUARTA_ABERTA)`;
    - helpers no molde de `test_agente_sem_cotacao.py`;
    - quotes injetadas COM `frescor` montado por `frescor.avaliar(...)`, nunca dict à mão, para o teste não divergir do contrato.
  - **Casos de bloqueio:**
    1. Stop rompido com `frescor` `fora_do_pregao_corrente`: `r["executed"] == 0`, posição intacta, caixa intacto, nenhuma VENDA no history, `opsToday` inalterado.
       - Evento warn com `naoExecutado == {"tipo": "stop", "motivo": "cotacao_atrasada", "t": "PETR4", "preco": 37.5, "limite": None, "fonte": "brapi"}`.
       - `r["cotacaoAtrasada"] == ["PETR4"]` e `r["semCotacao"] == []`.
       - O texto não contém `None`.
    2. Mesmo caso com `serverEnabled False`: warn sem `naoExecutado`.
    3. Dedupe: dois ciclos no mesmo dia → o 2º não repete o warn dedicado. O resumo do 2º diz "cotação fora do pregão atual/atrasada" e NÃO diz "Nenhum stop/alvo atingido".
    4. Alvo batido com frescor ruim e `alvoDinamico` ligado → nenhum `set_position`, porque o alvo não estende (espião em `store.set_position`). O mesmo vale para trailing ligado: o stop não sobe.
    5. Lastro 100% travado + frescor ruim → sai o warn de cotação atrasada, não o de lastro. Prova que o gate vem antes do lastro.
    6. Teto diário já usado + frescor ruim → o motivo é `cotacao_atrasada`, não `teto_diario`.
  - **Casos de execução normal:**
    7. Frescor `ok True` → vende como hoje. O evento `buy` traz `asOf` e `idadeCotacaoS`, e o `text` fica byte-idêntico ao padrão atual.
    8. Cotação SEM a chave `frescor` (`{price: 37.5}`) → vende como hoje. Trava a D-4.
  - **Scheduler** (molde de `test_last_user_run_nao_consumido_quando_falta_cotacao` e `test_tick_de_pregao_loga_resumo`):
    9. `cotacaoAtrasada` não consome `LAST_USER_RUN` e não chama `_push_sem_cotacao` (espião). A linha `tick:` contém `atrasadas=1` com `level="warn"`.
  - **Push** (funil `push_eventos_executados` com `notify` espião e `executed == 0`):
    10. 1 envio com título de `stop-nao-executado` e corpo de `skill_ref.push_corpo_nao_executado(modo, "stop", "cotacao_atrasada", …)`. No dia seguinte (`injetar_data` em outro dia), envia de novo.
  - **Guardião estendido** em `test_push_marco_nao_executado.py`:
    - acrescentar `("cotacao_atrasada", None)` ao `parametrize` de `test_corpo_nao_executado_cabe_virgula_pt_br_sem_proibidos`, com comentário datado 2026-12-11;
    - acrescentar um assert de que o corpo de `cotacao_atrasada` contém "atrasad".
- **Implementação:**
  - D-5, D-6 e D-8. `frase` vem de `frescor.frase`.
  - Não acrescentar chamada a `skill_ref.push_titulo(` em `agent.py`.
- **Verificação:** `$PY -m pytest tests/test_frescor_ciclo.py tests/test_push_marco_nao_executado.py tests/test_push_payload.py tests/test_push_legibilidade.py tests/test_agente_sem_cotacao.py tests/test_execucao_fora_pregao.py tests/test_fase3_operador.py -q`.
- **Grep de prova:** `grep -c "skill_ref.push_titulo(" server/app/agent.py` == 2.

### Tarefa 4: gate P1 nas ordens pendentes

- **Arquivos:** `server/app/pending_orders.py` e `server/tests/test_frescor_pendentes.py` (novo).
- **Testes vermelhos:**
  1. COMPRA pendente com `price_getter` devolvendo `{"price": 27.16, "source": "brapi", "frescor": avaliar(asOf de 10/12, agora 11/12 10:05)}`:
     - a ordem continua em `pending_orders.listar`, com `ultimoErro` contendo "pregão atual";
     - caixa reservado inalterado, nenhuma posição criada, nenhum `kind "buy"` nos eventos;
     - um evento `warn` sem `tag`, com texto sem `None`.
  2. VENDA pendente no mesmo cenário: a posição reservada NÃO é restaurada nem vendida, e o history não tem VENDA.
  3. Duas execuções no mesmo dia → um warn só, por causa do dedupe.
  4. `frescor ok True` → executa como hoje (`pendente-executada`).
  5. Sem chave `frescor` → executa como hoje. Compatibilidade com `test_ordens_pendentes*`.
  6. Scheduler de ponta a ponta (molde de `test_ordens_pendentes_scheduler::test_venda_pendente_tambem_executa_pelo_hook_do_scheduler`), com `quotes_getter` devolvendo frescor ruim:
     - `notify_push` espião não é chamado;
     - `LAST_PENDING["executadas"] == 0`.
- **Implementação:** D-7.
- **Verificação:** `$PY -m pytest tests/test_frescor_pendentes.py tests/test_ordens_pendentes.py tests/test_ordens_pendentes_scheduler.py tests/test_ordens_pendentes_rotas.py tests/test_marcos_pendentes.py -q`.

### Tarefa 5: R7 no servidor (horário, referência, teto) e guardiões

- **Arquivos:**
  - `server/app/agent.py`
  - `server/tests/test_vencimento_pos_fechamento.py` (novo)
  - `server/tests/test_execucao_fora_pregao.py`
  - `server/tests/test_agent_options.py`
  - `server/tests/test_opcoes_lastreadas_vencimento.py`
  - `docs/adr/005-fechamento-por-expiracao.md`
- **Testes vermelhos** em `test_vencimento_pos_fechamento.py`. Usar `fixar_instante` de `relogio_pregao`, os helpers `_lastreada`/`_legado`/`_payload`/`_getter` de `test_execucao_fora_pregao.py` (importar, não duplicar) e um `snapshot_getter` fake que devolve `{"candles": [{"date": …, "close": …}]}`.
  - **Funções puras:**
    1. `vencimento_liquidavel`: venc = sexta 2026-10-16.
       - 10:00 → False; 16:54 → False; 16:55 → True; 17:20 → True.
       - Sábado → True; quinta → False.
    2. `fechamento_do_dia`: acha pela `date`. Ausente → None. `close` 0/None → None.
  - **Dia do vencimento:**
    3. Sexta 10:30, dentro do pregão, lastreada vencendo hoje → não liquida, `optionPositions` intacta, `qtyTravada` intacta. É o incidente "COMPRA a 0,00 às 10:00".
    4. Sexta 10:30, legado vencendo hoje com stop de prêmio rompido → vende pelo stop de prêmio (`sell_option`, `motivo "stop"`), não por vencimento.
    5. Sexta 17:00, fora do pregão, `somente_vencimento`: a cadeia traz `underlyingPrice` 99,0 e o candle de 2026-10-16 tem `close` 41,0.
       - `liquidar_lastreada_vencida` é chamado com 41,0 (espião). Prova que a referência é o candle, não a cadeia.
       - O evento tem `referencia == {"tipo": "fechamento_diario", "data": "2026-10-16", "preco": 41.0}`.
  - **Pregão seguinte:**
    6. Segunda 2026-10-19 10:05, dentro do pregão, vencimento de sexta → liquida pelo candle de 16/10, mesmo com `underlyingPrice` diferente.
  - **Fail-closed:**
    7. Candle do vencimento ausente, `snapshot_getter` None ou getter que levanta → não liquida. Warn 1x/dia (dois ciclos → um warn) com "ainda não está disponível", sem `None` no texto. A posição permanece.
  - **ADR-004 e teto:**
    8. `providerStatus "degraded"` + candle presente → não liquida. O ADR-004 está preservado.
    9. Após a liquidação, `agent.opsToday` não muda (D-11). `r["executed"] == 1`.
  - **Custo:**
    10. Duas opções do mesmo ativo-objeto vencidas → `snapshot_getter` é chamado 1x.
- **Guardiões a atualizar.** Nunca apagar: cada um ganha comentário `# 261211-psj (2026-12-11): …` explicando a mudança.
  - `test_execucao_fora_pregao.py::test_v4_…` (~:343):
    - mantém 09:30 → `executed 0` e `chamadas == []`;
    - troca a expectativa das 10:30 para NÃO liquida (`executed == 0`, opção presente);
    - acrescenta 17:00 (fora do pregão) → liquida pelo candle, com `snapshot_getter` injetado;
    - renomear a função é opcional; se renomear, a nota registra o nome antigo.
  - `test_v1_v2_…`:
    - injeta `snapshot_getter` com o candle de `SEXTA_VENC` `close` 41,0;
    - mantém `liquidadas == [("PETRG380", 41.0)]`;
    - muda o spot do payload para um valor diferente, provando a fonte;
    - nota datada.
  - `test_v3_…`: injeta `snapshot_getter`, `price == 3.0` mantido, com nota.
  - `test_agent_options.py::test_ciclo_liquida_por_vencimento_mesmo_sem_stop_alvo`: injeta o candle de 2020-01-01 `close` 30,0, com nota. Rodar o arquivo inteiro e tratar todo teste que falhar pelo fail-closed da mesma forma.
  - `test_opcoes_lastreadas_vencimento.py` (ciclos ~171, ~211, ~225): injetar `snapshot_getter` onde há expectativa de liquidação, com nota.
  - `test_fase3_operador.py::test_portao_de_pregao_antes_de_qualquer_execucao_no_ciclo`: NÃO editar. A implementação precisa passar nele sem mudança (ver D-10).
- **Implementação:**
  - D-9, D-10 e D-11. Os dois ramos (A3 e A4) usam `ref` em vez de `spot` no intrínseco/liquidação.
  - Comentários datados explicam:
    - o incidente;
    - a escolha do candle;
    - a remoção do `_bump_ops`, com o 14-04-PLAN superado.
  - O adendo do ADR-005 conforme D-12.
- **Verificação:** `$PY -m pytest tests/test_vencimento_pos_fechamento.py tests/test_execucao_fora_pregao.py tests/test_agent_options.py tests/test_opcoes_lastreadas_vencimento.py tests/test_fase3_operador.py tests/test_agent_lastro_ciclo.py tests/test_lastro_trava.py tests/test_opcoes_collar_execucao.py tests/test_execucao_fora_pregao_rotas.py -q`.

### Tarefa 6: `/api/health` aditivo

- **Arquivos:** `server/app/agent.py` (`saude_laco` e `status_snapshot`), `server/app/main.py` (rota) e `server/tests/test_health_laco.py` (novo).
- **Testes vermelhos:**
  - **`saude_laco` direto,** com uma conexão SQLite temporária e o heartbeat gravado no kv:
    - `ts` = agora−60 → `lacoVivo True`, `haS` ~60;
    - `ts` = agora−10000 → False;
    - sem heartbeat → `haS None`, `lacoVivo False`.
  - **`status_snapshot(conn)["heartbeat"] == agent.saude_laco(conn)`.** Garante o payload byte-idêntico.
  - **Rota,** pelo `_cliente` de `test_execucao_fora_pregao_rotas`, com `agent_mod.saude_laco` monkeypatchado para não correr com o heartbeat do laço:
    - pregão aberto (`abrir_pregao`) + laço morto → 200, `ok True`, `build == main.SERVER_BUILD_ID`, `lacoVivo False`, `heartbeatHaS` int, `degradado True`;
    - pregão aberto + laço vivo → `degradado False`;
    - fora do pregão + laço morto → `degradado False`;
    - `saude_laco` levantando → 200, `lacoVivo None`, `heartbeatHaS None`, `degradado True` com o pregão aberto.
- **Implementação:** D-13.
- **Verificação:** `$PY -m pytest tests/test_health_laco.py tests/test_rota_api_inexistente.py tests/test_gate_cadastro.py tests/test_admin_portal.py tests/test_ordens_pendentes_scheduler.py -q`. O último cobre `status_snapshot`.

### Tarefa 7: espelho web do vencimento (paridade)

- **Arquivos:** `web/src/persistence.js` e `web/tests/test_execucao_fora_pregao.mjs` (guardião).
- **Testes vermelhos** (editar o `.mjs` antes de mudar o JS). Cada mudança de expectativa ganha `// 261211-psj (2026-12-11): …`.
  - **Stub de fetch:** `/\/api\/technicals\//` devolve `{candles: [{date: "2026-10-16", open: 37.5, high: 37.5, low: 37.5, close: closeVenc}]}`, com a variável `closeVenc = 37.5`.
  - **C6:** `spotCadeia = 99`, para provar a fonte. A expectativa `price === 7.5` continua, mas agora vem do candle.
  - **C7:** a linha "sexta 10:30 BRT" passa para `false`. Acrescentar:
    - `["2026-10-16T19:54:00Z", "sexta 16:54 BRT", false]`;
    - `["2026-10-16T20:00:00Z", "sexta 17:00 BRT", true]`.
  - **C10 novo:** technicals sem o candle da data → não liquida, com um evento warn "ainda não está disponível".
  - **S7** continua valendo.
- **Implementação:** D-14. Ler `persistence.js` só no trecho ~2300–2410 (Read com offset/limit). `App.jsx` não é lido.
- **Verificação:**
  - `cd /Users/acamerini/dev/borisv2/.claude/worktrees/great-bhabha-8c8a06/web && node tests/test_execucao_fora_pregao.mjs && node tests/test_api_parity.mjs && npx vite build`.
  - O `node_modules` existe no worktree. Se faltar, reportar sem instalar.
  - Rodar também os outros `.mjs` que citam vencimento/expiration e importam `persistence.js`: `grep -l "persistence.js" $(grep -l "venc\|expiration" tests/*.mjs)`. Rodar cada um com `node`.

### Tarefa 8: bump do carimbo

- **Arquivos:** `web/src/version.js` (via script) e `server/app/main.py` (`SERVER_BUILD_ID`).
- **Teste vermelho:** não há teste a escrever. O guardião existente `tests/test_rota_api_inexistente.py` compara `d["build"] == main.SERVER_BUILD_ID`.
- **Implementação:**
  - `bash scripts/bump.sh F10-20261211-06`;
  - editar `SERVER_BUILD_ID = "F10-20261211-06"  # 2026-12-11: …` com 1–2 frases do que esta entrega muda (R1 A1/P1, R7 após fechamento + fechamento diário + vencimento fora do teto, `/api/health` com `lacoVivo`, espelho do `deviceStore`). Prefixar com "deploy backend + front pendente de publicar-web.sh (Alex)";
  - em seguida, ` HISTORICO (entrega anterior, F10-20261211-05): ` + o texto antigo INTEIRO, sem mudança.
  - NÃO rodar `publicar-web.sh` nem `entregar.sh`.
- **Verificação:**
  - `$PY -m pytest tests/test_rota_api_inexistente.py -q`;
  - `cd ../web && node tests/test_carimbo_servidor_rodape.mjs && node tests/test_guia_treinamento_link.mjs && node tests/test_ios_assets.mjs`;
  - o `test_ios_assets.mjs` tolera carimbos diferentes entre `dist` e o bundle iOS ("meio-de-entrega"). Se ele, ou qualquer `.mjs` que leia `version.js`, exigir igualdade com `server/web_dist` ou com o bundle, o executor REPORTA o conflito em vez de pular o bump, porque a suíte canônica do orquestrador falharia;
  - `grep -n 'BUILD_ID = "F10-20261211-06"' web/src/version.js` e `grep -c 'SERVER_BUILD_ID = "F10-20261211-06"' server/app/main.py` == 1.

## Guardiões existentes tocados

| Guardião | O que acontece |
|---|---|
| `server/tests/test_execucao_fora_pregao.py` V1–V4 (~:309–355) | Expectativa atualizada com nota datada. V4: 10:30 não liquida mais; 17:00 liquida pelo candle. |
| `server/tests/test_agent_options.py` (vencimento ~:140 e o que falhar pelo fail-closed) | `snapshot_getter` injetado, com nota. |
| `server/tests/test_opcoes_lastreadas_vencimento.py` (ciclos ~:171/211/225) | `snapshot_getter` injetado, com nota. |
| `server/tests/test_fase3_operador.py::test_portao_de_pregao_…` | Não muda. A implementação respeita as strings que ele procura. |
| `server/tests/test_push_marco_nao_executado.py` | Ganha o motivo `cotacao_atrasada` no `parametrize`, aditivo. |
| `server/tests/test_push_payload.py` | Não muda. Exatamente 2 `skill_ref.push_titulo(` em `agent.py`. |
| `server/tests/test_push_legibilidade.py` | Não muda. Precisa passar com o dict de corpos novo. |
| `server/tests/test_agente_sem_cotacao.py` | Não muda. Cotações injetadas sem `frescor` (D-4); `tick:` só ganha sufixo. |
| `server/tests/test_ordens_pendentes*.py`, `test_marcos_pendentes.py` | Não mudam. `price_getter` sem `frescor` (D-4). |
| `server/tests/test_candle_provider.py` | Não muda. Asserções por chave, sem igualdade de dict. |
| `server/tests/test_rota_api_inexistente.py`, `test_gate_cadastro.py`, `test_admin_portal.py` | Não mudam. Health segue 200 com `build`. |
| `server/tests/relogio_pregao.py` | `injetar_data` também fixa `frescor.agora_brt`, aditivo e com nota. |
| `web/tests/test_execucao_fora_pregao.mjs` C6/C7 | Expectativa atualizada com nota. Stub de technicals; 10:30 não liquida. |

## Riscos

1. **Atraso da brapi gratuita não medido.** É o risco do topo. Válvula: env `B3_MOTOR_MAX_IDADE_COTACAO_S`. A medição sai de `asOf` e `idadeCotacaoS` no evento e do warn do Diário.
2. **Semântica de `regularMarketTime`.** Na fixture pós-fechamento, a brapi carimba 18:00 BRT e o Yahoo 18:05, ambos depois do último negócio, então NÃO é com certeza o horário do último negócio.
   - Se a brapi carimbar no momento do fetch durante o pregão, o R1 fica otimista para a brapi.
   - Às 10:05, um carimbo de véspera continua barrado pela regra de "outro dia BRT".
   - Conferir no pregão de 14/12 comparando `asOf` com os candles 5m.
3. **Yahoo como backup** quase sempre passa de 900 s. Com a brapi fora, os stops ficam enfileirados com push `cotacao_atrasada`, em vez de vender a preço de 15 min atrás. É intencional (Q2), mas muda a experiência.
4. **Candle do vencimento entre 16:55 e cerca de 17:15** pode ainda refletir spot de antes do call de fechamento, por causa dos 15 min de atraso.
   - Só acontece num ciclo manual depois das 16:55 do próprio dia, já que o scheduler não roda.
   - O delta seguinte revalida o candle, mas a liquidação já foi feita.
   - Mitigação proposta, fora desta quick: exigir 17:30 no próprio dia, decisão no ADR-028.
   - Fica com FECHAMENTO, como o brief manda.
5. **Spot velho dobrado no candle do dia.** `atualiza_vela_do_dia` dobra no candle de HOJE um spot velho, por exemplo o fetch das 10:05 com o fechamento da véspera. Isso é pré-existente e fica fora do escopo. O `merge_candles` revalida no delta de 1mo, então para o R7 o efeito é transitório.
6. **Cadeia de opções de vencimento passado** pode não vir `ok` em algum provedor. Nesse caso a posição fica presa, como já fica hoje: o ADR-004 é preservado e não é regressão.
7. **Volume de tarefas.** Oito tarefas para um executor Sonnet. A ordem garante proteção parcial se a execução parar, e o orquestrador pode dividir a execução em 1–5 e 6–8.

## Limitações (registradas, fora do escopo)

- O frescor NÃO é aplicado a:
  - A5, entrada automática (`fechamento15m`);
  - A2, stop/alvo de opção (`lastPrice`);
  - `PUT /api/position` e `validar_marcos`;
  - rotas manuais M1–M4;
  - A1 local do `deviceStore`.
- O espelho web não deduplica o warn de fechamento ausente. O ciclo local só roda sem sessão, e o login é obrigatório.
- No mesmo ciclo, o vencimento ainda reduz a folga de A2/A5, porque `executed` é local. Isso é conservador.
- A liquidação no servidor fica registrada no horário do ciclo que a fez, normalmente o pregão seguinte, e não às 16:55 do vencimento. A data de referência viaja em `referencia`.
- O texto do Diário do vencimento não muda; a referência é só um campo estruturado.

## Critérios de aceite (verificáveis)

1. `$PY -m pytest tests/test_frescor.py tests/test_frescor_getter.py tests/test_frescor_ciclo.py tests/test_frescor_pendentes.py tests/test_vencimento_pos_fechamento.py tests/test_health_laco.py -q` passa (testes novos).
2. Todos os guardiões listados na tabela passam, cada um rodado pelo comando da tarefa correspondente.
3. Cenário RENT3, coberto por teste da Tarefa 3, caso 1:
   - `asOf` = 10/12 17:07, `agora` = 11/12 10:05:47, stop rompido;
   - `executed == 0`, a posição continua e o `naoExecutado.motivo` é `"cotacao_atrasada"`.
4. Cenário vencimento, coberto por teste da Tarefa 5, casos 3 e 5:
   - às 10:30 do vencimento nada é liquidado;
   - às 17:00 a liquidação usa o `close` do candle de `expiration`, não o `underlyingPrice`.
5. `grep -c "skill_ref.push_titulo(" server/app/agent.py` == 2.
6. `grep -n '"frescor"' server/app/candle_provider.py` aponta para o wrapper público, e o guardião dos quatro caminhos passa.
7. `/api/health` devolve 200 com `ok`, `build`, `lacoVivo`, `heartbeatHaS` e `degradado` (teste da Tarefa 6).
8. Em `web/`, `npx vite build` termina sem erro e `node tests/test_execucao_fora_pregao.mjs` termina sem "FALHOU".
9. `SERVER_BUILD_ID` e `web/src/version.js` valem `F10-20261211-06`. O texto anterior está preservado após `HISTORICO (entrega anterior, F10-20261211-05):`.
10. `git diff --stat` não toca `.planning/STATE.md`, `server/web_dist` nem `.env*`.
11. A suíte canônica (`bash scripts/executar.sh --testes`) roda UMA vez no fechamento, pelo orquestrador e fora do sandbox, e não pelo executor.

## Validação local (para o Alex)

1. Na branch `claude/motor-decisao-ordens`:
   - `cd server && /Users/acamerini/dev/borisv2/server/.venv/bin/python -m pytest tests/test_frescor*.py tests/test_vencimento_pos_fechamento.py tests/test_health_laco.py -q`;
   - em seguida, `bash scripts/executar.sh --testes`.
2. Em staging: `curl -s https://<staging>/api/health` mostra `lacoVivo`/`degradado`.
3. No pregão de 14/12, ler no Diário e no obslog:
   - `asOf` e `idadeCotacaoS` das vendas;
   - os warns "cotação … anterior ao pregão de hoje";
   - a linha `tick: … atrasadas=N`.
   - Se tudo ficar enfileirado, ajustar `B3_MOTOR_MAX_IDADE_COTACAO_S` no Railway.
