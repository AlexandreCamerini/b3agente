---
id: 261209-cot
type: quick
status: complete
origem: docs/AUDITORIA-disparo-ordens-2026-12-09.md (worktree wonderful-fermat-ca466b, não commitado)
achados: [A1, A2, A3, M4, M6, M7, M9]
---

# Cotação do agente até o fechamento (A1–A3, M4, M6, M7, M9)

Prova de produção (DNS Railway 08/12): o backend para de resolver `brapi.dev`
às 15:15 BRT — `brapi_budget` negando localmente com a fatia `spot`
(compartilhada com as telas) esgotada. De 15:15 a 16:55 nenhuma posição tem
stop/alvo/pendente avaliado, e o ciclo pula em silêncio.

## Premissas (decididas pela sessão orquestradora — não re-litigar)

- **A1a** fatia `agente` no `brapi_budget`, tirada da reserva; teto mensal
  15k e teto diário (cota ÷ 21) inalterados. Telas não consomem a fatia.
- **A1b** brapi negada/falha → o agente cai para o Yahoo (backup oficial,
  ADR-008), com `source: "yahoo"`, `fallback: true` e `motivoBrapi` no quote.
  Dado real e rotulado (princípio 4), não inventado.
- **A1c** um ticker = uma fonte dentro do ciclo (a chamada ao getter é única
  por ciclo; o lote de faltantes desce num `yahoo.get_quotes` só).
- **A2** sem cotação nunca some: obslog `agent` warn com motivo REAL
  (`orcamento`/`sem_token`/`http`/`yahoo_falhou`), evento no Diário com o
  mesmo motivo, push "sem cotação — stop/alvo não avaliados" ≤ 1/usuário/dia
  via `push.send_to_user` (assinatura intocada), só no `scheduler_loop`,
  só no pregão, respeitando a classe `protecao`.
- **A3** 1 linha obslog por tick de pregão: usuários, posições, fontes,
  sem cotação, executadas.
- **M4** `LAST_USER_RUN` não consome o intervalo quando faltou cotação em
  posição existente ou o ciclo levantou erro (usuário sem posição consome).
- **M9** try/except por posição: uma posição ruim não derruba as demais.
- **M7** snapshot-diario: log com `erro=` e nível warn quando `gravadas==0`.
- **M6** ADR-008: adendo corrigindo "Yahoo assume" para o agente.

## Fora de escopo (sessão `fix-push-sync`)
`push.py`, `_notify`, rotas `/api/cycle`, run-now, ciclo imediato em
`main.py`, `agent.py` ~60–100 (métricas de push), front.

## Aritmética (por que o fallback é a garantia real)
Teto/dia 714 → spot 408, delta 153, fund 30, **agente 81**, reserva 42.
13 tickers × ciclo de 15 min × 6h55 ≈ 364 req/dia: a fatia do agente
sozinha não cobre o pregão inteiro sem o cache compartilhado; ela só garante
que as telas não zerem o agente. Quem garante cotação até o fechamento é o
fallback Yahoo.

## Arquivos
- `server/app/brapi_budget.py`, `server/app/candle_provider.py`
- `server/app/agent.py` (ciclo, laço — fora das linhas 60–100)
- `server/app/snapshot_diario.py`
- `docs/adr/008-fonte-de-cotacoes-selecionavel.md`
- testes: `test_brapi_budget.py`, `test_candle_provider.py`,
  `test_fase3_operador.py`, novo `test_agente_cotacao_fallback.py`

## Riscos
- Fallback Yahoo vaza rede para testes que chegam ao getter real
  (TestClient → ciclo). Medir tempo da suíte antes/depois.
- Mistura de fontes ENTRE tickers no mesmo ciclo (aceito: cada decisão usa
  um preço de uma fonte só; ADR-008 atualizado).

## Critérios de aceite
1. Com as telas esgotando `spot`+reserva, `reservar("agente")` ainda passa.
2. brapi negada → quote do agente vem do Yahoo com `source=yahoo`,
   `fallback=True`, `motivoBrapi` estruturado; o stop dispara com esse preço.
3. Sem cotação nas duas fontes → evento no Diário com o motivo, obslog warn,
   push 1x/dia (2º tick no mesmo dia não reenvia).
4. `LAST_USER_RUN` não é consumido quando faltou cotação.
5. Posição corrompida não impede a venda por stop de outra.
6. Suíte canônica `bash scripts/executar.sh --testes` rodada no fim.
