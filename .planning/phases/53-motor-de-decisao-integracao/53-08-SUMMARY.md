---
phase: 53-motor-de-decisao-integracao
plan: 08
subsystem: motor-sombra
tags: [sombra, auditoria, comparador, medicao-abertura]
requires: [53-01, 53-02, 53-03]
provides: [motor_sombra.comparar, motor_sombra.registrar, motor_sombra.medir_abertura, motor_sombra.ROTULOS]
key-files:
  created: [server/app/motor_sombra.py, server/tests/test_motor_sombra.py]
requirements: [D-01, D-02, D-08, D-09, D-13]
---

# Phase 53 Plan 08: comparador da sombra Summary

`motor_sombra.py`: `comparar` puro (decisões do motor × desfecho do legado, 11 rótulos, política já aplicada, etiqueta informativa `trajetoria_marca`), `registrar` (única escrita: `db.inserir_sombra`; log warn deduplicado por escopo/ordem/rótulos/dia BRT; falha vira warn e devolve False) e `medir_abertura` (D-08: 1 linha de obslog por ticker por minuto nos 20 min iniciais do contínuo, sem rede). Nada é chamado em produção até o 53-09.

## Verificação
`pytest tests/test_motor_sombra.py tests/test_motor_db_transacao.py` -> 46 passed (0,54 s). Testes cobrem os casos do behavior: gap (dois lados, sem rompimento do legado, gap tardio, política, H-01), alvo no limite, R2/R1, D-09, R5, A-13, D-13 (MGLU3, T1 sem ref, 27,50, 28,40), piso de armação, caso legítimo com volta, etiqueta com/sem marcas, marcas com elementos estranhos, `len(ROTULOS)==11`, isolamento (espião em `kv_set`, fonte sem `store.`/rede) e dedupe/falha do registrar.

## Decisões de implementação
- Linha emitida quando o motor não é NADA, há bloqueio ou o legado executou; ordem inerte não gera linha. O universo de (t, marco) une ordens, bloqueios e entradas do legado.
- `d09_call_vendida` dispara em bloqueio/política `lastro` com legado executando (o dict de bloqueio não distingue CALL vendida de outro lastro).
- Motivos de frescor do legado reconhecidos: `cotacao_atrasada` (agent.py).

## Deviations from Plan
As Tasks 1 e 2 tocam os mesmos arquivos e foram entregues num único commit (`1a8ca986`, `feat(53-08)`), não dois. Fora isso, nenhuma.

## Known Stubs
Nenhum.

## Self-Check: PASSED
