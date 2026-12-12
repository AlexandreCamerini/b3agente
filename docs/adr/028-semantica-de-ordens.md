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

Convenção de citação: `caminho::função@SHA:linhas`. LEAN =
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
| `R2-GAP-ABERTURA` | Gatilho cruzado entre pregões executa na abertura real, nunca no preço velho. |
| `R3-PREGAO-CONTINUO` | Stop/alvo executa no pior caso permitido pelo último negócio, dentro do contínuo. |
| `R4-LADO-ERRADO` | Stop de venda acima do mercado (ou de compra abaixo) é recusado ao salvar. |
| `R5-ATRASO` | Após lacuna de ticks, executa no 1º tick válido e marca `atrasada`. |
| `R6-PERNA-VINCULADA` | Stop da ação com CALL vendida aberta exige duas pernas na mesma decisão ou bloqueia. |
| `R7-VENCIMENTO` | Vencimento só é processado após o fim do pregão do dia (corte 18:00 BRT, D-08). |
| `R8-IDEMPOTENCIA` | A mesma ordem no mesmo pregão e regra gera uma única execução. |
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
atravessado executa na abertura real; o alvo, no limite.

## 3. Matriz situação × LEAN × Nautilus × B3 × regra adotada

Caminhos Nautilus completos: `crates/execution/src/matching_engine/` e
`crates/execution/src/`.

| Situação | LEAN | Nautilus | B3 | Regra adotada |
|---|---|---|---|---|
| Stop de venda com gap na abertura | Se `Open <= Stop`, preenche em `Open - slip`, nunca no stop: `Common/Orders/Fills/EquityFillModel.cs::StopMarketFill@ae2f7e1:223-236` | Perna de abertura roda com `fill_at_market`; fill no open: `crates/execution/src/matching_engine/mod.rs::process_trades_from_bar@bd3661b`; teste `crates/execution/src/matching_engine/tests.rs::test_bar_gap_stop_fills_at_open@bd3661b` (cobre o caso de compra; simétrico por lado) | Pré-abertura 09:45-10:00 e contínuo a partir das 10:00 (OC 055/2026-VNC, Anexo 2) | **R2**: executa na abertura real (T1; o oráculo T7 confirma 13/13 gaps dentro de 1 tick). Sem `abertura` na cotação, ENFILEIRA. |
| Stop de venda no contínuo (toque intrabarra) | Dispara se `bar.Low <= StopPrice`; fill em `StopPrice - slip`: `Common/Orders/Fills/EquityFillModel.cs::StopMarketFill@ae2f7e1:222-223,238` | Fill no trigger (book L1 sobre a perna da barra): `crates/execution/src/matching_engine/mod.rs::determine_market_price_and_volume@bd3661b`; critério `bid <= trigger`: `crates/execution/src/matching.rs::is_stop_matched_with_trigger_type@bd3661b` | Contínuo 10:00-17:55 na grade vigente (OC 055/2026-VNC) | **R3**: `min(gatilho, último)`. O motor vê o último negócio, não a barra; pode executar abaixo do trigger e nunca acima (ver seção 5). |
| Stop de compra (gap e contínuo) | Espelho: `High >= Stop`; se `Open >= Stop`, fill em `Open + slip`: `Common/Orders/Fills/EquityFillModel.cs::StopMarketFill@ae2f7e1:243-258` | Critério `ask >= trigger`; código simétrico por lado: `crates/execution/src/matching.rs::match_stop_order@bd3661b` | idem | **R2/R3** espelhadas: gap na abertura; contínuo `max(gatilho, último)`. |
| Alvo de venda no contínuo | Dispara só se `bar.High > limit` (estrito); fill em `limit`: `Common/Orders/Fills/EquityFillModel.cs::LimitFill(privado)@ae2f7e1:452-460` | Fill no preço do limite (sem slippage): `crates/execution/src/matching_engine/tests.rs::test_l1_bar_slippage_never_crosses_limit_or_protection_price@bd3661b` | idem | **R3**: executa no limite; nunca melhor que o limite. |
| Alvo com gap a favor | Melhora para a abertura (`Open > limit` → `Open`): `Common/Orders/Fills/EquityFillModel.cs::LimitFill@ae2f7e1:453-468` | Fica no limite (ordem resting é Maker; sem melhoria): `crates/execution/src/matching_engine/mod.rs::determine_limit_price_and_volume@bd3661b`. Inferência lida do código; sem teste upstream de gap a favor. | idem | **D-04: no limite.** Mais conservador que o LEAN; não manipula resultado para melhor. |
| Mercado fechado / sessão não contínua | Stop e trailing só no horário regular; sem fill, ordem fica pendente: `Common/Orders/Fills/EquityFillModel.cs::StopMarketFill@ae2f7e1:211-212` | Por evento, não por calendário (`MarketStatus`); só casa com mercado `Open`: `crates/execution/src/matching_engine/mod.rs::iterate_with_mode@bd3661b` | Grade por data; fim de semana/feriado sem pregão (OC 003/2026-VNC e OC 057/2026-VNC) | **R1**: fora do `CONTINUO` pelo calendário próprio, ENFILEIRAR. Fail-closed. |
| Leilão de abertura e de volatilidade | Sem equivalente citado (`[a confirmar]`) | Sem equivalente citado | Sem negociação contínua em leilão; ofertas stop não podem ser registradas durante leilão (Manual de Procedimentos Operacionais de Negociação, 16/06/2025); percentuais e duração por ativo `[a confirmar]` | `Sessao.LEILAO`/`PRE`/`CALL` não executam (R1). Estado de leilão de volatilidade não é produzido pela fonte atual (Fase 2). |
| Dado velho | Para gatilho: só barra com fim posterior à criação da ordem: `Common/Orders/Fills/EquityFillModel.cs::GetBestEffortTradeBar@ae2f7e1:1032-1037`. Janela `StalePriceTimeSpan` só para market; default `[a confirmar]` | Trailing descarta preço velho após reabertura: `crates/execution/src/matching_engine/mod.rs::trailing_market_prices@bd3661b` | n/a | **R1**: `max_idade_s` (default 900 s); sem carimbo, de outro dia BRT, anterior ao início do contínuo ou no futuro além de 60 s (`cotacao_no_futuro`) rejeita; ENFILEIRAR. Diverge de `app.frescor`, que conta idade 0 para o futuro (Fase 2 reconcilia). |
| "Houve negócio no dia" | O LEAN não checa volume: `Common/Orders/Fills/EquityFillModel.cs::GetBestEffortTradeBar@ae2f7e1:995-1024,1032-1037` | Sem equivalente citado | n/a | Regra **própria do Boris+**: `houve_negocio_no_dia=False` não executa (R1). Entrada derivada na Fase 2. |
| Lacuna de ticks / atraso (R5) | Sem barra nova após a ordem, sem fill: `Common/Orders/Fills/EquityFillModel.cs::GetBestEffortTradeBar@ae2f7e1:1033-1037` | Sem equivalente citado | n/a | **R5**: executa no 1º tick válido, `atrasada=True`; `hora_gatilho` reconstruída dos candles 5m, ou `None` com motivo (D-06); nunca inventa a hora. |
| Trailing: disparo × reancoragem | Fill antes do update: `Common/Orders/Fills/FillModel.cs::TrailingStopFill@ae2f7e1:455-460` (5c); âncora só avança: `Common/Orders/TrailingStopOrder.cs::TryUpdateStopPrice@ae2f7e1:155-171` | Disparo avaliado com o trigger antigo, atualização pós-matching: `crates/execution/src/matching_engine/mod.rs::maintain_orders_after_match@bd3661b` (4d); ratchet: `crates/execution/src/trailing.rs::trailing_stop_calculate@bd3661b` | n/a | Disparo avaliado com o **gatilho vigente antes de qualquer reancoragem**. A reancoragem segue no ADR-016 até a Fase 2. |
| Stop e alvo na mesma barra | `[a confirmar]` (não aberto) | Só pela ordem das pernas, padrão O→H→L→C, alvo antes do stop (viés otimista para long): `crates/execution/src/matching_engine/mod.rs::bar_high_first@bd3661b` | n/a | O motor vê **ticks**, não barras: vale o que chegar primeiro. O T7 só cobre stop isolado. |
| Fill parcial | Inexistente: `FillQuantity = order.Quantity`: `Common/Orders/Fills/EquityFillModel.cs::LimitFill@ae2f7e1:438,457` | Sem equivalente citado | n/a | **Tudo-ou-nada** por desenho (`CLAUDE.md`, achado C-14); não implementar fill parcial. |
| Stop do lado errado ao salvar | Sem equivalente citado | `reject_stop_orders` (default `true`) rejeita stop já "no mercado": `crates/execution/src/matching_engine/mod.rs::process_trailing_stop_order@bd3661b` | n/a | **R4**: `validar_ordem_ao_salvar` devolve 422 com sugestão "vender a mercado". Hoje `setups.validar_marcos` recusa com 400 (rota HTTP é Fase 2). |
| Perna vinculada (CALL vendida) | Sem equivalente | Sem equivalente | n/a | **R6**: decisão composta (ação + recompra da call, mesmo `grupo`) ou bloqueio; transação é da Fase 3; ADR-026 é o precedente. |
| Vencimento / exercício | Sem equivalente | Sem equivalente | Exercício automático a partir de 19:15; call exercida se referência > strike, put se < (OC 055/2026-VNC, Anexo 3, nota 1); séries vincendas negociam até 16:45. Estilo (americano/europeu) por série: `[a confirmar]`. R$ 0,01 de lucro mínimo do material "Exercício Automático de Opções sobre Ações" (2021), vigência `[a confirmar]` | **R7**: só após 18:00 BRT (D-08), compara fechamento do subjacente e strike, **estrito** (`>`/`<`). Sem assumir estilo. |
| Idempotência | Sem equivalente citado | Sem equivalente citado | n/a | **R8**: chave = hash de (`ordem_id`, data do pregão BRT, `regra_id`); nunca do timestamp do tick. |
| Watchdog | Sem equivalente | Sem equivalente | n/a | **R9**: contínuo aberto e mais de 600 s sem tick = degradado (ver seção 4). |
| Calendário | Sem equivalente citado | Sem calendário embutido (`crates/execution/src/matching_engine/mod.rs::process_status@bd3661b`); BVMF (`exchange_calendars`) é o oráculo do T8 | Grade muda com o horário de verão dos EUA (OC 055/2026-VNC; OC 005/2026-PRE); feriados e Quarta-feira de Cinzas (OC 003/2026-VNC, OC 057/2026-VNC); 24/12 e 31/12 sem sessão | Tabela própria por data em `boris_engine/calendario.py`, guardião contra `app.pregao.feriados`. Grade 2027 `[a confirmar]`. |

## 4. Divergências e pendências (expostas, não resolvidas aqui)

### 4.1 Entradas derivadas na Fase 2

`sessao`, `houve_negocio_no_dia` e `abertura` são entradas do motor que
**nenhuma fonte atual produz**. Fase 2: `abertura` = brapi
`regularMarketOpen` (com `regularMarketTime` como carimbo) ou, no Yahoo v8,
que não traz abertura, o 1º candle 5m do dia. `sessao` e
`houve_negocio_no_dia` precisam ser derivados do calendário e do volume. Sem
`abertura` a R2 não executa: ENFILEIRA.

### 4.2 Watchdog: 600 s × 750 s

O motor usa 600 s (D-10, parametrizável). `agent.saude_laco` considera o laço
vivo se `haS < intervalo × 2,5`; com intervalo de 300 s são 750 s. Proposta
única para a **Fase 4**: degradado = contínuo aberto pelo calendário e mais de
600 s sem tick, contados do início do contínuo; `saude_laco` passa a delegar a
`avaliar_watchdog`. Fronteira: "mais de 10 min" = 600 s **não** dispara; 601 s
dispara.

### 4.3 ATRIBUICAO × ADR-023 D1/D2

O motor expõe `ATRIBUICAO` e `VENCIMENTO_SEM_EXERCICIO` como decisões sem
efeito. `ATRIBUICAO` (entrega da ação ao strike) contradiz o ADR-023 D1/D2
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

Na R2 o stop de venda executa na abertura **mesmo com o último abaixo dela**.
O "nunca acima do último" vale para a R3. Foi o caso do T1.

### 4.8 Regras sem fonte oficial

Parâmetros de leilão de volatilidade, contrary exercise, grade de verão 2027,
estilo por série, `StalePriceTimeSpan` do LEAN e semânticas stop+alvo do LEAN:
todos `[a confirmar]`, com a regra conservadora adotada (não executar, ou
executar no pior caso).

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
`crates/execution/src/matching_engine/mod.rs::determine_market_price_and_volume@bd3661b`);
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
