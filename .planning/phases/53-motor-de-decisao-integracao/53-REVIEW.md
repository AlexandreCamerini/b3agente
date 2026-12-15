---
phase: 53-motor-de-decisao-integracao
reviewed: 2026-12-14T00:00:00Z
depth: standard
files_reviewed: 14
files_reviewed_list:
  - server/app/db.py
  - server/app/brapi.py
  - server/app/yahoo.py
  - server/app/candle_provider.py
  - server/app/calendario_pregao.py
  - server/app/motor_insumos.py
  - server/app/store.py
  - server/app/executor_estado.py
  - server/app/executor.py
  - server/app/skill_ref.py
  - server/app/despertador.py
  - server/app/main.py
  - server/app/motor_sombra.py
  - server/app/agent.py
findings:
  critical: 0
  warning: 5
  info: 4
  total: 9
status: issues_found
---

# Phase 53: Code Review Report

**Reviewed:** 2026-12-14
**Depth:** standard (diff 2d70c4df..HEAD; main.py/agent.py só hunks + contexto)
**Status:** issues_found

## Summary

A aritmética de dinheiro está centralizada em `store.venda_nucleo` e o executor não recalcula pnl; a transação `BEGIN IMMEDIATE` sob `ORDER_LOCK` é coerente (sem await, `commit=False`, rollback em BaseException, recusa de transação alheia). A equivalência em `off` se sustenta (colunas/tabelas novas inertes, `sell` produz as mesmas entradas de histórico, guarda D-13 inerte sem marca). A sombra só escreve em `execucoes_sombra` e no marcador global do piso. Nenhum BLOCKER provado. Os achados abaixo são falhas silenciosas e de robustez, todos em `on` (ou no contrato rota-despertador-laço).

## Warnings

### WR-01: falha total de `ciclo_a1` em `on` é muda para o usuário; o contador `contar_falha_interna` é código morto

**File:** `server/app/agent.py:1923-1927`, `server/app/executor.py:258-263,555-571`
**Issue:** Se `executor.ciclo_a1` levanta (tipicamente `decidir_escopo`: erro de banco em `kv_get`, `ler_marcadores`, bug no motor), o `except` só chama `obslog.log` e `contar_falha_interna(scope)`. Esse contador só é lido dentro de `ciclo_a1` (linha 558), no ramo `afetados`, que não roda quando `ciclo_a1` já levantou. Resultado: o aviso "falha interna repetida" + `naoExecutado: falha_interna` (T-53-09-08) nunca é emitido para esse caminho. Em `on` o legado de A1 está desligado (`continue` na linha 1706), então o stop/alvo fica sem proteção a cada ciclo, sem evento no Diário e sem push; só o obslog (buffer em memória) registra. Contraria o princípio 9 e a intenção declarada em W-f. Cenário: uma posição com dado que faz `decidir_escopo` levantar fora dos try internos faz todo o escopo perder proteção indefinidamente sem o usuário saber.
**Fix:** No `except` de `agent.py`, depois de `n = executor.contar_falha_interna(scope)`, se `n > executor._LIMITE_FALHAS` e `par["mode"] == "executar"` emitir `_aviso_diario(..., "avisoFalhaInterna", ...)` com `naoExecutado` para cada posição com marco armado. Zerar o contador no caminho de sucesso (hoje só zera no ramo `else` de `ciclo_a1`).

### WR-02: `except sqlite3.IntegrityError` em `aplicar` trata qualquer violação como "ja_executada"

**File:** `server/app/executor.py:148-150`
**Issue:** `IntegrityError` cobre UNIQUE e também NOT NULL/CHECK. A tabela `execucoes` tem várias colunas NOT NULL (`ordem_id`, `ticker`, `preco_gatilho`, `regra_id`, `versao_motor`, ...) e só `idade_cotacao_s/fonte/cotacao_as_of/modo` são pré-validadas por `inserir_execucao`. Uma violação não-UNIQUE (ex.: `regra_id` vazio/None por regressão no motor) vira `saida = "ja_executada"`, que em `ciclo_a1` (linha 466) é só `obslog` nível info. A venda nunca ocorre, a cada ciclo, sem aviso. Falha de lógica disfarçada de idempotência.
**Fix:** Distinguir pela mensagem (`"UNIQUE constraint failed: execucoes.user_id, execucoes.chave_idempotencia" in str(e)`) e tratar o resto como `falha_interna` (recusa com motivo próprio, contabilizada em `afetados`).

### WR-03: `venda_nucleo` (fonte única) não valida `price`

**File:** `server/app/store.py:689-720`
**Issue:** Valida `qty` mas não `price`. Preço `None`/NaN/<=0 passa: `round((price - avg) * qty, 2)` com NaN produz `nan`, `cash` vira NaN e `json.dumps` grava `NaN` (JSON inválido para o front). `store.sell` legado já tinha o buraco, mas agora a função é o contrato único do executor e deveria ser fail-closed (princípio 4/5). Hoje o preço do executor vem do motor (validado a montante), então é defesa em profundidade, não falha ativa.
**Fix:** No início: `if isinstance(price, bool) or not isinstance(price, (int, float)) or not math.isfinite(price) or price <= 0: raise ValueError("Preço de venda inválido.")`.

### WR-04: pedido de despertar pode ser perdido ou ficar sem consumidor enquanto a rota afirma sucesso

**File:** `server/app/despertador.py:450-461`, `server/app/main.py:5747-5762,5822-5832`, `server/app/agent.py:2243-2244`
**Issue:** Em `on` dentro do pregão, `/api/cycle`, run-now e o ciclo imediato deixaram de executar e só chamam `despertador.acordar`, que sempre devolve `True`, mesmo sem laço registrado (task do scheduler morta, `desregistrar` após cancelamento, startup ainda não registrou). A rota responde `acordado: True` / "Proteções conferidas pelo servidor em instantes". Além disso `_passada_rapida` drena a fila antes de checar; se o escopo levanta em `run_cycle_for`, o `except` só faz `print` e o pedido não é reenfileirado; se kill-switch/pregão virou falso entre a rota e a passada, o pedido é descartado. O usuário vê "conferido em instantes" e nada acontece até o próximo tick (até `intervalMin`, 15 min por padrão). Antes da fase o ciclo da rota rodava inline e não dependia do laço estar vivo. Risco de regressão de confiança, não de dinheiro (o tick ainda protege).
**Fix:** `acordar` devolver `False` quando `_LOOP is None`; a rota usar isso para cair no corpo legado ou informar `acordado: False`. Em `_passada_rapida`, reenfileirar (ou logar em obslog nível warn) no `except` por escopo.

### WR-05: sombra em `sombra` escreve estado do usuário via guarda legada

**File:** `server/app/agent.py:1471-1483,1714-1722`
**Issue:** O requisito de isolamento da sombra diz "sem escrita em estado do usuário". `_guarda_marca_nao_validado` roda também em `_modo == "sombra"` e chama `store.atualizar_marca_nao_validado` (kv_set de `positions` com commit), podendo limpar ou piorar `marcoNaoValidado` de uma posição real. Está documentado como guarda de rollback D-02/D-13 (e `fora_do_laco` restringe), então é decisão de desenho, mas o docstring de `motor_sombra` ("Nada aqui toca carteira") e o critério de isolamento ficam falsos no nível do ciclo. Também grava o marcador global `motorPisoArmacao` em sombra (documentado).
**Fix:** Se a intenção é sombra 100% inerte, passar `persistir=False` à guarda quando `_modo == "sombra"` (só calcular/bloquear). Caso contrário, registrar a exceção no DECISIONS e no runbook 53-12.

## Info

### IN-01: `execucoes_sombra` cresce sem retenção
**File:** `server/app/db.py:237-265`, `server/app/motor_sombra.py:registrar`
**Issue:** Uma linha por (ticker, marco) divergente/executada por tick por conta, sem purge nem dedupe no banco (o dedupe de `_LOG_VISTOS` é só do log). Em Railway com disco efêmero e SQLite único, semanas de sombra inflam o banco.
**Fix:** Purga por `criado_em` (ex.: 30 dias) no `_gravar_ultimo_tick` ou job diário.

### IN-02: escritas de posição fora de `ORDER_LOCK` podem sobrescrever a venda do executor
**File:** `server/app/executor.py:97-147`
**Issue:** `aplicar` serializa com `ORDER_LOCK` e com `BEGIN IMMEDIATE`, mas `set_position`, `buy` em trilhas sem lock e qualquer rota síncrona de thread-pool que faça read-modify-write de `positions` sem `ORDER_LOCK` leem fora da transação e regravam o blob depois do COMMIT (lost update: posição vendida reaparece, `cash` divergente). É a classe de bug já conhecida do repo (comentário em `agent.py:1836`); o executor não a cria, mas a "atomicidade" de `aplicar` não protege contra ela. Nota de risco, não regressão.
**Fix:** Auditar os mutadores de `positions/cash/history` sem `ORDER_LOCK` (`set_position`, opções) ou reler dentro de `transacao`.

### IN-03: `_position_on` compara valor reenviado por igualdade float estrita
**File:** `server/app/main.py:3302-3310` (hunk `_position_on`, `valor == pos.get(marco)`)
**Issue:** O reenvio de marco "igual ao gravado" evita revalidar. Se o store arredonda/normaliza o valor ao gravar e o cliente reenvia o digitado (ex.: 10.005 vs 10.01), a comparação falha, o marco é tratado como alterado, o carimbo `CriadaEm` é renovado e a marca D-13 pode ser re-gravada, descartando o `salvoEm` original que a regra existe para preservar. Baixo impacto.
**Fix:** Comparar com tolerância (`abs(a-b) < 0.005`) ou normalizar por `round(x, 2)` dos dois lados.

### IN-04: `_FALHAS_INTERNAS`, `_LOG_VISTOS`, `_MEDIDOS`, `_ESTADO_TICK` são dicts/sets de módulo sem lock
**File:** `server/app/executor.py:249`, `server/app/motor_sombra.py:155,200`, `server/app/executor_estado.py:375`
**Issue:** Todos são acessados só do event loop hoje (ciclo e passada são `async` no mesmo loop), então sem corrida. Se algum chamador passar a rodar `ciclo_a1`/`sombra` em thread-pool (o próprio `sombra_somente` é "SÍNCRONA"), há mutação concorrente de dict durante iteração em `medir_abertura` (`for k in [k for k in _MEDIDOS...]`) e `_dia_estado`. Registrar a premissa "só no loop" em docstring evita regressão.
**Fix:** Comentário de invariante ou `threading.Lock` fino.

## Resolução

Aplicada em 2026-12-14 (gsd-code-fixer). Escopo: Critical + Warning; Info fora de escopo.

| Achado | Resultado | Commit |
|--------|-----------|--------|
| WR-01 | fixed | f19a37c3 — `executor.falha_total_ciclo` (conta + aviso `avisoFalhaInterna`/`naoExecutado` após o limite, deduplicado por dia); agent.py chama no `except` de `ciclo_a1`. A1 legado segue desligado em `on` (D-03). O zeramento do contador no sucesso já existia (`ciclo_a1`, ramo sem `afetados`). |
| WR-02 | fixed | 02f1786c — só `UNIQUE constraint failed` vira `ja_executada`; demais `IntegrityError` viram `falha_interna` (log de erro, nada gravado, entra em `afetados`). |
| WR-03 | fixed | f6aa16bb — `venda_nucleo` recusa preço None/bool/não numérico/NaN/inf/<=0 com `ValueError("Preço de venda inválido...")` antes de tocar estado; `aplicar` converte em `falha_interna` com rollback (sem chamada nova no bloco, guardião AST intacto). Golden `test_motor_off_equivalencia` verde, não regenerado. |
| WR-04 | fixed | 67632e68 — `despertador.acordar` devolve False sem laço (ou laço fechado); `/api/cycle` e run-now respondem `acordado: False` com mensagem honesta; `_passada_rapida` reenfileira no `except` (log obslog, teto de 3 falhas seguidas por escopo para não girar). Guardiões `test_acordar_sem_loop_enfileira`, `test_cycle_on_pregao_so_acorda`, `test_run_now_on_acorda_sem_executar` atualizados com NOTA datada (contrato mudou). Pedido descartado por kill-switch/fora do pregão em `_passada_rapida` mantido: é fail-closed documentado. |
| WR-05 | skipped — decisão de desenho (D-13 item 6) | — (rollback D-02; ver DECISIONS.md e docs/OPERACAO-motor-executor.md) |

Testes: `test_motor_*.py`, `test_marcos_rotas.py`, `test_skill_ref.py` verdes (638 + 49 passed, 1 skipped).

---

_Reviewed: 2026-12-14_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_

**Decisão do Alex (2026-12-14):** o teto de 3 retentativas seguidas por escopo na passada rápida (`_MAX_RETENTATIVAS_PASSADA`, acrescentado no fix do WR-04) fica. Resposta literal: "Mantenha o teto".
