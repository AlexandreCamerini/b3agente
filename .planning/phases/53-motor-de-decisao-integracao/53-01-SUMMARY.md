---
phase: 53-motor-de-decisao-integracao
plan: 01
subsystem: persistencia
tags: [sqlite, transacao, idempotencia, sombra]
requires: [53-13]
provides: [db.transacao, kv_set(commit=), execucoes, execucoes_sombra, inserir_execucao, chaves_executadas, inserir_sombra, listar_execucoes]
key-files:
  modified: [server/app/db.py]
  created: [server/tests/test_motor_db_transacao.py]
requirements: [H-02, D-01, D-03]
---

# Phase 53 Plan 01: base de persistência do executor Summary

`db.transacao` (BEGIN IMMEDIATE / ROLLBACK em BaseException / recusa transação alheia), `kv_set(commit=)` e tabelas `execucoes` (UNIQUE por usuário+chave, idade/fonte/as_of NOT NULL) e `execucoes_sombra` (isolada, sem UNIQUE) com helpers.

## Verificação
`pytest tests/test_motor_db_transacao.py tests/test_frescor_ciclo.py tests/test_push_payload.py` -> 42 passed.

## Deviations from Plan
As Tasks 1 e 2 tocam os mesmos arquivos e foram entregues num único commit (`feat(53-01)`), não dois. Fora isso, nenhuma.

## Known Stubs
Nenhum.

## Self-Check: PASSED
