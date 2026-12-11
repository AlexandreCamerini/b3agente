# Benchmark de apps de mercado comparáveis ao Boris+ e mecânicas que diferem

Data da pesquisa: 2026-12-10/11. Cobertura parcial (~19 chamadas): ver Gaps de cada seção. Tudo abaixo é de busca web com resumo; nada foi lido em PDF integral.

## 1. Brasil: Nelogica Profit, SmarttBot, MT5, corretoras

### Takeaway
O ecossistema brasileiro de plataformas (Profit, MT5, SmarttBot) separa três coisas que o Boris+ ainda mistura: backtest em OHLC (barato, otimista), replay/tick a tick (validação mais fiel) e conta simulada em tempo real. Todos avisam em texto que resultado simulado difere do real. Nenhuma fonte primária encontrada mostra expectativa positiva documentada para sinais de varejo.

### Cited Findings
- Profit: no Editor de Estratégias o backtest tem período de análise, slippage em ticks e número de contratos configuráveis — [Nelogica Ajuda, Editor de Estratégias](https://ajuda.nelogica.com.br/hc/pt-br/articles/9165042993691-Editor-de-Estrat%C3%A9gias-Crie-estrat%C3%A9gias-pr%C3%B3prias-atrav%C3%A9s-do-Profit) (via resumo de busca; página não aberta, 403 no fetch de páginas vizinhas).
- Profit: modo OHLC considera só abertura/máxima/mínima/fechamento do candle; modo Tick a Tick tem menos histórico e NÃO é compatível com backtest, a Nelogica manda validar via replay de mercado — [Nelogica Ajuda, Backtest OHLC](https://ajuda.nelogica.com.br/hc/pt-br/articles/12742147789851-Backtest-OHLC), [Modo Tick a Tick](https://ajuda.nelogica.com.br/hc/pt-br/articles/12968842386331-Modo-de-Execu%C3%A7%C3%A3o-Tick-a-Tick).
- Profit: automação em conta simulada é gratuita para Ultra/Pro; conta real exige módulo pago de automação — [Nelogica Ajuda, Automação](https://ajuda.nelogica.com.br/hc/pt-br/articles/8865257831195-Como-utilizar-a-Automa%C3%A7%C3%A3o-de-Estrat%C3%A9gias).
- Profit: o manual NTSL ressalva que resultado da automação pode diferir do backtest por spread, margem, atrasos da bolsa e volatilidade — [Manual NTSL v4.7](https://downloadserver-cdn.nelogica.com.br/content/profit/manual_ntsl/ManualNTSL_EN.pdf).
- Profit: replay de estratégias com portfólio de ativos adicionado na versão 5.5.5.55 (07/11/2025) — [Nelogica, release notes](https://api-site.nelogica.com.br/scripts/profitNovidades.php?prod=pro).
- MT5 Strategy Tester: modos "Every tick" e "Every tick based on real ticks" (mais fiel, mais lento) vs "Open prices only" (rápido, impreciso); opção Forward divide o período (1/2, 1/3, 1/4 ou custom) e compara melhores execuções da otimização nas duas partes — [MetaTrader5 Help, Strategy Optimization](https://www.metatrader5.com/en/terminal/help/algotrading/strategy_optimization), [Tick generation](https://metatrader5.com/en/terminal/help/algotrading/tick_generation).
- MT5: o tester faz uma única divisão por execução; walk-forward verdadeiro (várias janelas móveis) exige repetir manualmente — [RoboForex (blog de corretora, não documentação oficial)](https://roboforex.com/blog/education/walk-forward-optimization-mt5/).
- SmarttBot: posiciona-se como fornecedora de tecnologia, "não indicamos nenhuma estratégia"; oferece simulação de rentabilidade passada com ressalva de que passado não promete futuro — [Guia SmarttBot para consultor autônomo](https://smarttbot.com/wp-content/uploads/2017/01/Guia-divulgação-consultor-autônomo.pdf), [E-book Operando em Conta Real](https://smarttbot.com/wp-content/uploads/2020/08/E-book-Operando-em-Conta-Real-na-SmarttBot.pdf) (via resumo de busca).
- CVM exige autorização para consultoria, inclusive por robô; caso "Robô Investe" (página que usava robôs SmarttBot) foi autuado pela CVM em 2019 — [Seu Dinheiro, 2019](https://www.seudinheiro.com/2019/renda-fixa/robo-investe-pagina-que-possui-mais-de-22-mil-seguidores-e-autuado-pela-cvm/). Não há alerta da CVM contra a SmarttBot em si nos resultados.

### Inferences
- A distinção da Nelogica (OHLC para triagem, replay para validar execução) mapeia direto no Boris+: backtest diário com candles é triagem; o Operador simulado em tempo real é o "replay".
- Posicionamento "somos tecnologia, não recomendamos" (SmarttBot) é a mesma fronteira regulatória que o guardrail CVM do Boris+ (manchete só do motor determinístico).
- Slippage em ticks configurável por padrão não-zero é prática de plataforma séria; o Boris+ já modela spread/slippage, mas vale confirmar o default.

### Gaps
- Sem fonte primária sobre simuladores de XP, Clear, Rico, BTG, Tradersclub/TC, Status Invest, Investidor10 e marketplaces brasileiros de robôs: não pesquisados por limite de tempo.
- Métricas exatas do relatório de backtest do Profit (fator de lucro, payoff etc.) não confirmadas: página de ajuda retornou 403.
- Nenhum dado de desempenho agregado de usuários ou robôs da SmarttBot/Nelogica encontrado.

## 2. Global: TradingView, thinkorswim, Trade Ideas, Tickeron, Composer, QuantConnect, Investopedia, eToro, Collective2

### Takeaway
As plataformas globais exibem muito mais métricas (profit factor, drawdown, expected payoff, Sharpe/Sortino, streaks, benchmark buy&hold) e deixam custos configuráveis, mas quase nenhuma publica desempenho agregado auditado de sinais; o que existe são backtests próprios com ressalva "não típico". Só QuantConnect trata overfitting como problema de primeira classe.

### Cited Findings
- TradingView Strategy Report: Total P&L, Max drawdown, % trades vencedores, Profit factor (lucro bruto/prejuízo bruto), curva buy&hold opcional, run-up/drawdown por trade, abas de Benchmarking, Margin usage, Distribution (expected payoff, outliers, maior ganho/perda), Streaks, Time patterns; ratios incluem Sharpe e Sortino — [TradingView Help, Strategy Tester](https://www.tradingview.com/support/solutions/43000764138), [pasta Strategy report metrics](https://www.tradingview.com/support/folders/43000599093-strategy-report-metrics/).
- TradingView: "Order execution delay" simula latência; "Bar detalization" dá fills intrabarra mais precisos; comissão e slippage ficam nas Properties da estratégia (comissão por % / contrato / ordem; slippage em ticks em market e stop). A página aberta não menciona comissão/slippage — fonte para isso é guia de terceiro: [DEV Community 2026](https://dev.to/xqliu/tradingview-strategy-tester-backtest-settings-explained-2026-guide-1mka). Deep Backtesting exige plano Premium+ (fonte de terceiro: [tv-hub](https://www.tv-hub.org/guide/tradingview-backtesting)).
- Trade Ideas Holly: >60 estratégias; "backtesta todas toda noite e otimiza cada uma", só as aprovadas sinalizam no dia seguinte; cada sinal traz entrada, stop (tipicamente ~3% da entrada) e alvo; fecha tudo no fim do dia — [Trade Ideas, What is Holly AI (2026-12-04)](https://www.trade-ideas.com/2026/12/04/what-is-holly-ai/), [Trade Ideas, AI backtesting](https://www.trade-ideas.com/ai-backtesting/).
- Trade Ideas OddsMaker: janela de ~64 dias de dados de 1 minuto; a página não documenta slippage, comissão nem out-of-sample; "Results are not typical"; sem estatística agregada publicada na página oficial — [Trade Ideas, AI backtesting](https://www.trade-ideas.com/ai-backtesting/).
- Números de win rate/profit factor da Holly (56–62% / 1.6–1.8) aparecem só em terceiros (Benzinga, TradeAlgo) e são do próprio backtest da empresa, não auditados — [Benzinga](https://benzinga.com/z/9769334), [TradeAlgo](https://www.tradealgo.com/trading-guides/ai-trading/trade-ideas-review), [tradingtoolshub](https://tradingtoolshub.com/review/trade-ideas/). Fontes de baixa qualidade: tratar como não verificado.
- Composer: backtests com taxas e slippage ligados por padrão, slippage default 1 bp, configurável por estratégia; recomenda históricos longos para reduzir overfitting a regime curto — [Composer Help](https://help.composer.trade/article/215-7-how-do-backtests-work-in-composer) (via resumo de busca; página retornou 404 no fetch direto).
- QuantConnect: guia de pesquisa cita Probability of Backtest Overfitting, escala de risco de overfitting (0–30 provavelmente ok; 70+ provavelmente overfit), holdout de dados recentes escondido dos pesquisadores e walk-forward para qualquer parâmetro novo — [QuantConnect research guide](https://www.quantconnect.com/docs/v2/cloud-platform/backtesting/research-guide).
- Literatura: melhor de N tentativas tem Sharpe inflado; Deflated Sharpe Ratio corrige seleção e não-normalidade; PBO via CSCV — [Bailey & López de Prado, DSR (SSRN)](https://papers.ssrn.com/abstract=2460551), [PBO (SSRN)](https://papers.ssrn.com/abstract=2326253). Um artigo posterior do grupo sugere que testar mais de ~45 variações em certo histórico tende a gerar estratégia overfit (resultado de demonstração, não regra geral).
- Collective2: faz track record público de estratégias de terceiros, rotula resultados como hipotéticos quando aplicável, tem certificação C2Star ("não implica baixo risco"); não achei estudo independente nem dado de sobrevivência — [Collective2](https://collective2.com/details/132920574).
- Paper trading em geral: IB diz que fills simulados vêm do topo do book, sem profundidade, e stops são sempre simulados; Alpaca lista posição na fila, latência e slippage como não modelados; paper flatteia resultado — [IB FAQ limitações paper](https://www.interactivebrokers.com/support/faq/content/35807733), [Alpaca](https://alpaca.markets/learn/paper-trading-vs-live-trading-a-data-backed-guide-on-when-to-start-trading-real-money).
- SEC: enforcement de 2024 (Delphia, Global Predictions) tratou "AI washing" como disclosure enganoso; performance hipotética (inclui backtest e model portfolio) em geral não pode ir a público de massa na Marketing Rule; FINRA propôs em 2026 emendas à Regra 2210 nessa linha — [Womble Bond Dickinson](https://www.womblebonddickinson.com/us/insights/alerts/sec-marketing-rule-fintech-enforcement-actions), [Morgan Lewis, 2026-03](https://www.morganlewis.com/zh-cn/pubs/2026/03/unfinished-business-finras-proposed-rule-2210-changes-on-projections-fall-short-of-marketing-rule-alignment).

### Inferences
- Padrão comum: ninguém publica expectativa auditada; o que diferencia é transparência do método (custos configuráveis, métricas de distribuição, benchmark na mesma tela).
- O único mecanismo anti-overfitting institucionalizado encontrado é holdout/walk-forward (QuantConnect). Estratégias que "otimizam toda noite" (Holly) sem out-of-sample documentado são o padrão a evitar no Boris+.
- Se o Boris+ exibir backtest/hipotético em produto comercial, há risco regulatório de marketing (SEC/FINRA é jurisdição US; análogo CVM não verificado aqui).

### Gaps
- Não pesquisados: thinkorswim paperMoney, Investopedia simulator, eToro virtual portfolio, Tickeron (a busca não retornou nada sobre Tickeron). Só há fonte genérica de paper trading.
- Deep Backtesting e Pine Script docs oficiais (comissão/slippage) não lidos.
- Tamanho real do slippage default de TradingView e QuantConnect não confirmado.
- Sem evidência independente de expectativa positiva para qualquer produto acima (sinal ausente ≠ sinal negativo).

## 3. Evidência de reguladores e academia sobre desempenho do varejo

### Takeaway
A evidência convergente é pesada contra lucro sustentado do varejo ativo: ~97% dos day traders persistentes perdem (Brasil 2013–2015, Taiwan) e ~91% no recorte 2017–2023 da FGV encomendado pela CVM; ESMA usa 74–89% de contas de CFD perdendo. Não há evidência de aprendizado com a prática.

### Cited Findings
- Chague, De-Losso, Giovannetti, "Day Trading for a Living?": 19.646 indivíduos que começaram day trade em mini-Ibovespa em 2013–2015 (dados da CVM); concluem ser virtualmente impossível viver de day trade; melhor indivíduo ganhou ~US$310/dia com muito risco; sem evidência de aprendizado — [SSRN 3423101](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3423101) (via snippet de busca), [IDEAS/RePEc](https://ideas.repec.org/p/fgv/eesptd/525.html). O número "97% dos que persistiram >300 dias perderam" aparece em resumo de busca de terceiros; confirmar no PDF.
- Divergência sobre o topo: uma fonte dá 0,4% ganhando mais que um caixa de banco (~US$54/dia), outra 1 em 200 — não reconciliadas.
- Follow-up FGV/CVM (2017–2023): ~91% dos que persistiram >300 pregões tiveram prejuízo; só 0,8% (13 investidores) lucro diário >R$300; custos de corretagem, emolumentos e cursos NÃO estão incluídos — [Suno sobre a pesquisa](https://www.suno.com.br/noticias/day-trade-fgv-pesquisa-prejuizo-pessoa-fisica/amp/), [FGV EESP PDF](https://portal.fgv.br/sites/default/files/uploads/eesp-pesquisa-day-trade-e-pandemia.pdf).
- "The COVID-19 and day-trade pandemics in Brazil" (RBFin, 2025): perda bruta de R$9,9 bi do início da pandemia a dez/2023, ~R$10.200 por indivíduo; ~100 mil day traders ativos por dia — [RBFin](https://periodicos.fgv.br/rbfin/article/view/94291).
- Taiwan (Barber, Lee, Liu, Odean e coautores): 97% dos day traders têm expectativa de perda; só quem estava no <1% mais lucrativo no ano anterior mantém retorno anormal líquido positivo — [Berkeley Haas PDF](https://faculty.haas.berkeley.edu/odean/papers/day%20traders/Day%20Trading%20Skill%20110523.pdf) (via resumo).
- Estudo anterior (Taiwan, Barber et al.) citado com ~20% lucrando líquido de custos em um período; diferença provável de definição (qualquer lucro vs persistente) — não reconciliada nas fontes.
- ESMA: restrições de 2018 a CFDs e aviso padronizado "74–89% das contas de investidores de varejo perdem dinheiro ao negociar CFDs", baseado em análises de autoridades nacionais; conta perde se P&L realizado+não realizado em 12 meses é negativo — [CNMV/ESMA](https://www.cnmv.es/DocPortal/Aldia/medidascfdyopciones_ingles.pdf), [ESMA](https://www.esma.europa.eu/pl/node/84933). Faixa de 2018; não verifiquei atualização.
- BabyPips 2019 (28 provedores): 54%–83% de contas perdedoras, média 76% — [BabyPips](https://www.babypips.com/news/almost-80-percent-of-retail-traders-are-unprofitable). Fonte de mídia, não regulador.
- Grana Capital (~34 mil investidores): 72% perderam com day trade — [BB Investalk](https://investalk.bb.com.br/noticias/mercado/day-trade-gera-perdas-para-72-dos-investidores-pessoas-fisicas-aponta-estudo). Fonte privada.

### Inferences
- Para o Boris+, retorno negativo médio é o resultado base esperado de usuários ativos, não bug. O contraponto relevante é medir o motor contra benchmark (buy&hold/CDI/IBOV) e contra "aleatório com mesmos custos", não contra zero.
- Frequência alta + custos é o canal de perda mais bem documentado; limitar giro e exibir custo acumulado ataca a causa documentada.
- Estudos são de day trade em futuros/CFD; extrapolação para swing em ações (o foco dos setups do Boris+) é inferência, não achado.

### Gaps
- Não achei relatório CVM/FINRA/SEC específico sobre sinais automatizados de varejo (vs. day trading em geral).
- PDFs originais não lidos; percentuais vêm de snippets/imprensa.
- Sem dado sobre taxa de perda de usuários de simuladores/educacionais (a pergunta mais próxima do Boris+).

## 4. Síntese: 10 práticas para o Boris+ (ranqueadas por impacto esperado)

### Takeaway
As práticas de maior retorno são as que atacam overfitting, custos e giro, e que medem o motor contra baseline. As de educação vêm logo depois porque a evidência diz que a prática sozinha não ensina.

### Cited Findings
(As práticas são recomendações; as evidências de apoio estão citadas nas seções 1–3.)

1. Validação out-of-sample e walk-forward obrigatórias antes de qualquer setup ir ao ar (holdout recente fixo, janelas móveis, contagem de variações testadas e DSR/PBO como gate). Suporte: [QuantConnect](https://www.quantconnect.com/docs/v2/cloud-platform/backtesting/research-guide), [Bailey & López de Prado](https://papers.ssrn.com/abstract=2460551). Impacto desempenho: alto; aprendizado: médio.
2. Placar contra baselines na mesma tela: buy&hold do ativo, IBOV, CDI e uma estratégia aleatória/ingênua com mesmos custos. Suporte: curva buy&hold e Benchmarking do [TradingView](https://www.tradingview.com/support/solutions/43000764138). Desempenho: alto (revela se o motor agrega); aprendizado: alto.
3. Custos e slippage com default não-zero, visíveis e somados ao longo do tempo ("custo acumulado do mês"); stop com gap de abertura. Suporte: [Composer](https://help.composer.trade/article/215-7-how-do-backtests-work-in-composer), [Nelogica](https://ajuda.nelogica.com.br/hc/pt-br/articles/9165042993691-Editor-de-Estrat%C3%A9gias-Crie-estrat%C3%A9gias-pr%C3%B3prias-atrav%C3%A9s-do-Profit), [IB](https://www.interactivebrokers.com/support/faq/content/35807733). Desempenho: alto.
4. Limitar giro: teto de trades por dia/semana e cooldown pós-stop, mais aviso de custo por trade. Suporte: perda concentrada em quem opera muito e persiste ([FGV/CVM](https://portal.fgv.br/sites/default/files/uploads/eesp-pesquisa-day-trade-e-pandemia.pdf), [Berkeley](https://faculty.haas.berkeley.edu/odean/papers/day%20traders/Day%20Trading%20Skill%20110523.pdf)). Desempenho: alto.
5. Relatório de estratégia com métricas de distribuição, não só retorno: expectativa por trade (expected payoff), profit factor, max drawdown, sequências de perdas, maior perda, outliers, % de tempo investido. Suporte: [TradingView](https://www.tradingview.com/support/solutions/43000764138). Aprendizado: alto; também mostra que taxa de acerto ≠ rentabilidade (já no CLAUDE.md).
6. Dimensionamento por risco fixo (% do patrimônio por trade, tamanho derivado de distância ao stop/ATR) e teto de exposição agregada, visíveis como padrão. Suporte indireto: Holly sempre entrega entrada+stop+alvo ([Trade Ideas](https://www.trade-ideas.com/2026/12/04/what-is-holly-ai/)). Percentual ideal NÃO tem fonte aqui; calibrar com backtest próprio.
7. Filtro de regime e "não operar" como resultado de primeira classe, medido (quantos dias o motor ficou fora e o que teria feito). Suporte: Holly orienta checar mercado geral mas não documenta regime ([Trade Ideas](https://www.trade-ideas.com/2026/12/04/what-is-holly-ai/)) — lacuna de mercado que o Boris+ pode ocupar.
8. Replay de mercado como modo de treino: o usuário opera dia/semana passada sem ver o futuro, com custos, antes do tempo real. Suporte: [Nelogica replay](https://ajuda.nelogica.com.br/hc/pt-br/articles/12968842386331-Modo-de-Execu%C3%A7%C3%A3o-Tick-a-Tick). Aprendizado: alto; gera muito mais amostras que esperar o mercado.
9. Diário/post-mortem automático por trade: decisão do motor, desvio do usuário, causa da perda (setup, execução, custo, regime), com o texto explicativo da IA a partir de números determinísticos. Suporte: guardrails do CLAUDE.md; evidência de que prática sem feedback não gera aprendizado ([Chague et al.](https://ideas.repec.org/p/fgv/eesptd/525.html)). Aprendizado: alto.
10. Transparência de track record: separar rótulos "backtest", "simulação em tempo real" e "histórico do usuário", com tamanho de amostra, intervalo de confiança e aviso de hipotético; nunca anunciar backtest como desempenho. Suporte: [Trade Ideas "not typical"](https://www.trade-ideas.com/ai-backtesting/), [SEC/FINRA](https://www.womblebonddickinson.com/us/insights/alerts/sec-marketing-rule-fintech-enforcement-actions), [Collective2](https://collective2.com/details/132920574). Risco regulatório e confiança: alto.

### Inferences
- Ordem por impacto em desempenho: 1, 3, 4, 2, 6, 7. Em aprendizado: 9, 8, 5, 2.
- Itens 1–3 respondem diretamente ao "retorno negativo": podem revelar que o motor atual não tem edge líquido de custos; é um resultado possível e deve ser aceito como saída da pesquisa.
- Dado que o motor é determinístico, ele é testável reprodutivelmente: viabiliza gate de CI (critério de aceite: setup só entra em produção se passar holdout + custos).

### Gaps
- Faltam parâmetros calibrados (risco por trade, teto de giro, thresholds de PBO/DSR) — exigem experimento próprio.
- Nenhuma plataforma pesquisada prova edge positivo; as práticas são para evitar ilusão e perda evitável, não para garantir lucro.
- Cobertura ausente: corretoras brasileiras, eToro, thinkorswim, Investopedia, Tickeron, Tradersclub, marketplaces de robôs BR.
