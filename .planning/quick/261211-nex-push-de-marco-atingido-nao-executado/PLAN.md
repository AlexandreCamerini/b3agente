---
quick_id: 261211-nex
status: complete
---
# Push de stop/alvo atingido e NÃO executado (fecha o silêncio do 261210-sil)

Origem: handoff de 2026-12-11. O Alex aprovou o "caminho 1 — no servidor" em 2026-12-11.

## Problema

A quick 261210-sil cala o alerta local de stop/alvo no iPhone quando a
configuração diz que o servidor executa (`web/src/operadorIA.js`
`servidorExecutaMarco`: logado, appMode operador, `agent.serverEnabled`, modo
executar, regra do marco ligada). O alerta consome o `armado` mesmo calado
(`web/src/App.jsx` ~11048/11052). Se o servidor NÃO executa por um guarda, o
usuário fica sem alerta local e sem push:

- teto diário `maxOpsDia` (`server/app/agent.py` ~1443-1446);
- teto por operação `maxValorOp` (~1447-1450);
- lastro de CALL coberta (pré-checagem `store.qty_livre(pos) <= 0` via
  `_avisar_lastro_travado` ~1436, e `store.sell` devolvendo `None` com a posição
  ainda na carteira ~1480-1495).

Hoje esses casos só gravam `kind:"warn"` no Diário. O funil
`push_eventos_executados` (~106) só envia `kind=="buy"` e só quando
`res["executed"]` é truthy. `main._ciclo_com_push` (~5657) repete esse gate.

## Premissas declaradas (decisão desta quick)

1. **Só os guardas.** O push sai só quando o motor executaria, mas um guarda
   barrou: teto diário, teto por operação e lastro. São exatamente os casos em
   que o iPhone sincronizado está calado.
2. **Sinalizar fica de fora**, tanto o escolhido quanto o forçado pelo appMode.
   Com o app aberto, o cliente sincronizado não cala e o alerta local cobre o
   caso; um push duplicaria. `store.set_config` (store.py ~305-345, quick
   261014-upj) rebaixa `executar` para `sinalizar` ao sair do Operador, então o
   servidor não distingue "rebaixado" de "escolhido". Lacuna pré-existente, fora
   do escopo: sinalizar com o app fechado não avisa nada.
3. **Gate `ag.serverEnabled`.** O ciclo também roda via `/api/cycle`, ciclo
   imediato e run-now para quem tem serverEnabled=false. Nesse caso o cliente
   não cala e o alerta local cobre, então o servidor não marca nem envia.
4. **Classe `protecao`.** Tags novas `stop-nao-executado` e
   `alvo-nao-executado` em `push.CLASSE_POR_TAG` → `"protecao"`. Respeita o
   interruptor "Proteção" que já existe na UI. Nenhuma mudança no cliente.
5. **Dedupe:** 1 push por (ticker, tipo, motivo) por dia BRT por usuário, em kv
   persistida, que sobrevive a restart e deploy.
6. **Fora do escopo** (vai no SUMMARY como limitação):
   - opções barradas por teto: nunca tiveram alerta local;
   - kill-switch;
   - stop diferente entre iPhone e servidor;
   - toque no preço entre ciclos (o servidor olha só o último preço);
   - entrada automática barrada por teto;
   - alternativa estrutural M5/D2: isentar a saída protetora dos tetos.

## Desenho

### 1. Evento marcado (agent.py, `_run_cycle_inner`, ramo de saída de ações)

Os `text` dos warns ficam **byte-idênticos**. Os guardiões `test_agent.py`
("Teto diário", "Teto por operação") e os de lastro leem o texto. Não
acrescentar `t` nem `tag` no topo do evento, porque `tag` alimenta
`classe_do_evento` e `t` alimenta o roteamento. Segue o precedente `marcoMotor`:
um campo ESTRUTURADO novo, só quando `ag.get("serverEnabled")` é truthy.

```python
"naoExecutado": {
    "tipo": "stop" | "alvo",                 # breach_stop → "stop"; senão "alvo"
    "motivo": "teto_diario" | "teto_operacao" | "lastro",
    "t": pos["t"],
    "preco": price,                          # o mesmo preço que decidiu o gatilho
    "limite": par["maxOpsDia"] | par["maxValorOp"] | None,
    "fonte": q.get("source"),                # rótulo da fonte, como no evento buy
}
```

- **teto diário e teto por operação:** montar o dict do warn numa variável,
  anexar o campo (se serverEnabled) e dar `events.append`.
- **lastro (pré-checagem):** anexar o campo a cada evento devolvido por
  `_avisar_lastro_travado(...)`. Hoje ele devolve `[]` quando já avisou no dia;
  o comportamento fica igual.
- **`pnl is None`:** anexar só quando `_ainda is not None`, ou seja, quando o
  motor recusou por lastro. Posição que sumiu não é falha.
- Helper puro sugerido: `_marco_nao_executado(tipo, motivo, ticker, preco,
  limite=None, fonte=None) -> dict`.

### 2. Funil único (agent.py `push_eventos_executados`)

- Retorno antecipado: `if not uid or notify_push is None: return 0`. Depois,
  `executou = bool(res.get("executed"))`. Se não executou e não há evento com
  `naoExecutado`, retorna 0.
- **Eventos `buy`:** comportamento idêntico, enviados **só** se `executou`. O
  guardião `test_funil_sem_execucao_ou_sem_notify_nao_envia` continua valendo:
  `_EV_STOP` com `executed: 0` dá 0.
- **Eventos com `naoExecutado`:**
  - `tag = f"{tipo}-nao-executado"`;
  - a classe vem de `push.classe_do_evento(tag)` (= protecao). Se
    `prefs[classe]` for False, `continue` **sem marcar** o dedupe;
  - dedupe por `_reservar_push_nao_executado(conn, uid, chave)`, com
    `chave = f"{t}|{tipo}|{motivo}"` e kv `PUSH_NAO_EXECUTADO_KV =
    "pushMarcoNaoExecutado"` = `{"data": _today(), "chaves": [...]}`. Data
    diferente zera a lista. O get e o set acontecem **sem await entre eles**;
    marca ANTES de enviar, como `_push_sem_cotacao`. Falha de kv segue o padrão
    da casa: fail-open, envia;
  - envio por `await _avisar(notify_push, uid, titulo, corpo, extra)`, com
    `extra = {"kind": "operador"}` mais `"t"` se casar `_TICKER_PUSH_RE`;
  - título: `skill_ref.push_titulo(_modo, tag, t)`;
  - corpo: `skill_ref.push_corpo_nao_executado(_modo, tipo, motivo, ne, fallback=e.get("text",""))`.
- O retorno `n` conta os dois tipos de envio.
- Helper público `tem_marco_nao_executado(res) -> bool`.
- **Guardião de texto-fonte `test_qa46_fase2_wiring`:**
  - manter `await _avisar(notify_push` dentro do funil;
  - manter `_avisar` intacto;
  - manter a linha do laço `await push_eventos_executados(conn, uid, r, notify_push)`
    literalmente igual;
  - não inserir `async def` novo entre o funil e a função seguinte.
- Nota de decisão datada na docstring: "261211-nex (decisão do Alex, 2026-12-11):
  marco atingido e barrado por guarda passa a gerar push...".

### 3. main.py `_ciclo_com_push` (~5657)

Trocar o gate para `if scope and (res.get("executed") or agent_mod.tem_marco_nao_executado(res)):`,
com comentário datado.

### 4. push.py

`CLASSE_POR_TAG` (~219) ganha `"stop-nao-executado": "protecao"` e
`"alvo-nao-executado": "protecao"`, com comentário.

### 5. skill_ref.py (vocabulário de push, sem espelho em copy.js, de propósito, :277-284)

Títulos em `PUSH_TITULOS`. Todos levam "simulad", têm no máximo 40 caracteres
com BOVA11 e nenhum imperativo:

| modo | tag | título |
|---|---|---|
| operador | stop-nao-executado | `STOP não executado (simulado) · {t}` |
| operador | alvo-nao-executado | `ALVO não executado (simulado) · {t}` |
| educacional | stop-nao-executado | `Stop sem venda (simulado) · {t}` |
| educacional | alvo-nao-executado | `Alvo sem venda (simulado) · {t}` |

Corpos num dict próprio `PUSH_CORPOS_NAO_EXECUTADO[modo][motivo]` e numa função
nova `push_corpo_nao_executado(modo, tipo, motivo, dados, fallback="")`.
`push_corpo` fica como está.

- Placeholder `{marco}`: no operador vale "Stop"/"Alvo"; no educacional,
  "stop"/"alvo".
- `{preco}` sai de `_brl(float(dados["preco"]))`.
- `{limite}`: no teto diário é `int`; no teto por operação, `_brl(float)`.
- Em qualquer erro ou dado faltante: `cortar_push(fallback)`.
- Modo desconhecido cai no educacional.

| modo | motivo | corpo |
|---|---|---|
| operador | teto_diario | `{marco} a {preco}. Venda simulada não feita: teto diário de {limite} operações atingido.` |
| operador | teto_operacao | `{marco} a {preco}. Venda simulada não feita: operação acima do teto de {limite}.` |
| operador | lastro | `{marco} a {preco}. Venda simulada não feita: ações travadas como lastro de CALL coberta.` |
| educacional | teto_diario | `O preço chegou ao {marco} ({preco}). Nada foi vendido: o teto diário de {limite} operações já foi usado.` |
| educacional | teto_operacao | `O preço chegou ao {marco} ({preco}). Nada foi vendido: a operação passa do teto de {limite}.` |
| educacional | lastro | `O preço chegou ao {marco} ({preco}). Nada foi vendido: ações travadas como lastro de CALL coberta.` |

Os corpos não podem conter "corretora", "garant" nem verbo de ordem. Têm no
máximo 110 caracteres no pior caso (R$ 1.234,56 e limite R$ 100.000,00 ou 10).

## Testes (TDD: vermelho antes do verde)

Arquivo novo `server/tests/test_push_marco_nao_executado.py`. Molde:
`test_agent.py`, com `_conn`, `_seed` (com `serverEnabled: True`), `_quotes`,
`_run` e a fixture de pregão aberto `relogio_pregao.abrir_pregao`. Para lastro, o
molde é `test_agent_lastro_ciclo.py`.

1. Teto diário marca `naoExecutado` com `{tipo stop, motivo teto_diario, t,
   preco, limite}`. O `text` continua igual.
2. Teto por operação marca `motivo teto_operacao` e `limite`.
3. Lastro (qtyTravada == qty) marca `motivo lastro` no aviso do dia.
4. Com `serverEnabled` False, ou ausente, nenhum evento ganha `naoExecutado`,
   nem no teto nem no lastro.
5. No modo sinalizar, escolhido ou rebaixado com appMode estudo, nenhum evento
   ganha `naoExecutado`.
6. O funil com `executed:0` e um evento marcado envia 1:
   - o título é igual a `push_titulo("operador","stop-nao-executado","PETR4")`;
   - o corpo tem "R$" e "teto";
   - `extra == {"kind":"operador","t":"PETR4"}`.
7. Dedupe:
   - a 2ª chamada no mesmo dia dá 0;
   - motivo diferente dá 1;
   - virada de dia (monkeypatch `agent._today`) dá 1 de novo.
8. Proteção desligada (`push.set_prefs`) dá 0 e **não marca**: religar no mesmo
   dia dá 1.
9. Mistura de execução com evento marcado (`executed:1`, um buy e um marcado)
   dá 2 envios.
10. `main._ciclo_com_push` com `run_cycle_for` falso devolvendo `executed:0` e um
    evento marcado dá exatamente 1 envio. Prova que o gate do main.py foi
    relaxado; usar o molde de `test_push_funil_entrega.py`.
11. Ponta a ponta: dois ciclos reais com o teto batido e o funil com espião dão
    1 push no total, e o Diário continua recebendo o warn nos dois ciclos.
12. Copy:
    - estender o parametrize de `test_push_legibilidade.py` (título com no
      máximo 40, BOVA11, "simulad") às tags novas;
    - guardião novo de corpo: no máximo 110 no pior caso, vírgula decimal
      pt-BR, sem placeholder cru, sem "corretora"/"garant", e degradação para o
      fallback com `preco` None.
13. Contrato com o cliente (guardião de texto-fonte): `web/src/operadorIA.js`
    `servidorExecutaMarco` segue exigindo `serverEnabled` e modo `"executar"`.
    Se o critério do cliente mudar, o critério do servidor tem de ser revisto.

Rodar só os guardiões tocados:

- `test_push_marco_nao_executado.py`;
- `test_push_funil_entrega.py`;
- `test_qa46_fase2_wiring.py`;
- `test_push_prefs_classes.py`;
- `test_push_payload.py`;
- `test_push_legibilidade.py`;
- `test_agent.py`;
- `test_agent_lastro_ciclo.py`;
- `test_skill_ref.py`.

A suíte canônica roda uma vez, pelo orquestrador.

## Riscos

- Spam: o warn repete a cada ciclo. Mitigação: dedupe persistido por dia.
- Duplicata com o alerta local: mitigada pelos gates de serverEnabled, executar
  e guarda.
- Guardiões de texto-fonte e de contrato do funil: ver a seção 2.
- Deploy no meio do pregão reinicia o scheduler. Publicar depois do fechamento
  é decisão do Alex.

## Critérios de aceite

- Todos os testes novos verdes. Os guardiões tocados verdes sem apagar nenhum;
  reconciliação só com nota datada.
- Nenhuma mudança em `web/`, em `server/web_dist` nem no bundle iOS.
- Suíte canônica (`bash scripts/executar.sh --testes`) verde, rodada uma vez no
  fim.
- `SERVER_BUILD_ID` vai para `F10-20261211-05` à mão (deploy só-backend). O
  front segue em -04.
