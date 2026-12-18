# STATUS — modo contínuo (início 2026-12-18 15:55 BRT, fim 2026-12-21 08:00 BRT)

Base: origin/main fbfae6ed (PR #84, build F10-20261217-01). Integração: branch `claude/competent-bouman-272f7b`.
Sem push/merge/deploy/segredo: ver PENDENTES-ALEX.md. Premissas: PREMISSAS.md.

| Frente | Escopo | Estado | Testes | Próximo |
|---|---|---|---|---|
| F1 | IN-01 retenção execucoes_sombra + IN-04 invariante | INTEGRADA (cherry-pick de b7a81e17) | 13 novos + 629 alvo verdes | - |
| F2 | IN-03 tolerância em `_position_on` + IN-02 auditoria de mutadores sem ORDER_LOCK | em andamento | – | revisar e integrar |
| F3 | max_tokens das análises: flag truncada + aviso (aditivo) | INTEGRADA (cherry-pick de b22483b3) | 7 novos + 85 alvo verdes | front não lê truncada/avisoTruncada ainda (paridade stores); ver PENDENTES |
| F4 | Diagnóstico (só leitura): `motor h01 tick` ausente, D-08 abertura None, bloqueio `lastro` | em andamento | – | relatório em docs/diagnostico-motor-2026-12-18.md |
