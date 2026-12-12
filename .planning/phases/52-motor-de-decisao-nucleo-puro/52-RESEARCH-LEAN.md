# 52 — Pesquisa LEAN (QuantConnect) para o ADR-028 "Semântica de ordens"

Somente leitura. Repo: https://github.com/QuantConnect/Lean, clone esparso (`Common/Orders`), SHA `ae2f7e1d9e381c3b77f0506757271d1f6d4bcaaf` (abreviado `@ae2f7e1`).
Arquivos abertos: `Common/Orders/Fills/EquityFillModel.cs`, `FillModel.cs`, `FillModelParameters.cs`, `Common/Orders/TrailingStopOrder.cs`.
Convenção de citação: `caminho::função@SHA:linhas`. Caminhos relativos à raiz do Lean.
Não verificado (fora do sparse): valor default de `StalePriceTimeSpan` (só a propriedade em `FillModelParameters.cs:47,79`), `Prices.cs`, `Securities/*`, slippage default.

Nota de escopo: o Lean preenche sobre barras OHLC (modelo de Equity), mas o Boris+ opera com candles diários/15min; a semântica abaixo é referência, não contrato. Equity usa `EquityFillModel` (override); `FillModel` é o fallback genérico.

## Tabela situação → comportamento LEAN → citação

| # | Situação | Comportamento LEAN | Citação |
|---|----------|--------------------|---------|
| 1a | Stop market de venda, sem gap | Dispara se `bar.Low <= StopPrice`; preenche em `StopPrice - slip` | `Common/Orders/Fills/EquityFillModel.cs::StopMarketFill@ae2f7e1:222-223,238` |
| 1b | Stop market de venda, gap de abertura (abre abaixo do stop) | Se `bar.Open <= StopPrice`, preenche em `Open - slip` (não no stop), com mensagem "FilledWithOpenDueToUnfavorableGap". Usa Open e Low; nunca "último preço" | `EquityFillModel.cs::StopMarketFill@ae2f7e1:223-236` |
| 1c | Stop market de compra, gap acima | Espelho: `High >= Stop`; se `Open >= Stop`, fill em `Open + slip` | `EquityFillModel.cs::StopMarketFill@ae2f7e1:243-258` |
| 2a | Limit de venda (alvo), sem gap | Dispara só se `bar.High > limit` (estrito: "assume que somos o último da fila"); fill em `limit` | `EquityFillModel.cs::LimitFill(privado)@ae2f7e1:452-460`; racional no doc `:384-387` |
| 2b | Limit de venda, gap favorável (abre acima do limite) | `Open > limit` → fill em `Open` (melhor que o limite, nunca pior). Compra espelhada: `Low < limit`, `Open < limit` → `Open` | `EquityFillModel.cs::LimitFill@ae2f7e1:453-468` (venda), `434-449` (compra) |
| 2c | "Nunca melhor/pior que o limite" | Fill de limit é sempre >= limite (venda) / <= limite (compra); gap favorável melhora o preço, nunca piora. No `FillModel` genérico: `Max(Low, limit)` na venda, `Min(High, limit)` na compra | `Common/Orders/Fills/FillModel.cs::InternalLimitFill@ae2f7e1:731-753` |
| 2d | Stop limit | Dois estágios: `StopTriggered` (Low < Stop na venda / High > Stop na compra), depois perna limit. Se a barra inteira é posterior ao gatilho, vira `LimitFill`. Na barra do gatilho, venda só preenche se `prices.Current > LimitPrice`, a `Max(Low, LimitPrice)`; compra espelhada com `Min(High, LimitPrice)`. Estado do gatilho persiste (`StopTriggered`, `StopTriggeredTime`). Não preenche no mesmo bar se Current não cruza o limite | `EquityFillModel.cs::StopLimitFill@ae2f7e1:280-363` (venda `338-358`); base `FillModel.cs::StopLimitFill@ae2f7e1:486-` |
| 3a | Mercado fechado: market | `IsExchangeOpen(asset,false)` falso → retorna evento sem fill (ordem permanece pendente/aberta, não rejeitada). Market usa só horário regular | `EquityFillModel.cs::MarketFill@ae2f7e1:131-132`; `FillModel.cs::InternalMarketFill@ae2f7e1:290-291` |
| 3b | Mercado fechado: stop market / trailing | Idem, só horário regular (`false` fixo), sem extended hours | `EquityFillModel.cs::StopMarketFill@ae2f7e1:211-212`; `FillModel.cs::TrailingStopFill@ae2f7e1:415-416` |
| 3c | Mercado fechado: limit / stop limit | Permite extended hours conforme a assinatura (`IsExtendedMarketHours()` das configs); fora disso, sem fill | `EquityFillModel.cs::LimitFill@ae2f7e1:415-422`; `StopLimitFill@ae2f7e1:289-297` |
| 3d | Definição de "aberto" | `Exchange.Hours.IsOpen(LocalTime, extended)`; se fechado agora, só considera aberto se a última barra cobre o instante (barra > 1h: mesmo dia; senão `LocalTime <= bar.EndTime`) e `IsOpenDuringBar` | `FillModel.cs::IsExchangeOpen(asset,bool)@ae2f7e1:1237-1259` |
| 4a | Dado velho, ordens com gatilho (stop/limit/trailing) | Bloqueio binário relativo à ORDEM, não ao relógio: não preenche se a barra termina em/antes de `order.Time` (`EndTime <= order.Time`). Equity: `GetBestEffortTradeBar` devolve `null` nesse caso | `EquityFillModel.cs::GetBestEffortTradeBar@ae2f7e1:1032-1037` (usado em `:215-218`, `:424-428`); `FillModel.cs::TrailingStopFill@ae2f7e1:422-423`, `InternalLimitFill@:724-725`, `StopLimitFill@:304` |
| 4b | Dado velho, market | Janela de staleness configurável: `cutOff = orderTime - StalePriceTimeSpan`; dado com `EndTime >= cutOff` é fresco; senão `stalePrice=true` e usa o "melhor esforço" velho | `EquityFillModel.cs::GetBestEffortAskPrice@ae2f7e1:783-784,798,814,832,849,859-863`; `FillModelParameters.cs@ae2f7e1:47,79` (default não verificado) |
| 4c | Dado velho, market: decisão de esperar | Se stale e `ShouldWaitForFreshDataOnStale`: não preenche (espera barra nova). Espera se resolução hora/dia (sempre) ou se o dado está atrás do `order.Time` por mais de 1 barra da resolução mais fina; tick nunca espera. Dentro de 1 barra: preenche no preço velho com aviso (`FilledAtStalePrice`) | `EquityFillModel.cs::MarketFill@ae2f7e1:162-170`; `FillModel.cs::ShouldWaitForFreshDataOnStale@ae2f7e1:1072-1093`, `InternalMarketFill@:304-313` |
| 4d | Market hora/dia que repousou antes da barra | Preenche no `Open` da barra (como MOO), não no Close | `FillModel.cs::GetMarketFillPrice@ae2f7e1:1107-1119` |
| 5a | Trailing stop: fill | Venda: se `Low <= StopPrice`, fill em `Min(StopPrice, Current - slip)` ("pior caso"); compra espelhada com `Max`. Antes: exige mercado aberto (regular) e dado não-velho | `FillModel.cs::TrailingStopFill@ae2f7e1:415-451` |
| 5b | Trailing stop: atualização da âncora | Só DEPOIS de tentar o fill e apenas se não preencheu; usa `High` da barra (venda) / `Low` (compra); stop só sobe (venda) / desce (compra), nunca recua | `FillModel.cs::TrailingStopFill@ae2f7e1:455-467` (comentário `:455-460`); `Common/Orders/TrailingStopOrder.cs::TryUpdateStopPrice@ae2f7e1:155-171`, `CalculateStopPrice@:181-194` |
| 5c | Trailing: ordem de operações (invariante) | Fill antes do update evita que o stop re-ancorado acima do Low impeça o fill na mesma barra | `FillModel.cs::TrailingStopFill@ae2f7e1:455-460` |
| 6a | "Houve negócio?" / barra sem volume | Não há checagem de `Volume` nas funções de fill: a presença de barra de trade/quote de `EndTime` posterior à ordem é o critério. `Volume` só é usado para montar barra de ticks e em slippage de volume | `EquityFillModel.cs::GetBestEffortTradeBar@ae2f7e1:995-1024,1032-1037`; slippage: `Common/Orders/Slippage/VolumeShareSlippageModel.cs`, `MarketImpactSlippageModel.cs` (somente grep, não aberto) |
| 6b | Fill parcial | Não existe: `FillQuantity = order.Quantity` em todos os caminhos; "TODO: DepthLimited... bar.Volume" admite a lacuna. Alinhado ao D tudo-ou-nada do Boris+ (CLAUDE.md, C-14) | `EquityFillModel.cs::LimitFill@ae2f7e1:437,456` (TODO), `:438,457` |
| 6c | Fill-forward / dado sem barra nova | Sem barra nova com `EndTime > order.Time` → sem fill (ordem de gatilho espera) | `EquityFillModel.cs::GetBestEffortTradeBar@ae2f7e1:1033-1037` |

## Implicações para o ADR-028 (propostas, a decidir)

1. Stop de venda com gap: preencher em `min(open, stop)` na barra do gatilho, não no stop. Já é a regra do Lean (`Open <= Stop` → Open), e é o caso adverso que não pode ser mascarado (princípio de não manipular resultado).
2. Alvo (limit de venda): fill em `max(open, limite)`; gap favorável melhora, nunca piora. Lean exige `High > limite` estrito (conservador: tocar o limite sem ultrapassá-lo não preenche).
3. Fora do pregão: ordem fica PENDENTE, não rejeitada (Lean retorna evento sem fill); no Boris+ princípio 4 diz impedir operação dependente de dado inválido, então "rejeitar na submissão vs. pendurar até a abertura" é decisão de produto separada.
4. Dado velho: o critério do Lean para ordens com gatilho é "barra com fim posterior à criação da ordem". Para market há janela de staleness parametrizável (`StalePriceTimeSpan`) mais regra de esperar nova barra. Ambos sem inventar preço, consistente com princípio 4.
5. Trailing: fill primeiro, re-ancoragem depois, usando High (venda); âncora só avança. Fill em `min(stop, current - slip)`.
6. Volume zero/ausente: o Lean ignora volume na decisão de fill. Se o ADR exigir "houve negócio no dia", isso é regra PRÓPRIA do Boris+, não herdada do Lean.
