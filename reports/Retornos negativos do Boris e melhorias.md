# Boris+ perde porque a entrada não tem edge, e nenhuma saída a salva

O Boris+ gera retorno negativo porque a entrada não tem vantagem estatística medida. Os setups diários de price action ficaram em **−0,104R por operação em 3 anos, 0,088R pior que um placebo de dia sorteado (t=−12,4)**, e em −0,105R em 15 anos (ADR-016).

A reconciliação dos backtests foi feita em 11/12/2026. Ela usou um harness único, 65 dos 74 tickers, fill realista (gap e "a mercado" na abertura) e custo de 0,2%. Nessas condições, **a configuração que roda por padrão no Operador perde −0,063 a −0,068R por operação em 15 anos (t ≈ −7) e −0,106R em 3 anos (t ≈ −6,3)**, nas 18.957 operações compradas.

**Nenhuma mecânica de saída testada fica positiva depois de custos.** A configuração padrão é a gestão D-14: breakeven a 1R e depois trailing de 2×ATR, com o alvo do motor fixo. Em 15 anos, ela fica cerca de 0,035R **abaixo** do mesmo plano sem gestão (−0,029R). Em 3 anos, as duas empatam.

Os números positivos que circularam antes eram artefatos. Os +0,03R do "Operador" e os +0,13R do trailing sem alvo vinham de dois vieses:
- um universo de 17 grandes ações sobreviventes;
- uma ordem de checagem com viés de antecipação nos harnesses do repo (o mesmo do ADR-016 Adendo 5) e da pesquisa.

O resultado real ainda deve ser pior que esses números. O backtest não modela a entrada em `fechamento15m` (até +0,5R acima do gatilho), o corte de cotação da brapi às 15:15 nem o `maxOpsDia` bloqueando stop. O simulador cobra **custo zero** (`store.py:974,1032`), embora o CLAUDE.md prometa custos "configuráveis e exibidos".

Como o app é educacional, um resultado legítimo de produto é mostrar ao usuário, com número, que "não operar" ou "buy-and-hold" venceu.

Premissas: a fonte primária é o código e os ADRs do worktree. Os backtests de pesquisa usaram 17 tickers líquidos; a reconciliação final usou 65 dos 74 (viés de sobrevivência residual) com candles diários do Yahoo. Nenhum dado de produção foi lido. O snapshot local do banco não tem uso real do Operador (`serverEnabled`/`entradaAuto` nulos e `signal_ledger` vazia), então **não existe P&L realizado de usuário para confrontar**.

## Resumo executivo

| Pergunta | Resposta curta | Confiança |
|---|---|---|
| Por que o retorno é negativo? | A entrada não tem edge (−0,104R em 3 anos, pior que o placebo em 0,088R, t=−12,4; −0,105R em 15 anos). Sobre ela pesam a saída que reduz o acerto, a execução mais cara que a testada e a ausência de custos no modelo. | Alta (ADR-016, reproduzido com o motor atual) |
| O Operador (só compra) ganha dinheiro? | Não. O default D-14 dá −0,063 a −0,068R em 15 anos e −0,106R em 3 anos, significativamente negativo (t ≈ −6 a −7), com 65 tickers, fill real e 0,2% de custo. Nenhuma saída testada fica positiva. | Alta (harness reconciliado) |
| Ganha do Ibovespa/BOVA11? | Não. Na bancada de 17 tickers, o pareado contra segurar o mesmo papel fica entre −0,2 e −0,9 p.p. por operação (t até −21). Ainda não foi reverificado nos 65 tickers. | Média-alta |
| É bug de medição? | Não. Patrimônio, drawdown e benchmark são coerentes (`finance.js:130-176,358-411`). O viés existente é otimista: custo zero e, possivelmente, benchmark sem dividendos (a verificar). | Média-alta |
| O que fazer primeiro? | A reconciliação está feita (seção própria). Agora: portar o harness para o repo com o braço `fechamento15m`, corrigir o viés de antecipação no `backtest_operador.py`, fechar A1 e M5 e decidir o que o produto mostra diante de um motor sem edge. | — |

## Diagnóstico causal ranqueado: a entrada sem edge domina tudo

A ordem abaixo pesa magnitude medida e solidez da evidência. Itens de código sem medição de efeito aparecem como hipótese.

| # | Causa | Evidência e magnitude | Onde está |
|---|---|---|---|
| 1 | **A entrada não tem vantagem estatística** | Em 3 anos, o braço de saída fixa dá −0,104R contra −0,016R do placebo (diferença de 0,088R, t=−12,4). Em 15 anos dá −0,105R (t=−39,6) com acerto de 44,6%; essa amostra não tem placebo. No motor atual, já sem os pares aposentados, o resultado é −0,029R em 15 anos e −0,041R em 3 anos, antes de custo. A confluência não discrimina: 93,1% dos sinais têm 100% de confluência. | ADR-016 §1–3 e Adendo 3; `setups.py:70-73,569`; replay em `scripts/backtest_sinal.py` |
| 2 | **Desempate arbitrário do "melhor setup"** | Com quase tudo em 100%, a escolha cai na ordem de inserção da lista (pullback → rompimento → reversão…). Essa ordem não tem relação com a expectância medida. Um setup de baixa empatado pode descartar o ativo para o Operador. | `setups.py:547-552,569,1035-1038` |
| 3 | **Saída: nenhuma mecânica salva; o default D-14 piora o plano** | No harness reconciliado (65 tickers, fill real, 0,2%), em 15 anos: D-14 de −0,063 a −0,068R contra −0,029R do mesmo plano sem gestão. O breakeven a 1R corta alvos. O "trailing destrói valor" do ADR-016 Adendo 5 era em boa parte viés de antecipação (nível do fechamento testado contra a mínima da mesma barra). | `agent.py:525-564,1352-1419`; `scripts/backtest_operador.py` (ordem de checagem) |
| 4 | **Custos não modelados** | 0,2% de ida e volta equivale a 0,057R em 15 anos e 0,069R em 3 anos, de 60% a 100% do edge bruto do Operador. Com custo e gap, a mecânica de alvo de 1R vai de +0,040R para −0,048R. O simulador cobra zero. | `store.py:974,1032`; CLAUDE.md:54 promete o contrário |
| 5 | **Execução mais cara que a testada** | A entrada sai em `fechamento15m`, até +0,5R acima do gatilho. A barra é atrasada (cerca de 15 min de feed mais o laço do agente). Stop e alvo ficam nos níveis originais, então o R:R efetivo piora. **Nenhum dos dois harnesses entra nesse preço**: o real é pior que ambos. A saída sai na cotação do ciclo, de 5 a 15 min, e não no nível do stop. | `agent.py:875,933,1333-1334,1458`; `timing.py:120,129-136` |
| 6 | **Gate de elegibilidade ≈ ruído** | A regra é `elegivel = expR > 0` com n ≥ 40 na janela anual anterior, medida com saída fixa e custo zero, enquanto o Operador executa outra mecânica. O walk-forward dá +0,005R (t=+0,67), um empate que vira prejuízo depois de custos. Na bancada própria (fill com gap e custo), o PFR (alta), elegível em agosto, rende −0,442R sob a mecânica do Operador (n=76, t=−3,34). | `signal_ledger.py:33-40,188-204`; `agent.py:873-874`; ADR-016 Adendo 7; ADR-017 |
| 7 | **Sem filtro de regime do índice para um sistema long-only** | Nenhuma regra de entrada consulta o Ibovespa. Em anos adversos, o comprado rende −0,186R contra −0,041R nos favoráveis. Esse corte é ex-post, por ano, e não regra causal. O filtro point-in-time "BOVA11 > MA200" quase não separou os resultados na bancada própria. | `regime.py:80-144` (é por ativo e só ordena o Radar); ADR-016 Adendo 3 e Adendo 6 |
| 8 | **Furos operacionais: proteção que não roda** | A1: a cota spot da brapi esgota por volta das 15:15 BRT e, depois disso, nenhum stop ou alvo de nenhum usuário é avaliado (`gravadas=0/15` todo dia útil). M5: o teto `maxOpsDia=3` conta as vendas de proteção, e o stop fica "registrado, sem execução". O kill-switch deixa as posições sem proteção. | `docs/AUDITORIA-disparo-ordens-2026-12-09.md`; `agent.py:1443-1446`, `agent.py:263-294` |
| 9 | **Viés de seleção pelo sizing** | Com R$ 10 mil, 5% do caixa e 1% de risco, só cabe 1 lote de 100 ações em papel de até cerca de R$ 5 (R$ 20 com `allocPct` 20). A entrada automática fica restrita a ações baratas. Compra manual arredonda para cima e pode passar de 1% de risco. Não há teto de posições simultâneas nem de concentração. | `setups.py:860-886`; `store.py:924`; `agent.py:838-842,904-920` |
| 10 | **Possível contaminação do candle diário** | `atualiza_vela_do_dia` pode anexar um candle plano (open=high=low=close, volume 0) e o snapshot diário mantém a barra em formação. Isso desloca EMA9, RSI e pivôs no live, mas não no replay. **Hipótese não reproduzida.** | `candle_cache.py:298-349`; `candle_provider.py:508,654`; `technical_snapshot.py:117-119` |

A aritmética de break-even mostra por que o sistema fica no fio. O acerto necessário é p* = (1 + c) / (1 + RR). Com R:R 1,5 e custo de 0,05R, o break-even é **42%**. O plano medido acerta 35,8% com alvo projetado e 44,8% com alvo de 1R. Este último precisaria de 52,5% depois de custo. O payoff do Operador parece profissional (ganho de 1,43 a 1,57R contra perda de 0,87 a 0,89R), mas o acerto de 31% a 36% não paga o break-even de cerca de 37%. A conta é aritmética sobre parâmetros do código e números medidos.

## Reconciliação dos backtests e medição do default (11/12/2026)

**Método.** O harness único foi rodado no scratch, sem alterar o repositório. A cópia está em `research_notes/.../reconciliacao_unificado.py`.
- **Sinais:** os do `scripts/backtest_sinal.py` (motor atual, geometria da Fase 50), só do lado comprado, com janela de 60 barras igual para todos os braços.
- **Chaves explícitas:** fill de entrada (gatilho ou real), fill de saída (nível ou real), momento do trailing e custo.
- **Universo:** 65 dos 74 tickers do `DEFAULT_UNIVERSE`. ELET3, ELET6, NTCO3, MRFG3, CPLE6, JBSS3, BRFS3, EMBR3 e CRFB3 já não têm histórico no Yahoo, o que mantém um viés de sobrevivência.
- **Período:** 15 anos.

**Por que as duas bancadas divergiam.**

1. **Fill (cerca de −0,06R por operação).** O repo entra no gatilho. A pesquisa paga a abertura em plano "a mercado", em gap acima do gatilho e em gap abaixo do stop. Com fill real, o stop inicial custa em média −1,115R, não −1,0R. No harness único, com 17 tickers, a configuração do repo reproduz +0,030R, e a da pesquisa dá −0,027R (contra −0,044R relatado; o resíduo é recorte de amostra).
2. **Viés de antecipação no trailing (até cerca de 0,09R contra o trailing).** Os dois harnesses, e o `scripts/backtest_operador.py` que sustenta o ADR-016 Adendo 5, recalculam o trailing com o **fechamento** da barra e o testam contra a **mínima da mesma barra**. Isso é impossível, porque a mínima ocorre antes do fechamento. A conclusão de que "o trailing destrói valor" vinha em boa parte disso. A correção tem duas variantes:
   - nível válido só a partir da barra seguinte;
   - base na máxima da barra, a variante conservadora e mais próxima de um agente intraday que sobe o stop a cada ciclo.
3. **Universo (cerca de −0,12R).** Com a mesma configuração realista, o D-14 dá +0,048R nos 17 tickers e −0,068R nos 65.

**Resultado realista** (fill real, custo de 0,2%; intervalo entre as duas variantes de trailing sem antecipação; expR por operação, com t):

| Braço | 15 anos (n=18.957) | 3 anos (desde dez/2022, n=5.554) |
|---|---|---|
| **D-14, default real** (alvo do motor + breakeven a 1R sobre o PM executado + trailing de 2×ATR) | **−0,063 a −0,068 (t −6,5 a −7,2)** | **−0,106 a −0,107 (t ≈ −6,3)** |
| F2, alvo do motor sem gestão | −0,029 (t −2,7) | −0,112 (t −5,9) |
| C, trailing + alvo dinâmico (o "Operador" dos ADRs, opt-in) | −0,056 a −0,092 | −0,090 a −0,122 |
| B, trailing de 2×ATR sem alvo | −0,048 a −0,085 | −0,122 a −0,132 |
| A10, alvo de 1R em 10 barras (medida do Estudo) | −0,099 (t −11,9) | −0,115 (t −8,2) |

**Leitura.**
- **Entrada.** Nenhuma saída torna o motor positivo. O problema é a entrada.
- **Gestão D-14.** Em 15 anos, ela custa cerca de 0,035R por operação em relação ao plano que gerencia. O breakeven troca alvos que seriam atingidos por saídas no PM a −0,11/−0,12R (de 1.805 a 2.657 casos). Em 3 anos não faz diferença. O contraste pareado D-14 − F2 não foi testado formalmente.
- **Comparação com buy-and-hold.** O pareado contra segurar o mesmo papel (de −0,2 a −0,9 p.p. por operação) e a carteira (Operador −41% contra Ibovespa +174%) vêm da bancada de 17 tickers. **Não foram reverificados nos 65.** A direção é plausível, porque o universo maior é pior, mas falta o número.
- **Gate de elegibilidade.** O `signal_replay.avaliar` ancora a entrada no gatilho. O expR que decide `elegivel` fica cerca de 0,06R acima do realista e sem custo. O gate é otimista por construção.
- **Lado vendido.** Destrói valor em todos os braços: de −0,10 a −0,30R por setup na bancada de 17. O Operador não o executa, mas o Estudo e o Radar o mostram.
- **Ainda não modelado, e só piora o resultado:**
  - entrada em `fechamento15m`;
  - atraso do ciclo;
  - corte de cotação da brapi às 15:15 (A1);
  - `maxOpsDia` bloqueando stop (M5).

## Apps de mercado: ninguém prova edge, os bons provam método

Nenhuma plataforma pesquisada publica expectância auditada de sinais para o varejo. O que separa as plataformas sérias é a transparência do método. A Nelogica separa backtest OHLC (triagem) de replay tick a tick (validação). Ela avisa que o modo tick a tick não é compatível com backtest e manda validar pelo replay ([Nelogica, Backtest OHLC](https://ajuda.nelogica.com.br/hc/pt-br/articles/12742147789851-Backtest-OHLC); [Tick a Tick](https://ajuda.nelogica.com.br/hc/pt-br/articles/12968842386331-Modo-de-Execu%C3%A7%C3%A3o-Tick-a-Tick)). Ela também ressalva que a automação difere do backtest por spread, atrasos e volatilidade ([Manual NTSL](https://downloadserver-cdn.nelogica.com.br/content/profit/manual_ntsl/ManualNTSL_EN.pdf)). O Composer liga taxas e slippage **por padrão** no backtest, com default de 1 bp ([Composer Help](https://help.composer.trade/article/215-7-how-do-backtests-work-in-composer)). O TradingView exibe profit factor, drawdown, expected payoff, Sharpe e Sortino, sequências e a curva de buy-and-hold na mesma tela ([TradingView Strategy Tester](https://www.tradingview.com/support/solutions/43000764138)). O QuantConnect trata overfitting como gate: guarda um holdout recente escondido, exige walk-forward para parâmetro novo e mede a probabilidade de overfitting ([QuantConnect research guide](https://www.quantconnect.com/docs/v2/cloud-platform/backtesting/research-guide)). A SmarttBot se posiciona como tecnologia que "não indica estratégia" ([guia SmarttBot](https://smarttbot.com/wp-content/uploads/2017/01/Guia-divulgação-consultor-autônomo.pdf)), a mesma fronteira do guardrail CVM do Boris+.

O contraexemplo é o Trade Ideas Holly. Ele reotimiza mais de 60 estratégias toda noite e só as aprovadas sinalizam no dia seguinte ([Trade Ideas](https://www.trade-ideas.com/2026/12/04/what-is-holly-ai/)). A página oficial não documenta out-of-sample, slippage nem comissão, e traz o aviso "Results are not typical" ([Trade Ideas AI backtesting](https://www.trade-ideas.com/ai-backtesting/)). Os 56–62% de acerto atribuídos ao Holly vêm de terceiros e **não foram verificados**. O gate `elegivel` do Boris é uma versão anual do mesmo padrão: escolher o que foi bom na janela anterior sem validação fora da amostra.

| Prática de mercado | Boris+ hoje | Lacuna |
|---|---|---|
| Custo e slippage com default diferente de zero e visível (Composer, Profit) | Custo zero no motor | Alta, e contraria o CLAUDE.md |
| Benchmark buy-and-hold na mesma tela do resultado (TradingView) | `benchmarkSerie` existe, sem pareado por operação; inclusão de dividendos a verificar | Média |
| Holdout e walk-forward como gate de produção (QuantConnect) | Ledger anual com expR > 0 e n ≥ 40, sem custo nem IC | Alta |
| Replay para validar a execução (Nelogica) | Replay diário ancorado no gatilho, longe do fill real | Alta |
| Métricas de distribuição (payoff, sequências, maior perda) | Parcial | Média |
| Rotular hipotético, simulado e histórico do usuário (Collective2, SEC/FINRA) | Não sistematizado | Média, com risco regulatório |

O paper trading em geral favorece o resultado. A Interactive Brokers simula fills do topo do book, sem profundidade ([IB FAQ](https://www.interactivebrokers.com/support/faq/content/35807733)). A SEC tratou "AI washing" e performance hipotética como disclosure enganoso em 2024 ([Womble Bond Dickinson](https://www.womblebonddickinson.com/us/insights/alerts/sec-marketing-rule-fintech-enforcement-actions)). Esse precedente é dos EUA; o análogo CVM não foi verificado.

## Evidência acadêmica: o horizonte do Boris é o que tem menos respaldo

Na B3, o respaldo acadêmico está em horizontes muito mais lentos que o do motor. O retorno acumulado de 2 a 12 meses explica a seção transversal de retornos de 1999 a 2015, com efeito mais forte nas ações líquidas. Nenhuma variável, porém, se manteve nos dois subperíodos ([Varga e Brito, RBFin](https://periodicos.fgv.br/rbfin/article/download/60916/60796/132516)). O momentum brasileiro tem retorno positivo fora de crises, mas sofre quebras nelas que cancelam parte do ganho ([Piccoli et al., RAUSP](https://revistas.usp.br/rausp/article/view/102885)). Em retornos diários e semanais há **persistência**, não reversão ([Torres, Bonomo e Fernandes, RBE](https://periodicos.fgv.br/rbe/article/download/696/8057/20045)). Isso joga contra a família de reversão de 1 a 10 dias que domina o motor (9.x, PFR, 123, IFR2). Não há backtest acadêmico verificado de IFR2 na B3 com custos. O IFR2 (alta) é o único setup com t > 3,9 nos ADRs (+0,072R, n=2.934, 15 anos), mas tem amostra quase nula no universo de 17 tickers e **não deve ser tratado como edge validado**.

Na literatura global, o desenho com melhor respaldo para long-only é um filtro lento de tendência, como a média de 10 meses, que reduz volatilidade e drawdown com retorno competitivo ([Faber via Alpha Architect](https://alphaarchitect.com/2014/09/are-uber-simple-asset-allocation-systems-robust/)). Ajustar a exposição pela volatilidade quase dobra o Sharpe do momentum ([Barroso e Santa-Clara via CFA Institute](https://blogs.cfainstitute.org/blog/2018/01/17/timing-the-market-momentum-and-beyond)), mas a robustez disso é contestada em 103 estratégias ([Lehigh](https://www.lehigh.edu/~xuy219/research/COWY.pdf)). Stops não criam expectância. Sob random walk só adicionam custo, e só ajudam quando há autocorrelação positiva ([Kaminski e Lo, MIT](https://dspace.mit.edu/bitstream/handle/1721.1/114876/Lo_When%20Do%20Stop-Loss.pdf)). Esse é o mecanismo por trás da frase do ADR-016: "gestão de risco não cria edge, limita estrago". Regras técnicas que pareciam significativas perdem poder depois de ajuste de data-snooping e fora da amostra ([Sullivan, Timmermann e White, LSE](https://researchonline.lse.ac.uk/id/eprint/119144)). O Deflated Sharpe Ratio corrige a seleção múltipla ([Bailey e López de Prado, SSRN](https://papers.ssrn.com/abstract=2460551)). Com 17 pares setup×lado reavaliados por janela, o Boris está exatamente no regime de seleção múltipla. O número de "~45 variações" antes de overfitting é ilustrativo e não é regra.

O custo explícito na B3 é baixo: 0,030% por lado no swing de ações pessoa física ([B3 tarifas](https://www.b3.com.br/pt_br/produtos-e-servicos/tarifas/listados-a-vista-e-derivativos/renda-variavel/)). O que pesa é o slippage em mid e small caps (**sem número verificado**) e o IR de 15% sobre o ganho no swing, com isenção até R$ 20 mil de vendas no mês ([Bora Investir/B3](https://borainvestir.b3.com.br/noticias/imposto-de-renda/renda-variavel-imposto-de-renda/comprou-ou-vendeu-acoes-veja-como-declarar-swing-trade-day-trade-e-proventos-no-imposto-de-renda/)). Os 0,2% de ida e volta das bancadas são, portanto, uma premissa conservadora que embute slippage, não tarifa. No varejo brasileiro de day trade em mini-índice, perder é o resultado base, sem aprendizado detectável ([Chague, De-Losso e Giovannetti, IDEAS](https://ideas.repec.org/p/fgv/eesptd/525.html)). A cifra de "97% dos que persistiram mais de 300 dias perderam" vem de snippet e **não foi conferida no PDF**. As fontes também divergem sobre o topo da distribuição: 0,4% contra "1 em 200". A estimativa de perdas brutas de R$ 9,9 bi até dez/2023 é de [Chague e Giovannetti, RBFin](https://periodicos.fgv.br/rbfin/article/view/94291). Esse resultado é de day trade em futuros, e estendê-lo ao swing em ações é inferência.

## Plano de melhorias priorizado por impacto e esforço

Todas as ações mantêm o cálculo determinístico (a IA só explica), não vetam stop nem alvo, e não prometem lucro. O critério de aceite é mensurável e roda em script ou teste.

| Prioridade | Ação | Impacto | Esforço | Critério de aceite |
|---|---|---|---|---|
| **P0** | **Portar o harness reconciliado para `server/app/signal_replay.py`** (feito no scratch em 11/12). Fill parametrizável, incluindo o braço `fechamento15m`, que ainda falta. Custo em R. Trailing sem antecipação. Braço D-14. Pareado contra buy-and-hold nos 65 tickers. Corrigir a ordem de checagem do `scripts/backtest_operador.py` e registrar a correção num **adendo novo** ao ADR-016, sem reescrever o Adendo 5. O gate de elegibilidade passa a usar o fill realista. | Muito alto: é a régua de todas as outras decisões | Médio | Guardião reproduz o D-14 dos 65 tickers (−0,068R ± 0,005, trailing pela máxima, fill real, custo de 0,2%). Teste unitário prova que o nível de trailing de uma barra não é testado contra a mínima dela. Relatório por braço com n, expR líquido, IC95, PF e pareado contra buy-and-hold. |
| **P0** | Fechar **A1**: fallback Yahoo para a cotação do ciclo quando a brapi esgotar, com estado "sem cotação" explícito. | Alto em risco de cauda | Baixo-médio | Em pregão simulado com a cota da brapi zerada às 15:15, todas as posições têm stop e alvo avaliados até o fechamento. `snapshot-diario` deixa de registrar `gravadas=0/15`. |
| **P0** | Fechar **M5**: tirar as saídas de proteção do teto `maxOpsDia` (`agent.py:1443-1446`), coerente com "stop/alvo nunca vetados". | Alto em risco de cauda | Baixo | Teste: com 3 compras já feitas no dia, um stop atingido executa a venda. Guardião em `server/tests`. |
| P1 | **Modelar custos no motor** (emolumentos B3 por lado + slippage configurável, default diferente de zero), com paridade `store.py` ↔ `deviceStore`. Exibir o custo acumulado. | Alto em honestidade, e cumpre o CLAUDE.md | Médio | `buy`/`sell` registram o custo em cada ordem. A carteira mostra o custo do mês. `test_api_parity.mjs` cobre o campo novo. O resultado exibido bate com o replay ±0,01R. |
| P1 | **Gate de elegibilidade em expR líquido e com a mecânica que executa**: limite inferior do IC95 > 0 depois de custo e consistência em pelo menos 2 janelas. | Alto: hoje o gate libera ruído | Baixo-médio | Replay walk-forward com o novo gate dá expR líquido com IC excluindo zero, **ou o gate libera zero setups**. "Zero elegíveis" é resultado aceito e deve aparecer na UI. |
| P1 | **Rever o breakeven a 1R do D-14.** No harness reconciliado, em 15 anos, ele custa cerca de 0,035R em relação ao plano sem gestão, e em 3 anos é neutro. Nenhuma saída é positiva, então isso **reduz perda e não cria edge**. Não vale otimizar parâmetro de saída. | Baixo-médio (até cerca de 0,035R) | Baixo | Teste pareado D-14 − F2 no harness portado, com IC95 e fill em `fechamento15m`. Só muda o default se a diferença for significativa nos dois horizontes. Stop e alvo continuam nunca vetados. |
| P1 | **Placar educacional contra baselines**: BOVA11 (confirmando tratamento de dividendos), CDI, segurar o mesmo papel e "não operar", lado a lado no resultado da carteira e do Operador. | Alto em aprendizado | Médio | Toda tela de desempenho mostra os quatro baselines com a mesma janela e custo. Teste garante que nenhum valor é inventado: sem cobertura, aparece `null` e estado de erro. |
| P2 | **Desempate por expectância medida** no lugar da ordem de código (`setups.py:569`). Um setup de baixa não deve descartar um setup de alta empatado para o Operador. | Médio | Baixo | Ordenação determinística por expR líquido do ledger. Teste cobre empate em 100%. Frequência de descarte medida antes e depois. |
| P2 | **Filtro de regime do índice para long-only**, testado causalmente (Ibovespa > MA200 ou MA de 10 meses, point-in-time). | Incerto: o point-in-time foi quase nulo na bancada | Baixo | Só entra se o replay reconciliado mostrar redução de drawdown sem piorar o expR líquido além de 0,01R. Caso contrário, fica como informação didática. |
| P2 | **Sizing e exposição**: risco sobre o patrimônio, teto de posições, teto de concentração no agente, cooldown depois do stop, e compra manual sem arredondar para cima além do risco. | Médio em risco | Médio | Teste: nenhuma compra automática excede o risco configurado. O número de posições e a exposição setorial respeitam o teto. Reentrada no mesmo ticker é bloqueada por N pregões depois do stop. |
| P2 | **Verificar o candle diário sintético**: capturar a série passada a `technical_snapshot.build` às 08:45 em staging. | Desconhecido | Baixo | Prova de que o scan diário nunca recebe uma barra com high=low=close e volume 0, ou correção com teste. |
| P3 | **Lado vendido no Estudo**: rotular a expectância histórica negativa no card, sem esconder o setup. | Médio em aprendizado | Baixo | Todo setup de baixa exibe a expectância medida e a ressalva de dado histórico (princípio 7), com o texto vindo do motor. |
| P3 | **Pesquisa de horizonte lento**: momentum de 2 a 12 meses com rebalanceamento mensal em universo líquido, como trilha separada do swing. | Potencialmente alto, sem garantia | Alto | Promoção só com holdout, Deflated Sharpe e consistência em subperíodos. Sem isso, fica fora do Operador. |

A ordem é deliberada. Sem o P0 não se sabe qual mecânica é padrão, nem se o default D-14 é melhor ou pior que os braços medidos, nem quanto o fill em `fechamento15m` custa. Os furos A1 e M5 entram em paralelo porque valem com ou sem edge: um stop que não roda é perda fora do desenho, e esse tipo de perda não aparece em nenhum backtest.

## Riscos e limitações

Os números finais vêm de 65 tickers. Nove tickers do universo foram deslistados ou renomeados e ficaram de fora (viés de sobrevivência). Os números intermediários de 17 tickers, com PRIO3 e WEGE3 acima de +1.100%, eram otimistas e foram superados pela reconciliação. Os dois harnesses usam candles diários, enquanto o Operador roda em barras de 15 min com cotação brapi que esgota. Nenhum modela o atraso do ciclo, o fill em `fechamento15m` nem o teto de operações. O "+0,092R" de stop fixo + alvo R:R≥1,5 e o "+0,128R" do trailing sem alvo **não sobreviveram** ao universo de 65 tickers (−0,029R e de −0,048 a −0,085R). Tratá-los como edge seria repetir o erro de seleção que o próprio ADR-016 documenta. Também não há P&L realizado de usuários: o snapshot local mostra o Operador desligado em todas as contas, e o banco de produção não foi acessado. Da evidência acadêmica, quase tudo veio de abstracts e snippets. A cifra de 97%, a faixa de 74–89% da ESMA (2018) e o acerto do Holly são **não verificados** no original.

O risco de produto está do outro lado. É tentador "otimizar até ficar positivo", mas com 17 pares e vários braços isso fabrica edge por seleção. Também exporia um simulador educacional à acusação de vender performance hipotética. O desfecho honesto, e coerente com o posicionamento "treine sem pôr dinheiro em risco", pode ser este: o motor ensina a mecânica e a gestão de risco, e o placar mostra com número que, nesse horizonte, não operar ou comprar BOVA11 venceu. Esse é um resultado de aprendizado legítimo, não um fracasso a esconder.

## Conclusão

O problema do Boris+ não é um parâmetro errado. A pergunta que o produto faz (swing de 1 a 10 dias com price action diário) é justamente onde a literatura brasileira não encontra respaldo, e o próprio repositório já tinha medido isso em agosto. A reconciliação fechou a dúvida que restava. Com fill realista, custo e universo amplo, a configuração padrão do Operador perde de forma significativa, e nenhuma troca de saída a torna positiva. As discussões sobre trailing contra alvo dinâmico eram, em boa parte, artefato de medição. A alavanca não está na saída; está em mudar a pergunta (horizonte e tipo de sinal) e em mostrar o placar honesto ao usuário.

A implicação estratégica é que o diferencial defensável do Boris+ frente a Profit, TradingView ou Trade Ideas não é ter um sinal melhor; ninguém prova ter. O diferencial é ser o único simulador que mede o próprio motor com custo, fill realista e baseline na mesma tela, e que ensina com isso. O mesmo determinismo que impede a IA de inventar números permite transformar "o sistema não bate o índice" num gate de CI e numa lição para o usuário.
