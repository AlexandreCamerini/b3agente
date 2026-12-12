---
phase: 52-motor-de-decisao-nucleo-puro
plan: 04
subsystem: boris_engine/watchdog-opcoes
tags: [r5, r6, r7, r9, watchdog, opcoes, t3, t4, t5, tdd]
requires: ["52-03"]
provides: ["segundos_sem_tick", "avaliar_watchdog", "severidade_snapshot", "avaliar_perna_vinculada", "avaliar_vencimento", "decidir com R5/R6/R7"]
key-files:
  created:
    - server/boris_engine/watchdog.py
    - server/boris_engine/opcoes.py
    - server/tests/engine/test_engine_watchdog.py
    - server/tests/engine/test_engine_opcoes.py
    - server/tests/engine/test_engine_casos_t3_t4_t5.py
  modified:
    - server/boris_engine/decidir.py
    - server/boris_engine/__init__.py
    - server/tests/engine/test_engine_decidir.py
metrics:
  completed: 2026-12-12
---

# Fase 52 Plano 04: R5, R6, R7 e watchdog R9 Summary

Watchdog puro (R9) e R5 compartilhando a mesma medida de lacuna; R6 com decisão composta (ação + recompra da call no mesmo grupo) ou bloqueio; R7 com corte 18:00 e fechamento do dia, sem nunca emitir "COMPRA a 0,00". T3, T4 e T5 verdes.

## Commits
- 048c80a6 feat(52-04): watchdog R9 e execução atrasada R5 com hora_gatilho dos candles (T3)
- c9b695aa feat(52-04): perna vinculada R6 e vencimento R7 com corte 18:00 (T4, T5)

## Testes
- Venv compartilhada: `pytest tests/engine -q` -> 320 passed, 1 skipped (oráculo exchange_calendars).
- Venv lateral (venv-motor): 324 passed.
- `git diff --stat 49311e02 -- server/app web` -> vazio; ADR-023 intacto.

## Decisões de implementação
- R5: `atrasada` exige `ultimo_tick_em` não-None (sem histórico não há prova de tick perdido). R5-ATRASO entra em `_REGRAS_EXECUTAVEIS` para o dedupe R8 enxergar a chave. Na R2 atrasada a regra segue R2.
- R6: grupo = chave da decisão da ação; perna com ordem_id `<ordem>#perna:<posição>`. Bloqueio = uma ENFILEIRAR R6.
- R7: regra estrita (call exercida se fechamento > strike), empate vira VENCIMENTO_SEM_EXERCICIO; divergência com "≥" do prompt vai ao ADR-028 (juiz da Fase 3). Chave usa a data do vencimento. ATRIBUICAO é sem efeito, aguarda o juiz. Cotação com as_of > agora ou fim_continuo indisponível -> ENFILEIRAR "sem_fechamento_do_dia"; preço inválido -> "fechamento_invalido".
- Watchdog: 600 s default vs 750 s do `agent.saude_laco`: divergência ao ADR-028.

## Deviations from Plan

### Auto-fixed Issues
**1. [Rule 1 - Guardião] test_vencimento_despachado_antes_do_portao_r1 (plano 03)**
- Esperava o placeholder NADA "vencimento_avaliado_no_plano_04"; o corpo do ramo R7 chegou. Atualizado para REJEITAR R7 "posicao_opcao_ausente" com nota; a intenção (vencimento não passa pelo portão R1) foi mantida.
- Commit: c9b695aa

Gatilhos de T3 (34,50 e 48,10), cotação/call de T5 e fechamento 36,90 de T4 são sintéticos (documentado nos docstrings); fechamento oficial de VIVT3 em 04/12 segue `[a confirmar]`.

## Known Stubs
Nenhum.

## Self-Check: PASSED
