# Evidência acadêmica e de praticantes: o que tem expectativa positiva na B3 e o que mata o retorno do varejo

Premissa: pesquisa feita com buscas web em 2026-12-10, em resumos/abstracts e snippets, sem leitura integral dos PDFs. Onde o número não foi verificado, está em Gaps. Evidência global vem rotulada [GLOBAL]. Itens marcados "(sem fonte verificada)" são conhecimento geral e não devem ser tratados como fato citável.

## 1. Momentum / trend-following no Brasil e horizontes que funcionam

### Takeaway
A evidência de momentum de seção transversal no Brasil é mista: fraca em amostras antigas, positiva em amostras recentes e mais forte em ações líquidas, mas sujeita a crashes em crises e muito sensível a custos. Não há, nesta pesquisa, estudo de trend-following em ações spot da B3 líquido de custos e corrigido por data-snooping.

### Cited Findings
- Amostra 1982-1997, 87 empresas brasileiras, estratégia (6,6): momentum aparece na média de emergentes, mas não para o Brasil isoladamente (Rouwenhorst 1999, citado em revisão) — [busca agregada](https://run.unl.pt/bitstreams/851ceff4-fe0a-4ce7-8402-5ccbd8c48079/download)
- Piccoli, Souza, Silva & Cruz (2015, Revista de Administração/RAUSP), jan/1997 a mar/2014: o portfólio de momentum sofre "quebras" em crises, mas tem retornos positivos e significativos fora delas, mesmo controlando CAPM e Fama-French. Conclusão: a fraca evidência agregada no Brasil se explica por crashes em crises que cancelam parte dos ganhos, não por o Brasil ser exceção. O abstract não traz magnitudes — [RAUSP](https://revistas.usp.br/rausp/article/view/102885)
- Varga e Brito, B3 1999-2015: retorno acumulado de 2 a 12 meses explica a seção transversal de retornos, e o padrão é mais evidente no subconjunto de ações mais líquidas. Ao dividir 1999-2014 em dois subperíodos, nenhuma variável teve poder explicativo nos dois (instabilidade) — [FGV/RBFin (via busca)](https://periodicos.fgv.br/rbfin/article/download/60916/60796/132516)
- Backtest 2009-2018 (trabalho de 2019): portfólios vencedores tiveram mediana de retorno e Sharpe acima do benchmark e alfas positivos, mas custos de transação impactaram significativamente — [busca agregada](https://www.redalyc.org/journal/1230/123064464002/123064464002.pdf)
- Backtest 2000-2020 com rebalanceamento anual: momentum superou o Ibovespa, exceto na crise de 2008 (monografia UFU, fonte fraca) — [UFU](https://repositorio.ufu.br/bitstream/123456789/35341/1/BacktestingDoEfeito.pdf)
- Estudo de regras técnicas (média móvel) no mercado brasileiro reporta lucros anualizados excessivos positivos e significativos mesmo com custos (Miralles-Quirós, detalhe de custos não confirmado) — [core.ac.uk](https://core.ac.uk/download/326320905.pdf)
- Baptista e Pereira (2008), RBFin 6(2): regras técnicas em futuros intradiários de Ibovespa superam buy-and-hold em todos os períodos e frequências, mas custos de transação e timing realistas podem reduzir o ganho. É futuro, não ação spot — [RBFin](https://periodicos.fgv.br/rbfin/article/view/1304)
- [GLOBAL] Faber (2007, J. Wealth Management): regra de média de 10 meses (comprado acima, caixa abaixo) reduz volatilidade e drawdown mantendo retorno competitivo em 5 classes de ativos; revisão da CXO Advisory (2013) diz que o timing bate buy-and-hold em Sharpe bruto para SMAs de 3, 6, 9 e 12 meses. Horizonte mensal, baixo giro — [Alpha Architect](https://alphaarchitect.com/2014/09/are-uber-simple-asset-allocation-systems-robust/), [CXO](https://www.cxoadvisory.com/technical-trading/long-term-outperformance-from-trends-defined-by-moving-averages)
- [GLOBAL] Barroso e Santa-Clara (2015, JFE): escalar momentum pela volatilidade recente quase dobra o Sharpe e elimina os crashes; Sharpe ~1,7 após meses de baixa vol versus ~0,28 após meses de alta vol. Robustez contestada: um estudo com 103 estratégias não acha ganho sistemático em vol-managed — [CFA Institute](https://blogs.cfainstitute.org/blog/2018/01/17/timing-the-market-momentum-and-beyond), [Lehigh](https://www.lehigh.edu/~xuy219/research/COWY.pdf)

### Inferences
- Os horizontes com respaldo (formação de 2-12 meses, rebalanceamento mensal a anual, ações líquidas) são muito mais lentos que o do Boris (barra de 15 min, swing curto). O motor está num horizonte onde o respaldo acadêmico brasileiro é praticamente nulo.
- Se for usar tendência, o desenho com melhor respaldo é filtro lento (média de 10 meses ou 200 dias) e universo líquido, não gatilho intradiário.
- Instabilidade entre subperíodos (Varga e Brito) significa que qualquer parâmetro afinado numa janela tende a falhar na outra.

### Gaps
- Não achei estudo de MA crossover em ações spot da B3 líquido de custos e com correção de data-snooping. Os resultados positivos citados são de futuros ou de fonte secundária sem detalhe de custo.
- Magnitudes (retorno mensal do momentum, t-stats, tamanho do crash) não estão nos abstracts. Falta ler os PDFs.
- Não achei evidência de TSMOM (Moskowitz, Ooi e Pedersen) especificamente para Brasil.

## 2. Reversão de curto prazo / mean reversion (IFR2, Connors)

### Takeaway
Não há evidência acadêmica verificada de que IFR2/Connors tenha expectativa positiva em ações da B3 após custos. O pouco que há aponta que reversão no Brasil é mais plausível em horizonte mensal ou multianual, e que em diário/semanal pode haver persistência.

### Cited Findings
- Torres, Bonomo e Fernandes: testes de random walk em carteiras brasileiras encontram persistência em retornos diários e semanais, rejeitando o random walk (oposto do que uma estratégia de reversão semanal precisa) — [FGV/RBE (via busca)](https://periodicos.fgv.br/rbe/article/download/696/8057/20045)
- Estudo B3 2001-2018: relação negativa entre retornos extremos positivos e retorno médio, como nos EUA. O proxy de reversão usa o retorno do mês anterior, ou seja, horizonte mensal — [busca agregada](https://periodicos.fgv.br/rbfin/article/download/84384/80880/188607)
- Dissertação PUC-Rio (Larisch): reversão de curto prazo interpretada como proxy de provisão de liquidez, aplicada ao Brasil descrito como mercado menos desenvolvido e ilíquido; resultados principalmente em frequência diária e de preço de transação — [PUC-Rio](https://www.econ.puc-rio.br/uploads/adm/trabalhos/files/Dissertacao_Luis_Larisch.pdf)
- TCC da UNIPAMPA (2022) estuda IFR2 em ações sem filtro; os trechos disponíveis não trazem resultados — [UNIPAMPA](https://dspace.unipampa.edu.br/bitstream/riu/7598/1/1801571038_Cesar_Emmanuell_Teixeira_Soares_.pdf)
- A regra Connors descrita em script de TradingView: RSI(2) abaixo de 5 a 10 com fechamento acima da média de 200 períodos. Autor diz que o filtro reduz sinais e costuma melhorar o backtest. Fonte de praticante sem validação — [TradingView](https://www.tradingview.com/script/iHSFQFog/)

### Inferences
- Reversão em ação ilíquida vira pagamento por liquidez: o "lucro" do IFR2 pode ser em parte spread que o varejo paga, não recebe.
- Se o Boris usa pullback (compra de recuo em tendência), a variante com filtro de tendência de longo prazo é a de maior respaldo de praticante, mas sem validação acadêmica brasileira.

### Gaps
- Nenhum backtest verificado de IFR2 em ações B3 com custos. Não sei o decaimento recente (sem dados).
- Não confirmei o resultado do TCC da UNIPAMPA.

## 3. Rompimentos (breakout), falso rompimento e compra de preço esticado

### Takeaway
Não encontrei nesta pesquisa fonte verificada sobre taxa de falso rompimento na B3 nem sobre o efeito de comprar ativo esticado. Esta seção fica majoritariamente em Gaps.

### Cited Findings
- [GLOBAL] Clare et al. (City University) testam média móvel, crossover e breakout no S&P 500 com stop-loss incluído, notando que havia pouca evidência sobre utilidade de saídas por perda — [City Univ.](https://openaccess.city.ac.uk/id/eprint/17842/8/BLACKBOX%20%20%20SSRN-id2126476.pdf)
- [GLOBAL] Sullivan, Timmermann e White (1999, J. Finance 54(5)): aplicaram o Reality Check de White às 26 regras de Brock, Lakonishok e LeBaron (1992, inclui breakout de canal e MA) em ~100 anos de Dow Jones. O resumo recuperado indica que regras que pareciam significativas na amostra original perdem poder preditivo em dados posteriores a meados dos anos 80 — [Sullivan/Timmermann/White (PDF)](https://bashtage.github.io/kevinsheppard.com/files/teaching/mfe/advanced-econometrics/Sullivan_Timmermann_White.pdf); [LSE](https://researchonline.lse.ac.uk/id/eprint/119144)

### Inferences
- Rompimento é, na prática, a regra de tendência mais afetada por decaimento pós-publicação [GLOBAL]. Como o Boris compra "esticado" em dado atrasado, a entrada tende a vir após o movimento, com slippage e stop mais distante.

### Gaps
- Taxa de falso rompimento na B3: sem fonte. Efeito de entrada esticada (distância da média/ATR) sobre expectativa: sem fonte. Recomenda-se medir isso nos próprios logs do Boris, que é o dado mais relevante.
- Literatura de "52-week high" e "distância do topo" (George e Hwang) existe, mas não verifiquei nesta sessão.

## 4. Stops: percentual fixo, ATR, sem stop, trailing, saída por tempo

### Takeaway
Stop não cria expectativa; só muda a distribuição. Stops ajudam quando há autocorrelação positiva (momentum) e em controle de crash, mas custam em reversão. Não achei estudo B3 sobre largura de stop.

### Cited Findings
- [GLOBAL] Kaminski e Lo (2014, J. Financial Markets): stop-loss tem "prêmio de parada" positivo sob momentum/correlação serial positiva e prejudica sob random walk puro, onde só adiciona custo — [MIT DSpace](https://dspace.mit.edu/bitstream/handle/1721.1/114876/Lo_When%20Do%20Stop-Loss.pdf)
- [GLOBAL] Han, Zhou e Zhu, "Taming Momentum Crashes": stop de 15% sobre a perna do momentum levou Sharpe de 0,165 para 0,369 (1926-2013, bruto de custos). A revisão da CXO ressalva que em ações ilíquidas o atrito pode corroer o benefício — [CXO](https://www.cxoadvisory.com/technical-trading/stop-losses-to-avoid-stock-momentum-crashes/)

### Inferences
- Stop curto demais num ativo de volatilidade diária alta é disparado por ruído; o ponto relevante é o stop em múltiplos de ATR e não em percentual fixo. A tese "stop curto destrói expectativa" é coerente com Kaminski-Lo (sob random walk stop só custa), mas não achei teste direto.
- Han-Zhou-Zhu usa stop largo (15%), muito acima de stops de swing de varejo.

### Gaps
- Sem fonte verificada: ATR versus % fixo, trailing stop e saída por tempo (time stop). Também sem estudo B3 de largura de stop.

## 5. Custos na B3 para varejo e impacto em horizonte curto

### Takeaway
Custos explícitos de ações à vista são baixos (corretagem zero + ~0,03% ida e volta de emolumentos por lado), mas o custo relevante é spread/slippage em mid/small caps e o IR, que pune alta rotatividade.

### Cited Findings
- Swing trade em ações, pessoa física: taxa de negociação 0,0050% + liquidação 0,0250% = 0,0300% (por lado). Day trade: negociação 0,0050% + CCP 0,0180% = 0,0230% na faixa até R$ 0,2 milhão, caindo com volume. O 0,0275% de liquidação é de opções/ETF/BDR, não de ações — [B3 tarifas](https://www.b3.com.br/pt_br/produtos-e-servicos/tarifas/listados-a-vista-e-derivativos/renda-variavel/), [B3 PDF](https://www.b3.com.br/data/files/8D/10/AA/8A/964599100A29E189AC094EA8/Tarifacao_Equities_V3_PT.pdf). A B3 pode alterar emolumentos a qualquer momento; conferir a tabela vigente.
- IR: swing trade em ações 15% sobre o ganho líquido, com isenção se vendas no mês forem até R$ 20 mil (regra tudo-ou-nada, só ações em swing); day trade 20% sem isenção; prejuízo só compensa dentro do mesmo tipo de operação. Fontes de divulgação, não texto legal — [Bora Investir/B3](https://borainvestir.b3.com.br/noticias/imposto-de-renda/renda-variavel-imposto-de-renda/comprou-ou-vendeu-acoes-veja-como-declarar-swing-trade-day-trade-e-proventos-no-imposto-de-renda/), [Genial](https://www.genialinvestimentos.com.br/artigos/imposto-de-renda-acoes-guia/)
- Backtest 2009-2018 de portfólios de momentum: custos de transação impactam significativamente — [Redalyc](https://www.redalyc.org/journal/1230/123064464002/123064464002.pdf)

### Inferences
- O custo explícito de ~0,06% ida e volta é pequeno frente a um stop de 1-2%, mas o spread em small/mid caps pode ser da ordem de múltiplos disso (sem número verificado). Para o simulador, slippage por liquidez (ADTV) deve ser modelado, não só emolumento.
- IR assimétrico (perda não gera crédito imediato fora da compensação, ganho paga 15-20%) reduz a expectativa líquida de estratégias com win rate perto de 50% e payoff ~1.
- Simular o IR no resultado exibido tornaria o simulador mais honesto (decisão de produto, não de evidência).

### Gaps
- Sem número verificado de spread bid-ask de mid/small caps B3. Alíquota exata de corretagem zero varia por corretora.

## 6. Filtros de regime (índice > MA200, regime de volatilidade)

### Takeaway
Evidência global sustenta filtros lentos de tendência e vol-targeting como redutores de drawdown; para a B3 não achei estudo específico.

### Cited Findings
- [GLOBAL] Faber (2007): regra de 10 meses reduz volatilidade e drawdown mantendo retorno competitivo — [Alpha Architect](https://alphaarchitect.com/2014/09/are-uber-simple-asset-allocation-systems-robust/)
- [GLOBAL] Barroso e Santa-Clara (2015): previsibilidade do Sharpe do momentum pela vol recente; ver seção 1 — [CFA Institute](https://blogs.cfainstitute.org/blog/2018/01/17/timing-the-market-momentum-and-beyond)
- [GLOBAL] Contra: vol-managed portfolios não superam sistematicamente em 103 estratégias — [Lehigh](https://www.lehigh.edu/~xuy219/research/COWY.pdf)
- Piccoli et al. (2015): crashes de momentum ocorrem em crises no Brasil, o que justifica filtro de regime/vol — [RAUSP](https://revistas.usp.br/rausp/article/view/102885)

### Inferences
- O filtro útil é de risco (reduzir exposição em alta vol e mercado em queda), não de retorno. Atende bem long-only porque não há como lucrar na baixa; a alternativa é caixa.

### Gaps
- Sem estudo B3 de Ibovespa > MA200 e sem número de melhora de Sharpe.

## 7. Data-snooping, overfitting e validação mínima

### Takeaway
Com muitas regras e parâmetros testados na mesma amostra, o melhor resultado é viés de seleção. Padrão mínimo: contar tentativas, corrigir (Reality Check/DSR) e validar fora da amostra.

### Cited Findings
- Bailey e López de Prado (2014, J. Portfolio Management 40(5)): o Deflated Sharpe Ratio corrige o Sharpe por seleção múltipla e não-normalidade — [SSRN](https://papers.ssrn.com/abstract=2460551)
- A ferramenta de demonstração dos autores sugere ~45 variações de uma estratégia no mesmo dataset antes de overfitting provável. O número vem da simulação deles, é ilustrativo — [eScholarship](https://escholarship.org/content/qt4hn4t174/qt4hn4t174_noSplash_2bb6c5b6dbbb66bcadbc3d0a05e3af6b.pdf)
- Sullivan, Timmermann e White (1999): regras com bom resultado na amostra original perdem significância após ajuste de data-snooping e fora da amostra — [LSE](https://researchonline.lse.ac.uk/id/eprint/119144)
- Varga e Brito (B3): nenhuma variável explicou os dois subperíodos — [RBFin](https://periodicos.fgv.br/rbfin/article/download/60916/60796/132516)

### Inferences
- Padrão mínimo proposto para o Boris: (1) registrar o número de variantes testadas por setup; (2) walk-forward com janela de treino e teste separadas; (3) reportar Sharpe deflacionado ou ao menos bootstrap do resultado; (4) exigir sinal consistente em subperíodos antes de promover um setup.

### Gaps
- Walk-forward: sem fonte específica nesta sessão.

## 8. Evidência de varejo brasileiro

### Takeaway
No day trade brasileiro, quase todos perdem e não há aprendizado detectável; isso é evidência sobre o horizonte intradiário, não prova de que swing de baixa frequência perde.

### Cited Findings
- Chague, De-Losso e Giovannetti, "Day Trading for a Living?" (FGV EESP TD 525, 2020; FEA-USP WP 2019_47): pessoas que começaram day trade em futuros de índice entre 2013 e 2015 e persistiram mais de 300 dias: 97% perderam dinheiro; 0,4% ganharam mais que um caixa de banco (US$ 54/dia); melhor indivíduo US$ 310/dia com desvio-padrão de US$ 2.560 — [IDEAS/FGV](https://ideas.repec.org/p/fgv/eesptd/525.html), [SSRN](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3423101)
- Resumos secundários citam 1,1% acima do salário mínimo e base de 19.646 indivíduos, com divergência de denominadores entre reportagens; conferir no paper antes de citar — [Bloomberg Quint](https://www.bloombergquint.com/onweb/day-traders-in-brazil-study-would-ve-done-better-with-9-to-5-job); sem evidência de aprendizado reportado em [FGV repositório](https://repositorio.fgv.br/items/e87d04fc-4b4c-4a56-ab5a-1c84c1afde1b)
- Chague e Giovannetti (2025, Brazilian Review of Finance): na pandemia, ~100 mil participantes ativos por dia; perdas brutas de R$ 9,9 bilhões até dez/2023, média de R$ 10.200 por indivíduo — [RBFin](https://periodicos.fgv.br/rbfin/article/view/94291)

### Inferences
- O erro não é só de seleção de sinal: é rotatividade, custo e ausência de edge, com o resultado médio negativo mesmo após persistência de 300+ dias. O Operador do Boris, se girar muito, replica esse perfil.

### Gaps
- Estudo da CVM em si (relatório) não foi localizado nesta sessão; os dados usados pelos autores vêm da CVM. Estudos de swing trade de varejo na B3: não encontrei.

## 9. Dimensionamento de posição (fractional risk, vol targeting, Kelly)

### Takeaway
A única evidência verificada aqui é de vol-targeting aplicado ao momentum (global). Kelly e risco fracionado fixo ficaram sem fonte.

### Cited Findings
- [GLOBAL] Barroso e Santa-Clara (2015): escalar exposição pela vol realizada elimina boa parte dos crashes e quase dobra o Sharpe do momentum — [CFA Institute](https://blogs.cfainstitute.org/blog/2018/01/17/timing-the-market-momentum-and-beyond)

### Inferences
- Risco fixo por trade (ex.: 0,5-1% do patrimônio) dividido pela distância do stop em ATR é o análogo de varejo do vol-targeting. Kelly cheio é sensível a erro na estimativa de edge; com edge incerto, frações pequenas são a prática padrão (sem fonte verificada).

### Gaps
- Sem fonte verificada para Kelly (Thorp, MacLean et al.) e risco fracionado fixo; o relatório não deve citar números sem busca adicional.

## 10. Regras de desenho para um sistema swing long-only na B3 (cada uma com fonte)

Classificação: [E] evidência direta B3; [G] evidência global; [I] inferência de projeto, a testar.

1. Horizonte: priorizar formação de 2-12 meses/rebalanceamento mensal, ou filtro lento (MA 200d ou 10 meses) em vez de gatilho de 15 min. [E/G] — Varga e Brito; Faber; Piccoli et al.
2. Universo: só ações líquidas (filtro de ADTV mínimo); o efeito momentum é mais evidente nelas. [E] — Varga e Brito (RBFin).
3. Filtro de regime: reduzir ou zerar exposição quando o Ibovespa está abaixo da MA200 ou a vol realizada está alta. [G/E parcial] — Faber; Barroso e Santa-Clara; Piccoli et al. (crashes em crises).
4. Dimensionar por risco/volatilidade: risco fixo por trade ÷ distância do stop em ATR; menor tamanho em alta vol. [G/I] — Barroso e Santa-Clara.
5. Stop largo o bastante para não ser ruído e coerente com a hipótese de tendência; stops não substituem edge. [G/I] — Kaminski e Lo; Han, Zhou e Zhu (stop de 15% no momentum).
6. Reduzir rotatividade e modelar custo total (emolumento 0,03%/lado + slippage por liquidez + IR 15% sobre ganho, regra dos R$ 20 mil). [E] — B3 tarifas; Receita via Bora Investir; estudos de momentum com custo.
7. Não usar IFR2/reversão de curto prazo em ilíquidas sem teste próprio; no Brasil a reversão tem mais respaldo em horizonte mensal e há persistência diária/semanal. [E] — Torres et al.; estudo B3 2001-2018; PUC-Rio.
8. Evitar entrada esticada como hipótese a testar nos logs do próprio Boris (distância da média em ATR versus resultado). [I] — sem fonte; medir.
9. Validação antes de promover um setup: registrar nº de variantes, teste fora da amostra, consistência em subperíodos, Sharpe deflacionado. [G/E] — Bailey e López de Prado; Sullivan-Timmermann-White; Varga e Brito.
10. Frequência de operação como risco principal de varejo: limitar número de ordens/dia do Operador; a literatura de day trade brasileiro mostra 97% de perdedores persistentes. [E] — Chague, De-Losso e Giovannetti.
11. Exibir expectativa líquida (após custos e IR) e ressalva de dado atrasado em qualquer análise (já alinhado aos princípios do produto). [I]

## Limitações gerais
- Quase todas as citações acadêmicas vêm de abstracts/snippets; magnitudes ficam por conferir nos PDFs.
- Zero fontes verificadas sobre: falso rompimento, ATR vs % fixo, trailing stop, time stop, spread de small caps, Kelly, TSMOM no Brasil.
- Prioridade de leitura integral: Varga e Brito (RBFin, link acima), Piccoli et al. (RAUSP), Baptista e Pereira (RBFin 2008), Chague et al. (TD 525).
