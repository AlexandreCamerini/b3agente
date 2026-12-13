# Fase 53: Motor de Decisão — Fase 2: integração - Mapa de padrões

**Mapeado:** 2026-12-12
**Arquivos analisados:** 22 (2 novos de app, 7 modificados de app, 1 harness novo, 5 testes novos, 4 testes a reconciliar com nota, 3 docs sem análogo)
**Análogos encontrados:** 19 / 22 (3 sem análogo direto, ver "Sem análogo")
**Base:** `53-CONTEXT.md` (D-01..D-13, H-01..H-08 travadas) e `53-RESEARCH.md` (linhas citadas são do HEAD `7682b06c`; as de `agent.py` e `main.py` foram reconferidas com grep nesta data)

## Classificação dos arquivos

| Arquivo | Novo/Modif. | Papel | Fluxo de dados | Análogo mais próximo | Qualidade |
|---|---|---|---|---|---|
| `server/app/executor.py` | novo | service (executor único de A1) | event-driven + transacional (CRUD) | `store.sell` (`store.py:992`) + `agent._gatilho_saida` (`agent.py:1228`) | role-match |
| `server/app/calendario_pregao.py` | novo | utility (adaptador) | transform | `server/app/pregao.py` (`grade` 174, `is_trading_day` 255) + Protocol `boris_engine/tipos.py:221` | role-match |
| `server/app/db.py` | modif. | config/persistência | CRUD | `kv_set` (452-459) + `signal_ledger` (264) e `put_suggestions` (314) para a tabela | exact |
| `server/app/store.py` | modif. | service (carteira) | CRUD | `set_position` (648-693), `buy` (916), `sell` (992) | exact |
| `server/app/brapi.py` | modif. | service (fonte de dados) | request-response | `_map_quote` (190-207) | exact |
| `server/app/yahoo.py` | modif. | service (fonte de dados) | request-response | `_map_quote_row` (102-118), `_quote_chart` (133-143) | exact |
| `server/app/candle_provider.py` | modif. | service (fonte de dados) | request-response | `get_quote` (513), `get_quotes_exclusive` (712-727) | exact |
| `server/app/agent.py` | modif. | service (loop/scheduler) | event-driven | `_run_cycle_inner` (1432), `scheduler_loop` (2011), `_aviso_diario` (1320) | exact |
| `server/app/main.py` | modif. | controller (rotas) | request-response | `position` PUT (3252-3308), `_ciclo_com_push` (5673), `_disparar_ciclo_imediato` (5700) | exact |
| `server/app/frescor.py` | modif. (mínimo, se houver) | utility (válvula/relógio) | transform | `max_idade_s` (79-86), `agora_brt` (89-91) | exact |
| `server/app/skill_ref.py` | condicional | config (textos) | — | `PUSH_CORPOS_NAO_EXECUTADO` (429) | role-match |
| `server/tests/engine/apoio_loop.py` | novo | test harness | batch/replay | `tests/test_frescor_ciclo.py` `_conn` (50-64) + `tests/engine/apoio_replay.py` | role-match |
| `server/tests/test_motor_executor_*.py` | novos | test | — | `tests/test_frescor_ciclo.py`, `tests/test_execucao_fora_pregao.py` | exact |
| `server/tests/test_motor_replay_loop.py` | novo | test (replay T1/T2/T3) | batch | `tests/engine/test_engine_casos_t1_t2_t6.py`, `apoio_fixtures.checar_faixa` (54) | role-match |
| `server/tests/test_motor_unico_executor.py` | novo | test (guardião de fonte) | — | `tests/fonte_python.py` + `test_push_payload.py:190` | role-match |
| `server/tests/test_motor_calendario_h05.py` | novo | test (guardião H-05) | — | `tests/engine/test_engine_calendario.py` | role-match |
| `server/tests/test_frescor_getter.py` | modif. (aditivo + NOTA) | test | — | `test_brapi_map_quote_retem_carimbo_e_chaves_antigas` (22-27) | exact |
| `server/tests/test_marcos_rotas.py` | modif. (NOTA datada) | test | — | testes de 400 da Fase 50 (63, 90, 102) | exact |
| `server/tests/test_fase3_operador.py` | modif. (re-ancorar, NOTA) | test | — | `:275-310` | exact |
| `DECISIONS.md`, `docs/adr/028-*.md`, `CLAUDE.md` (nota R-06) | modif. (docs) | doc | — | sem análogo de código | sem análogo |
| `server/app/executor_estado.py` (53-05) | novo | service (montagem das entradas do motor, sem escrita de carteira) | transform | `agent._pos_efetiva` (`agent.py:1219`) e `agent.agent_params` (`agent.py:1116`) para ler posição/regras; `candle_cache.peek` (`candle_cache.py:147`) para leitura só de cache | role-match |
| `server/app/motor_insumos.py` (53-03) | novo | utility (válvula ao vivo + adaptadores puros) | transform | `frescor.max_idade_s` (`frescor.py:80`, env lida a cada chamada), `frescor.avaliar` (94), `pregao.corte_vencimento` (`pregao.py:228`) | role-match |
| `server/app/despertador.py` (53-07) | novo | utility (estado de módulo thread-safe) | event-driven | estado de módulo do agente `NEXT_RUN_AT` (`agent.py:58`), `_CYCLE_BUSY` (63), `LAST_USER_RUN` (68); módulo pequeno sem import de agent/main no molde de `frescor.py` | partial |
| `server/app/motor_sombra.py` (53-08) | novo | service (trilha de auditoria isolada) | batch/append-only | `signal_ledger.registrar_linhas` (`signal_ledger.py:48`, escrita de auditoria em tabela própria) + dedupe diário de `agent._aviso_diario` (`agent.py:1320`) | role-match |
| `server/tests/test_motor_calendario_h05.py`, `test_motor_insumos.py` | novos | test | — | `tests/engine/test_engine_calendario.py` (oráculo `CalendarioB3`) e `tests/test_frescor_getter.py` | role-match |
| `server/tests/test_motor_despertador.py`, `test_motor_scheduler.py` | novos | test (asyncio/threads) | — | `tests/test_fase3_operador.py:275-310` (laço) e `tests/test_api_cycle_em_andamento.py` | partial |
| `server/tests/test_motor_sombra.py`, `test_motor_ciclo_*.py`, `test_motor_rollback_guarda.py`, `test_motor_provas.py` | novos | test | — | `tests/test_frescor_ciclo.py` (harness `_conn`/`_getter`, 40-75) | exact |
| `web/tests/test_motor_campos_servidor.mjs` (53-04, revisão 2) | novo | test (guardião estático de fonte) | — | `web/tests/test_ordens_pendentes_client.mjs:150-153` (regex sobre `persistenceSrc` em `_adotarCarteiraDoServidor`) | exact |
| `docs/OPERACAO-motor-executor.md` (53-12) | novo | doc (runbook) | — | `docs/OPERACAO-ledger-de-sinais.md` (formato de runbook do projeto) | role-match |

Não tocar: `web/src/App.jsx` e `web/src/persistence.js` (ver "Não tocar").

## Atribuições de padrão por arquivo

### `server/app/executor.py` (service, event-driven + transacional)

**Análogos:** `store.sell` (`store.py:992-1043`) para a aritmética de venda; `agent._gatilho_saida` (`agent.py:1228`) para o gatilho legado que continua em `off`/`sombra`.

**Miolo de venda a extrair** (`store.py`, `sell`; `pnl` ~1032, gravação `kv_set` ~1040-1042):
```python
pnl = round((price - pos["avg"]) * sold, 2)
if sold >= pos["qty"]:
    positions = [p for p in positions if p["t"] != t]
else:
    pos["qty"] = pos["qty"] - sold  # parcial: avg preservado
cash = round(cash + sold * price, 2)
history.insert(0, {"date": now_str(), "type": "VENDA", "t": t, "qty": sold, "price": round(price, 2), "pnl": pnl,
                    "status": "executada", "motivo": motivo, "origem": origem})
```
Extrair para `store.venda_nucleo(...)` (função pura sobre listas já lidas, devolve `(positions, cash, history, pnl)`); `sell` legado passa a chamá-la e grava como hoje. O executor reutiliza o núcleo. Não duplicar `(price - avg) * qty` (guardião `test_push_payload.py:190`).

**Padrão transacional** (a ser respeitado no executor; sem `await` entre `BEGIN IMMEDIATE` e `COMMIT`, R-01):
```python
def aplicar(conn, uid, dec, ordem, ctx):        # síncrona de ponta a ponta
    with store.ORDER_LOCK:
        with db.transacao(conn):                # BEGIN IMMEDIATE ... COMMIT/ROLLBACK
            positions = store.get(conn, "positions", user_id=uid)   # reler dentro
            ...
            db.kv_set(conn, "positions", positions, user_id=uid, commit=False)
            conn.execute("INSERT INTO execucoes(...) VALUES (...)", (...))
    # eventos e push só depois do COMMIT
```
Fonte: RESEARCH "Padrão 2" e "Esboço aplicar" (linhas 273-291 e 569-593). Probe já verificado: `BEGIN IMMEDIATE` + `rollback()` reverte; 2ª conexão recebe `database is locked`.

**Válvula da chave `modo()`:** ver `frescor.py` em "Padrões compartilhados" (mesmo molde).

**Relógio:** só `frescor.agora_brt()` (`frescor.py:89-91`). Nunca `datetime.now`.

**Cotação e calendário:** `Cotacao` a partir do getter (`q["asOf"]`, `q["frescor"]["asOf"]` ISO, `q["price"]`, `q["source"]`); `sessao` por `CalendarioPregao.sessao_em`. Esboço completo em RESEARCH linhas 551-566.

**Erros:** dado corrompido em opção (`PosicaoOpcao.__post_init__` levanta `ValueError`, `tipos.py:135-142`) é envolvido em try/except por posição e BLOQUEIA a ação (fail-closed), nunca omite a call (R-17).

### `server/app/calendario_pregao.py` (utility, transform)

**Análogos:** `pregao.grade(d)` (`pregao.py:174-184`, devolve `Grade(abertura, fechamento, fim_call, after, regime, fonte)`, `Grade` em 57), `pregao.is_trading_day(d)` (255), `pregao.corte_vencimento(d)` (228, usado só na Fase 3).

**Contrato a implementar** (`boris_engine/tipos.py:221-228`, `class Calendario(Protocol)`):
```python
class Calendario(Protocol):
    def eh_pregao(self, d: date) -> bool: ...
    def sessao_em(self, dt: datetime) -> Sessao: ...
    def inicio_continuo(self, d: date) -> datetime | None: ...
    def fim_continuo(self, d: date) -> datetime | None: ...
```
Ver divergência D1 em "Divergências a verificar" (a RESEARCH cita também `fim_call`).

**Regras:** `sessao_em` ignora `after_market_ligado()` e `dev_mercado_aberto_forcado()` de propósito (R-15). `inicio_continuo = combine(d, grade.abertura)`, `fim_continuo = combine(d, grade.fechamento)`.

### `server/app/db.py` (config/persistência, CRUD)

**`kv_set` atual** (`db.py:452-459`), que comita sempre:
```python
def kv_set(conn: sqlite3.Connection, key: str, value, user_id: Optional[str] = None) -> None:
    payload = json.dumps(value, ensure_ascii=False)
    conn.execute(
        "INSERT INTO kv(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (_scoped(key, user_id), payload),
    )
    conn.commit()
```
Mudança aditiva: `*, commit: bool = True` e `if commit: conn.commit()`. Default preserva todo call site. Adicionar `transacao(conn)` (contextmanager síncrono, ver Padrão 2 da RESEARCH).

**Tabela `execucoes` (análogo para `UNIQUE`):** `signal_ledger` (`db.py:264-275`) e `put_suggestions` (`db.py:314`), no padrão:
```python
"CREATE TABLE IF NOT EXISTS signal_ledger ("
" id INTEGER PRIMARY KEY AUTOINCREMENT,"
" ticker TEXT NOT NULL,"
...
" criado_em TEXT NOT NULL,"       # ISO UTC (db._now_iso())
" UNIQUE(ticker, setup, lado, data_sinal)"
```
Para `execucoes`: `user_id TEXT NOT NULL`, `chave_idempotencia TEXT NOT NULL`, `modo TEXT NOT NULL`, colunas de `Execucao` (`tipos.py:191-203`), `cotacao_as_of`, `idade_cotacao_s`, `fonte`, `UNIQUE(user_id, chave_idempotencia)`. Adicionar no `init_db` (`db.py:88+`) com `CREATE TABLE IF NOT EXISTS`. Tabela `execucoes_sombra` com as mesmas colunas e SEM o UNIQUE de chave R8 (ver R-07 e CONTEXT "Modo sombra").

### `server/app/store.py` (service, CRUD)

**`set_position`** (`store.py:648-693`): ponto único de carimbo de vigência `criadaEm` por marco (D-05, D-07). Grava com 1 `kv_set` no fim (693). Carimbo entra junto de `stop/alvo` em `p[...]` (ver trecho em 675-682, `p["stop"] = novo_stop`, `p["alvo"] = novo_alvo`).

**`buy`** (`store.py:916`): os dois ramos com marcos (`~954` posição existente, `~964` posição nova) também carimbam. Posição legada sem carimbo vira R3, nunca R2 (A2 do ADR-028; `decidir.py:219-221`).

**`sell`** (`store.py:992`): mantém a assinatura e o retorno (`pnl`). Passa a chamar `venda_nucleo` (ver `executor.py`). Não mexer em `ORDER_LOCK` (`store.py:35`).

### `server/app/brapi.py` e `server/app/yahoo.py` (service, request-response)

**Análogo:** `brapi._map_quote` (`brapi.py:190-207`), que já retém `asOf` de forma aditiva:
```python
return {
    "t": normalize_ticker(str(r.get("symbol") or "")),
    ...
    "previousClose": prev,
    "currency": r.get("currency", "BRL"),
    # 261211-psj: carimbo da cotação (epoch) retido de forma ADITIVA para o frescor
    "asOf": frescor.carimbo_epoch(r.get("regularMarketTime")),
}
```
Acrescentar `"open": r.get("regularMarketOpen")`, `"high": r.get("regularMarketDayHigh")`, `"low": r.get("regularMarketDayLow")`, seguindo o mesmo molde (`.get`, sem fabricar valor). Mesmo padrão em `yahoo._map_quote_row` (`yahoo.py:102-118`), com `row.get(...)`. Em `yahoo._quote_chart` (133-143): `high/low` de `meta.regularMarketDayHigh/Low`, `open=None` (D-08). Fixture v7 do Yahoo não existe: o campo fica `None` e R2 enfileira (fail-closed).

**`peek_quote` (cache-only):** análogo `brapi.quote_cached` (`brapi.py:181-188`), que "NUNCA faz rede":
```python
def quote_cached(ticker: str, ttl: float = QUOTE_TTL_BASE):
    symbol = normalize_ticker(ticker)
    ent = _quote_cache.get(symbol)
    if ent and (time.time() - ent[0]) < ttl:
        return ent[1]
    return None
```
`peek_quote` (em `candle_provider.py`) tenta `brapi.quote_cached(t, ttl_grande)` e depois o cache do Yahoo (`yahoo._quote_cache`, `yahoo.py:33`), anexa `source`, e deixa o R1 julgar pelo `asOf`. Não toca `brapi_budget.reservar` (ADR-010, zero custo).

### `server/app/candle_provider.py` (service, request-response)

**Análogo para `peek_quote`:** `get_quote(ticker)` (`candle_provider.py:513`). **Análogo para o veredito de frescor:** `get_quotes_exclusive` (`712-727`), que anexa `q["frescor"]` numa CÓPIA, nunca mutando o cache:
```python
got = await _get_quotes_exclusive_bruto(tickers, source)
agora = frescor.agora_brt()
return {t: ({**q, "frescor": frescor.avaliar(q.get("asOf"), agora)}
            if isinstance(q, dict) else q)
```
As chaves novas `open/high/low` atravessam esse dict (cópia `**q`). Não é preciso mudar o wrapper.

### `server/app/agent.py` (service, event-driven)

**Pontos de ligação (ramo por `modo()` em cada um):**
- `_gatilho_saida` chamado em `agent.py:1586` (`breach_stop, hit_alvo = _gatilho_saida(par, pos_ef, price)`). Sombra roda aqui, em `try/except` que só loga (R-07).
- Venda legada em `agent.py:1693`: `pnl = store.sell(conn, pos["t"], price, user_id=scope, motivo="stop" if breach_stop else "alvo", ...)`. Com `modo == "on"` este caminho não roda. Literal `pnl = store.sell(` deve continuar existindo (ver "Literais que os guardiões contam").
- Gate `if not kill_switch_on() and in_market_hours():` em `agent.py:2149`. A passada rápida nova tem o mesmo gate.
- Gate por usuário (`agent.py:2318-2323`), que o acordar fura uma vez:
```python
_ult = LAST_USER_RUN.get(uid, 0)
if _agora - _ult < _int_s - 1:
    continue  # ainda não deu o intervalo deste usuário
LAST_USER_RUN[uid] = _agora
```
- Sleep a substituir (`agent.py:2368-2373`):
```python
if once:
    return
NEXT_RUN_AT["ts"] = time.time() + interval
await asyncio.sleep(interval)
```
Vira `await asyncio.wait_for(_WAKE.wait(), timeout=restante)` com `except asyncio.TimeoutError: pass`. `once=True` continua retornando antes. `_WAKE` criado DENTRO da corrotina (Python 3.12 liga o Event ao loop no 1º wait; R, seção 2).
- `_CYCLE_BUSY` (`agent.py:63`): ao acordar com escopo ocupado, RE-ENFILEIRAR (R-09). Hoje `run_cycle_for` devolve `skipped: "ciclo já em andamento"` (`agent.py:1185-1187`).

**Dedupe diário (ENFILEIRAR):** `_aviso_diario` (`agent.py:1320-1340`), dedupe 1× por (chave, dia BRT) em kv:
```python
def _aviso_diario(conn, scope, kv_key: str, chave: str, ticker: str, texto: str) -> list:
    hoje = _today()
    ...
    if chave in chaves:
        return []
    chaves.append(chave)
    db.kv_set(conn, kv_key, {"data": hoje, "chaves": chaves}, user_id=scope)
    return [{"time": _now_str(), "kind": "warn", "t": ticker, "text": texto}]
```
Evento de Diário sem `tag`, então o push só olha `buy`.

**Push "não executado":** `_marco_nao_executado` (`agent.py:109-115`) monta `naoExecutado`; `_reservar_push_nao_executado` (`agent.py:123-139`) dedupe 1× por chave/dia; `push_eventos_executados` (`agent.py:142`) é o funil. Motivos novos (ex. `sem_abertura_confiavel`) exigem entrada nos dois modos de `PUSH_CORPOS_NAO_EXECUTADO` (`skill_ref.py:429`) e parametrizar `test_push_marco_nao_executado.py:293`.

**Marcos barrados:** manter a regra de `agent.py:1627-1628` (intervalo do usuário só quando motivo != `cotacao_atrasada`, senão consome `intervalMin`, R-03).

**Relógio do laço:** `ultimo_tick_em` GLOBAL do laço, persistido (D-12), nunca por usuário.

### `server/app/main.py` (controller, request-response)

**`position` PUT** (`main.py:3252-3308`). Estrutura atual a preservar no ramo `off`/`sombra`:
```python
t = _normalize_ticker(ticker)
if len(t) < 4:
    raise HTTPException(400, "Ticker invalido.")
if not any(p.get("t") == t for p in store.get(_conn, "positions", user_id=scope) or []):
    raise HTTPException(404, f"Você não tem posição aberta em {t}.")
...
q = await candle_provider.get_quote(t)       # rede: NÃO executar em `on` (D-07)
...
raise HTTPException(400, motivo_preco)        # geometria/preço (Fase 50)
...
store.set_position(_conn, t, ..., manual=True)
_disparar_ciclo_imediato(scope)               # em `on`: só acorda (D-06)
return store.public_state(_conn, user_id=scope)
```
Em `on`: sem `await candle_provider.get_quote` nem `snapshot_canonico`. Geometria sem preço via `setups.validar_marcos(stop_in, alvo_in, avg=pos.avg)` (400, sem `preco=`, R-06). Cotação só de `peek_quote`. Lado errado contra cotação válida → `HTTPException(422, {"message": ..., "regra": "R4-LADO-ERRADO", "sugestao": ...})` (o cliente lê `detail` objeto, `web/src/api.js:78-91`).

**`_ciclo_com_push`** (`main.py:5673-5697`). Único caminho de `/api/cycle`, ciclo imediato e run-now. O ramo `on` deve morar AQUI (teste `test_push_funil_entrega.py:222-229` exige `_ciclo_com_push(` nas três funções e proíbe `run_cycle_for(` crua):
```python
res = await agent_mod.run_cycle_for(_conn, scope, candle_provider.get_quotes_exclusive, origem=origem, ...) or {}
if scope and (res.get("executed") or agent_mod.tem_marco_nao_executado(res)):
    ...
```
**`_disparar_ciclo_imediato`** (`main.py:5700-5716`): mesmo molde de task solta (`asyncio.get_event_loop().create_task(_bg())`), que em `on` só acorda.

**`/api/cycle`** (`main.py:5745-5749`) e **`agent_run_now`** (`main.py:5914-5938`): respostas aditivas em `on` (`acordado: true`, `cicloEmAndamento: true`, `mensagem` honesta, D-10). `run-now` mantém `{"ok": True, "iniciado": True, "mensagem": "Ciclo iniciado em segundo plano ..."}`.

### `server/app/frescor.py` (utility, transform; válvula)

**Análogo para `executor.modo()`:**
```python
def max_idade_s() -> int:
    """Limite de idade, lido ao vivo da env. Ausente/inválido/<=0 -> 900."""
    try:
        n = int((os.environ.get("B3_MOTOR_MAX_IDADE_COTACAO_S") or "").strip())
    except ValueError:
        return MAX_IDADE_PADRAO_S
    return n if n > 0 else MAX_IDADE_PADRAO_S
```
`modo()`: `os.environ.get("B3_MOTOR_EXECUTOR")`, `.strip().lower()`, valores `{"off","sombra","on"}`. Ausente/vazio → `off` sem log. Inválido → `off` + `obslog.log("motor", ..., level="error")` DEDUPLICADO (R-16; é lido a cada tick). `obslog.log(cat, msg, level, **extra)` em `obslog.py:43`.

**Relógio único:** `agora_brt()` (`frescor.py:89-91`), patchável por `relogio_pregao.injetar_data`.

### `server/app/skill_ref.py` (condicional)

Só se entrar motivo novo de `naoExecutado` (`sem_abertura_confiavel`). Textos nos dois modos em `PUSH_CORPOS_NAO_EXECUTADO` (429). Mapeamento motivo do motor → frase existente (RESEARCH item 9): R1 → `cotacao_atrasada`; R6 → `lastro`; R2 → motivo novo.

## Testes

### Harness e fixtures (análogos)

**`server/tests/engine/apoio_loop.py` (novo):** montar com o `_conn` de `tests/test_frescor_ciclo.py` (linhas 50-64):
```python
c = db.connect(os.path.join(d, "b3.db"))
store.ensure_defaults(c)
store.ensure_defaults(c, user_id="u1")
store.set_config(c, {"operadorTermo": {"aceitoEm": "2026-01-01", "versao": "1"},
                     "appMode": "operador"}, user_id="u1")
db.kv_set(c, "positions", positions if positions is not None else [_pos()], user_id="u1")
db.kv_set(c, "cash", 100000.0, user_id="u1")
db.kv_set(c, "agent", {"serverEnabled": True, "autonomous": True, "mode": "executar", "maxOpsDia": 5, **(ag or {})}, user_id="u1")
```
Relógio: `tests/relogio_pregao.py` — `QUARTA_ABERTA` (23), `injetar_relogio` (27), `injetar_data` (41), `fixar_instante` (50), `abrir_pregao` (55), `fechar_pregao` (60). Getter injetado produz `{t, price, source, asOf (epoch), open, high, low, frescor: frescor.avaliar(asOf, agora)}`. Execução por tick: `asyncio.run(agent.run_cycle_for(c, "u1", getter))`.

**Checador de faixa:** `apoio_fixtures.checar_faixa(execucao, ticker)` (`apoio_fixtures.py:54`) exige `minima <= preco_execucao <= maxima` do candle 5m. Usa só `.hora_execucao` e `.preco_execucao` (objeto leve, `namedtuple`).

**Replay:** `apoio_replay.py` (`cenarios` 77, `replay_motor_detalhe` 95) e casos literais `test_engine_casos_t1_t2_t6.py` (T1 `ORDEM_T1` 99; T2 `ORDEM_T2` 176) e `test_engine_casos_t3_t4_t5.py` (T3 `O_VIVT`/`O_WEGE` 36-39, `test_t3_sem_candles_…` 73).

### Guardião de fonte (D-03)

Análogo: `tests/fonte_python.py` (leitura de fonte SEM comentários, insumo compartilhado; "não cortar no primeiro `#`", por causa do incidente A-18) + `test_push_payload.py:190` (`_SRC_AGENT.count("pnl = store.sell(") == 1`). O teste novo tokeniza `server/app/*.py`, lista todas as ocorrências de `store.sell(|store.buy(|sell_option|buy_option|abrir_call_coberta|fechar_call_coberta|comprar_put_protecao|abrir_collar|close_option_vencida|liquidar_lastreada_vencida` e compara com a lista nominal da RESEARCH item 10 (A1..P1, M1..M3). `test_marcos_fonte_unica.py` é análogo só conceitual ("fonte única"): o head lido não usa `fonte_python`.

### Testes de comportamento

- `test_motor_executor_*.py`: análogo `tests/test_frescor_ciclo.py` (cenário R1 com `frescor` montado por `frescor.avaliar`, nunca dict à mão; `injetar_data`).
- Getter de rede que falha se chamado (prova de D-07 e < 1 s): análogo o getter injetado de `test_frescor_ciclo.py`.
- Teste de transação: `rollback` reverte, `commit` persiste, `database is locked` em 2ª conexão; teste de ausência de `await` na transação (análogo: `tests/engine/test_engine_pureza.py`, guardião de pureza, para a forma do teste).
- H-05: `test_motor_calendario_h05.py` compara `CalendarioPregao` com `boris_engine.CalendarioB3()` nas datas de `_VIGENCIAS` (2026-03-09 a 2027-03-14), nos instantes 09:44, 09:45, 10:00, 16:54, 16:55, 17:54, 17:55, 18:00. Análogo: `tests/engine/test_engine_calendario.py`.

### Testes a reconciliar (NOTA datada, nunca apagar)

- `test_frescor_getter.py` (22-27 e demais): aditivo; ampliar com `open/high/low`. Não é igualdade exata.
- `test_marcos_rotas.py` (63 geometria 400 — fica; 90 e 102 "sem cotação ⇒ 400" — mudam de contrato em `on`, com nota e testes `on` novos; 219, 233 — ficam).
- `test_fase3_operador.py:275-310`: conta `"await asyncio.sleep(interval)"` no corpo do scheduler (`corpo.split(...)`). Ao trocar por `wait_for`, a asserção fica vacua; re-ancorar com nota.
- `test_execucao_fora_pregao_rotas.py` (R7, 238): conjunto de rotas com `_recusar_execucao_fora_do_pregao(` deve ficar em exatamente 6. Não introduzir a chamada em rota nova.

## Padrões compartilhados

### Válvula ao vivo `B3_MOTOR_EXECUTOR`
**Fonte:** `frescor.max_idade_s` (`frescor.py:79-86`). Ler a cada chamada, fail-closed para `off`, log `ERROR` deduplicado. Aplicar em `executor.modo()` e em todo ramo `modo()` (`agent.py`, `main.py`). Testes com `monkeypatch.setenv`.

### Relógio único
**Fonte:** `frescor.agora_brt()` (`frescor.py:89-91`). Usar em `executor`, `calendario_pregao` e no getter; nunca `datetime.now`.

### Transação síncrona sem `await`
**Fonte:** `db.kv_set` (`db.py:452-459`) + `db.transacao` (novo). `kv_set(commit=False)` dentro da transação; eventos, Diário e push SEMPRE depois do COMMIT. Conexão compartilhada entre scheduler e handlers `async def` (`db.py:51-77`): sem `await` dentro do bloco.

### Dedupe diário BRT
**Fonte:** `agent._aviso_diario` (`agent.py:1320`) e `_reservar_push_nao_executado` (`agent.py:123`). Reusar; não criar kv novo.

### Fail-closed / sem valor inventado
**Fonte:** `brapi._map_quote` (`.get`, sem fabricar) e `frescor` (`carimbo_sem_fuso`, `as_of None` → ENFILEIRAR, `regras.py:77`). `None` explícito, nunca `0.0` (regra da casa, guardião de prompt).

### Resposta aditiva
Respostas de `/api/cycle`, `run-now` e PUT só ganham campos novos. `deviceStore._adotarCarteiraDoServidor` (`persistence.js:808-823`) substitui `positions`, `optionPositions`, `cash`, `history` inteiras, então campos novos dentro de `positions` (`criadaEm`, marca "não validado") sobrevivem.

## Literais que os guardiões contam (R-11: não mexer sem nota)

| Literal | Onde | Guardião | Regra |
|---|---|---|---|
| `pnl = store.sell(` (count == 1) | `agent.py:1693` | `test_push_payload.py:190` | o executor usa `venda_nucleo`, nova âncora no teste do executor |
| `skill_ref.push_titulo(` (count == 2) | `agent.py` | `test_frescor_ciclo.py:281` e `test_push_payload.py:205` | NÃO adicionar 3ª chamada em `agent.py` |
| `await asyncio.sleep(interval)` | corpo do `scheduler_loop` (`agent.py:2373`) | `test_fase3_operador.py:275-288` | trocar por `wait_for` e re-ancorar com nota |
| `_avisar_protecao_sem_operador(conn)` com indentação exata (count == 1) | `agent.py` | `test_fase3_operador.py` | não alterar indentação do bloco |
| `_ciclo_com_push(` nas 3 funções; `run_cycle_for(` ausente delas | `main.py` (`_disparar_ciclo_imediato`, `cycle`, `agent_run_now`) | `test_push_funil_entrega.py:205-229` | ramo `on` dentro de `_ciclo_com_push` |
| `_recusar_execucao_fora_do_pregao(` só em 6 rotas de opções | `main.py` | `test_execucao_fora_pregao_rotas.py:238` (R7) | não usar em rota nova |
| `await push_eventos_executados(conn, uid, r, notify_push)` no corpo do scheduler | `agent.py` | `test_qa46_fase2_wiring.py:59-75` | preservar |
| `B3_AGENT_FALLBACK_YAHOO=0` (autouse) | `tests/conftest.py` | ~130 testes que sobem o scheduler | ramo novo do scheduler inerte em `off`, tolera `once` e `_LOOP` ausente |

Regra geral: em `off`, o legado e estes literais ficam byte a byte. Ver RESEARCH item 8 (tabela de guardiões).

## Não tocar (sem mudança de front)

- `web/src/App.jsx`: toast de `cycle` em ~10863-10867 (`flash(... s.mensagem : "Ciclo executado.")`) e `rodarAgora` em ~8106-8112. Lê só `mensagem`/`mercadoFechado`/`cicloEmAndamento`. Não abrir o arquivo inteiro (CLAUDE.md, regra 2): Grep + Read com offset se precisar.
- `web/src/persistence.js`: `deviceStore.cycle` (~2210-2231) fica (H-07). `_adotarCarteiraDoServidor` (~808-823) e `serverStore` seguem como estão.
- Teste de paridade `web/tests/test_api_parity.mjs` e `test_ciclo_iphone_delega_servidor.mjs`: não afetados. Sem `npx vite build` nesta fase.

## Sem análogo

| Arquivo | Papel | Motivo | Orientação |
|---|---|---|---|
| `execucoes_sombra` (tabela) | persistência | a trilha de sombra é nova; não há log de decisão paralelo | use o molde de `signal_ledger`, sem UNIQUE de chave R8 |
| `peek_quote` | fonte cache-only | nenhuma função atual é só cache; `quote_cached` é o mais perto | seguir `brapi.quote_cached`, acrescentar fallback ao cache Yahoo |
| `asyncio.Event` por escopo (`_ACORDADOS`, `_WAKE`) | acordar | não há uso de `Event` no código | criar dentro da corrotina; `call_soon_threadsafe` (RESEARCH seção 2) |
| `DECISIONS.md`, ADR-028 adendo, nota no `CLAUDE.md` (R-06) | doc | sem análogo de código | seguir o formato das decisões já datadas |

## Divergências a verificar antes de implementar

1. **Protocol `Calendario`:** a RESEARCH (item 5) cita `fim_call` como método do Protocol em `tipos.py:221-228`, mas o trecho lido mostra só `eh_pregao`, `sessao_em`, `inicio_continuo`, `fim_continuo`. Conferir antes de escrever o adaptador.
2. **Guardião de fonte para D-03:** o RESEARCH cita `tests/fonte_python.py` como base. O head de `test_marcos_fonte_unica.py` não usa esse helper; usar `fonte_python` e `test_push_payload.py:190` como análogo.
3. **Venv:** a RESEARCH diz que o worktree não tem `server/.venv`; a venv usada é `/Users/acamerini/dev/borisv2/server/.venv` (3.12.5), não a de 3.14.6 do CLAUDE.md.
4. **Linhas do recon:** `store.sell` de A1 está em `agent.py:1693` (confirmado por grep). As linhas de `main.py` e `agent.py` acima foram reconferidas com grep nesta data.

## Metadados

**Escopo de busca:** `server/app/` (`agent.py`, `main.py`, `store.py`, `db.py`, `brapi.py`, `yahoo.py`, `candle_provider.py`, `frescor.py`, `pregao.py`, `skill_ref.py`), `server/boris_engine/tipos.py`, `server/tests/` (`test_frescor_ciclo.py`, `test_frescor_getter.py`, `test_push_payload.py`, `test_push_funil_entrega.py`, `test_fase3_operador.py`, `test_marcos_rotas.py`, `test_execucao_fora_pregao*.py`, `relogio_pregao.py`, `fonte_python.py`, `test_marcos_fonte_unica.py`, `tests/engine/`).
**Arquivos lidos:** 2 de planejamento (CONTEXT e RESEARCH, este em duas páginas) e cerca de 15 trechos de código. App.jsx e persistence.js não foram abertos (só linhas citadas pela RESEARCH).
**Data:** 2026-12-12. Commit: nenhum (pedido explícito).
