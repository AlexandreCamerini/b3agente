---
phase: 53-motor-de-decisao-integracao
plan: 07
subsystem: rotas-http
tags: [despertador, main, put-position, d-06, d-07, d-10, d-13]
requires: [53-02, 53-03, 53-04]
provides: [despertador (acordar/registrar/drenar/reenfileirar), ramo on de _ciclo_com_push/cycle/run-now, PUT /api/position em on]
key-files:
  created: [server/app/despertador.py, server/tests/test_motor_despertador.py, server/tests/test_motor_rotas_on.py]
  modified: [server/app/main.py, server/tests/test_marcos_rotas.py]
requirements-completed: [H-03, H-04, H-07, D-06, D-07, D-10, D-13]
completed: 2026-12-14
---

# Phase 53 Plan 07: gatilhos HTTP só acordam o laço em on; PUT sem rede

Em `B3_MOTOR_EXECUTOR=on` `/api/cycle`, run-now e o ciclo imediato de buy/sell só chamam `despertador.acordar` no pregão; o PUT `/api/position` valida (400/422), persiste com a marca D-13 lida só do servidor e acorda o laço, sem rede e sem ciclo em nenhum horário. off/sombra inalterados.

## Commits
- 118a7361 feat(53-07): módulo despertador (Task 1)
- d705e150 feat(53-07): rotas em on (Tasks 2 e 3 juntas)
- cdc5089e test(53-07): NOTA datada de off em `test_marcos_rotas.py`

Tasks 2 e 3 tocam os mesmos arquivos (`main.py`, `test_motor_rotas_on.py`) e as edições de `main.py` ficaram num commit só (não separáveis sem hunk-splitting).

## Decisões
- `_ciclo_com_push` em on no pregão devolve `{events: [], executed: 0, acordado: True}`; com kill-switch devolve `killSwitch: True` sem acordar. Fora do pregão roda o corpo de hoje (A3/A4 preservados).
- O ramo on do PUT é `_position_on` (função síncrona, sem await) chamada de `position`; não chama `_disparar_ciclo_imediato` nem `_ciclo_com_push` (guard: `scope` e kill-switch desligado antes de `despertador.acordar(scope, "imediato")`).
- Só marco de valor diferente do gravado passa por `validar_ao_salvar` (reenvio do modal não renova `salvoEm`).
- Imports novos em main.py: `despertador, frescor, motor_insumos`, `CalendarioPregao`.
- Observação: `cycle` ainda chama `get_quotes_exclusive` para montar `out["quotes"]` também em on (fora do escopo do plano; resposta de estado, não execução).

## Verificação (saída real)
- `pytest tests/test_motor_rotas_on.py tests/test_motor_despertador.py tests/test_push_funil_entrega.py tests/test_api_cycle_em_andamento.py tests/test_ciclo_imediato_apos_carteira.py tests/test_execucao_fora_pregao_rotas.py tests/test_vencimento_pos_fechamento.py`: 89 passed.
- `pytest tests/test_marcos_rotas.py tests/test_motor_off_equivalencia.py`: 68 passed, 1 skipped.
- `grep -c "despertador.acordar(" server/app/main.py` = 2; `grep asyncio.Event( despertador.py` vazio; `git diff --stat -- web/src web-admin` vazio; nenhuma asserção removida de `test_marcos_rotas.py`.
- Suíte completa e vite build não rodados (orquestrador; web/src intocado).

## Deviations from Plan
Nenhuma de regra. Notas: o teste A3/A4 (CALL vencida, sexta 18:30) chama `main._ciclo_com_push` direto com `run_cycle_for` real embrulhado (banco do molde) em off e on e compara posições e opções; a fixture de teste precisa capturar o `run_cycle_for` real antes de `_cliente` trocá-lo por fake.

## Known Stubs
Nenhum.

## Self-Check: PASSED
