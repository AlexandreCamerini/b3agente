---
phase: 53-motor-de-decisao-integracao
plan: 11
subsystem: provas-de-fechamento
tags: [motor, replay, piso-de-armacao, escritor-unico, d-03, d-13, r-05, d-09]
requires: [53-07, 53-09, 53-10]
provides: [tests/engine/apoio_loop.py, test_motor_replay_loop, test_motor_piso_classe, test_motor_unico_executor, test_motor_provas]
affects: [server/tests]
key-files:
  created:
    - server/tests/engine/apoio_loop.py
    - server/tests/test_motor_replay_loop.py
    - server/tests/test_motor_piso_classe.py
    - server/tests/test_motor_unico_executor.py
    - server/tests/test_motor_provas.py
  modified: []
requirements: [D-02, D-03, D-04, D-05, D-09, D-13, H-07, H-08]
completed: 2026-12-14
---

# Phase 53 Plan 11: provas de fechamento (replay pelo loop real, escritor unico, piso de armacao) Summary

Plano so de testes: nenhum arquivo de app mudou. Os incidentes T1/T2/T3 rodam pelo `agent.run_cycle_for` real (motor e `executor_estado` reais) e batem com o `decidir` puro; o escritor unico (D-03) e provado por espiao e por AST nominal (19 chamadas); o piso de armacao tem um guardiao de classe com contraste do motor puro; os casos D-13 (i)-(vii) passam pelo PUT real e pelo loop real. Nao houve achado de defeito de app: todos os testes passaram sem ajuste de regra.

## Commits

| Commit | Conteudo |
|--------|----------|
| 98480bba | Task 1: `apoio_loop.py`, `test_motor_replay_loop.py`, `test_motor_piso_classe.py` |
| 97912ca1 | Task 2: `test_motor_unico_executor.py` |
| 764046dc | Task 3: `test_motor_provas.py` |

Tarefas que tocam os mesmos arquivos: nenhuma (cada task tem arquivos proprios). `apoio_loop.py` ganhou `espiar_decisoes`/`decisoes_de` ainda dentro do commit da Task 1.

## Verificacao (saida real, sandbox)

`pytest -q tests/test_motor_replay_loop.py tests/test_motor_piso_classe.py tests/test_motor_unico_executor.py tests/test_motor_provas.py tests/test_motor_off_equivalencia.py tests/engine tests/engine/test_engine_opcoes.py::test_matriz_de_exercicio` -> **506 passed, 3 skipped** (os skips sao capturas de golden/oraculo opcionais; golden NAO regerado).

Por arquivo: `test_motor_replay_loop.py` 6 passed; `test_motor_piso_classe.py` 15 passed (10 celulas parametrizadas + `conta_inelegivel_ate_14h` + 4 contrastes); `test_motor_unico_executor.py` 14 passed; `test_motor_provas.py` 15 passed; `tests/engine` verde (T1/T2/T3 puros, `test_matriz_de_exercicio` = R7 estrita, H-08).

Acceptance greps: `checar_faixa(` no replay = 5 (>= 3); celulas do piso = 30 ocorrencias (>= 10); 4 contrastes = 4; `prova de abertura` = 2; ids `# A1..A5/P1/M1..M3/S-int` = 20 (>= 10); `Gate 53-13` presente no caso (i).

Sanidade por mutacao (nao commitada): trocar `executor_estado.piso_de_armacao` por `lambda *a, **k: None` faz a 1a celula do guardiao de classe falhar ("nenhuma execucao nova no tick-2": 2 != 0). O guardiao nao e vacuo.

## Verdades negativas (saida real)

A base da fase 53 e `2d70c4df` (commit dos planos, ultimo antes de `975cf6f5 feat(53-01)`). O `git merge-base HEAD main` (`090753f5`) NAO serve de base: o branch carrega a Fase 52 (motor puro, `boris_engine`) e quicks de `web/src` anteriores a fase 53, entao a checagem literal do plano contra o merge-base com main nunca sai vazia (mostra 11 arquivos / +1393 linhas, todos pre-fase-53).

- `git diff --stat 2d70c4df HEAD -- web/src web-admin server/boris_engine` -> vazio (H-07, H-08, D-05).
- `git diff --stat 2d70c4df HEAD -- web` -> `web/tests/test_motor_campos_servidor.mjs | 33 +` (unico arquivo novo em `web/`: guardiao estatico do 53-04, Gate 53-13 item 10 (a); fora da prova).
- `git diff -U0 2d70c4df HEAD -- server | grep -c "^[+-].*SERVER_BUILD_ID"` -> 0 (D-02).
- `VERSAO_MOTOR == "1.1.0"` afirmado em `test_motor_provas.py::test_negativa_versao_do_motor_nao_mudou`.

## O que cada arquivo prova

- `apoio_loop.py` (harness, sem prefixo `test_`): `rodar_tick` emula o laco (`registrar_tick` + `run_cycle_for(tick_em=...)` + `motorUltimoTick`; `avaliar=False` so registra o tick), `getter_de_ticks` (com e sem a chave `frescor`), `reiniciar_processo`, `execucoes_como_objetos` (datetime BRT aware para `checar_faixa`), `decidir_puro` (monta a `Cotacao` pelo MESMO `motor_insumos.cotacao_do_getter` do ciclo) e `espiar_decisoes` (unico monkeypatch no caminho do motor, e delega). Reaproveita `conn_real/pos_real/getter_real` do 53-09 por import de nome.
- Replay: T1 laco vivo (R2 a 27,89, igual ao puro sobre o carimbo GRAVADO e a expectativa da Fase 52), T1 1o tick do processo (R2 a 27,89), T1 nao observado (contraste literal da leitura (A): R3 `gatilho_atingido` a 27,94, hora_gatilho 10:11, igual ao puro com criada_em efetivo 10:05:47; e o puro com o carimbo gravado daria R2), T2 (9,68), T3 (R5-ATRASO 34,40 e 48,05, `hora_gatilho` None, `sem_candles`), T1 em sombra (legado vende 27,16, motor ENFILEIRA R1, linha divergente rotulada em `execucoes_sombra`). `checar_faixa` em todos os casos com candle da fixture.
- Piso de classe: 10 celulas + `sinalizar_estudo` + `conta_inelegivel_ate_14h` + 4 contrastes (laco parado 14h -> gap tardio a 27,60; ticker observado sem cotacao valida ate 10:12 -> R2 a 27,60, com contraste nao-observado -> R3 a 27,89; intervalMin conta nao devida no nascimento -> so R3 e piso 10:12:00; caso 3 no 1o tick -> R2 a 27,60). Cada celula afirma o contraste do `decidir` puro (carimbo da vespera -> venda por gap) e que a `Ordem` do tick-2, se montada, nasce com criada_em >= 11/12 10:00.
- Escritor unico: espiao (on: `store.sell` proibida, `aplicar` 1x, 1 linha em `execucoes`; off: `store.sell` 1x, `aplicar` 0x), AST nominal com as 19 tuplas (17 externas + 2 internas de `store.py`), `executor*.py`/`motor_*.py`/`despertador.py`/`calendario_pregao.py` com zero sitios, `venda_nucleo(` so em `store.sell` e `executor.aplicar`, 7 testes sinteticos de deteccao (alias `from . import store as s`, `import app.store as X`, `from .store import sell as y`, nome solto em `store.py`, rota `sell` sem import de store nao conta, `venda_nucleo` em outra funcao) e a ordem textual do desvio de `on` antes de `pnl = store.sell(` (contagem 1).
- Provas: R-05 (2 linhas de chaves diferentes no mesmo instante), D-09/R-04 (call valida e opcao corrompida strike 0: nada vende, `naoExecutado` lastro), D-13 estreita (i) MGLU3 3 variantes (ref 9,90 / sem ref / ref 9,80), (ii) T1 com ref 28,40 -> R2 a 27,89 dentro da faixa, (ii-b) sem referencia e (ii-c) ref 27,50 -> nada vende e 1 `lado_errado_ao_salvar`, (iii) adendo (marca limpa, `stopCriadaEm` inalterado, marcador MGLU3 11:41:00, R3 a 9,80 igual ao puro com criada_em efetivo), (v) armadilha (07/12 escolhido por `pregao.is_trading_day`), (vi) reenvio as 10:02 nao renova `salvoEm` e executa R2, (vii) stop armado + reenvio + cache velho executa R3, (iv) PUT -> acordar -> passada rapida com `TestClient(main.app)` sem `with`: 0 execucoes e exatamente 1 `naoExecutado` em 2 passadas.

## Deviations from Plan

**1. [Divergencia de texto do plano] Horario do T3.** O plano diz "retomada 10:12:42"; o caso de engine (`dt(10, 12, 42)`) e dia 10, **12:42:00** (deploy do incidente as 12:41), com `as_of` 12:41. O teste usa 12:42 e `motorUltimoTick` 10:00 (os numeros 34,40 e 48,05, R5 atrasada, `sem_candles` conferem). Com 10:12:42 o motor enfileira por `abertura_sem_prova`, o que nao e o caso T3. Sem mudanca de app.

**2. [Ajuste de contrato] `motivo` das execucoes.** A tabela `execucoes` so tem `motivo_hora_gatilho`; o `motivo` da Decisao (`gatilho_atingido`, `gap_da_abertura_executado_a_mercado`, `gatilho_cruzado_na_abertura`) e afirmado pelo espiao de `decidir_escopo` (`ContextoDecisao.decisoes`), nao pela linha do banco.

**3. [Ajuste de dado] `appMode` Estudo.** O valor valido e `"estudo"` (`set_config` ignora `"educacional"` em silencio; o teste legado `test_on_estudo_nunca_recebe_nao_executado` de fato roda em Modo Estudo por default). A variante da celula `sinalizar` em Estudo usa `"estudo"`.

**4. [Escopo da verificacao] Base do git.** Ver "Verdades negativas": checagem contra `2d70c4df`, nao contra `merge-base main`.

**5. Celula extra.** `sinalizar_estudo` (variante de Estudo da celula `sinalizar`) entra como celula propria do parametrizado, alem das 10 do plano.

Nenhum achado de defeito de app. Nenhum teste foi afrouxado. `files_modified` do plano respeitado (so testes).

## Pendencias

### Suite canonica (fechamento): RODADA em 2026-12-14 fora do sandbox (Alex, no terminal)

O executor deste plano nao roda a suite canonica (CLAUDE.md, estrategia de execucao, regras 3 e 4; o sandbox tambem nega rede). Comando exato, fora do sandbox, Bash direto, uma vez no fechamento (depois de `npx cap copy ios` se a onda tocou `web/`; esta onda nao tocou):

```
bash scripts/executar.sh --testes
```

Colar aqui a saida (passed/failed das duas suites, pytest do backend + `web/tests/*.mjs`, e o codigo de saida). Sem ela a fase NAO fecha (revisao 4, W-i).

Saida (2026-12-14, HEAD dabe6f3a, inclui os fixes WR-01..WR-04; rodada pelo Alex no proprio terminal, fora do sandbox):

```
== Suites do backend ==
5474 passed, 8 skipped, 3 xfailed, 1296 warnings in 236.78s (0:03:56)

== Suites web ==
todos [OK] (nenhum [FAIL] na listagem; inclui web/tests/test_motor_campos_servidor.mjs e test_api_parity.mjs)
```

Codigo de saida nao impresso na saida colada; nenhuma falha em nenhuma das duas suites. Os arquivos lentos no sandbox (test_push_payload, test_fase3_operador, test_agent, test_agente_sem_cotacao, test_opcoes_collar_rota) passaram aqui.

### Outras pendencias

1. `tests/test_push_payload.py` (verify da Task 2 do plano): nao rodado, bate em Yahoo (rede negada no sandbox, passa de 60 s). Fecha na suite canonica fora do sandbox. O guardiao AST nao depende dele.
2. Testes lentos herdados do 53-09/53-10 (`test_fase3_operador`, `test_agent`, `test_agente_sem_cotacao`): idem, suite canonica.
3. `SERVER_BUILD_ID`, deploy e checagens de producao: nao aplicaveis neste plano (D-02: nenhum plano altera build id, faz deploy ou push). Nada marcado como feito.
4. Registro para o runbook (53-12): o replay T3 so reproduz o numero do motor puro com `ultimo_tick` anterior e `candle_cache` vazio (`sem_candles`); com candles reais no cache a `hora_gatilho` sai reconstruida (comportamento do motor, ja provado em `test_engine_casos_t3_t4_t5.py`).

## Known Stubs

Nenhum.

## Threat Flags

Nenhum (so testes).

## Self-Check: PASSED

Arquivos existem (`apoio_loop.py`, `test_motor_replay_loop.py`, `test_motor_piso_classe.py`, `test_motor_unico_executor.py`, `test_motor_provas.py`); commits 98480bba, 97912ca1 e 764046dc existem; STATE.md e ROADMAP.md nao editados; nenhum `gsd-sdk` chamado; somente arquivos proprios foram staged.
