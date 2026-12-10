---
quick_id: 261209-psh
status: complete
commits: [2420cba2, 541be62e, af48021f, 0d72a6ea, aea858e6, 43ac0cd5, 24b9c5d9]
---
# Summary — push entregue e sincronia do Operador (A4–A8 + M1–M3)

- A5/A6 (2420cba2): `push.send_to_user` grava histórico também sem APNs/sem aparelho;
  `main._notify_push` (módulo) devolve o diagnóstico e, com sent==0, grava warn no Diário
  + log; `agent.push_eventos_executados` é o funil único (laço, /api/cycle, imediato,
  run-now via `main._ciclo_com_push`); `PUSH_FAIL_TODAY` conta entrega zero.
- A7 (541be62e): `allocPct` em SERVER_KEYS + guardião "toda chave de agent_params".
- A4 (af48021f): registro silencioso do token no boot logado (checkPermissions).
- M1/M2/M3 (0d72a6ea): `reconciliarOperador` (pura) no getState logado, com guarda de
  corrida; putConfig reverte o local se o servidor recusa.
- A8 (aea858e6): banner por modo (skill_ref.PROTECAO_SEM_OPERADOR ↔ copy.js) na Home e
  no Operador.

- Guardião qa46 (43ac0cd5) reancorado no funil `_avisar`, com nota.
- Revisão (24b9c5d9): `/api/cycle` dispara o funil em task solta (não espera APNs);
  warn no Diário só para kind operador/ordem (Radar fica no histórico + log).

Verificação real:
- Suíte canônica (`scripts/executar.sh --testes`): backend 2 failed, 3983 passed,
  5 skipped, 3 xfailed (44:56). Falhas: collar sem mercado (conhecida, ordem/rede;
  passa isolada) e qa46 (guardião de fonte quebrado por esta mudança, corrigido
  em 43ac0cd5). O script morre antes da metade web quando o backend falha.
- Web: 243 `.mjs` rodados como o script roda (`cd web && node tests/x.mjs`), 0 falhas.
- Após a revisão: 553 pytest de push/agente/ciclo verdes; `vite build` ok
  (`--configLoader runner`, saída em $TMPDIR — sandbox não grava em node_modules).

Limitações: banner/registro de push não verificados em aparelho; M1 adota o appMode do
servidor (servidor é autoridade), sem aviso na UI — o app pode virar Estudo no boot em silêncio.
M2 reverte TODOS os campos que subiriam (appMode, operadorTermo, initialBudget, notif,
descoberto*): edição de orçamento offline volta ao valor anterior.
Fronteira com a sessão fix-cotacao: ver nota em side-session-notes.
