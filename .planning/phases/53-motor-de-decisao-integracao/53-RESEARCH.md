# Phase 53: Motor de Decisão — Fase 2: integração - Research

**Researched:** 2026-12-12 (sábado; mercado fechado)
**Domain:** integração de um motor puro (`boris_engine`) a um loop assíncrono FastAPI + SQLite (kv JSON) já em produção; sem biblioteca nova
**Confidence:** HIGH sobre o código lido (arquivo:linha de hoje); MEDIUM sobre o comportamento dos provedores no pregão (não medido); LOW sobre o efeito de trocar env no Railway (`[ASSUMED]`)

Proveniência: `[VERIFIED: código]` = linha lida/executada nesta sessão no worktree `great-bhabha-8c8a06` (branch `claude/motor-fase2-integracao`, HEAD `7682b06c`). `[ASSUMED]` = conhecimento não verificado. Toda afirmação sem tag explícita é `[VERIFIED: código]`.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

#### Travadas antes desta fase (não reabrir)
Fonte: `DECISIONS.md` 2026-12-12 e ADR-028 §7/§7.1.
- **H-01 (Q1):** stop/alvo rodam no servidor para toda conta em Modo Operador
  com marcos, com ou sem `serverEnabled`; o flag controla só a entrada
  automática (A5).
- **H-02 (Q2):** idade máxima da cotação 900 s (`B3_MOTOR_MAX_IDADE_COTACAO_S`,
  já lida ao vivo por `app/frescor.py`). Toda execução grava a idade real e a
  fonte da cotação usada.
- **H-03 (A9):** salvar stop/alvo sem cotação válida não recusa (sem 409): valida
  só a geometria, grava com a marca "não validado contra cotação" e revalida no
  1º ciclo com cotação válida; stop já do lado errado → avisa e NÃO executa.
  Preserva "stop/alvo nunca são vetados".
- **H-04 (R4):** stop do lado errado contra cotação válida → 422 com sugestão de
  vender a mercado; nunca execução implícita.
- **H-05 (calendário):** `app.pregao` é a fonte de runtime, injetada em
  `decidir(…, calendario)`; `boris_engine/calendario.py` é referência de teste,
  com guardião da grade completa contra `app.pregao` na janela de vigências.
- **H-06 (corte do vencimento):** fim do call + 60 min; o padrão
  `corte_vencimento=time(18, 0)` de `decidir` deixa de valer (o executor passa o
  corte derivado de `app.pregao`).
- **H-07:** `deviceStore.cycle` fica; sem remoção nesta fase.
- **H-08:** R7 estrita (sem "≥"); watchdog 750 s e `saude_laco` delegando ao
  motor são Fase 4; ATRIBUIÇÃO e R6 atômica são Fase 3.

#### Ativação e rollback (confirmada)
- **D-01:** chave operacional `B3_MOTOR_EXECUTOR` lida ao vivo (mesmo padrão da
  válvula de `frescor.max_idade_s`), com três valores:
  - `off` (padrão, e valor do deploy): produção idêntica a F10-20261212-01. Só
    mudanças aditivas e inertes ficam ativas (campos novos nos mapeadores de
    cotação, tabela nova vazia).
  - `sombra`: o legado executa como hoje; no MESMO tick e com os MESMOS insumos o
    loop chama `decidir` e grava a decisão do motor numa trilha de sombra, sem
    tocar carteira, caixa ou `history`. Divergência legado × motor (executou ×
    não executou, preço diferente) vira log `WARNING` com os dois lados.
  - `on`: o motor executa A1; o caminho legado de A1 não roda.
  - Valor inválido → `off` com log `ERROR` (fail-closed).
- **D-02:** rollback = trocar a env no Railway para `off`, sem deploy. Virada
  `off → sombra → on` é decisão do Alex. Critério proposto para ir a `on`: pelo
  menos 2 pregões completos em `sombra` sem divergência não explicada, revisada
  pelo Alex. A segunda, 14/12, roda em `off` (baseline), então nada desta fase
  vai ao ar antes do fim desse pregão.
- **D-03:** o código legado de A1 NÃO é apagado nesta fase: fica atrás de
  `modo != "on"`. A remoção (e a grep de prova na forma estrita do prompt) vira
  tarefa de limpeza depois de N pregões em `on`. Nesta fase a prova é: com
  `on`, nenhuma venda de stop/alvo de ação sai fora de `executor.aplicar`
  (teste de integração com getter espião + grep com lista de exceções
  nominada). Divergência consciente do prompt de origem ("remover os caminhos
  duplicados"), registrada.

#### Quais caminhos migram (confirmada)
- **D-04:** só A1 (stop e alvo de ação, `_gatilho_saida` + `store.sell` no
  `_run_cycle_inner`) passa a decidir via `decidir` nesta fase. Ficam como
  estão, todos já só no loop e já com o portão de frescor da quick 0.5:
  - A5 entrada automática e P1 ordens pendentes na abertura: o motor não tem
    tipo de ENTRADA nem de ordem a mercado; trazê-los exige estender o contrato
    e subir `VERSAO_MOTOR`. Fora desta fase.
  - A2 stop/alvo de opção legada, A3/A4 vencimento: Fase 3 (opções com juiz).
  A lista de exceções da grep (D-03) nomeia exatamente esses sítios e as rotas
  manuais (`/api/buy`, `/api/sell`, opções, lastreadas, collar).

#### Trailing e alvo dinâmico (confirmada)
- **D-05:** o cálculo continua no `app` (`nivel_trailing`, gestão padrão,
  `avaliar_alvo_dinamico`, ADR-016), rodando no loop ANTES de montar as
  `Ordem`s. Cada catraca que grava stop (ou extensão de alvo) regrava também a
  vigência do gatilho (`criada_em`, contrato A2 do ADR-028) com o instante da
  gravação. O motor recebe o gatilho já catracado e não muda: sem bump de
  `VERSAO_MOTOR` por causa disso. O alvo dinâmico decide estender antes do
  `decidir`, preservando a semântica de hoje (estende em vez de vender).

#### Gatilhos HTTP e PUT (confirmada)
- **D-06:** com `on`, `/api/cycle`, `/api/agent/run-now` e o ciclo imediato de
  buy/sell/PUT/collar/lastreadas só acordam o loop daquele usuário
  (`asyncio.Event` por escopo), furando o gate `intervalMin`/`LAST_USER_RUN` uma
  vez. Meta: o loop processa o usuário em até 5 s após o pedido. Formato das
  respostas preservado (o `deviceStore` com sessão adota a carteira devolvida
  por `/api/cycle`): `executed` passa a 0 e entra o campo aditivo
  `acordado: true`; `run-now` mantém a mensagem "ciclo iniciado". Com `off` e
  `sombra`, comportamento de hoje.
- **D-07:** com `on`, `PUT /api/position/{t}` não busca cotação na rede: usa só
  a cotação já em cache. Cache fresco (R1) → `validar_ordem_ao_salvar`; lado
  errado → 422 com sugestão. Cache ausente ou velho → grava com a marca "não
  validado" (H-03). Geometria impossível continua 400 via `setups.validar_marcos`
  (Fase 50, D-11/D-12); 422 é só para o lado errado contra cotação válida.
  Sempre regrava `criada_em` quando o gatilho muda. Resposta < 1 s, provada por
  teste com getter de rede que falha se chamado.

#### Insumos da cotação e persistência (confirmada)
- **D-08:** zero requisição nova à brapi ou ao Yahoo (orçamento de 15k/mês,
  ADR-010 decisão 3). `abertura`, `minima` e `maxima` saem dos campos que o
  payload já traz, retidos de forma aditiva nos mapeadores (`asOf` já retido
  desde a quick 0.5). Evidência: `server/tests/engine/fixtures/quotes_raw/brapi_MGLU3_pos_fechamento_2026-12-11.json`
  tem `regularMarketOpen`, `regularMarketDayHigh` e `regularMarketDayLow`; o
  `yahoo_chart_MGLU3_pos_fechamento_2026-12-11.json` traz
  `regularMarketDayHigh/Low` no `meta` e abertura só na série. **A confirmar
  pelo researcher:** a captura é pós-fechamento; o valor desses campos antes do
  1º negócio e logo após a abertura não foi medido. Sem abertura provada (A1 do
  ADR-028), a R2 ENFILEIRA (fail-closed); no fallback Yahoo isso é o caso
  normal. `sessao` vem de `app.pregao` sobre o `as_of`; `houve_negocio_no_dia`
  = `as_of` no pregão corrente dentro do contínuo. `candles5m` não são buscados
  nesta fase: R5 executa no 1º tick válido com `atrasada=True` e
  `hora_gatilho=None` com motivo. A série 5m truncada do Yahoo no inverno
  (17:00–17:55) leva, pela idade, a ENFILEIRAR: aceito.

#### Venda coberta em A1 (confirmada)
- **D-09:** o executor SEMPRE preenche `EstadoMotor.posicoes_opcao` com as CALLs
  vendidas abertas e NUNCA preenche `perna_vinculada_id` nesta fase. Efeito
  (A6 do ADR-028): em `on`, stop/alvo de ação com CALL vendida aberta sobre o
  subjacente BLOQUEIA a saída inteira, e o usuário recebe o push
  "lastro travado / não executado" da quick 261211-nex. Motivo: não passar as
  opções faria o motor mandar vender a posição inteira, recriando o incidente 5
  (call descoberta). **Trade-off para o Alex:** hoje o legado vende a parte livre
  (`qty_livre`); com D-09 essa parte livre perde a proteção automática até a
  Fase 3. A alternativa é estender `Ordem` para a quantidade livre e subir
  `VERSAO_MOTOR` já nesta fase.
- Nesta fase o `EstadoMotor` não leva ordens VENCIMENTO (A3/A4 ficam no legado):
  o corte de H-06 só volta a importar na Fase 3.

#### Modo sombra: divergências esperadas e isolamento (confirmada, parte de D-01/D-02)
- Divergências conhecidas antes de qualquer pregão, que NÃO contam contra o
  critério de virada da D-02 (ficam rotuladas na trilha de sombra):
  1. Conta em Modo Operador com marcos e sem `serverEnabled` (H-01): o motor
     decide no servidor; o legado do servidor não roda para ela.
  2. Ação com CALL vendida aberta (D-09): o motor bloqueia; o legado vende a
     parte livre.
  3. Cotação que o legado aceita e o motor recusa por R2 sem abertura provada
     (D-08).
- A trilha de sombra NUNCA grava as chaves R8 que o modo `on` lê
  (`chaves_executadas`): armazenamento separado. Sem isso, virar para `on` no
  meio do pregão pularia ordens dadas como já executadas.

### Claude's Discretion
- Forma da persistência: tabela aditiva `execucoes` com UNIQUE
  (`user_id`, `chave_idempotencia`), todos os campos de `Execucao` mais idade da
  cotação, fonte e modo; gravada na mesma transação que a carteira
  (`BEGIN IMMEDIATE`, `db.kv_set` sem commit próprio). Trilha de sombra em
  tabela ou campo `modo` separado, à escolha do planner, desde que nunca toque
  carteira. Entrada em `history` continua como hoje, com campos aditivos
  (`regra_id`, `execucao_id`). Migração reversível.
- Push "não executado" para ENFILEIRAR por cotação atrasada: reusar o mecanismo
  da quick 261211-nex (1× por ticker/marco/motivo por dia BRT).
- Cancelamento de saídas irmãs (A13 do ADR-028) ao executar uma saída da mesma
  posição.
- Nome do módulo executor e onde mora (`app/executor.py` sugerido).

### Deferred Ideas (OUT OF SCOPE)
- Remoção do código legado de A1 e grep estrita do prompt, depois de N pregões em `on` (limpeza pós-virada).
- A5 entrada automática e P1 ordens pendentes pelo motor (contrato com tipo de entrada/mercado e bump de `VERSAO_MOTOR`).
- Busca de `candles5m` no tick para reconstruir `hora_gatilho` da R5 (custo de orçamento a medir).
- A2, A3/A4, R6 atômica, ATRIBUIÇÃO × ADR-023: Fase 3.
- `execucoes` na API, rótulos de evento, watchdog único 750 s: Fase 4.
- Revisão dos 900 s com a idade medida em 1–2 pregões (H-02).
</user_constraints>

<phase_requirements>
## Phase Requirements

Não há REQ-IDs mapeados para a Fase 53 (`phase_req_ids: null`). A cobertura é por decisão D-xx/H-xx; a tabela da seção "Cobertura das decisões" (no fim) mapeia cada D-xx ao achado de pesquisa que a viabiliza.
</phase_requirements>

## Summary

O código de hoje comporta a integração sem mudar o contrato do motor, mas a pesquisa encontrou **18 riscos/armadilhas que o CONTEXT não explicita e que mudam o desenho** (seção "Riscos e armadilhas", R-01..R-18). Os três mais caros se ignorados: (1) o scheduler e as rotas `async def` compartilham UMA conexão SQLite (mesma thread do event loop), então a transação do executor não pode ter nenhum `await` entre `BEGIN IMMEDIATE` e `COMMIT`, senão o `kv_set` (que dá `commit()` próprio, `db.py:459`) de qualquer handler comita a meio-transação; (2) com `intervalMin` padrão de 15 min (`agent.py:1151`) e `limiar_lacuna_s=600` do motor, um `ultimo_tick_em` por usuário marcaria TODA execução como R5 `atrasada`, e a correção óbvia (A1 a cada 300 s) estoura o orçamento da brapi (~20 mil req/mês com 10 tickers vs 15 mil do app) — decisão do Alex (R-03); (3) com CALL vendida aberta e cotação FRESCA da call, `decidir` NÃO bloqueia: emite EXECUTAR da ação + perna R6 de recompra (`decidir.py:271-303`); a D-09 só bloqueia porque o executor nunca passa cotação de opção em `cotacoes` — e isso precisa de uma recusa explícita como cinto.

O trabalho se decompõe em: base aditiva inerte (mapeadores, tabelas, `kv_set(commit=False)`, calendário-adaptador, `modo()`), executor puro-ish + transação, integração no loop atrás de `modo` (sombra e on), acordar-por-escopo + rotas, PUT em `on`, e fechamento (replay T1/T2/T3, grep de prova, guardiões). Tudo em `off` fica byte-idêntico em comportamento; os guardiões de fonte que contam texto em `agent.py`/`main.py` (R-11) são o risco real de "off não fica verde".

**Primary recommendation:** implementar `app/executor.py` (+ `app/calendario_pregao.py`) e ligar em `agent._run_cycle_inner`/`scheduler_loop`/`main._ciclo_com_push`/`PUT /api/position` SEMPRE por ramo `modo()`, mantendo literais de fonte que os guardiões contam (`pnl = store.sell(`, `skill_ref.push_titulo(`, `_ciclo_com_push(`), com a transação do executor síncrona e curta, `ultimo_tick_em` do laço (não do usuário) e id de ordem com componente de instância.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Decisão de execução (R1–R8) | Pacote puro `boris_engine` | — | Já pronto (1.1.0), sem I/O; `app` só injeta estado, cotação e calendário |
| Montar `EstadoMotor`/`Cotacao`, aplicar `Decisao` | API/Backend (`app/executor.py`, chamado do loop) | Banco (transação SQLite) | Princípio 5: cálculo determinístico no servidor; o executor é o único escritor de A1 em `on` |
| Trailing/gestão/alvo dinâmico (catraca) | API/Backend (`agent.py`, inalterado) | — | D-05: cálculo fica no `app`, roda ANTES de montar `Ordem` |
| Calendário de runtime | API/Backend (`app/pregao.py` + adaptador) | `boris_engine/calendario.py` (só teste) | H-05 |
| Idempotência (R8) e trilha de execução | Banco/Storage (`execucoes`, UNIQUE) | — | Persistida na mesma transação que a carteira |
| Acordar o loop | API/Backend (event loop do uvicorn) | — | Rotas `async def` e scheduler no mesmo loop |
| Validação ao salvar (R4/422) | API/Backend (rota PUT) | — | A UI só mostra a mensagem; nenhuma mudança de front |
| Push "não executado" | API/Backend (funil `push_eventos_executados`) | — | Reuso da quick 261211-nex |
| Resposta de `/api/cycle`, `run-now` | API/Backend (aditiva) | Browser (lê só `mercadoFechado`/`cicloEmAndamento`/`mensagem`) | Sem mudança de front |

## Standard Stack

### Core
| Biblioteca | Versão | Propósito | Por que |
|-----------|--------|-----------|---------|
| `boris_engine` (interno) | `VERSAO_MOTOR` 1.1.0 | `decidir`, `validar_ordem_ao_salvar`, tipos | Fase 52, 496 testes verdes (rodados nesta sessão) |
| stdlib `sqlite3` | Python 3.12.5 no venv do clone principal; 3.12.7 em produção | `BEGIN IMMEDIATE`/`COMMIT`/`ROLLBACK`, tabela `execucoes` | Único motor de persistência do projeto; probe nesta sessão: `BEGIN IMMEDIATE` + 2 INSERT + `rollback()` reverte; segunda conexão recebe `database is locked` |
| stdlib `asyncio` | 3.12 | `asyncio.Event` + `wait_for` para acordar o loop | Já é o runtime do scheduler |
| FastAPI/httpx/pytest | os do `requirements.txt` | — | Sem mudança |

### Supporting / Alternatives
Nenhuma dependência nova. Alternativa descartada: `exchange_calendars` em runtime (decisão Q3 da Fase 52: só `requirements-dev.txt`).

**Installation:** nenhuma.
**Version verification:** `/Users/acamerini/dev/borisv2/server/.venv/bin/python --version` = 3.12.5 (CLAUDE.md diz que a venv local é 3.14.6; **não é** — a venv do clone principal é 3.12.5; o `python3` do PATH é 3.14.6). Produção 3.12.7 (CLAUDE.md, medido 2026-09-07).

## Package Legitimacy Audit

Nenhum pacote externo novo é instalado nesta fase. `slopcheck` não se aplica. **Packages removed: nenhum. Flagged: nenhum.**

## Architecture Patterns

### Diagrama de fluxo (modo `on`)

```
 HTTP (/api/cycle, run-now, ciclo imediato de buy/sell/PUT/collar/lastreada)
        │  (todas async def, mesmo event loop do scheduler)
        ▼
 main._ciclo_com_push ──modo!=on──► run_cycle_for (legado, igual a hoje)
        │ modo==on
        ▼
 agent.acordar(scope)  → _ACORDADOS.add(scope); loop.call_soon_threadsafe(_WAKE.set)
        │                                   (resposta volta na hora: acordado=true)
        ▼
 scheduler_loop:  await asyncio.wait_for(_WAKE.wait(), timeout=restante_do_intervalo)
        ├─ timeout → tick completo (heartbeat, radar, intraday, pendentes, opções/entradas por usuário…)
        └─ acordado → passada RÁPIDA só dos escopos em _ACORDADOS (sem re-rodar hooks globais)
                          │
                          ▼
            ┌── por escopo: _run_cycle_inner (ramo on) ───────────────────────────┐
            │ 1 ler positions/agent/config; getter de cotações (await)              │
            │ 2 manutenção legada: trailing/gestão/alvo dinâmico → set_position     │
            │   (regrava criadaEm do marco)                                         │
            │ 3 montar Ordem(s) STOP_LOSS/ALVO por posição + Cotacao carimbada      │
            │   + EstadoMotor(posicoes_opcao=CALLs vendidas, chaves_executadas      │
            │     = SELECT execucoes WHERE modo='on')                               │
            │ 4 decidir(estado, cotacoes, agora, CalendarioPregao, corte=…)         │
            │ 5 por Decisao EXECUTAR:  [SEM await daqui]                            │
            │     ORDER_LOCK → BEGIN IMMEDIATE → reler positions/cash/history/agent │
            │     → conferir (posição existe, qty, stop igual ao da ordem, chave    │
            │     inédita, tetos) → escrever carteira (kv_set commit=False)         │
            │     → INSERT execucoes → COMMIT   (ROLLBACK em qualquer falha)        │
            │   ENFILEIRAR/NADA → evento no Diário + push naoExecutado (dedupe/dia) │
            │ 6 pós-commit: eventos, push_eventos_executados                        │
            └──────────────────────────────────────────────────────────────────────┘
```

Modo `sombra`: o ramo legado executa como hoje; no ponto onde `_gatilho_saida` é avaliado (após trailing/alvo dinâmico) chama-se `executor.sombra(...)` dentro de `try/except` que só loga, e grava em tabela SEPARADA (R-07).

### Estrutura recomendada
```
server/app/
├── executor.py            # modo(), montar_estado/cotacao, aplicar, sombra, revalidar_nao_validado
├── calendario_pregao.py   # CalendarioPregao: Protocol Calendario sobre app.pregao
├── db.py                  # + kv_set(commit=True), + transacao(), + CREATE TABLE execucoes(+_sombra)
├── store.py               # + carimbo criadaEm em set_position/buy; + núcleo de venda reutilizável
├── brapi.py / yahoo.py    # + open/high/low aditivos nos mapeadores
├── candle_provider.py     # + peek_quote(ticker) (cache-only)
├── agent.py               # ramo por modo(); acordar(); wait_for no lugar do sleep
└── main.py                # _ciclo_com_push (ramo on), PUT em on
server/tests/
├── test_motor_executor_*.py   # novos (ver Test Map)
└── engine/                    # reuso: apoio_replay.py, apoio_fixtures.py
```

### Padrão 1 — válvula ao vivo (`executor.modo()`)
`frescor.max_idade_s()` (`frescor.py:79-86`) lê `os.environ.get(...)` a CADA chamada e cai no default em valor inválido. Replicar: `os.environ.get("B3_MOTOR_EXECUTOR")`, `strip().lower()`, `{"off","sombra","on"}`; ausente/vazio → `off` sem log; inválido → `off` + `obslog.log("motor", ..., level="error")` **deduplicado** (R-16: é lido a cada tick). `obslog.log(cat, msg, level, **extra)` em `obslog.py:43`. Para teste, `monkeypatch.setenv`.

### Padrão 2 — transação do executor (sem `await`)
```python
# db.py (aditivo): kv_set ganha commit=True (default preserva TODO call site atual)
def kv_set(conn, key, value, user_id=None, *, commit=True) -> None:
    ...
    conn.execute("INSERT ... ON CONFLICT ...", (...))
    if commit:
        conn.commit()

@contextmanager
def transacao(conn):               # síncrono; NUNCA usar com await dentro
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
```
Verificado (probe): `sqlite3.connect()` padrão + `execute("BEGIN IMMEDIATE")` coloca `in_transaction=True`; os `INSERT` seguintes não abrem outra transação; `rollback()` desfaz tudo. A segunda conexão em `BEGIN IMMEDIATE` recebe `database is locked` (o `busy_timeout=5000` de `db.connect`, `db.py:41`, a faria esperar até 5 s).

### Anti-patterns
- Qualquer `await` entre `BEGIN IMMEDIATE` e `COMMIT` (R-01).
- Chamar `store.sell`/`store.buy`/`store.set_position`/`_bump_ops`/`push_events` dentro da transação: todos dão `kv_set` com commit (R-02).
- Recalcular `(price - avg) * qty` fora do núcleo de venda (princípio 5; guardião `test_push_payload.py:190`).
- Passar cotação de opção em `cotacoes` (R-04).

## Don't Hand-Roll

| Problema | Não construir | Usar | Por quê |
|----------|---------------|------|---------|
| Regras R1–R8, preço de execução | lógica de gatilho/preço no executor | `boris_engine.decidir` | Fonte única; o legado `_gatilho_saida` fica só para `off`/`sombra` |
| Chave de idempotência | hash próprio | `boris_engine.chave_idempotencia` (`idempotencia.py:11`) | Estável entre processos |
| Aritmética de venda (pnl, caixa, remoção da posição) | duplicar `store.sell` | extrair o miolo de `store.sell` (`store.py:1032-1043`) para função pura e reutilizar nos dois caminhos | Evita segunda fonte de pnl; `sell` legado continua devolvendo o mesmo |
| Dedupe diário de push/aviso | novo kv | `agent._aviso_diario` (`agent.py:1320`) e `_reservar_push_nao_executado` (`agent.py:123`) | Mesmo formato, 1×/dia BRT |
| Estrutura de marcos (400) | nova validação | `setups.validar_marcos` (`setups.py:825`) | Guardiões da Fase 50 |
| Validação de lado (422) | comparação própria | `boris_engine.validar_ordem_ao_salvar` (`regras.py:213`) | Mas ver R-08 (409) |
| Calendário | tabela nova de feriados | adaptador sobre `pregao.grade(d)`/`pregao.is_trading_day(d)` | H-05 |
| Carimbo de cotação | parse próprio | `frescor.carimbo_epoch` (`frescor.py:57`) / `q["asOf"]` | Já retido nos mapeadores |

## Respostas aos 12 itens do pedido

### 1. Sítios de A1 em `agent._run_cycle_inner` (`agent.py:1432-1833`)

Fluxo por posição (loop `for pos in list(positions)`, `agent.py:1506`, com `try/except` por posição, M9):

| O quê | Linhas |
|---|---|
| leitura `positions`/`agent`/`config`; `par = agent_params(ag, app_mode)` | 1433-1440 |
| `quotes_data = await quotes_getter([...])` (único `await` de cotação do ciclo) | 1444 |
| portão de pregão (`if not in_market_hours()` → avisa, só vencimento de opção, `return`) | 1475-1488 |
| ATR/contexto para trailing/alvo dinâmico (`snapshot_getter`, `await`) | 1493-1505 |
| `fr_ok = not _cotacao_barrada(q)` (R1 legado) | 1518 |
| `_pos_efetiva` (WR-02, marco inválido neutralizado) | 1524 |
| âncora `stopInicial` (WR-03) → `store.set_position(stop_inicial=...)` | 1534-1544 |
| trailing/gestão: cands → `store.set_position(stop=novo, alvo=None, has_stop=True, has_alvo=False)` | 1545-1585 (grava em ~1567) |
| `breach_stop, hit_alvo = _gatilho_saida(par, pos_ef, price)` | 1586 (def em 1228) |
| alvo dinâmico: `avaliar_alvo_dinamico` → `store.set_position(alvo=..., alvo_extensoes=..., preco_ref=price)`; `hit_alvo=False` | 1590-1604 |
| `if not (breach_stop or hit_alvo): continue` | 1605 |
| `if not fr_ok:` aviso `_aviso_diario("avisoCotacaoAtrasada")` + `naoExecutado` (só se `mode=="executar"` e `serverEnabled`) + `marcos_barrados.append` quando `motivo != "cotacao_atrasada"` | 1609-1639 |
| `if par["mode"] != "executar"` → "Sinal do agente" | 1640-1644 |
| lastro: `livre = store.qty_livre(pos)`; `livre <= 0` → `_avisar_lastro_travado` + `naoExecutado(lastro)` (só `serverEnabled`) | 1650-1665 |
| teto diário `_ops_today(ag)+executed >= maxOpsDia` → warn + `naoExecutado(teto_diario)` | 1666-1676 |
| teto por operação `maxValorOp` → warn + `naoExecutado(teto_operacao)` | 1677-1687 |
| **`pnl = store.sell(conn, t, price, user_id=scope, motivo=..., origem="automatico")`** | **1693** |
| `pnl is None` → warn, `naoExecutado(lastro)` se a posição ainda existe | 1717-1737 |
| `executed += 1; _bump_ops(...)`; texto parcial/total; evento `kind:"buy"` com `fonte`, `fallback`, `asOf`, `idadeCotacaoS`, `preco` | 1738-1780 |
| opções (A2/A3/A4) `_avaliar_opcoes` e entradas (A5) `_avaliar_entradas` | 1774, 1781 |
| `store.push_events`, `push_agent_log`; `return {events, executed, appMode, **diag}` | 1827-1833 |

- **Preço legado:** `store.sell` recebe `price` = último da cotação (`agent.py:1693`); não há `min(gatilho, último)`. O ALVO legado também vende ao preço de mercado, enquanto a R3 do motor executa **no limite** (`regras.py:188-205`: `preco = g` para alvo). Logo, em `sombra` TODO alvo atingido com último > alvo diverge no preço (R-13).
- **`criada_em` não existe hoje:** `grep criadaEm|criada_em|marcosEm` em `server/app/*.py` e `web/src/persistence.js` só acha `pending_orders.py:113,174` (`criadaEm` de ordem pendente, outro assunto). Posição não guarda vigência de marco. Sítios que escrevem stop/alvo de ação em `positions`: `store.set_position` (`store.py:675-682`), `store.buy` com marcos (`store.py:954` posição existente, `964` posição nova), `pending_orders.py:205` (nasce `stop:None, alvo:None`; marcos entram por `store.buy` em `pending_orders.py:363`). O trailing/alvo dinâmico passam por `set_position` (agent.py:1567, 1595). **Ponto único de carimbo: `set_position` + os dois ramos de `store.buy`.** Legado sem carimbo ⇒ `Ordem.criada_em=None` ⇒ conta como criada agora (R3), nunca R2 (A2 do ADR-028; `decidir.py:219-221`).
- **`qty_livre` / venda coberta:** `store.qty_livre(pos)` = `max(0, qty - qtyTravada)` (`store.py:877`). `store.sell` vende só `livre` (`store.py:1020-1031`); `livre<=0` grava rejeição e devolve `None`. Formato da CALL vendida em `optionPositions`: `{id, underlying, optionType:"call", strike, expiration (str), qty, side:"vendida", lastro:{t,qty}}` (`store.py:1301-1310` região de `abrir_call_coberta`); posição comprada **não tem `side`**. Mapeamento para `PosicaoOpcao`: `tipo_opcao=optionType.upper()`, `posicao="VENDIDA" if side=="vendida" else "COMPRADA"`, `subjacente=underlying`, `vencimento=date.fromisoformat(expiration)`, `qtd=qty`, `strike`. `PosicaoOpcao.__post_init__` levanta `ValueError` para strike ≤ 0 ou qtd ≤ 0 (`tipos.py:135-142`): o executor deve envolver o mapeamento em try/except por posição e, em dado corrompido, **bloquear a ação** (fail-closed), nunca omitir a call.

### 2. `scheduler_loop`, gate, `_CYCLE_BUSY`, acordar-por-escopo

- **Onde roda:** `@app.on_event("startup") async def _start_agent_scheduler` (`main.py:5987-5988`) faz `asyncio.get_event_loop().create_task(agent_mod.scheduler_loop(...))` (`main.py:5999`). Ou seja, **uma Task no MESMO event loop do uvicorn** que atende as rotas `async def`. Não é thread.
- **Gate:** o corpo (`agent.py:2149`) só roda `if not kill_switch_on() and in_market_hours()`. Dentro, `for uid in list_server_users(conn)` (`agent.py:2299`; `list_server_users` filtra `serverEnabled`, `agent.py:1853-1855`), `_int_s = agent_params(_ag)["intervalMin"] * 60` (default 15 min, `agent.py:1151`), `_ult = LAST_USER_RUN.get(uid, 0)`; `if _agora - _ult < _int_s - 1: continue` (`agent.py:2320-2322`); `LAST_USER_RUN[uid] = _agora` (2323); falhas (`semCotacao`, `marcosBarrados`, exceção) devolvem `LAST_USER_RUN[uid] = _ult` (2336, 2352, 2356).
- **`_CYCLE_BUSY`:** `set` em memória (`agent.py:63`); `run_cycle_for` devolve `{"events": [], "executed": 0, "skipped": "ciclo já em andamento"}` se o escopo já está (`agent.py:1185-1187`). Um pedido de acordar que chega com o ciclo do escopo em andamento **é perdido** (R-09).
- **Fim do tick:** `NEXT_RUN_AT["ts"] = time.time() + interval; await asyncio.sleep(interval)` (`agent.py:2372-2373`), `interval = B3_AGENT_INTERVAL_S` ou 300 (`agent.py:33`). `once=True` retorna antes (`agent.py:2370-2371`) — usado pelos testes, e o `wait` novo não pode atrapalhar isso.
- **Rotas que disparam ciclo — todas `async def`** `[VERIFIED: código]`: `cycle` (`main.py:5745`), `agent_run_now` (`5914`), e os 7 chamadores de `_disparar_ciclo_imediato` (`def` síncrona em `main.py:5700`, mas chamada de handlers `async def`: `buy` 2912, `sell` 3137, `position` 3253, collar curadoria 4061, lastreada abrir 4599, abrir-collar 4685, fechar 4871). `_disparar_ciclo_imediato` usa `asyncio.get_event_loop().create_task` — só funciona porque é chamada de dentro do loop.
- **Padrão que funciona aqui:**
  1. no início de `scheduler_loop`: `_LOOP = asyncio.get_running_loop(); _WAKE = asyncio.Event()` (criar **dentro** da corrotina, não no import: em Python 3.12 o Event liga ao loop no 1º `wait`; testes que usam `asyncio.run` repetidamente com Event de módulo dão `RuntimeError: is bound to a different event loop`).
  2. `agent.acordar(scope)`: `_ACORDADOS.add(scope or "__anon__")` e, se `_LOOP` existe, `_LOOP.call_soon_threadsafe(_WAKE.set)`. Chamada de dentro do loop: `Event.set()` direto já é seguro (mesma thread), mas `call_soon_threadsafe` é seguro das duas formas e cobre um futuro chamador `def` (threadpool). Sem `_LOOP` (testes sem startup) só registra o escopo.
  3. troca de `await asyncio.sleep(interval)` por `try: await asyncio.wait_for(_WAKE.wait(), timeout=restante) except asyncio.TimeoutError: pass`; ao acordar: `_WAKE.clear()`, drenar `_ACORDADOS` e rodar a **passada rápida** só desses escopos; depois voltar a esperar o que restava do intervalo (calcular por `NEXT_RUN_AT["ts"]`).
  4. **Não** reexecutar o corpo inteiro a cada acordar: ele refaz o lote de cotações dos pendentes (`agent.py:2188-2209`), a intraday, `_avisar_gatilhos`, radar etc. (custo de brapi e risco para a meta de 5 s).
  5. A passada rápida precisa ter o mesmo gate de segurança do corpo (`not kill_switch_on() and in_market_hours()`), tratar `_CYCLE_BUSY` re-enfileirando o escopo (R-09) e fazer `LAST_USER_RUN[uid] = agora` só se o ciclo de fato rodou.
- **Garantia de 5 s:** o `Event` acorda imediatamente; o custo é o `quotes_getter` (cache brapi `_spot_ttl`, default 300 s, `candle_provider.py:479-483`) — teste com getter falso e `asyncio.wait_for(..., 5)`.

### 3. Transação, `db.py`, `store.sell`, `ORDER_LOCK`

- `_ThreadLocalConnection` (`db.py:51-77`): uma `sqlite3.Connection` por thread; **o scheduler e todos os handlers `async def` rodam na thread do event loop ⇒ compartilham a MESMA conexão**. Handlers `def` síncronos (e a dependência `current_scope`, `main.py:133`, que é `def`) rodam no threadpool, com conexões próprias.
- `kv_set` (`db.py:452-459`): `INSERT ... ON CONFLICT DO UPDATE` + **`conn.commit()`**. Isolamento: padrão do módulo (`isolation_level=""` legado; DML abre transação implícita; `commit()` fecha). WAL + `busy_timeout=5000` (`db.py:40-41`). Não há `BEGIN` explícito em lugar nenhum do projeto hoje.
- **Dá para fazer** `BEGIN IMMEDIATE` + escritas sem commit + INSERT `execucoes` + `COMMIT` na mesma conexão: probe nesta sessão (Python 3.12.5) confirmou `in_transaction=True` após `BEGIN IMMEDIATE`, rollback reverte as duas linhas, commit persiste. **Mas** (a) exige `kv_set(..., commit=False)` — hoje `kv_set` comitaria no meio; (b) a conexão compartilhada obriga a **zero `await`** dentro da transação (R-01); (c) tomar `store.ORDER_LOCK` por fora (RLock, `store.py:35`) para excluir handlers `def` e `pending_orders` (que usam a mesma trava, `main.py:3069`, `3185`).
- **Commits de `store.sell` (`store.py:992-1043`):** 3 `kv_set` (`positions` 1040, `cash` 1041, `history` 1042) — 3 commits; no ramo de rejeição `registrar_rejeicao` faz mais 1 (`history`, `store.py:1077`). Fora do `sell` no mesmo ciclo: `_bump_ops` (`agent.py:1168-1171`, `kv_set("agent")`), `store.push_events` (`store.py:1691-1695`, `kv_set("agent")`), `push_agent_log` (`1925-1929`, `kv_set("agentLog")`), `set_position` (1 commit, `store.py:693`).
- **Variantes sem commit necessárias:** `kv_set(commit=False)` (db.py); um núcleo de venda que receba `positions/cash/history` já lidos e devolva `(positions, cash, history, pnl)` (extraído de `store.sell`, e o `sell` legado passa a chamá-lo e depois a gravar como hoje, mantendo o mesmo retorno); gravação de `agent.opsToday` via `kv_set(commit=False)` dentro da transação (o teto diário fica consistente com a venda, atômico). **Não** mover eventos/Diário para dentro da transação: gravar depois do COMMIT (falha de Diário não deve desfazer venda).
- **`ORDER_LOCK` não cobre o ciclo** (`agent.py` nunca o toma; o comentário em `agent.py:1707-1716` explica: segurar a trava atravessando o `await` das cotações é proibido). O executor toma `with store.ORDER_LOCK:` **apenas em volta** do bloco síncrono BEGIN→COMMIT.
- **Re-leitura obrigatória dentro da transação:** `positions` foi lido em `agent.py:1433` antes do `await` de cotações (1444); um `/api/sell` manual, uma ordem pendente ou outro ciclo podem ter mudado a posição. Dentro do BEGIN: reler, conferir que a posição existe, `qty >= decisao.qtd`, `stop`/`alvo` ainda iguais ao da `Ordem` (se o usuário editou o stop durante o `await`, a decisão está obsoleta ⇒ descartar e deixar o próximo tick decidir), e que a `chave_idempotencia` não está em `execucoes`.

### 4. Cotações: `asOf`, `open/high/low`

- **`brapi._map_quote`** (`brapi.py:190-207`): devolve `t, name, price, change, previousClose, currency, asOf` (`frescor.carimbo_epoch(r.get("regularMarketTime"))`, linha 206). **Descarta** `regularMarketOpen/DayHigh/DayLow`. Fixture bruta `brapi_MGLU3_pos_fechamento_2026-12-11.json` tem `regularMarketOpen:8.71`, `regularMarketDayHigh:8.86`, `regularMarketDayLow:8.37`, `regularMarketTime:"2026-12-11T21:00:00.000Z"` (= 18:00 BRT; `asOf=1797022800`, asserido em `test_frescor_getter.py:25`).
- **`yahoo._map_quote_row`** (`yahoo.py:102-118`): v7 `/v7/finance/quote`; retém `asOf` (117); descarta o resto. **`yahoo._quote_chart`** (`yahoo.py:133-143`): v8 chart `range=1d interval=1d`, `meta.regularMarketPrice/Time`; fixture `yahoo_chart_MGLU3_pos_fechamento_2026-12-11.json` tem `meta.regularMarketDayHigh=8.86`, `meta.regularMarketDayLow=8.37`, **sem abertura no `meta`** (abertura só na série). **Qual mapeador o fallback do agente usa:** `yahoo.get_quotes` tenta `_quote_batch` (v7, `_map_quote_row`) e só em exceção cai em `_quote_chart` 1-a-1 (`yahoo.py:147-175`). **Não existe fixture v7**: a disponibilidade de `regularMarketOpen/High/Low` na linha v7 do Yahoo é **NÃO VERIFICADA** — não inferir; no caminho v7 a retenção aditiva usa `row.get(...)` e fica `None` se ausente, e R2 enfileira (fail-closed).
- **D-08 — valor dos campos antes do 1º negócio e logo após a abertura: NÃO MEDIDO** (hoje é sábado 12/12, mercado fechado; só existe a captura pós-fechamento de 11/12). Registro: **"não medido; R2 enfileira (fail-closed)"**. Risco adicional a medir: se a fonte devolver, de manhã, `open/high/low` do dia ANTERIOR junto com `regularMarketTime` já do dia, a prova A1 (`minima <= abertura <= maxima`, `regras.py:102-120`) passaria com abertura velha. Recomendação sem custo de orçamento: em `sombra` (e em `on`), registrar no `obslog` uma linha por ticker com `asOf, price, open, low, high, fonte` durante os primeiros 20 min do pregão, para a medição que a D-08 pede (nenhuma requisição nova).
- **Correção de redação da D-08 (consequência de `decidir.py:219-247`):** "sem abertura ⇒ R2 enfileira" só vale **dentro de `janela_abertura_s` (1200 s)** e se o gatilho já foi cruzado no último (`regras.py:145`). Fora da janela, `avaliar_gap_tardio` devolve `None` com abertura ausente e **a R3 executa** a `min(gatilho, último)` com a cotação válida. Isso é desejável (nunca executa acima do último), mas o texto da D-08 ("a R2 ENFILEIRA") não descreve o que acontece depois das 10:20.
- **Onde reter (aditivo):** `brapi._map_quote` → chaves `open/high/low` (de `regularMarketOpen/DayHigh/DayLow`); `yahoo._map_quote_row` → idem; `yahoo._quote_chart` → `high/low` de `meta.regularMarketDayHigh/Low` e `open=None`. `candle_provider.get_quotes_exclusive` já copia o dict inteiro e anexa `frescor` (`candle_provider.py:712-727`), então as chaves novas atravessam. `test_frescor_getter.py` só asserta presença de chaves antigas (22-27, 40-44), não igualdade exata: aditivo é seguro.
- **`Cotacao` a partir do dict do getter:** `preco=q["price"]`; `as_of = datetime.fromtimestamp(q["asOf"], BRT)` se existir, senão tentar `q["frescor"]["asOf"]` (ISO BRT, gerado por `frescor.avaliar`, `frescor.py:111`), senão `None` (o motor trata `as_of None` como `carimbo_sem_fuso` e ENFILEIRA, `regras.py:77`); `fonte=q["source"]` (+ rótulo de `fallback`); `sessao = CalendarioPregao.sessao_em(as_of)`; `houve_negocio_no_dia = as_of` no dia corrente BRT e `sessao is CONTINUO`; `abertura/minima/maxima` de `open/low/high`. **Os testes legados injetam getters sem `asOf`** (`test_frescor_ciclo.py:62-71` só põe `price/source/frescor`); em `on` os testes novos precisam de `asOf` epoch.

### 5. `frescor.py`, `pregao.py`, calendário

- **Válvula ao vivo:** `frescor.max_idade_s()` (`frescor.py:79-86`); `agora_brt()` (`frescor.py:89-91`) é o relógio único e patchável (`relogio_pregao.injetar_data` o fixa). **O executor deve usar `frescor.agora_brt()` (ou `agent._agora_brt`) como único relógio**, nunca `datetime.now`, ou o harness de replay não funciona.
- **`pregao.py`:** `grade(d)` por data (`pregao.py:174-184`) devolve `Grade(abertura, fechamento, fim_call, after, regime, fonte)`; `_VIGENCIAS` (84-87): verão 09/03–02/11/2026, inverno 03/11/2026–14/03/2027; fora → `GRADE_A_CONFIRMAR` (contínuo até 16:55, `fim_call` 18:00; 74-75). Quarta de Cinzas = abertura 13:00 (181-183). `is_trading_day(d)` (255). `corte_vencimento(d)` = fim do call + 60 min (`pregao.py:228-232`) — pronto para a H-06 (só na Fase 3).
- **`app.pregao` NÃO implementa o `Calendario` Protocol** (`tipos.py:221-228`: `eh_pregao`, `sessao_em`, `inicio_continuo`, `fim_continuo`, `fim_call`). Precisa de um **adaptador** (`CalendarioPregao`) que delega a `pregao.is_trading_day`, `pregao.grade(d)`: `inicio_continuo = combine(d, grade.abertura)`, `fim_continuo = combine(d, grade.fechamento)`, `fim_call = combine(d, grade.fim_call)`; `sessao_em`: antes da abertura `PRE/LEILAO` (pode ser `FECHADO` antes de 09:45 — o motor só distingue `CONTINUO` vs resto), `[abertura, fechamento)` CONTINUO, `[fechamento, fim_call)` CALL, resto FECHADO (o `AFTER` só se `grade.after` — mas **não** consultar `after_market_ligado()` nem `dev_mercado_aberto_forcado()`).
- **Staging não exercita `on` (R-15):** `B3_DEV_MERCADO_ABERTO` e `B3_AFTER_MARKET` mudam só `pregao.in_market_hours` (`pregao.py:273-311`); o adaptador ignora ambos (de propósito), então o motor veria `FECHADO` fora do horário real e ENFILEIRARIA tudo. Documentar; teste de `on` usa relógio injetado.
- **Guardião H-05:** comparar `CalendarioPregao` × `boris_engine.CalendarioB3()` para toda data entre 2026-03-09 e 2027-03-14 (a janela de `_VIGENCIAS`), nos instantes de borda (09:44, 09:45, 10:00, 16:54, 16:55, 17:54, 17:55, 18:00). Diferenças esperadas e a registrar: `CalendarioB3` não tem `a_confirmar`; `GRADE_VERAO` do app tem `after` 17:30–18:00 só com flag; `pre_inicio` 09:30 do motor não existe em `pregao`. **Janela de verificação:** o oráculo do motor usa a regra DST e `pregao` usa tabela — datas dentro das vigências devem coincidir; fora delas (após 14/03/2027) divergem por desenho.
- **Calendário no `decidir`:** passar `calendario=CalendarioPregao()` e `relogio=frescor.agora_brt()`; `corte_vencimento` só importa para VENCIMENTO (fora desta fase), mas o executor deve passar `time(*pregao.corte_vencimento(dia))` para não herdar o padrão `time(18,0)` (H-06) — custo zero.

### 6. `PUT /api/position/{t}` (`main.py:3252-3308`) e cache de cotação

- **Fluxo hoje:** `_normalize_ticker`; 400 se ticker curto; **404 se não há posição** (antes de qualquer I/O, WR-05); `store._marco_num` (400 PT-BR); se grava marco: **`await candle_provider.get_quote(t)`** (rede/orçamento brapi; `main.py:3274`), senão `await marcos_servico.snapshot_canonico(t)` (close do snapshot, 3280); sem preço ⇒ **400 `setups.MOTIVO_SEM_PRECO_VALIDAR`** (3288); `setups.validar_marcos(stop_in, alvo_in, preco=preco_ref)` só dos marcos editados (WR-06) ⇒ **400** (3292); `store.set_position(..., preco_ref=None, manual=True)` ⇒ 400 se estrutura inválida (3301); `_disparar_ciclo_imediato(scope)` (3307); devolve `store.public_state`.
- **`store.set_position`** (`store.py:648-693`): valida estrutura com `validar_marcos(novo_stop, novo_alvo, preco=preco_ref, avg=)` ⇒ `ValueError` ⇒ 400; grava `stop/alvo/gestaoAuto/stopInicial/alvoExtensoes` e dá **1** `kv_set` no fim. Aqui entra o carimbo de vigência (`criadaEm` por marco) e a marca "não validado".
- **Em `on` (D-07), fluxo recomendado:** (1) 404/400 de ticker e `_marco_num` iguais; (2) **geometria sem `preco`**: `setups.validar_marcos(stop_in, alvo_in, avg=pos.avg)` ⇒ 400 como hoje — **não** passar `preco=` (R-06); (3) cotação **só de cache**: nova `candle_provider.peek_quote(t)`; (4) com cotação válida pelo motor (R1) ⇒ `validar_ordem_ao_salvar` para cada marco editado ⇒ 422; (5) sem cotação/inválida ⇒ grava com marca "não validado" (H-03); (6) `set_position` + carimbo; (7) `acordar(scope)`; (8) resposta. Nenhum `await` de rede.
- **De onde vem o cache de cotação:** `brapi._quote_cache` (`brapi.py:172`, `symbol -> (epoch_do_fetch, payload)`; `brapi.quote_cached(ticker, ttl)` em `brapi.py:181` devolve o payload se `agora - epoch < ttl`) e `yahoo._quote_cache` (`yahoo.py:33`, chave `yahoo_symbol(t)`, TTL 120). **Ambos são memória de processo** (vazios após cada deploy/restart até o primeiro ciclo) — logo, logo após restart o PUT sempre cai em "não validado" (aceitável, H-03). `peek_quote` deve: tentar `brapi.quote_cached(t, ttl_grande)` e depois o cache do Yahoo; anexar `source`; **deixar o R1 do motor julgar o frescor pelo `asOf`** (a idade do fetch não é a idade da cotação). Não toca `brapi_budget.reservar` (zero custo). `candle_cache` (SQLite) guarda velas, não spot; **não** usar para R4.
- **422:** `HTTPException(422, {"message": ..., "regra": "R4-LADO-ERRADO", "sugestao": ...})` — o cliente aceita `detail` objeto (`web/src/api.js:78-91`, `enrichErrorMessage` usa `d.message`). O 409 de `validar_ordem_ao_salvar` (cotação sem frescor) **não deve virar resposta**: em `on`, 409 ⇒ "grava com marca não validado" (R-08).
- **Chamada do `_disparar_ciclo_imediato` no PUT em `on`:** continua chamando (D-06: acorda o loop), mas **não** executa. O guardião `test_ciclo_imediato_apos_carteira.py:78` (PUT dispara ciclo imediato) segue válido em `off`.

### 7. Formato das respostas lido pelo cliente

- **`/api/cycle`** (`main.py:5744-5772`): devolve `store.public_state(...)` **+** `out["quotes"]` **+** `mercadoFechado/mensagem` ou `cicloEmAndamento/mensagem`. **Não devolve `executed`** — o `res` de `_ciclo_com_push` nunca vai ao cliente. A D-06 diz "`executed` passa a 0 e entra `acordado: true`": o campo `executed` **não existe** nessa resposta; só `acordado: true` é novo e aditivo. Cliente: `deviceStore.cycle` (`web/src/persistence.js:2210-2231`) com sessão faz `api.cycle()` → `_adotarCarteiraDoServidor(r)` (808-823: substitui `positions`, `optionPositions`, `cash`, `history`, `pendingOrders`, `caixaReservado`, mescla `equitySnapshots`) → copia `agent.events` e `SERVER_KEYS` → `out.quotes`, `mercadoFechado`, `cicloEmAndamento`, `mensagem`. **`acordado` não é copiado**; novos campos de posição (`criadaEm…`) sobrevivem porque `positions` é substituída inteira.
- **`App.jsx:10863-10867`** (`cycle`): `flash((s.mercadoFechado || s.cicloEmAndamento) && s.mensagem ? s.mensagem : "Ciclo executado.")`. **Com `on` e sem mudança de front, o toast diz "Ciclo executado." mesmo que nada tenha sido executado na requisição** — viola o princípio 9 (estado correto). Opções para o planner/Alex: (a) aceitar e documentar; (b) devolver `out["cicloEmAndamento"]=True` + `mensagem` honesta ("Ciclo agendado — o resultado aparece no Diário em segundos") reutilizando a chave que o cliente já lê, sem tocar o front (semântica emprestada, mas o texto fica correto). Ver Open Question 1.
- **`run-now`** (`main.py:5913-5942`): `{"ok": True, "iniciado": True, "mensagem": "Ciclo iniciado em segundo plano — acompanhe no Diário do operador."}`; fechado: `{"ok": True, "iniciado": False, "mercadoFechado": True, "mensagem": frase}`. `App.jsx:8106-8112` (`rodarAgora`) lê só `s.mensagem` (fallback "ciclo iniciado — acompanhe o Diário abaixo") e depois recarrega Diário/status com `setTimeout` de 3 s e 10 s. Em `on` basta manter o dict atual (a mensagem já é verdadeira: "iniciado em segundo plano").
- **Funil único:** `test_push_funil_entrega.py:222-229` exige `_ciclo_com_push(` no corpo de `_disparar_ciclo_imediato`, `cycle` e `agent_run_now`, e proíbe `run_cycle_for(` crua nesses três. Logo o ramo `on` deve morar **dentro** de `_ciclo_com_push` (`main.py:5673-5698`), não nas rotas.

### 8. Guardiões que vão colidir (nomes exatos) e status em `off`

Todos assumem `B3_MOTOR_EXECUTOR` ausente = `off`; **em `off` seguem verdes sem mudança desde que o código legado de A1 e os literais de fonte abaixo permaneçam byte a byte**. Baseline desta sessão (venv do clone principal): `496 passed, 2 skipped` em `tests/engine + test_frescor_getter + test_execucao_fora_pregao + test_marcos_rotas + test_frescor_ciclo + test_ciclo_imediato_apos_carteira`; e `615 passed, 2 skipped` (8,5 s) somando `test_execucao_fora_pregao_rotas, test_push_marco_nao_executado, test_push_payload, test_fase3_operador, test_push_funil_entrega, test_qa46_fase2_wiring, test_api_cycle_em_andamento` — ou seja, todos os guardiões da tabela abaixo estão verdes HOJE antes de qualquer mudança.

| Arquivo::teste | O que trava | `off` | Em `on`/`sombra` |
|---|---|---|---|
| `test_marcos_rotas.py::test_put_recusa_geometria_do_iphone_com_400` (63), `::test_put_sem_cotacao_valida_contra_close_do_snapshot` (90, espera 400 "último fechamento…"), `::test_put_sem_cotacao_e_sem_snapshot_recusa_sem_gravar` (102, 400 `MOTIVO_SEM_PRECO_VALIDAR`), `::test_wr05_put_ticker_sem_posicao_nao_busca_cotacao` (219), `::test_wr06_editar_so_o_alvo_nao_recusa_por_stop_antigo_vs_preco` (233) — **os "400 da Fase 50"** | PUT valida contra preço de rede/snapshot e recusa 400 | verdes | os dois testes de "sem cotação ⇒ 400" **mudam de contrato em `on`** (grava com marca): reconciliar com NOTA datada e testes `on` novos; nunca apagar; o 400 de **geometria** (`validar_marcos` sem preço) permanece |
| `test_execucao_fora_pregao_rotas.py::test_r1_put_position_fechado_grava_e_ciclo_nao_executa` (90), `test_r2_run_now_*` (117, 139), `test_r3_api_cycle_fechado` (158), `test_r7_guardiao_estrutural_do_helper_nas_rotas` (238) | R7 faz regex em `main.py` por blocos `@app.`: o conjunto de rotas com `_recusar_execucao_fora_do_pregao(` tem de ser exatamente as 6 de opções | verdes | não introduzir esse helper em nenhuma outra rota; blocos novos entre rotas não podem conter esse texto |
| `test_execucao_fora_pregao.py` (todos: `test_fechado_nao_executa_e_avisa` 91, `test_a3_pregao_vende_pelo_motor` 123, `test_d1/d3/d4`, `test_t1/t2/t3`, v1–v9) | portão de pregão + A1 legado + dedupe diário | verdes | não rodam o ramo `on` |
| `test_frescor_getter.py` (22, 30, 40, 67, 83, 91, 107, 115) | `asOf` retido; toda cotação sai com `frescor` | verdes (aditivo) | ampliar com `open/high/low` |
| `test_frescor_ciclo.py` (1–15 testes do R1 legado) + **`:281 test_agent_continua_com_duas_chamadas_push_titulo`** (conta `skill_ref.push_titulo(` == 2 em `agent.py`) | R1 do ciclo | verdes **se `agent.py` não ganhar 3ª chamada** a `skill_ref.push_titulo(` (R-11) | idem em `on` |
| `test_push_payload.py:190` — **`_SRC_AGENT.count("pnl = store.sell(") == 1`** e `:205` `skill_ref.push_titulo(` == 2 | proveniência do pnl | verdes se o executor ficar em `executor.py` e o legado não duplicar a string | em `on` o pnl vem do núcleo de venda do executor: nova âncora de fonte no teste do executor |
| `test_fase3_operador.py:275-310` (`test_laco_avisa_dentro_do_pregao`, `test_portao_de_pregao_antes_de_qualquer_execucao_no_ciclo`) | contam, em `agent.py`, `"                _avisar_protecao_sem_operador(conn)"` == 1 (indentação exata), `def _avisar_protecao_sem_operador`/`list_protecao_sem_operador` == 1, **`"await asyncio.sleep(interval)"` presente no corpo** do scheduler (`corpo.split("await asyncio.sleep(interval)",1)[0]`), `store.set_position(`/`store.sell(` DEPOIS do portão `if not in_market_hours():`, `_avaliar_opcoes(` == 1 no ramo fechado, `_avaliar_entradas(`/`store.sell` ausentes do ramo fechado | verdes, mas o `split("await asyncio.sleep(interval)")` do 1º teste fica **vacuo** ao trocar o sleep por `wait_for` (a asserção passa sem provar que o aviso está dentro do gate); re-ancorar com NOTA datada (R-11) e nenhum `store.sell(`/`set_position(` novo antes do portão | atualizar com nota se o scheduler mudar de forma |
| `test_qa46_fase2_wiring.py:59-75` | `_avisar` com o `except` exato e `await push_eventos_executados(conn, uid, r, notify_push)` no corpo do `scheduler_loop` | verdes se preservados | preservar a chamada |
| `test_push_funil_entrega.py:205-229` | `_ciclo_com_push(` nas 3 funções; `run_cycle_for(` ausente delas | verdes | ver item 7 |
| `test_ciclo_imediato_apos_carteira.py::test_putposition_logado_dispara_ciclo_imediato` (78), `test_buy_/test_sell_…` (122, 145), `…anonimo…` (94), `…killswitch…` (107) | PUT/buy/sell disparam ciclo imediato (origem "imediato"), anônimo e kill-switch não | verdes | em `on` o "disparo" vira acordar; novo teste |
| `test_api_cycle_em_andamento.py` (8, 23) | `/api/cycle` repassa `cicloEmAndamento` | verdes | — |
| `test_push_marco_nao_executado.py` (73–354) | `naoExecutado` + dedupe + corpos; `:293` parametriza motivos de `PUSH_CORPOS_NAO_EXECUTADO` | verdes | motivo novo no dict exige parametrizar |
| `test_agent.py`, `test_agent_lastro_ciclo.py`, `test_agent_modo_estudo.py`, `test_agente_sem_cotacao.py`, `test_fase3_operador.py`, `test_marcos_agente.py`, `test_opcoes_lastreadas_vencimento.py`, `test_vencimento_pos_fechamento.py` | ciclo legado inteiro | verdes | só rodam `off` |
| `web/tests/test_ciclo_iphone_delega_servidor.mjs`, `test_api_parity.mjs` | cliente delega o ciclo; paridade do cliente HTTP | verdes (nenhum front muda; `test_api_parity.mjs` testa base/URL/JSON do `api.js`, não campos de posição) | — |

Nota: `tests/conftest.py` já força `B3_AGENT_FALLBACK_YAHOO=0` (autouse) e há ~130 testes que sobem o scheduler real dentro de `TestClient` (docstring do `conftest.py`): **o ramo novo do scheduler precisa ser inerte em `off`** e tolerar `once`/ausência de `_LOOP`.

### 9. Push "não executado" (quick 261211-nex): reuso para ENFILEIRAR

- **Assinaturas** `[VERIFIED: código]`:
  - `agent._cotacao_barrada(q) -> bool` (`agent.py:1421`): True só se `q["frescor"]["ok"] is False`; cotação sem chave `frescor` = legado, não barra.
  - `agent._marco_nao_executado(tipo, motivo, ticker, preco, limite=None, fonte=None) -> dict` (`agent.py:109`).
  - `agent._aviso_diario(conn, scope, kv_key, chave, ticker, texto) -> list` (`agent.py:1320`): evento `kind:"warn"` sem `tag`, dedupe 1×/(chave, dia BRT) em kv `kv_key`; best-effort. Usos: `"avisoCotacaoAtrasada"` com chave `f"{tipo}:{ticker}"` (`agent.py:1624`).
  - `agent._avisar_lastro_travado(conn, scope, ticker, texto, tipo=None) -> list` (`agent.py:1296`), kv `avisoLastroTravado`.
  - Funil: `agent.push_eventos_executados(conn, uid, res, notify_push)` (`agent.py:142`) lê `res["events"]`, filtra `e["naoExecutado"]`, dedupe `1 push por "ticker|tipo|motivo"/dia` (`_reservar_push_nao_executado`, `agent.py:123`, kv `pushMarcoNaoExecutado`), prefs `protecao`, corpo por `skill_ref.push_corpo_nao_executado` (`skill_ref.py:429`); `main._ciclo_com_push` aciona o funil quando `executed` **ou** `tem_marco_nao_executado(res)` (`main.py:5688-5697`).
- **Reuso:** o executor devolve, no mesmo dict de retorno do ciclo (`events`, `executed`, `appMode`, `cotacaoAtrasada`, `marcosBarrados`, `semCotacao`, `posicoes`, `fontes`), eventos com `naoExecutado` — o scheduler (`agent.py:2347-2361`) e `main` já leem essas chaves. Mapeamento motivo do motor → `naoExecutado.motivo`: R1 (`cotacao_atrasada`, `fora_do_pregao_corrente`, `sem_negocio_no_dia`, `carimbo_sem_fuso`, `sem_cotacao`, `fora_do_pregao_pelo_calendario`) → `cotacao_atrasada` (frase existe nos dois modos, `skill_ref.py:413,419`); R6 (`perna_vinculada_sem_cotacao_valida:*`) → `lastro` (frase existe); R2 (`sem_abertura`, `abertura_sem_prova`, `abertura_inconsistente`) **não tem frase** ⇒ cair no `fallback` do `push_corpo_nao_executado` (cortado em 110) ou **adicionar motivo novo** (`sem_abertura_confiavel`) nos dois modos de `PUSH_CORPOS_NAO_EXECUTADO` + parametrizar `test_push_marco_nao_executado.py:293`. Tetos continuam (`teto_diario`, `teto_operacao`) — mas ver R-12 (tetos não são do motor).
- **`marcos_barrados`:** manter a regra de `agent.py:1627-1628`: devolver o intervalo do usuário só quando o motivo **não** é `cotacao_atrasada`; sem isso um marco barrado no scheduler consome `intervalMin` (R-03).

### 10. Lista exata de sítios que executam/gravam ordem (para a grep da D-03)

`grep` em `server/app/*.py` por `store.sell(|store.buy(|sell_option|buy_option|abrir_call_coberta|fechar_call_coberta|comprar_put_protecao|abrir_collar|close_option_vencida|liquidar_lastreada_vencida` `[VERIFIED: código]`:

| Id | Arquivo:linha | O quê | Destino na Fase 53 |
|---|---|---|---|
| **A1** | `agent.py:1693` `store.sell(... motivo=stop/alvo, origem="automatico")` | stop/alvo de ação | **migra**: `modo != "on"` mantém; em `on` só via `executor.aplicar` |
| A2 | `agent.py:936` `store.sell_option(... origem="automatico")` | stop/alvo de opção legada | exceção nominada (Fase 3) |
| A3 | `agent.py:889` `store.close_option_vencida` | vencimento legado | exceção (Fase 3) |
| A4 | `agent.py:851` `store.liquidar_lastreada_vencida` | vencimento lastreada | exceção (Fase 3) |
| A5 | `agent.py:1087` `store.buy(... origem="automatico")` | entrada automática | exceção (D-04) |
| P1 | `pending_orders.py:363` `store.buy`; `:391` `store.sell(... origem="pendente")` | ordem pendente na abertura | exceção (D-04) |
| M1 | `main.py:3084` `store.buy` (`/api/buy`); `:3194` `store.sell` (`/api/sell`) | manual de ação | exceção (manual) |
| M2 | `main.py:3439` `store.buy_option`; `:3509`, `:4954` `store.sell_option` | manual de opção | exceção (manual) |
| M3 | `main.py:4214`, `:4855` `store.abrir_collar`; `:4671` `abrir_call_coberta`; `:4673` `comprar_put_protecao`; `:4946` `fechar_call_coberta` | collar/lastreadas | exceção (manual) |
| (defs) | `store.py` `def sell/buy/...` | definições | fora da grep |

A prova D-03 recomendada: teste `test_motor_unico_executor.py` que (a) em `on`, com getter espião e posição com stop rompido, assere que `store.sell` **não** é chamada pelo caminho A1 e que a venda sai por `executor.aplicar` (monkeypatch em `store.sell` levantando AssertionError); (b) um guardião de fonte (tokenize via `tests/fonte_python.py`, padrão A-18) que lista **todas** as ocorrências de `store.sell(` em `server/app` e compara com a lista nominal acima (falha se aparecer chamada nova fora da lista).

### 11. Harness de replay T1/T2/T3 e checador de faixa

- **Onde:** `server/tests/engine/apoio_fixtures.py` (loader `carregar_candles`, `candle_em`, `candles_do_dia`, `primeiro_candle_do_dia`, **`checar_faixa(execucao, ticker)`**: exige `minima <= preco_execucao <= maxima` do candle 5m da `hora_execucao`; usa só `.hora_execucao` e `.preco_execucao`); `apoio_replay.py` (cenários T7 e `replay_motor_detalhe`, chama `decidir` direto, 4 ticks O→H→L→C por barra, `Cotacao` sintética com abertura/mín/máx corridos); fixtures `fixtures/candles5m/{RENT3,VIVT3,WEGE3,MGLU3}.json`; casos literais em `test_engine_casos_t1_t2_t6.py` (T1 `ORDEM_T1` linha 99, executa 27,89 pela R2; T2 `ORDEM_T2` 176, stop 9,70 executa 9,68; contraste 9,85→9,75 em 166) e `test_engine_casos_t3_t4_t5.py` (T3 `O_VIVT`/`O_WEGE` 36-39, `estado_t3` 48, `cotacoes_retomada` 52; `test_t3_sem_candles_…` em 73).
- **Reuso com `run_cycle_for`:** o harness hoje chama `decidir` puro; para a Fase 53 criar `tests/engine/apoio_loop.py` (ou dentro de `test_motor_replay_loop.py`) com: banco temporário (`db.connect` + `store.ensure_defaults(c, user_id="u1")` + `set_config(appMode="operador")` + `kv_set positions/cash/agent` — idem `test_frescor_ciclo.py:_conn`, linhas 53-64), **getter injetado** que devolve, por tick, `{t, price, source, asOf: epoch, open, high, low, frescor: frescor.avaliar(asOf, agora)}`, e relógio por tick via `relogio_pregao.fixar_instante(monkeypatch, instante)` (troca `pregao.in_market_hours`/`agora_brt`, `agent._agora_brt`, `frescor.agora_brt`). `asyncio.run(agent.run_cycle_for(c, "u1", getter))` por tick; depois ler `execucoes`/`history`/`positions` e aplicar `checar_faixa` num objeto leve (`namedtuple(hora_execucao, preco_execucao)`).
- **Cenários:** T1 (RENT3 11/12, qty 500, stop 28,00, `criadaEm` na véspera 18:00; ticks 10:05:47 a 27,16 `asOf=10/12 17:00` ⇒ ENFILEIRAR; 10:12 abertura 27,89 ⇒ R2 a 27,89); T2 (MGLU3 04/12 stop 9,70, tick 11:51 a 9,68 ⇒ 9,68; e PUT com stop 9,85 e cotação cacheada 9,75 ⇒ 422, sem execução, < 1 s); T3 (VIVT3 34,50 / WEGE3 48,10 em 10/12, `ultimo_tick_em=10:00`, retomada 10:12:42 com `candles5m` ausentes ⇒ ambos R5 `atrasada=True`, `hora_gatilho=None`, motivo `sem_candles`, preços 34,40/48,05 — **equivale ao `test_t3_sem_candles_…` e NÃO ao teste com hora reconstruída**, pois a D-08 não busca candles).
- **Cuidado (corrige a expectativa de `<specifics>`):** "em `sombra`, o legado diverge onde o incidente aconteceu (RENT3 a 27,16)" só se reproduz com um getter **sem a chave `frescor`** (comportamento pré-quick 0.5: `_cotacao_barrada` devolve False sem a chave, `agent.py:1421-1429`). Com o getter de produção, o legado já barra a cotação da véspera; a divergência remanescente em T1 é a **abertura** (legado vende ao último 27,94 na 1ª cotação válida; motor a 27,89).

### 12. Como rodar os testes

- Pytest: `cd server && /Users/acamerini/dev/borisv2/server/.venv/bin/python -m pytest -q <arquivos>` (o worktree **não** tem `server/.venv`; `scripts/test.sh` já procura o venv do clone principal via `git-common-dir`). `server/pytest.ini`: `pythonpath = .`, `testpaths = tests`. Venv = Python **3.12.5** (CLAUDE.md afirma 3.14.6 para a venv local — divergente; o `python3` do PATH é 3.14.6 e **não** tem as deps).
- Rápido por plano (guardiões tocados): `pytest -q tests/engine tests/test_frescor_getter.py tests/test_frescor_ciclo.py tests/test_execucao_fora_pregao.py tests/test_execucao_fora_pregao_rotas.py tests/test_marcos_rotas.py tests/test_ciclo_imediato_apos_carteira.py tests/test_push_marco_nao_executado.py tests/test_push_payload.py tests/test_fase3_operador.py tests/test_push_funil_entrega.py tests/test_qa46_fase2_wiring.py` (medido nesta sessão, com exatamente esta lista + `tests/test_api_cycle_em_andamento.py`: **615 passed, 2 skipped em 8,5 s**).
- Suíte canônica: `bash scripts/executar.sh --testes` (backend `scripts/test.sh` + `web/tests/*.mjs`), **fora do sandbox**, 1× por onda pelo orquestrador (regra 4 do CLAUDE.md). Nesta sessão uma tentativa de `pytest -q` completo dentro do sandbox foi movida para segundo plano após 180 s e gerou dezenas de bloqueios de rede para `*.finance.yahoo.com` (há testes que alcançam o Yahoo real; o sandbox os nega) — **o baseline da suíte completa NÃO foi obtido aqui**; só o subconjunto acima (615 passed, 2 skipped). A tentativa de suíte completa foi movida para segundo plano pelo harness (job `bxz9tzhd3`), ficou com saída vazia/bufferizada e **não consegui lê-la nem encerrá-la** (o sandbox não mostra o processo e não há ferramenta de parada nesta sessão): tratar como NÃO concluída; o dono pode encerrá-la. Front: nenhuma mudança, então `npx vite build` não se aplica a esta fase.

## Runtime State Inventory

Fase aditiva (não é rename/refactor), mas altera estado persistido; inventário:

| Categoria | Itens | Ação |
|---|---|---|
| Stored data | kv `u:<uid>:positions` ganha campos aditivos (`criadaEm` por marco, marca "não validado"); `u:<uid>:history` ganha `regra_id`, `execucao_id` nas vendas do motor; kv `motorUltimoTick` (global) se adotado; **tabelas novas** `execucoes` (e `execucoes_sombra`) | `CREATE TABLE IF NOT EXISTS` em `db.init_db` (como as demais, `db.py:88+`); migração reversível = `DROP TABLE` das duas + ignorar campos extras (nenhum leitor os exige); **posições existentes ficam sem carimbo** (⇒ R3, nunca R2, A2) — documentar |
| Live service config | `B3_MOTOR_EXECUTOR` no Railway (ausente = `off`) | nenhuma ação no deploy; virada é decisão do Alex |
| OS-registered state | nenhum | nenhuma |
| Secrets/env | nenhum segredo novo | nenhuma |
| Build artifacts | `SERVER_BUILD_ID` (`main.py:1680`, `F10-20261212-01`) | bump manual no deploy (CLAUDE.md "Deploy só-backend"); fora do escopo do researcher |

## Common Pitfalls / Riscos e armadilhas

### R-01: transação sobre conexão compartilhada com `await` no meio (CRÍTICO)
**O quê:** scheduler (Task) e handlers `async def` usam a mesma `sqlite3.Connection` (thread do event loop, `db.py:51-77`). Se houver `await` entre `BEGIN IMMEDIATE` e `COMMIT`, outra corrotina executa `kv_set` ⇒ `conn.commit()` (`db.py:459`) **comita o meio da transação do executor**, ou escreve dentro dela.
**Como evitar:** bloco BEGIN→COMMIT 100% síncrono, curto, sem rede e sem `await`; teste que roda, em paralelo, um handler escrevendo `kv_set` durante a transação (via thread auxiliar com conexão própria, esperando `database is locked`) e um teste de fonte que proíbe `await` dentro do `with db.transacao`. Rollback em `BaseException`.

### R-02: variantes sem commit
Todo `kv_set`/`set_position`/`_bump_ops`/`push_events` comita. Dentro da transação usar só `kv_set(commit=False)` e o núcleo de venda extraído. Eventos, `push_agent_log`, push: **depois** do COMMIT.

### R-03: `ultimo_tick_em`, cadência de A1 e ORÇAMENTO da brapi (CRÍTICO; decisão para o Alex)
`decidir` marca `atrasada` se `lacuna > limiar_lacuna_s=600` (`decidir.py:171-173`, `watchdog.segundos_sem_tick`). `intervalMin` default 15 min (`agent.py:1151`): se o executor roda A1 por usuário a cada 15 min e passa `ultimo_tick_em = última passada do usuário`, **toda** execução vira `R5-ATRASO`/`atrasada=True`/`hora_gatilho=None`. Duas saídas, com custo diferente (NÃO resolvido aqui):

| | Opção A: A1 a cada tick base (300 s), independente de `intervalMin` | Opção B: manter a cadência `intervalMin`; `ultimo_tick_em` = vivacidade GLOBAL do laço |
|---|---|---|
| `ultimo_tick_em` | do laço (kv global, p.ex. `motorUltimoTick`, ou o `agentHeartbeat` anterior lido ANTES de ser sobrescrito, `agent.py:2038-2043`) | idem |
| Custo de cotações | ~95 ticks/dia útil (10:00–17:55 a cada 5 min) × ~21 dias × T tickers distintos: **T=10 ⇒ ~20 mil requisições/mês só do agente, contra o orçamento de 15 mil/mês do app inteiro** (ADR-010 dec. 3). O cache `_spot_ttl` (default 300 s, `candle_provider.py:479-483`) NÃO mitiga: o TTL é igual ao tick. H-01 ainda amplia o conjunto de contas | igual a hoje (só serverEnabled a cada `intervalMin`; contas sem `serverEnabled` só quando o app abre/PUT acorda) |
| Efeito colateral | estourada a fatia `agente`, as cotações caem no Yahoo, que **não tem `open`** ⇒ R2 enfileira mais | nenhum |
| O que se perde | nada | execução pode sair até `intervalMin` (15 min) depois do cruzamento **sem** ser marcada `atrasada`, e `hora_gatilho = as_of`. **O preço continua seguro**: `min(gatilho, último)` na R3 e gap tardio com abertura provada |

Recomendação conservadora de orçamento: **Opção B como padrão**, medir o uso real da fatia `agente` em `sombra`, e só então avaliar A. Em qualquer opção, `ultimo_tick_em` NUNCA é por usuário. Alternativa descartável: subir `limiar_lacuna_s` (muda a semântica da R5 do ADR; evitar). Decisão do planner/Alex (Open Question 3).

### R-04: D-09 não bloqueia sozinha quando há cotação fresca da call (CRÍTICO, segurança financeira)
`decidir.py:271-297`: com `posicoes_opcao` contendo a CALL vendida e **cotação fresca da call em `cotacoes`**, a decisão é `EXECUTAR` da ação **mais** uma perna R6 de recompra (`grupo` preenchido, `_perna_de_recompra`, `decidir.py:138`). Hoje o bloqueio acontece porque o executor **não coloca cotação de opção em `cotacoes`** ⇒ `avaliar_perna_coberta(..., cot_opcao=None)` ⇒ `perna_vinculada_sem_cotacao_valida:sem_cotacao` ⇒ `ENFILEIRAR R6-PERNA` (`opcoes.py:62-65`). **Regras para o executor:** (1) `cotacoes` só com tickers de AÇÃO; (2) **recusa explícita**: qualquer `Decisao` EXECUTAR com `grupo is not None` ou `regra_id == R6_PERNA` ⇒ não aplicar, `ERROR` no obslog, tratar como `lastro`; (3) além disso, guarda determinística própria: `qty_livre(pos) < pos.qty` (há `qtyTravada`) ⇒ não montar a `Ordem`, usar `_avisar_lastro_travado` + `naoExecutado(lastro)` (idêntico ao legado) — assim o comportamento não depende de o motor "acertar por omissão"; (4) mapeamento de opção corrompido ⇒ bloquear a ação, nunca omitir a call. Teste: posição com CALL vendida **e** cotação da call injetada no getter ⇒ nada vende.

### R-05: id da `Ordem` e R8 (CRÍTICO)
A chave R8 é `sha256(ordem_id | pregão | regra)` (`idempotencia.py:11-17`) e `decidir` dedupa por `(ordem, dia)` sobre as três regras executáveis (`decidir.py:53, 184-191`). `id = f"{ticker}:stop"` faria uma **recompra no mesmo dia** (mesmo ticker, novo stop) cair em `ja_executada` e **nunca mais disparar naquele pregão**. O id precisa de componente de instância: `f"{uid}:{ticker}:{STOP|ALVO}:{int(criadaEm.timestamp())}"` (vigência do gatilho atual; legado sem carimbo ⇒ usar `abertaEm`+`qty` ou 0). Efeito colateral aceitável: trailing que sobe o stop muda o id (a ordem anterior não foi executada, então nenhuma chave existe). Teste: vender por stop, recomprar a mesma ação com stop novo no mesmo dia, cruzar o novo stop ⇒ executa.

### R-06: 400 × 422 e o texto codificado no CLAUDE.md
Hoje `validar_marcos(..., preco=preco_ref)` (`main.py:3292`) devolve 400 para stop ≥ cotação. O CLAUDE.md do projeto codifica "geometria impossível ⇒ RECUSADA com motivo PT-BR … (stop ≥ cotação …)" como 400 (Fase 50 D-11/D-12). Em `on` o caso "lado errado contra cotação válida" vira **422**; para isso a rota deve chamar `validar_marcos` **sem `preco`** (só estrutura/PM) e delegar o lado ao `validar_ordem_ao_salvar`. Exige **nota datada** no guardião e no texto do CLAUDE.md (guardiões não se apagam; reversão deliberada atualiza o guardião com nota). Em `off` fica 400.

### R-07: trilha de sombra não pode contaminar `chaves_executadas`
`EstadoMotor.chaves_executadas` em `on` = chaves de `execucoes` com `modo='on'` **do pregão corrente** (ou todas do usuário; barato com UNIQUE/índice). Sombra em tabela **separada** (`execucoes_sombra`) ou coluna `modo` com índice `UNIQUE(user_id, chave_idempotencia, modo)` e consulta sempre filtrando `modo='on'`. Recomendação: tabela separada — impossível confundir por erro de `WHERE`. Em sombra, `decidir` roda com `chaves_executadas` vazio **por chamada** + dedupe próprio do tick para não logar a mesma divergência 12×/hora.

### R-08: `validar_ordem_ao_salvar` devolve 409 sem cotação válida
`regras.py:236-243`. H-03 diz "sem 409". A rota deve **interceptar**: `codigo==409` ⇒ gravar com marca "não validado" (200), nunca propagar 409. Mudar o motor para isso exigiria bump de `VERSAO_MOTOR` (evitar nesta fase).

### R-09: acordar durante ciclo em andamento
`_CYCLE_BUSY` (`agent.py:1185`) faz o ciclo devolver `skipped`. Se o PUT acorda o loop enquanto o ciclo daquele escopo roda, o novo stop não é visto pelo ciclo corrente (que leu `positions` antes) e a passada seguinte só vem no próximo tick (≤ 5 min). **Fix:** `_ACORDADOS` é re-adicionado quando `skipped`; ou marca "sujo" que força uma 2ª passada logo após `discard` do `_CYCLE_BUSY`.

### R-10: H-03 × gap legítimo de abertura (QUESTÃO PARA O ALEX)
"Stop do lado errado no 1º ciclo com cotação válida ⇒ avisa e NÃO executa" é **indistinguível** do caso T1 (stop 28,00 salvo à noite sem cotação validada; abre a 27,89). Num PUT noturno, "não validado" + gap de abertura abaixo do stop ⇒ o stop nunca dispara, mesmo sendo exatamente a proteção que o usuário queria. **Critério discriminante proposto (a decidir pelo Alex, NÃO resolvido aqui):** a marca "não validado" só vale se o stop foi salvo **depois** do último fechamento conhecido e comparado ao **último preço visto ao salvar** — se havia um preço de referência (mesmo velho, p.ex. `previousClose` ou o último `price` do cache/`candle_cache`) **acima** do stop no salvamento, o stop era "do lado certo" quando foi armado e um gap abaixo dele é execução legítima (R2), não erro; só quando a referência de salvamento já estava abaixo/igual ao stop é "lado errado" de fato. Registrar a referência (`precoRefSalvar`, `fonteRef`, `refEm`) junto com a marca. Sem decisão, aplicar a regra literal da H-03 e documentar o risco.

> **Nota de superação (2026-12-12, revisão pós-gate rodada 1):** o critério proposto acima e a regra literal da D-13 foram SUBSTITUÍDOS pela variante estreita com adendo do Gate 53-13 item 4 (`53-CONTEXT.md`, "### Gate 53-13 (2026-12-12)"). O critério passou a ser o instante do salvamento (`salvoEm`) comparado ao início do contínuo do pregão em que aparece a 1ª cotação válida. A referência (`precoRefSalvar`/`fonteRef`/`refEm`) fica só para auditoria e texto. Quem implementa segue o 53-05 (`revalidar_nao_validado`), não este parágrafo. Texto original preservado acima.

### R-11: guardiões de fonte que contam texto em `agent.py` e `main.py` (quebram até em `off`)
`test_push_payload.py:190,205`, `test_frescor_ciclo.py:281-284`, `test_fase3_operador.py:275-310`, `test_qa46_fase2_wiring.py:59-75`, `test_push_funil_entrega.py:205-229`, `test_execucao_fora_pregao_rotas.py:238-258` (lista completa e o que contam na tabela do item 8). Regras de implementação: (1) não adicionar `pnl = store.sell(`, `skill_ref.push_titulo(` nem `_avisar_protecao_sem_operador(conn)` novos em `agent.py`; (2) o guardião `test_fase3_operador.py:275-288` faz `corpo.split("await asyncio.sleep(interval)", 1)[0]`: se a string sumir, `[0]` passa a ser o corpo INTEIRO e a asserção continua passando — o guardião **não quebra, fica vacuo** (perde a âncora silenciosamente). Não manter um `sleep` morto só para ele: **re-ancorar** o teste na nova espera (`asyncio.wait_for(_WAKE.wait()`) com NOTA datada, e adicionar asserção de que a chamada existe; (3) nada de `store.sell(`/`store.set_position(` antes de `if not in_market_hours():` em `_run_cycle_inner`; (4) manter `_ciclo_com_push(` nas três funções de `main.py` e não tocar a lista de rotas com `_recusar_execucao_fora_do_pregao(`; (5) todo código novo grande vai para `executor.py`/`calendario_pregao.py`, deixando `agent.py`/`main.py` com ramos finos por `modo()`.

### R-12: tetos e política do produto não são do motor
`decidir` não conhece `maxOpsDia`, `maxValorOp`, `mode=="sinalizar"`, `rules.stop/alvo` desligadas, Modo Estudo (que força `mode="sinalizar"`, `agent.py:1128-1130`), nem `serverEnabled` para o push (`agent.py:1655,1670,1682`, `if ag.get("serverEnabled")`). Em `on` o executor deve manter, **após** a decisão EXECUTAR e **antes** do `aplicar`: modo `sinalizar` ⇒ evento "Sinal do agente", sem executar; `rules.stop/alvo` ⇒ não montar a `Ordem` do tipo desligado; tetos ⇒ `naoExecutado`. **Tensão com H-01:** `naoExecutado`/push hoje só sai com `serverEnabled`; H-01 diz que `serverEnabled` controla só a entrada. Decidir (Open Question 2) se contas sem `serverEnabled` passam a receber o push de proteção barrada (recomendado: sim, é a razão da H-01) — muda `agent.py:1655-1682` só no ramo `on`.

### R-13: divergências esperadas da sombra além das 3 do CONTEXT
(4) **ALVO**: legado vende ao último (≥ alvo), motor executa no limite (`regras.py:188-205`) ⇒ preço diferente em todo alvo com último > alvo; (5) **abertura/gap**: R2 do motor × último do legado no 1º tick válido; (6) **R5/A5**: gatilho cruzado na lacuna e preço de volta ao lado bom — o motor executa (`decidir.py:236-248`), o legado não vê (`breach` só com o último); (7) **A13**: stop e alvo na mesma posição no mesmo tick — o motor executa o de menor `id` e `NADA` no outro (`decidir.py:193-201, 299-304`); (8) **frescor**: R1 do motor é mais estrita que `app.frescor` (futuro > 60 s recusado; `inicio_continuo` do dia, `sem_negocio_no_dia`, sessão ≠ contínuo) — ver docstring `regras.py:60-70`. Rotular todas na trilha de sombra, senão o critério de virada da D-02 fica ilegível.

### R-14: Python/sqlite em produção
Produção 3.12.7 (CLAUDE.md), venv local 3.12.5: `BEGIN IMMEDIATE` com `isolation_level=""` legado funciona nos dois (probe). Não usar `autocommit=` (3.12+ API) para não depender de versão.

### R-15: staging não exercita `on` fora do horário (ver item 5).

### R-16: log de valor inválido de `B3_MOTOR_EXECUTOR` a cada tick
Ler a env a cada chamada (várias por tick) inundaria o `obslog` (buffer de 500) com `ERROR`. Deduplicar por (valor inválido, dia) em memória; manter fail-closed (`off`).

### R-17: `Ordem`/`PosicaoOpcao`/`Cotacao` levantam em dado corrompido
`Ordem.__post_init__` (`tipos.py:111-122`): `qtd` precisa ser `int > 0` (não `bool`), `gatilho` finito > 0; `pos["qty"]` pode vir float/str de dado antigo. Montar `Ordem` dentro do `try` por posição (como o M9 do legado, `agent.py:1506-1511`); falha ⇒ evento warn e **sem** execução daquela posição.

### R-18: "rollback sem deploy" (D-02) e Railway `[ASSUMED]`
`os.environ` só muda no restart do processo. No Railway, alterar uma variável de serviço costuma disparar redeploy/restart `[ASSUMED]`. Efeito prático: a válvula é "ao vivo" no código, mas o rollback real = reiniciar o processo (segundos). Isso é benigno aqui (idempotência persistida; `_CYCLE_BUSY`/`LAST_USER_RUN` em memória recomeçam do zero, `ultimo_tick_em` persistido mede a lacuna do restart e marca R5 corretamente). Se o Alex quiser valvula de fato instantânea, existe o padrão de override em `admin_config` do kill-switch (`agent.kill_switch_on`, `agent.py:319-351`, `db.admin_config_get`, `db.py:789`) — alternativa, não pedida.

## Code Examples

### Montar `Cotacao` (esboço)
```python
# app/executor.py — fonte única do relógio: frescor.agora_brt()
def cotacao_do_getter(t, q, agora, cal):
    asof = q.get("asOf")
    if asof is None and isinstance(q.get("frescor"), dict):
        iso = q["frescor"].get("asOf")             # ISO BRT gerado por frescor.avaliar
        as_of = datetime.fromisoformat(iso) if iso else None
    else:
        as_of = datetime.fromtimestamp(int(asof), BRT) if asof is not None else None
    sessao = cal.sessao_em(as_of) if as_of else Sessao.FECHADO
    return Cotacao(ticker=t, preco=q["price"], as_of=as_of, fonte=q.get("source") or "desconhecida",
                   sessao=sessao,
                   houve_negocio_no_dia=bool(as_of and as_of.astimezone(BRT).date() == agora.date()
                                             and sessao is Sessao.CONTINUO),
                   abertura=q.get("open"), minima=q.get("low"), maxima=q.get("high"))
```

### Aplicar uma `Decisao` EXECUTAR (esboço; NENHUM await)
```python
def aplicar(conn, uid, dec, ordem, ctx):        # síncrona de ponta a ponta
    with store.ORDER_LOCK:
        if conn.in_transaction:                 # transação alheia pendurada na conexão compartilhada:
            raise RuntimeError("transação aberta")  # falha FECHADA; nunca comitar escrita parcial de outro
        with db.transacao(conn):                # BEGIN IMMEDIATE ... COMMIT/ROLLBACK
            ag = store.get(conn, "agent", user_id=uid)   # RELER aqui: push_events/putAgent também escrevem `agent`
            positions = store.get(conn, "positions", user_id=uid)
            pos = next((p for p in positions if p["t"] == dec.ticker), None)
            if pos is None or int(pos["qty"]) < dec.qtd or _marco_mudou(pos, ordem):
                return None                     # decisão obsoleta: próximo tick decide
            if _chave_ja_gravada(conn, uid, dec.chave_idempotencia):
                return None                     # R8 também no banco (UNIQUE protege o resto)
            cash = store.get(conn, "cash", user_id=uid)
            history = store.get(conn, "history", user_id=uid)
            positions, cash, history, pnl = store.venda_nucleo(positions, cash, history, dec, ...)
            db.kv_set(conn, "positions", positions, user_id=uid, commit=False)
            db.kv_set(conn, "cash", cash, user_id=uid, commit=False)
            db.kv_set(conn, "history", history, user_id=uid, commit=False)
            db.kv_set(conn, "agent", {**ag, "opsToday": n, "opsDate": hoje}, user_id=uid, commit=False)
            conn.execute("INSERT INTO execucoes(...) VALUES (...)", (...))   # UNIQUE(user_id, chave)
    return pnl                                   # eventos/push só depois, fora da transação
```
`store.venda_nucleo` = o miolo hoje em `store.sell` (`store.py:1032-1043`): `pnl = round((price - pos["avg"]) * sold, 2)`, remoção/redução da posição, `cash`, entrada de `history` com `motivo`, `origem`.

### Esquema sugerido de `execucoes` (aditivo, `CREATE TABLE IF NOT EXISTS`)
```sql
CREATE TABLE IF NOT EXISTS execucoes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  chave_idempotencia TEXT NOT NULL,
  ordem_id TEXT NOT NULL, ticker TEXT NOT NULL, lado TEXT NOT NULL, qtd INTEGER NOT NULL,
  preco_gatilho REAL NOT NULL, hora_gatilho TEXT, motivo_hora_gatilho TEXT,
  preco_execucao REAL NOT NULL, hora_execucao TEXT NOT NULL,
  cotacao_as_of TEXT NOT NULL, idade_cotacao_s INTEGER NOT NULL, fonte TEXT NOT NULL,
  regra_id TEXT NOT NULL, versao_motor TEXT NOT NULL, atrasada INTEGER NOT NULL,
  modo TEXT NOT NULL, criado_em TEXT NOT NULL,
  UNIQUE(user_id, chave_idempotencia)
);
-- execucoes_sombra: mesmas colunas + campos do legado para comparar (executou_legado, preco_legado, divergencia_rotulo); SEM UNIQUE de chave R8.
```
(Campos de `Execucao`: `tipos.py:191-203`; idade = `hora_execucao - cotacao_as_of`.) Datas como ISO com fuso (BRT).

## State of the Art

| Antes | Agora | Quando | Impacto |
|---|---|---|---|
| A1 decide por `price <= stop` no último, sem carimbo | `decidir` R1–R8 com cotação carimbada e calendário | Fase 52 (núcleo) / 53 (integração) | execução no pior caso permitido, gap na abertura, idempotência persistida |
| 3 commits por venda, sem idempotência | 1 transação + `execucoes` UNIQUE | Fase 53 | atomicidade e reprocessamento seguro |
| ciclo imediato executa dentro do PUT/buy/sell | só acorda o loop (em `on`) | Fase 53 | fecha o incidente MGLU3 (execução implícita do PUT) |

**Descontinuado nesta fase:** nada é removido (D-03); o legado de A1 vira ramo `modo != "on"`.

## Assumptions Log

| # | Claim | Seção | Risco se errado |
|---|-------|-------|-----------------|
| A1 | Alterar uma variável de ambiente no Railway dispara redeploy/restart do serviço | R-18 | "rollback sem deploy" pode ter latência/comportamento diferente; baixo (idempotência cobre) |
| A2 | `regularMarketOpen/High/Low` do Yahoo v7 (`/v7/finance/quote`) existem na linha de cotação | Item 4 | se ausentes, R2 enfileira no fallback (já é o caso normal da D-08); sem fixture v7 NÃO verificado |
| A3 | Valor de `regularMarketOpen/DayHigh/DayLow` da brapi antes do 1º negócio e logo após a abertura é coerente com o dia corrente | Item 4 | R2 poderia executar numa abertura velha se os 3 campos viessem do dia anterior; **não medido** — medir em sombra (log, sem requisição nova) |
| A4 | Contas reais têm `optionPositions` com o formato `side/optionType/expiration` lido de `store.py` (abrir_call_coberta) | Item 1 | mapeamento errado ⇒ motor sem a call ⇒ venda descoberta; mitigado por guarda determinística (R-04.3) |

## Open Questions (RESOLVED)

1. **Toast "Ciclo executado." em `on` sem mudança de front**
   - Sabe-se: `/api/cycle` não devolve `executed`; `App.jsx:10865` só troca o texto se `mercadoFechado`/`cicloEmAndamento`.
   - Falta: aceitar a imprecisão do toast (D-06 diz "sem mudança de front") ou emprestar `cicloEmAndamento`+`mensagem`.
   - Recomendação: devolver `cicloEmAndamento: true` e `mensagem` honesta em `on`; registrar como decisão.
   - **RESOLVED → D-10** (CONTEXT; implementada no 53-07; confirmação no gate 53-13).
2. **Push de proteção para contas sem `serverEnabled`** (R-12): o funil só marca `naoExecutado` com `serverEnabled`; H-01 estende a proteção a essas contas. Recomendar liberar o push no ramo `on`.
   - **RESOLVED → D-11** (CONTEXT; 53-09; confirmação no gate 53-13).
3. **Cadência de A1, `ultimo_tick_em` e orçamento da brapi** (R-03): A (a cada 300 s) custa ~20 mil requisições/mês com T=10 tickers (orçamento do app inteiro: 15 mil); B (manter `intervalMin`, `ultimo_tick_em` global) é o padrão conservador e perde só a marcação `atrasada` de execuções até `intervalMin` tardias. Decidir com o Alex; medir a fatia `agente` em `sombra`.
   - **RESOLVED → D-12** (Opção B; 53-05/53-10) + pendência H-01 × D-08 (cotação só de cache no tick) no gate 53-13.
4. **Critério discriminante da H-03 × gap** (R-10).
   - **RESOLVED → D-13** (texto literal do CONTEXT; 53-05; variante estreita só com aval no gate 53-13). *(2026-12-12: superado. O Gate 53-13 item 4 adotou a variante estreita com adendo, mais o esclarecimento do CONTEXT: gap legítimo só se o salvamento foi antes do contínuo E a referência estava do lado certo.)*
   - **Nota de superação (2026-12-12, revisão pós-gate rodada 1):** o gate 53-13 trocou a regra literal pela variante ESTREITA com adendo (item 4): o critério é `salvoEm` × início do contínuo do pregão da 1ª cotação válida, e `lado_errado` limpa com cotação válida do lado certo. O literal acima está superado; vale o 53-05.
5. **D-09: parte livre sem proteção até a Fase 3** (trade-off já aceito pelo Alex; nenhum achado novo o reabre, mas a guarda `qty_livre` do R-04.3 o implementa de forma determinística).
   - **RESOLVED → D-09** (confirmada pelo Alex; guarda `qty_livre` no 53-05 e no 53-06).
6. **Tipo da `Ordem` de stop** (`STOP_LOSS` × `TRAILING`): regras idênticas em `regras.py`; recomendar `STOP_LOSS`/`ALVO` apenas, rótulos refinados na Fase 4.
   - **RESOLVED → STOP_LOSS e ALVO** (53-05 `montar_ordens`; rótulos refinados na Fase 4).

## Environment Availability

| Dependência | Requerida por | Disponível | Versão | Fallback |
|---|---|---|---|---|
| Python venv do clone principal (`/Users/acamerini/dev/borisv2/server/.venv`) | pytest | ✓ | 3.12.5 | `scripts/test.sh` já a localiza |
| `python3` do PATH | — | ✓ mas sem deps do projeto | 3.14.6 | não usar |
| `server/.venv` no worktree | pytest | ✗ | — | usar a do clone principal |
| Rede (Yahoo/brapi) dentro do sandbox | testes que alcançam o provedor | ✗ (negada) | — | rodar a suíte completa fora do sandbox (`scripts/executar.sh --testes`) |
| Node/npm + `web/node_modules` | suíte web (não muda nesta fase) | não verificado | — | só no fechamento canônico |
| SQLite (stdlib) | tudo | ✓ | embutido no 3.12 | — |

Nenhuma dependência bloqueante.

## Security Domain

`workflow.nyquist_validation: false` em `.planning/config.json` ⇒ seção "Validation Architecture" omitida (comandos no item 12). `security_enforcement` ausente ⇒ habilitado.

### Categorias ASVS aplicáveis
| Categoria | Aplica | Controle |
|---|---|---|
| V4 Controle de acesso | sim | `current_scope`/`require_user` já gateiam as rotas; o executor só opera sobre o `scope` da própria requisição/loop; PUT e acordar nunca recebem `uid` do corpo |
| V5 Validação de entrada | sim | `_marco_num`, `validar_marcos` (400), `validar_ordem_ao_salvar` (422); `Ordem`/`Cotacao` validam tipos; dado corrompido ⇒ fail-closed |
| V6 Criptografia | não | — |
| V7/V10 integridade de dados | sim | transação única + UNIQUE `(user_id, chave_idempotencia)` |
| V2/V3 | não alterados | — |

### Ameaças conhecidas
| Padrão | STRIDE | Mitigação |
|---|---|---|
| Execução duplicada por retry/sobreposição de ciclos | Tampering | R8 persistida, UNIQUE, `_CYCLE_BUSY`, re-leitura dentro da transação |
| Venda de ação coberta (call descoberta) | Tampering/Repúdio | R-04 (3 camadas) |
| Dado velho/de outro pregão vira preço de execução | Tampering | R1/R2 do motor + calendário próprio; fonte e idade gravadas |
| Escrita parcial (cash sem history) | Tampering | transação única; rollback em exceção |
| Vazamento de segredos | Info disclosure | nenhuma credencial nova; `BRAPI_TOKEN` segue só em env do servidor |
| IA calculando número financeiro | Tampering | nenhum LLM no caminho; tudo determinístico (princípio 5) |

## Project Constraints (from CLAUDE.md)

- Princípio 5/guardrail financeiro: cotação, posição, ordem, saldo, custo, pnl e drawdown só por regra determinística; pnl vem do núcleo de venda, nunca recomposto fora (guardião `test_push_payload.py:190`).
- Manchete do card só do motor determinístico; IA só explica.
- **Stop/alvo nunca vetados** por parecer; geometria impossível recusada no motor com motivo PT-BR; marco legado inválido não dispara venda (D-13).
- Paridade `defaults.py`↔`catalog.js` e `deviceStore`↔`serverStore`: **nenhum campo/método novo no cliente** nesta fase (campos de posição são do servidor; `_adotarCarteiraDoServidor` substitui `positions` inteira).
- Guardiões de teste não se apagam (reversão deliberada atualiza com nota); histórico (`qa/`, `ESTADO-*`) não se reescreve.
- Validação: suíte canônica `bash scripts/executar.sh --testes` (as duas suítes) 1× por onda, pelo orquestrador, fora do sandbox; `App.jsx` nunca lido inteiro; executor roda só os guardiões que o plano toca; sem `cap copy ios`; `npx vite build` só se `web/src` mudar (não muda).
- **Não chamar** mutadores do `gsd-sdk` (`state.advance-plan`, `state.record-session`, `state.record-metric`, `state.add-decision`); editar `.planning/STATE.md` à mão e conferir `git diff`.
- Publicação: `scripts/bump.sh` antes de `publicar-web.sh`; deploy só-backend com bump manual de `SERVER_BUILD_ID` (`main.py:1680`); `B3_MOTOR_EXECUTOR` ausente = `off`; nunca editar `server/web_dist`.
- Fontes de dados: brapi master com orçamento de 15k/mês, Yahoo backup/intraday (ADR-001/008); **zero requisição nova** (D-08).
- Segredos nunca em comando nem no bundle.
- Estado completo (princípio 9): ordem rejeitada, dado atrasado, mercado fechado — por isso o ENFILEIRAR precisa de evento/push, nunca silêncio.
- Tudo em PT-BR; nada de linguagem de enriquecimento.

## Recomendação de decomposição em planos/ondas

Sugestão (o planner decide). Cada onda termina com os guardiões tocados verdes; a suíte canônica roda 1× por onda pelo orquestrador.

**Onda 1 — base aditiva e inerte (sem efeito em `off`)**
- 53-01 Persistência: `db.kv_set(commit=True)` + `db.transacao()`; `CREATE TABLE IF NOT EXISTS execucoes` e `execucoes_sombra` em `init_db`; testes de transação (rollback, commit, `database is locked`, ausência de `await`).
- 53-02 Insumos: `open/high/low` nos três mapeadores (+ `peek_quote` cache-only em `candle_provider`); `CalendarioPregao` + guardião H-05 contra `CalendarioB3` na janela de vigências; `executor.modo()` (válvula, dedupe do ERROR). Atualizar `test_frescor_getter.py` com NOTA (aditivo).
- 53-03 Carimbo de vigência: `criadaEm` por marco em `set_position`/`store.buy` (ambos os ramos) e marca "não validado"; extrair `store.venda_nucleo` (e `sell` legado passa a usá-la, mesma saída); testes de que `off` não muda comportamento.

**Onda 2 — executor e sombra (ainda sem efeito em `off`)**
- 53-04 `executor.py`: `montar_estado/ordens/cotacoes`, mapeamento de opções (D-09 + guarda `qty_livre`), id de ordem com instância (R-05), `aplicar` (transação, re-leitura, tetos, modo sinalizar), recusa de `grupo`/R6, revalidação de "não validado" (H-03), eventos/`naoExecutado`, `ultimo_tick_em` persistido do laço.
- 53-05 Sombra: ramo em `_run_cycle_inner` no ponto de `_gatilho_saida`, tabela de sombra, rotulagem das divergências esperadas (CONTEXT 1–3 + R-13 4–8), log WARNING; garantir `try/except` que nunca altera o legado. **Preservar literais dos guardiões (R-11).**

**Onda 3 — `on` no loop e gatilhos**
- 53-06 Loop: A1 para contas Operador com marcos (H-01, enumerador novo; cadência conforme Open Question 3, padrão Opção B), ramo `on` em `_run_cycle_inner` (legado atrás de `modo != "on"`), `agent.acordar` + `wait_for` + passada rápida + re-enfileirar em `_CYCLE_BUSY`; re-ancorar `test_fase3_operador.py:275-288` na nova espera, com NOTA datada (o guardião ficaria vacuo; R-11).
- 53-07 Rotas: `_ciclo_com_push` com ramo `on` (acordar, `acordado:true`), `/api/cycle` e `run-now` com respostas aditivas (Open Question 1), `PUT /api/position` em `on` (400 geometria sem preço, 422 via `validar_ordem_ao_salvar`, marca "não validado", sem rede, < 1 s). Reconciliar os "400 da Fase 50" com NOTA datada.

**Onda 4 — prova e fechamento**
- 53-08 Replay T1/T2/T3 em `on` pelo `run_cycle_for` (harness `apoio_loop`), `checar_faixa` zero violações, mesma decisão do `decidir` puro; sombra com getter sem `frescor` mostrando a divergência histórica; teste de < 1 s do PUT com getter de rede que falha; grep/guardião nominal de `store.sell(` (D-03); teste de recompra no mesmo dia (R-05) e de CALL vendida com cotação da call (R-04).
- 53-09 Docs: nota datada no guardiões e no CLAUDE.md (R-06), `DECISIONS.md`, ADR-028 adendo (divergências R-13, Open Questions resolvidas), instrução de medição D-08 (log de `open/low/high` nos primeiros 20 min), runbook de virada `off→sombra→on` e rollback.

Dependências: 53-01 → 53-04/53-05; 53-02 e 53-03 → 53-04; 53-04 → 53-06/53-07; 53-06 e 53-07 → 53-08. Ondas 1 e 2 podem usar subagentes Sonnet em paralelo dentro da onda onde os arquivos não se sobrepõem (`db.py`, `executor.py`, mapeadores, `store.py`).

## Cobertura das decisões (substitui `phase_requirements`)

| Decisão | Achado que a viabiliza / ponto de atenção |
|---|---|
| H-01 | enumerar contas Operador com marcos em `on` (hoje só `list_server_users`, `agent.py:1853`); R-03, R-12 |
| H-02 | `frescor.max_idade_s()` já ao vivo; gravar `idade_cotacao_s` e `fonte` em `execucoes` |
| H-03 | marca "não validado" + revalidação (R-08, R-10) |
| H-04 | `validar_ordem_ao_salvar` → 422 (R-06, R-08) |
| H-05 | `CalendarioPregao` + guardião (item 5) |
| H-06 | passar `time(*pregao.corte_vencimento(dia))` |
| H-07 | nenhum front |
| D-01..D-03 | `modo()` (padrão 1), sombra (R-07, R-13), grep nominal (item 10) |
| D-04 | só A1 migra (item 10) |
| D-05 | carimbo em `set_position`/`buy` (item 1) e id de instância (R-05) |
| D-06 | acordar-por-escopo (item 2), R-09, Open Question 1 |
| D-07 | `peek_quote` + R-06/R-08 (item 6) |
| D-08 | mapeadores aditivos; "não medido; R2 enfileira" + correção da janela (item 4) |
| D-09 | R-04 |

## Sources

### Primary (HIGH — código lido nesta sessão)
- `server/boris_engine/{tipos,decidir,regras,opcoes,idempotencia,watchdog,calendario,__init__}.py`
- `server/app/{agent,store,db,frescor,pregao,brapi,yahoo,candle_provider,main,skill_ref,setups}.py` (trechos citados com linha)
- `server/tests/{conftest,relogio_pregao,fonte_python}.py`, `server/tests/engine/{apoio_fixtures,apoio_replay,test_engine_casos_t1_t2_t6,test_engine_casos_t3_t4_t5,test_engine_t7_replay}.py`, e os guardiões nomeados no item 8
- `server/tests/engine/fixtures/quotes_raw/*.json`
- `web/src/{persistence,api}.js`, `web/src/App.jsx` (trechos 8100-8135, 10855-10905)
- `docs/adr/028-semantica-de-ordens.md` (§4.1, 4.5, 4.6, 4.9, 6, 7, 7.1)
- `.planning/phases/52-motor-de-decisao-nucleo-puro/{52-PLANO-FASE0,52-PROMPT-ORIGEM}.md`, `.planning/phases/53-.../53-CONTEXT.md`, `.planning/config.json`
- Execução: pytest dos subconjuntos (496 e 615 passed, 2 skipped, 5-9 s); probe de `BEGIN IMMEDIATE`/rollback/`database is locked` em Python 3.12.5.

### Secondary / Tertiary
- Nenhuma fonte web foi usada (a pesquisa é de código). Nenhum dado de produção foi tocado.

## Metadata

**Confidence breakdown:**
- Padrão de stack: HIGH (nenhuma dependência nova)
- Arquitetura/transação/acordar: HIGH (código e probe de sqlite)
- Provedores de dados no pregão (`open/high/low` de manhã): LOW/não medido, declarado como tal
- Pitfalls: HIGH para R-01..R-09/R-11 (derivados do código); MEDIUM para R-10/R-18

**Research date:** 2026-12-12
**Valid until:** enquanto `agent.py`, `main.py`, `store.py` e `db.py` não mudarem (linhas citadas são de HEAD `7682b06c`); revalidar linhas se qualquer outra fase mexer nesses arquivos.
