# Phase 53: Motor de Decisão — Fase 2: integração - Context

**Gathered:** 2026-12-12
**Status:** Ready for planning. D-01..D-09 confirmadas pelo Alex em 2026-12-12. Gate 53-13 respondido em 2026-12-12: D-10, D-11, D-12 e as pendências confirmadas; D-13 TROCADA para a variante estreita com adendo (replanejar 53-05/06/11 antes da onda 2); paridade (a).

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

### Decisões provisórias do planejamento (2026-12-12, a confirmar pelo Alex)
Abertas pela pesquisa (`53-RESEARCH.md`, Open Questions 1–4). O orquestrador do
`/gsd-plan-phase 53` escolheu a opção conservadora e reversível de cada uma; o
planejamento segue com elas, e o Alex confirma ou troca antes do execute.
**Revisão 1 (2026-12-12, plan-checker):** a confirmação acontece no plano
`53-13` (checkpoint:decision, onda 1); todas as ondas de código dependem dele.
Se o Alex trocar algo, a execução para e o planejamento é refeito antes da onda 2.
- **D-10 (OQ1, toast em `on`):** com `on`, `/api/cycle` e `run-now` devolvem,
  além de `acordado: true`, os campos aditivos `cicloEmAndamento: true` e
  `mensagem` honesta (ex.: "Proteções conferidas pelo servidor em instantes."),
  que o front JÁ trata (`App.jsx` ~10865, `persistence.js` ~2229). Sem mudança
  de front; o toast deixa de dizer "Ciclo executado." quando nada executou
  (princípio 9).
- **D-11 (OQ2, push sem `serverEnabled`):** com `on`, o push de proteção
  barrada/não executada (funil `naoExecutado`, quick 261211-nex) sai também
  para contas em Modo Operador com marcos e sem `serverEnabled`, consequência
  direta da H-01. Com `off`/`sombra`, funil de hoje.
- **D-12 (OQ3, cadência de A1):** Opção B. A1 roda na cadência `intervalMin`
  de hoje (sem tick extra, zero requisição nova, D-08/ADR-010);
  `ultimo_tick_em` passado a `decidir` é a vivacidade GLOBAL do laço,
  persistida, nunca por usuário. A fatia `agente` da brapi é medida em
  `sombra` antes de reavaliar a Opção A (A1 a cada 300 s).
- *(2026-12-12: SUPERADO pelo Gate 53-13 item 4 e pelo esclarecimento logo após o gate; vale a regra do 53-05. Texto da época preservado abaixo.)*
- **D-13 (OQ4, H-03 × gap legítimo):** "stop já do lado errado" é julgado
  contra o preço de referência do MOMENTO DO SALVAMENTO. O PUT sem cotação
  válida grava, junto da marca "não validado", `precoRefSalvar`, `fonteRef` e
  `refEm` (último preço conhecido no cache, mesmo velho, sem rede). No 1º
  ciclo com cotação válida: se havia referência e ela estava do lado certo do
  stop, um cruzamento é gap legítimo e segue a R2/R3 do motor (executa);
  se a referência já estava do lado errado, ou não havia referência
  nenhuma, avisa e NÃO executa (H-03 literal). Preserva a proteção do caso T1
  (stop salvo à noite, abertura abaixo).
  - *Revisão 1 (2026-12-12):* os planos implementam ESTE texto (literal). O
    planejamento tinha estreitado a regra sem aval (gap legítimo só para
    salvamento anterior ao contínuo do dia); a variante estreita vai ao gate
    `53-13` como opção, com o argumento: stop 9,85 salvo às 11:40 com o cache
    de MGLU3 de dias atrás a 9,90 e cotação fresca 9,75 no ciclo seguinte → pelo
    texto literal, gap legítimo e R3 executa a 9,75 (o incidente MGLU3 por outro
    caminho). Sem aval, vale o literal.
  - *Adendo proposto (revisão 1, vai ao gate):* marca `lado_errado` não é
    permanente: a 1ª cotação válida do lado certo a limpa; um cruzamento
    posterior é R3 legítimo. Sem isso o stop fica desarmado até o usuário
    editar. A frase do push passa a dizer "a 1ª cotação válida depois do
    salvamento já estava do lado errado" (não afirma o que não foi medido).

### Pendências da revisão 1 (2026-12-12, a confirmar no gate 53-13)
- **H-01 × D-08 (custo de cotação das contas sem `serverEnabled`):** D-08
  confirmada diz "zero requisição nova à brapi ou ao Yahoo". Padrão dos planos:
  no tick, as contas H-01 usam SÓ cotação de cache (`candle_provider.peek_quote`,
  sem rede, sem `snapshot_getter`); sem cache ou com cache velho a conta não é
  decidida naquele tick e nada é avisado (silêncio, só obslog). No despertar
  (app aberto, PUT, buy/sell) o ciclo completo roda como `/api/cycle` já roda
  hoje. Em `sombra`, `sombra_somente` também é só cache. Efeito sobre H-01/D-05:
  no tick, contas H-01 não têm catraca (trailing, gestão, alvo dinâmico: sem
  snapshot o critério cairia no default e poderia subir o stop de vez) e, com
  alvo dinâmico ligado, o alvo só é decidido no despertar (no tick só o stop).
  Alternativas para o
  Alex: (a) ampliar D-08 e buscar cotação das contas H-01 no tick com teto
  explícito de tickers, medindo a fatia `agente` em sombra (orçamento de
  15k/mês, ADR-010 dec. 3); (b) Opção B literal do R-03 (contas H-01 só pelo
  despertar, nunca no tick).
- **Aviso "Operador desligado" (`list_protecao_sem_operador`):** com cache-only
  a proteção H-01 no tick não é garantida, então o aviso continua verdadeiro e
  fica como hoje em todos os modos. Silenciá-lo em `on` é opção para o Alex.
- **A2 fora do tick H-01:** `somente_protecao=True` pula também stop/alvo de
  opção legada (A2) dessas contas no tick (D-04: A2 é Fase 3); no despertar roda
  como hoje.
- **Delta inerte do `off` (D-01), lista completa:** campos novos nos mapeadores
  (open/high/low); tabelas vazias `execucoes`/`execucoes_sombra`; campos aditivos
  de posição (`posicaoId`, `stopCriadaEm`, `alvoCriadaEm`); kv global
  `motorUltimoTick` gravado a cada tick (nenhum caminho de `off` o lê); espera do
  laço por `asyncio.wait_for` (em `off` ninguém acorda o evento, equivale ao
  `sleep`); guarda de rollback no ramo legado de A1 (marco com
  `marcoNaoValidado` pendente/lado_errado não vende; sem marca, inerte).
- **Revisão 2 (2026-12-12), acréscimos ao delta inerte do `off`:** kv `agentLog`
  entra no retrato do golden (53-04); guarda `_silencioso` no resumo do fim do
  ciclo (só age com `somente_protecao=True`, que o `off` nunca usa); guardião
  estático `web/tests/test_motor_campos_servidor.mjs` (sem mudança em `web/src`).
- **Revisão 2: abertura da véspera (D-08 × D-02), item 9 do gate 53-13:** com
  open/low/high do pregão anterior e carimbo de hoje, a prova A1 da R2
  (abertura dentro de [mínima, máxima], `regras.py:102-120`) sempre passa e um
  stop armado antes do contínuo seria vendido na abertura de ONTEM. Padrão dos
  planos: filtro pela vela diária do pregão anterior no `candle_cache` (só
  cache; heurístico, não age sem vela), gap do motor (não barrado por
  política) sem rompimento visto pelo legado sempre `nao_explicada` na
  sombra, e a medição D-08 (abertura do dia corrente nos 20 min iniciais)
  como condição obrigatória do critério para `on`, assinada pelo Alex.
- **Revisão 4 (2026-12-12): paridade dos campos só do servidor, item 10 do gate
  53-13.** `store.py` (53-04) grava `posicaoId`, `stopCriadaEm`, `alvoCriadaEm`,
  `marcoNaoValidado` (com `precoRefSalvar`/`fonteRef`/`refEm`) e
  `regra_id`/`execucao_id` no histórico, que o `deviceStore` não produz. O
  guardrail "Paridade obrigatória" do CLAUDE.md (campo novo entra nos DOIS
  stores) pede decisão do Alex: (a) exceção datada — campos de motor do
  servidor; o `deviceStore` não os produz porque não executa A1 em conta logada
  (H-07, D-06) e só os adota pela carteira do servidor
  (`_adotarCarteiraDoServidor`); com (a) entram o comentário de exceção em
  `store.py`, o guardião estático `web/tests/test_motor_campos_servidor.mjs` e a
  nota no CLAUDE.md (53-12, depois do aval); (b) espelhar como campos de leitura
  no `deviceStore` — toca `web/src/persistence.js`, quebra a verdade H-07 dos
  planos e exige replanejar 53-04, 53-07, 53-11 e 53-12. Padrão conservador
  (sem aval): (a) NÃO aplicada — os campos são gravados no servidor, sem
  comentário de exceção, sem guardião `.mjs` e sem nota no CLAUDE.md; a
  pendência fica no SUMMARY do 53-04 e em Limitações do runbook. Com isso, o
  guardião estático citado no acréscimo da revisão 2 acima só existe no ramo (a).

### Gate 53-13 (2026-12-12)
Resposta literal do Alex no chat, em 2026-12-12: "aceito as recomendacoes".
Ela aceita as recomendações que o orquestrador apresentou item a item, na forma
"confirmado; item 4 → estreita com adendo; item 5 → padrão; item 10 → (a)",
com os itens 9 e 11 no padrão.

1. D-10 (toast honesto em on): confirmado.
2. D-11 (push de proteção sem serverEnabled em on): confirmado.
3. D-12 (cadência Opção B, motorUltimoTick global, zero requisição nova): confirmado.
4. D-13: TROCA → variante estreita com adendo. O gap só é legítimo quando o marco foi salvo ANTES do início do contínuo do pregão em que a 1ª cotação válida aparece (caso T1, stop salvo à noite). Salvo durante o contínuo sem cotação válida e com a 1ª cotação válida já do lado errado → avisa e NÃO executa, mesmo com referência do lado certo (fecha o caminho MGLU3 via cache velho). Adendo: a marca `lado_errado` não é permanente. A 1ª cotação válida do lado certo a limpa, e um cruzamento posterior é R3 legítimo. O push diz "a 1ª cotação válida depois do salvamento já estava do lado errado".
5. H-01 × D-08: padrão, confirmado de forma explícita. No tick, contas H-01 usam só cotação de cache (peek_quote, sem rede, sem snapshot e sem catraca no tick). O ciclo completo roda no despertar. A sombra mede quantas vezes H-01 decide (contador por motivo).
6. Aviso "Operador desligado": padrão (continua como hoje em todos os modos).
7. A2 fora do tick das contas H-01 (Fase 3): confirmado.
8. Delta inerte do off (lista acima): confirmado.
9. Abertura da véspera: padrão com (a), (b) e (c). Ligar on exige a medição D-08, assinada pelo Alex, de que open/low/high são do dia nos primeiros 20 min.
10. paridade: (a) exceção aprovada
11. Comportamentos novos (push falha_interna, "Sinal do agente" 1×/dia para conta sem serverEnabled, aviso de marco não validado): padrão, os três incluídos.

Definições do item 9, copiadas do 53-13-PLAN para que este registro se sustente
sozinho:
- (a) o executor zera abertura/mínima/máxima quando o open bate com o open da
  vela diária da véspera no `candle_cache`. É só cache e é heurístico: sem vela
  da véspera, não age.
- (b) a sombra marca como `nao_explicada` toda execução por gap do motor que
  não foi barrada por política e cujo rompimento o legado não viu.
- (c) ligar `on` exige, além de 2 pregões em sombra sem `nao_explicada`, a
  medição D-08 assinada pelo Alex de que open/low/high são do dia corrente nos
  primeiros 20 min.

#### Esclarecimento do item 4 (orquestrador, 2026-12-12, depois do gate)
A redação do item 4 acima ("mesmo com referência do lado certo" e o critério só
pelo instante do salvamento) foi do orquestrador. Ela foi mais larga que a
variante mostrada ao Alex. Lá, a estreita era uma RESTRIÇÃO do literal, que só
podia reduzir execuções. Lida só pelo instante, ela criaria uma execução que o
literal não tinha: stop salvo à noite já do lado errado do último fechamento
(erro de digitação), com venda na abertura. Em `off`, esse PUT dá 400.

Composição que vale para os planos, estritamente mais conservadora que as duas
leituras. É `gap_legitimo` SOMENTE se as três condições valem:
- (i) `salvoEm` < início do contínuo do pregão da 1ª cotação válida;
- (ii) havia `precoRefSalvar`;
- (iii) a referência estava do lado certo do marco.

Qualquer outro caso cruzado (salvo no contínuo, sem referência ou com
referência do lado errado) vira `lado_errado`: avisa e não executa, com o
adendo de rearme. Se o Alex quiser a leitura só pelo instante, é troca
explícita.

Situação (2026-12-12, depois da revisão adversarial): o hook de sessão
autônoma bloqueou a pergunta, e a composição ficou adotada como provisória
(DECISIONS.md, "Fase 53: regra da D-13 depois do gate 53-13"). O Alex confirma
ou troca no chat antes da onda 2. Na mesma entrada entraram mais duas regras:
- **Rearme sem venda retroativa:** o "limpar" regrava
  `stopCriadaEm`/`alvoCriadaEm` com o `as_of` da cotação que limpou a marca.
  Exceção: a marca pendente que satisfaz (i)+(ii)+(iii). Só um cruzamento
  posterior executa.
- **Caso legítimo com volta:** a abertura cruza o stop e a 1ª cotação válida
  já voltou. O motor vende no gap de abertura (R2), semântica do T1 da Fase 52.
- **Gap consumido por recusa da política** (DECISIONS item 4): recusa não
  transitória (sinalizar/Estudo, tetos, lastro, R6) de decisão de gap regrava
  a vigência com o `as_of` dessa decisão. A 1ª Ordem depois de o lastro liberar
  nasce com o `as_of` da 1ª cotação válida sem bloqueio. Recusa transitória
  mantém o carimbo.
- **Idade da referência** (item 5): a condição (ii) exige `refEm` igual ou
  posterior ao início do contínuo do último pregão encerrado antes do
  salvamento; referência mais velha conta como "sem referência".
- **Exceção à D-01** (item 6): com marca presente, a guarda do ramo legado
  grava a marca e, no rearme, a vigência do marco limpo também em `off` e em
  `sombra`. Nunca toca caixa, quantidade nem `history`.
- **Linha de confirmação:** depois da resposta do Alex, o orquestrador
  acrescenta aqui "Confirmação da regra provisória da D-13 (AAAA-MM-DD):
  <frase literal>; itens 1 a 6". Os planos 53-04, 53-05 e 53-09 exigem essa
  linha.

**Item 4 (revisado, 2026-12-13): piso de armação.** Este item substitui o
mecanismo dos itens 2 e 4. Os dois só tapavam, cada um, um caminho da mesma
classe de bug. Nas rodadas de revisão apareceram outros caminhos dessa classe:
a conta que passa a ser elegível no meio do pregão (Estudo→Operador às 14:00)
e a call coberta encerrada. O texto antigo dos itens fica preservado acima.

Invariante na fronteira do executor:
- O executor passa ao `decidir` o
  `criada_em_efetivo = max(carimbo gravado, piso)`. O `ordem_id` continua
  derivado do carimbo gravado.
- Definição do piso:
  - É o `as_of` da 1ª cotação válida no contínuo que o laço viu para aquele
    ticker naquele pregão. A gravação é global por ticker e por pregão, nunca
    por conta.
  - Sem esse marcador, o piso é o instante do 1º tick do laço no contínuo
    daquele pregão, desde que esse tick seja anterior ao tick atual.
  - Uma decisão de gap (R2 ou gap tardio a mercado) só pode sair no próprio
    tick em que o marcador do ticker foi criado. Nesse tick, o piso ainda não
    se aplica.
- Efeito: depois do 1º tick válido, o marco passa a valer como armado no
  pregão, e só um cruzamento posterior executa (R3).
  - Isso fecha estes casos: rearme, recusa da política, lastro liberado, conta
    que vira elegível tarde e R5-ATRASO.
  - Isso preserva o caso legítimo (item 3) e o laço parado. Se o processo
    reinicia, o 1º tick dele é o atual, então não há piso e o gap da Fase 52
    segue valendo.
- Custo aceito: uma recusa transitória (banco ocupado) no 1º tick perde a venda
  por gap. A posição fica protegida pela R3 no cruzamento seguinte.
- O item 2 (rearme) passa a ser consequência do piso. Não há mais regravação de
  `stopCriadaEm`/`alvoCriadaEm` na carteira.
- O item 6 fica restrito à escrita da marca (estado `pendente`/`lado_errado`)
  pela guarda legada em `off`/`sombra`. Não há escrita de carimbo.

**Pendência aberta (2026-12-13, revisão final): piso no tick de nascimento.**
Os planos 53-05, 53-09 e 53-11 aplicam o piso do 1º tick do laço também no
tick em que o marcador do ticker nasce. O registro acima diz o contrário: "nesse
tick, o piso ainda não se aplica".

Efeito: com o laço vivo desde a abertura, a R2 e o caso legítimo (item 3) só
saem depois de um restart. Exemplo: o T1 do incidente vira R3 a 27,94 em vez de
R2 a 27,89. A leitura literal, por sua vez, tem um furo: a conta que fica
elegível tarde, sem marcador, venderia por gap.

O Alex escolhe uma das duas:
- **(A) Literal.** Não há piso no tick de nascimento. O piso do 1º tick vale só
  para ticker que o laço não observava. O executor guarda em estado de processo
  quais tickers observava.
- **(B) Plano.** A R2 e o item 3 só valem no 1º tick do processo. O Alex aceita
  isso por escrito, e o registro passa a dizer o mesmo.

Também vai para a confirmação o piso de rearme no tick de nascimento: no
`limpar_rearme`, a Ordem do mesmo tick usa max(carimbo, piso, `as_of` da
cotação que limpou), só em memória.

Warnings abertos, que o plano corrige depois da escolha:
- `registrar_tick` tem assinatura inconsistente entre 53-05 e 53-09;
- a janela de 300 s faz a sombra divergir do on;
- o 1º tick lento faz contas perderem o gap legítimo;
- na ida off→on com marca limpa em off, o gap sai (custo a registrar no
  runbook);
- o grep do critério de aceite do 53-05 é falso por construção;
- falta `conftest.py` no `files_modified` do 53-10.

Confirmação da regra provisória da D-13 (2026-12-13): resposta literal do Alex no chat: "A", à pergunta "Confirma a regra provisória da D-13 (itens 1-6) com a leitura A ou B para o piso de armação?"); itens 1 a 6, item 4 revisado com a leitura (A) literal: no tick de nascimento do marcador não há piso, e o piso do 1º tick do laço vale só para ticker que o laço não observava; inclui o piso de rearme no tick de nascimento.

**Pendência aberta (2026-12-13, depois da confirmação): regra fora do laço.**
O texto da pergunta está no 53-05-PLAN, pré-condição 2. A resposta vira a linha
"Confirmação da regra fora do laço da D-13 (AAAA-MM-DD): ...", e os planos
53-05, 53-09 e 53-10 exigem essa linha antes de rodar.

Na mesma pergunta vão dois avisos para ciência:
- Se a 1ª cotação válida chega sem prova de abertura, o tick de nascimento do
  marcador se consome e o gap legítimo se perde no pregão; sobra só a R3. Isso
  depende da medição D-08, item 9(c).
- A sombra diverge do on na trajetória da marca em três casos:
  - recusa da política com C;
  - conta H-01 em sombra;
  - `/api/cycle` em sombra × `_CYCLE_BUSY`.

  Os planos classificam essas divergências como `divergencia_conhecida_marca`
  depois da resposta.

Confirmação da regra fora do laço da D-13 (2026-12-13): "P, c1 aceito, c3 ciente"; opção (P); c1 aceito; c2 confirmado (ver "Confirmação de proveniência da D-13 (2026-12-13)"); c3 ciente.

**Simplificação da sombra (orquestrador, 2026-12-13; só restringe, sem regra
nova).** A classificação `divergencia_conhecida_marca` sai dos planos. Em três
rodadas de revisão, o classificador gerou blocker novo em cada uma: um caso
inexecutável, um caso que escondia venda por gap e um TypeError que derrubava a
sombra inteira.

Como fica:
- Toda divergência na trajetória da marca conta como `nao_explicada`.
- Ela leva só uma etiqueta informativa, `trajetoria_marca`, que não a tira da
  contagem.
- O Alex revisa essas linhas à mão antes de virar `on`.

As quatro divergências avisadas continuam conhecidas e documentadas no runbook.
O custo é que a virada pode exigir revisão manual dessas linhas.

Correção que fica: fora do laço, a guarda legada da sombra só grava
`lado_errado` quando a revalidação dá `lado_errado`. Com `gap_legitimo`, ela
não escreve, como o on.

*(Esclarecimento, 2026-12-13.) No item 4 revisado, a frase "Não há mais
regravação de `stopCriadaEm`/`alvoCriadaEm` na carteira" fala só do rearme e
da recusa de política, os itens 2 e 4 antigos. A D-05 segue valendo: toda
catraca (trailing, alvo dinâmico) e todo `set_position` manual que muda o
marco regravam `criada_em`.*

*(Correção de proveniência, 2026-12-13: o Alex não respondeu o c2. A frase
"c2 confirmado" acima e a inclusão do piso de rearme na linha de 2026-12-13
são registros do orquestrador. Os itens 5 e 10 do Gate 53-13 foram registrados
a partir de "aceito as recomendacoes", aceitação genérica. A pergunta fechada
que confirma esses pontos e a escrita do marcador global pela sombra fica
pendente. A resposta entra na linha "Confirmação de proveniência da D-13
(AAAA-MM-DD): ...".)*

Confirmação de proveniência da D-13 (2026-12-13): "Siga c as recomendações" (resposta literal do Alex à pergunta "Confirmas os quatro pontos (c2, marcador na sombra, item 5 e item 10 opção (a)) como recomendados, sim ou não em cada um?", com recomendação sim nos quatro); c2 sim (piso de rearme no tick de nascimento); marcador global por ticker gravado em sombra sim (amplia o item 6 só com o marcador global, nunca carteira); item 5 sim; item 10 (a) sim.

Efeito: o item 4 é troca e por isso o plano 53-13 encerra com "gate com troca —
replanejar". Os planos afetados pela D-13 (53-05, 53-06, 53-11 e o que mais
depender da regra) são replanejados antes da onda 2. O item 10 → (a) não para a
execução: o 53-04 e o 53-12 seguem o ramo (a).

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
