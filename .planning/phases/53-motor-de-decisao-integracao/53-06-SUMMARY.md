---
phase: 53-motor-de-decisao-integracao
plan: 06
subsystem: executor
tags: [motor, executor, transacao, idempotencia, r6, push]
requires: [53-01, 53-03, 53-04]
provides: [executor.aplicar, ResultadoAplicar, evento_execucao, evento_nao_executado, motivo_push]
affects: [server/app/executor.py, server/app/skill_ref.py]
key-files:
  created: [server/app/executor.py, server/tests/test_motor_executor_aplicar.py]
  modified: [server/app/skill_ref.py, server/tests/test_push_marco_nao_executado.py]
requirements: [H-02, D-01, D-03, D-09, D-13]
completed: 2026-12-14
---

# Phase 53 Plan 06: executor.aplicar transacional Summary

`executor.aplicar` e a unica escrita de venda de stop/alvo de acao em `on`: def sincrona, `store.ORDER_LOCK` + `db.transacao` (BEGIN IMMEDIATE), releitura de agent/positions/cash/history, chave R8 conferida em `execucoes`, `db.inserir_execucao` (idade, fonte, modo "on") + `store.venda_nucleo` + 4 `kv_set(commit=False)`. Eventos/log saem fora do `with`.

## Commits
- ecba62b8 feat(53-06): executor.aplicar, eventos, motivo_push (Tasks 1 e 2 em `executor.py` e `test_motor_executor_aplicar.py`: mesmo arquivo, um commit so)
- f06c6727 feat(53-06): frases de push novas (`skill_ref.py`, `test_push_marco_nao_executado.py`)

## Verificacao (saida real)
`pytest -q tests/test_motor_executor_aplicar.py tests/test_motor_db_transacao.py tests/test_push_marco_nao_executado.py tests/test_skill_ref.py tests/test_push_payload.py` -> 193 passed. `git diff --stat -- server/app/agent.py` vazio. Acceptance: `commit=False` >= 4 no executor; 2 ocorrencias de cada chave nova em skill_ref.py; 3 entradas novas no parametrize; NOTA "Fase 53" presente; sem aritmetica de pnl no executor.

## Decisoes
- Saidas: ja_executada (chave em execucoes ou IntegrityError), obsoleta, lastro, teto_diario, teto_operacao, transacao_alheia, banco_ocupado (OperationalError capturado fora do with, warn, nada gravado). Recusa R6/grupo/compra/ticker alheio/acao != EXECUTAR/sem execucao: motivo "lastro" + obslog error.
- Obsoleta tambem quando a qty relida e DIFERENTE da Ordem (nao so menor): vender so parte deixaria o resto bloqueado pela chave R8 do dia. E quando surge `marcoNaoValidado` para o marco desde a Ordem (D-13).
- Tetos relidos de `agent` na transacao (`maxOpsDia` default 3, `maxValorOp` 0), dia BRT de `agora`; `agora` e parametro, relogio nunca chamado no bloco.
- `motivo_push`: motivo desconhecido -> `falha_interna` (fail-closed, honesto).
- Guardiao AST (lista de PERMITIDAS) inclui `.fetchone` entre os metodos de leitura permitidos (necessario para a checagem `SELECT 1 ... execucoes`); dois casos sinteticos (await e `store.registrar_rejeicao`) provam deteccao.
- Frases novas <= 110 formatadas; `lado_errado_ao_salvar` contem "1ª cotação válida depois do salvamento", sem "quando foi salvo/referência/sempre/permanente"; omite o sufixo "do {marco}" da frase confirmada no modo educacional por estourar 110 (nos dois modos, por consistencia).

## Deviations from Plan
Nenhuma de regra. Nota: as Tasks 1 e 2 compartilham `executor.py` e o arquivo de teste (commit unico para eles). `pending_orders.py` (nao editado) segue gravando posicao nova sem posicaoId/marcos/carimbo; nao afeta este plano (o executor so le posicao existente e a trata como obsoleta se o marco nao bater).

## Known Stubs
Nenhum.

## Self-Check: PASSED
