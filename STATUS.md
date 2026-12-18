# STATUS — modo contínuo (início 2026-12-18 15:55 BRT, fim 2026-12-21 08:00 BRT)

Base: origin/main fbfae6ed (PR #84, build F10-20261217-01). Integração: branch `claude/competent-bouman-272f7b`.
Sem push/merge/deploy/segredo: ver PENDENTES-ALEX.md. Premissas: PREMISSAS.md.

| Frente | Escopo | Estado | Testes | Próximo |
|---|---|---|---|---|
| F1 | IN-01 retenção execucoes_sombra + IN-04 invariante | INTEGRADA (cherry-pick de b7a81e17) | 13 novos + 629 alvo verdes | - |
| F2 | IN-03 tolerância marco_igual (+ espelho deviceStore) + IN-02 ORDER_LOCK nos mutadores triviais | INTEGRADA (8c1783a0) | 8 novos; 96 alvo verdes; .mjs campos_servidor ok | test_marcos_stores.mjs e vite build só fora do sandbox |
| F3 | max_tokens das análises: flag truncada + aviso (aditivo) | INTEGRADA (cherry-pick de b22483b3) | 7 novos + 85 alvo verdes | front não lê truncada/avisoTruncada ainda (paridade stores); ver PENDENTES |
| F4 | Diagnóstico h01 / D-08 / lastro | INTEGRADA (51f9dd70, só docs) | n/a | F5 aplica heartbeat + log D-08 enriquecido; lastro = por desenho (D-09), sem ação |
| F5 | Observabilidade: heartbeat h01, log D-08, qty/qtyTravada no lastro | INTEGRADA (0e5bfd02) | 8 novos; 624 test_motor_* verdes | - |
| F6 | C-29 scripts/cobertura.sh + docs/COBERTURA.md | INTEGRADA (773668e5) | 3 novos verdes; % NÃO medido (coverage ausente no venv, sem rede) | Alex: pip install -r server/requirements.txt e bash scripts/cobertura.sh --rapido |
| F7 | marcoNaoValidado malformado (store.marcas_validas, fail-closed curável) | INTEGRADA (006f3d12) | 45 novos; 878 alvo verdes | mais restritivo que antes, nunca executa mais cedo; campo inteiro não-dict bloqueia stop e alvo até revalidar |

## Fechamento (2026-12-18 ~16:50 BRT)
Backlog sem dependência do Alex esgotado. Integrados F1..F7 (commits em `git log fbfae6ed..HEAD`).
Verificação no sandbox: 878 testes alvo verdes (test_motor_*, test_marco*, retenção, truncada, kpi); suíte ampla do backend interrompida aos ~26% pelo limite de tempo (Yahoo/brapi negados), sem falha até ali. Suíte canônica completa NÃO rodada (PENDENTES-ALEX).
Worktrees agent-* de subagentes seguem em .claude/worktrees (remoção bloqueada no sandbox): `git worktree remove` pelo Alex.
Próximo: o que sobrar depende do Alex (ver PENDENTES-ALEX.md).
