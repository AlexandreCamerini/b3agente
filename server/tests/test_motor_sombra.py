"""Plano 53-08: comparar puro, registrar isolado, medição D-08."""
import os
import tempfile
from datetime import datetime, timedelta, timezone

import pytest

from app import db, motor_sombra as ms, obslog
from app.calendario_pregao import CalendarioPregao
from boris_engine.tipos import Acao, Decisao, Execucao

BRT = timezone(timedelta(hours=-3))
AGORA = datetime(2026, 12, 14, 10, 5, tzinfo=BRT)  # segunda, pregão


def _dec(oid, acao, regra, motivo="x", preco=None, atrasada=False):
    ex = None
    if preco is not None:
        ex = Execucao(oid, preco, AGORA, preco, AGORA, AGORA - timedelta(seconds=30), "brapi",
                      regra, "v", atrasada, "k-" + oid)
    return Decisao(oid, acao, regra, motivo, "k-" + oid if ex else None, ex)


def _ord(*pares):
    return {f"{t}-{m}": {"t": t, "marco": m, "gatilho": 0} for t, m in pares}


def _cmp(decs, ordens, leg=None, bloq=None, **kw):
    kw.setdefault("conta_sem_server_enabled", False)
    return ms.comparar(decs, ordens, bloq or [], leg or {}, agora=AGORA, **kw)


def _L(preco, exe=True, motivo=None):
    return {"executou": exe, "preco": preco, "motivo": motivo}


def _div(linhas):
    return [l for l in linhas if l["divergente"]]


def _rot(linhas):
    d = _div(linhas)
    assert len(d) == 1, linhas
    return d[0]["rotulos"]


ST = ("RENT3", "stop")
O = _ord(ST)
OID = "RENT3-stop"


def test_gap_abertura_dois_lados():
    r = _cmp([_dec(OID, Acao.EXECUTAR, "R2-GAP-ABERTURA", preco=27.89)], O, {ST: _L(27.94)})
    assert _rot(r) == ["gap_abertura"]


def test_gap_sem_rompimento_do_legado_e_nao_explicada():
    o = _ord(("PETR4", "stop"))
    r = _cmp([_dec("PETR4-stop", Acao.EXECUTAR, "R2-GAP-ABERTURA", preco=9.50)], o, {})
    assert _rot(r) == ["nao_explicada"]


def test_gap_tardio_vence_r5():
    r = _cmp([_dec(OID, Acao.EXECUTAR, "R3-PREGAO-CONTINUO", "gap_da_abertura_executado_a_mercado",
                   preco=27.0, atrasada=True)], O, {})
    assert _rot(r) == ["nao_explicada"]


def test_gap_com_politica_sinalizar_sem_divergencia():
    r = _cmp([_dec(OID, Acao.EXECUTAR, "R2-GAP-ABERTURA", preco=27.0)], O,
             {ST: _L(None, False, "sinalizar")}, politica={OID: "sinalizar"})
    assert _div(r) == []


def test_gap_politica_teto_diario_legado():
    r = _cmp([_dec(OID, Acao.EXECUTAR, "R2-GAP-ABERTURA", preco=27.0)], O,
             {ST: _L(None, False, "teto_diario")})
    assert _rot(r) == ["politica_produto"]


def test_h01_vence_pelo_gap_sem_legado():
    r = _cmp([_dec(OID, Acao.EXECUTAR, "R2-GAP-ABERTURA", preco=27.0)], O, {},
             conta_sem_server_enabled=True)
    assert _rot(r) == ["nao_explicada"]


def test_h01_em_r3():
    r = _cmp([_dec(OID, Acao.EXECUTAR, "R3-PREGAO-CONTINUO", preco=27.0)], O, {},
             conta_sem_server_enabled=True)
    assert _rot(r) == ["h01_sem_serverEnabled"]


def test_alvo_no_limite():
    o = _ord(("PETR4", "alvo"))
    r = _cmp([_dec("PETR4-alvo", Acao.EXECUTAR, "R3-PREGAO-CONTINUO", preco=45.0)], o,
             {("PETR4", "alvo"): _L(45.30)})
    assert _rot(r) == ["alvo_no_limite"]


def test_r2_sem_abertura():
    r = _cmp([_dec(OID, Acao.ENFILEIRAR, "R2-GAP-ABERTURA", "sem_abertura")], O, {ST: _L(27.9)})
    assert _rot(r) == ["r2_sem_abertura"]


def test_r1_mais_estrita():
    r = _cmp([_dec(OID, Acao.ENFILEIRAR, "R1-FRESCOR", "fora_do_pregao_corrente")], O, {ST: _L(27.9)})
    assert _rot(r) == ["r1_mais_estrita"]


def test_d09_call_vendida():
    r = _cmp([], O, {ST: _L(27.9)}, bloq=[{"t": "RENT3", "marco": "stop", "motivo": "lastro"}])
    assert _rot(r) == ["d09_call_vendida"]


def test_r5_lacuna():
    r = _cmp([_dec(OID, Acao.EXECUTAR, "R5-ATRASO", preco=27.0, atrasada=True)], O, {ST: _L(None, False, None)})
    assert _rot(r) == ["r5_lacuna"]


def test_a13_irmas():
    o = _ord(("PETR4", "stop"), ("PETR4", "alvo"))
    r = _cmp([_dec("PETR4-stop", Acao.EXECUTAR, "R3-PREGAO-CONTINUO", preco=37.5),
              _dec("PETR4-alvo", Acao.NADA, "R3-PREGAO-CONTINUO", "gatilho_nao_atingido")], o,
             {("PETR4", "stop"): _L(37.5), ("PETR4", "alvo"): _L(45.0)})
    d = _div(r)
    assert len(d) == 1 and d[0]["tipo_marco"] == "alvo" and d[0]["rotulos"] == ["a13_irmas"]


def test_iguais_sem_divergencia():
    r = _cmp([_dec(OID, Acao.EXECUTAR, "R3-PREGAO-CONTINUO", preco=37.5)], O, {ST: _L(37.5)})
    assert len(r) == 1 and r[0]["divergente"] is False and r[0]["rotulos"] == []


def test_motor_nada_legado_executou_nao_explicada():
    r = _cmp([_dec(OID, Acao.NADA, "R3-PREGAO-CONTINUO", "gatilho_nao_atingido")], O, {ST: _L(27.95)})
    assert _rot(r) == ["nao_explicada"]


def test_ordem_inerte_sem_linha():
    assert _cmp([_dec(OID, Acao.NADA, "R3-PREGAO-CONTINUO", "gatilho_nao_atingido")], O, {}) == []


@pytest.mark.parametrize("t", ["MGLU3", "RENT3"])
def test_d13_lado_errado_x_marco_nao_validado(t):
    o = _ord((t, "stop"))
    r = _cmp([], o, {(t, "stop"): _L(None, False, "marco_nao_validado")},
             bloq=[{"t": t, "marco": "stop", "motivo": "lado_errado_ao_salvar"}])
    assert _div(r) == []


def test_d13_referencia_2740_sem_divergencia():
    # mesma saída do motor (bloqueio), qualquer referência
    test_d13_lado_errado_x_marco_nao_validado("RENT3")


def test_d13_t1_referencia_2840():
    r = _cmp([_dec(OID, Acao.EXECUTAR, "R2-GAP-ABERTURA", preco=27.89)], O,
             {ST: _L(None, False, "marco_nao_validado")})
    assert _rot(r) == ["politica_produto", "trajetoria_marca"]


def test_piso_tick_da_limpeza_sem_linha_e_proximo_tick_igual():
    assert _cmp([_dec(OID, Acao.NADA, "R3-PREGAO-CONTINUO", "gatilho_nao_atingido")], O, {}) == []
    r = _cmp([_dec(OID, Acao.EXECUTAR, "R3-PREGAO-CONTINUO", preco=27.95)], O, {ST: _L(27.95)})
    assert _div(r) == [] and r[0]["rotulos"] == []


def test_caso_legitimo_com_volta():
    d = [_dec(OID, Acao.EXECUTAR, "R2-GAP-ABERTURA", preco=27.60)]
    assert _rot(_cmp(d, O, {})) == ["nao_explicada"]
    assert _rot(_cmp(d, O, {}, marcas={ST})) == ["nao_explicada", "trajetoria_marca"]


def test_politica_variantes():
    r = _cmp([_dec(OID, Acao.EXECUTAR, "R3-PREGAO-CONTINUO", preco=27.0)], O, {ST: _L(27.0)},
             politica={OID: "teto_operacao"})
    assert _rot(r) == ["politica_produto"]
    r = _cmp([_dec(OID, Acao.EXECUTAR, "R3-PREGAO-CONTINUO", preco=27.0)], O,
             {ST: _L(None, False, "sinalizar")}, politica={OID: "sinalizar"})
    assert _div(r) == []


def test_etiqueta_com_e_sem_marcas():
    d = [_dec(OID, Acao.NADA, "R3-PREGAO-CONTINUO", "gatilho_nao_atingido")]
    assert _rot(_cmp(d, O, {ST: _L(27.95)}, marcas={ST})) == ["nao_explicada", "trajetoria_marca"]
    assert _rot(_cmp(d, O, {ST: _L(27.95)}, marcas=None)) == ["nao_explicada"]


def test_marca_provada_pelo_bloqueio():
    r = _cmp([], O, {ST: _L(27.95)}, bloq=[{"t": "RENT3", "marco": "stop", "motivo": "nao_validado_aguardando"}])
    assert _rot(r) == ["nao_explicada", "trajetoria_marca"]


def test_rotulo_esperado_preservado_com_marca():
    d = [_dec(OID, Acao.EXECUTAR, "R2-GAP-ABERTURA", preco=27.89)]
    assert _rot(_cmp(d, O, {ST: _L(27.94)}, marcas={ST})) == ["gap_abertura", "trajetoria_marca"]


def test_etiqueta_nao_cria_linha_nem_divergencia():
    r = _cmp([_dec(OID, Acao.EXECUTAR, "R3-PREGAO-CONTINUO", preco=27.95)], O, {ST: _L(27.95)}, marcas={ST})
    assert len(r) == 1 and r[0]["divergente"] is False and r[0]["rotulos"] == []
    o = _ord(("MGLU3", "stop"))
    r = _cmp([], o, {("MGLU3", "stop"): _L(None, False, "marco_nao_validado")},
             bloq=[{"t": "MGLU3", "marco": "stop", "motivo": "lado_errado_ao_salvar"}],
             marcas={("MGLU3", "stop")})
    assert _div(r) == []


def test_escopo_por_ticker_marco_e_elementos_estranhos():
    d = [_dec(OID, Acao.NADA, "R3-PREGAO-CONTINUO", "gatilho_nao_atingido")]
    assert _rot(_cmp(d, O, {ST: _L(27.95)}, marcas={("RENT3", "alvo")})) == ["nao_explicada"]
    base = _cmp(d, O, {ST: _L(27.95)})
    assert len(_cmp(d, O, {ST: _L(27.95)}, marcas={("ZZZ9", "stop")})) == len(base)
    sujo = ["RENT3", ("a", "b", "c"), None, ("x", ["y"])]
    assert _cmp(d, O, {ST: _L(27.95)}, marcas=sujo) == base


def test_rotulos_11_e_todos_dentro():
    assert len(ms.ROTULOS) == 11 and "trajetoria_marca" in ms.ROTULOS


# ----------------------------------------------------------------- registrar
def _conn():
    return db.connect(os.path.join(tempfile.mkdtemp(prefix="b3_sombra_"), "b3.db"))


def _linha_div():
    return _cmp([_dec(OID, Acao.NADA, "R3-PREGAO-CONTINUO", "gatilho_nao_atingido")], O, {ST: _L(27.95)})


def test_registrar_isolado(monkeypatch):
    ms._LOG_VISTOS.clear()
    c = _conn()
    chamadas = []
    monkeypatch.setattr(db, "kv_set", lambda *a, **k: chamadas.append(a))
    assert ms.registrar(c, "u1", _linha_div(), AGORA) is True
    assert chamadas == []
    assert c.execute("SELECT COUNT(*) FROM execucoes_sombra").fetchone()[0] == 1
    assert c.execute("SELECT COUNT(*) FROM execucoes").fetchone()[0] == 0
    assert db.chaves_executadas(c, "u1") in (set(), [], frozenset(), ())


def test_log_dedupe_por_dia():
    ms._LOG_VISTOS.clear()
    c = _conn()
    antes = obslog._counters.get("motor:warn", 0)
    for _ in range(12):
        ms.registrar(c, "u1", _linha_div(), AGORA)
    assert obslog._counters.get("motor:warn", 0) - antes == 1
    ms.registrar(c, "u1", _linha_div(), AGORA + timedelta(days=1))
    assert obslog._counters.get("motor:warn", 0) - antes == 2
    nd = _cmp([_dec(OID, Acao.EXECUTAR, "R3-PREGAO-CONTINUO", preco=37.5)], O, {ST: _L(37.5)})
    ms.registrar(c, "u1", nd, AGORA)
    assert obslog._counters.get("motor:warn", 0) - antes == 2


def test_registrar_engole_falha(monkeypatch):
    ms._LOG_VISTOS.clear()
    def boom(*a, **k):
        raise RuntimeError("db fora")
    monkeypatch.setattr(db, "inserir_sombra", boom)
    assert ms.registrar(_conn(), "u1", _linha_div(), AGORA) is False


def test_fonte_sem_escrita_de_carteira_nem_rede():
    src = open(ms.__file__, encoding="utf-8").read()
    for proibido in ("kv_set", "store.", "brapi", "yahoo", "httpx", "candle_provider"):
        assert proibido not in src, proibido


# ------------------------------------------------------------- medir_abertura
def _medidas():
    return [e for e in obslog.recent(500, cat="motor") if e["msg"] == "medicao D-08 abertura"]


def test_medir_abertura():
    ms._MEDIDOS.clear()
    cal = CalendarioPregao()
    q = {"PETR4": {"asOf": 1.0, "price": 37.5, "open": 37.0, "low": 36.9, "high": 37.6, "source": "brapi"},
         "VALE3": {"price": 60.0, "regularMarketOpen": 59.0, "abertura": 59.0, "source": "yahoo"}}
    antes = len(_medidas())
    assert ms.medir_abertura(q, AGORA, cal, vesperas={"PETR4": 37.1}) == 2
    novos = _medidas()[: len(_medidas()) - antes]
    por_t = {e["extra"]["t"]: e["extra"] for e in novos}
    assert por_t["PETR4"]["openVespera"] == "37.1" and por_t["PETR4"]["open"] == "37.0"
    assert por_t["VALE3"]["open"] == "None" and por_t["VALE3"]["openVespera"] == "None"
    assert ms.medir_abertura(q, AGORA, cal) == 0  # mesmo minuto
    assert ms.medir_abertura(q, AGORA + timedelta(minutes=1), cal) == 2
    # 2026-12-21 (reversão deliberada do guardião dos 20 min, pedido do Alex): depois da
    # janela a medição continua, mas só quando o estado muda (ver teste abaixo): a 1ª
    # linha pós-janela de cada ticker sai, a repetição sem mudança não.
    ms._ULTIMO.clear()
    assert ms.medir_abertura(q, AGORA.replace(hour=10, minute=21), cal) == 2
    assert ms.medir_abertura(q, AGORA.replace(hour=10, minute=22), cal) == 0
    assert ms.medir_abertura(q, datetime(2026, 12, 13, 10, 5, tzinfo=BRT), cal) == 0  # domingo
    assert ms.medir_abertura(q, AGORA.replace(hour=11, minute=31), cal) == 0  # além das 11:30


def test_medir_abertura_openintraday_so_medicao():
    """2026-12-21: openIntraday/barraIntraday entram na linha D-08 sem mudar a
    contagem nem os demais campos; sem barra = 'None'."""
    ms._MEDIDOS.clear()
    cal = CalendarioPregao()
    q = {"PETR4": {"asOf": 1.0, "price": 37.5, "open": None, "low": 36.9, "high": 37.6, "source": "yahoo"},
         "VALE3": {"price": 60.0, "source": "yahoo"}}
    antes = len(_medidas())
    intra = {"PETR4": {"open": 37.2, "date": "2026-12-14 10:00"}}
    assert ms.medir_abertura(q, AGORA, cal, vesperas={}, intraday=intra) == 2
    novos = _medidas()[: len(_medidas()) - antes]
    por_t = {e["extra"]["t"]: e["extra"] for e in novos}
    assert por_t["PETR4"]["openIntraday"] == "37.2" and por_t["PETR4"]["barraIntraday"] == "2026-12-14 10:00"
    assert por_t["PETR4"]["open"] == "None"
    assert por_t["VALE3"]["openIntraday"] == "None" and por_t["VALE3"]["barraIntraday"] == "None"
    ms._MEDIDOS.clear()
    assert ms.medir_abertura(q, AGORA, cal) == 2  # sem o kwarg: retrocompatível


def test_medir_abertura_depois_da_janela_so_quando_muda():
    """2026-12-21: depois dos 20 min, até 11:30 BRT, uma linha por ticker só quando
    open/openIntraday/barraIntraday/fonte mudam; carrega minDesdeAbertura."""
    ms._MEDIDOS.clear()
    ms._ULTIMO.clear()
    cal = CalendarioPregao()
    q = {"PETR4": {"price": 37.5, "open": None, "source": "yahoo"}}
    antes = len(_medidas())
    assert ms.medir_abertura(q, AGORA.replace(minute=25), cal) == 1   # 1ª pós-janela
    assert ms.medir_abertura(q, AGORA.replace(minute=26), cal) == 0   # sem mudança
    q["PETR4"]["open"] = 37.0
    assert ms.medir_abertura(q, AGORA.replace(minute=27), cal) == 1   # open chegou
    intra = {"PETR4": {"open": 37.0, "date": "2026-12-14 10:00"}}
    assert ms.medir_abertura(q, AGORA.replace(minute=40), cal, intraday=intra) == 1  # barra chegou
    assert ms.medir_abertura(q, AGORA.replace(minute=41), cal, intraday=intra) == 0
    novos = _medidas()[: len(_medidas()) - antes]
    ex = [e["extra"] for e in reversed(novos)]
    assert [e["minDesdeAbertura"] for e in ex] == ["25", "27", "40"]
    assert ex[0]["naJanela"] == "False" and ex[2]["barraIntraday"] == "2026-12-14 10:00"
    assert ms.medir_abertura(q, AGORA.replace(hour=11, minute=29), cal, intraday={}) == 1  # ainda dentro
    assert ms.medir_abertura(q, AGORA.replace(hour=11, minute=30), cal, intraday=intra) == 0  # fora


def test_primeira_barra_intraday_do_dia(monkeypatch):
    from datetime import date
    from app import candle_cache, executor_estado
    velas = [
        {"date": "2026-12-14 10:15", "open": 37.4},
        {"date": "2026-12-11 17:45", "open": 36.0},   # véspera: não conta
        {"date": "2026-12-14 10:00", "open": 37.2},
    ]
    monkeypatch.setattr(candle_cache, "peek",
                        lambda t, interval="1d": velas if (t, interval) == ("PETR4", "15m") else [])
    b = executor_estado.primeira_barra_intraday_do_dia("PETR4", date(2026, 12, 14))
    assert b["open"] == 37.2 and b["date"] == "2026-12-14 10:00"
    assert executor_estado.primeira_barra_intraday_do_dia("VALE3", date(2026, 12, 14)) is None
    assert executor_estado.primeira_barra_intraday_do_dia("PETR4", date(2026, 12, 15)) is None

    def _boom(*a, **k):
        raise RuntimeError("cache ilegível")
    monkeypatch.setattr(candle_cache, "peek", _boom)
    assert executor_estado.primeira_barra_intraday_do_dia("PETR4", date(2026, 12, 14)) is None
