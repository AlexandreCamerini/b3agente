---
phase: 52-motor-de-decisao-nucleo-puro
plan: 01
subsystem: motor-de-decisao
tags: [tdd, contrato, pureza, ast]
requires: []
provides: [boris_engine.tipos, guardiao-pureza, requirements-dev]
affects: [52-02, 52-03, 52-04, 52-05]
key-files:
  created:
    - server/boris_engine/__init__.py
    - server/boris_engine/tipos.py
    - server/tests/engine/__init__.py
    - server/tests/engine/test_engine_tipos.py
    - server/tests/engine/test_engine_pureza.py
    - server/requirements-dev.txt
metrics:
  completed: 2026-12-12
---

# Fase 52 Plano 01: contrato de dados e guardião de pureza Summary

Pacote `boris_engine` com dataclasses imutáveis do contrato (D-03), `VERSAO_MOTOR=1.0.0`, regras R1–R9 e guardião AST de pureza não-vácuo.

## Tarefas
1. Contrato de dados (tipos.py + __init__) — commit 31f54881
2. Guardião AST de pureza com autoteste — test(52-01)
3. requirements-dev.txt (versões batem com o pip freeze da venv lateral) — chore(52-01)

## Testes
`pytest tests/engine -q`: 56 passed na venv compartilhada (3.12.5) e 56 passed na lateral.

## Deviations from Plan
Nenhum desvio de escopo. Nota: o RED da tarefa 1 foi ImportError; um erro no próprio teste (checagem de "sem default") foi corrigido antes do GREEN.

## Verificações
- `git diff --stat 49311e02 -- server/app web` vazio; sem pyproject.toml; requirements.txt/-prod intocados.
- `grep -rnE "^\s*(from|import) app\b" server/boris_engine` vazio.

## Self-Check: PASSED
