# PREMISSAS (modo contínuo, 2026-12-18)

1. Backlog = pendências já registradas no repo: IN-01..IN-04 do 53-REVIEW, marcoNaoValidado malformado, max_tokens das análises, diagnósticos de produção (h01, D-08, lastro), REPORT-01 C-10/C-17/C-29. UAT/on/publicação dependem do Alex.
2. Esta worktree estava na base Fase 52; foi avançada por ff para origin/main (fbfae6ed). As mudanças locais de kpi eram idênticas à main e foram descartadas.
3. Subagentes Sonnet em worktrees isoladas; um commit local por frente; integração por cherry-pick/merge na branch `claude/competent-bouman-272f7b`. Opus (esta sessão) só revisa e integra.
4. Sem rede no sandbox: testes alvo apenas; suíte canônica completa exige terminal do Alex (PENDENTES-ALEX).
5. Guardião de teste só muda com nota datada de reversão deliberada; golden do off nunca regerado.
