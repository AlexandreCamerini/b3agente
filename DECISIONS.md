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
