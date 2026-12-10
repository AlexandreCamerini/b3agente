---
quick_id: 261209-psh
status: complete
---
# Push entregue e sincronia do Operador (auditoria 2026-12-09, A4–A8 + M1–M3)

Fonte: `docs/AUDITORIA-disparo-ordens-2026-12-09.md` (worktree wonderful-fermat, não commitado).

## Tarefas
1. A5 — `push.send_to_user` registra histórico também nos retornos antecipados
   (não configurado / sem aparelho). `main._notify_push` (módulo) devolve o
   diagnóstico; `sent==0` → warn no Diário + `agent._registrar_push_falho` + log.
   Espião que devolve `None` = desconhecido, não conta falha.
2. A6 — `agent.push_eventos_executados` (helper único, substitui o bloco inline
   do scheduler); `/api/cycle`, ciclo imediato e run-now passam por
   `main._ciclo_com_push`.
3. A7 — `allocPct` em `SERVER_KEYS` (deviceStore) + guardião de chaves lidas por
   `agent_params`.
4. A4 — registro automático do token no boot logado se permissão já concedida
   (`checkPermissions`, nunca `requestPermissions`).
5. A8 — banner `minhaProtecaoSemOperador` (Home + Operador), frase em `skill_ref`/`copy.js`.
6. M1–M3 — reconciliar appMode/agent com o servidor no getState logado; gravar
   local só após `putConfig` ok.

## Critérios de aceite
- pytest novos verdes; `web/tests` novos verdes; `npx vite build` ok;
- suíte canônica rodada uma vez no fim;
- fronteira com sessão `fix-cotacao`: em `agent.py` só a faixa de métricas de push
  e a troca mínima do bloco de push do laço.
