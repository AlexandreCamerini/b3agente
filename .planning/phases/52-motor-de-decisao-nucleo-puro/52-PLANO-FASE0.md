# Motor de Decisão de Ordens: Fase 0 (recon) e plano

## Context

O incidente da conta do Alex (30/11 a 11/12) teve seis sintomas:
- stops sem proteção;
- venda RENT3 a 27,16, que é o fechamento da véspera;
- venda MGLU3 a 9,85 fora da faixa do mercado;
- vencimento registrado como "COMPRA a 0,00" às 10:00;
- risco de call descoberta;
- salvar stop/alvo levando de 8 a 13 s.

O pedido é um motor de decisão puro e determinístico, `decidir(estado, cotacoes, relogio, calendario) -> list[Decisao]`, com o loop do agente como executor único. A entrega é em 5 fases, parando ao fim de cada uma.

Esta Fase 0 foi feita por 7 exploradores read-only e 1 verificador adversarial (Opus). Relatórios completos em `/private/tmp/claude-501/s/837007877811/scratchpad/recon-*.md`. Nada foi editado.

**Condição de parada atingida:** há mais de 3 caminhos de execução. Também há regras que exigem mudar ADR vigente. Por isso o plano termina em decisões suas, não em execução.

## 1. Premissas do prompt corrigidas pelo código

| Premissa | O que o código mostra |
|---|---|
| `POST /api/carteira-stopalvo` executa e busca cotação síncrona (8–13 s) | Não executa nada. É análise de IA (`main.py:2766-2850`, `llm.analyze_carteira` em :2832) e os 8–13 s são da LLM. Quem grava o stop é `PUT /api/position/{t}` (`main.py:3227`), que dispara `_disparar_ciclo_imediato` (:3282). Esse ciclo vendeu MGLU3. |
| MGLU3 saiu "pelo valor do stop" | Nenhuma linha vende ao preço do gatilho. `store.sell` usa o `price` da cotação do ciclo (`agent.py:1535`, `store.py:1033-1038`). 9,85 é a cotação (cache ou fallback) que o ciclo leu. O PUT valida contra outra leitura (`get_quote`, ou o fechamento do snapshot se ela falhar, `main.py:3250-3268`). Os dois leem o cache com orçamentos e fallbacks diferentes (`candle_provider.py:485/644`). |
| 12× PUT → 404 | É o outbox web (`sync.js:46-62`): flush sem lock e timeout de 15 s enfileiram reenvios. Depois da venda, cada reenvio vira 404 (`main.py:3237`). No iPhone com sessão não há outbox (`persistence.js:2128`). |
| Loop parado até 10/12 12:41 | Não provado. A linha `tick` só passou a existir no commit 3c264678 (PR #64), e antes o caminho normal não logava (`agent.py:2108-2110`). O `/api/cycle` do app aberto executa sem `serverEnabled` (N2). Quem decide se o laço estava vivo é o `agentHeartbeat` no kv. |
| Call descoberta (incidente 5) | Não reproduzível no código atual: `store.sell` vende só `qty_livre` (`store.py:1010-1035`). O risco real é a gravação não atômica: `qtyTravada` e `optionPositions` são commits separados. |
| ADR-021 "Semântica de ordens" | O número 021 está ocupado (`021-ponte-gatilho-put.md`). O próximo livre é **028**. |
| Harness do PR #71 roda T1–T4 | O harness (`server/app/signal_replay.py:208-377`, `scripts/backtest_reconciliado.py`, commits 0e18cd3e e 86fe8916; o 03a851c0 é só build) usa candle **diário**. Ele reimplementa a gestão e não chama `agent`/`store`, então não exercita nenhum incidente. T1–T4 precisam do ciclo real com getters injetados, mais um checador novo de faixa mín–máx. |
| b-mcp importa o núcleo | b-mcp é `~/dev/MCP`, repo separado em Python 3.13 e sem pyproject. O borisv2 não é pacote (`app` com imports relativos). Fase 5 exige que o núcleo nasça como pacote autônomo. |

## 2. Mapa arquivo → função dos caminhos que gravam execução

Gatilhos que rodam o mesmo código:
- scheduler `agent.py:2139`;
- `POST /api/cycle` `main.py:5719`;
- `run-now` `main.py:5888`;
- ciclo imediato `main.py:5675`, chamado de buy, sell, PUT position, collar e lastreadas.

Todos passam por `run_cycle_for` → `_run_cycle_inner` (`agent.py:1076/1323`).

**Decisão automática no servidor:**

| # | O quê | Decide | Grava | Preço |
|---|---|---|---|---|
| A1 | stop/alvo de ação | `_gatilho_saida` `agent.py:1130`, chamado em :1459 | `store.sell` `agent.py:1535` | cotação do ciclo, sem `as_of` |
| A2 | stop/alvo de opção legada | `agent.py:815-821` | `store.sell_option` :838 | `lastPrice` |
| A3 | vencimento legado | `agent.py:788` | `store.close_option_vencida` `store.py:1208` | `underlyingPrice` |
| A4 | vencimento lastreada ("COMPRA a 0,00") | `agent.py:752-758` | `store.liquidar_lastreada_vencida` `store.py:1607/1680` | `underlyingPrice` |
| A5 | entrada automática | `agent.py:873-990` | `store.buy` :989 | `fechamento15m` |
| P1 | ordem pendente na abertura | `pending_orders.executar_pendentes` :230, chamado em `agent.py:2032` | `store.buy`/`sell` :321/:349 | cotação do ciclo, sem idade |

**Espelho do cliente:** `deviceStore.cycle` (`persistence.js:2201`) refaz A1–A4 localmente (:2275, :2403, :2386, :2343). Só roda sem sessão. O login é obrigatório, mas o código existe e diverge do servidor.

**Manuais**, fora do motor: `/api/buy`, `/api/sell`, opções e lastreadas/collar (`main.py:2886/3111/3362/3424/4646/4830/4921`).

**Contador `executadas=`:** `LAST_RUN` (`agent.py:2106/2141/2166-2171`) soma `executed` de :759, :793, :839, :991 e :1580. Ele não conta pendentes nem usuários pulados.

**Cotação:** `candle_provider.get_quotes_exclusive` (:663) usa `brapi.quote_cached`, com TTL de 300 s, ×3 se degradado. O fallback é Yahoo (`regularMarketPrice`). `_map_quote` (`brapi.py:189`, `yahoo.py:101/130`) descarta `regularMarketTime`/`marketState`/`open`/`high`/`low`. O portão é só o relógio: `pregao.in_market_hours`, abertura 10:00 (`pregao.py:33/144`).

**Persistência:**
- kv JSON, 1 commit por `kv_set` (`db.py:452-459`); `sell` faz 3 commits e `liquidar_lastreada` faz 4.
- Não há BEGIN/COMMIT nem idempotência.
- `_CYCLE_BUSY` (`agent.py:1088`) só existe em memória.
- `ORDER_LOCK` não cobre o ciclo (`agent.py:1553`).
- `history` não tem id, nem `as_of`, nem fonte da cotação.

## 3. Divergências com R1–R9

| Regra | Hoje | Gap |
|---|---|---|
| R1 frescor | só relógio; cotação sem `as_of`/sessão | total: reter `regularMarketTime`/`marketState` nos mapeadores; ENFILEIRAR se cotação velha ou sem negócio hoje |
| R2 gap | executa na cotação do ciclo; sem `open` | sem preço de abertura no tick; precisa `regularMarketOpen` ou 1º candle 5m |
| R3 pior preço | vende na cotação (≤ stop), coerente por acaso | formalizar `min(gatilho, último)` para stop de venda; nunca acima do último negócio |
| R4 stop do lado errado → 422 | `validar_marcos` recusa com **400**, contra cotação possivelmente velha/fallback; PUT dispara ciclo | trocar para 422 com sugestão; PUT não dispara execução; validar contra cotação com `as_of` |
| R5 atraso | nenhuma marcação | `atrasada`/`hora_gatilho` reconstruída de candles 5m |
| R6 perna vinculada | bloqueia se 100% travada; recompra só manual; não atômica | função de store atômica estilo `abrir_collar` (ADR-026), aditando ADR-023/026 |
| R7 vencimento | liquida às 10:00, recompra sintética pelo intrínseco, sem atribuição (ADR-023 D1/D2); consome `maxOpsDia` | após fechamento; ATRIBUIÇÃO contradiz ADR-023 → adendo + juiz |
| R8 idempotência | inexistente | chave por (ordem, sessão, regra); tabela `execucoes` com UNIQUE |
| R9 watchdog | heartbeat existe, consumo passivo; `/api/health` estático; snapshot falha = warn; exceções em `print` | health degradado, ERROR, push admin (reusar `_push_admin` do kill-switch `agent.py:389-487`) |

## 4. Arquitetura recomendada

- **Núcleo:** pacote autônomo `server/boris_engine/`, irmão de `app/`. Sem I/O e sem import de `app`, com `pyproject.toml` mínimo. Assim o MCP instala por git subdirectory, ou vendoriza com teste de paridade. `app` importa `boris_engine`.
  - `tipos.py`: dataclasses `Cotacao`/`Ordem`/`Decisao`/`Execucao`, enums.
  - `regras.py`: R1–R8 como funções puras com `regra_id` e `VERSAO_MOTOR`.
  - `decidir.py`: a função `decidir`.
  - `calendario.py`: interface; a implementação de runtime vem de `app/pregao.py`.
  - `idempotencia.py`: chave determinística.
- **Executor único:** o `scheduler_loop` aplica as `Decisao`s, numa transação SQLite por decisão. Para isso, `db.kv_set(commit=False)` + `BEGIN IMMEDIATE` em `store.aplicar_execucao(...)`. A tabela nova `execucoes` (aditiva, UNIQUE em `user_id` + `idem_key`) fica ao lado de `history`.
  - `/api/cycle`, `run-now` e o ciclo imediato passam a só **acordar** o loop (`asyncio.Event`), sem executar. Isso fecha N2, a corrida e a duplicação.
  - `PUT /api/position` vira validar (422) e persistir, sem ciclo, respondendo em menos de 1 s.
- **Fonte:** os mapeadores `brapi._map_quote`/`yahoo._map_quote_row`/`_quote_chart` passam a reter `as_of`, `marketState`, `open`, `high` e `low`, de forma aditiva. O `get_quotes_exclusive` expõe `Cotacao`. Não se cria fonte paralela (ADR-020).
- **Calendário:** ver a decisão Q3.
- **ADR-028 "Semântica de ordens":** matriz situação × LEAN × Nautilus × B3 × regra adotada, citando arquivo e função dos repos. Itens sem fonte oficial da B3 ficam `[a confirmar]` e seguem a regra conservadora.

## Decisões provisórias

O hook de sessão autônoma bloqueou as perguntas. Para cada ponto, escolhi a opção mais conservadora e reversível. Depois da aprovação elas vão para `DECISIONS.md`, e você pode trocar qualquer uma.

- **Q1 Executor × `serverEnabled`.** O loop passa a executar stop/alvo para toda conta em Modo Operador que tenha marcos, independentemente de `serverEnabled`. Esse campo passa a controlar só a entrada automática (A5).
  - Motivo: ninguém perde a proteção que hoje vem do app aberto (N2).
- **Q2 Limiar do R1.** Vira parâmetro `B3_MOTOR_MAX_IDADE_COTACAO_S`, com default de 900 s (a regra do prompt). Toda execução grava a idade da cotação e a fonte.
  - Fora do limiar, a decisão é ENFILEIRAR e o usuário recebe o push "não executado" do nex, com o motivo novo `cotacao_atrasada`.
  - Motivo: a regra mais conservadora sem fonte oficial. Revisar depois de medir o atraso da brapi grátis num pregão, porque com 900 s tudo o que vier do Yahoo fica enfileirado.
- **Q3 Calendário.** O runtime continua em `pregao.py`, com meio-pregão e abertura tardia acrescentados. `exchange_calendars` entra só em `requirements-dev.txt`, como oráculo de um guardião.
  - Motivo: não leva pandas nem numpy para produção, é reversível e o T8 continua coberto.
  - Isto ajusta uma decisão travada; registro no ADR-028.
- **Q4 Quick 0.5 antes de segunda.** Sim. O código fica num branch novo; deploy e merge ficam com você.
  - Motivo: impede que RENT3 e o vencimento às 10:00 se repitam sem esperar as 5 fases.

## 5. Fases ajustadas

0.5. **(Opcional, Q2) Quick de segurança antes de segunda 14/12**, só backend. Usa `/gsd-quick`, com bump manual de `SERVER_BUILD_ID`.
- R1 mínimo: não executar A1/P1 com cotação sem `as_of` do pregão corrente.
- R7 mínimo: A3/A4 só depois de `pregao.FECHAMENTO`.
- `/api/health` com `lacoVivo`.
- Guardiões a atualizar com nota: `test_execucao_fora_pregao.py:343` (test_v4).

1. **Núcleo puro e casos de referência:** `server/boris_engine/` e `server/tests/engine/`.
- T1, T2, T6 e T8 entram puros.
- T3 e T5 entram com relógio e estado sintéticos.
- T4 entra só como decisão; a mecânica fica na Fase 3.
- Cobertura ≥ 90% (`pytest --cov`).
- Oráculo Nautilus: timebox de 1 dia, em `server/requirements-dev.txt` novo. Se exceder, uso casos à mão e reporto.

2. **Integração:**
- A1, A2, A5 e P1 passam a decidir via `decidir` no loop.
- Gatilhos HTTP só acordam o loop.
- PUT sem ciclo.
- A grep de prova: `rg -n "store\.(buy|sell|sell_option|close_option_vencida|liquidar_lastreada_vencida)\(" server/app` só pode achar o executor e as rotas manuais.
- Guardiões reconciliados com nota.
- Remoção do `deviceStore.cycle` local, que exige build iOS; ver Q1.

3. **Opções:** R6 e R7, com juiz Opus com veto. O adendo ao ADR-023/026 é registrado no ADR-028.

4. **Observabilidade:**
- R9.
- `execucoes` exposta em `public_state` (aditivo).
- Rótulos `STOP`, `STOP_MÓVEL`, `ALVO`, `VENCIMENTO`, `ATRIBUIÇÃO` e `ZERAGEM`, com paridade `deviceStore`↔`serverStore`.

5. **MCP read-only:** em `~/dev/MCP`, `simular_ordem`, `explicar_execucao` e `checar_frescor` importam `boris_engine`, sem nenhuma escrita.

## Verificação

- Por fase:
  - `server/.venv/bin/python -m pytest server/tests/engine -q --cov=boris_engine`;
  - os guardiões tocados;
  - suíte canônica `bash scripts/executar.sh --testes`, uma vez por fase, rodada pelo orquestrador.
- Checador de faixa novo sobre candles 5m fixture de RENT3, VIVT3, WEGE3 e MGLU3 de 01/12 a 11/12. A janela de 5m do Yahoo é ~1 mês: 01/12 some perto do fim de dezembro. **A captura é a primeira ação depois da aprovação.**
- A grep de prova do executor único entra no relatório.
- Nada de deploy, nem SQLite de produção, nem mudança em `B3_OPTIONS_PROVIDER`.

## Primeiras ações depois da aprovação, em ordem

1. Capturar as fixtures de 5m de RENT3, VIVT3, WEGE3 e MGLU3 de 01/12 a 11/12. É urgente por causa da janela do Yahoo.
2. Pré-condição de R1 e R2: num payload cru de brapi e Yahoo, salvo como fixture e sem token no comando, confirmar se `regularMarketTime`, `marketState` e `regularMarketOpen` existem e o que valem antes do primeiro negócio. Sem esses campos, R1 e R2 não se implementam nessa fonte, e a quick 0.5 depende disso.
3. Coordenar com a sessão [Nova mecânica de decisão do Operador](#local_9ec3339a-813c-4a17-ada6-d417f7bdac05), que ainda espera "A+D": avisar via SendMessage que este trabalho a substitui e fixar um único número de fase (52), para as duas não o reivindicarem.
4. Abrir um branch novo a partir da main pós-#74 e entrar via GSD: `/gsd-quick` para a 0.5, `/gsd-phase` e `/gsd-plan-phase` para as Fases 1 a 5.

## Riscos e ajustes técnicos já incorporados

- **"Acordar o loop" fura o gate `intervalMin`/`LAST_USER_RUN` daquele usuário** (`agent.py:2126-2135`). Sem isso, um PUT ou buy fica até 15 min sem efeito.
- **Nautilus:** antes do timebox de 1 dia, verificar se há wheel para Python 3.14 (venv local). Se não houver, usar uma venv lateral 3.12 ou 3.13; se ainda assim custar caro, ir direto para os casos escritos à mão.
- **R4, de 400 para 422:** os guardiões da Fase 50 (`validar_marcos`) e o front podem checar o 400. Reconciliar com nota datada.
- **O vencimento consome `maxOpsDia`** (`agent.py:760/794`) e pode barrar um stop no mesmo dia. Ele sai do teto na Fase 3, o que toca a D2 do `plano-operador-entrada-e-modos.md`.
- **ADR-016 Adendo 8 está "Proposto",** não vigente. R2/R3 seguem a regra dele (gap sai na abertura), sem depender da aprovação.
- **ATRIBUIÇÃO (R7) contradiz o ADR-023 D1/D2,** o que é gatilho explícito de parada. Ela fica para a Fase 3, com o juiz de opções. Até lá vale a recompra sintética pelo intrínseco, mas só depois do fechamento.
- O espelho `deviceStore.cycle` só sai com build iOS, numa fase futura.

## Dados de produção que fecham hipóteses (você confere no app/Railway; eu não toco no SQLite)

- Diário do Operador:
  - `fonte`/`fallback` das vendas RENT3 (11/12 10:05) e MGLU3 (04/12 12:31);
  - `origem`, se foi `pendente` ou `automatico`.
- `agentHeartbeat` (`/observabilidade`) entre 30/11 e 10/12: o laço estava vivo?
