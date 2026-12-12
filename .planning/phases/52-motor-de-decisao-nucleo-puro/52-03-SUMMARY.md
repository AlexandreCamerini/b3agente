---
phase: 52-motor-de-decisao-nucleo-puro
plan: 03
subsystem: boris_engine/regras
tags: [regras, r1, r2, r3, r4, r8, decidir, t1, t2, t6, tdd]
requires: ["52-01", "52-02"]
provides: ["avaliar_frescor", "avaliar_gap_abertura", "avaliar_continuo", "validar_ordem_ao_salvar", "ResultadoRegra", "chave_idempotencia", "decidir"]
key-files:
  created:
    - server/boris_engine/regras.py
    - server/boris_engine/idempotencia.py
    - server/boris_engine/decidir.py
    - server/tests/engine/apoio_fixtures.py
    - server/tests/engine/test_engine_regras.py
    - server/tests/engine/test_engine_decidir.py
    - server/tests/engine/test_engine_casos_t1_t2_t6.py
  modified:
    - server/boris_engine/__init__.py
metrics:
  completed: 2026-12-12
---

# Fase 52 Plano 03: Regras R1–R4, R8 e decidir() Summary

Regras puras R1 (frescor fail-closed, com paridade contra `app.frescor`), R2 (gap na abertura), R3 (contínuo, pior caso permitido), R4 (validação ao salvar) e chave R8 sha256, orquestradas por `decidir()` com a precedência R1 → R2 → R3 → R8; T1, T2 e T6 verdes com os preços reais do incidente e checador de faixa (D-15) não-vácuo.

## Commits
- 0e7585be feat(52-03): regras puras R1-R4 e chave de idempotência R8
- 156deb7f feat(52-03): decidir() com precedência R1 -> R2 -> R3 -> R8
- 359024c5 test(52-03): casos T1, T2 e T6 com preços reais e checador de faixa (D-15)

## Testes (última execução)
- Venv compartilhada: `pytest tests/engine -q` -> 254 passed, 1 skipped (oráculo exchange_calendars, esperado).
- Venv lateral: `pytest tests/engine -q` -> 258 passed. Cobertura de `boris_engine` 99% (única linha descoberta em `regras.py`).
- `git diff --stat 49311e02 -- server/app web` -> vazio.

## Decisões de implementação
- R2 de venda executa na abertura mesmo com o último abaixo dela; o "nunca acima do último" vale na R3. Alvo executa no limite (Nautilus 2b, D-04).
- Abertura ausente com disparo possível ENFILEIRA (R2 "sem_abertura"); com disparo impossível segue para a R3.
- VENCIMENTO é despachado antes do portão R1/calendário (NADA R7 "vencimento_avaliado_no_plano_04"); o plano 04 troca o corpo do ramo.
- Ordem sem `criada_em` conta como armada antes da abertura (R2).
- Cotação com `sessao` ≠ CONTINUO, preço bool/texto ou carimbo sem fuso é barrada pela R1 (fail-closed).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Robustez] Dedupe R8 cobre todas as regras executáveis e roda antes de R2/R3**
- **Found during:** Tarefa 2
- **Issue:** o plano define a chave por (ordem, pregão, regra). Com a chave da R2 gravada às 10:12, um tick posterior avaliado pela R3 (outra regra, outra chave) executaria a mesma ordem de novo; e o dedupe só depois do EXECUTAR deixaria uma ordem já executada reaparecer como ENFILEIRAR "sem_abertura".
- **Fix:** `decidir` procura no `chaves_executadas` as chaves de R2 e R3 da ordem no pregão e devolve NADA R8 "ja_executada" antes de avaliar R2/R3. T6 (mesma regra) segue igual.
- **Files modified:** server/boris_engine/decidir.py (teste `test_chave_de_outra_regra_no_mesmo_pregao_tambem_bloqueia`)
- **Commit:** 156deb7f

**2. [Observação] Execução de `--cov` deixou `server/.coverage` untracked**
- Artefato gerado pela medição de cobertura na venv lateral; o `rm` foi negado pelo harness. Não commitado; pode ser apagado à mão.

Demais itens: plano executado como escrito.

## Known Stubs
Nenhum. O ramo VENCIMENTO devolve NADA de propósito (corpo da R7 no plano 04); `limiar_lacuna_s` e `corte_vencimento` existem na assinatura mas ainda não são lidos (plano 04).

## Self-Check: PASSED
Arquivos criados presentes e três commits no log; suíte `tests/engine` verde nas duas venvs.
