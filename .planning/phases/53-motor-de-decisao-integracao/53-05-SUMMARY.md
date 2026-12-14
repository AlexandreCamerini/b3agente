---
phase: 53-motor-de-decisao-integracao
plan: 05
subsystem: executor-estado
tags: [motor, decidir_escopo, d-13, piso-de-armacao, d-09, d-12]
requires: [53-01, 53-03, 53-04]
provides: [executor_estado, decidir_escopo, revalidar_nao_validado, piso_de_armacao]
affects: [server/app/executor_estado.py, server/tests/conftest.py]
key-files:
  created:
    - server/app/executor_estado.py
    - server/tests/test_motor_executor_estado.py
    - server/tests/test_motor_revalidacao_d13.py
    - server/tests/test_motor_piso_armacao.py
  modified:
    - server/tests/conftest.py
metrics:
  tasks: 2
  completed: 2026-12-14
---

# Phase 53 Plan 05: executor_estado (estado do motor por escopo, D-13, piso de armacao) Summary

`server/app/executor_estado.py` monta ordens, opcoes e cotacoes por escopo, revalida a marca D-13 e chama `boris_engine.decidir` sem escrever na carteira (exceto a marca D-13 e o marcador global `motorPisoArmacao`). `git diff -- server/boris_engine` vazio; `VERSAO_MOTOR` segue 1.1.0.

## Pre-condicoes (confirmacoes do Alex, 2026-12-13)

- Linha `Confirmação da regra provisória da D-13 (2026-12-13)` (53-CONTEXT.md:409): resposta literal "A" a pergunta "Confirma a regra provisória da D-13 (itens 1-6) com a leitura A ou B para o piso de armação?". Grep passou; checagem de troca devolveu 0; contem "itens 1 a 6" e "leitura (A)".
- Linha `Confirmação da regra fora do laço da D-13 (2026-12-13)` (CONTEXT:428): "P, c1 aceito, c3 ciente" (opcao P). Grep passou.
- Linha `Confirmação de proveniência da D-13 (2026-12-13)` (CONTEXT:463): "Siga c as recomendações" (c2 sim, marcador global gravado em sombra, item 5, item 10 (a)). Grep passou.

## Commits

| Commit | Conteudo |
|--------|----------|
| 5daa2db6 | `executor_estado.py` inteiro + `test_motor_executor_estado.py` + parte 1 de `test_motor_revalidacao_d13.py` + fixture autouse em `conftest.py` |
| 73f35602 | `test(53-05)`: parte 2 de `test_motor_revalidacao_d13.py` + `test_motor_piso_armacao.py` |

Tasks 1 e 2 tocam os mesmos arquivos (`executor_estado.py`, `test_motor_revalidacao_d13.py`). O modulo foi escrito de uma vez (o piso e o `decidir_escopo` dependem das mesmas funcoes), entao o 1o commit ja traz o codigo da Task 2; o 2o traz so os testes que o exercitam. Desvio de processo, nao de comportamento.

## Verificacao (saida real)

- `pytest -q tests/test_motor_executor_estado.py tests/test_motor_revalidacao_d13.py tests/test_motor_piso_armacao.py tests/engine`: 561 passed, 2 skipped (35 + 98 + 18 novos; engine intacto).
- Acceptance: ast sem `'limpar'` fora de `atualizar_marca_nao_validado`; ast sem `TipoOrdem.VENCIMENTO/TRAILING`; nenhum `tick_corrente`/`TICK_MAX_S`, `LAST_USER_RUN` ou `time(18, 0)` em codigo; `reiniciar_estado_tick` no conftest.
- Mutacao: desligar o piso de rearme (`ef = max(ef, pr)`) quebra 5 testes (R-b, R-c, R-f e afins); arquivo restaurado.
- Casos do motor real: T1 com referencia (R2 27,89), T1 sem referencia/27,50 e MGLU3 (lado_errado, sem Ordem), (R-a) 3 ticks, (R-b/c/d/d2/d3/d4/e/f), `test_gap_legitimo_usa_criada_em_da_vigencia` (R3 27,95, contraste 27,90), marco_inativo e excecao por marco sem derrubar a outra posicao, tick lento com duas contas, marcador em transacao/corrompido/restart.
- Nao rodado (orquestrador): suite completa, `vite build` (web/src intocado).

## Decisions Made

- `montar_cotacoes` deixa passar cotacao velha (Cotacao existe, preco valido): a recusa e da R1 do `decidir` (ENFILEIRAR com o motivo real). So preco invalido/getter ausente tira o ticker.
- Marcador kv curado: com o espelho em memoria presente e o kv ausente (escrita que falhou), o proximo tick regrava o MESMO par (asOf/tick do 1o tick), nunca um par novo.
- `lado_errado` so grava `atualizar_marca_nao_validado` quando o estado gravado nao e ja `lado_errado` (evita escrita repetida a cada tick).
- `pisos` em `ContextoDecisao` sao strings ISO (ou None), como descrito no plano.

## Deviations from Plan

Nenhuma de regra. Notas:
- Contexto: plano denso lido por trechos; consumo aproximado ~150k tokens.
- `pending_orders.py` (nota do 53-04): linhas ~198-207 criam posicao NOVA (`positions.append({...})` sem `posicaoId` e sem marcos), alem de atualizar. Fora do escopo do 53-05 (nao esta em `files_modified`). Efeito: a posicao nasce sem `posicaoId`; o `ordem_id` cai em `legado`, e como nasce sem stop/alvo/carimbo, nenhuma Ordem existe ate o usuario definir o marco (que passa por `store.set_position`). Recompra no mesmo dia por esse caminho nao ganha nonce novo ate la; registrar para o 53-09/53-06 decidir se `pending_orders` deve carimbar `posicaoId`.

## Known Stubs

Nenhum.

## Self-Check: PASSED
