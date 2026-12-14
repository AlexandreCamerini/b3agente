# ADR-028: Semântica de ordens — motor de decisão puro (`boris_engine`)

**Status:** Proposto (Fase 52) — aguarda revisão do Alex. A decisão sobre
`ATRIBUICAO` (R7) é **Proposto — aguarda o juiz de opções (Fase 3)**.
**Data:** 2026-12-12
**Decisor:** Alex
**Relaciona:** ADR-005, ADR-016 (Adendo 8), ADR-020, ADR-023, ADR-026
**Base:** `.planning/phases/52-motor-de-decisao-nucleo-puro/52-CONTEXT.md`,
`52-PROMPT-ORIGEM.md`, `52-PLANO-FASE0.md` e as quatro pesquisas
`52-RESEARCH-LEAN.md`, `52-RESEARCH-NAUTILUS.md`, `52-RESEARCH-B3.md`,
`52-RESEARCH-VENV.md`.

O pedido original chamava este documento de "ADR-021"; o número está
ocupado (série 021–027), então o livre é **028**.

Convenção de citação: `caminho::função@SHA:linhas` (para as funções Nautilus, o número é a linha de abertura da função, conferida no clone esparso fixado; intervalos só onde o trecho foi lido). LEAN =
`QuantConnect/Lean` no SHA `ae2f7e1` (`ae2f7e1d9e381c3b77f0506757271d1f6d4bcaaf`).
Nautilus = `nautilus_trader` no SHA `bd3661b`
(`bd3661b46c54428fc329f1e85049813fa2f5c191`). Só consta aqui o que as
pesquisas abriram; o resto é `[a confirmar]` ou "sem equivalente".

---

## 1. Contexto

O incidente do RENT3 em 11/12/2026 mostrou seis sintomas: (1) stop de venda
executado a 27,16 (fechamento da véspera) quando a abertura real foi 27,89;
(2) execução com cotação velha ou sem carimbo; (3) execução fora do pregão
contínuo; (4) tick perdido seguido de execução sem marcar o atraso;
(5) stop do lado errado aceito ao salvar; (6) duas execuções da mesma ordem.
A causa estrutural é que mais de um caminho do código decide execução
(`agent`, `store`, rotas, `deviceStore`), cada um com sua noção de preço e de
sessão. Princípios 4 e 5 do `CLAUDE.md` pedem o oposto: dado inválido não
opera e a decisão é determinística, nunca da IA.

## 2. Decisão

**Um pacote puro, `server/boris_engine`** (D-01/D-02): só stdlib, sem relógio
global, sem I/O, sem importar `app` (guardião AST em
`tests/engine/test_engine_pureza.py`). A função central é
`decidir(estado, cotacoes, relogio, calendario) -> list[Decisao]`.

Contrato de dados = o do prompt de origem **mais** os acréscimos de D-03:
`Cotacao.abertura`, `Cotacao.sessao`, `Cotacao.houve_negocio_no_dia`,
`Cotacao.minima`/`maxima`. `VERSAO_MOTOR = "1.1.0"` sobe a cada mudança de
regra; toda `Decisao`/`Execucao` o carrega.

| regra_id | Regra |
|---|---|
| `R1-FRESCOR` | Cotação sem carimbo, com carimbo além de `agora + 60 s` (`cotacao_no_futuro`) ou mais velha que o limiar não dispara execução (fail-closed: ENFILEIRAR). Revisão A8/ADR028-01: antes o futuro contava idade 0 (como `app.frescor`); erro de fuso (UTC rotulado BRT) fazia cotação de até ~3 h passar por fresca. |
| `R2-GAP-ABERTURA` | Gatilho cruzado entre pregões executa na abertura real, nunca no preço velho. Só vale para ordem **armada antes do início do contínuo** (`criada_em < início`); `criada_em=None` conta como criada agora e vai à R3 (A2); `criada_em` é a vigência do gatilho atual e deve ser regravado a cada edição. Só na **janela da abertura** (`janela_abertura_s`, 1200 s, A3); depois, gap tardio: pior entre abertura e último. A abertura precisa de prova (faixa do dia ou 1º candle 5m, A1). |
| `R3-PREGAO-CONTINUO` | Stop/alvo executa no pior caso permitido pelo último negócio, dentro do contínuo. |
| `R4-LADO-ERRADO` | Stop de venda acima do mercado (ou de compra abaixo) é recusado ao salvar. |
| `R5-ATRASO` | Após lacuna de ticks, executa no 1º tick válido e marca `atrasada`. |
| `R6-PERNA-VINCULADA` | Stop da ação com CALL vendida aberta exige duas pernas na mesma decisão ou bloqueia. |
| `R7-VENCIMENTO` | Vencimento só é processado após o fim do pregão do dia (corte 18:00 BRT, D-08), com fechamento carimbado a partir do **fim do call de fechamento** (A11). Posição **comprada** dentro do dinheiro: ENFILEIRAR `exercicio_do_titular_aguarda_juiz` (aguarda o juiz da Fase 3). `ATRIBUICAO` sai como proposta (A7). Sem cotação do dia do vencimento: `fechamentos` no estado (A12) ou ENFILEIRAR `vencimento_atrasado_sem_fechamento_historico`. |
| `R8-IDEMPOTENCIA` | Uma execução por (ordem, pregão) entre R2/R3/R5: a chave é `hash(ordem_id, data, regra_id)`, mas o motor consulta as três regras, então gravar só a chave da regra que disparou basta e R2 e R3 não coexistem no mesmo dia. Na R7 a data da chave é a do **vencimento** da posição, não a do pregão corrente. Consultada antes do portão R1 (A15). |
| `R9-WATCHDOG` | Pregão aberto sem tick além do limiar marca o laço como degradado. |

Precedência: **R1 → R2 → R5/R3 → R6 → R8**, e **R7 em trilho próprio**
(despachada antes do portão R1, porque roda com o pregão fechado e lê o
subjacente). Na implementação a chave R8 é consultada logo depois de R1 e
antes de R2/R3, para uma ordem já executada no dia não ser reavaliada (a
ordem executa uma vez por pregão, qualquer que seja a regra). R5 não é um
ramo à parte: é a R3 com `atrasada=True` quando a lacuna passa de 600 s.

Regra de preço (D-04): stop de venda executa a `min(gatilho, último)`; stop de
compra a `max(gatilho, último)`; alvo no limite, nunca melhor que o limite;
nunca acima do último negócio na venda nem abaixo na compra. Na R2, o stop
atravessado executa na abertura real (só na janela da abertura); o alvo, no
limite e só se o último ainda estiver no limite ou além (A4).

## 3. Matriz situação × LEAN × Nautilus × B3 × regra adotada

Caminhos Nautilus completos: `crates/execution/src/matching_engine/` e
`crates/execution/src/`.

| Situação | LEAN | Nautilus | B3 | Regra adotada |
|---|---|---|---|---|
| Stop de venda com gap na abertura | Se `Open <= Stop`, preenche em `Open - slip`, nunca no stop: `Common/Orders/Fills/EquityFillModel.cs::StopMarketFill@ae2f7e1:223-236` | Perna de abertura roda com `fill_at_market`; fill no open: `crates/execution/src/matching_engine/mod.rs::process_trades_from_bar@bd3661b:1589`; teste `crates/execution/src/matching_engine/tests.rs::test_bar_gap_stop_fills_at_open@bd3661b:5923` (cobre o caso de compra; simétrico por lado) | Pré-abertura 09:45-10:00 e contínuo a partir das 10:00 (OC 055/2026-VNC, Anexo 2) | **R2**: executa na abertura real (T1; o oráculo T7 confirma 13/13 gaps dentro de 1 tick). Sem `abertura` na cotação, ENFILEIRA. |
| Stop de venda no contínuo (toque intrabarra) | Dispara se `bar.Low <= StopPrice`; fill em `StopPrice - slip`: `Common/Orders/Fills/EquityFillModel.cs::StopMarketFill@ae2f7e1:222-223,238` | Fill no trigger (book L1 sobre a perna da barra): `crates/execution/src/matching_engine/mod.rs::determine_market_price_and_volume@bd3661b:4488`; critério `bid <= trigger`: `crates/execution/src/matching.rs::is_stop_matched_with_trigger_type@bd3661b:436` | Contínuo 10:00-17:55 na grade vigente (OC 055/2026-VNC) | **R3**: `min(gatilho, último)`. O motor vê o último negócio, não a barra; pode executar abaixo do trigger e nunca acima (ver seção 5). |
| Stop de compra (gap e contínuo) | Espelho: `High >= Stop`; se `Open >= Stop`, fill em `Open + slip`: `Common/Orders/Fills/EquityFillModel.cs::StopMarketFill@ae2f7e1:243-258` | Critério `ask >= trigger`; código simétrico por lado: `crates/execution/src/matching.rs::match_stop_order@bd3661b:565` | idem | **R2/R3** espelhadas: gap na abertura; contínuo `max(gatilho, último)`. |
| Alvo de venda no contínuo | Dispara só se `bar.High > limit` (estrito); fill em `limit`: `Common/Orders/Fills/EquityFillModel.cs::LimitFill(privado)@ae2f7e1:452-460` | Fill no preço do limite (sem slippage): `crates/execution/src/matching_engine/tests.rs::test_l1_bar_slippage_never_crosses_limit_or_protection_price@bd3661b:6819` | idem | **R3**: executa no limite; nunca melhor que o limite. |
| Alvo com gap a favor | Melhora para a abertura (`Open > limit` → `Open`): `Common/Orders/Fills/EquityFillModel.cs::LimitFill@ae2f7e1:453-468` | Fica no limite (ordem resting é Maker; sem melhoria): `crates/execution/src/matching_engine/mod.rs::determine_limit_price_and_volume@bd3661b:4323`. Inferência lida do código; sem teste upstream de gap a favor. | idem | **D-04: no limite.** Mais conservador que o LEAN; não manipula resultado para melhor. |
| Mercado fechado / sessão não contínua | Stop só no horário regular: `Common/Orders/Fills/EquityFillModel.cs::StopMarketFill@ae2f7e1:211-212`; trailing idem, em outro arquivo: `Common/Orders/Fills/FillModel.cs::TrailingStopFill@ae2f7e1:406-416` (`IsExchangeOpen` na linha 416). Sem fill, a ordem fica pendente | Por evento, não por calendário (`MarketStatus`); só casa com mercado `Open`: `crates/execution/src/matching_engine/mod.rs::iterate_with_mode@bd3661b:3945` | Grade por data; fim de semana/feriado sem pregão (OC 003/2026-VNC e OC 057/2026-VNC) | **R1**: fora do `CONTINUO` pelo calendário próprio, ENFILEIRAR. Fail-closed. |
| Leilão de abertura e de volatilidade | Sem equivalente citado (`[a confirmar]`) | Sem equivalente citado | Sem negociação contínua em leilão; ofertas stop não podem ser registradas durante leilão (Manual de Procedimentos Operacionais de Negociação, 16/06/2025); percentuais e duração por ativo `[a confirmar]` | `Sessao.LEILAO`/`PRE`/`CALL` não executam (R1). Estado de leilão de volatilidade não é produzido pela fonte atual (Fase 2). |
| Dado velho | Para gatilho: só barra com fim posterior à criação da ordem: `Common/Orders/Fills/EquityFillModel.cs::GetBestEffortTradeBar@ae2f7e1:1032-1037`. Janela `StalePriceTimeSpan` só para market; default `[a confirmar]` | Trailing descarta preço velho após reabertura: `crates/execution/src/matching_engine/mod.rs::trailing_market_prices@bd3661b:4206` | n/a | **R1**: `max_idade_s` (default 900 s); sem carimbo, de outro dia BRT, anterior ao início do contínuo ou no futuro além de 60 s (`cotacao_no_futuro`) rejeita; ENFILEIRAR. Diverge de `app.frescor`, que conta idade 0 para o futuro (Fase 2 reconcilia). |
| "Houve negócio no dia" | O LEAN não checa volume: `Common/Orders/Fills/EquityFillModel.cs::GetBestEffortTradeBar@ae2f7e1:995-1024,1032-1037` | Sem equivalente citado | n/a | Regra **própria do Boris+**: `houve_negocio_no_dia=False` não executa (R1). Entrada derivada na Fase 2. |
| Lacuna de ticks / atraso (R5) | Sem barra nova após a ordem, sem fill: `Common/Orders/Fills/EquityFillModel.cs::GetBestEffortTradeBar@ae2f7e1:1033-1037` | Sem equivalente citado | n/a | **R5**: executa no 1º tick válido, `atrasada=True`; `hora_gatilho` reconstruída dos candles 5m, ou `None` com motivo (D-06); nunca inventa a hora. |
| Trailing: disparo × reancoragem | Fill antes do update: `Common/Orders/Fills/FillModel.cs::TrailingStopFill@ae2f7e1:455-460` (5c); âncora só avança: `Common/Orders/TrailingStopOrder.cs::TryUpdateStopPrice@ae2f7e1:155-171` | Disparo avaliado com o trigger antigo, atualização pós-matching: `crates/execution/src/matching_engine/mod.rs::maintain_orders_after_match@bd3661b:4042` (4d); ratchet: `crates/execution/src/trailing.rs::trailing_stop_calculate@bd3661b:44` | n/a | Disparo avaliado com o **gatilho vigente antes de qualquer reancoragem**. A reancoragem segue no ADR-016 até a Fase 2. |
| Stop e alvo na mesma barra | `[a confirmar]` (não aberto) | Só pela ordem das pernas, padrão O→H→L→C, alvo antes do stop (viés otimista para long): `crates/execution/src/matching_engine/mod.rs::bar_high_first@bd3661b:1875` | n/a | O motor vê **ticks**, não barras: vale o que chegar primeiro. O T7 só cobre stop isolado. |
| Fill parcial | Inexistente: `FillQuantity = order.Quantity`: `Common/Orders/Fills/EquityFillModel.cs::LimitFill@ae2f7e1:438,457` | Sem equivalente citado | n/a | **Tudo-ou-nada** por desenho (`CLAUDE.md`, achado C-14); não implementar fill parcial. |
| Stop do lado errado ao salvar | Sem equivalente citado | `reject_stop_orders` rejeita stop já "no mercado": `crates/execution/src/matching_engine/mod.rs::process_stop_market_order@bd3661b:3759-3772` (rejeição nas linhas 3769-3772; `process_stop_limit_order@bd3661b:3782` idem); default `true`: `crates/execution/src/matching_engine/config.rs::reject_stop_orders@bd3661b:36-37`. (`process_trailing_stop_order@bd3661b:3867` só rejeita quando o `activation_price` do trailing já está no mercado: é outro caso.) | n/a | **R4**: `validar_ordem_ao_salvar` devolve 422 com sugestão "vender a mercado"; só valida contra cotação válida (R1), senão recusa 409 `sem_cotacao_valida_para_validar` (A9). Hoje `setups.validar_marcos` recusa com 400 (rota HTTP é Fase 2). |
| Perna vinculada (CALL vendida) | Sem equivalente | Sem equivalente | n/a | **R6**: decisão composta (ação + recompra da call, mesmo `grupo`) ou bloqueio; transação é da Fase 3; ADR-026 é o precedente. |
| Vencimento / exercício | Sem equivalente | Sem equivalente | Exercício automático a partir de 19:15; call exercida se referência > strike, put se < (OC 055/2026-VNC, Anexo 3, nota 1); séries vincendas negociam até 16:45. Estilo (americano/europeu) por série: `[a confirmar]`. R$ 0,01 de lucro mínimo do material "Exercício Automático de Opções sobre Ações" (2021), vigência `[a confirmar]` | **R7**: só após 18:00 BRT (D-08), compara fechamento do subjacente e strike, **estrito** (`>`/`<`). Sem assumir estilo. |
| Idempotência | Sem equivalente citado | Sem equivalente citado | n/a | **R8**: chave = hash de (`ordem_id`, data do pregão BRT, `regra_id`); nunca do timestamp do tick. Uma execução por (ordem, pregão) entre R2/R3/R5; na R7 a data é a do vencimento. Saídas da mesma posição (ticker + lado) são exclusivas por pregão (A13): a de menor id executa, as demais viram NADA `saida_concorrente_na_mesma_posicao`. |
| Watchdog | Sem equivalente | Sem equivalente | n/a | **R9**: contínuo aberto e mais de 600 s sem tick = degradado (ver seção 4). |
| Calendário | Sem equivalente citado | Sem calendário embutido (`crates/execution/src/matching_engine/mod.rs::process_status@bd3661b:2070`); BVMF (`exchange_calendars`) é o oráculo do T8 | Grade muda com o horário de verão dos EUA (OC 055/2026-VNC; OC 005/2026-PRE); feriados e Quarta-feira de Cinzas (OC 003/2026-VNC, OC 057/2026-VNC); 24/12 e 31/12 sem sessão | Tabela própria por data em `boris_engine/calendario.py`, guardião contra `app.pregao.feriados`. Grade 2027 `[a confirmar]`. |

## 4. Divergências e pendências (expostas, não resolvidas aqui)

### 4.1 Entradas derivadas na Fase 2

`sessao`, `houve_negocio_no_dia` e `abertura` são entradas do motor que
**nenhuma fonte atual produz**. Fase 2: `abertura` = brapi
`regularMarketOpen` (com `regularMarketTime` como carimbo) ou, no Yahoo v8,
que não traz abertura, o 1º candle 5m do dia. `sessao` e
`houve_negocio_no_dia` precisam ser derivados do calendário e do volume. Sem
`abertura` a R2 não executa: ENFILEIRA. `abertura` não tem carimbo próprio:
a R2 só a usa com prova de que é a do dia (A1), isto é, dentro de
[`minima`, `maxima`] do dia e/ou igual à abertura do 1º candle 5m do dia em
`estado.candles5m`; sem prova (`abertura_sem_prova`) ou com contradição
(`abertura_inconsistente`) ENFILEIRA. A Fase 2 deve preencher `minima`/`maxima`
do dia ou fornecer os candles.

### 4.2 Watchdog: 600 s × 750 s

O motor usa 600 s (D-10, parametrizável). `agent.saude_laco` considera o laço
vivo se `haS < intervalo × 2,5`; com intervalo de 300 s são 750 s. Proposta
única para a **Fase 4**: degradado = contínuo aberto pelo calendário e mais de
600 s sem tick, contados do início do contínuo; `saude_laco` passa a delegar a
`avaliar_watchdog`. Fronteira: "mais de 10 min" = 600 s **não** dispara; 601 s
dispara.

### 4.3 ATRIBUICAO × ADR-023 D1/D2

O motor expõe `ATRIBUICAO` como **proposta** (`ENFILEIRAR`, motivo
`proposto_aguarda_juiz`, sem `Execucao` nem chave; A7) e
`VENCIMENTO_SEM_EXERCICIO` como `EXECUTAR` com `execucao=None` (baixa da
posição da opção, sem preço; o executor não pode ler `d.execucao` ali). `ATRIBUICAO` (entrega da ação ao strike) contradiz o ADR-023 D1/D2
(recompra sintética pelo intrínseco). **Proposto — aguarda o juiz de opções
(Fase 3).** O ADR-023 não foi editado.

### 4.4 R7 estrito × "≥" do prompt

O OC 055/2026-VNC (Anexo 3, nota 1) diz maior/menor, estrito. O prompt de
origem escreveu "≥". O motor segue o ofício; a divergência é pendência do
juiz (Fase 3). O R$ 0,01 do material de 2021 também fica `[a confirmar]`.

### 4.5 Grade horária: OC 055 × `app.pregao`

O OC 055/2026-VNC põe o contínuo até **17:55** no inverno americano, e o
calendário do motor segue isso. `app.pregao.FECHAMENTO = (16, 55)` é fixo (a
grade de verão do OC 005/2026-PRE). **No inverno o portão de produção fecha
cerca de 1 h antes do mercado** (achado para a Fase 2). A evidência que
corrobora o OC 055, em `server/tests/engine/fixtures/quotes_raw/`: brapi
`regularMarketTime` de MGLU3 em 11/12 = `2026-12-11T21:00:00Z` (18:00 BRT) e
Yahoo `meta.regularMarketTime` = 1797023149 (aprox. 18:05 BRT).

A série 5m do Yahoo está **truncada** na janela `regular` desatualizada dele
(10:00-17:00): barras até 16:55 e uma barra sintética 17:00 de volume 0 com o
fechamento, sem 17:00-17:55. Risco para a Fase 2: o Yahoo é a fonte do
intraday (ADR-008) e perde a última hora do contínuo no inverno americano.
O `exchange_calendars` (oráculo T8) tem fechamento fixo 18:00 e não distingue
a grade.

### 4.6 R4: 400 × 422

`setups.validar_marcos` recusa com 400; a R4 do prompt pede 422. O motor
devolve `codigo=422`; a rota passa a usá-lo na Fase 2.

### 4.7 R2 na venda × "nunca acima do último"

Na R2 o stop de venda executa na abertura **mesmo com o último abaixo dela**,
mas só na janela da abertura (`janela_abertura_s`, 1200 s: cobre os ticks de
10:12 e 10:16 do T1). Fora dela vale o gap tardio: `min(abertura, último)` na
venda, `max` na compra, nunca acima do mercado de agora (A3). O "nunca acima
do último" vale para R3, gap tardio e alvo (A4). Trade-off: dentro dos 20 min
da janela o stop ainda pode vender acima do último (T1 exige 27,89 com último
27,80).

### 4.8 Regras sem fonte oficial

Parâmetros de leilão de volatilidade, contrary exercise, grade de verão 2027,
estilo por série, `StalePriceTimeSpan` do LEAN e semânticas stop+alvo do LEAN:
todos `[a confirmar]`, com a regra conservadora adotada (não executar, ou
executar no pior caso).

### 4.9 Revisão pós-fase (`VERSAO_MOTOR` 1.1.0)

A revisão independente da Fase 1 mudou o comportamento abaixo. Cada item tem
guardião de teste (os guardiões antigos foram atualizados com nota, não
apagados).

| Achado | Mudança |
|---|---|
| A1 | Abertura só vale com prova (faixa do dia ou 1º candle 5m). |
| A2 | `criada_em=None` conta como criada agora (R3), nunca R2. Contrato Fase 2: `criada_em` = vigência do gatilho atual; regravar a cada edição. |
| A3/A4 | R2 só na janela da abertura; depois, gap tardio (pior entre abertura e último). Alvo nunca executa acima do último. |
| A5 | Stop cruzado em barra da lacuna, com preço de volta ao lado bom, executa no 1º tick válido a `min(gatilho, último)` (venda) com `atrasada=True`, só se `criada_em` existir e a barra for posterior à ordem. Só stop: alvo abaixo do limite violaria D-04. |
| A6 | R6 por existência de CALL vendida aberta sobre o subjacente (com ou sem link). Link inexistente ou que não casa bloqueia. |
| A7 | `ATRIBUICAO` = `ENFILEIRAR proposto_aguarda_juiz`, sem `Execucao`. |
| A8 | Carimbo além de `agora + 60 s` é recusado (`cotacao_no_futuro`). Diverge de `app.frescor`. |
| A9 | `validar_ordem_ao_salvar(ordem, cotacao, agora)` exige cotação válida (R1), senão 409. Limitação para a Fase 2: à noite e em fim de semana não se salva stop; a rota deve mostrar "mercado fechado". |
| A11 | Fechamento da R7 = cotação a partir do fim do call (`Calendario.fim_call`). |
| A12 | `EstadoMotor.fechamentos[(subjacente, vencimento)]`; sem ele após o dia, ENFILEIRAR `vencimento_atrasado_sem_fechamento_historico` (o watchdog/Fase 4 deve registrar). |
| A13 | Premissa: ticker + lado = uma posição (o estado não traz a quantidade). Saídas concorrentes: a de menor id executa, as demais NADA. Saída parcial em lotes separados exige o modelo da Fase 2. Ao executar uma saída, o executor deve cancelar as irmãs: o motor só impede a dupla venda no mesmo dia. |
| A15 | R8 antes do portão R1. |

## 5. T7: oráculo NautilusTrader

Uma tentativa dentro do timebox (D-13), **sem queda para casos à mão**:
`BacktestEngine` (conta CASH, NETTING, `bar_execution=True`, `Equity`
fictício `<TICKER>.BVMF` em BRL, lote 100, tick 0,01) confrontado com o
`decidir` sobre os candles 5m reais de RENT3, VIVT3, WEGE3 e MGLU3 (01/12 a
11/12/2026). Cada pregão vira um cenário "toque" (gatilho = fechamento
anterior × 0,99) e, quando a abertura gapeia, um "gap" (abertura + 0,05).
49 cenários; ordem O→H→L→C intrabarra é suposição; vale só para stop isolado.

| Resultado | Quantidade |
|---|---|
| Gaps comparados (R2 no motor) | 13, **13 coincidem em 1 tick** |
| Toques que dispararam nos dois | 24 (18 pela R3, 6 caíram em gap na abertura e vão pela R2) |
| Toques que não dispararam em nenhum | 12 |
| Disparos em barras diferentes ou só num dos lados | **0** |
| Toques com diferença > 1 tick | 14, todos com o motor **abaixo** do oráculo |
| Toques com o motor acima do oráculo | **0** |

A divergência é de semântica, não defeito (D-04): no toque intrabarra o
Nautilus preenche no gatilho (book L1 sobre a perna da barra,
`crates/execution/src/matching_engine/mod.rs::determine_market_price_and_volume@bd3661b:4488`);
o motor vê o **último negócio** e executa a `min(gatilho, último)`, que na
perna L é a mínima. Diferenças vistas: de -0,02 a -0,24 (ex.: MGLU3 02/12,
gatilho 11,93, motor 11,69). O motor fica igual ou pior que o oráculo, nunca
melhor, em linha com o princípio de não manipular resultado. A tabela
completa é gerada por `cd server && python -m tests.engine.oraculo_t7`.
O teste com Nautilus é pulado por `importorskip` na venv compartilhada; o
replay do motor (`test_engine_t7_replay.py`) roda nas duas.

## 6. Consequências e o que fica para as Fases 2 a 5 (D-16)

- **Fase 2**: executor único chamando `decidir`; derivar `sessao`,
  `houve_negocio_no_dia` e `abertura`; rota com R4 em 422; corrigir ou
  reconciliar `app.pregao.FECHAMENTO` com a grade OC 055; tratar a série
  truncada do Yahoo.
- **Fase 3**: juiz de opções decide `ATRIBUICAO` × ADR-023 e o "≥" da R7;
  transação das duas pernas da R6.
- **Fase 4**: definição única de watchdog (`saude_laco` delega ao motor).
- **Fase 5**: paridade `deviceStore` ↔ `serverStore`.
- Custo: o motor é um pacote novo a manter, com calendário próprio a
  atualizar a cada ofício da B3 (a grade muda duas vezes por ano).
- Ganho: um único lugar decide execução, com regra citada, versionada
  (`VERSAO_MOTOR`) e testada contra candles reais e contra um simulador
  consagrado.

## 7. Adendo 2026-12-12: decisões do dono antes da Fase 2

As seções 4 e 6 acima ficam como estavam (registro da Fase 1). Este adendo
fecha as pendências que o dono decidiu; a fonte é `DECISIONS.md`
(2026-12-12, "Motor de Decisão: decisões do dono antes da Fase 2").

| Pendência | Decisão | Efeito no motor (Fase 2) |
|---|---|---|
| A9: salvar sem cotação válida | Grava com geometria válida e marca "não validado contra cotação"; revalida no 1º ciclo com cotação válida e, se o stop estiver do lado errado, avisa e não executa | `validar_ordem_ao_salvar` deixa de devolver 409 por falta de cotação |
| §4.2 watchdog | Limiar único de 750 s, igual a `saude_laco` | o padrão de 600 s sai; fronteira igual à de produção (`hb_ha_s < 750` = vivo): 749 s vivo, 750 s degradado |
| §4.4 R7 estrito × "≥" | Estrito (OC 055/2026-VNC, Anexo 3, nota 1); "≥" descartado | sem mudança: o motor já é estrito; deixa de ser pendência do juiz |
| Q1 executor × `serverEnabled` | Stop/alvo para toda conta Operador com marcos; `serverEnabled` só para entrada | regra do executor da Fase 2 |
| Q2 idade da cotação | 900 s, com registro da idade e da fonte em cada execução | revisão com dados de 1 a 2 pregões |
| Calendário | `app.pregao` é a fonte de runtime; o motor recebe o calendário injetado; `boris_engine/calendario.py` é referência de teste | guardião da grade completa dentro da janela de vigências cadastradas |
| Corte do vencimento | Fim do call + 60 min (19:00 no inverno, 18:00 no verão) | o padrão `corte_vencimento=time(18, 0)` de `decidir` sai |
| Fase 5, paridade `deviceStore` | O ciclo local `deviceStore.cycle` fica como está | sem remoção na Fase 2 |

Estilo de exercício por série, túnel e opções semanais continuam
`[a confirmar]` até a Fase 3, com a regra conservadora.

### 7.1 Pesquisa das regras B3 `[a confirmar]` (12/12/2026, fontes oficiais)

Pesquisa com verificação adversarial independente; cada fonte foi baixada e lida.

- **Valor mínimo de R$ 0,01 no exercício automático: não está no texto vigente.**
  O Manual de Procedimentos Operacionais de Negociação (alteração 44,
  01/07/2026, OC 038/2026-VNC, item 3.2.6, II) exige referência "superior"
  ao strike na call e "inferior" na put. Os contratos de opção sobre ação,
  unit, fundo e BDR (OC 007/2026-VPC, cláusula 2.2) falam em diferença
  "positiva". O OC 006/2026-VPC (semanais) e o OC 055/2026-VNC, Anexo 3,
  nota 1, dizem o mesmo. O R$ 0,01 dos contratos é a variação mínima de
  preço, não critério de exercício. Com preço e strike em centavos, o efeito
  prático coincide com a regra de 2021 (notícia B3 de 20/04/2021, superada).
  Diferença zero não é exercida, o que confirma a regra estrita da §7.
- **Preço de referência:** último negócio da sessão regular no dia do
  vencimento; sem negócio no dia, o fechamento da última sessão com negócio.
  No caso normal coincide com o fechamento do call de fechamento, que é o que
  o motor e a produção usam (fechamento diário do ativo-objeto na data do
  vencimento). Diferença restante para a Fase 3: produção hoje não liquida
  sem o candle do dia (fail-closed); a regra da B3 usaria o último fechamento
  com negócio.
- **Percentual mínimo:** não existe para opção dentro do dinheiro. A
  "variação percentual permitida" é teto do contrary exercise de opção fora do
  dinheiro.
- **Grade de verão americano de 2027: não publicada.** Em 12/12/2026, o
  último ofício de grade do mercado à vista é o OC 055/2026-VNC (que revogou e
  substituiu o OC 050/2026-VNC). Os ofícios de verão anteriores saíram em
  18/02/2025 e 24/02/2026; espera-se o de 2027 entre fevereiro e início de
  março (inferência, não regra). Até lá vale o envelope `a_confirmar` de
  `app.pregao`, com aviso, a partir de 15/03/2027.

Fontes: MPO de Negociação da B3
(`b3.com.br/data/files/CF/D0/64/95/753D0A105BF9020AAC094EA8/MPO%20de%20Negociacao%20da%20B3.pdf`);
OC 007/2026-VPC; OC 006/2026-VPC; OC 055/2026-VNC; OC 057/2026-VNC; página
de produto "Opções sobre Ações"; listagem "Ofícios e comunicados" consultada em
12/12/2026.

## 8. Adendo 2026-12-14: integração da Fase 53

As seções 1 a 7 ficam como estavam. Este adendo reconcilia o §7 com o que a
Fase 53 (Fase 2 do Motor: integração) implementou. Fonte das decisões:
`DECISIONS.md` (entradas de 2026-12-12 a 2026-12-14 da Fase 53) e o gate 53-13.
O motor (`server/boris_engine`) não mudou: `VERSAO_MOTOR` segue 1.1.0 (H-08).

### 8.1 §7 × implementação

| §7 | O que a Fase 53 fez |
|---|---|
| A9: salvar sem cotação válida | `validar_ordem_ao_salvar` do motor continua devolvendo 409 sem cotação válida (motor intocado, H-08). A rota `PUT /api/position/{ticker}` NÃO propaga o 409: ela usa `motor_insumos.validar_ao_salvar` sobre a cotação de cache, sem rede (`main._position_on`), e grava com a marca "não validado" (`marcoNaoValidado`, com `precoRefSalvar`/`fonteRef`/`refEm` lidos só no servidor). A marca é revalidada no 1º ciclo com cotação válida (`executor_estado.revalidar_nao_validado`). |
| §4.6 R4: 400 × 422 | Geometria estrutural (stop ≥ alvo, alvo ≤ PM, valor ≤ 0) segue 400 via `setups.validar_marcos`, sem preço. Em `on`, marco de valor alterado do lado errado contra cotação válida em cache vira 422 na rota (H-04, regra `R4-LADO-ERRADO`). Em `off`/`sombra` vale o 400 de hoje. |
| §4.2 / §7 watchdog 750 s | Fica para a Fase 4 (H-08): `saude_laco` continua em produção como está; esta fase só grava o kv global `motorUltimoTick` por tick e o passa ao `decidir` como `ultimo_tick_em` (vivacidade global, D-12). |
| Corte do vencimento | O executor passa o corte ao motor (H-06); sem uso nesta fase, porque o vencimento (A3/A4) continua no legado (D-04). |
| Q1 executor × `serverEnabled` | Stop/alvo de ação em `on` roda para toda conta em Modo Operador com marcos. No tick, contas sem `serverEnabled` (H-01) são decididas só com cotação de cache (zero requisição nova, D-08 literal) e sem catraca; o ciclo completo roda no despertar. |
| Q2 idade da cotação | 900 s; cada execução grava idade e fonte em `execucoes`. |
| Calendário | `app.pregao` injetado; sem mudança. |
| `deviceStore.cycle` | Fica como está. Campos de execução só do servidor (`posicaoId`, `stopCriadaEm`, `alvoCriadaEm`, `marcoNaoValidado`) têm exceção de paridade aprovada (gate 53-13, item 10 (a)). |

### 8.2 Decisões da fase que entram no ADR

- **D-09 e o trade-off:** o executor sempre passa as CALLs vendidas abertas ao
  motor e nunca liga `perna_vinculada_id`; em `on`, stop/alvo da ação com CALL
  vendida aberta bloqueia a saída inteira e avisa. Custo: a parte livre da ação,
  que o legado vende hoje, fica sem proteção automática até a Fase 3.
- **D-08, correção de redação:** a R2 sem abertura provada só enfileira dentro de
  `janela_abertura_s = 1200 s`; fora da janela a ausência de abertura não
  enfileira e a R3 executa a `min(gatilho, último)`.
- **Persistência:** tabelas `execucoes` (chave R8 única, idade, fonte, modo) e
  `execucoes_sombra` (sem UNIQUE; a sombra nunca grava a chave R8 que o `on`
  lê). `executor.aplicar` é a única escrita de venda de stop/alvo de ação em `on`
  (transação única com `BEGIN IMMEDIATE`).
- **D-13:** regra por referência em `DECISIONS.md`; implementação em
  `executor_estado` (piso de armação, marcador global `motorPisoArmacao`).
- **Delta inerte de `off` (D-01):** campos novos nos mapeadores (open/high/low),
  tabelas vazias, campos aditivos de posição, kv `motorUltimoTick`, espera do laço
  por `asyncio.wait_for`, e a guarda de rollback `agent._guarda_marca_nao_validado`
  no ramo legado de A1 (inerte sem marca). Equivalência travada pelo golden
  `server/tests/test_motor_off_equivalencia.py`.

### 8.3 Divergências esperadas da sombra e `nao_explicada`

A sombra compara o motor com o que o legado fez e grava em `execucoes_sombra`
(`motor_sombra.comparar`). Rótulos esperados (não contam contra a virada):

1. `h01_sem_serverEnabled`: conta sem `serverEnabled` (legado não decide no tick);
2. `d09_call_vendida`: ação com CALL vendida aberta (D-09);
3. `r2_sem_abertura`: R2 sem abertura provada (R2 enfileira, legado vende);
4. `alvo_no_limite` (R-13);
5. `gap_abertura`: só com os dois lados executando;
6. `r5_lacuna`;
7. `a13_irmas`;
8. `r1_mais_estrita`;
9. `politica_produto`.

`nao_explicada` é toda divergência sem rótulo esperado e é a única que conta
contra a virada para `on`. Execução por gap do motor (não barrada por política)
sem rompimento visto pelo legado é SEMPRE `nao_explicada`, porque a prova A1 de
`regras.py:102-120` (abertura dentro de [mínima, máxima]) não distingue a
abertura da véspera. A etiqueta informativa `trajetoria_marca` (último rótulo)
marca divergência cujo (t, marco) tem marca "não validado"; não tira a linha da
contagem. Quatro divergências sombra × on na trajetória da marca podem não gerar
linha: ver `docs/OPERACAO-motor-executor.md`.

Trade-off: o motor é o executor único de A1 em `on`, ao custo de uma camada
nova de estado (`executor_estado`) e de uma fase de sombra; ganho: uma regra por
decisão, com idempotência persistida e rollback por env.
