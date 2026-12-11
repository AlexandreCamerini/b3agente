# DECISIONS

## 2026-12-03 — Distribuição iOS via Firebase App Distribution

- Pedido: gerar o app e distribuir via Firebase.
- Achado: a conta Firebase logada tem 4 projetos (Ajuda Perto, Bora, ChegAi, Repost); nenhum é do Boris+. Não há `GoogleService-Info.plist` nem App ID no repo. `web/ios/` não existe neste worktree (gitignored).
- Decisão (conservadora/reversível): NÃO criar projeto/app Firebase, NÃO convidar testadores e NÃO enviar build. Entregue `scripts/firebase-distribuir.sh` pronto para rodar, com `FIREBASE_APP_ID` e `FIREBASE_TESTERS` por env.
- Execução (2026-12-03): `instalar-iphone.sh --no-open` gerou `web/ios` (build 37, bundle F10-20261203-01); `firebase-distribuir.sh --so-gerar` arquivou OK (`build/firebase/App.xcarchive`) mas o export Ad Hoc FALHOU: "No Accounts" no Xcode (sem conta Apple logada) e o perfil "iOS Team Ad Hoc Provisioning Profile: com.alexandrecamerini.bolsia" não inclui o certificado "Apple Distribution: ALEXANDRE CAMERINI MAGALHAES (LC65399YC9)". Corrigir: Xcode > Settings > Accounts (logar) e regenerar/baixar o perfil Ad Hoc com o certificado atual e os UDIDs.
- Firebase resolvido pelo dono: projeto "Boris" (`boris-2a8e5`, nº 589035563506), app iOS "Boris+" com App ID `1:589035563506:ios:47cd3c3802eb24a59e636b` (confirmado por `firebase apps:list`). Testador: o próprio dono (e-mail informado no chat). Resta só o export Ad Hoc (conta Xcode + perfil).
- Pendente (precisa do dono): (1) projeto Firebase + app iOS `com.alexandrecamerini.bolsia` e o App ID; (2) e-mails dos testadores; (3) UDIDs dos aparelhos no perfil Ad Hoc (team LC65399YC9); (4) `bash scripts/instalar-iphone.sh` para gerar `web/ios` com o bundle F10-20261203-01.
