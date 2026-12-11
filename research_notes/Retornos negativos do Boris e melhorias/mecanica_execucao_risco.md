# Mecânica de execução, saída e gestão de risco do Boris+ (do envio da ordem ao fechamento)

Premissas: leitura estática do código do worktree (sem rodar nada, sem produção). Fontes são `arquivo:linha` do repo (não há URLs). Paths relativos à raiz do worktree. Números marcados "(cálculo meu)" são aritmética sobre parâmetros do código; premissas de mercado (ATR típico de ações da B3) NÃO foram verificadas em fonte externa e estão rotuladas como hipótese.

## 1. Preço de execução e custos (spread, slippage, corretagem, emolumentos, IR)

### Takeaway
O motor executa 100% ao preço cru da cotação (ou do fechamento da última barra de 15m na entrada automática), com custo ZERO: não existe spread, slippage, corretagem, emolumento nem IR no código, apesar do CLAUDE.md declarar "custos, spread, slippage e taxas configuráveis e exibidos". Isso torna o simulador otimista por construção; ainda assim o resultado é negativo, ou seja, o problema vem da expectância bruta, não dos custos.

### Cited Findings
- `store.buy` debita `qty * price` sem qualquer acréscimo: `cash = round(cash - qty * price, 2)` — `server/app/store.py:974`. `store.sell` credita `sold * price` e `pnl = (price - avg) * sold` — `server/app/store.py:1032,1037`. Nenhum parâmetro de custo/taxa nas assinaturas (`store.py:916`, `:992`).
- Busca por slippage/corretagem/emolumento/IRRF/imposto em `server/app` e `web/src` (exceto App.jsx) não achou nenhuma implementação; ocorrências só em docs: CLAUDE.md:54 (promessa), ADR-016 (`docs/adr/016-...md:1039-1040`: "Custos não modelados. Sem corretagem, emolumentos, spread explícito ou slippage. Todos empurram a expectância para baixo") e ADR-012 (`docs/adr/012-...md:109,160`: "slippage vs. previsto" não implementado, "dado não existe, não será fabricado").
- Entrada automática: preço = `r.get("fechamento15m")`, i.e. o fechamento da última barra de 15m FECHADA da passada intraday, não a cotação viva — `server/app/agent.py:875`; origem em `server/app/timing.py:120` (`"fechamento15m": close`, close = `resumo15m["close"]`). Preço de entrada pode estar defasado (barra de até 15 min + atraso do feed) vs. o preço corrente.
- Saída automática (stop/alvo/trailing): `store.sell(conn, t, price, ...)` com `price = q.get("price")`, a cotação do ciclo — `agent.py:1333-1334,1458`. NÃO é o preço do stop: a venda sai ao preço corrente observado, que pode ser pior (ou melhor, no alvo) que o nível. Fonte da cotação do ciclo: brapi como primária, Yahoo como fallback — `candle_provider.py:624-636,663-693` (`get_quotes_exclusive`).
- Quantidade normalizada a lotes de 100 em `store.buy` (`qty = max(100, round(qty/100)*100)`, `store.py:924`) — compra manual/pendente nunca fica abaixo de 1 lote e arredonda para CIMA/mais próximo, podendo exceder o risco de 1%; só a entrada automática arredonda para baixo (`setups.py:871`, `agent.py:917`).
- Backtest de referência usa 0,2% de round-trip hipotético: "a 0,2% de round-trip (emolumentos + slippage conservador), o setup diário vai de −0,186% para −0,386% por operação" — `docs/adr/016-...md:553-557`. É estimativa do próprio ADR, não parâmetro do app.

### Inferences
- Realismo da saída por stop: a venda ao preço pós-rompimento (e não ao nível do stop) é pessimista vs. os backtests, que assumem fill no stop (empate a favor do stop, ADR-016 Adendo 5). Com ciclo a cada 5–15 min (seção 3), o overshoot esperado por stop é positivo; a decomposição fina é hipótese (seção 3).
- Para entradas, o uso do fechamento da barra 15m anterior é neutro em média, mas introduz atraso: o `revalidar_na_execucao` (`setups.py:843`) valida R:R no preço defasado, não no preço real de execução.
- Se custos fossem aplicados, o resultado piora, nunca melhora: 0,2% round-trip ≈ 0,05R com stop de ~1,5×ATR (cálculo meu, assumindo ATR14 diário ≈ 2,5% do preço — hipótese não verificada).

### Gaps
- Nenhum default de corretagem/emolumento/IR existe para reportar; não há valor a citar. Não verifiquei o `deviceStore` linha a linha para custos (grep global em `web/src` sem App.jsx não achou nenhum).
- ATR14 típico das ações da B3 não foi pesquisado externamente; o valor 2–3% é premissa.

---

## 2. Posicionamento do stop e trailing

### Takeaway
O stop do motor fica na invalidação técnica − 0,1×ATR, com piso de 1×ATR e teto de 3×ATR da entrada; portanto, em termos de ATR diário, nunca fica "dentro do ruído" por construção (mínimo 0,5×ATR de distância, quase sempre ≥1×ATR). O risco está no trailing 2×ATR + breakeven a 1R (Fase 50 D-14, ligado por padrão), que o próprio backtest do ADR-016 mostrou derrubar a taxa de acerto de 44% para 25% e piorar a expectância; a variante com breakeven a 1R não foi medida.

### Cited Findings
- Stop = invalidação − `MARCO_FOLGA_ATR`(0,1)×ATR; se distância < `MARCO_STOP_MIN_ATR`(0,5)×ATR vira entrada − `MARCO_STOP_PISO_ATR`(1,0)×ATR; se > `MARCO_STOP_MAX_ATR`(3,0)×ATR recusa a operação — `server/app/setups.py:637-640,688-701`.
- Entrada = gatilho (ou fechamento, se já rompido dentro de 0,5R: `ZONA_PERSEGUICAO=0.5`) — `setups.py:627,745-764`.
- Gestão padrão (Fase 50 D-14), default ON (`gestaoAuto is not False`): ao preço ≥ avg + 1R, stop sobe para o PM; depois `max(avg, preço − 2×ATR)`; só sobe — `agent.py:525-564` (`GESTAO_BREAKEVEN_R=1.0`, `ATR_MULT_DEFAULT=2.0` em `agent.py:466`). Decisão registrada em `.planning/phases/50-.../50-CONTEXT.md:41`.
- Aplicação no laço: o maior nível entre gestão e trailing global; só grava se `novo > stop atual` e `novo < price` — `agent.py:1352-1400`.
- Trailing global opcional: `rules.trailing` default FALSE (`bool(rules.get("trailing"))`, `agent.py:987`); modos percentual (default 5%), atr (mult 2,0, faixa 1–4), estrutura (mínima de 5 velas, faixa 2–20) — `agent.py:465-522,989-992`.
- ADR-016 Adendo 5 (replay do Operador real, 34.587 sinais, teto 60 barras): braço A fixo (stop + alvo 1R) −0,115R, acerto 44,3%; B trailing ATR 2× sem alvo −0,160R, acerto 25,3%, ganho médio +1,99R, perda média −0,89R; C trailing + alvo dinâmico (config real) −0,167R; D 50% em 1R + trailing −0,142R, acerto 37,0%. "Isso vale para todos os 17 pares setup × lado sem exceção" — `docs/adr/016-...md:775-850`. Conclusão do ADR: "Gestão de risco não cria edge — ela limita estrago".
- O Adendo 5 é de 2026-08-20; a Fase 50 (stop/alvo/gestão atuais) é posterior (decisões de 2026-10-21). `grep breakeven` em `docs/adr/016*.md` e `017*.md` não retorna nada: o breakeven a 1R e a nova geometria de stop (floor 1×ATR/cap 3×ATR) não foram backtestados. O próprio plano 50-02 admite "quebra de série" (`.planning/phases/50-.../50-02-PLAN.md:148`).
- Existe `scripts/backtest_operador.py` (e `backtest_gate.py`, etc.) no repo — não executei.

### Inferences
- Stop "dentro do ruído": o piso de 1×ATR(14) diário protege contra ruído diário médio, mas NÃO contra ruído intradiário com polling de 15 min (seção 3) nem contra o gap. O que corta vencedores cedo não é o stop inicial, é o breakeven exatamente no PM a 1R: qualquer devolução até o PM (inclusive o preço ao dar a volta em 15 min) vira saída a ≈0R menos custo/overshoot (hipótese, mecanismo plausível, sem medição). Isso converte parte dos "ganhadores a caminho do alvo 1,5–2R" em ≈ zero e reduz a taxa de alvos atingidos.
- O padrão medido no Adendo 5 é exatamente "cortar vencedores/deixar perdedor correr" ao contrário: o payoff sobe (+1,99R vs −0,89R) mas o acerto cai tanto que a expectância piora. Para o Boris, a gestão padrão D-14 está mais próxima da família B/D (D-14 = 1R→breakeven, não 50% parcial) — o efeito líquido é desconhecido, mas a direção do desenho é a que o ADR mostrou ser negativa.
- Posição com stop largo (≈3×ATR) e alvo de 1,5–2R: o alvo fica ≥4,5–6×ATR do preço de entrada, tempo de exposição maior, mais ruído de mercado antes do desfecho (cálculo qualitativo meu).

### Gaps
- Não foi medida a expectância da geometria pós-Fase 50 nem do breakeven a 1R. Não rodei os scripts de backtest.
- ATR diário típico de B3 não verificado em fonte.

---

## 3. Alvo, R:R, saídas parciais, time stop, ritmo do ciclo e preço de fill

### Takeaway
O R:R de plano é ≥ 1,5 por regra (alvo = 1ª resistência que fecha ≥1,5R, senão projeção 2R). Não há saída parcial nem time stop no Operador. Stop e alvo só são avaliados a cada ciclo (base 300 s; por usuário `intervalMin` default 15 min) contra a COTAÇÃO spot, e a venda sai ao preço visto no ciclo — não no nível.

### Cited Findings
- Alvo do motor: primeira resistência > entrada + 0,25×ATR se R:R ≥ 1,5; senão a operação é recusada ("Teto próximo demais"); sem resistência, projeção 2R — `setups.py:704-728` (`MARCO_ALVO_PROJECAO_R=2.0`, `RR_MINIMO = skill_ref.RR_MIN = 1.5`, `skill_ref.py:32`). Para posição já aberta (`exigir_rr=False`): resistência com R:R≥1,5 ou projeção exata de 1,5R — `setups.py:709-720`.
- Entrada automática só passa se `revalidar_na_execucao` ok (R:R ≥ 1,5 no preço executado, sem perseguição >0,5R, geometria válida) — `agent.py:890-903`, `setups.py:843-857`.
- Alvo dinâmico: opt-in (`alvoDinamico` default False, `agent.py:994`); estende alvo em +1,5×ATR, máx. 2 extensões, exige R:R ≥ 1,5 medido contra o risco ORIGINAL (`stopInicial`) — `agent.py:580-623`. Não muda o stop. Quando ligado e o alvo é batido, a posição NÃO é fechada naquele tick (`hit_alvo=False`) — `agent.py:1405-1419`. Medido em ADR-016 Adendo 5 como pior (−0,167R vs −0,160R).
- Sem saídas parciais e sem time stop no ciclo: a única saída é `store.sell` total (sem `qty=`) — `agent.py:1458`; `grep cooldown|time stop|prazo` em `agent.py` não achou regra de tempo. (Existe `store.sell` com venda parcial manual, `store.py:1030-1036`.)
- Ordem dentro do ciclo: gestão/trailing sobe o stop → depois checa `price <= stop` e `price >= alvo` — `agent.py:1352-1401`, `_gatilho_saida` em `agent.py:1074-1080`. Stop é testado contra `price` (cotação), não contra a mínima da barra.
- Cadência: `INTERVAL_S_DEFAULT = 300` (`agent.py:33`, env `B3_AGENT_INTERVAL_S`); gate por usuário `intervalMin` default 15, faixa 1–240 — `agent.py:997,2030-2048`. Se a passada falha sem cotação, tenta no próximo tick base (`agent.py:2058-2066`).
- Pregão: ciclo só roda dentro do pregão (delegado a `pregao.py`); fora dele só avisa e vence opções — `agent.py:1296-1305`; after-market desligado por padrão — `pregao.py:16-20`. Na abertura "o 1º ciclo reavalia com o preço corrente (gap real)" — `agent.py:1295`. Logo, um gap overnight abaixo do stop executa ao preço da 1ª cotação do dia (realista, sem otimismo).
- Cotação ausente: ticker sem preço é pulado ("stop/alvo dessas posições NÃO foram avaliados nesta passada") — `agent.py:1334-1335,1544-1551`.
- Sem cotação confiável em tempo real: a fonte pode estar atrasada (brapi grátis/Yahoo); não verifiquei o atraso exato no código (o rótulo de atraso existe no front/ADR-008).

### Inferences
- Assimetria do fill: stop e alvo são ambos executados "ao preço do ciclo". Overshoot adverso médio por stop acionado com ciclo de 15 min (σ 15 min ≈ 0,5% do preço, se o ATR diário for ≈2,5%: σ_dia/√26) ≈ algumas dezenas de centésimos de % ≈ 0,05–0,15R (hipótese, dependente do ATR real). Para alvos, o overshoot é favorável e simétrico em tese; o efeito líquido é pequeno vs. a expectância bruta.
- Como o stop usa o spot e não a mínima da barra, o simulador é MENOS sujeito a pavios do que os backtests (que testam `low`) — fator que favorece o live em relação ao backtest, parcialmente compensando o polling.
- "Cortar vencedor/deixar perdedor correr" — o design faz o contrário: perdas limitadas por stop fixo (≈1R) e ganho limitado pelo alvo (1,5–2R) + breakeven, sem time stop; o ponto de fragilidade é o mix: acerto observado 44,8% no 1:1 e 35,8% no alvo2 (ver seção 7).

### Gaps
- Não medi distribuição de overshoot nem o atraso real da cotação do ciclo; não havia dados de produção acessíveis (restrição).
- Não há medida de tempo médio de permanência nas posições.

---

## 4. Dimensionamento, exposição, concentração, nº de posições

### Takeaway
O sizing é risco fixo por trade (default 1% do capital) limitado por alocação de 5% do CAIXA por entrada (default), com teto de 3 operações/dia. Com capital default de R$ 10.000, o teto de alocação (R$ 500) e o risco de 1% (R$ 100) ficam abaixo de 1 lote de 100 ações para a maioria das ações da B3 acima de ~R$ 5, de modo que a entrada automática só dispara para papéis baratos — viés de seleção para ações de baixo preço. Não há limite de nº de posições simultâneas.

### Cited Findings
- `sizing_por_risco`: `qtd = floor(capital×pct/100 / (entrada−stop) / 100)×100`; `pct` default 1,0, máx 5,0; se `caixa` e `alloc_pct` informados, aplica `qtd_aloc = floor(caixa×alloc%/entrada/100)×100` e usa o menor; abaixo de 100 → sem compra — `setups.py:860-886`. Defaults: `initialBudget` R$ 10.000, `risco.pctPorTrade` 1.0, `capital None` — `server/app/defaults.py:245,283`.
- Entrada automática chama o sizing com `alloc_pct=par["allocPct"]` (default 5, faixa 1–20) sobre o `cash` atual — `agent.py:904-920,1006`. Se `qty < 100`, só avisa e não compra — `agent.py:917-920`.
- Tetos: `maxOpsDia` default 3 (ordens/dia, compras E vendas) — `agent.py:995,1443`; `maxValorOp` default 0 (sem teto) — `agent.py:996`.
- Sem limite de nº de posições abertas nem de concentração por setor no `_avaliar_entradas`: o candidato exclui só tickers já em carteira (`agent.py:839-840`). Existe `finance.concentracaoMaxima` (`web/src/finance.js:178`) mas é só aviso de UI (comentário: "quem decide o corte é a UI").
- Teto de ops/dia conta também as VENDAS por stop/alvo: se 3 operações já foram feitas, um stop é registrado "sem execução" — `agent.py:1443-1446`. (Risco: proteção bloqueada pelo teto diário.)

### Inferences
- Cálculo meu (R$10k, 5% caixa, 1% risco): para 100 ações, preço máximo = R$ 500/100 = R$ 5,00 por ação no teto de alocação; com allocPct=20 (máx), R$ 20,00. Para stop de 3% do preço, risco/lote = 3% × preço × 100 ≤ R$100 → preço ≤ R$ 33; os dois limites juntos restringem a entrada automática a ações de baixo valor nominal se o capital for baixo. O usuário real com capital maior (ex.: R$ 100k) é menos afetado.
- Sem cap de nº de posições e com 5% do CAIXA (não do patrimônio) por entrada, a exposição agregada pode crescer até limite do caixa/dia (3 ordens×5%=15%/dia no default); o risco de carteira correlacionado (muitas ações brasileiras com beta ao Ibov) não é limitado.
- Como em ADR-016 Adendo 5: sizing melhor "reduz a velocidade da perda e o drawdown, não a inverte".

### Gaps
- Não rodei simulação de carteira; não sei qual o capital típico real dos usuários.

---

## 5. Reentrada, cooldown, overtrading, kill-switch

### Takeaway
Não há cooldown nem bloqueio pós-stop: um ticker vendido por stop pode ser recomprado no ciclo seguinte se o gatilho continuar COMPRAR; o único freio de frequência é `maxOpsDia`=3 e o gate de elegibilidade do setup (histórico). O kill-switch é global e para toda execução, mas não age sobre posições.

### Cited Findings
- `_avaliar_entradas` usa a lista `positions` carregada no topo do ciclo: "reentrar no ticker que talvez tenha acabado de ser vendido NESTE ciclo não faz sentido" — `agent.py:819-823`; nos ciclos SEGUINTES não há proibição (candidatos = watchlist − posições abertas, `agent.py:838-842`). Sem `cooldown` em `agent.py` (grep).
- Gate de entrada: só estado `gatilho` + decisão diária `COMPRAR`, setup não vazio, e `elegivel is True` na janela anual anterior do `signal_ledger` — `agent.py:861-875`; `elegivel = exp_r > 0` com `n ≥ MIN_N_JANELA (40)` — `signal_ledger.py:35,188`.
- O R do ledger é medido com a mecânica de plano fixo (replay sobre candles — ADR-016), não com a gestão do Operador; custo 0. ADR-017 Adendo 2 (c): 5 setups elegíveis no bootstrap de 2026-08-21 (123 de fundo, IFR2, PFR, 9.1, 9.3) — `docs/adr/017-...md:192-235`.
- ADR-016 Adendo 7: filtrar por "positivos na janela anterior" dá +0,005R (t=+0,67), "indistinguível de zero. E empate antes de custos é prejuízo depois deles"; teto com previsão perfeita +0,062R; custa 84% dos sinais — `docs/adr/016-...md:943-1018`.
- Kill-switch: `kill_switch_on()` memória → DB → env `B3_AGENT_KILL` — `agent.py:263-294`; admin liga via `set_kill_switch` — `agent.py:244-260`; o laço só roda ciclos com `not kill_switch_on() and in_market_hours()` (referência em `pregao.py:139`). Alerta ativo quando ligado: `_alertar_kill_switch` — `agent.py:333`. Não fecha posições; apenas deixa de avaliar stop/alvo/trailing → posições ficam SEM proteção enquanto ligado (ver comentário do incidente "2,5 dias de execução automática parada", `agent.py` perto de 1778-1783).
- A trava Estudo/Operador: `mode="executar"` só com `appMode == "operador"` — `agent.py:972-981`.

### Inferences
- Efeito de seleção (winner's curse): com 17 pares setup×lado, nenhum com expectância significativa (todos t < 2,4 deflacionado), `elegivel` baseado em sinal da expectância de UMA janela anual flutua com ruído. O gate escolhe setups que foram "sorte" no ano passado; o ADR-016 Adendo 7 mostra que a persistência do ranking vem sobretudo dos perdedores consistentes, não dos vencedores (o que o gate retém como "positivo" ≈ zero).
- Overtrading: mitigado pelo gate e `maxOpsDia`=3, mas cada round-trip real custaria ~0,2% (ADR-016) se custos existissem — hoje não são cobrados (otimismo).
- Risco de proteção bloqueada: se o teto diário (3) é consumido por compras automáticas da manhã, um stop à tarde "ficou registrado, sem execução" (`agent.py:1443-1446`) e a perda aumenta; a perda real só é congelada no ciclo seguinte do dia seguinte (próximo dia de teto resetado). Isso é um furo de risco: o teto de ops deveria excluir saídas de proteção.

### Gaps
- Não verifiquei `pending_orders.py` (ordens pendentes) nem se compra manual passa pelo mesmo teto. Não li o trecho do laço que checa o kill-switch (somente a referência em `pregao.py:139`).

---

## 6. Medição de desempenho (benchmark, drawdown) — há viés?

### Takeaway
Não encontrei bug que faça o resultado parecer pior ou melhor de forma indevida: patrimônio = caixa + reservado + posições a mercado + opções; drawdown calculado sobre a mesma curva exibida; benchmark usa fechamento do índice alinhado às datas da curva, sem extrapolar. Dois pontos de atenção: benchmark é índice de preço (sem dividendos) e a carteira não deduz custos (ficam zero).

### Cited Findings
- `portfolioMetrics`: `patr = c + r + posVal + opcoesVal`; posição marcada por `markPrice(quote, position)` (cai no PM sem cotação — piso estável) — `web/src/finance.js:74-80,130-176`.
- `equityCurve` devolve curva + retorno acumulado + drawdown sobre a MESMA série, janelada por `inicio` — `finance.js:24,286-336`.
- `benchmarkSerie`: usa último fechamento real em ou antes da data, nunca valor futuro/inventado, `null` se sem cobertura — `finance.js:358-411`.
- Resultado realizado vem do motor (`pnl` retornado por `store.sell`, `store.py:1032`) e o ciclo reusa esse valor — `agent.py:1451-1459`.
- Servidor tem versão análoga para outcomes de análises: `analysis_outcomes.py:294-365` (curva de R acumulado e drawdown máximo).

### Inferences
- Ausência de viés de mensuração visível; o negativo do usuário vem do motor, não da medida. Mas "resultado" sem custos ≠ resultado real: números exibidos são otimistas.
- Benchmark Ibovespa em preço (candles do provedor) ignora dividendos (≈ 5–6% a.a. de yield é hipótese não verificada), subestimando o benchmark (favorece o app) — marginal.

### Gaps
- Não li `equityCurve` completa (linhas 286-336) nem o algoritmo exato do drawdown; não procurei diferença entre `deviceStore` e `serverStore` no cálculo (a paridade é garantida por teste `web/tests/test_api_parity.mjs`, segundo o CLAUDE.md).

---

## 7. Break-even de taxa de acerto e hipóteses ranqueadas

### Takeaway
Break-even de taxa de acerto: `p* = (1 + c) / (1 + RR)` com c = custo em R. Sem custos: RR 1,5 → 40,0%; RR 2,0 → 33,3%; RR 1,0 → 50,0%. O medido (ADR-016) para o plano que o motor produzia: acerto 44,8% em RR 1:1 (precisaria de 50%) e 35,8% em alvo2 (RR médio ≈ 1,5, precisaria de ~40%) → −0,104R / −0,094R por operação. A mecânica de execução em si (stop/alvo/sizing) não tem bug evidente; a causa dominante é a ausência de edge na entrada somada a uma gestão de saída que reduz o acerto.

### Cited Findings
- ADR-016 tabela global: `alvo1` n=32.095, −0,104R (IC95 [−0,114; −0,094]), acerto 44,8%, PF 0,80; `alvo2` −0,094R, acerto 35,8%, PF 0,84 — `docs/adr/016-...md:77-81`. Controle nulo (placebo, dia sorteado, mesma geometria): −0,016R, acerto 49,1%; diferença −0,088R, t=−12,4 — `...md:90-96`. Período maior (2011–2026, 125.938 sinais): −0,105R — `...md:581-600`.
- Operador real (trailing + alvo dinâmico) −0,167R; acerto 25,3%; ganho médio +1,96R; perda média −0,89R — `...md:788-795`.
- Adendo 7: seleção walk-forward → +0,005R, t=+0,67 (≈0).

### Inferences — cálculo de break-even (meu)
Fórmula: E = p·RR − (1−p)·1 − c ⇒ p* = (1+c)/(1+RR).
| RR | c=0 | c=0,05R | c=0,10R |
|---|---|---|---|
| 1,0 | 50,0% | 52,5% | 55,0% |
| 1,5 | 40,0% | 42,0% | 44,0% |
| 2,0 | 33,3% | 35,0% | 36,7% |
| 3,0 | 25,0% | 26,3% | 27,5% |
Conferência com o trailing: acerto 25,3% com payoff 1,99/0,89 = 2,24:1 → p* = 0,89/(1,99+0,89) = 30,9% (aprox., ignorando custos); como o acerto real é 25,3%, E ≈ 0,253×1,99 − 0,747×0,89 = −0,162R, igual ao do ADR.

Hipóteses ranqueadas para os retornos negativos (do que cabe ao escopo execução/saída/risco):
1. (Evidência forte, ADR-016) Expectância bruta da entrada negativa (−0,104R, pior que placebo em −0,088R) — domina tudo; a mecânica de saída só redistribui.
2. (Evidência forte, ADR-016 Adendo 5) Gestão de saída do Operador (trailing 2×ATR, alvo dinâmico) reduz o acerto de 44% para 25% e piora a expectância em −0,05R; a gestão padrão D-14 (breakeven 1R + trailing 2×ATR, ON por padrão) segue a mesma família e NÃO foi backtestada. Código: `agent.py:525-564,1352-1400`.
3. (Certo no código, magnitude estimada) Custos nulos: o simulador é otimista; com 0,2% round-trip a expectância cai ≈ 0,05R adicionais; ao entrar custos o gap piora, não melhora. `store.py:974,1032`.
4. (Código + hipótese) Fill ao preço do ciclo (5–15 min), não no nível do stop; overshoot adverso por stop ≈ 0,05–0,15R (hipótese, depende do ATR/volatilidade intradiária). `agent.py:1458`, cadência `agent.py:33,997`.
5. (Inferência) Gate de elegibilidade usa R do ledger com mecânica de plano fixo e custo zero, janela anual anterior com n mínimo de 40: ruído/winner's curse em 17 pares sem edge significativo; o Operador executa outra mecânica (trailing) que é pior em todos os 17 pares. `signal_ledger.py:188`, `agent.py:873`.
6. (Código, impacto de seleção) Sizing: com capital R$10k e allocPct 5%, só entram papéis baratos; compra manual/pendente nunca fica abaixo de 100 e arredonda para cima, excedendo 1% de risco. `setups.py:860-886`, `store.py:924`.
7. (Código, risco de cauda) Teto `maxOpsDia`=3 conta vendas de proteção; sem cooldown pós-stop; sem limite de nº de posições/concentração no agente. `agent.py:1443-1446,838-842`.
8. (Código) Geometria nova (Fase 50: stop até 3×ATR, alvo na resistência ou 2R) aumenta tempo de exposição e variância; expectância da nova geometria nunca medida. `setups.py:637-641`.
9. Medição: sem bug visível; benchmark em preço (sem dividendos) levemente desfavorável ao benchmark; custos ausentes inflam o resultado exibido. `finance.js:130-176,358-411`.

### Gaps
- Sem acesso a dados de produção, não há prova do resultado realizado do Operador real pós-Fase 50.
- Não executei `scripts/backtest_operador.py` para confirmar com a geometria atual; recomendar como verificação.
- Overshoot, ATR típico e atraso de cotação são hipóteses sem fonte externa.
