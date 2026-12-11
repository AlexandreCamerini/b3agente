# Mecânica de entrada e geração de sinais do Boris+ (lado ENTRADA)

Raiz do repo: `/Users/acamerini/dev/borisv2/.claude/worktrees/handoff-borisv2-fase51-335872`. Todos os caminhos abaixo são relativos a ela. Fontes são o código e os ADRs do próprio repo (sem fontes web). Não rodei backtest nem leio banco de produção; os números de expectância são os medidos nos ADR-015/016/017 do projeto. O que não pude confirmar está em Gaps.

## 1. Quais setups existem e quais são as regras exatas de entrada?

### Takeaway
O motor roda 13 famílias (17 pares setup×lado) em barra DIÁRIA sobre janela de 252 candles. Todas são price action de curtíssimo prazo, com critérios derivados da mesma série de preço (colineares). O gatilho é quase sempre "máxima/mínima do candle de ontem" (buy-stop sobre a máxima do dia anterior). Nenhum setup usa fluxo, fundamento ou força relativa como critério de entrada.

### Cited Findings
Todos em `server/app/setups.py`, salvo indicação.

- Janela e timeframe: diário, 252 barras (`candles.resolve_keep("1y")`, `scanner.py:272-273`), conforme ADR-016 "Como foi medido".
- Pullback à média (alta/baixa), `setups.py:116-131`: SMA20>SMA50 (obrigatório), preço a ±2% da SMA20, RSI14 entre 40–60.
- Rompimento com volume, `setups.py:134-150`: fechamento acima da máxima de TODA a janela de 252 candles (≈ máxima de 52 semanas), volume ≥1,5× a média de 20 e fechamento no terço superior. Só o rompimento é obrigatório; volume e fechamento firme são opcionais.
- Reversão de sobrevenda/sobrecompra, `setups.py:153-168`: RSI14 ≤30 ou ≥70 (obrigatório), candle de força, estocástico cruzando.
- Compressão (Bollinger), `setups.py:171-185`: sem direção, vira "AGUARDAR".
- Setup 9.1, `setups.py:228-247`: MME9 virou no último candle (obrigatório). Gatilho = máxima do candle; invalidação = mínima.
- Setup 9.2, `setups.py:250-266`: MME9 subindo mais candle de correção. **Aposentado** (ADR-017).
- Setup 9.3, `setups.py:269-288`: MME9 a favor, correção, retomada.
- IFR2 (Connors), `setups.py:291-307`: RSI(2) ≤25 e fechamento > SMA200 (ambos obrigatórios). Alvo = máxima dos 2 candles anteriores. Único setup com expectância positiva medida.
- PFR, `setups.py:310-333`: mínima mais baixa que as 2 anteriores mais fechamento acima do anterior.
- 123 de fundo/topo, `setups.py:336-388`: pivôs com asa de 1 candle nos últimos 12 candles. Gatilho = ponto 2.
- Ponto Contínuo, `setups.py:391-411`: ADX≥25, DI dominante e toque na EMA21. **Aposentado.**
- Inside Bar, `setups.py:414-439`: candle contido mais tendência SMA20/SMA50.
- Máx/Mín Larry Williams 9.4, `setups.py:442-467`: tendência SMA20/50 mais correção.
- Confluência = % ponderado de critérios atendidos (`setups.py:70-73`). Setup "vale" com confluência ≥50 (`MIN_CONFLUENCIA`, linha 485) e todos os critérios obrigatórios presentes (`_vale`, `setups.py:562-567`).
- Aposentados por faixa catastrófica (ExpR ≤ −0,15R): Ponto Contínuo (alta/baixa), 9.2 (alta/baixa), Inside Bar (baixa), 9.4 LW (baixa) (`setups.py:494-499`). Continuam na lista, mas não definem veredito nem plano.
- Escolha do "melhor" setup: `sorted(..., key=-confluencia)` (`setups.py:569`). Como ~93% dos sinais têm confluência 100% (ADR-016 §3), o desempate cai na ORDEM DE CÓDIGO da lista `todos` (`setups.py:547-552`). A ordem é pullback → rompimento → reversão → compressão → 9.1 → 9.2 → …, sem relação com qualidade medida. O sort do Python é estável, então vale a ordem de inserção.
- Plano: `plano_do_resultado` (`setups.py:1014-1038`) segue o lado do melhor direcional. Só o lado ALTA gera plano executável pelo motor de marcos (`marcos_do_plano`, `setups.py:745-764`; `MOTIVO_SO_COMPRA`, linha 650). Setup de baixa gera "VENDER", que a entrada automática ignora (`agent.py:863-864`).
- Marcos (Fase 50): stop = invalidação − 0,1×ATR; mínimo 0,5×ATR (senão 1×ATR); recusa se >3×ATR (`setups.py:637-701`). Alvo = primeira resistência acima da entrada (pivôs de `technical_models._pivots`) se R:R≥1,5, senão recusa; sem resistência, 2R (`setups.py:704-728`). R:R mínimo 1,5 (`skill_ref.RR_MIN`).
- Regra anti-perseguição: se o fechamento passou do gatilho em mais de 0,5× o risco, não entra (`ZONA_PERSEGUICAO=0.5`, `setups.py:627`, `751-761`).

### Inferences
- O rompimento de 252 candles é raro e genuinamente de 52 semanas, mas vale só 1 de 3 critérios obrigatórios. O volume 1,5× é opcional, então pode disparar sem confirmação de volume.
- Em lente de analista B3: pullback com RSI 40–60 e SMA20>SMA50 é aceitável como conceito, mas o filtro de tendência é curto demais (SMA20/50 cruzam muito em lateralização). Só IFR2 e o rompimento usam filtro de longo prazo (SMA200 / máxima de 252 barras).
- Stop = mínima de ontem − 0,1×ATR em setups tipo 9.x é um stop de 1 candle, ou seja, da ordem de 1×ATR. Em B3, com gaps e ruído intradiário, isso é estreito e é stopado com frequência (ver acerto de 44,8% em ADR-016).
- Alvo = primeira resistência próxima mais R:R ≥1,5 faz o motor escolher alvos curtos e stops curtos. Isso aumenta a frequência de operações e é sensível a custo e slippage, que não estão no backtest.

### Gaps
- Não li `technical_models._pivots` (como suportes/resistências são definidos). Isso afeta a qualidade do alvo.
- Não validei `qa/SETUPS.md` (fonte da referência de cada setup).

## 2. Como o universo/radar é filtrado? Existe filtro de regime de mercado (Ibovespa)?

### Takeaway
Não há filtro de liquidez nem filtro de regime de mercado (Ibovespa) em nenhum ponto do caminho de entrada. O regime é calculado POR ATIVO (SMA200 + ADX) e só serve para ORDENAR o Radar, nunca para bloquear compra. A compra automática ocorre mesmo com o Ibovespa em tendência de baixa.

### Cited Findings
- Universo: lista fixa de 74 tickers (`server/app/scanner.py:52-63`), sem filtro por volume financeiro, spread ou preço mínimo. Inclui nomes de baixa qualidade em 2026 (MGLU3, CVC e afins, COGN3, YDUQ3, MRVE3, NTCO3, etc.).
- Candidatos da entrada automática: apenas a watchlist do usuário menos posições abertas (`agent.py:838-841`).
- Busca por "ibov/BVSP/BOVA11" no backend: usado só em `benchmark.py` (comparação de desempenho) e `dia_na_bolsa.py` (cards informativos). Nenhum em `setups.py`, `regime.py`, `timing.py`, `agent.py:_avaliar_entradas`, `scanner.py`.
- `regime.classificar` (`regime.py:80-144`): direção = close vs. SMA200 do próprio ativo. Força: ADX≥25 tendência, <20 lateral, 20–25 "transição" tratada como lateral. É por ativo, não do mercado.
- `regime.ranquear` (`regime.py:256-324`): ordena por (tier de regime, momentum relativo percentil, elegibilidade, gatilho alinhado, confluência). Isso é só ordem de exibição. A entrada automática não consulta regime nem `radarScore`: lê `timing.montar` e `hist[nome_setup].elegivel` (`agent.py:861-875`).
- ADR-016 Adendo 6 testou gate de regime como porta (descartar sinal desalinhado): melhor recorte "reversão em lateral" = −0,051R; "continuação alinhada à tendência" = −0,128R, pior que a base de −0,105R. Gate de volatilidade foi nulo.
- ADR-016 Adendo 3 (15 anos, 125.938 sinais): comprado em anos de mercado adverso = −0,186R contra −0,041R em anos favoráveis. Ou seja, um filtro de regime do Ibovespa teria valor, mas isso não foi testado como filtro de entrada. Foi medido por ano rotulado ex-post pelo retorno do BOVA11, não como regra causal.

### Inferences
- A ausência de filtro de índice é relevante: o lado comprado perde 4,5× mais em anos adversos (−0,186R vs −0,041R). Um filtro "Ibovespa > SMA200 (ou ADX/regime)" para long-only é a melhoria barata mais evidente, mas precisa de teste causal (point-in-time), não só rotulagem por ano.
- A hipótese ADR-009 (regime como eixo de seleção) foi refutada pela medição do próprio projeto. O código ainda ordena o Radar por ela (`regime.py:316-323`), mas isso não afeta quem opera na entrada automática, só a UX.

### Gaps
- Não examinei se o app carrega filtros de liquidez na UI (`web/src/App.jsx`).
- Não verifiquei o `normalize_ticker`/lista de universo customizável (`B3_UNIVERSE`) além de `scanner.py:123-135`.

## 3. A temporização da entrada é sólida? (barras diárias do dia anterior, 15m fechadas, gaps, barra incompleta, lookahead)

### Takeaway
Fluxo: o plano diário sai às 08:45 BRT com candle de ontem; durante o pregão a entrada ocorre quando o fechamento da última barra de 15 min FECHADA (feed com ~15 min de atraso) cruza o gatilho e está a ≤0,5R dele. Não há lookahead no replay, mas há três divergências entre o que foi backtestado e o que o Operador faz de fato (entrada acima do gatilho, preço defasado, e possível candle diário parcial/sintético no insumo).

### Cited Findings
- Radar diário roda 1× por dia útil às 08:45 BRT, antes do pregão (`radar_daily.py:2-3`, `should_run` linhas 68-77). O plano fica armazenado até o fim do dia.
- Gatilho intraday: `timing.avaliar` (`timing.py:62-136`): estados `armado` (fechamento 15m < entrada), `gatilho` (≥ entrada e excedente ≤0,5×risco) e `esticado` (excedente >0,5R, não entra). A condição olha só preço×nível; nenhum critério de volume/ADX/momentum intradiário (`timing.py:7-16`, justificativa ADR-002 Decisão 4).
- Atraso do feed 15m: ~15 min medido (ADR-001 Decisão 2; ressalva em `timing.py:43-48`). A ordem executa a `fechamento15m` (`agent.py:875`, `933`), ou seja, o preço de uma barra que fechou há até 15 min mais o intervalo do laço do agente.
- Descarte de barra em formação no intraday existe (`technical_snapshot.py:99-119`) e há checagem de que a barra seja do dia (`timing.py:100-110`). Sem lookahead nesse ponto.
- Revalidação na execução: `setups.revalidar_na_execucao` (`setups.py:843-857`) recheca geometria, perseguição e R:R ≥1,5 no preço executado. Se o fechamento 15m já está acima do gatilho, o R:R cai e muita entrada é recusada por "R:R baixo" (`agent.py:890-903`).
- Divergência backtest × live (1): ADR-016 mede "entrada ancorada no gatilho (`plano["entrada"]`)" (ADR-016, "Metodologia"). O Operador entra em `fechamento15m`, que é ≥ gatilho (até +0,5R). Stop e alvo permanecem nos níveis originais, logo o R:R efetivo é pior que o medido e a entrada paga o movimento já feito (comprando "esticado" até 0,5R).
- Divergência (2): entrada tipo "a mercado" no plano diário usa `close` do dia (`setups.py:759-763`); no replay, a barreira é aberta na 1ª barra "sem exigir toque" (ADR-016). É conservador para o replay, mas não equivale à execução live.
- Candle diário sintético/parcial: `candle_cache.atualiza_vela_do_dia` (`candle_cache.py:298-349`) dobra qualquer spot brapi na vela de HOJE; se a série termina antes de hoje, ANEXA um candle plano `open=high=low=close=p` e `volume=0` (linhas 339-342). Chamado de `candle_provider.py:508` e `:654` a cada cotação buscada. Esses candles entram na série diária consumida pelo `scanner`/`technical_snapshot` (o snapshot diário NÃO descarta a última barra: `technical_snapshot.py:117-119` descreve que no diário a vela "em formação" fica de propósito).
- Efeito possível no scan das 08:45: se algum spot foi buscado antes dessa varredura no mesmo dia, o último candle é plano (high=low=close, volume 0). Isso zera `pos_in_candle` (range 0), `vol_ratio`, e faz gatilho == invalidação (descartado por `setups.py:921`), ou desloca EMA9/RSI/pivôs. Para scans manuais/N2/N3 durante o pregão, o candle do dia é parcial, enquanto o replay de backtest usa só barras completas. Isso é viés de "barra incompleta" no live que o backtest não captura. É risco inferido do código; não executei a reprodução.
- Gaps de abertura: o plano é do dia anterior; se o ativo abre com gap acima do gatilho + 0,5R, o estado é `esticado` e não entra. Se o gap é de baixa, nada dispara. Não há tratamento específico do leilão de abertura (10:00) nem do horário em que a 1ª barra de 15 min fecha.

### Inferences
- Comprar o fechamento de uma barra de 15 min com atraso, quando o preço já cruzou o gatilho, é equivalente a comprar um rompimento já confirmado e atrasado. Em B3 isso significa pagar slippage e o risco de falso rompimento sem a confirmação de volume que o plano diário exigia.
- O risco "esticado" está parcialmente mitigado pelo corte de 0,5R, mas 0,5R acima da entrada piora o R:R (por exemplo: de 2,0 para ≈1,0), e a revalidação só recusa se cair abaixo de 1,5. Entradas que passam ficam com R:R 1,5–2.

### Gaps
- Não confirmei se `candle_cache.load` sobrescreve o candle sintético do dia antes do scan (o comentário de "fresco vence" sugere que sim em fetch real, mas não vi o ponto de merge em tempo de execução). Precisa de teste: capturar a série passada a `technical_snapshot.build` às 08:45 em produção.
- Não medi a latência real do ciclo do agente (`intervalMin` default 15, `agent.py:997`).

## 4. Há viés só-comprado ou entrada contra a tendência de prazo maior?

### Takeaway
O Operador é estruturalmente só-comprado (marcos só para lado ALTA; ordens VENDER ignoradas), mas a seleção do "melhor" setup considera os dois lados. Só IFR2 exige tendência de longo prazo (SMA200); os demais usam SMA20/SMA50 ou nada, e vários setups de reversão são, por definição, contra a tendência de curto prazo.

### Cited Findings
- Só compra: `marcos_do_plano` recusa lado ≠ alta (`setups.py:748-749`); entrada automática exige `decisaoDiaria == "COMPRAR"` (`agent.py:863`).
- Melhor setup pode ser de baixa: `plano_do_resultado` segue o lado do primeiro direcional (`setups.py:1035-1038`). Se o primeiro empatado em 100% for "baixa", o plano é VENDER e o ativo é descartado mesmo que exista um setup de alta de igual confluência na lista (efeito do desempate por ordem de código e da regra de "lado dominante" do ADR-017/qa-39). Não encontrei medição de quão frequente isso é (o comentário em `setups.py:1033-1034` cita ~14% de flips antes do fix, não a frequência atual).
- Filtro de tendência de prazo maior: apenas IFR2 (close > SMA200, `setups.py:296`) e `regime.classificar` (não usado na entrada). Reversão (RSI ≤30) e PFR (mínima mais baixa) só exigem a reversão, sem filtro de SMA200.
- Evidência externa citada no ADR-016: filtro de média (MMA50/200/EMA80) no IFR2 não melhorou o retorno por operação (QuantBrasil, LREN3, 2015–2020), só reduziu drawdown. Não fui à fonte primária.
- ADR-016 Adendo 2: "só comprado" perde de simplesmente segurar o papel por 1,49 p.p./operação (t=−32,6), e ADR-016 Adendo 3 confirma em 15 anos.

### Inferences
- Do ponto de vista de analista B3, comprar reversão de sobrevenda (RSI2 ≤25, 9.x, PFR) em ação que não está acima da SMA200 é "pegar faca caindo"; só o IFR2 tem essa proteção, e justamente é o único com expectância positiva (+0,072R, t=+3,99, 15 anos). Isso é coerente mas não prova causalidade.
- Falta qualquer critério de força relativa/momentum cross-sectional na ENTRADA. Momentum relativo só ordena o Radar (`regime.py:151-190`), e o ADR-016 Adendo 4 o mediu como direção correta mas não significativo (t=+0,6 a +1,1).

### Gaps
- Frequência atual de "plano segue lado de baixa e descarta o ativo" não medida.

## 5. Existe validação/backtest dos setups? As estatísticas vêm de resultados reais ou são fixas?

### Takeaway
Sim: há harness de replay determinístico (`scripts/backtest_*.py`, promovido a `signal_replay`) e um ledger em banco (`signal_ledger`) com expectância medida por setup. Os números não são hardcoded; saem do replay de 15 anos / 74 tickers. O resultado é que o motor tem expectância negativa e o gate do Operador seleciona os setups pela janela anual anterior. `kpi.py` NÃO é estatística de resultado: só normaliza JSON de LLM.

### Cited Findings
- `server/app/kpi.py:1-5,58-70`: parser/normalizador dos KPIs que a LLM devolve (direção, convicção, qualidade, recomendação). Nenhuma métrica de resultado.
- Ledger: `server/app/signal_ledger.py:48-249`. Agrega por setup (`agregar_cumulativo`) e por janela anual fechada (`agregar_janela`, linhas 169-213). `elegivel = expR > 0` com n ≥ 40 (`MIN_N_JANELA`, linhas 33-40 e 198-204). Amostra insuficiente vira `elegivel=None`.
- Gate de execução automática: `agent.py:848` e `:873-874`. Só executa se `hist[setup].elegivel is True`. Lista elegível citada no ADR-017 Adendo 2(c): 123 de fundo (alta), IFR2 (alta), PFR (alta), Setup 9.1 (alta), Setup 9.3 (alta) (foto de 2026-08-21; muda a cada janela).
- ADR-016 (resultados principais, 15 anos, 125.938 sinais, braço de saída fixa): expectância −0,105R/operação (t=−39,6), acerto 44,6%, profit factor 0,79. Placebo (dia sorteado, mesma geometria) em −0,016R, então o motor é 0,088R pior que o acaso (t=−12,4, amostra de 3 anos).
- Por setup (3 anos, alvo 1R): 9.3 alta +0,001R (t=+0,05), PFR alta +0,031R (t=+0,8), 9.1 alta −0,030R, 123 de fundo −0,082R, IFR2 −0,049R (n=696); com 15 anos IFR2 alta +0,072R (t=+3,99, n=2.934), único acima do limiar deflacionado.
- Confluência não discrimina: 93,1% dos sinais têm 100%; expectância por faixa 100% → −0,103R, 86% → −0,119R, 71% → −0,094R (ADR-016 §3).
- Modo Operador (trailing ATR 2× + alvo dinâmico): −0,167R, pior que o plano fixo do Modo Estudo (−0,115R); piora todos os 17 pares (ADR-016 Adendo 5).
- Seleção por desempenho anterior (Adendo 7): persistência Spearman +0,523, t=+7,52; seleção "só os positivos antes" leva a +0,005R (t=+0,67), ou seja, empate estatístico, antes de custos; custa 84% dos sinais. O próprio ADR registra que a mecânica do Operador piora esse resultado.
- Custos não modelados (corretagem, emolumentos, slippage); o ADR estima 0,2% round-trip, que levaria o setup comprado de −0,186% para −0,386%/operação (ADR-016 Adendo 2).
- Viés de sobrevivência no universo (lista de líquidas de hoje) favorece o motor, então o real tende a ser pior (ADR-016 "Limitações").

### Inferences
- O gate `elegivel` é binário (expR da janela anterior > 0 e n ≥ 40). Com 5 setups em torno de zero, a "elegibilidade" é em boa parte ruído que muda entre janelas. O Adendo 7 mostrou persistência no ranking, mas o resultado líquido da regra foi +0,005R (indistinguível de 0). Depois de custos, expectativa negativa.
- Dentro do gate, os 5 setups elegíveis incluem 9.1, 9.3, PFR e 123 de fundo, que têm expectância 3-anos entre −0,082R e +0,031R com t não significativo.
- Por construção, o gate atual aplicado ao Operador compõe: expectativa de entrada ≈0 (ou ligeiramente negativa) com a mecânica de saída que subtrai −0,05R adicionais (trailing/alvo dinâmico), mais custos.

### Gaps
- Não consultei o banco/ledger real de produção (nem `signal_ledger` nem trades reais do usuário). Os números acima são os do ADR, não do runtime atual.
- Não verifiquei se a mecânica de saída do Operador no código atual é a mesma medida no Adendo 5 (`agent.py:366-478` era a referência; não reli).

## 6. Hipóteses ranqueadas: como a lógica de entrada contribui para expectância negativa

### Takeaway
A entrada não tem vantagem estatística medida: a base é −0,105R (pior que o acaso), o filtro por elegibilidade só leva a ≈0 antes de custos, e o Operador entra mais tarde e mais caro do que o replay assume.

### Cited Findings (hipóteses, da mais para a menos forte)
1. **Os setups de price action diário não têm edge e selecionam momentos piores que o acaso.** Evidência: ADR-016 §1–2 (−0,105R; placebo −0,016R; t=−12,4 de diferença), consistente em 15 anos e nos dois regimes (Adendo 3). Evidência de código: 13 famílias derivadas do mesmo preço, colineares (`setups.py` inteiro; ADR-016 §"O que a evidência externa diz" ponto 1). Mecanismo: reversões e rompimentos de curto prazo disparam depois do movimento (ADR-016 §2 "Leitura").
2. **A confluência/ordenação não discrimina qualidade, e o desempate é arbitrário.** Evidência: 93,1% dos sinais a 100% (ADR-016 §3); sort estável por ordem de código (`setups.py:547-552,569`); `regime.ranquear` usa momentum por percentil como chave primária, sem edge medido (ADR-016 Adendo 4).
3. **Ausência de filtro de regime de mercado (Ibovespa) para um sistema só-comprado.** Evidência: nenhum uso de índice nas regras de entrada (grep), e comprado perde −0,186R em anos adversos contra −0,041R em favoráveis (ADR-016 Adendo 3). O filtro por ativo (`regime.py`) não bloqueia nada.
4. **Entrada atrasada e mais cara que o assumido no backtest.** Evidência: execução a `fechamento15m` ≥ gatilho, até +0,5R (`agent.py:875`; `timing.py:129-136`); backtest ancora no gatilho (ADR-016 §"Metodologia"). Mais feed com ~15 min de atraso (`timing.py:43-45`). Isso corrói o R:R efetivo sem estar no backtest.
5. **Stops curtos e alvos curtos com R:R mínimo 1,5 e custos zerados no modelo.** Evidência: stop = invalidação do candle −0,1×ATR (`setups.py:637,688-701`), alvo = 1ª resistência (`704-728`); acerto medido 44,6% com alvo 1R e 35,8% com alvo projetado (ADR-016 §1); custos não modelados e estimados em 0,2% round-trip (Adendo 2). Com acerto de 35–45%, R:R de 1,5–2 não compensa.
6. **Mecânica de saída do Operador piora o resultado de entrada.** Evidência: Adendo 5 (−0,167R vs −0,115R), trailing derruba o acerto para 25,3%.
7. **Gate de elegibilidade é frágil e é seleção em torno de zero.** Evidência: `signal_ledger.py:198-204` (expR>0, n≥40), Adendo 7 (+0,005R, t=+0,67). Alta rotatividade possível a cada janela anual; só 5 setups liberados em 2026-08-21.
8. **Possível contaminação do insumo diário por candle sintético/parcial.** Evidência: `candle_cache.py:339-342`, `candle_provider.py:508,654`, `technical_snapshot.py:99-119` (diário mantém a barra em formação). Não confirmado em produção; classificado como risco a verificar.
9. **Universo sem filtro de liquidez e sem tratamento de viés de sobrevivência.** Evidência: `scanner.py:52-63`; ADR-016 "Limitações" (o real tende a ser pior).

### Inferences
- Prioridade de melhoria por razão evidência/custo, na lente de analista B3: (a) filtro de regime do índice para long-only (testar causalmente); (b) trocar a regra "melhor = primeiro empatado" por ranqueamento com expectância medida; (c) ancorar o replay na execução real (`fechamento15m`) para medir o custo da entrada atrasada; (d) modelar custos (0,2% round-trip) e slippage no ledger antes de decidir elegibilidade (`expR` líquido); (e) elevar o piso de elegibilidade para `expR` líquido de custos > 0 com intervalo de confiança, não só expR > 0 com n ≥ 40; (f) investigar IFR2 com filtro de tendência como a única família com t>2,4.
- A saída gerenciada não cria edge: o próprio ADR-016 Adendo 5 conclui "gestão de risco não cria edge — ela limita estrago".

### Gaps
- Não rodei nenhum backtest novo; todos os números vêm dos ADRs do projeto. Não validei de forma independente o harness `scripts/backtest_sinal.py` nem `signal_replay`.
- Não encontrei P&L real de usuários/produção (trades do Operador) para confrontar o backtest com o live.
- `scan_deep.py` (análise por LLM do top-N) não participa da decisão de entrada automática; li apenas os nomes das funções.
- `timing_watch.py` é o vigia de push; só li o cabeçalho, não afeta a execução da entrada.
