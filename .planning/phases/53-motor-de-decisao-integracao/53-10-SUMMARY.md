---
phase: 53-motor-de-decisao-integracao
plan: 10
subsystem: scheduler-do-agente
tags: [motor, scheduler, despertador, h-01, d-04, d-06, d-12, d-13]
requires: [53-05, 53-07, 53-09]
provides: [agent._esperar_ou_acordar, agent._passada_rapida, agent._ciclo_contas_h01, agent._quotes_so_cache, agent.list_contas_protecao_h01, agent._gravar_ultimo_tick]
affects: [server/app/agent.py, server/tests/conftest.py, server/tests/test_fase3_operador.py]
key-files:
  created:
    - server/tests/test_motor_scheduler.py
  modified:
    - server/app/agent.py
    - server/tests/conftest.py
    - server/tests/test_fase3_operador.py
requirements: [H-01, D-04, D-06, D-12, D-13]
completed: 2026-12-14
---

# Phase 53 Plan 10: scheduler acordavel, H-01 so com cache, motorUltimoTick Summary

`scheduler_loop` registra um `asyncio.Event` no despertador e troca o `sleep(interval)` por `_esperar_ou_acordar`; a passada rapida roda so os escopos pedidos (em `on`), as contas H-01 entram no tick so para protecao e so com cotacao de cache, e cada tick grava o `motorUltimoTick` global.

## Pre-condicoes (todas passaram)

- `Confirmação da regra fora do laço da D-13 (2026-12-13)` (53-CONTEXT.md:428): resposta literal do Alex "P, c1 aceito, c3 ciente" (opcao P).
- `Confirmação de proveniência da D-13 (2026-12-13)` (53-CONTEXT.md:463): "Siga c as recomendações" (c2 confirmado).

## Commits

| Commit | Conteudo |
|--------|----------|
| bf1eb189 | `agent.py` inteiro (Task 1 e Task 2), `conftest.py` (`_despertador_limpo`), re-ancoragem em `test_fase3_operador.py`, `test_motor_scheduler.py` (testes de D-06/D-12/piso/trajetoria) |
| 2210dc5a | testes da Task 2 em `test_motor_scheduler.py` (H-01, W-c, W-e, paridade, contagem de chamadas) |

Tarefas que tocam os mesmos arquivos: Task 1 e Task 2 editam `agent.py` e `test_motor_scheduler.py`. O codigo de `_ciclo_contas_h01` e do restante da Task 2 esta no commit da Task 1 porque e a mesma regiao do laco; a Task 2 so acrescentou testes (commit separado).

## O que mudou

- `agent.py`: `_WAKE` criado dentro de `scheduler_loop` e registrado em `despertador.registrar`; `_esperar_ou_acordar` (`asyncio.wait_for(evento.wait(), timeout=restante)`); `_passada_rapida` (so `on`, kill-switch e pregao re-checados, `_CYCLE_BUSY`/`skipped` re-enfileirados com respiro de 1 s, nunca escreve `LAST_USER_RUN`, `run_cycle_for` sem `tick_em`, funil `push_eventos_executados`, latencia em obslog); `registrar_tick` uma vez por tick em `on`/`sombra` antes de qualquer ciclo, `tick_em=_tick_em` em todo `run_cycle_for` do laco; `list_contas_protecao_h01`, `_quotes_so_cache`, `_ciclo_contas_h01` (on: `run_cycle_for(..., somente_protecao=True, snapshot_getter=None, option_quotes_getter=None)`; sombra: `executor.sombra_somente`; off: nada) com a linha `motor h01 tick`; `_gravar_ultimo_tick` (kv global `motorUltimoTick`, todos os modos, inclusive `once`).
- `list_protecao_sem_operador` e `_avisar_protecao_sem_operador` intactos; a chamada indentada em 16 espacos segue 1x.
- `conftest.py`: fixture autouse `_despertador_limpo` (limpar + desregistrar no setup e teardown), sem mexer nos anteriores.
- `test_fase3_operador.py::test_laco_avisa_dentro_do_pregao`: ancora movida para `await _esperar_ou_acordar(`, com assercao de presenca e NOTA datada.

## Verificacao (saida real)

- `pytest -q tests/test_motor_scheduler.py tests/test_motor_rotas_on.py tests/test_motor_despertador.py tests/test_qa46_fase2_wiring.py tests/test_push_funil_entrega.py tests/test_motor_off_equivalencia.py tests/test_frescor_ciclo.py` -> 159 passed, 1 skipped (o skip e a captura do golden, so com `MOTOR_GOLDEN_REGERAR`; golden NAO regerado). `test_motor_scheduler.py` sozinho: 45 passed.
- Guardioes de fonte tocados: `test_fase3_kill_switch_duracao`, `test_motor_off_equivalencia`, `test_qa46_fase2_wiring`, `test_motor_despertador`, `test_motor_rotas_on`, `test_scheduler_isolamento_aviso_protecao`, `test_fase3_operador::test_laco_avisa_dentro_do_pregao` -> 108 passed, 1 skipped (rodada antes dos testes novos).
- Acceptance greps: `await asyncio.sleep(interval)` 0; `await _esperar_ou_acordar(` 1; `executor_estado.registrar_tick(` 1; `motor h01 tick"` 1; os 3 testes de trajetoria presentes; `list_protecao_sem_operador` sem alteracao.
- Lentos no sandbox (Yahoo negado): `test_fase3_operador.py` (inteiro) e `test_agent.py` — ver "Pendencias" para o resultado.
- Nao rodados (orquestrador): suite canonica completa, `vite build` (`web/src` intocado), `web/tests/*.mjs`.

## Decisoes de implementacao

- Sem `try/finally` no corpo de `scheduler_loop`: reindentar o `while True` quebraria guardioes de fonte (qa46, kill-switch, fase3). O `desregistrar` ocorre no `once` e no `CancelledError` durante a espera (`_esperar_ou_acordar`). Cancelamento no meio do corpo do tick deixaria o registro stale ate o proximo `registrar`; `despertador._setar` ja tolera loop fechado e a fixture da suite limpa.
- `registrar_tick`/`motorUltimoTick` usam `_agora_brt()` (nao `datetime.now`), para o relogio dos testes valer (identico em producao).
- `reenfileirar` acorda o laco na hora; para nao girar em CPU com escopo ocupado, a passada faz `sleep(0)`, `evento.clear()` e `call_later(1.0, evento.set)`.
- Em H-01 `on`, `semCotacao`/`marcosBarrados` devolvem o intervalo da conta (mesmas regras do loop serverEnabled); nunca `_push_sem_cotacao`.
- Os hooks `dia_na_bolsa`/`snapshot_diario` sao neutralizados na fixture de `test_motor_scheduler.py` (cada tick tentava Yahoo e levava ~4 s no sandbox).

## Deviations from Plan

**1. [Rule 3 - Blocking] `try/finally` do desregistro**: o plano pede `finally`; trocado por desregistro em `once`/`CancelledError` (ver Decisoes), por causa dos guardioes de fonte.

**2. [Ajuste de teste] `intervalMin` de 5 nos testes (a) e (d) de trajetoria**: o plano nao fixa o intervalo; com o default 15 min o tick de 10:12:30 era pulado pelo gate (7 min apos 10:05:30). Valores do motor (marca, marcador, R2/R3, rotulos `["nao_explicada","trajetoria_marca"]`) saem do motor real exatamente como o plano descreve; nenhum teste foi afrouxado.

**3. [Ajuste de teste] semente de `motorUltimoTick` antes do `/api/cycle` em `test_app_aberto_*`**: a passada das 11:00:28 lia o ultimo tick persistido de 10:40:30 (lacuna de 20 min -> R5-ATRASO). Semeado a instante - 3 min antes da passada tambem, o que reflete o tick global real (a cada poucos minutos).

**4. Teste de aviso de latencia**: `obslog` guarda os extras como texto; asserts comparam `str(...)`.

Fora isso, nenhum desvio.

## Pendencias (para o orquestrador)

1. Resultado de `test_fase3_operador.py` completo e `test_agent.py` no sandbox: rodados em background; ver o final deste SUMMARY ou o relatorio de retorno.
2. O marcador H-01 em sombra e em on e igual (asOf 10:12:00), mas a marca DIFERE (on lado_errado->limpa; sombra fica pendente): divergencia conhecida da trajetoria, sem linha divergente; documentar no runbook (53-12).
3. A passada rapida e a unica a rodar ciclo completo (com entradas/opcoes) para conta H-01 acordada; o tick periodico nunca (D-04).

## Known Stubs

Nenhum.

## Self-Check: PASSED

Arquivos existem (`server/tests/test_motor_scheduler.py`, `server/app/agent.py`); commits bf1eb189 e 2210dc5a existem; STATE.md e ROADMAP.md nao editados; nenhum `gsd-sdk` chamado.
