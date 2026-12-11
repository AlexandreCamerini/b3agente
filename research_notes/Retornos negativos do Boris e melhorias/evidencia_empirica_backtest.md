# Evidência empírica do desempenho do Boris+ (setups e Modo Operador)

Convenção de fontes: o repositório é a fonte primária. As "fontes" abaixo são caminhos relativos à raiz do worktree (`/Users/acamerini/dev/borisv2/.claude/worktrees/handoff-borisv2-fase51-335872`) ou arquivos de saída no scratchpad `/private/tmp/claude-501/s/727213551781/scratchpad/bt/`. Não há URL externa. Todo número abaixo vem de documento do repo ou de execução feita nesta sessão. Nada foi estimado de memória.

Premissas declaradas:
- A lente de análise técnica (skill `analise-tecnica-b3`) foi usada só para interpretar. Não houve recomendação operacional de ativo.
- O Modo Operador só executa COMPRAR (`agent.py:863-864`). Por isso, na minha rodada, olhei só o lado comprado ("alta").

---

## 1. O que o repositório já documenta sobre resultados realizados dos setups e do Operador?

### Takeaway
O projeto já mediu isso de forma extensa, e o veredito histórico é negativo. O ADR-016 (15 anos, 126k sinais) mostra expectância de −0,105R e pior que o acaso. O Operador real (trailing ATR 2× + alvo dinâmico) foi medido como pior que o Estudo, com −0,167R. Não existe registro de resultado realizado de usuários com o Operador: o snapshot local do banco mostra que ele não estava ligado.

### Cited Findings
- ADR-016, base de 32.095 sinais, 74 tickers, 3 anos: expectância −0,104R (IC95 −0,114 a −0,094; t=−19,7), acerto 44,8%, profit factor 0,80. O placebo (dia sorteado) deu −0,016R, então o setup é 0,088R pior que o acaso (t=−12,4). — `docs/adr/016-qualidade-do-sinal-do-motor-de-setups.md`
- ADR-016, Adendo 3 (15 anos, 125.938 sinais): −0,105R (t=−39,6). Mercado "a favor" −0,091R e "contra" −0,132R. O lado vendido continua negativo mesmo em anos de baixa do índice. — mesmo arquivo
- A confluência não discrimina. 93,1% dos sinais têm confluência 100%, e por faixa o resultado é 100% → −0,103R, 86% → −0,119R, 71% → −0,094R. — mesmo arquivo
- Adendo 2: o setup comprado rende −0,186% por operação contra +1,307% de simplesmente segurar o mesmo papel pelo mesmo prazo. A diferença pareada é −1,493 p.p. (t=−32,6). O IFR2 (alta) é a única exceção. — mesmo arquivo
- Adendo 5 (o Operador real, 4 braços): fixo −0,115R; trailing ATR 2× −0,160R (acerto cai de 44,3% para 25,3%, ganho médio sobe de 1,00R para 1,99R); trailing + alvo dinâmico (config do Operador) −0,167R; parcial 50% + trailing −0,142R. Nenhum dos 17 pares setup×lado melhora. — mesmo arquivo
- Adendo 6: gate de regime e filtro de volatilidade. A melhor célula (reversão em lateral) fica em −0,051R. Continuação alinhada à tendência é pior (−0,128R), o que refuta a tese do ADR-009. Volatilidade não separa nada. — mesmo arquivo
- Adendo 7: pesar setups pelo desempenho da janela anterior (walk-forward) leva de −0,099R para +0,005R (t=+0,67). É empate estatístico, não lucro, e o teto com previsão perfeita é +0,062R. — mesmo arquivo
- ADR-017 aposentou 6 pares setup×lado com ExpR ≤ −0,15R (Ponto Contínuo, Setup 9.2, Inside Bar baixa, LW 9.4 baixa) e criou o gate `elegivel is True` para a entrada automática, em vez de uma flag fixa. Em 2026-08-21 havia 5 pares elegíveis: 123 de fundo (alta), IFR2 (alta), PFR (alta), 9.1 (alta), 9.3 (alta). — `docs/adr/017-revisao-de-setups-e-selecao-dinamica.md`
- ADR-015: a medição prospectiva do produto era otimista. Ela reportava +2,56R (n=44), e a metodologia corrigida deu 0,00R (n=6). Em produção havia 392 registros e 159 resolvidos, com stop 105 contra alvo 44 (cru) e stop 41 contra alvo 21 após dedup por plano. Dois bugs de instrumentação (âncora no close em vez do gatilho, e duplicação) estavam em 100% dos registros. — `docs/adr/015-assertividade-do-motor-de-recomendacao.md`
- ADR-016, Adendo 4: o momentum relativo tem direção certa (excesso +0,246 p.p./mês), mas sem significância (t=+0,76). — mesmo arquivo
- A auditoria de 2026-12-09 mostra que o Operador falha nas bordas, e todos os modos são silenciosos. — `docs/AUDITORIA-disparo-ordens-2026-12-09.md`
  - A1 (crítico): o agente lê só a brapi, e a cota de spot esgota por volta das 15:15 BRT (prova por DNS no Railway). Depois disso, `price=None` e nenhuma posição de nenhum usuário tem stop, alvo ou pendente avaliado até o fim do pregão. O `snapshot-diario` registra `gravadas=0/15` todo dia útil.
  - M5: o teto diário (`maxOpsDia=3`) bloqueia a venda por stop (decisão documentada).
  - A4/A5: sem token de push e sem log da falha.
  - M1/M3: o iPhone pode mostrar "Operador ligado" enquanto o servidor tem `serverEnabled=false` ou `appMode=estudo`.
  - A7: o `allocPct` do iPhone nunca chega ao servidor, que usa 5%.
  - Os 3969 testes verdes não provam funcionamento em produção, porque validam o motor com entradas perfeitas.
- Snapshot local `server/data/b3_agente.db` (cópia de 30/11/2026, lido em modo read-only e só agregado, sem dado pessoal):
  - 1.962 contas e 1.606 com algum histórico.
  - Dos registros de histórico, 1.783 são COMPRA manual de ação, 22 são VENDA manual de ação e 33 são COMPRA "sistema" de opção.
  - Nenhuma conta tem `serverEnabled` ou `entradaAuto` gravados (todos `None`).
  - `signal_ledger` está vazia (0 linhas) nesse snapshot.
  - Conclusão: não há trade log do Operador para medir resultado realizado. Provavelmente são contas semente ou de massa de teste, mas isso é suposição.
- Não encontrei um "Diário do Operador" com P&L agregado. `qa/diario.md` é diário de engenharia, não de trades. Os `scripts/masstest-*` testam agentes LLM, não resultado de trading.

### Inferences
- O diagnóstico do usuário ("retorno negativo") está coerente com a evidência interna anterior. O próprio repo já tinha concluído isso em 2026-08-20.
- Há uma camada operacional separada do problema de sinal. Se a cotação some às 15:15, o stop pode nem rodar, o que gera perda além do desenhado. Isso é hipótese; não medi o efeito.
- A medição de eficiência da IA (`analysis_outcomes`) foi otimista. Parte da percepção positiva interna pode ter vindo daí.

### Gaps
- Sem resultado realizado do Operador em contas reais: o snapshot local não tem uso, e o banco de produção não foi acessado (fora do escopo e proibido).
- O estado atual da elegibilidade do `signal_ledger` em produção não foi lido. A foto de agosto é a única registrada.

---

## 2. Existe harness de backtest no repo? Rodou?

### Takeaway
Sim, existe um harness completo (`scripts/backtest_{sinal,analise,placebo,horizonte,comprado,periodo,momentum,operador,gate,pesos}.py` + `server/app/signal_replay.py`). Ele roda hoje, com Yahoo acessível. Copiei `server/app` e `scripts` para o scratchpad, de modo que o cache `.cache-backtest` foi escrito lá e o repo não foi alterado.

### Cited Findings
- O harness recomputa `detect_setups` + `plano_do_resultado` a cada pregão sobre a janela de 252 barras, sem vazamento de futuro (indicadores causais), e avalia as 10 barras seguintes com barreira tripla. Empate intrabar resolve a favor do stop. — `scripts/backtest_sinal.py`, `server/app/signal_replay.py`
- Execução desta sessão: 17 tickers (PETR4, VALE3, ITUB4, BBDC4, BBAS3, ABEV3, WEGE3, B3SA3, RENT3, SUZB3, PRIO3, GGBR4, LREN3, MGLU3, BOVA11, RADL3, CSNA3). ELET3 devolveu 404 no Yahoo e ficou de fora. — `.../bt/sinal-out.txt`, `.../bt/sinal15-out.txt`
  - 3 anos, motor atual (com setups aposentados filtrados e marcos da Fase 50), os dois lados, sem custo, alvo1: n=3.656, acerto 48,4%, **−0,041R**, PF 0,91. Stops 1.610, alvos 1.431.
  - 15 anos, mesmo critério: n=16.022, acerto 48,3%, **−0,029R**, PF 0,94. Stops 6.777, alvos 6.316.
  - A expectância melhora frente ao −0,105R do ADR-016 porque o motor atual já exclui os pares que "sangravam", mas continua negativa antes de custos.
- `backtest_operador.py`, 3 anos, só lado comprado/vendido conforme linhas (n=4.174): fixo −0,042R; trailing −0,042R; trailing + alvo dinâmico (Operador) **−0,093R** (t=−4,61); parcial + trailing −0,047R. — `.../bt/operador-out.txt`

### Inferences
- A conclusão de que o Operador (config C) é a pior mecânica reproduz-se com o motor atual, em amostra independente do ADR.

### Gaps
- Não rodei `backtest_pesos.py` nem `backtest_gate.py` (time-box). O resultado do filtro de elegibilidade dinâmica (gate `elegivel`) não foi reproduzido por mim.

---

## 3. Backtest próprio: win rate, ganho/perda média, expectância, drawdown vs buy-and-hold, com custos

### Takeaway
Só comprado, com custo de 0,2% por round-trip (0,05% por lado de corretagem/emolumentos + 0,05% por lado de slippage) e fill realista (gap), a mecânica do Operador é negativa nos dois horizontes. Em 3 anos a carteira simulada perde 13,4% enquanto o Ibovespa sobe 34%. Em 15 anos perde 41% contra +174% do Ibovespa. A única variante com expectância positiva e significativa é stop fixo + alvo R:R≥1,5 sem trailing (+0,092R em 15 anos), e mesmo ela perde para segurar o papel.

### Cited Findings
Script e saídas: `.../bt/analyze.py`, `analyze15.py`, `analyze2_5y.py`, `analyze2_15y.py`, `pareado.py`; saídas `analyze-out.txt`, `analyze15-out.txt`, `a2-5y.txt`, `a2-15y.txt`.

Método:
- Os sinais vêm do replay do motor atual (`plano_do_resultado`). Considerei só `lado == "alta"`, que é o que o Operador executa.
- O fill é realista: gatilho com gap paga a abertura, "a mercado" entra na abertura seguinte, e stop com gap sai na abertura.
- Um trade por ticker por vez.
- Carteira: 5% do patrimônio por entrada (default do agente), marcada a mercado todo dia, com custo 0,2%.
- Quatro mecânicas:
  - `fixo`: stop + alvo1 (1R), 10 pregões.
  - `operador`: trailing ATR 2× + alvo dinâmico (até 2 extensões de 1,5 ATR), teto de 60 barras.
  - `fixo2`: stop fixo + alvo2 (R:R≥1,5, o alvo que a posição realmente carrega), 60 barras, sem trailing.
  - `oper2`: trailing + alvo2 dinâmico.

Expectância líquida de custo (R por operação), fill realista:

| Mecânica | 3 anos (n; R; acerto; ganho/perda médios) | 15 anos (n; R; t; acerto; ganho/perda médios) |
|---|---|---|
| fixo (1R, 10d) | 848; −0,047; 51,9%; +0,81/−0,97 | 4.286; −0,048 (t=−3,33); 50,4%; +0,79/−0,90 |
| operador (trailing + dinâmico) | 1.010; **−0,112** (t=−2,82); 31,0%; +1,57/−0,87 | 5.624; −0,044 (t=−2,58); 36,3%; +1,43/−0,89 |
| fixo2 (stop + alvo R:R≥1,5) | 1.010; −0,014; 36,8%; +1,88/−1,12 | 5.624; **+0,092** (t=+4,6); 40,7%; +1,84/−1,11 |
| oper2 (trailing + alvo2) | 1.010; −0,104 (t=−2,58); 30,7% | 5.624; −0,006 (t=−0,33); 35,8% |

Sem custo e no fill do harness (otimista), o fixo dá +0,061R em 3 anos (t=1,99) e +0,040R em 15 anos. Custo e gap tiram cerca de 0,06R a 0,11R, que é a diferença entre "levemente positivo" e "negativo".

Carteira simulada (5% por entrada, marcada a mercado, custo incluído), contra buy-and-hold:

| | Retorno total | CAGR | Drawdown máx. | Vol. anual |
|---|---|---|---|---|
| 3 anos (2023-11 → 2026-12): fixo | +0,1% | 0,0% | −4,2% | 3,8% |
| 3 anos: operador | **−13,4%** | −4,6% | −15,4% | 4,0% |
| 3 anos: fixo2 | −0,9% | −0,3% | −8,7% | 5,1% |
| 3 anos: oper2 | −12,9% | −4,4% | −14,9% | 4,2% |
| 3 anos: ^BVSP buy-and-hold | +34,2% | 10,2% | −21,5% | 18,2% |
| 3 anos: BOVA11 buy-and-hold | +38,7% | 11,4% | −21,4% | 18,9% |
| 15 anos (2012-12 → 2026-12): fixo | −19,1% | −1,5% | −20,8% | 3,9% |
| 15 anos: operador | **−41,0%** | −3,8% | −41,1% | 5,7% |
| 15 anos: fixo2 | +38,1% | +2,4% | −28,2% | 7,3% |
| 15 anos: oper2 | −31,0% | −2,7% | −32,9% | 6,1% |
| 15 anos: ^BVSP buy-and-hold | +173,8% | 7,6% | −46,8% | 23,4% |
| 15 anos: BOVA11 buy-and-hold | +179,7% | 7,7% | −46,9% | 23,8% |

A carteira usa só 5% por entrada, por isso a volatilidade é baixa. Não é comparável em risco com o índice; a comparação é só de retorno e direção. O universo igual-peso dos 16 tickers (rebalanceado diariamente) deu −0,0% em 3 anos e +393% em 15. Esse número é inflado pelo rebalanceamento diário e pelo viés de sobrevivência (PRIO3 +1106% e WEGE3 +1107% no período), então use só como referência frouxa.

Quebra por motivo de saída (R líquido somado), lado comprado, 15 anos:
- Operador (trailing + alvo dinâmico), n=5.624:
  - trailing: 2.027 saídas, acerto 13,9%, **−1.023,7R** (barras médias 9,8)
  - stop inicial: 1.792, −2.027,1R
  - alvo: 1.730, +2.796,8R
  - tempo: 75, +8,7R
- Fixo (1R), n=4.286:
  - alvo: 1.646, +1.531,1R
  - stop: 1.480, −1.681,6R
  - tempo: 1.160, −54,6R
- 3 anos, operador: trailing 409 saídas, −239,2R; stop inicial 311, −356,5R; alvo 283, +481,2R.

Quebra por setup (lado comprado, R líquido, 15 anos):
- Mecânica fixo: 123 de fundo −0,041; 9.3 −0,028; Inside Bar −0,060; LW 9.4 −0,101; 9.1 −0,053; PFR −0,095. Todos negativos.
- Mecânica operador: Inside Bar +0,013 (n=584), 9.1 +0,050 (n=149), 123 de fundo −0,033, 9.3 −0,033, LW 9.4 −0,150, PFR **−0,442** (n=76, t=−3,34).
- 3 anos, fixo: 9.3 +0,045 (n=232), 123 de fundo −0,026, LW 9.4 −0,303 (t=−3,14), Inside Bar −0,142.
- IFR2 (alta) tem n=1 a 2 neste universo, então não é avaliável aqui.

Quebra por regime (Ibovespa acima ou abaixo da MA200 do BOVA11 na data do sinal, 15 anos):
- fixo: acima −0,046 (n=3.371); abaixo −0,055 (n=913).
- operador: acima −0,051 (t=−2,59); abaixo −0,022 (n=1.429).
- fixo2: acima +0,088; abaixo +0,104.
- 3 anos, fixo: acima −0,065 (n=747); abaixo +0,090 (n=99, t=0,91).
- Resumo: o regime quase não separa os resultados. O Operador é levemente pior com índice acima da MA200. Com n=99 em 3 anos, o resultado "abaixo" não permite conclusão.

Quebra por ano (operador, lado comprado): 2022 −0,29R (n=417, t=−5,44), 2024 −0,341R (n=275, t=−4,9), 2020 +0,184R, 2019 +0,112R, 2017 +0,177R. O resultado é muito dependente do ano (a mecânica funciona em anos de tendência e sangra em lateral/queda).

Pareado contra segurar o mesmo papel pelo mesmo intervalo (R líquido de custo; pontos percentuais por operação), `pareado.py`:

| Mecânica | 15 anos (n; dif.; t) | 3 anos (n; dif.; t) |
|---|---|---|
| fixo | −0,286 p.p. (t=−9,60) | −0,215 p.p. (t=−3,18) |
| operador | −0,806 p.p. (t=−21,49) | −0,862 p.p. (t=−10,36) |
| fixo2 | −0,382 p.p. (t=−12,23) | −0,473 p.p. (t=−6,39) |
| oper2 | −0,775 p.p. (t=−20,21) | −0,826 p.p. (t=−9,56) |

Todas as mecânicas, incluindo a única positiva (fixo2), perdem para só segurar o papel. Isso confirma o ADR-016 Adendo 2 com motor atual e custo.

Por ticker (operador, 15 anos): VALE3 +0,289R (t=3,92), MGLU3 +0,163R; o restante é majoritariamente negativo ou nulo. Em 3 anos, LREN3 −0,678R (n=42, t=−5,83), MGLU3 −0,424R, PRIO3 −0,366R e CSNA3 −0,408R mostram que o trailing ataca bem as ações que fazem pavio e voltam.

### Inferences
- Lente técnica (leitura de estrutura): o trailing ATR 2× sobre o fechamento é estreito demais para ações da B3 com ATR/preço típico de 3–4% e stop inicial de ~4,3% do preço. Ele "estrangula" a posição em retestes normais: 13,9% de acerto nas saídas por trailing com perda média −0,65R. O alvo dinâmico estende justamente nos trades já em ganho.
- O payoff é "profissional" (ganho 1,43–1,57R contra perda 0,87–0,89R), mas o acerto de 31–36% não cobre. O ponto de equilíbrio com payoff ≈1,7:1 seria ~37%. O sistema fica no limite e custo + gap empurram para baixo.
- O componente que mais destrói valor é o trailing: 2.027 saídas somando −1.024R em 15 anos, mais do que compensa o ganho dos alvos dinâmicos em relação ao alvo fixo. A comparação direta fixo2 (+0,092R) × oper2 (−0,006R) isola o efeito: o trailing custa ~0,10R por operação. O segundo é o custo de execução (0,06–0,11R). O terceiro é a entrada sem informação (expectância bruta ≈ 0). Entre as quatro mecânicas, a mais saudável é stop fixo na invalidação + alvo R:R≥1,5, o que contradiz parcialmente a premissa do ADR-016 Adendo 5, porque aquele adendo usou alvo1 (1R) e horizonte curto.
- O resultado positivo de fixo2 em 15 anos (+2,4% a.a. com 5% por entrada) precisa de cautela. Há viés de sobrevivência (universo de líquidas de hoje), a deriva positiva do mercado, e todas as mecânicas ainda perdem para segurar o papel. Em 3 anos (−0,014R) não se sustenta. Não deve ser tratado como edge validado.
- O setup não é neutro. O PFR e o LW 9.4 são especialmente ruins sob a mecânica do Operador, e o PFR (alta) é exatamente um dos 5 pares que o gate de elegibilidade de agosto marcou como elegíveis. O gate selecionou setups que não sobrevivem a custo e trailing neste universo.

### Gaps
- Universo reduzido (17 tickers; ELET3 sem dado), com viés de sobrevivência (lista de líquidas de hoje).
- Regime medido só por BOVA11 acima ou abaixo da MA200; não há ADX nem regime do motor (`regime.classificar`) nesta quebra.
- Não repliquei a elegibilidade walk-forward por janela anual do ledger, então não medi o resultado do Operador exatamente como roda hoje (só 5 pares, gate dinâmico).
- A carteira usa 1 posição por ticker e 5% por entrada, sem teto de operações por dia (`maxOpsDia=3`) nem horário intraday. A execução real é intraday e depende da cotação brapi (ver Q1), nada disso foi modelado.
- Os stops/alvos assumem execução no preço; só modelei gap na abertura, não slippage em liquidez baixa.
- Não obtive CDI, então não comparei com renda fixa.
- IFR2 (alta), o único setup positivo do ADR, tem amostra quase nula neste universo.

---

## 4. Qual componente destrói mais valor?

### Takeaway
Em ordem de peso medido: (1) o trailing stop do Operador, (2) a ausência de edge na entrada (os setups de price action de curto prazo), (3) o custo de execução e o gap, e (4) a camada operacional que pode impedir stops de rodar. Nada disso foi isolado causalmente em usuários reais.

### Cited Findings
- Trailing: −1.023,7R em 2.027 saídas (15 anos) e −239,2R em 409 saídas (3 anos), com acerto de 13,9%. — `analyze15-out.txt`, `analyze-out.txt`
- Efeito isolado do trailing: fixo2 +0,092R contra oper2 −0,006R (15 anos); no ADR-016, 44,3% de acerto caiu para 25,3% com o trailing. — `a2-15y.txt`, ADR-016 Adendo 5
- Entrada sem informação: expectância bruta de alvo1 ≈ −0,04R a −0,03R no motor atual (antes custo). O ADR-016 mostra pior que o acaso (placebo −0,016R contra setup −0,104R). — `sinal-out.txt`, ADR-016
- Custo e gap: sem custo e fill do harness, fixo 15 anos +0,040R; com 0,2% e fill realista −0,048R. — `analyze15-out.txt`
- Operacional: A1 (cotação some às ~15:15) e M5 (teto de operações bloqueia o stop). — `docs/AUDITORIA-disparo-ordens-2026-12-09.md`

### Inferences
- Se o objetivo é parar o sangramento rápido, o conjunto que o dado sustenta é: tirar o trailing ATR 2× do caminho padrão, usar stop fixo na invalidação com alvo R:R≥1,5 (única mecânica positiva nos 15 anos), e rever os setups elegíveis (PFR e LW 9.4 sob o Operador). Isso é inferência da minha medição, não decisão. Mesmo assim, nenhuma variante bate segurar o papel, e a cobertura de sinal é fraca.
- Como o produto é educacional, o dado também sustenta tratar a expectância negativa como conteúdo didático explícito (já é o espírito do ADR-017).

### Gaps
- A contribuição do problema operacional (stop sem cotação) para o prejuízo real do usuário não foi medida; só existe a prova de que o agente deixa de avaliar posições depois das ~15:15.
- Falta rodar a mesma bancada com amostra fora do universo atual (point-in-time) para fechar o viés de sobrevivência.

---

## 5. Limitações e reprodutibilidade

### Cited Findings
- Cópias de trabalho no scratchpad: `/private/tmp/claude-501/s/727213551781/scratchpad/bt/` (`server/app`, `scripts/`, `.cache-backtest/`, `linhas-h10.json`, `linhas-15y.json`, `trades2-out.json`, `trades2-out15.json`, `BVSP-5y-1d.json`, `BVSP-15y-1d.json`).
- Comandos: `python3 -I scripts/backtest_sinal.py --anos 3 --rng 5y --tickers <lista> --saida linhas-h10.json`; mesmo com `--anos 15 --rng 15y --saida linhas-15y.json`; `python3 -I analyze.py linhas-h10.json`; `python3 -I analyze2_15y.py linhas-15y.json`; `python3 -I pareado.py 15y trades2-out15.json`.
- Nenhum arquivo do repositório foi modificado.

### Gaps
- Nenhum teste automatizado cobre o meu script de análise. Os números dependem da lógica em `analyze.py` (fill, gap, custos), que não foi revisada por terceiros.
- A brapi e o fluxo intraday real do Operador não entraram na simulação (só candles diários do Yahoo).
