---
phase: 53-motor-de-decisao-integracao
verified: 2026-12-14T00:00:00Z
status: human_needed
score: 21/21 requisitos (H-01..H-08, D-01..D-13) verificados no código; 4 itens humanos pendentes
re_verification: false
human_verification:
  - test: "Suíte canônica `bash scripts/executar.sh --testes` (pytest completo + web/tests/*.mjs), fora do sandbox"
    expected: "verde nas duas suítes (inclui arquivos de rede excluídos aqui: test_fase3_operador, test_agent, test_agente_sem_cotacao, test_push_payload, test_opcoes_collar_rota)"
    why_human: "exige rede (Yahoo) fora do sandbox; ainda PENDENTE"
  - test: "Sombra rodando por >= 2 pregões em produção/staging"
    expected: "execucoes_sombra com divergências rotuladas e explicadas; nenhuma escrita em carteira"
    why_human: "pré-condição do runbook para ligar `on`; só observável em operação real"
  - test: "Medição D-08 de abertura assinada pelo Alex"
    expected: "assinatura e data do Alex na medição (motor_sombra / runbook)"
    why_human: "gate 53-13 item 9: ligar `on` exige a assinatura"
  - test: "Registro do comportamento de restart do Railway (runbook docs/OPERACAO-motor-executor.md)"
    expected: "registro de que o laço/despertador retomam após restart sem execução duplicada (idempotência)"
    why_human: "pré-condição do runbook; só observável no Railway"
---

# Phase 53: Motor de Decisão — Fase 2: integração — Relatório de Verificação

**Goal:** loop do agente no servidor como executor único via `boris_engine.decidir`, `executor.aplicar` transacional e idempotente, gatilhos HTTP só acordam o laço, PUT /api/position valida+persiste (R4→422, <1 s), venda de stop/alvo em `on` só por `executor.aplicar` (espião + grep nominal), legado atrás de `modo != on`.
**Status:** human_needed (nenhum gap de código encontrado; restam pré-condições operacionais)
**Re-verification:** não (verificação inicial)

## Evidência (independente do SUMMARY)

| Verdade | Status | Evidência |
|---|---|---|
| Executor único (D-03) | VERIFICADO | `server/app/executor.py:51 aplicar`, bloco sob `store.ORDER_LOCK`; `agent.py:1701/1905` desvia `on` antes de `store.sell` (agent.py:1818, legado mantido). `tests/test_motor_unico_executor.py`: espião em `store.sell` + guardião AST com lista nominal de 19 sítios |
| Gatilhos HTTP só acordam (D-06) | VERIFICADO | `main.py:3364, 5750 despertador.acordar`; `agent.py:2195-2262` passada rápida por `asyncio.wait_for(evento.wait())`; `test_motor_despertador`, `test_motor_scheduler`, `test_motor_rotas_on` |
| PUT valida e persiste, sem rede (D-07/H-03/H-04) | VERIFICADO | `main.py:3316`; `test_put_on_lado_errado_422` (422) e asserção `perf_counter < 1.0` (test_motor_rotas_on.py:387-389) |
| Válvula off/sombra/on (D-01/D-02) | VERIFICADO | `motor_insumos.modo()` lida ao vivo; `agent.py:1509` lê uma vez por ciclo; `test_motor_off_equivalencia` (golden), `test_motor_ciclo_sombra`, `test_motor_sombra` |
| Cotação carimbada, H-02, idempotência | VERIFICADO | `executor_estado`, `db.execucoes` NOT NULL; `test_motor_db_transacao`, `test_motor_executor_aplicar`, `test_motor_cotacao_cache` |
| Calendário H-05, corte H-06 | VERIFICADO | `calendario_pregao.py`; `test_motor_calendario_h05`, `test_pregao_calendario` |
| D-08 sem requisição nova; D-09 opções; D-13 estreita; D-10..D-12 | VERIFICADO | `peek_quote`/`peek_referencia`; `test_motor_revalidacao_d13`, `test_motor_executor_estado`, `test_motor_provas`, `test_motor_replay_loop`; paridade `web/tests/test_motor_campos_servidor.mjs` e `test_api_parity.mjs` OK |
| Docs (53-12) | VERIFICADO | `DECISIONS.md` (2026-12-12/14), `docs/OPERACAO-motor-executor.md`, notas em CLAUDE.md após aval do Alex |
| Gate 53-13 | VERIFICADO | 53-13-SUMMARY + seção "Gate 53-13" no 53-CONTEXT.md, 11 itens, anterior às ondas de código |

### Testes executados
`server/.venv/bin/python -m pytest tests/test_motor_*.py tests/test_pregao_calendario.py tests/test_opcoes_motor.py tests/test_marcos_rotas.py` -> 684 passed, 1 skipped. `web/tests/test_motor_campos_servidor.mjs` e `test_api_parity.mjs` OK.

### Requisitos (cruzamento PLAN frontmatter x CONTEXT)
União dos `requirements:` dos 13 planos = H-01..H-08 e D-01..D-13 (21 IDs), idêntica à lista do ROADMAP. REQUIREMENTS.md não define H-/D- desta fase (definidos em DECISIONS.md e 53-CONTEXT.md). Nenhum órfão. Todos satisfeitos conforme evidência acima.

### Anti-padrões
TBD/FIXME/XXX nos módulos novos (executor, executor_estado, motor_sombra, motor_insumos, despertador, calendario_pregao): nenhum. `server/.coverage` untracked é artefato local, não faz parte da fase.

### Observações (não bloqueiam)
- ROADMAP lista os checkboxes dos planos como `[ ]`; só bookkeeping.
- Legado de A1 permanece por design (D-03), limpeza pós-virada.
- Não executei `npx vite build` (fase só adicionou um teste .mjs em web/).

## Itens humanos
1. Suíte canônica fora do sandbox (pendente).
2. Sombra >= 2 pregões.
3. Medição D-08 de abertura assinada pelo Alex.
4. Registro do comportamento de restart no Railway.

_Verifier: Claude (gsd-verifier)_
