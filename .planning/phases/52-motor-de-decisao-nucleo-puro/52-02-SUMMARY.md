---
phase: 52-motor-de-decisao-nucleo-puro
plan: 02
subsystem: boris_engine/calendario
tags: [calendario, b3, t8, tdd]
requires: ["52-01"]
provides: ["CalendarioB3", "Grade", "feriados_b3", "pascoa", "vencimento_mensal"]
key-files:
  created:
    - server/boris_engine/calendario.py
    - server/tests/engine/test_engine_calendario.py
    - server/tests/engine/test_engine_t8_oraculo_calendario.py
  modified:
    - server/boris_engine/__init__.py
metrics:
  completed: 2026-12-12
---

# Fase 52 Plano 02: Calendário B3 Summary

Calendário B3 puro (feriados, grade horária por data com troca no DST americano, Cinzas 13:00, vencimento mensal, overrides por construtor), guardião de feriados contra `app.pregao` (2020–2035) e oráculo `exchange_calendars` verde na venv lateral.

## Commits
- 7703f6fb feat(52-02): calendário B3 do motor (tarefas 1 e 2)
- f86a438f test(52-02): oráculo exchange_calendars (tarefa 3)

## Testes
- venv compartilhada: `pytest tests/engine -q` = 125 passed (oráculo pulado: "could not import 'exchange_calendars'" no arquivo isolado).
- venv lateral: `pytest tests/engine -q` = 125 passed; oráculo isolado = 4 passed.
- `git diff --stat 49311e02 -- server/app web` vazio.

## Divergências BVMF × motor
Nenhuma. O oráculo passou de primeira para as datas de sessão de 2026-01-01 a 2027-12-10 e para a abertura 13:00 das Cinzas (18/02/2026, 10/02/2027); `DIVERGENCIAS_CONHECIDAS` ficou vazio. O fechamento não é comparado (BVMF fixa 18:00).

## Deviations from Plan
- [Tarefas 1 e 2 num só commit] O arquivo de teste foi escrito inteiro antes da implementação (RED confirmado: ModuleNotFoundError) e implementado de uma vez; `git add -p` é interativo e não é suportado, então não houve commits separados por tarefa.
- [Tarefa 3] Sem etapa RED observável: o oráculo passou de primeira (sem divergências), então não houve vermelho a ver.
- `GRADE_VERAO_EUA.pre_inicio` = 09:30 e a interação do after de vencimento com o after diário no verão estão marcados `[a confirmar]` no código (4 ocorrências).

## Pendências para o ADR-028 / Fase 2
- `app.pregao.FECHAMENTO = (16, 55)` é a grade de verão fixa; no inverno americano o contínuo vai a 17:55 (OC 055/2026-VNC).
- Série 5m do Yahoo truncada na janela `regular` dele (sem 17:00–17:55 no inverno); carimbos de fechamento de MGLU3 em 11/12 corroboram o OC 055.
- Grade de verão de 2027 = repetição de 2026 `[a confirmar]`.

## Known Stubs
Nenhum.

## Self-Check: PASSED
