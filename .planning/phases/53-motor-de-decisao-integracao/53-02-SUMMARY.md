---
phase: 53-motor-de-decisao-integracao
plan: 02
subsystem: market-data
tags: [brapi, yahoo, candle_provider, cache-only, D-07, D-08, D-13]
requires: []
provides: [open/high/low nos mapeadores de cotação, candle_provider.peek_quote, candle_provider.peek_referencia]
affects: [server/app/brapi.py, server/app/yahoo.py, server/app/candle_provider.py]
key-files:
  modified: [server/app/brapi.py, server/app/yahoo.py, server/app/candle_provider.py, server/tests/test_frescor_getter.py]
  created: [server/tests/test_motor_cotacao_cache.py]
requirements-completed: [D-08, D-07, D-13]
completed: 2026-12-14
---

# Phase 53 Plan 02: insumos de cotação sem custo de orçamento

Mapeadores brapi/Yahoo retêm open/high/low de forma aditiva (saneador float finito > 0, senão None) e `candle_provider` ganha `peek_quote`/`peek_referencia` síncronos, só de cache, sem rede nem `brapi_budget`.

## Commits
- 30ec7b6e `feat(53-02)`: mapeadores + guardião D-08 de endpoints (Task 1)
- 82d7d851 `feat(53-02)`: peek_quote/peek_referencia (mesmo arquivo de teste `test_motor_cotacao_cache.py` das duas tarefas)

## Decisões
- Guardião `test_d08_nenhum_endpoint_novo` gravado ANTES de editar os mapeadores e passou na HEAD com o baseline literal do plano (1/1 brapi; 3/3/4 e 7 literais Yahoo): o código não mudou desde o planejamento.
- `_preco_pos` duplicado em brapi.py e yahoo.py (saneador "local" conforme o plano); `import math` adicionado nos dois.
- `yahoo._quote_chart`: high/low de `meta.regularMarketDayHigh/Low`, `open` explicitamente None.
- `peek_quote`: escolhe o de asOf mais recente (revisão 2), empate/ambos sem asOf = brapi; devolve cópia com `source` e `frescor`. TTL de leitura 7 dias (`_PEEK_TTL_S`).
- `peek_referencia`: `em` vem de `frescor.avaliar(...)["asOf"]` (ISO BRT); fallback `candle_cache.peek(t, "1d")` usando o campo `close` da última vela.

## Verificação
`pytest -q tests/test_motor_cotacao_cache.py tests/test_frescor_getter.py tests/test_marcos_rotas.py`: 56 passed.
Asserções existentes de `test_frescor_getter.py` só receberam acréscimos (NOTA datada 2026-12-12 Fase 53 D-08); nenhuma linha removida.

## Deviations from Plan
None - plano executado como escrito. (Nota: o python do `PY` default aponta para a venv do clone principal; o pytest rodou com cwd no worktree e importou o `app` do worktree.)

## Known Stubs
None.

## Self-Check: PASSED
