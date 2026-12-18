# PENDENTES-ALEX (só o Alex pode fazer)

- [ ] Push/merge das branches de frente na main (a criar PR em rascunho quando houver rede).
- [ ] Suíte canônica completa fora do sandbox: `bash scripts/executar.sh --testes` antes de qualquer merge.
- [ ] Remover env `B3_MOTOR_MAX_IDADE_COTACAO_S` do Railway (fora do pregão).
- [ ] UAT da Fase 53 para virar `on` (2 pregões em sombra revisados, D-08 assinada, H-01).
- [ ] Apagar `server/tests/_dbg.py` na great-bhabha (vazio, não versionado).
- [ ] Decidir se o front passa a ler `truncada`/`avisoTruncada` (serverStore↔deviceStore, App.jsx) e se sobe max_tokens da N2 1800→2400 (docs/analise-max-tokens-2026-12-18.md; preço de memória, conferir).
- [ ] Confirmar `serverEnabled` da conta de produção (se true, H-01 nunca loga por desenho; fechar item 4 do runbook com "H-01 sem efeito" assinado). Ver docs/diagnostico-motor-2026-12-18.md.
