"""Quick 261211-nex — push de stop/alvo atingido e NÃO executado.

261211-nex (decisão do Alex, 2026-12-11): o alerta local do iPhone calou
(261210-sil) quando o servidor executa; se um guarda (teto diário, teto por
operação, lastro) barra a venda, o usuário ficava sem alerta e sem push. Aqui
o ciclo marca o evento (`naoExecutado`) e o funil único envia 1 push por
(ticker, tipo, motivo) por dia BRT. Espiões só COLETAM.
"""
import asyncio
import os
import pathlib
import tempfile

import pytest

from app import agent, db, push, skill_ref, store

from .relogio_pregao import abrir_pregao
from .test_execucao_fora_pregao_rotas import _cliente, _registrar, _app_main_isolado  # noqa: F401

_RAIZ = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _pregao_aberto(monkeypatch):
    abrir_pregao(monkeypatch)


def _conn():
    d = tempfile.mkdtemp(prefix="b3_nex_")
    c = db.connect(os.path.join(d, "b3.db"))
    store.ensure_defaults(c, user_id="u1")
    store.set_config(c, {"operadorTermo": {"aceitoEm": "2026-01-01", "versao": "1"},
                         "appMode": "operador"}, user_id="u1")
    return c


def _seed(c, positions, ag):
    db.kv_set(c, "positions", positions, user_id="u1")
    db.kv_set(c, "cash", 100000.0, user_id="u1")
    db.kv_set(c, "agent", {"autonomous": True, **ag}, user_id="u1")


def _run(c, prices):
    async def getter(tickers):
        return {t: {"price": prices.get(t), "source": "brapi"} for t in tickers}
    return asyncio.run(agent.run_cycle_for(c, "u1", getter))


def _marcados(r):
    return [e for e in r["events"] if e.get("naoExecutado")]


def _espiao():
    coletados = []

    async def notify(uid, title, body, extra=None):
        coletados.append({"uid": uid, "title": title, "body": body, "extra": extra})
    return coletados, notify


def _ev(tipo="stop", motivo="teto_diario", t="PETR4", preco=37.5, limite=1):
    return {"time": "10:00", "kind": "warn", "t": t, "text": "Teto diário de operações atingido (1).",
            "naoExecutado": {"tipo": tipo, "motivo": motivo, "t": t, "preco": preco,
                             "limite": limite, "fonte": "brapi"}}


def _res(*evs, executed=0, modo="operador"):
    return {"events": list(evs), "executed": executed, "appMode": modo}


# ---------------------------------------------------------- 1-3: marcação
def test_teto_diario_marca_nao_executado_e_texto_igual():
    c = _conn()
    _seed(c, [{"t": "AAAA3", "qty": 100, "avg": 10, "stop": 9.5},
              {"t": "BBBB4", "qty": 100, "avg": 10, "stop": 9.5}],
          {"serverEnabled": True, "mode": "executar", "maxOpsDia": 1})
    r = _run(c, {"AAAA3": 9.0, "BBBB4": 9.0})
    m = _marcados(r)
    assert len(m) == 1
    ne = m[0]["naoExecutado"]
    assert ne == {"tipo": "stop", "motivo": "teto_diario", "t": "BBBB4", "preco": 9.0,
                  "limite": 1, "fonte": "brapi"}
    assert m[0]["text"] == ("Teto diário de operações atingido (1). BBBB4 com stop atingido "
                            "ficou registrado, sem execução.")
    assert "tag" not in m[0] and m[0]["kind"] == "warn"


def test_teto_por_operacao_marca_motivo_e_limite():
    c = _conn()
    _seed(c, [{"t": "CCCC3", "qty": 1000, "avg": 50.0, "stop": 49.0, "alvo": 60.0}],
          {"serverEnabled": True, "mode": "executar", "maxOpsDia": 5, "maxValorOp": 1000.0})
    r = _run(c, {"CCCC3": 48.0})
    m = _marcados(r)
    assert len(m) == 1
    ne = m[0]["naoExecutado"]
    assert ne["tipo"] == "stop" and ne["motivo"] == "teto_operacao"
    assert ne["limite"] == 1000.0 and ne["preco"] == 48.0 and ne["t"] == "CCCC3"
    assert "Teto por operação" in m[0]["text"]


def test_alvo_marca_tipo_alvo():
    c = _conn()
    _seed(c, [{"t": "CCCC3", "qty": 1000, "avg": 50.0, "stop": 40.0, "alvo": 55.0}],
          {"serverEnabled": True, "mode": "executar", "maxOpsDia": 5, "maxValorOp": 1000.0})
    r = _run(c, {"CCCC3": 56.0})
    assert [e["naoExecutado"]["tipo"] for e in _marcados(r)] == ["alvo"]


def test_lastro_pre_checagem_marca_motivo_lastro():
    c = _conn()
    _seed(c, [{"t": "PETR4", "qty": 100, "qtyTravada": 100, "avg": 40.0, "stop": 38.0, "alvo": 45.0}],
          {"serverEnabled": True, "mode": "executar", "maxOpsDia": 3})
    r1 = _run(c, {"PETR4": 37.5})
    r2 = _run(c, {"PETR4": 37.5})
    assert len(_marcados(r1)) == 1 and _marcados(r2) == []   # aviso do dia só 1x
    ne = _marcados(r1)[0]["naoExecutado"]
    assert ne["motivo"] == "lastro" and ne["tipo"] == "stop" and ne["limite"] is None
    assert "lastro" in _marcados(r1)[0]["text"]


def test_lastro_motor_recusou_marca_mas_posicao_sumida_nao(monkeypatch):
    c = _conn()
    _seed(c, [{"t": "PETR4", "qty": 100, "avg": 40.0, "stop": 38.0}],
          {"serverEnabled": True, "mode": "executar", "maxOpsDia": 3})
    # motor devolve None com a posição ainda na carteira -> recusa por lastro
    monkeypatch.setattr(store, "sell", lambda *a, **k: None)
    r = _run(c, {"PETR4": 37.5})
    ne = _marcados(r)[0]["naoExecutado"]
    assert ne["motivo"] == "lastro" and ne["t"] == "PETR4"
    # posição sumiu entre a leitura e a venda: não é falha do guarda
    c2 = _conn()
    _seed(c2, [{"t": "PETR4", "qty": 100, "avg": 40.0, "stop": 38.0}],
          {"serverEnabled": True, "mode": "executar", "maxOpsDia": 3})

    def vende_e_some(conn, t, *a, **k):
        db.kv_set(conn, "positions", [], user_id="u1")
        return None
    monkeypatch.setattr(store, "sell", vende_e_some)
    r2 = _run(c2, {"PETR4": 37.5})
    assert _marcados(r2) == []
    assert any("já não estava na carteira" in e["text"] for e in r2["events"])


# ------------------------------------------- 4: sem serverEnabled, sem marca
@pytest.mark.parametrize("ag_extra", [{"serverEnabled": False}, {}])
def test_sem_server_enabled_nenhum_evento_marcado(ag_extra):
    c = _conn()
    _seed(c, [{"t": "AAAA3", "qty": 100, "avg": 10, "stop": 9.5},
              {"t": "BBBB4", "qty": 100, "avg": 10, "stop": 9.5},
              {"t": "CCCC3", "qty": 1000, "avg": 50.0, "stop": 49.0},
              {"t": "PETR4", "qty": 100, "qtyTravada": 100, "avg": 40.0, "stop": 38.0}],
          {"mode": "executar", "maxOpsDia": 1, "maxValorOp": 1000.0, **ag_extra})
    r = _run(c, {"AAAA3": 9.0, "BBBB4": 9.0, "CCCC3": 48.0, "PETR4": 37.5})
    assert any(e["kind"] == "warn" for e in r["events"])
    assert _marcados(r) == []


# ------------------------------------------- 5: sinalizar nunca marca
def test_sinalizar_escolhido_e_rebaixado_nao_marcam():
    c = _conn()
    _seed(c, [{"t": "AAAA3", "qty": 100, "avg": 10, "stop": 9.5}],
          {"serverEnabled": True, "mode": "sinalizar", "maxOpsDia": 1})
    r = _run(c, {"AAAA3": 9.0})
    assert any("apenas sinalizar" in e["text"] for e in r["events"])
    assert _marcados(r) == []
    # rebaixado: mode executar salvo + appMode estudo
    c2 = _conn()
    store.set_config(c2, {"appMode": "estudo"}, user_id="u1")
    _seed(c2, [{"t": "AAAA3", "qty": 100, "avg": 10, "stop": 9.5}],
          {"serverEnabled": True, "mode": "executar", "maxOpsDia": 1})
    r2 = _run(c2, {"AAAA3": 9.0})
    assert _marcados(r2) == []


# ---------------------------------------------------------- 6: funil
def test_funil_envia_um_push_para_evento_marcado_sem_execucao():
    c = _conn()
    col, notify = _espiao()
    n = asyncio.run(agent.push_eventos_executados(c, "u1", _res(_ev()), notify))
    assert n == 1 and len(col) == 1
    assert col[0]["title"] == skill_ref.push_titulo("operador", "stop-nao-executado", "PETR4")
    assert "R$" in col[0]["body"] and "teto" in col[0]["body"]
    assert col[0]["extra"] == {"kind": "operador", "t": "PETR4"}


def test_tem_marco_nao_executado():
    assert agent.tem_marco_nao_executado(_res(_ev())) is True
    assert agent.tem_marco_nao_executado(_res({"kind": "warn", "text": "x"})) is False
    assert agent.tem_marco_nao_executado({}) is False
    assert agent.tem_marco_nao_executado(None) is False


# ---------------------------------------------------------- 7: dedupe
def test_dedupe_por_ticker_tipo_motivo_e_por_dia(monkeypatch):
    c = _conn()
    col, notify = _espiao()
    f = lambda r: asyncio.run(agent.push_eventos_executados(c, "u1", r, notify))  # noqa: E731
    assert f(_res(_ev())) == 1
    assert f(_res(_ev())) == 0                                     # mesmo dia, mesma chave
    assert f(_res(_ev(motivo="lastro", limite=None))) == 1         # motivo diferente
    assert f(_res(_ev(tipo="alvo"))) == 1                          # tipo diferente
    monkeypatch.setattr(agent, "_today", lambda: "2099-01-01")
    assert f(_res(_ev())) == 1                                     # virada de dia
    assert len(col) == 4


def test_dedupe_sobrevive_a_reinicio_kv_persistida():
    c = _conn()
    col, notify = _espiao()
    asyncio.run(agent.push_eventos_executados(c, "u1", _res(_ev()), notify))
    est = db.kv_get(c, agent.PUSH_NAO_EXECUTADO_KV, None, user_id="u1")
    assert est["data"] == agent._today() and "PETR4|stop|teto_diario" in est["chaves"]


# ---------------------------------------------------------- 8: proteção off
def test_protecao_desligada_nao_envia_e_nao_marca():
    c = _conn()
    col, notify = _espiao()
    push.set_prefs(c, "u1", {"protecao": False})
    assert asyncio.run(agent.push_eventos_executados(c, "u1", _res(_ev()), notify)) == 0
    push.set_prefs(c, "u1", {"protecao": True})
    assert asyncio.run(agent.push_eventos_executados(c, "u1", _res(_ev()), notify)) == 1
    assert len(col) == 1


# ---------------------------------------------------------- 9: mistura
def test_mistura_execucao_e_nao_executado_envia_dois():
    c = _conn()
    col, notify = _espiao()
    buy = {"time": "10:00", "kind": "buy", "t": "VALE3", "tag": "stop", "pnl": -10.0,
           "preco": 50.0, "text": "Proteção simulada: VALE3 vendido (stop atingido)."}
    n = asyncio.run(agent.push_eventos_executados(c, "u1", _res(buy, _ev(), executed=1), notify))
    assert n == 2 and len(col) == 2


def test_buy_sem_execucao_continua_sem_envio():
    c = _conn()
    col, notify = _espiao()
    buy = {"time": "10:00", "kind": "buy", "t": "VALE3", "tag": "stop", "text": "x"}
    assert asyncio.run(agent.push_eventos_executados(c, "u1", _res(buy, executed=0), notify)) == 0
    assert col == []


# ---------------------------------------------------------- 10: main
def test_ciclo_com_push_relaxa_o_gate_para_evento_marcado(monkeypatch):
    client, m = _cliente(monkeypatch)
    _h, uid = _registrar(client, "nex@push-marco.dev", m=m)

    async def barrou(*a, **k):
        return _res(_ev())
    monkeypatch.setattr(m.agent_mod, "run_cycle_for", barrou)
    enviados = []

    async def fake_send(conn, u, title, body, **kw):
        enviados.append({"title": title, "extra": kw.get("extra")})
        return {"sent": 1, "total": 1, "detalhes": []}
    monkeypatch.setattr(m.push, "send_to_user", fake_send)
    asyncio.run(m._ciclo_com_push(uid, "manual"))
    assert len(enviados) == 1 and "não executado" in enviados[0]["title"].lower()


# ---------------------------------------------------------- 11: ponta a ponta
def test_dois_ciclos_reais_um_push_e_diario_recebe_os_dois_warns():
    c = _conn()
    _seed(c, [{"t": "AAAA3", "qty": 100, "avg": 10, "stop": 9.5},
              {"t": "BBBB4", "qty": 100, "avg": 10, "stop": 9.5}],
          {"serverEnabled": True, "mode": "executar", "maxOpsDia": 1})
    col, notify = _espiao()
    avisos = 0
    for _ in range(2):
        r = _run(c, {"AAAA3": 9.0, "BBBB4": 9.0})
        avisos += len([e for e in r["events"] if "Teto diário" in e["text"]])
        asyncio.run(agent.push_eventos_executados(c, "u1", r, notify))
    nao = [x for x in col if "não executado" in x["title"].lower()]
    assert avisos == 2 and len(nao) == 1 and nao[0]["extra"]["t"] == "BBBB4"


# ---------------------------------------------------------- 12: copy
@pytest.mark.parametrize("modo", ["operador", "educacional"])
@pytest.mark.parametrize("tag", ["stop-nao-executado", "alvo-nao-executado"])
def test_titulo_nao_executado_cabe_e_diz_simulado(modo, tag):
    t = skill_ref.push_titulo(modo, tag, "BOVA11")
    assert len(t) <= 40 and "BOVA11" in t and "simulad" in t.lower(), t
    assert push.classe_do_evento(tag) == "protecao"


@pytest.mark.parametrize("modo", ["operador", "educacional", "marciano"])
@pytest.mark.parametrize("tipo", ["stop", "alvo"])
# 261211-psj (2026-12-11): + motivo "cotacao_atrasada" (R1, frescor da cotação).
# 2026-12-12 Fase 53: + sem_abertura_confiavel, lado_errado_ao_salvar, falha_interna
@pytest.mark.parametrize("motivo,limite", [("teto_diario", 10), ("teto_operacao", 100000.0), ("lastro", None),
                                           ("cotacao_atrasada", None),
                                           ("sem_abertura_confiavel", None),
                                           ("lado_errado_ao_salvar", None),
                                           ("falha_interna", None)])
def test_corpo_nao_executado_cabe_virgula_pt_br_sem_proibidos(modo, tipo, motivo, limite):
    c = skill_ref.push_corpo_nao_executado(modo, tipo, motivo,
                                           {"preco": 1234.56, "limite": limite}, "fb")
    assert len(c) <= 110 and "{" not in c and "}" not in c, c
    assert "1.234,56" in c and "1234.56" not in c
    baixo = c.lower()
    assert "corretora" not in baixo and "garant" not in baixo
    # 261211-nex (revisão): o número é a COTAÇÃO do ciclo, rotulado — "Stop a R$ X"
    # lia como o nível do stop. Fora do fallback ("fb"), o rótulo é obrigatório.
    if c != "fb":
        assert "cotação" in baixo and ("o stop" in baixo or "o alvo" in baixo), c
    if motivo == "teto_operacao":
        assert "100.000,00" in c
    if motivo == "teto_diario":
        assert "10" in c
    if motivo == "cotacao_atrasada" and c != "fb":
        assert "atrasad" in baixo, c


def test_corpo_nao_executado_degrada_para_fallback():
    c = skill_ref.push_corpo_nao_executado("operador", "stop", "teto_diario",
                                           {"preco": None, "limite": 1}, "x" * 300)
    assert len(c) <= 110 and c.endswith("…")
    assert skill_ref.push_corpo_nao_executado("operador", "stop", "motivo-novo",
                                              {"preco": 1.0}, "fallback ok") == "fallback ok"
    assert skill_ref.push_corpo_nao_executado("operador", "stop", "teto_diario",
                                              {"preco": 1.0, "limite": None}, "fb") == "fb"


# ---------------------------------------------------------- 13: contrato cliente
def test_contrato_com_o_cliente_servidor_executa_marco():
    src = (_RAIZ / "web" / "src" / "operadorIA.js").read_text(encoding="utf-8")
    corpo = src.split("export function servidorExecutaMarco")[1].split("\n}\n")[0]
    assert "agent.serverEnabled" in corpo
    assert 'bruto !== "executar"' in corpo
    # Se o critério do cliente mudar, o gate do servidor (naoExecutado só com
    # serverEnabled + mode executar; coberto por comportamento nos testes
    # acima) precisa ser revisto junto. Os 6 componentes do predicado:
    assert "!logado" in corpo and "!operador" in corpo
    assert "agent.autonomous" in corpo
    assert "rules.stop !== false" in corpo and "rules.alvo !== false" in corpo


def test_falha_de_kv_no_dedupe_e_fail_open_com_warn_no_obslog(monkeypatch):
    """Revisão 261211-nex (2026-12-11): kv que levanta não derruba o alerta
    (fail-open, envia) e deixa rastro warn no obslog."""
    c = _conn()
    col, notify = _espiao()
    logs = []
    monkeypatch.setattr(agent.obslog, "log", lambda cat, msg, level="info", **kw: logs.append((cat, msg, level)))

    def _boom(*a, **k):
        raise RuntimeError("db locked")
    monkeypatch.setattr(agent.db, "kv_set", _boom)
    f = lambda r: asyncio.run(agent.push_eventos_executados(c, "u1", r, notify))  # noqa: E731
    assert f(_res(_ev())) == 1
    assert f(_res(_ev())) == 1          # sem dedupe confiável: envia de novo
    assert len(col) == 2
    assert [l for l in logs if l[2] == "warn" and "dedupe falhou" in l[1]]


def test_lastro_segundo_marco_do_dia_nao_e_engolido():
    """Revisão 261211-nex: o aviso de lastro dedupa por (ticker, tipo), não só
    por ticker; stop e depois alvo no mesmo dia geram os dois avisos."""
    c = _conn()
    a = agent._avisar_lastro_travado(c, "u1", "PETR4", "x", "stop")
    b = agent._avisar_lastro_travado(c, "u1", "PETR4", "x", "alvo")
    again = agent._avisar_lastro_travado(c, "u1", "PETR4", "x", "stop")
    assert len(a) == 1 and len(b) == 1 and again == []
