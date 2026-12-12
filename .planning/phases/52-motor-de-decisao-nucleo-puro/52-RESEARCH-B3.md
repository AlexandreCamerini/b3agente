# 52-RESEARCH-B3 — Regras oficiais da B3 para o ADR-028

Pesquisa em 2026-12-12. Só fonte oficial (b3.com.br / sistemasweb.b3.com.br). PDFs baixados e lidos por `pdftotext`; trechos abaixo são paráfrase curta. Itens sem fonte oficial lida estão marcados **[a confirmar]**.

Achado estrutural que muda o ADR: **a grade horária da B3 muda duas vezes por ano acompanhando o horário de verão dos EUA** (a B3 não tem DST próprio). O motor não pode ter horário fixo; precisa de grade por data.

## 1. Horários do mercado à vista de ações

### 1.1 Grade vigente hoje (EUA fora do horário de verão): de 03/11/2026 até o próximo ofício de março/2027
Fonte: Ofício Circular 055/2026-VNC, 29/10/2026, "Novos horários de negociação", Anexos 2 e 3 (revoga e substitui integralmente o OC 050/2026-VNC de 13/10/2026).
URL: https://www.b3.com.br/data/files/BE/16/C1/59/2F881A10F75B881AAC094EA8/OC%20055-2026-VNC%20NOVOS%20HORARIOS%20DE%20NEGOCIACAO_PT.pdf

Mercado à vista, fracionário, balcão organizado e fundos (Anexo 2, vigente a partir de 03/11/2026):
- 09:30-09:45 cancelamento de ofertas
- 09:45-10:00 pré-abertura (leilão/call de abertura)
- 10:00-17:55 negociação contínua
- 17:55-18:00 call de fechamento
- 18:25-18:45 cancelamento de ofertas
- After-market: nenhum em dia comum. O ofício diz que não há after-market para ações, exceto no vencimento de opções (Anexo 3).
- Correções de operações até 19h (20h no dia de vencimento de opções).

Variações por produto (mesma tabela): BDR não patrocinado call até 18:05; opções e ETFs de renda variável call até 18:15 (ETFs: pré-abertura até 10:05); grandes lotes 10:00-17:55 sem call; termo 10:00-18:25.

Dia de vencimento de opções (Anexo 3, mesma grade): à vista com cancelamento 18:25-19:10, after-market (negociação) 19:25-19:40, cancelamento 19:45-20:00.

### 1.2 Grade de verão dos EUA (09/03/2026 a 02/11/2026)
Fonte: Ofício Circular 005/2026-PRE, 24/02/2026 (revogado pelo OC 050/2026-VNC), Anexo 3.
URL: https://www.b3.com.br/data/files/E3/B2/C2/12/BC09C910F37907C9AC094EA8/OC%20005-2026%20PRE%20NOVOS%20HORARIOS%20DE%20NEGOCIACAO_PT.pdf
- Pré-abertura 09:45-10:00; negociação 10:00-16:55; call de fechamento 16:55-17:00.
- After-market diário no à vista (inclui lote fracionário): 17:30-18:00, com cancelamento de ofertas 17:25-17:30 e 18:25-18:45. Opções ficam fora do after-market.
- Vencimento de opções: after-market 18:25-18:40.
- Ou seja, no verão americano o pregão regular fecha 55 min mais cedo e existe after-market todo dia.

### 1.3 Mudança no horário de verão dos EUA: confirmado, e é a regra
Fonte: OC 055/2026-VNC (texto de abertura) e OC 005/2026-PRE: grades ajustadas pelo fim (01/11/2026) e início (08/03/2026) do horário de verão nos EUA; entrada em vigor na segunda/terça seguinte.
- 2027: início do DST dos EUA é 14/03/2027 (segundo domingo de março, regra do calendário americano, não fonte B3). A grade de verão de 2027 **[a confirmar]**: depende de ofício B3 ainda não publicado; premissa do motor = mesma estrutura de 2026 (fechamento 16:55/17:00 e after-market 17:30-18:00 a partir de segunda-feira seguinte ao início do DST).
- A página institucional https://www.b3.com.br/pt_br/solucoes/plataformas/puma-trading-system/para-participantes-e-traders/horario-de-negociacao/acoes/ (sem data/versão visível) bate com o OC 055 nos horários de pregão, vencimento e exercício. Mesmo assim usar o OC (datado) como fonte.

### 1.4 Grade do calendário institucional 2026
O PDF https://content.b3.com.br/wp-content/uploads/2026/01/Calendario-B3-2026.pdf foi citado em busca, mas **não foi lido** por mim; não usar como fonte. **[a confirmar]**

## 2. Pregões especiais

### 2.1 Quarta-feira de Cinzas
Fontes: OC 054/2025-VNC, 04/12/2025 (revogado pelo OC 003/2026-VNC, 08/01/2026, errata só de um feriado norte-americano; Anexo 2 mantido) e OC 057/2026-VNC, 17/11/2026 (calendário 2027).
URLs:
- https://b3.com.br/data/files/FC/55/3B/12/7FE9B9109B5E99B9AC094EA8/OC%20003-2026-VNC%20ERRATA_CALENDARIO%20DE%20FERIADOS%20EM%202026%20E%20FUNCIONAMENTO%20DA%20B3%20EM%2018022026%20QUARTAFEIRA%20DE%20CINZAS_PT.pdf
- https://www.b3.com.br/data/files/30/44/54/98/ECAE1A108E6A2C1AAC094EA8/OC%20057-2026-VNC%20CALENDARIO%20DE%20FERIADOS%20EM%202027%20E%20FUNCIONAMENTO%20DA%20B3%20EM%2010022027%20QUARTAFEIRA%20DE%20CINZAS_PT.pdf

Datas: 18/02/2026 e 10/02/2027. Há pregão com horário especial (mercado de bolsa, renda variável):
- 12:30-12:45 cancelamento de ofertas
- 12:45-13:00 pré-abertura/call de abertura (ETFs até 13:05)
- 13:00-17:55 sessão contínua
- 17:55-18:00 call de fechamento do à vista (opções/ETFs até 18:15; BDR não patrocinado até 18:05)
- Termo 13:00-18:25
Ou seja: só a abertura é adiada (13h), o fechamento é o normal.

### 2.2 24/12 e 31/12
Mesmos ofícios (calendários 2026 e 2027): **não há sessão de negociação** em 24/12 e 31/12 (2026: quinta-feira; 2027: sexta-feira). Ficam só processos de pós-negociação/balcão sem contraparte central e Câmara de Câmbio (OC 054/2025 e OC 057/2026, Anexo 1). Complemento operacional de balcão: OC 025/2026-VPE (não lido; [a confirmar] se precisar).

### 2.3 Outros
- Feriados nacionais: sem pregão; a lista completa está no Anexo 1 de cada ofício (2026: OC 003/2026-VNC; 2027: OC 057/2026-VNC). O motor deve consumir esse anexo como tabela de datas, não calcular feriado.
- Véspera/dia de feriado americano afeta só derivativos/operações estruturadas (OC 003/2026, Quadro D), não o à vista de ações. Mesmo assim anotar.
- A B3 se reserva o direito de alterar o calendário mediante comunicação (texto dos ofícios). O motor precisa aceitar override.

## 3. Opções sobre ações

### 3.1 Data de vencimento
- Terceira sexta-feira do mês; se não houver pregão, vence no pregão útil imediatamente anterior. Fontes: página https://www.b3.com.br/pt_br/produtos-e-servicos/negociacao/renda-variavel/opcoes-sobre-acoes.htm e material "Exercício Automático de Opções sobre Ações - o que muda" (vigente desde maio/2021): https://www.b3.com.br/data/files/82/A3/50/AE/816D87107016CC87AC094EA8/Exercicio%20Automatico%20de%20Opcoes%20-%20O%20que%20muda.pdf
- Semanais: vencem nas sextas, exceto a terceira (dado de busca; **[a confirmar]** no documento oficial das semanais: https://www.b3.com.br/pt_br/produtos-e-servicos/negociacao/renda-variavel/opcoes-semanais-sobre-acoes.htm).

### 3.2 Estilo
Fonte: Manual de Procedimentos Operacionais de Negociação da B3, 16/06/2025, itens 3.2.5 e série de opções sobre ações (pp. 145-149). URL: https://sistemasweb.b3.com.br/normativos/MANUAL_DE_PROCEDIMENTOS_OPERACIONAIS_DE_NEGOCIACAO_DA_B3-16062025.pdf
- Calls sobre ações, BDRs e ETFs: americanas ou europeias. Puts: apenas europeias. Índices (Ibovespa, IBrX-50): apenas europeias.
- Americana: exercício manual a partir do pregão seguinte à aquisição até o vencimento (no vencimento, opção adquirida no próprio dia pode ser exercida no dia). Europeia: só no vencimento. Quem não exerce perde o direito.
- Como identificar o estilo pela série (letra do código/ticker): **[a confirmar]** nesta pesquisa; o estilo é dado cadastral do contrato, não deduzível só do ticker pelo motor. Tratar como campo obrigatório da série.

### 3.3 Exercício manual (limite no dia do vencimento) e automático
Fonte: OC 055/2026-VNC, Anexo 3 (grade de inverno americano, vigente hoje).
- Manual antes do vencimento: 10:00-17:00.
- Manual no vencimento: 10:00-15:45.
- Negociação das séries vincendas no dia do vencimento: encerra 16:45 (OC 055, nota 2 do Anexo 2); alocação de negócios nessas séries até 17:45.
- Arquivo de posições IMBARQ: 18:15.
- Contrary exercise: 18:15-19:15.
- Exercício automático: a partir de 19:15.
- Grade de verão dos EUA (OC 005/2026-PRE, Anexo 4): manual 10:00-16:00 antes e 10:00-14:45 no vencimento; contrary 17:15-18:15; automático 18:15; séries vincendas encerram 15:45.

### 3.4 Critério do exercício automático
- OC 055/2026-VNC, Anexo 3, nota 1: call é exercida se o preço de referência do ativo-objeto no à vista for maior que o strike; put se for menor, desde que não haja contrary exercise.
- Contrary exercise: o titular pode pedir não exercer uma opção dentro do dinheiro, ou pedir exercício de uma fora do dinheiro "respeitando a variação percentual permitida" (OC 055). O valor dessa variação percentual **[a confirmar]**: não consta nos documentos lidos.
- Valor mínimo: o material de 2021 diz que só são exercidas automaticamente opções com ao menos R$ 0,01 de lucro sobre o fechamento do ativo, tendo o preço de fechamento como referência. Esse material é de 2021; o OC 055/2026 não repete o centavo, só fala "superior/inferior". Tratar R$ 0,01 como regra de 2021, **[a confirmar]** se segue vigente. Não há percentual mínimo em nenhum documento lido.
- Quem pode recusar: só o titular, via contrary exercise pela corretora com vínculo de exercício. Sem contrary, a opção dentro do dinheiro é exercida (ver material 2021). Opção sem valor (fora ou no dinheiro) expira, salvo contrary exercise pedindo exercício.
- Liquidação do exercício no à vista em D+2 (material 2021, "D+2"); **[a confirmar]** se o ciclo ainda é D+2 em 2026.
- Titular não consegue exercer só se o exercício violar o túnel de rejeição tipo 3 (preço do ativo-objeto fora de faixa), Manual 16/06/2025, item 7.3.

## 4. Leilões de volatilidade e túneis (efeito na execução)

Fonte: Manual de Procedimentos Operacionais de Negociação da B3, 16/06/2025 (acima), itens 6.1 a 6.3 e 7.
- Existem túneis de rejeição (rejeitam ofertas fora da faixa), túneis de leilão e túnel de proteção durante leilão e call. A operação que viola o túnel de leilão faz o ativo ir a leilão.
- Durante leilão não há negociação contínua: ofertas fixam preço teórico, executam só no encerramento, e o leilão se prorroga a cada mudança de preço/quantidade teórica. Ofertas stop não podem ser registradas durante leilão (item de ofertas stop).
- Os percentuais e a duração por ativo ficam em parâmetros no site da B3, não no manual: **[a confirmar]**. Os números de 2020 (1,5%, 3%, 8,5% e leilão de 5 min) vieram de resumo de busca de um PDF de 2020 e **não** foram verificados; não usar no ADR.
- Para o ADR: simulador deve tratar leilão de volatilidade como estado de mercado "sem execução contínua"; não simular preço de execução enquanto o dado de fonte indicar leilão. A fonte de dados do projeto (brapi/Yahoo) provavelmente não expõe o estado; impedir execução ou marcar como incerto é a opção coerente com o princípio 4 do CLAUDE.md. A decisão fica com o ADR.
- Circuit breaker do Ibovespa (queda de 10% ou mais) aparece como mecanismo separado no manual de 2025; mecânica exata **[a confirmar]** (item não lido por inteiro).
- O CE 050/2026-VNC (10/09/2026) sobre túneis de preço médio é só de derivativos; irrelevante para ações.

## 5. Lacunas explícitas
1. Grade de verão americano de 2027 (publicação futura da B3).
2. Percentual permitido do contrary exercise; se R$ 0,01 segue vigente; ciclo de liquidação do exercício.
3. Como o estilo (americano/europeu) se identifica por série.
4. Parâmetros numéricos dos leilões de volatilidade por ativo.
5. Calendário-B3-2026.pdf e OC 025/2026-VPE não lidos.
6. Opções semanais: regra de vencimento não lida no documento oficial.
7. A página institucional de horários não tem data visível; usar o OC.
