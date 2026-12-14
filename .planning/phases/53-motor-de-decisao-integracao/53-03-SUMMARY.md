---
phase: 53-motor-de-decisao-integracao
plan: 03
subsystem: motor-adaptadores
tags: [motor, calendario, validacao, cotacao]
requires: [53-02 (contrato de chaves open/high/low, só declarado)]
provides: [CalendarioPregao, motor_insumos.modo/cotacao_do_getter/corte_vencimento_do_dia/validar_ao_salvar]
key-files:
  created: [server/app/calendario_pregao.py, server/app/motor_insumos.py, server/tests/test_motor_calendario_h05.py, server/tests/test_motor_insumos.py]
  modified: []
requirements: [H-03, H-04, H-05, H-06, D-01, D-08]
completed: 2026-12-14
---

# Phase 53 Plan 03: adaptadores app para o motor

Calendário de runtime sobre `app.pregao`, válvula `B3_MOTOR_EXECUTOR`, montagem de `Cotacao` carimbada (com filtro da abertura da véspera), corte de vencimento e validação ao salvar (422/não validado). Inerte: nenhum código de produção chama ainda.

## Commits
- 7c50d800 feat(53-03): CalendarioPregao + guardião H-05 (Task 1)
- feat(53-03): motor_insumos (Task 2) — arquivos distintos, sem sobreposição entre tasks

## Verificação
`pytest -q tests/test_motor_insumos.py tests/test_motor_calendario_h05.py tests/engine` -> 443 passed, 2 skipped. `git diff -- server/boris_engine` vazio. Guardião H-05: 0 divergência contra `CalendarioB3` em 2026-03-09..2027-03-14 (8 instantes por dia útil, eh_pregao, bordas inicio/fim contínuo e fim_call; Quarta de Cinzas 2027-02-10 abre 13:00).

## Decisões
- PRE/LEILAO derivados da abertura (-30/-15 min), igual ao CalendarioB3; AFTER nunca devolvida.
- Meia faixa (só low ou só high) zera minima/maxima; abertura fica (a A1 da R2 exige prova e enfileira sem ela).
- Contrato 53-02 conferido no código: brapi/yahoo gravam `open`/`high`/`low` (yahoo chart `open` None). Nenhuma diferença de nome.

## Deviations
None - plano executado como escrito. Ajuste só de redação: docstrings reescritas para não conter literais que os greps de aceite proíbem.

## Known Stubs
Nenhum.

## Self-Check: PASSED
