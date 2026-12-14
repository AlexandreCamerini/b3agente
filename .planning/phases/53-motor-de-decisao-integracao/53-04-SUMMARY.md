---
phase: 53-motor-de-decisao-integracao
plan: 04
subsystem: carteira-store
tags: [store, golden, vigencia, d-05, d-07, d-13, venda-nucleo]
requires: [53-13]
provides: [golden-off, carimbo-vigencia, posicaoId, marcoNaoValidado, venda_nucleo]
affects: [server/app/store.py]
key-files:
  created:
    - server/tests/test_motor_off_equivalencia.py
    - server/tests/fixtures/motor_off_golden.json
    - server/tests/test_motor_store_vigencia.py
    - web/tests/test_motor_campos_servidor.mjs
  modified:
    - server/app/store.py
decisions:
  - "atualizar_marca_nao_validado devolve False sem escrita quando a marca do marco nao existe (alem de posicao inexistente)"
  - "buy em posicao existente carimba so o marco cujo valor de fato mudou"
metrics:
  tasks: 3
  completed: 2026-12-14
---

# Phase 53 Plan 04: golden do off + vigencia/marca/venda_nucleo em store.py Summary

Golden do ciclo legado (11 cenarios x 4 valores de B3_MOTOR_EXECUTOR) congelado antes de tocar store.py, e toda a mudanca de store.py da fase: carimbo de vigencia, posicaoId, marca "nao validado" e nucleo de venda puro.

## Pre-condicoes (Task 2)

- Linha de confirmacao da D-13 no 53-CONTEXT.md (409): "Confirmação da regra provisória da D-13 (2026-12-13): resposta literal do Alex no chat: "A", à pergunta "Confirma a regra provisória da D-13 (itens 1-6) com a leitura A ou B para o piso de armação?" ... itens 1 a 6, item 4 revisado com a leitura (A) literal". Grep do plano passou; data 2026-12-13, sem troca de item.
- Gate 53-13 item 10 "(a) exceção aprovada" presente (CONTEXT linha 287).
- Proveniencia (2026-12-13): resposta literal do Alex "Siga c as recomendações" a pergunta fechada sobre os quatro pontos (c2, marcador na sombra, item 5, item 10 (a)), "sim" nos quatro.

## Commits

| Task | Commit | Conteudo |
|------|--------|----------|
| 1 | 3ead66fd | `test_motor_off_equivalencia.py` + `fixtures/motor_off_golden.json` |
| 2 | 9d32b64e | `store.py` (set_position/buy/atualizar_marca_nao_validado), `test_motor_store_vigencia.py`, `web/tests/test_motor_campos_servidor.mjs` |
| 3 | f532a075 | `store.venda_nucleo`, `store.sell` religado, testes em `test_motor_store_vigencia.py` |

Tasks 2 e 3 tocam os mesmos arquivos (`store.py`, `test_motor_store_vigencia.py`).

## Verificacao (saida real)

- Golden capturado uma vez (`MOTOR_GOLDEN_REGERAR=1`) com `git diff --stat -- store.py agent.py` vazio; depois `46 passed, 1 skipped` duas vezes seguidas (determinismo). Golden com execucoes reais (cenarios 01, 02, 10 vendem; 09 sobe stop para 11.4).
- Task 2: `tests/test_motor_store_vigencia.py tests/test_motor_off_equivalencia.py tests/test_marcos_rotas.py tests/test_marcos_agente.py` = 117 passed, 1 skipped; `node web/tests/test_motor_campos_servidor.mjs` sai 0.
- Task 3: vigencia + off + test_push_payload + test_agent_lastro_ciclo + test_agent + marcos = 182 passed, 1 skipped.
- Acceptance: funcao `atualizar_marca_nao_validado` com 0 ocorrencias de `CriadaEm` fora de comentario; `git diff --stat -- web/src` vazio; contagem da formula `(price - pos["avg"]) * ` em store.py 2 -> 2 (a de sell migrou para o nucleo; a outra e de sell_option); comentario "Gate 53-13" presente em store.py.
- Golden commitado 1 vez; nao regerado depois. Suite completa e `vite build` nao rodados (orquestrador; web/src intocado).

## Deviations from Plan

Nenhuma de regra. Notas:
- Escolhas dentro do plano: `atualizar_marca_nao_validado` com marca ausente devolve False sem escrita; `buy` em posicao existente carimba por marco que mudou de valor (consistente com "mesmo valor nao muda carimbo").
- `frescor` importado no topo de store.py (sem ciclo de importacao).
- `pending_orders.py` (~188/207) grava `positions` direto; nao editado. Posicao criada la fora de `store.buy` nasce sem `posicaoId` (id da Ordem cai em "legado" + carimbo). Nao foi verificado se esse caminho cria posicao nova alem de atualizar; registrar para o 53-05.

## Known Stubs

Nenhum.

## Self-Check: PASSED
