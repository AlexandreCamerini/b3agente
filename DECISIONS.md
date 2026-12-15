# DECISIONS

## 2026-12-03 — Distribuição iOS via Firebase App Distribution

- Pedido: gerar o app e distribuir via Firebase.
- Achado: a conta Firebase logada tem 4 projetos (Ajuda Perto, Bora, ChegAi, Repost); nenhum é do Boris+. Não há `GoogleService-Info.plist` nem App ID no repo. `web/ios/` não existe neste worktree (gitignored).
- Decisão (conservadora/reversível): NÃO criar projeto/app Firebase, NÃO convidar testadores e NÃO enviar build. Entregue `scripts/firebase-distribuir.sh` pronto para rodar, com `FIREBASE_APP_ID` e `FIREBASE_TESTERS` por env.
- Execução (2026-12-03): `instalar-iphone.sh --no-open` gerou `web/ios` (build 37, bundle F10-20261203-01); `firebase-distribuir.sh --so-gerar` arquivou OK (`build/firebase/App.xcarchive`) mas o export Ad Hoc FALHOU: "No Accounts" no Xcode (sem conta Apple logada) e o perfil "iOS Team Ad Hoc Provisioning Profile: com.alexandrecamerini.bolsia" não inclui o certificado "Apple Distribution: ALEXANDRE CAMERINI MAGALHAES (LC65399YC9)". Corrigir: Xcode > Settings > Accounts (logar) e regenerar/baixar o perfil Ad Hoc com o certificado atual e os UDIDs.
- Firebase resolvido pelo dono: projeto "Boris" (`boris-2a8e5`, nº 589035563506), app iOS "Boris+" com App ID `1:589035563506:ios:47cd3c3802eb24a59e636b` (confirmado por `firebase apps:list`). Testador: o próprio dono (e-mail informado no chat). Resta só o export Ad Hoc (conta Xcode + perfil).
- Pendente (precisa do dono): (1) projeto Firebase + app iOS `com.alexandrecamerini.bolsia` e o App ID; (2) e-mails dos testadores; (3) UDIDs dos aparelhos no perfil Ad Hoc (team LC65399YC9); (4) `bash scripts/instalar-iphone.sh` para gerar `web/ios` com o bundle F10-20261203-01.

## 2026-12-11 — Motor de Decisão de Ordens: decisões provisórias da Fase 0

- Contexto: o recon read-only achou 6 caminhos de execução automática no servidor e mais 4 no espelho do cliente. Isso aciona a condição de parada do prompt ("mais de 3 caminhos"). Plano aprovado: `~/.claude/plans/nifty-skipping-bird-of-659da74a-bb2e-4660-aa0d-5c918b2a5599.md`.
- Por que foram decididas aqui: o hook de sessão autônoma bloqueou as perguntas. Em cada uma ficou a opção mais conservadora e reversível. O dono pode trocar qualquer uma.
- Q1, executor × serverEnabled: o loop executa stop/alvo para toda conta em Modo Operador que tenha marcos, independentemente de `serverEnabled`. Esse flag passa a controlar só a entrada automática. Motivo: ninguém perde a proteção que hoje vem do app aberto (o `/api/cycle` não confere `serverEnabled`).
- Q2, limiar R1: idade máxima da cotação como parâmetro `B3_MOTOR_MAX_IDADE_COTACAO_S`, default 900 s (regra do prompt). Cotação fora do limiar ou sem carimbo do pregão corrente faz a decisão ser ENFILEIRAR, com push "não executado". Motivo: é a regra mais conservadora sem fonte oficial. Reavaliar depois de medir o atraso da brapi grátis, porque com 900 s o Yahoo (15 min de atraso) tende a enfileirar.
- Q3, calendário: o runtime continua em `server/app/pregao.py`, com meio-pregão e abertura tardia acrescentados. `exchange_calendars` entra só como dependência de dev/test, como oráculo de um guardião. Motivo: não leva pandas/numpy para produção e é reversível. Isso ajusta a decisão "travada" do prompt e fica registrado no ADR-028.
- Q4: quick de segurança 0.5 antes do pregão de 14/12, só backend, no branch `claude/motor-decisao-ordens`. Merge e deploy ficam com o dono.
- Números: o ADR novo é o 028, porque o 021 já está ocupado pelo `021-ponte-gatilho-put.md`.
- Evidência das fixtures (`server/tests/engine/fixtures/`):
  - Yahoo 5m, MGLU3 04/12, barra das 12:30: mín 9,70 e máx 9,79. 9,85 não negociou ali.
  - RENT3 11/12: a 1ª barra é das 10:10, com abertura 27,89.
  - brapi: o payload traz `regularMarketTime`, `regularMarketOpen`, `regularMarketDayHigh` e `regularMarketDayLow`.
  - Yahoo: o `/v7/quote` dá 401 (Unauthorized). O `/v8/chart` meta traz `regularMarketTime` e `currentTradingPeriod`, mas não `regularMarketOpen`.

## 2026-12-12 — Corte do vencimento no dia: 18:00 (AFTER_FIM)

- Decisão do Alex: no dia do vencimento, a opção só é liquidada a partir de `pregao.AFTER_FIM` (18:00 BRT), pelo fechamento do candle diário do ativo-objeto. Isso substitui o `pregao.FECHAMENTO` (16:55) do plano aprovado da quick 261211-psj.
- Motivo: ciclos manuais (`/api/cycle`, run-now, ciclo imediato) rodam depois das 16:55 com o candle do dia ainda em formação. Liquidar às 16:56 usaria um "fechamento" provisório.
- Implementado em f5902307 (servidor) e no espelho `deviceStore.cycle` (`web/src/persistence.js`). Adendo correspondente no ADR-005.

## 2026-12-12 — Grade horária da B3 por data (quick 261212-men)

- Fato e fontes. OC 055/2026-VNC (publicado 29/10/2026, vigente desde 03/11/2026): contínuo 10:00–17:55, call de fechamento 17:55–18:00, sem after-market diário (só no dia de vencimento de opções, 19:25–19:40). OC 005/2026-PRE (verão americano, 09/03–02/11/2026): contínuo até 16:55, call até 17:00, after-market 17:30–18:00. A grade acompanha o DST dos EUA. Antes, `pregao.FECHAMENTO=(16,55)` era fixo: desde 03/11 o agente ficou 1h sem vigiar stop/alvo e as janelas pós-fechamento saíam com o mercado aberto.
- Escolha: tabela datada de vigências confirmadas por ofício + envelope seguro, NÃO a regra DST pura. Critério "a mais conservadora" medido pelo modo de falha (princípio 4): achar "inverno" quando é verão faz executar stop/alvo contra mercado em call, com cotação parada (grave, irreversível); achar "verão" quando é inverno perde 1h de vigia e grava snapshot/EOD com o mercado aberto (médio). A regra DST sempre responde, mas erra no lado grave (assume 17:55 em período que a B3 não confirmou; a grade de verão de 2027 está "[a confirmar]" em `52-RESEARCH-B3.md` §1.3). Custo assumido: a cada ofício novo alguém adiciona a vigência.
- Vigências na tabela (`pregao._VIGENCIAS`, início e fim inclusivos): 09/03–02/11/2026 verão; 03/11/2026–14/03/2027 inverno. O OC 055 não tem data de fim; 14/03/2027 (domingo de início do DST de 2027) fecha a vigência aberta. A regra DST só entra aqui.
- Envelope fora de vigência (`GRADE_A_CONFIRMAR`, regime `a_confirmar`): executa só até 16:55 (interseção das grades), pós-fechamento a partir do fim de call mais tardio (18:00), sem after-market. A partir de 15/03/2027 vale o envelope até alguém confirmar a grade.
- Válvula sem deploy: env `B3_GRADE_VIGENCIAS`, itens separados por vírgula, `AAAA-MM-DD:AAAA-MM-DD=verao|inverno` (início e fim inclusivos). Ex.: `2027-03-15:2027-11-07=verao`. Item malformado é ignorado; a env tem precedência sobre a tabela. `/api/market/status` expõe `regime` (aditivo).
- Premissa dos deslocamentos (o Alex pode trocar). Cada janela mantém, em relação ao FIM DO CALL do dia, o deslocamento que tinha no verão: snapshot início +5 (18:05 no inverno) e fim +15 (18:15), piso do override −5; "Seu dia na bolsa" padrão +20 (18:20), INICIO_MIN +10 (18:10), `ESPERA_SNAPSHOT` +40 (18:40), `EOD_FINAL` +10 (18:10), `atrasado` +30 (18:30); orçamento da brapi até +15 (18:15, inclusivo). `ESPERA_SNAPSHOT` e `EOD_FINAL` não estavam no BRIEF e entraram: com 17:10 fixo uma barra buscada às 17:15 seria tratada como final com o mercado aberto; com 17:40 fixo a espera expira antes do snapshot de inverno existir. Não mudam: corte do push às 20h, `frescor.py`. Overrides por env (`B3_SNAPSHOT_DIARIO_HHMM`, `B3_DIA_NA_BOLSA_HHMM`) seguem absolutos, validados contra a faixa do dia; um override de verão passa a ser ignorado no inverno.
- Projeção mensal da brapi no pior caso: `JANELA_PREGAO_S` = maior janela entre as grades = 10:00–17:55 = 28500 s (era 24900). Intervalo mínimo seguro para 65 ativos: 2895 s.
- O corte do vencimento no próprio dia segue em 18:00 fixo nos dois regimes (entrada anterior); agora nomeado `pregao.CORTE_VENCIMENTO_DIA`, não deriva da grade. No inverno 18:00 é exatamente o fim do call, sem a folga de 1h que havia no verão (risco registrado no SUMMARY da quick; opção: fim do call + 60).

## 2026-12-12 — Corte do vencimento no dia: fim do call + 60 (19:00 no inverno)

Decisão do Alex ("passa para 19:00"), revendo a decisão de hoje cedo, que fixava o corte em 18:00. Esse valor foi escolhido como fim do after-market. Com a grade de inverno da B3 (OC 055/2026-VNC, vigente desde 03/11/2026), porém, 18:00 é exatamente o fim do call de fechamento. Com o atraso de cerca de 15 min do Yahoo, o candle diário do dia do vencimento ainda pode estar parcial, e a liquidação é irreversível.

- Servidor: `pregao.corte_vencimento(d)` = fim do call + 60 min. Dá 18:00 no verão americano (inalterado), 19:00 no inverno e 19:00 no envelope `a_confirmar`. `agent.vencimento_liquidavel` usa essa função. `CORTE_VENCIMENTO_DIA` fica só como legado, com o valor de verão.
- `deviceStore` (espelho, só sem sessão): fixa 19:00, porque não conhece a grade por data. Usa o valor mais tardio dos dois regimes, então nunca liquida antes do servidor; no verão, espera 1h a mais.
- Vencimento passado continua liquidando a qualquer hora, pelo fechamento do candle diário da data do vencimento.
- Próximo vencimento afetado: sexta, 18/12/2026.
- Guardiões atualizados com nota: `test_pregao_grade_por_data.py::test_corte_do_vencimento_segue_1800_nos_dois_regimes` e `web/tests/test_execucao_fora_pregao.mjs` C7.

## 2026-12-12 — Motor de Decisão: decisões do dono antes da Fase 2

Respostas do Alex às pendências da Fase 52 ("todas as recomendações aceitas menos a 8"). Estas decisões substituem as provisórias de 2026-12-11 onde as duas tratam do mesmo ponto; o texto daquela entrada fica como registro histórico.

1. **A9, salvar stop/alvo sem cotação válida:** o motor não recusa mais com 409. Ele valida só a geometria (stop < alvo, valor > 0) e grava com a marca "não validado contra cotação". No primeiro ciclo com cotação válida, revalida: se o stop já estiver do lado errado, avisa e NÃO executa. Isso preserva o guardrail "stop/alvo nunca são vetados".
2. **Watchdog:** limiar único de 750 s (igual a `saude_laco` em produção). O 600 s do motor sai.
3. **T4, opção no strike exato:** exercício só com referência estritamente acima do strike (call) ou abaixo (put), como diz o OC 055/2026-VNC, Anexo 3, nota 1. O "≥" do prompt de origem fica descartado. O ADR-028 §4.4 deixa de ser pendência.
4. **Q2, idade máxima da cotação:** fica em 900 s (`B3_MOTOR_MAX_IDADE_COTACAO_S`). A Fase 2 registra a idade real e a fonte de cada cotação usada; o valor é revisto com dados de um ou dois pregões.
5. **Q1, executor × `serverEnabled`:** confirmada a provisória. Stop/alvo roda no servidor para toda conta em Modo Operador com marcos, com ou sem `serverEnabled`; esse flag controla só a entrada automática.
6. **Fonte única do calendário:** `server/app/pregao.py` é a fonte de runtime. O motor recebe o calendário injetado (parâmetro `calendario` de `decidir`). `boris_engine/calendario.py` fica como implementação de referência dos testes, com guardião que compara a grade completa contra `app.pregao` dentro da janela de vigências cadastradas.
7. **Regras B3 `[a confirmar]`:** pesquisar agora o valor mínimo de R$ 0,01 do exercício automático (material de 2021) e a grade de verão de 2027. Estilo de exercício por série, túnel e opções semanais ficam para a Fase 3, com a regra conservadora até lá.
8. **`deviceStore.cycle` (ciclo local do iPhone):** fica como está. Não é removido na Fase 2; entra num build futuro decidido pelo dono.

Consequência sem pergunta: o padrão `corte_vencimento` de `decidir` passa a seguir a regra de produção, fim do call + 60 min (decisão de 2026-12-12), em vez de 18:00 fixo.

## 2026-12-12 — Fase 53 (Motor, Fase 2: integração): decisões provisórias

Origem: `/gsd-discuss-phase 53`. O hook de sessão autônoma bloqueou as perguntas; cada área em aberto recebeu a opção mais conservadora e reversível. **Provisórias: o Alex confirma ou troca antes do `/gsd-plan-phase 53`.** Detalhe e motivo em `.planning/phases/53-motor-de-decisao-integracao/53-CONTEXT.md`.

1. **D-01/D-02 Ativação:** env `B3_MOTOR_EXECUTOR` = `off` (padrão e valor do deploy, produção idêntica à de hoje) | `sombra` (legado executa, motor decide em paralelo e loga divergência sem tocar carteira) | `on` (motor executa A1). Valor inválido → `off`. Rollback = env para `off`, sem deploy. Para ir a `on`: ≥ 2 pregões em `sombra` sem divergência não explicada, com aval do Alex. Motivo: a fase mexe no código que executa ordens em produção; tudo reversível sem deploy.
2. **D-03 Legado:** o caminho legado de A1 não é apagado nesta fase, fica atrás de `modo != "on"`; a grep de prova lista as exceções nominadas. Remoção depois de N pregões em `on`. Diverge do prompt de origem ("remover os caminhos duplicados").
3. **D-04 Escopo:** só A1 (stop/alvo de ação) migra. A5 e P1 ficam (o motor não tem tipo de entrada nem de ordem a mercado); A2/A3/A4 são Fase 3.
4. **D-05 Trailing/alvo dinâmico:** cálculo fica no app (ADR-016), antes do `decidir`; cada catraca regrava `criada_em`. Motor sem mudança.
5. **D-06 HTTP:** com `on`, `/api/cycle`, `run-now` e ciclo imediato só acordam o loop do usuário (fura `intervalMin` uma vez, meta ≤ 5 s); respostas com o mesmo formato, `executed: 0` e `acordado: true`.
6. **D-07 PUT:** com `on`, sem cotação de rede; cache fresco → 422 se lado errado; sem cache fresco → grava "não validado" (A9). Geometria segue 400. Resposta < 1 s.
7. **D-08 Insumos:** nenhuma requisição nova; abertura e faixa do dia dos campos que o payload da brapi já traz; sem abertura provada a R2 enfileira; `candles5m` não são buscados (R5 sem `hora_gatilho`).
8. **D-09 Venda coberta em A1:** o executor sempre passa as CALLs vendidas abertas ao motor e nunca liga `perna_vinculada_id`; em `on` o stop/alvo da ação com CALL vendida aberta bloqueia a saída inteira e avisa (push da quick 261211-nex). Motivo: não passar as opções recriaria o incidente 5 (call descoberta). Trade-off: a parte livre, que o legado vende hoje, fica sem proteção automática até a Fase 3; alternativa é estender `Ordem` para a quantidade livre e subir `VERSAO_MOTOR` agora.
9. **Sombra:** divergências esperadas (conta sem `serverEnabled`, ação com CALL vendida, R2 sem abertura provada) ficam rotuladas e não contam para a virada; a trilha de sombra nunca grava as chaves R8 que o modo `on` lê.

**Confirmação, 2026-12-12:** o Alex aceitou D-01..D-09 sem troca ("Confirmo todas"), incluindo o trade-off da D-09 (parte livre de ação com CALL vendida sem proteção automática até a Fase 3). Deixam de ser provisórias.

## 2026-12-12 — Fase 53: regra da D-13 depois do gate 53-13 (provisória)

Origem: `/gsd-plan-phase 53`, revisão pós-gate. A revisão adversarial achou dois
pontos depois que o Alex respondeu o gate ("aceito as recomendacoes"). O hook de
sessão autônoma bloqueou a pergunta, então foi escolhida a opção mais
conservadora e reversível (só planejamento, nenhum código). **Provisória: o
Alex confirma ou troca no chat antes da onda 2.** Detalhes em
`.planning/phases/53-motor-de-decisao-integracao/53-CONTEXT.md`, bloco "Gate
53-13", subseção "Esclarecimento do item 4".

1. **Composição da variante estreita.** Um marco salvo sem cotação válida, cuja
   1ª cotação válida já vem cruzada, só conta como gap legítimo (R2 ou gap
   tardio do motor) se valerem três condições:
   - (i) foi salvo antes do início do contínuo daquele pregão;
   - (ii) havia preço de referência no salvamento;
   - (iii) essa referência estava do lado certo.

   Qualquer outro caso avisa e não executa. Motivo: a leitura "só pelo
   instante" faria um stop digitado errado à noite (referência já abaixo)
   vender na abertura; em `off` esse PUT dá 400. A composição só reduz
   execuções, nunca cria execução nova. Alternativa: só a condição (i).
2. **Rearme sem venda retroativa.** Quando a marca é limpa por uma cotação
   válida do lado certo, a vigência do gatilho (`stopCriadaEm`/`alvoCriadaEm`)
   é regravada com o instante dessa cotação. Exceção: a marca pendente que
   satisfaz (i)+(ii)+(iii). Assim o motor não trata o marco como armado antes
   da abertura e não vende no preço de abertura com o mercado já do lado
   certo. Só um cruzamento posterior executa. Bug reproduzido no motor: stop
   28,00, abertura 27,89 e último 28,10 venderiam a 27,89.
3. **Caso legítimo com volta.** Stop salvo à noite, referência do lado certo,
   abertura cruzando o stop e 1ª cotação válida já de volta ao lado certo: o
   motor vende no gap de abertura (R2), a semântica de stop real e a do teste
   T1 da Fase 52. Alternativa: só rearmar, sem vender.
4. **Gap consumido por recusa da política.** Uma decisão de gap (R2 ou gap
   tardio a mercado) recusada por motivo não transitório tem a vigência do
   gatilho regravada com o `as_of` da cotação dessa decisão. Os motivos não
   transitórios são: modo sinalizar ou Modo Estudo, teto diário, teto por
   operação, lastro e R6. Daí em diante, só um cruzamento posterior executa.
   Vale também para a 1ª Ordem montada depois que o lastro libera: o carimbo
   é o `as_of` da 1ª cotação válida sem bloqueio. Recusa transitória
   (transação alheia, banco ocupado) mantém o carimbo, porque é a mesma
   decisão atrasada. Motivo: sem isso, o motor venderia horas depois no preço
   da abertura antiga com o mercado acima do stop. Reproduzido: 27,60 às
   14:00 com o mercado a 29,00. O motor (boris_engine) não muda (H-08).
5. **Idade da referência.** A condição (ii) só vale se `refEm` não for
   anterior ao início do contínuo do último pregão encerrado antes do
   salvamento. Referência mais velha conta como "sem referência" e o caso
   vira lado_errado. Motivo: um cache de dias atrás do lado certo não prova
   que o stop estava armado do lado certo do último fechamento.
6. **Exceção à D-01 (sombra/off).** Com marca "não validado" presente, a
   guarda do ramo legado de A1 grava a marca e, no rearme, também a vigência
   do gatilho do marco limpo. Isso vale em `off` e em `sombra`, só em posição
   com marca, e nunca toca caixa, quantidade nem `history`. Motivo: sem a
   guarda, o legado venderia o marco não validado e uma volta para `on`
   encontraria um carimbo velho. Amplia a regra "sombra nunca toca carteira".
   Alternativa: bloquear a volta `off`→`on` enquanto houver marca e
   replanejar a guarda.

**Confirmação:** quando o Alex responder no chat, o orquestrador acrescenta ao
53-CONTEXT.md, no fim do bloco "Situação", a linha "Confirmação da regra
provisória da D-13 (AAAA-MM-DD): <frase literal do Alex>; itens 1 a 6".
Antes dela, os planos 53-04, 53-05 e 53-09 não executam.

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

**Confirmação, 2026-12-13:** o Alex confirmou os itens 1 a 6 e escolheu a
leitura (A) literal do item 4 revisado (resposta: "A"). No tick em que nasce o
marcador do ticker não há piso, então a R2 e o caso legítimo (item 3) saem no
1º tick válido do ticker. O piso do 1º tick do laço vale só para ticker que o
laço não observava, como o de uma conta inelegível até então. Para isso o
executor guarda, em estado de processo, os tickers que observou. Também entra
o piso de rearme no tick de nascimento: no `limpar_rearme`, a Ordem do mesmo
tick usa max(carimbo, piso, `as_of` da cotação que limpou), só em memória.
Deixam de ser provisórias.

**Regra fora do laço, 2026-12-13.** A resposta literal do Alex foi "P, c1
aceito, c3 ciente". Vale o seguinte:
- **(P)** Fora do laço, o piso é o instante atual. Isso cobre a passada rápida
  do despertar em `on` e o ciclo direto das rotas em `sombra`. Fora do laço não
  há observação, não nasce marcador, a marca só piora e nenhuma decisão de gap
  sai.
- **c1 aceito.** A virada `off`→`on` no mesmo pregão, com marca limpa em `off`,
  pode vender o gap da véspera. O runbook recomenda passar por `off`→`sombra`→`on`.
- **c3 ciente.** Um restart com marcador persistido mantém o piso do marcador.
  O restart sem piso só vale quando não há marcador.

Custos registrados junto, sem troca de regra:
- A 1ª cotação válida sem prova de abertura consome o tick de nascimento, e o
  gap se perde no pregão. Depende da medição D-08.
- Três divergências conhecidas entre `sombra` e `on` na trajetória da marca.

**Confirmação de proveniência, 2026-12-13.** Resposta literal do Alex: "Siga c
as recomendações", à pergunta fechada sobre quatro pontos, todos com
recomendação "sim". Ficam confirmados:
- c2, o piso de rearme no tick de nascimento.
- A gravação do marcador global por ticker também em `sombra`. Isso amplia a
  exceção do item 6 só com esse marcador e nunca toca a carteira.
- O item 5 do gate (H-01 × D-08).
- O item 10 (a) do gate, a exceção de paridade.

**Simplificação da sombra, 2026-12-13 (orquestrador; só restringe).** A
classificação `divergencia_conhecida_marca` sai dos planos. As divergências da
trajetória da marca contam como `nao_explicada`, com a etiqueta informativa
`trajetoria_marca`, e o Alex as revisa antes de virar `on`. A guarda legada da
sombra, fora do laço, não escreve quando o resultado é `gap_legitimo`; só grava
`lado_errado` quando é `lado_errado`, espelhando o on. Motivo: o classificador
gerou um blocker novo em cada uma de três rodadas de revisão. Tirá-lo deixa a
medição da virada mais conservadora e não cria regra nova.

## 2026-12-14 — Fase 53: decisões do planejamento (D-10..D-13) e revisão 1, confirmadas no gate 53-13

Registro da IMPLEMENTAÇÃO (arquivo e função) das decisões D-10 a D-13, que o Alex
confirmou no gate 53-13 antes da onda 2. Este plano (53-12) não confirma nada:
copia a confirmação e diz onde a decisão está no código e como reverter. As
entradas de 2026-12-12 e 2026-12-13 acima ficam intactas (só acréscimo).
Confirmação do gate 53-13 (2026-12-12), resposta literal do Alex no chat:
"aceito as recomendacoes", lida item a item como "confirmado; item 4 → estreita
com adendo; item 5 → padrão; item 10 → (a)", com os itens 9 e 11 no padrão
(`53-CONTEXT.md`, bloco "Gate 53-13").

**Meta do despertar (D-06), precisão.** A entrada de 2026-12-12 diz "meta ≤ 5 s".
Fica precisada, sem reescrevê-la: **até 5 s com o laço ocioso (o tick em
andamento pode atrasar)**. Durante o corpo do tick o pedido espera o fim do tick;
a latência pedido→início vai ao obslog (`agent._passada_rapida`).

1. **D-10 (toast honesto em on). Confirmada no gate 53-13 em 2026-12-12 ("aceito as recomendacoes"; item 1: "confirmado").**
   Com `on`, `/api/cycle`, run-now e o ciclo imediato de buy/sell devolvem
   `acordado: true`, `cicloEmAndamento: true` e `mensagem` honesta; o front já
   trata. Onde: `server/app/main.py` (`_ciclo_com_push`, ramo on; `cycle`/run-now),
   `server/app/despertador.py` (`acordar`). Reverter: `B3_MOTOR_EXECUTOR` off + restart.
   Nota de código: `/api/cycle` em on ainda chama `get_quotes_exclusive` para
   montar `out["quotes"]` (resposta de estado, não execução).
2. **D-11 (push de proteção sem serverEnabled em on). Confirmada no gate 53-13 em 2026-12-12 (item 2: "confirmado").**
   O funil `naoExecutado` (quick 261211-nex) sai também para contas em Modo
   Operador com marcos e sem `serverEnabled`, consequência da H-01. Onde:
   `server/app/executor.py` (`ciclo_a1`; `naoExecutado` só com `par["mode"] == "executar"`),
   `server/app/skill_ref.py` (frases novas). Em off/sombra, funil de hoje. Reverter: env off + restart.
3. **D-12 (cadência de A1, Opção B). Confirmada no gate 53-13 em 2026-12-12 (item 3: "confirmado").**
   A1 roda na cadência `intervalMin` de hoje, sem tick extra e com zero requisição
   nova (D-08/ADR-010). `ultimo_tick_em` passado a `decidir` é a vivacidade GLOBAL
   do laço (kv `motorUltimoTick`, gravado em `agent._gravar_ultimo_tick`, lido em
   `executor_estado.ler_ultimo_tick`), nunca por usuário. A fatia `agente` da brapi
   é medida em sombra antes de reavaliar a Opção A (A1 a cada 300 s).
   Trade-off (D-12): perde a marca atrasada de execuções com `intervalMin` tardio;
   o preço continua seguro (a R1 do motor recusa cotação velha).
4. **D-13 (H-03 × gap legítimo). Confirmada no gate 53-13, item 4, em 2026-12-12 (Alex, "aceito as recomendacoes"): TROCA → variante ESTREITA com adendo.**
   Regra vigente, citada por REFERÊNCIA (não reescrita nem parafraseada aqui):
   DECISIONS.md "Fase 53: regra da D-13 depois do gate 53-13", itens 1, 3, 5 e 6 e
   "Item 4 (revisado, 2026-12-13): piso de armação" (que substitui os itens 2 e 4
   antigos), sobre a composição do bloco "Esclarecimento do item 4" do
   `53-CONTEXT.md`. Confirmada pelo Alex em 2026-12-13, linha
   "Confirmação da regra provisória da D-13" do `53-CONTEXT.md` (resposta literal "A", à pergunta
   "Confirma a regra provisória da D-13 (itens 1-6) com a leitura A ou B para o
   piso de armação?").
   Ficam superados (texto superado preservado nas entradas e no CONTEXT, não vigente): o bloco D-13
   literal de "Decisões provisórias do planejamento" (gap pela referência), a
   leitura só pelo instante do salvamento e o rearme por carimbo regravado (itens
   2 e 4 antigos).
   O que esta entrada acrescenta é só a IMPLEMENTAÇÃO:
   - `executor_estado._composicao_gap` (composição (i)+(ii)+(iii), com a idade da
     referência do item 5) e `executor_estado.revalidar_nao_validado`;
   - piso de armação em `executor_estado.decidir_escopo`, com o marcador global kv
     `motorPisoArmacao` (`executor_estado.piso_de_armacao`, `ler_marcadores`) e o
     1º tick de processo de `executor_estado.registrar_tick`, chamado só pelo laço
     em `agent.scheduler_loop` (a passada rápida não registra tick nem escreve
     `LAST_USER_RUN`); tick identificado por `tick_em` por parâmetro;
   - guarda legada `agent._guarda_marca_nao_validado`, que grava só a marca
     (item 6), nunca carimbo, e só com a sessão no contínuo;
   - leitura (A) do piso de armação, confirmada pelo Alex em 2026-12-13 (resposta
     literal "A"): sem piso no tick de nascimento do marcador do ticker; o piso do
     1º tick do laço vale só para ticker que o laço não observava; fora do laço
     sem gap e sem limpar marca;
   - piso de rearme no tick de nascimento (c2; só em memória), confirmado pelo Alex
     na linha `Confirmação de proveniência da D-13 (2026-12-13)` do `53-CONTEXT.md`
     (resposta literal registrada na linha seguinte).
   Confirmação de proveniência (2026-12-13), resposta literal do Alex à pergunta fechada sobre os quatro pontos:
   "Siga c as recomendações". Ficam confirmados: c2, o marcador global gravado também em sombra (amplia o item 6 só com o marcador, nunca carteira), o item 5 do gate e o item 10 (a) do gate.
   Custos aceitos (sem troca de regra):
   - "stop salvo sem referência fica sem proteção automática até a 1ª cotação válida do lado certo (adendo) ou edição";
   - "recusa transitória (banco ocupado) no tick de nascimento perde o gap; a proteção segue pela R3";
   - "volta off → on no mesmo pregão é restart sem marcador (o off não grava): o gap tardio da Fase 52 vale no 1º tick do processo (laço parado)";
   - "ticker que o laço não observava (ex.: conta que fica elegível às 14:00) não tem gap: só cruzamento posterior executa (R3)";
   - regra do despertar fora do laço, confirmada em 2026-12-13 pela linha `Confirmação da regra fora do laço da D-13` do `53-CONTEXT.md` (resposta literal do Alex "P, c1 aceito, c3 ciente"; opção (P), c1 aceito, c3 ciente; c2 confirmado na linha `Confirmação de proveniência da D-13 (2026-12-13)`): a passada rápida do despertar (PUT, buy/sell, `/api/cycle` em on) é fora do laço; se ela vê primeiro a 1ª cotação válida já cruzada de um stop sem marca, a venda sai pela R3 a mercado (T1: 27,94) e não pela R2 a 27,89 do tick de nascimento; a passada não escreve `LAST_USER_RUN`, então o laço segue rodando a conta na cadência `intervalMin`;
   - "restart com marcador persistido no kv mantém o piso do marcador: só R3 no pregão (a cláusula do restart sem piso vale para o piso do 1º tick, sem marcador)";
   - "conta com intervalMin maior que não está devida no tick de nascimento do marcador encontra o marcador no tick seguinte e só tem R3";
   - "exceção no quotes_getter no 1º tick do processo deixa os tickers da conta não observados: no tick seguinte valem o piso do 1º tick e só a R3 (lado conservador)";
   - "na sombra, o caso legítimo com volta no tick de nascimento (R2 do motor, legado sem rompimento visto) é rotulado nao_explicada por desenho, com a etiqueta trajetoria_marca (Simplificação da sombra, 2026-12-13), e zera a contagem de pregões limpos do critério para on até o Alex revisar a linha";
   - "ida off → on com marca limpa em off: o off não grava marcador, então no 1º tick do processo novo o gap da véspera pode sair a preço de abertura; caminho recomendado: off → sombra → on (custo aceito pelo Alex, c1 aceito em 2026-12-13, sem bloqueio por código)";
   - "a 1ª cotação válida sem prova de abertura (sem open/low/high do dia) consome o tick de nascimento do marcador: se a abertura do dia tinha cruzado o marco, o gap legítimo se perde no pregão e sobra só a R3" (aviso para ciência na pergunta da regra fora do laço, registrado em "Regra fora do laço, 2026-12-13" (Custos registrados junto); depende da medição D-08, gate 53-13 item 9 (c), condição (2) do critério para on);
   - as quatro divergências conhecidas sombra × on na trajetória da marca: gap legítimo com recusa da política ou lastro (o on limpa a marca e a sombra grava `lado_errado` pela guarda legada); gap legítimo que sai ENFILEIRAR (o on limpa a marca e vende pela R3 no tick seguinte, e a sombra fica em `lado_errado`); conta H-01 em `sombra_somente` sem evolução da marca; `/api/cycle` em sombra × `_CYCLE_BUSY` deixando o ticker sem observação no tick. Pela "Simplificação da sombra, 2026-12-13" (citada acima, não reescrita), a linha divergente com marca leva a etiqueta `trajetoria_marca` e, sem rótulo esperado, conta como `nao_explicada`; essas divergências podem não gerar linha; o Alex revisa à mão as linhas `trajetoria_marca` antes da virada e, por sessão, as linhas com rótulos 4 a 9 (`alvo_no_limite`, `gap_abertura`, `r5_lacuna`, `a13_irmas`, `r1_mais_estrita`, `politica_produto`).
   Reverter: trocar qualquer item da regra é replanejamento; desligar = `B3_MOTOR_EXECUTOR` off + restart.
5. **H-01 × D-08 (item 5 do gate). Confirmado no gate 53-13 em 2026-12-12 (padrão) e de forma específica em 2026-12-13 ("Siga c as recomendações").**
   No tick, contas H-01 (sem `serverEnabled`) usam SÓ cotação de cache
   (`candle_provider.peek_quote`, sem rede, sem snapshot, sem catraca no tick):
   `agent._ciclo_contas_h01`, `agent._quotes_so_cache`, `agent.list_contas_protecao_h01`.
   Conta sem cache ou com cache velho não é decidida naquele tick e fica em
   silêncio (só obslog, linha `motor h01 tick`); no despertar o ciclo completo
   roda como hoje. Zero requisição nova vale literalmente (D-08, sem
   reinterpretação). Reverter: env off + restart.
6. **Exclusão de A2 no tick H-01 (item 7 do gate; D-04, Fase 3).** `somente_protecao=True` pula stop/alvo de opção legada (A2) dessas contas no tick; no despertar roda como hoje. Aviso "Operador desligado" (`list_protecao_sem_operador`) mantido como hoje em todos os modos (item 6 do gate).
7. **Abertura da véspera (item 9 do gate, revisão 2).** Filtro heurístico pela
   vela diária do pregão anterior no `candle_cache` (`executor_estado.vela_do_pregao_anterior`;
   só cache, não age sem vela); gap do motor (não barrado por política) sem
   rompimento visto pelo legado é sempre `nao_explicada` na sombra
   (`motor_sombra.comparar`); e a medição D-08 (open/low/high do dia corrente nos
   20 min iniciais, assinada pelo Alex) é condição do critério para on
   (`docs/OPERACAO-motor-executor.md`).
8. **Paridade dos campos só do servidor (item 10 do gate = (a), exceção aprovada em 2026-12-12; confirmada de forma específica em 2026-12-13, "Siga c as recomendações").**
   Comentário de exceção em `server/app/store.py` e guardião estático
   `web/tests/test_motor_campos_servidor.mjs` (53-04). Itens 5, 9 e 11 do gate
   confirmados no padrão (item 11: push `falha_interna`, "Sinal do agente" 1×/dia
   para conta sem `serverEnabled` e aviso de marco não validado, os três incluídos).
9. **Critério H-01 para on (revisão 4, W-e):** nas 2 sessões de sombra, ≥1 linha
   obslog `motor h01 tick` com `decidiu` ≥ 1, ou registro assinado do Alex de que
   H-01 fica sem efeito no tick.

Limitações de implementação encontradas na execução (2026-12-14), sem troca de
regra: `pending_orders.py` (~198-207) cria posição nova sem
`posicaoId`/marcos/carimbo (em on a posição não tem Ordem até o usuário gravar um
marco por `store.set_position`; recompra no mesmo dia por esse caminho não ganha
nonce novo e a chave R8 pode coincidir com a de uma venda anterior do mesmo
ticker), não corrigido na Fase 53 e fica como pendência de plano próprio; marca
`marcoNaoValidado` malformada (não dict) bloqueia a venda e repete o aviso até o
usuário regravar o marco (`store.atualizar_marca_nao_validado` devolve False);
o laço do agente não tem `try/finally` no corpo do tick (guardiões de fonte
proíbem reindentar), então cancelar no meio do tick deixa o registro do
despertador velho até o próximo `registrar`.

## "Gerar versão" após o deploy da Fase 53 (2026-12-14) — sem execução, pendente do Alex

Pedido ambíguo ("gerar versao") e sessão autônoma, sem como perguntar. Os três
esquemas de versão do CLAUDE.md foram avaliados:
- (2) `BUILD_ID`/`SERVER_BUILD_ID`: JÁ gerado (`F10-20261214-01`, em produção
  desde 2026-12-15 01:53 UTC, conferido em `/api/health`). Nada a fazer.
- (1) tag git `vX.Y`: só ao fechar milestone. O milestone v2.0 segue aberto no
  STATE.md (Fase 53 com itens humanos do `on` pendentes) e a última tag é `v1.9`.
  Cortar `v2.0` agora seria decidir o fechamento do milestone — NÃO executado.
- (3) versão pública (`package.json` ×3 + `MARKETING_VERSION`, hoje 2.0.0): cadência
  do Alex, ligada à App Store — NÃO executado.
**Resolvido (2026-12-14):** Alex escolheu tag de milestone; `v2.0` cortada localmente em `49d18b73` (anotada). Push da tag é do Alex. Versão pública (3) segue sem execução.
