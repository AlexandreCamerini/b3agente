"""Fase 53-03: modo(), cotacao_do_getter(), corte_vencimento_do_dia(), validar_ao_salvar()."""
import pathlib
from datetime import date, datetime, time

import pytest

from boris_engine import decidir
from boris_engine.tipos import (Acao, BRT, EstadoMotor, Lado, Ordem, Sessao, TipoOrdem)

from app import frescor, motor_insumos as mi, obslog
from app.calendario_pregao import CalendarioPregao

from .fonte_python import sem_comentarios

CAL = CalendarioPregao()
HOJE = date(2026, 12, 14)  # segunda, inverno_eua


def _dt(h, m, d=HOJE):
    return datetime(d.year, d.month, d.day, h, m, tzinfo=BRT)


def _q(h=11, m=51, **kw):
    q = {"price": 9.68, "source": "brapi", "asOf": int(_dt(h, m).timestamp()),
         "open": 9.9, "low": 9.6, "high": 10.1}
    q.update(kw)
    return q


@pytest.fixture(autouse=True)
def _limpa(monkeypatch):
    mi._INVALIDOS_LOGADOS.clear()
    monkeypatch.delenv("B3_MOTOR_EXECUTOR", raising=False)
    monkeypatch.delenv("B3_MOTOR_MAX_IDADE_COTACAO_S", raising=False)


# ------------------------------------------------------------------ modo()
def test_modo_ausente_off_sem_log(monkeypatch):
    chamadas = []
    monkeypatch.setattr(obslog, "log", lambda *a, **k: chamadas.append((a, k)))
    assert mi.modo() == "off"
    monkeypatch.setenv("B3_MOTOR_EXECUTOR", "  ")
    assert mi.modo() == "off"
    assert chamadas == []


def test_modo_normaliza(monkeypatch):
    monkeypatch.setenv("B3_MOTOR_EXECUTOR", " On ")
    assert mi.modo() == "on"
    monkeypatch.setenv("B3_MOTOR_EXECUTOR", "SOMBRA")
    assert mi.modo() == "sombra"


def test_modo_invalido_off_com_log_deduplicado_por_dia(monkeypatch):
    chamadas = []
    monkeypatch.setattr(obslog, "log", lambda *a, **k: chamadas.append((a, k)))
    dia = {"d": _dt(10, 0)}
    monkeypatch.setattr(frescor, "agora_brt", lambda: dia["d"])
    monkeypatch.setenv("B3_MOTOR_EXECUTOR", "talvez")
    for _ in range(50):
        assert mi.modo() == "off"
    assert len(chamadas) == 1
    assert chamadas[0][1]["level"] == "error" and chamadas[0][1]["valor"] == "talvez"
    dia["d"] = _dt(10, 0, date(2026, 12, 15))
    assert mi.modo() == "off"
    assert len(chamadas) == 2


# ------------------------------------------------------------ cotacao_do_getter
def test_cotacao_completa():
    c = mi.cotacao_do_getter("MGLU3", _q(), _dt(11, 52), CAL)
    assert c.as_of == _dt(11, 51) and c.as_of.tzinfo is not None
    assert c.sessao is Sessao.CONTINUO and c.houve_negocio_no_dia is True
    assert (c.abertura, c.minima, c.maxima) == (9.9, 9.6, 10.1)
    assert c.fonte == "brapi" and c.preco == 9.68


def test_cotacao_as_of_iso_do_frescor():
    q = _q()
    q.pop("asOf")
    q["frescor"] = {"asOf": _dt(11, 51).isoformat()}
    c = mi.cotacao_do_getter("MGLU3", q, _dt(11, 52), CAL)
    assert c.as_of == _dt(11, 51)


def test_cotacao_sem_carimbo():
    q = _q()
    q.pop("asOf")
    c = mi.cotacao_do_getter("MGLU3", q, _dt(11, 52), CAL)
    assert c.as_of is None and c.sessao is Sessao.FECHADO and c.houve_negocio_no_dia is False


def test_cotacao_de_ontem_sem_negocio():
    q = _q()
    q["asOf"] = int(_dt(17, 0, date(2026, 12, 11)).timestamp())
    c = mi.cotacao_do_getter("MGLU3", q, _dt(10, 5), CAL)
    assert c.houve_negocio_no_dia is False


def test_cotacao_fonte_fallback_e_desconhecida():
    c = mi.cotacao_do_getter("X", _q(source="yahoo", fallback=True), _dt(11, 52), CAL)
    assert c.fonte == "yahoo (fallback)"
    c = mi.cotacao_do_getter("X", _q(source=None), _dt(11, 52), CAL)
    assert c.fonte == "desconhecida"


@pytest.mark.parametrize("p", [None, 0, 0.0, float("nan"), True, -1, "9"])
def test_cotacao_preco_invalido_none(p):
    assert mi.cotacao_do_getter("X", _q(price=p), _dt(11, 52), CAL) is None


def test_faixa_incoerente_zera_trio():
    c = mi.cotacao_do_getter("X", _q(open=10.2, low=9.9, high=10.4), _dt(11, 52), CAL)
    assert (c.abertura, c.minima, c.maxima) == (None, None, None)
    assert c.preco == 9.68 and c.as_of == _dt(11, 51)
    c = mi.cotacao_do_getter("X", _q(low=10.0, high=9.5), _dt(11, 52), CAL)
    assert c.minima is None and c.maxima is None


def test_cotacao_le_so_open_high_low():
    assert mi.cotacao_do_getter("X", _q(), _dt(11, 52), CAL).abertura == 9.9
    cru = _q()
    cru["regularMarketOpen"], cru["regularMarketDayLow"], cru["regularMarketDayHigh"] = (
        cru.pop("open"), cru.pop("low"), cru.pop("high"))
    c = mi.cotacao_do_getter("X", cru, _dt(11, 52), CAL)
    assert (c.abertura, c.minima, c.maxima) == (None, None, None)
    pt = _q()
    pt["abertura"], pt["minima"], pt["maxima"] = pt.pop("open"), pt.pop("low"), pt.pop("high")
    c = mi.cotacao_do_getter("X", pt, _dt(11, 52), CAL)
    assert (c.abertura, c.minima, c.maxima) == (None, None, None)
    c = mi.cotacao_do_getter("X", _q(open=None), _dt(11, 52), CAL)
    assert c.abertura is None and (c.minima, c.maxima) == (9.6, 10.1)
    c = mi.cotacao_do_getter("X", _q(open=0.0), _dt(11, 52), CAL)
    assert c.abertura is None


def test_fonte_nao_le_nomes_crus_do_payload():
    src = sem_comentarios(pathlib.Path(mi.__file__).read_text())
    for nome in ("regularMarketOpen", "regularMarketDayHigh", "regularMarketDayLow"):
        assert nome not in src
    assert "datetime.now" not in src
    assert "candle_cache" not in src
    assert "import agent" not in src and "from . import agent" not in src


# ------------------------------------------------------- abertura da véspera
VESP = {"date": date(2026, 12, 11), "open": 9.50, "low": 9.40, "high": 10.20, "close": 9.80}


def _payload_vespera():
    return {"price": 9.90, "source": "brapi", "asOf": int(_dt(10, 5).timestamp()),
            "open": 9.50, "low": 9.40, "high": 10.20}


def test_vespera_igual_zera_trio():
    c = mi.cotacao_do_getter("X", _payload_vespera(), _dt(10, 5), CAL, vespera=VESP)
    assert (c.abertura, c.minima, c.maxima) == (None, None, None)
    assert c.preco == 9.90 and c.sessao is Sessao.CONTINUO and c.as_of == _dt(10, 5)


def test_vespera_diferente_ou_ausente_aceita_trio():
    c = mi.cotacao_do_getter("X", _payload_vespera(), _dt(10, 5), CAL,
                             vespera={**VESP, "open": 9.70})
    assert (c.abertura, c.minima, c.maxima) == (9.50, 9.40, 10.20)
    c = mi.cotacao_do_getter("X", _payload_vespera(), _dt(10, 5), CAL, vespera=None)
    assert c.abertura == 9.50


@pytest.mark.parametrize("h,m", [(10, 5), (10, 40)])
def test_vespera_ponta_a_ponta_stop_nao_executa(h, m):
    """Stop 9,60 armado na véspera; payload traz a faixa da véspera (open 9,50)
    com o preço de hoje dentro dela. Sem filtro o motor executaria a 9,50
    (preço inventado); com a vespera o trio vai None e nada executa."""
    ordem = Ordem("stop1", TipoOrdem.STOP_LOSS, Lado.VENDA, "X", 100, 9.60,
                  criada_em=_dt(18, 0, date(2026, 12, 11)))
    estado = EstadoMotor(ordens=(ordem,))
    q = {**_payload_vespera(), "asOf": int(_dt(h, m).timestamp())}
    agora = _dt(h, m)
    filtrada = mi.cotacao_do_getter("X", q, agora, CAL, vespera=VESP)
    crua = mi.cotacao_do_getter("X", q, agora, CAL, vespera=None)
    d_f = decidir(estado, {"X": filtrada}, agora, CAL)
    assert [d.acao for d in d_f] == [Acao.ENFILEIRAR] or all(d.acao is not Acao.EXECUTAR for d in d_f)
    d_c = decidir(estado, {"X": crua}, agora, CAL)
    assert any(d.acao is Acao.EXECUTAR for d in d_c)  # o filtro é o que barra


# ------------------------------------------------------- corte do vencimento
def test_corte_vencimento():
    assert mi.corte_vencimento_do_dia(date(2026, 12, 14)) == time(19, 0)
    assert mi.corte_vencimento_do_dia(date(2026, 6, 15)) == time(18, 0)
    assert mi.corte_vencimento_do_dia(date(2027, 3, 1)) == time(19, 0)


# ---------------------------------------------------------- validar_ao_salvar
def _qs(preco=9.75, h=11, m=51, **kw):
    return _q(h, m, price=preco, low=9.6, high=10.1, **kw)


def test_stop_lado_errado_422():
    r = mi.validar_ao_salvar("MGLU3", "stop", 9.85, 100, _qs(), _dt(11, 52), CAL)
    assert r["status"] == "lado_errado" and r["codigo"] == 422
    assert r["regra"] == "R4-LADO-ERRADO"
    assert "R$ 9,85" in r["mensagem"] and "R$ 9,75" in r["mensagem"] and "venda a mercado" in r["mensagem"]
    assert "mercado" in r["sugestao"] and r["motivo"]


def test_stop_ok():
    assert mi.validar_ao_salvar("MGLU3", "stop", 9.50, 100, _qs(), _dt(11, 52), CAL) == {"status": "ok"}


def test_alvo_abaixo_do_mercado_lado_errado():
    r = mi.validar_ao_salvar("MGLU3", "alvo", 9.70, 100, _qs(), _dt(11, 52), CAL)
    assert r["status"] == "lado_errado" and r["motivo"] == "alvo_de_venda_abaixo_do_mercado"


def test_cotacao_velha_nao_validado_nunca_recusa():
    q = _qs()
    q["asOf"] = int(_dt(17, 0, date(2026, 12, 11)).timestamp())
    r = mi.validar_ao_salvar("MGLU3", "stop", 9.85, 100, q, _dt(11, 52), CAL)
    assert r["status"] == "nao_validado" and "sem_cotacao_valida" in r["motivo"]


def test_sem_cotacao_nao_validado():
    assert mi.validar_ao_salvar("MGLU3", "stop", 9.85, 100, None, _dt(11, 52), CAL)["status"] == "nao_validado"
    assert mi.validar_ao_salvar("MGLU3", "stop", 9.85, 100, {"price": 0}, _dt(11, 52), CAL)["status"] == "nao_validado"
