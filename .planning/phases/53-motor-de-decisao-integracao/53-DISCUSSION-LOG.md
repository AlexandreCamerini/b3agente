# Phase 53: Motor de Decisão — Fase 2: integração - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-12-12
**Phase:** 53-motor-de-decisao-integracao
**Areas discussed:** Ativação e rollback, Quais caminhos migram, Trailing e alvo dinâmico, Gatilhos HTTP e PUT, Insumos da cotação

**Nenhuma resposta do Alex nesta sessão.** O `AskUserQuestion` foi bloqueado pelo hook de sessão autônoma ("escolha a opção mais conservadora e reversível e registre"). A coluna "Selected" marca a escolha provisória do Claude, registrada em `DECISIONS.md`.

**Confirmação (2026-12-12):** o Alex respondeu "Confirmo todas": D-01..D-09 aceitas como marcadas, sem troca.

---

## Ativação e rollback

| Option | Description | Selected |
|--------|-------------|----------|
| Env `off`/`sombra`/`on`, padrão `off` | Sombra por ≥ 2 pregões, rollback por env sem deploy | ✓ |
| Virada direta | Motor executa assim que publicado; rollback = reverter deploy | |

**Choice:** provisória, a mais reversível.

## Quais caminhos migram

| Option | Description | Selected |
|--------|-------------|----------|
| Só A1 (stop/alvo de ação) | A5/P1 fora (motor sem tipo de entrada); A2/A3/A4 na Fase 3 | ✓ |
| A1 + A5 + P1 | Exige estender contrato e subir `VERSAO_MOTOR` | |
| A1 + vencimento com corte novo | Antecipa parte da Fase 3 sem o juiz de opções | |

## Trailing e alvo dinâmico

| Option | Description | Selected |
|--------|-------------|----------|
| Cálculo fica no app, catraca regrava `criada_em` | Motor intocado | ✓ |
| Cálculo entra no motor | Mudança de contrato e de versão | |

## Gatilhos HTTP e PUT

| Option | Description | Selected |
|--------|-------------|----------|
| Só acordam o loop (com `on`), formato preservado; PUT só com cache | Meta ≤ 5 s para acordar, PUT < 1 s | ✓ |
| Manter execução síncrona nos gatilhos | Repete a origem do incidente MGLU3 | |

## Insumos da cotação

| Option | Description | Selected |
|--------|-------------|----------|
| Só campos já presentes no payload; sem candles 5m | Zero requisição nova; R2 enfileira sem abertura provada | ✓ |
| Buscar candles 5m por ticker no tick | Melhora R2/R5, custa orçamento | |

## Venda coberta em A1 (levantada na revisão)

| Option | Description | Selected |
|--------|-------------|----------|
| Passar CALLs vendidas, sem link: R6 bloqueia a saída inteira | Sem call descoberta; parte livre sem proteção até a Fase 3 | ✓ |
| Não passar CALLs | Motor venderia a posição inteira: incidente 5 | |
| Estender `Ordem` à quantidade livre | Mantém a proteção da parte livre; bump de `VERSAO_MOTOR` | |

## Claude's Discretion

Forma da tabela `execucoes` e da trilha de sombra; reuso do push "não executado"; cancelamento de saídas irmãs; nome e local do módulo executor.

## Deferred Ideas

Remoção do legado pós-virada; A5/P1 pelo motor; candles 5m no tick; Fase 3 (opções); Fase 4 (API, rótulos, watchdog); revisão dos 900 s.
