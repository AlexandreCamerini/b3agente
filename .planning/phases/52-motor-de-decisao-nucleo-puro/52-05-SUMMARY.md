---
phase: 52-motor-de-decisao-nucleo-puro
plan: 05
subsystem: motor-de-decisao
tags: [T7, oraculo, nautilus, adr-028, cobertura]
requires: [52-04]
provides: [T7 oráculo, ADR-028, portão de cobertura]
affects: [Fase 2, Fase 3, Fase 4]
key-files:
  created:
    - server/tests/engine/apoio_replay.py
    - server/tests/engine/oraculo_t7.py
    - server/tests/engine/test_engine_t7_replay.py
    - server/tests/engine/test_engine_t7_oraculo.py
    - docs/adr/028-semantica-de-ordens.md
  modified: []
decisions:
  - "T7 por oráculo (caminho a), sem queda do timebox D-13"
  - "Cobertura já em 99,27%: test_engine_cobertura.py não foi criado (previsto no plano)"
metrics:
  completed: 2026-12-12
---

# Phase 52 Plan 05: T7, ADR-028 e portão de cobertura Summary

Oráculo NautilusTrader 1.231.0 confrontado com `decidir` sobre os candles 5m reais (49 cenários, 4 tickers): mesma barra em todos, gap coincide em 1 tick, toque nunca melhor que o oráculo; ADR-028 com matriz citada; cobertura 99,27%.

## Commits

- c65f6c43 test(52-05): T7 oráculo NautilusTrader e replay do motor sobre candles 5m
- 09a090d7 docs(52-05): ADR-028 semântica de ordens com matriz citada

## Tarefa 1: T7

TDD: o teste de replay foi escrito antes de `apoio_replay.py` (vermelho: `ModuleNotFoundError`), depois verde nas duas venvs. O oráculo passou na primeira tentativa do harness (nenhuma rodada de correção), então o timebox D-13 não caiu e `test_engine_t7_manual.py` não existe.

Resultado (tabela completa em `/private/tmp/claude-501/s/837007877811/scratchpad/t7-tabela.md`, gerada por `python -m tests.engine.oraculo_t7`):

| Tipo | Cenários | Dispararam | Observação |
|---|---|---|---|
| gap | 13 | 13 (R2) | 13/13 coincidem em 1 tick |
| toque | 36 | 24 (18 R3, 6 caíram em gap e foram R2) | 10 coincidem; 14 com motor abaixo do oráculo (-0,02 a -0,24); 0 com motor acima |
| toque sem disparo | - | 12 | nenhum dispara em nenhum dos lados |

Disparos em barras diferentes: 0. A divergência do toque é decisão D-04 (Nautilus preenche no gatilho, o motor executa a `min(gatilho, último)` = mínima), documentada no ADR-028 seção 5. Nenhuma regra do motor foi alterada.

Exemplo: MGLU3 02/12, gatilho 11,93: motor 11,69 (barra 1), Nautilus 11,93.

## Tarefa 2: ADR-028

`docs/adr/028-semantica-de-ordens.md`. Verificação automática: 19 funções citadas com SHA, todas presentes nas pesquisas; 8 ocorrências de `[a confirmar]`; os oito marcadores obrigatórios presentes; ADR-023 sem diff. Registra: entradas derivadas na Fase 2, watchdog 600 s × 750 s com proposta para a Fase 4, ATRIBUICAO "aguarda o juiz (Fase 3)", R7 estrito × "≥", grade 17:55 × `app.pregao.FECHAMENTO = (16, 55)` com a evidência dos carimbos de MGLU3 e a truncagem do Yahoo.

## Tarefa 3: cobertura e fronteira

Venv lateral: `331 passed`, cobertura de linhas de `boris_engine` **99,27%** (4 linhas não cobertas: decidir.py:67, opcoes.py:80, regras.py:93, watchdog.py:34) com `--cov-fail-under=90` atingido. Como já estava acima de 90%, `test_engine_cobertura.py` não foi criado (o plano prevê isso).

Venv compartilhada: `323 passed, 2 skipped` (T7 Nautilus e T8 `exchange_calendars` pulados por `importorskip`).

Portões de fronteira:
- imports de `app` em `boris_engine`: 0
- `git diff --name-only 6643dc9e -- server/app web`: vazio
- `git diff --stat 49311e02 -- server/app web`: vazio
- `git status --porcelain server/app web`: vazio
- `server/pyproject.toml`: inexistente
- `pragma: no cover` em `boris_engine`: 0

## Desvios

1. [Menor] O oráculo é armado com as 2 últimas barras do pregão anterior (compra na 1ª, stop ao fechar a 2ª), não só a última: com uma única barra a compra e o stop caem na mesma `on_bar` e o stop seria enviado sem posição fechada na conta CASH. Não muda a semântica comparada.
2. [Menor] `replay_motor` devolve `(barra, preço)` como no plano; foi acrescentado `replay_motor_detalhe` com a `regra_id` para o teste de gap checar a R2.
3. [Registro] A mensagem do commit c65f6c43 diz "50 cenários"; o número correto é 49.
4. `server/.coverage` (artefato do pytest-cov, já untracked antes do plano) não foi commitado. `STATE.md` e `ROADMAP.md` não foram editados por este executor (a fase fecha no orquestrador; mutadores do SDK proibidos pelo CLAUDE.md).
5. A suíte canônica `bash scripts/executar.sh --testes` não foi rodada (regra 4 do CLAUDE.md: é do orquestrador no fechamento).

## Known Stubs

Nenhum.

## Threat Flags

Nenhum. `nautilus_trader` (LGPL) só na venv lateral, fora de `requirements`; nada instalado.

## Self-Check: PASSED

Arquivos criados conferidos; commits c65f6c43 e 09a090d7 existem.
