# Phase 53: Motor de Decisão — Fase 2: integração - Context

**Gathered:** 2026-12-12
**Status:** Ready for planning (D-01..D-09 confirmadas pelo Alex em 2026-12-12)

> **Nota de origem.** A sessão foi aberta com `/gsd-discuss-phase 53`, mas o
> hook de sessão autônoma bloqueou o `AskUserQuestion` ("não pergunte; escolha
> a opção mais conservadora e reversível e registre"). As decisões D-01..D-08
> (e D-09) abaixo são a escolha conservadora de cada área em aberto, registradas também
> em `DECISIONS.md` (2026-12-12, "Fase 53, decisões provisórias"). **Confirmadas
> todas, sem troca, pelo Alex em 2026-12-12 ("Confirmo todas"), incluindo o
> trade-off da D-09.** Agora valem como travadas, igual às herdadas.

<domain>
## Phase Boundary

O loop do agente no servidor passa a ser o executor único das saídas de ação
(stop e alvo, caminho A1 do recon): monta `EstadoMotor` e `Cotacao` carimbada,
chama `boris_engine.decidir` com o calendário de `app.pregao` injetado e aplica
cada `Decisao` numa transação SQLite própria, com chave de idempotência
persistida. Os gatilhos HTTP deixam de executar e só acordam o loop. O
`PUT /api/position/{t}` vira validar (R4 → 422) e persistir, sem ciclo e em
menos de 1 s. Tudo atrás de uma chave operacional com modo sombra, desligada
por padrão.

Fora da fronteira: opções (A2 stop/alvo de opção legada, A3/A4 vencimento,
R6 atômica, ATRIBUIÇÃO) são Fase 3; watchdog único, exposição de `execucoes`
na API e rótulos de evento são Fase 4; MCP é Fase 5; `deviceStore.cycle` fica
como está (decisão do dono). Nenhuma mudança de front é esperada: as respostas
mudam só de forma aditiva.

</domain>

<decisions>
## Implementation Decisions

### Travadas antes desta fase (não reabrir)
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

### Ativação e rollback (confirmada)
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

### Quais caminhos migram (confirmada)
- **D-04:** só A1 (stop e alvo de ação, `_gatilho_saida` + `store.sell` no
  `_run_cycle_inner`) passa a decidir via `decidir` nesta fase. Ficam como
  estão, todos já só no loop e já com o portão de frescor da quick 0.5:
  - A5 entrada automática e P1 ordens pendentes na abertura: o motor não tem
    tipo de ENTRADA nem de ordem a mercado; trazê-los exige estender o contrato
    e subir `VERSAO_MOTOR`. Fora desta fase.
  - A2 stop/alvo de opção legada, A3/A4 vencimento: Fase 3 (opções com juiz).
  A lista de exceções da grep (D-03) nomeia exatamente esses sítios e as rotas
  manuais (`/api/buy`, `/api/sell`, opções, lastreadas, collar).

### Trailing e alvo dinâmico (confirmada)
- **D-05:** o cálculo continua no `app` (`nivel_trailing`, gestão padrão,
  `avaliar_alvo_dinamico`, ADR-016), rodando no loop ANTES de montar as
  `Ordem`s. Cada catraca que grava stop (ou extensão de alvo) regrava também a
  vigência do gatilho (`criada_em`, contrato A2 do ADR-028) com o instante da
  gravação. O motor recebe o gatilho já catracado e não muda: sem bump de
  `VERSAO_MOTOR` por causa disso. O alvo dinâmico decide estender antes do
  `decidir`, preservando a semântica de hoje (estende em vez de vender).

### Gatilhos HTTP e PUT (confirmada)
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

### Insumos da cotação e persistência (confirmada)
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

### Venda coberta em A1 (confirmada)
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

### Modo sombra: divergências esperadas e isolamento (confirmada, parte de D-01/D-02)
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

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Motor e semântica de ordens
- `docs/adr/028-semantica-de-ordens.md` — contrato, precedência das regras, regra de preço D-04; §4.1 (entradas derivadas na Fase 2), §4.5 (grade OC 055 × `app.pregao`, Yahoo truncado), §4.6 (400 × 422), §4.9 A2/A9/A13 (contratos para a Fase 2), §6 e §7 (escopo da Fase 2 e decisões do dono)
- `server/boris_engine/tipos.py`, `server/boris_engine/decidir.py` — API pública a integrar (`decidir`, `validar_ordem_ao_salvar`, `Cotacao`, `Ordem`, `EstadoMotor`)
- `.planning/phases/52-motor-de-decisao-nucleo-puro/52-PROMPT-ORIGEM.md` — Fase 2 do prompt e verificação executável (grep, harness, faixa 5m)
- `.planning/phases/52-motor-de-decisao-nucleo-puro/52-PLANO-FASE0.md` §2–§5 — mapa dos caminhos que gravam execução (A1–A5, P1), divergências R1–R9, arquitetura do executor, riscos (gate `intervalMin`, 400 → 422)
- `.planning/phases/52-motor-de-decisao-nucleo-puro/52-CONTEXT.md` — D-01..D-16 da Fase 1

### Decisões do dono
- `DECISIONS.md` — 2026-12-12 "Motor de Decisão: decisões do dono antes da Fase 2" (H-01..H-07) e "Fase 53, decisões provisórias" (D-01..D-09)
- `docs/adr/016-qualidade-do-sinal-do-motor-de-setups.md` (trailing, Adendo 8 "Proposto") — semântica do trailing que fica no app (D-05)
- `docs/adr/010-planos-e-cap-gratuito.md` decisão 3 — orçamento da brapi (D-08)
- `docs/adr/001-fonte-de-dados-intraday.md`, `docs/adr/008-fonte-de-cotacoes-selecionavel.md`, `docs/adr/020-centralizacao-de-dados-no-mydata.md` — fontes de dados; nada de fonte paralela

### Produção atual (comportamento a preservar com `off`)
- `server/app/frescor.py` — R1 mínima da quick 261211-psj e a válvula ao vivo
- `docs/adr/023-opcoes-lastreadas.md` D1/D2 — vencimento legado que NÃO muda nesta fase (D-04)
- `server/app/pregao.py` — calendário de runtime com grade por data (quick 261212-men)

</canonical_refs>

<code_context>
## Existing Code Insights

Os números de linha do recon (`52-PLANO-FASE0.md` §2) estão defasados (ex.:
`store.sell` de A1 está hoje em `agent.py:1693`, não :1535). O researcher
remapeia; não confiar nas linhas do recon.

### Reusable Assets
- `boris_engine.decidir` / `validar_ordem_ao_salvar`: puros, prontos, 1.1.0.
- `app/frescor.py`: `carimbo_epoch`, `avaliar(as_of, agora)`, `max_idade_s()` ao vivo; base para montar `Cotacao.as_of` e o padrão de válvula de env da D-01.
- Mapeadores `brapi._map_quote`, `yahoo._map_quote_row`/`_quote_chart`: já retêm `asOf`; faltam `open`/`high`/`low`.
- `agent._cotacao_barrada`, `_aviso_diario`, push "não executado" (quick 261211-nex): reuso para ENFILEIRAR.
- `setups.validar_marcos` (geometria, 400) e `store.set_position` (`store.py:648`).

### Established Patterns
- kv JSON por escopo, 1 commit por `kv_set`; `store.sell` faz vários commits, sem idempotência; `ORDER_LOCK` (`store.py:35`) não cobre o ciclo; `_CYCLE_BUSY` só em memória.
- Todos os gatilhos passam por `run_cycle_for` → `_run_cycle_inner`.
- Guardiões não se apagam: os do 400 da Fase 50 e os da quick 0.5 (`test_execucao_fora_pregao.py`, `test_frescor_getter.py`) são reconciliados com nota.

### Integration Points
- `agent._run_cycle_inner` (A1), `agent.scheduler_loop` (gate `intervalMin`/`LAST_USER_RUN`, acordar por escopo).
- `main.py`: `PUT /api/position/{t}`, `/api/cycle`, `/api/agent/run-now`, `_disparar_ciclo_imediato`.
- `db.py`: tabela nova e escrita sem commit próprio.
- Cliente: `web/src/persistence.js` `deviceStore.cycle` chama `api.cycle()` e adota a carteira; `App.jsx` `rodarAgora` lê `s.mensagem` de run-now. Formatos preservados.

</code_context>

<specifics>
## Specific Ideas

- Verificação herdada do prompt, adaptada à D-03: replay de T1 (RENT3 11/12), T2 (MGLU3 04/12) e T3 (VIVT3/WEGE3 10/12) pelo loop real (`run_cycle_for` com getters injetados) em `on`, com zero execuções fora da faixa mín–máx do candle 5m (checador da Fase 52) e a mesma decisão do motor puro.
- Em `sombra`, o mesmo replay deve mostrar o legado divergindo onde o incidente aconteceu (RENT3 a 27,16) e o motor não.
- Prova de < 1 s no PUT e de que o PUT não executa (o incidente MGLU3 a 9,85 nasceu do ciclo imediato do PUT).
- Fase só de backend: deploy com bump manual de `SERVER_BUILD_ID`, `B3_MOTOR_EXECUTOR` ausente (= `off`), e só depois do pregão de 14/12 e com aval do Alex.

</specifics>

<deferred>
## Deferred Ideas

- Remoção do código legado de A1 e grep estrita do prompt, depois de N pregões em `on` (limpeza pós-virada).
- A5 entrada automática e P1 ordens pendentes pelo motor (contrato com tipo de entrada/mercado e bump de `VERSAO_MOTOR`).
- Busca de `candles5m` no tick para reconstruir `hora_gatilho` da R5 (custo de orçamento a medir).
- A2, A3/A4, R6 atômica, ATRIBUIÇÃO × ADR-023: Fase 3.
- `execucoes` na API, rótulos de evento, watchdog único 750 s: Fase 4.
- Revisão dos 900 s com a idade medida em 1–2 pregões (H-02).

</deferred>

---

*Phase: 53-motor-de-decisao-integracao*
*Context gathered: 2026-12-12*
