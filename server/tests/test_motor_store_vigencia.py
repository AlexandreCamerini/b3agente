"""Fase 53 plano 04: vigencia dos marcos (D-05), nonce de posicao (D-07/R-05),
marca "nao validado" (D-13/H-03) e nucleo puro de venda, tudo em store.py.

Gravados so pelo servidor (excecao de paridade, Gate 53-13 item 10 = (a)).
"""
import copy
import inspect
import os
import tempfile
from datetime import datetime

import pytest

from app import db, frescor, store
from app.pregao import BRT

QUI = datetime(2026, 12, 10, 18, 0, tzinfo=BRT)
SEX = datetime(2026, 12, 11, 18, 0, tzinfo=BRT)
SEX_MANHA = datetime(2026, 12, 11, 10, 2, tzinfo=BRT)
SAB = datetime(2026, 12, 12, 11, 40, tzinfo=BRT)


def _relogio(monkeypatch, dt):
    monkeypatch.setattr(frescor, "agora_brt", lambda: dt)


def _conn(positions=None, cash=100000.0):
    d = tempfile.mkdtemp(prefix="b3_vig_")
    c = db.connect(os.path.join(d, "b3.db"))
    store.ensure_defaults(c, user_id="u1")
    db.kv_set(c, "positions", positions if positions is not None else [], user_id="u1")
    db.kv_set(c, "cash", cash, user_id="u1")
    return c


def _pos(c, t="RENT3"):
    return next(p for p in db.kv_get(c, "positions", [], user_id="u1") if p["t"] == t)


def _base(**kw):
    return {"t": "RENT3", "qty": 100, "avg": 30.0, "stop": 28.0, "alvo": 35.0, **kw}


def _nv(preco=28.4, fonte="brapi", ref="2026-12-10T17:00:00-03:00"):
    return {"precoRefSalvar": preco, "fonteRef": fonte, "refEm": ref}


def _sp(c, **kw):
    kw.setdefault("user_id", "u1")
    return store.set_position(c, "RENT3", **kw)


# ---------------- D-05: carimbo de vigencia ----------------
def test_stop_novo_carimba_mesmo_valor_nao_e_limpo_remove(monkeypatch):
    c = _conn([_base()])
    _relogio(monkeypatch, QUI)
    _sp(c, stop=28.5, has_stop=True, manual=True)
    assert _pos(c)["stopCriadaEm"] == "2026-12-10T18:00:00-03:00"
    _relogio(monkeypatch, SEX)
    _sp(c, stop=28.5, has_stop=True, manual=True)  # mesmo valor
    assert _pos(c)["stopCriadaEm"] == "2026-12-10T18:00:00-03:00"
    _sp(c, stop=None, has_stop=True, manual=True)
    assert "stopCriadaEm" not in _pos(c)


def test_catraca_do_agente_carimba_so_o_stop(monkeypatch):
    c = _conn([_base(stop=9.85, alvo=None, avg=10.0, alvoCriadaEm="x")])
    _relogio(monkeypatch, SEX)
    _sp(c, stop=10.10, has_stop=True, manual=False)
    p = _pos(c)
    assert p["stopCriadaEm"] == "2026-12-11T18:00:00-03:00" and p["alvoCriadaEm"] == "x"


def test_alvo_dinamico_carimba_alvo(monkeypatch):
    c = _conn([_base()])
    _relogio(monkeypatch, SEX)
    _sp(c, alvo=36.0, has_alvo=True, alvo_extensoes=1)
    p = _pos(c)
    assert p["alvoCriadaEm"] == "2026-12-11T18:00:00-03:00" and "stopCriadaEm" not in p
    assert p["alvoExtensoes"] == 1


def test_geometria_impossivel_nao_grava_carimbo_nem_marca(monkeypatch):
    c = _conn([_base()])
    antes = copy.deepcopy(db.kv_get(c, "positions", [], user_id="u1"))
    with pytest.raises(ValueError):
        _sp(c, stop=40.0, has_stop=True, manual=True, nao_validado={"stop": _nv()})
    assert db.kv_get(c, "positions", [], user_id="u1") == antes


# ---------------- D-07: posicaoId ----------------
def test_buy_posicao_nova_tem_posicaoid_e_recompra_gera_outro(monkeypatch):
    c = _conn()
    _relogio(monkeypatch, SEX)
    store.buy(c, "RENT3", 100, 30.0, user_id="u1", marcos={"stop": 28.0, "alvo": 35.0})
    p = _pos(c)
    assert len(p["posicaoId"]) == 12
    assert p["stopCriadaEm"] == p["alvoCriadaEm"] == "2026-12-11T18:00:00-03:00"
    id1 = p["posicaoId"]
    store.buy(c, "RENT3", 100, 31.0, user_id="u1")  # soma lote: mantem
    assert _pos(c)["posicaoId"] == id1
    store.sell(c, "RENT3", 31.0, user_id="u1")
    store.buy(c, "RENT3", 100, 30.0, user_id="u1")
    assert _pos(c)["posicaoId"] != id1


def test_buy_sem_marcos_nao_carimba(monkeypatch):
    c = _conn()
    store.buy(c, "RENT3", 100, 30.0, user_id="u1")
    p = _pos(c)
    assert "stopCriadaEm" not in p and "alvoCriadaEm" not in p and p["posicaoId"]


def test_posicao_antiga_sem_posicaoid_segue_valida():
    c = _conn([_base()])
    store.buy(c, "RENT3", 100, 31.0, user_id="u1")
    assert "posicaoId" not in _pos(c)


# ---------------- D-13 / H-03: marca ----------------
def test_marca_grava_estado_pendente_com_salvoem_do_relogio(monkeypatch):
    c = _conn([_base()])
    _relogio(monkeypatch, SEX)
    _sp(c, stop=28.5, has_stop=True, manual=True, nao_validado={"stop": _nv()})
    m = _pos(c)["marcoNaoValidado"]["stop"]
    assert m == {"estado": "pendente", "salvoEm": "2026-12-11T18:00:00-03:00",
                 "precoRefSalvar": 28.4, "fonteRef": "brapi",
                 "refEm": "2026-12-10T17:00:00-03:00"}
    assert m["salvoEm"] == frescor.agora_brt().isoformat() and m["salvoEm"] != m["refEm"]


def test_marca_sem_referencia_aceita_none(monkeypatch):
    c = _conn([_base()])
    _sp(c, stop=28.5, has_stop=True, manual=True,
        nao_validado={"stop": {"precoRefSalvar": None, "fonteRef": None, "refEm": None}})
    assert _pos(c)["marcoNaoValidado"]["stop"]["precoRefSalvar"] is None


def test_regravacao_com_stop_novo_sobre_lado_errado_volta_a_pendente(monkeypatch):
    c = _conn([_base()])
    _relogio(monkeypatch, SEX)
    _sp(c, stop=28.5, has_stop=True, manual=True, nao_validado={"stop": _nv()})
    store.atualizar_marca_nao_validado(c, "RENT3", "stop", "lado_errado", user_id="u1")
    m = _pos(c)["marcoNaoValidado"]["stop"]
    assert m["estado"] == "lado_errado" and m["salvoEm"] == "2026-12-11T18:00:00-03:00"
    assert m["precoRefSalvar"] == 28.4 and m["fonteRef"] == "brapi" and m["refEm"]
    _relogio(monkeypatch, SAB)
    _sp(c, stop=28.7, has_stop=True, manual=True, nao_validado={"stop": _nv(28.9)})
    m = _pos(c)["marcoNaoValidado"]["stop"]
    assert m["estado"] == "pendente" and m["salvoEm"] == "2026-12-12T11:40:00-03:00"


def test_edicao_manual_com_valor_novo_sem_nao_validado_remove_marca(monkeypatch):
    c = _conn([_base()])
    _sp(c, stop=28.5, has_stop=True, manual=True, nao_validado={"stop": _nv()})
    _sp(c, stop=28.8, has_stop=True, manual=True)
    assert "marcoNaoValidado" not in _pos(c)


def test_marco_removido_leva_a_marca(monkeypatch):
    c = _conn([_base()])
    _sp(c, alvo=36.0, has_alvo=True, manual=True, nao_validado={"alvo": _nv(35.0)})
    _sp(c, alvo="", has_alvo=True, manual=True)
    p = _pos(c)
    assert "marcoNaoValidado" not in p and "alvoCriadaEm" not in p and p["alvo"] is None


def test_agente_mesmo_stop_ou_stop_inicial_nao_removem(monkeypatch):
    c = _conn([_base()])
    _sp(c, stop=28.5, has_stop=True, manual=True, nao_validado={"stop": _nv()})
    antes = copy.deepcopy(_pos(c)["marcoNaoValidado"])
    _sp(c, stop=28.5, has_stop=True, manual=False)
    _sp(c, stop_inicial=28.0)
    assert _pos(c)["marcoNaoValidado"] == antes


def test_editar_so_o_alvo_nao_mexe_na_marca_do_stop(monkeypatch):
    c = _conn([_base()])
    _sp(c, stop=28.5, has_stop=True, manual=True, nao_validado={"stop": _nv()})
    antes = copy.deepcopy(_pos(c)["marcoNaoValidado"]["stop"])
    _sp(c, alvo=36.0, has_alvo=True, manual=True)
    assert _pos(c)["marcoNaoValidado"]["stop"] == antes


def test_reenvio_do_mesmo_valor_preserva_marca_e_salvoem(monkeypatch):
    """Caminho MGLU3: modal manda stop e alvo juntos; so o alvo mudou."""
    c = _conn([_base(stop=28.0, stopCriadaEm="2026-12-10T18:00:00-03:00",
                     marcoNaoValidado={"stop": {"estado": "pendente",
                                                "salvoEm": "2026-12-10T18:00:00-03:00",
                                                "precoRefSalvar": 28.4, "fonteRef": "brapi",
                                                "refEm": "2026-12-10T17:00:00-03:00"}})])
    stop_marca = copy.deepcopy(_pos(c)["marcoNaoValidado"]["stop"])
    _relogio(monkeypatch, SEX_MANHA)
    _sp(c, stop=28.0, has_stop=True, alvo=36.0, has_alvo=True, manual=True,
        nao_validado={"stop": _nv(29.9), "alvo": _nv(30.0)})
    p = _pos(c)
    assert p["marcoNaoValidado"]["stop"] == stop_marca
    assert p["marcoNaoValidado"]["alvo"]["salvoEm"] == "2026-12-11T10:02:00-03:00"
    assert p["stopCriadaEm"] == "2026-12-10T18:00:00-03:00"
    # mesmo reenvio sem nao_validado: marca do stop intacta
    _sp(c, stop=28.0, has_stop=True, alvo=36.0, has_alvo=True, manual=True)
    assert _pos(c)["marcoNaoValidado"]["stop"] == stop_marca


def test_stop_armado_sem_marca_reenvio_nao_cria_marca(monkeypatch):
    c = _conn([_base()])
    _sp(c, stop=28.0, has_stop=True, manual=True, nao_validado={"stop": _nv()})
    assert "marcoNaoValidado" not in _pos(c)


def test_lado_errado_continua_apos_reenvio_do_mesmo_stop(monkeypatch):
    c = _conn([_base()])
    _relogio(monkeypatch, QUI)
    _sp(c, stop=28.5, has_stop=True, manual=True, nao_validado={"stop": _nv()})
    store.atualizar_marca_nao_validado(c, "RENT3", "stop", "lado_errado", user_id="u1")
    _relogio(monkeypatch, SEX)
    _sp(c, stop=28.5, has_stop=True, manual=True, nao_validado={"stop": _nv()})
    m = _pos(c)["marcoNaoValidado"]["stop"]
    assert m["estado"] == "lado_errado" and m["salvoEm"] == "2026-12-10T18:00:00-03:00"


def test_w_a_catraca_e_alvo_dinamico_e_buy_preservam_marca(monkeypatch):
    c = _conn([_base(stop=9.85, alvo=12.0, avg=10.0)])
    _relogio(monkeypatch, QUI)
    _sp(c, stop=9.85, has_stop=True, manual=True, nao_validado={"stop": _nv(9.9)})  # mesmo valor: sem marca
    _sp(c, stop=9.80, has_stop=True, manual=True, nao_validado={"stop": _nv(9.9)})
    _sp(c, alvo=12.5, has_alvo=True, manual=True, nao_validado={"alvo": _nv(10.0)})
    marcas = copy.deepcopy(_pos(c)["marcoNaoValidado"])
    _relogio(monkeypatch, SEX)
    _sp(c, stop=10.10, has_stop=True, manual=False)  # catraca
    p = _pos(c)
    assert p["marcoNaoValidado"] == marcas and p["stopCriadaEm"] == "2026-12-11T18:00:00-03:00"
    _sp(c, alvo=13.0, has_alvo=True, alvo_extensoes=1, manual=False)  # alvo dinamico
    p = _pos(c)
    assert p["marcoNaoValidado"] == marcas and p["alvoCriadaEm"] == "2026-12-11T18:00:00-03:00"
    store.buy(c, "RENT3", 100, 10.0, user_id="u1", marcos={"stop": 9.0, "alvo": 14.0})
    assert _pos(c)["marcoNaoValidado"] == marcas


def test_atualizar_marca_limpar_e_lado_errado_e_inexistente(monkeypatch):
    c = _conn([_base()])
    _sp(c, stop=28.5, has_stop=True, manual=True, nao_validado={"stop": _nv()})
    assert store.atualizar_marca_nao_validado(c, "XXXX3", "stop", "limpar", user_id="u1") is False
    assert store.atualizar_marca_nao_validado(c, "RENT3", "alvo", "limpar", user_id="u1") is False
    with pytest.raises(ValueError):
        store.atualizar_marca_nao_validado(c, "RENT3", "stop", "apagar", user_id="u1")
    with pytest.raises(ValueError):
        store.atualizar_marca_nao_validado(c, "RENT3", "preco", "limpar", user_id="u1")
    assert store.atualizar_marca_nao_validado(c, "RENT3", "stop", "limpar", user_id="u1") is True
    assert "marcoNaoValidado" not in _pos(c)


def test_limpar_marca_nao_toca_carimbo(monkeypatch):
    sel = "2026-12-10T18:00:00-03:00"
    marca = {"estado": "pendente", "salvoEm": sel, "precoRefSalvar": 28.4,
             "fonteRef": "brapi", "refEm": "2026-12-10T17:00:00-03:00"}
    c = _conn([_base(stop=28.0, alvo=31.0, stopCriadaEm=sel, alvoCriadaEm=sel,
                     marcoNaoValidado={"stop": dict(marca), "alvo": dict(marca)})])
    chamadas = []
    real = db.kv_set
    monkeypatch.setattr(db, "kv_set", lambda *a, **k: (chamadas.append(a[1]), real(*a, **k))[1])
    assert store.atualizar_marca_nao_validado(c, "RENT3", "stop", "limpar", user_id="u1") is True
    p = _pos(c)
    assert "stop" not in p["marcoNaoValidado"] and p["marcoNaoValidado"]["alvo"] == marca
    assert p["stopCriadaEm"] == sel and p["alvoCriadaEm"] == sel and p["stop"] == 28.0
    assert chamadas == ["positions"]
    chamadas.clear()
    assert store.atualizar_marca_nao_validado(c, "RENT3", "alvo", "lado_errado", user_id="u1") is True
    m = _pos(c)["marcoNaoValidado"]["alvo"]
    assert m == {**marca, "estado": "lado_errado"} and _pos(c)["alvoCriadaEm"] == sel
    assert len(chamadas) == 1
    # sem parametro criada_em: TypeError e nenhuma escrita
    chamadas.clear()
    bruto = db.kv_get(c, "positions", [], user_id="u1")
    with pytest.raises(TypeError):
        store.atualizar_marca_nao_validado(c, "RENT3", "alvo", "limpar", criada_em=SEX, user_id="u1")
    assert "criada_em" not in inspect.signature(store.atualizar_marca_nao_validado).parameters
    assert chamadas == [] and db.kv_get(c, "positions", [], user_id="u1") == bruto
    # catraca depois da limpeza: regrava carimbo (D-05) e nao recria marca
    _relogio(monkeypatch, SEX)
    _sp(c, stop=28.2, has_stop=True, manual=False)
    p = _pos(c)
    assert p["stopCriadaEm"] == "2026-12-11T18:00:00-03:00" and "stop" not in p["marcoNaoValidado"]


# ---------------- Task 3: venda_nucleo puro e store.sell identico ----------------
def test_venda_nucleo_total_parcial_extra_e_sem_mutar():
    pos = [_base(qty=300), {"t": "OUTRA3", "qty": 100, "avg": 5.0}]
    hist = [{"x": 1}]
    snap = copy.deepcopy((pos, hist))
    np_, cash, h, pnl, ent = store.venda_nucleo(pos, 1000.0, hist, "RENT3", 32.0, 100,
                                                "stop", "automatico",
                                                extra={"regra_id": "R1", "execucao_id": "E1"},
                                                data="2026-12-11 10:00:00")
    assert (pos, hist) == snap  # nada mutado
    assert pnl == 200.0 and cash == 4200.0
    assert [p["qty"] for p in np_ if p["t"] == "RENT3"] == [200]
    assert next(p for p in np_ if p["t"] == "RENT3")["avg"] == 30.0
    assert h[0] is ent and h[1:] == hist
    assert ent == {"date": "2026-12-11 10:00:00", "type": "VENDA", "t": "RENT3", "qty": 100,
                   "price": 32.0, "pnl": 200.0, "status": "executada", "motivo": "stop",
                   "origem": "automatico", "regra_id": "R1", "execucao_id": "E1"}
    np2, _, _, _, ent2 = store.venda_nucleo(pos, 0.0, hist, "RENT3", 28.0, 300, "manual", "manual")
    assert [p["t"] for p in np2] == ["OUTRA3"] and ent2["pnl"] == -600.0
    assert "regra_id" not in ent2


@pytest.mark.parametrize("qty", [0, -100, 400])
def test_venda_nucleo_qty_invalida(qty):
    with pytest.raises(ValueError):
        store.venda_nucleo([_base(qty=300)], 0.0, [], "RENT3", 30.0, qty, "manual", "manual")


def test_sell_total_parcial_e_lastro_livre_menor_que_qty():
    c = _conn([_base(qty=300)])
    assert store.sell(c, "RENT3", 32.0, user_id="u1", qty=100) == 200.0
    assert _pos(c)["qty"] == 200 and _pos(c)["avg"] == 30.0
    assert db.kv_get(c, "cash", 0, user_id="u1") == 103200.0
    h = db.kv_get(c, "history", [], user_id="u1")[0]
    assert h["type"] == "VENDA" and h["qty"] == 100 and h["pnl"] == 200.0 and h["origem"] == "manual"
    assert store.sell(c, "RENT3", 31.0, user_id="u1") == 200.0  # total
    assert db.kv_get(c, "positions", [], user_id="u1") == []
    # lastro: livre (100) < qty (300)
    c2 = _conn([_base(qty=300, qtyTravada=200)])
    assert store.sell(c2, "RENT3", 32.0, user_id="u1") == 200.0
    p = _pos(c2)
    assert p["qty"] == 200 and p["qtyTravada"] == 200
