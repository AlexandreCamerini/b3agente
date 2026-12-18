# Diagnóstico do motor em sombra — 2026-12-18

Somente leitura do código. Nenhum arquivo de produção ou de teste foi alterado. Reprodução offline com a fixture real da brapi (`server/tests/engine/fixtures/quotes_raw/brapi_MGLU3_pos_fechamento_2026-12-11.json`), script descartável fora do repo. Sem acesso a log/DB de produção: o que depende de dado de produção está marcado como hipótese.

## 1. Quando `motor h01 tick` é emitido

Resposta: a hipótese `decidiu >= 1` está REFUTADA. A linha é emitida quando `c["contas"] > 0`, isto é, quando pelo menos uma conta H-01 passou pelo gate de intervalo no tick. `decidiu` é só um campo da linha.

Evidência (`server/app/agent.py`):
- `agent.py:2384-2385`: `if c["contas"] > 0: obslog.log("agent", "motor h01 tick", ...)`. `decidiu` é contador (`:2379-2380`, incrementa só com `fresco_da_conta`).
- `c["contas"]` incrementa em `:2349`, depois do gate `intervalMin`/`LAST_USER_RUN` (`:2346-2348`).
- Conta H-01 = `list_contas_protecao_h01` (`:2314-2325`): `list_protecao_sem_operador` (`:2040`) filtrada por `appMode == "operador"`. `list_protecao_sem_operador` PULA quem tem `serverEnabled` (`:2065-2066`) e exige stop ou alvo armado numa posição.
- Pré-condições a montante: `modo` em `on|sombra` (`:2335`, `motor_insumos.py:24`); `not kill_switch_on() and in_market_hours()` (`:2543`); chamada em `:2772`, depois do laço dos `serverEnabled`.
- Falha da conta cai em `except` com `print` (`:2386-2388` região), sem log estruturado, e o `except` externo de `:2773-2774` também só faz `print`.

Portanto a linha some em produção se QUALQUER destes valer (do mais provável ao menos):
1. Nenhuma conta de produção é H-01. Se a conta do Alex tem `serverEnabled=true`, ela é tratada pelo laço principal (`run_cycle_for` -> `sombra`) e nunca entra em `contas`. Nesse caso `motor h01 tick` NUNCA aparece, e isso é correto. Também some se a conta está em `appMode` estudo, ou sem stop/alvo armado.
2. Gate de intervalo: `intervalMin` da conta ainda não venceu (`:2346`). Improvável sustentado, mas combina com `M4`: `LAST_USER_RUN[uid] = _ult` restaura o gate quando `semCotacao`/`marcosBarrados` (só em `on`).
3. `B3_MOTOR_EXECUTOR` ausente/inválido = `off` (`motor_insumos.py:24-40`), `kill_switch_on()` ou fora de `in_market_hours()`.
4. Exceção engolida no `print` (stdout, não obslog; o buffer do painel não mostra).

Conflito de critério: `docs/OPERACAO-motor-executor.md:188-189` exige "≥ 1 linha `motor h01 tick` com `decidiu` ≥ 1" como condição de aceite 4, ou registro explícito de que H-01 fica sem efeito. Se o item 1 for a causa, o caminho é o registro assinado, não esperar a linha.

Heartbeat: falta um log barato que prove que o tick do laço roda independentemente de haver conta H-01. Hoje:
- `obslog "tick: usuarios=... "` (`agent.py` ~`:2783-2790`) existe, mas só dentro do ramo `in_market_hours` e SEM o modo do motor nem `_tick_em`.
- `_gravar_ultimo_tick` (`:2392`) grava kv, sem log.
- `registrar_tick` (`:2558`) só loga em falha.
Falta uma linha única, 1 por tick, em `on|sombra`, com `modo`, `tick_em`, `n_h01_candidatas` (antes do gate), `n_serverEnabled`.

Confiança: alta quanto ao gatilho do log (leitura direta); média quanto à causa em produção (depende do estado das contas, não verificável offline).

Fix mínimo proposto (não aplicado), em `_ciclo_contas_h01`, antes do `if c["contas"] > 0`:

```diff
-    if c["contas"] > 0:
-        obslog.log("agent", "motor h01 tick", level="info", modo=modo, **c)
+    if c["contas"] > 0:
+        obslog.log("agent", "motor h01 tick", level="info", modo=modo, **c)
+    else:
+        # heartbeat barato: prova que o tick rodou mesmo sem conta H-01 elegível
+        obslog.log("agent", "motor h01 tick vazio", level="info", modo=modo,
+                   candidatas=len(list_contas_protecao_h01(conn)), tick_em=str(tick_em))
```

Variante sem custo extra de varredura: guardar `candidatas` numa variável antes do `for`. Nota de custo: `list_contas_protecao_h01` varre o kv por tick; reaproveitar a lista já calculada (`contas_h01 = list_contas_protecao_h01(conn)`) em vez de chamar duas vezes. Dedupe opcional 1 vez a cada N minutos para não inundar o buffer.

Teste que provaria (descartável/novo): monkeypatch `motor_insumos.modo -> "sombra"`, kv com 1 conta `serverEnabled=true` + stop armado; chamar `asyncio.run(agent._ciclo_contas_h01(conn, None, agora))`; afirmar que `obslog.recent(cat="agent")` NÃO contém "motor h01 tick" (prova refutação de `decidiu`) e, com o fix, contém "motor h01 tick vazio". Segundo caso: conta `serverEnabled=false`, `appMode=operador`, stop armado, `peek_quote` sem cache -> linha `motor h01 tick` com `decidiu=0`, `sem_cache=1` (prova que `decidiu>=1` não é pré-condição).

## 2. Medição D-08: open/low/high = None

Onde é medido: `motor_sombra.medir_abertura` (`server/app/motor_sombra.py:268-293`), chamada por `executor._medir_abertura` (`executor.py:379-390`), que roda em `ciclo_a1` (`executor.py:464`, modo `on`) e em `sombra` (`executor.py:651`, modo `sombra`). Os campos saem de `q.get("open"|"low"|"high")` do `quotes_data` do ciclo (`motor_sombra.py:289-291`). Janela: 20 min do contínuo (`_JANELA_MIN`, `:262`).

Fonte dos campos: `brapi._map_quote` (`brapi.py:199-221`, `regularMarketOpen/DayHigh/DayLow` via `_preco_pos`, `:191-196`) e `yahoo._map_quote_row` (`yahoo.py:110-131`) e `yahoo._quote_chart` (`yahoo.py:150-161`).

Reprodução offline: com a fixture real da brapi, o pipeline completo (`brapi.fetch_quote` -> `_quote_brapi_or_raise` -> `peek_quote`) devolve `open=8.71 high=8.86 low=8.37`. O mapeamento está correto e coberto por `server/tests/test_motor_cotacao_cache.py:48-84`. Variantes `ausente`, `null` e `0` no payload dão `(None, None, None)` (fail-closed de `_preco_pos`, `brapi.py:191`).

Logo "None para todos" não é bug de mapeamento no caminho feliz. Causas possíveis, em ordem de probabilidade:

1. O `q` logado é o MARCADOR de falha, não uma cotação. `medir_abertura` aceita qualquer `dict` (`:283`, sem checar `price`). Em `candle_provider._get_quotes_exclusive_bruto` (`candle_provider.py:~735-748`) e `yahoo.get_quotes` (`yahoo.py:~182-186`) a falta de cotação vira `{"t", "price": None, "change": None, "source": "brapi", "motivo": ..., "error": ...}`, sem `open/low/high`. Se brapi e Yahoo falharam (orçamento, 401 do `/v7/quote`, rede), todos os campos saem None, para todos os ativos, juntos. Verificável na PRÓPRIA linha: se `price=None` também, é isto. Hoje a linha não carrega `motivo`, o que impede o diagnóstico.
2. Fonte efetiva = Yahoo pelo `_quote_chart`: `open` é None por desenho (`yahoo.py:159`; DECISIONS.md:25 e ADR-028 §4.1: o v8 não traz abertura) e `/v7/quote` dá 401 (DECISIONS.md:25), então `_quote_batch` falha e cai no chart. Neste caso `low`/`high` viriam preenchidos (meta). Se a linha mostra `low`/`high` preenchidos e só `open=None`, é isto.
3. brapi devolvendo `regularMarketOpen/DayHigh/DayLow` nulos ou 0 no pré-pregão/primeiros minutos (plano gratuito, atraso). `_preco_pos` descarta 0/None. Hipótese não verificável offline; o mesmo achado de 16/12 (brapi com `asOf` do fechamento anterior às 10:35) sugere que a brapi grátis fica atrasada na abertura.

Conclusão: a medição está medindo certo; o dado de entrada está vazio. Para o gate D-08 da condição (2) (`OPERACAO-motor-executor.md:180-187`) isto significa que, com open None, a R2 enfileira (sem abertura provada) e a medição não consegue provar nada.

Confiança: média-alta de que o mapeamento está correto (reprodução); baixa-média sobre qual das 3 causas ocorreu em produção (falta `price`/`fonte`/`motivo` na linha).

Fix mínimo proposto (não aplicado), em `motor_sombra.medir_abertura`, tornar a linha diagnosticável e não confundir marcador de falha com cotação:

```diff
-        obslog.log("motor", "medicao D-08 abertura", level="info", t=t, asOf=q.get("asOf"),
-                   price=q.get("price"), open=q.get("open"), low=q.get("low"), high=q.get("high"),
-                   fonte=q.get("source"), openVespera=vesperas.get(t))
+        obslog.log("motor", "medicao D-08 abertura", level="info", t=t, asOf=q.get("asOf"),
+                   price=q.get("price"), open=q.get("open"), low=q.get("low"), high=q.get("high"),
+                   fonte=q.get("source"), openVespera=vesperas.get(t),
+                   motivo=q.get("motivo"), motivoBrapi=q.get("motivoBrapi"),
+                   fallback=q.get("fallback"), chaves=",".join(sorted(q))[:80])
```

Se a causa for a 2 (Yahoo sem `open`), o menor fix funcional é aceitar o gap: o `open` do Yahoo só existe na série (1º candle 5m do dia, como já prevê ADR-028 §4.1); trazê-lo exigiria a série intraday já buscada pela passada `intraday` (`agent.py` ~`:2560+`) e vira mudança de comportamento do motor (fora do escopo do diagnóstico).

Teste que provaria: (a) `medir_abertura` com `quotes_data={"X": {"t":"X","price":None,"source":"brapi","motivo":"orcamento"}}` deve logar `motivo=orcamento` (com o fix) e `price=None`; (b) cotação brapi da fixture deve logar `open=8.71`; (c) cotação `yahoo._quote_chart` mock deve logar `open=None low=8.37 high=8.86`. Isso separa as 3 causas sem produção.

## 3. `BLOQUEIO` por `lastro` em PETR3/BBDC3

Resposta: lastro = ações da posição travadas como cobertura de CALL vendida (campo `qtyTravada` da posição, abatido por `store.qty_livre`), mais o caso defensivo de opção vendida ilegível. O bloqueio é correto por desenho (D-09). Não é bug; porém gera uma divergência de política conhecida com o legado.

Evidência:
- `store.qty_livre(pos) = max(0, qty - qtyTravada)` (`store.py:984-1001`); `qtyTravada` é criado pela venda coberta (`store.py:1396-1460`, `sell_covered_call`-like, "trava" no lastro) e liberado no fechamento (`store.py:1483-1511`).
- Caminho 1, posição: `montar_ordens` bloqueia stop e alvo quando `qty_livre(pos) < qtd` (`executor_estado.py:143-145`), onde `qtd = pos.qty` (a ordem de saída é da posição inteira). Qualquer `qtyTravada > 0` basta.
- Caminho 2, opção ilegível: `montar_posicoes_opcao` marca o subjacente como bloqueado quando uma CALL vendida tem campo ilegível (`executor_estado.py:~214-221`), e `decidir_escopo` converte em `bloqueio lastro` (`executor_estado.py:598-604`).
- Caminho 3, política: `politica_a1` devolve `"lastro"` para decisão EXECUTAR com `qty_livre < qtd` (`executor.py:363-365`; espelho em `:127`).
- Registro: `motor_sombra.comparar` gera linha `acao_motor="BLOQUEIO"`, `motivo_motor="lastro"` quando há bloqueio sem decisão (`motor_sombra.py:~203-206`). Não diverge se o legado também não executou.
- Documentado como limitação: `docs/OPERACAO-motor-executor.md:299-301` (D-09: "stop/alvo da ação com CALL vendida aberta bloqueia a saída inteira e avisa").

Ponto de atenção real (divergência motor x legado): o legado só bloqueia quando `livre <= 0` (`agent.py:1769-1772`) e, com lastro parcial, vende a parte livre; o motor bloqueia a posição INTEIRA com qualquer `qtyTravada > 0` (`executor_estado.py:143`). Isto produz o rótulo esperado `d09_call_vendida` (`motor_sombra.py:149-151`, legado executou e motor não). Se PETR3/BBDC3 mostram `BLOQUEIO lastro` com `executou_legado=1`, é esse caso: aceito por desenho (D-09), mas significa que no `on` a parte livre fica SEM stop/alvo. Se mostram `executou_legado=0`, é concordância total e não há nada a corrigir.

Para distinguir o caminho 1 do 2 em produção, olhar `obslog` "opcao vendida ilegivel; subjacente bloqueado" (`executor_estado.py` ~`:218`): presente = dado de opção corrompido (bug de dado, não de motor); ausente = trava legítima de CALL coberta.

Confiança: alta (por desenho); média na atribuição ao caminho 1 vs 2 para esses dois tickers (depende do dado da conta).

Fix mínimo proposto (não aplicado). Nenhum fix de código é necessário para correção. Para auditabilidade, incluir a quantidade na linha de bloqueio:

```diff
 def _bloqueio(pos, marco, motivo):
-    return {"t": pos.get("t"), "marco": marco, "motivo": motivo}
+    return {"t": pos.get("t"), "marco": marco, "motivo": motivo,
+            "qty": pos.get("qty"), "qtyTravada": pos.get("qtyTravada")}
```

(`motor_sombra.comparar` já ignora chaves extras: consome `b.get("t"), b.get("marco"), b.get("motivo")` em `:102-103`.) A decisão de produto "lastro parcial: vender só a parte livre" é do Alex (mudaria o motor para ordem parcial, e o CLAUDE.md fixa tudo-ou-nada; `store.sell` rejeita inteira); não propor sem decisão.

Teste que provaria: posição `{"t":"PETR3","qty":200,"qtyTravada":100,"stop":10}` com `par.rules.stop=True`: `executor_estado.montar_ordens` deve devolver `ordens=[]` e `bloqueios=[{"t":"PETR3","marco":"stop","motivo":"lastro"}]`; com `qtyTravada=0`, uma ordem. Segundo teste de comparação: `comparar` com bloqueio `lastro` + legado `executou=True` deve rotular `d09_call_vendida`; com legado `executou=False` deve gravar `divergente=False`.

## Lista priorizada

1. (Alta) Confirmar no estado da conta de produção se ela tem `serverEnabled=true`. Se sim, `motor h01 tick` nunca aparece por desenho e a condição 4 do runbook (`OPERACAO-motor-executor.md:188`) deve ser fechada pelo registro assinado "H-01 sem efeito", não pela linha.
2. (Alta) Adicionar o heartbeat `motor h01 tick vazio` (ou equivalente) para provar o tick sem depender de conta H-01. Baixo custo, zero efeito na carteira.
3. (Média) Enriquecer `medicao D-08 abertura` com `motivo`, `motivoBrapi`, `fallback`, `chaves`, e não medir marcador de falha como cotação. Hoje `open/low/high=None` é indistinguível entre "brapi falhou nas duas fontes", "Yahoo chart sem open" e "brapi com campos nulos". Pré-requisito para o gate D-08 da condição (2).
4. (Média) Ler as linhas de 17 e 18/12 já existentes: `price=None` => causa 1 (sem cotação); `low/high` preenchidos e `open=None` => causa 2 (Yahoo chart); `fonte=brapi` com `price` preenchido e os três None => causa 3 (brapi sem campos de abertura).
5. (Baixa) `BLOQUEIO lastro` em PETR3/BBDC3: sem ação. Registrar que, com lastro parcial, o `on` deixa a parte livre sem stop/alvo (D-09) e que o rótulo `d09_call_vendida` é o esperado. Incluir `qty`/`qtyTravada` no registro do bloqueio para auditoria.
