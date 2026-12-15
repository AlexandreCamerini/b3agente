---
status: partial
phase: 53-motor-de-decisao-integracao
source: [53-VERIFICATION.md]
started: 2026-12-14T21:30:00-03:00
updated: 2026-12-14T21:30:00-03:00
---

## Current Test

[awaiting human testing — condições do runbook `docs/OPERACAO-motor-executor.md` para virar `B3_MOTOR_EXECUTOR` de off → sombra → on]

## Tests

### 1. Suíte canônica fora do sandbox
expected: `bash scripts/executar.sh --testes` verde
result: passed (2026-12-14, 5474 pytest passed, .mjs todos OK; saída no 53-11-SUMMARY)

### 2. Sombra rodando ≥ 2 pregões completos sem divergência `nao_explicada`, revisada pelo Alex (linhas `trajetoria_marca` e rótulos 4–9 revisadas à mão)
expected: tabela `execucoes_sombra` revisada e assinada no runbook
result: [pending]

### 3. Medição D-08 de abertura (open/low/high do dia corrente nos primeiros 20 min do contínuo) assinada pelo Alex
expected: registro datado e assinado no runbook
result: [pending]

### 4. Comportamento de restart do Railway ao trocar a env (reinicia sozinho ou manual; latência medida)
expected: registro datado no runbook, antes da virada para sombra e de novo antes do on
result: [pending]

## Summary

total: 4
passed: 1
issues: 0
pending: 3
skipped: 0
blocked: 0

## Gaps
