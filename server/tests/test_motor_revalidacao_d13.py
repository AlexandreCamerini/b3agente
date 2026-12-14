"""Fase 53-05: revalidacao D-13 (variante estreita com adendo, Gate 53-13 item 4).

Parte 1 (Task 1): `revalidar_nao_validado` e `_composicao_gap`.
Parte 2 (Task 2): `decidir_escopo` com o motor real (casos T1, MGLU3, piso de armacao).
Datas fixas: 10/12/2026 quinta, 11/12 sexta, 14/12 segunda (pregoes, grade de inverno).
"""
from datetime import date, datetime

import pytest

from app import candle_cache, executor_estado as ee, motor_insumos, obslog, pregao
from app.calendario_pregao import CalendarioPregao
from boris_engine.tipos import BRT, Sessao

CAL = CalendarioPregao()
VESP = "2026-12-10T18:00:00-03:00"
REF_EM = "2026-12-10T17:00:00-03:00"


def dt(d, h, m, s=0, mes=12, ano=2026):
    return datetime(ano, mes, d, h, m, s, tzinfo=BRT)


def quote(preco, when, **kw):
    base = {"price": preco, "source": "brapi", "asOf": int(when.timestamp()),
            "open": preco, "low": preco, "high": preco}
    base.update(kw)
    return base


def pos_(marco="stop", gatilho=28.0, estado="pendente", salvo=VESP, ref=28.4, ref_em=REF_EM,
         qty=500, **kw):
    marca = {"estado": estado, "salvoEm": salvo, "precoRefSalvar": ref, "fonteRef": "brapi",
             "refEm": ref_em}
    p = {"t": "RENT3", "qty": qty, "avg": 20.0, "stop": None, "alvo": None, "posicaoId": "p1",
         marco: gatilho, f"{marco}CriadaEm": VESP, "marcoNaoValidado": {marco: marca}}
    p.update(kw)
    return p


def rev(pos, preco, h=10, m=12, d=11, agora_s=30, marco="stop", **qkw):
    when = dt(d, h, m)
    q = quote(preco, when, **qkw)
    agora = dt(d, h, m, agora_s)
    return ee.revalidar_nao_validado(pos, marco, q, agora, CAL)


@pytest.fixture(autouse=True)
def _cache_limpo():
    candle_cache.reset()
    yield
    candle_cache.reset()


def test_resultados_fechados():
    assert set(ee.RESULTADOS_REVALIDACAO) == {
        "pendente", "fora_do_continuo", "limpar_legitimo", "limpar_rearme", "gap_legitimo",
        "lado_errado", "marco_inativo", "dado_corrompido"}


# --------------------------------------------------------------- pendente: C
def test_t1_com_referencia_gap_e_limpar_legitimo():
    assert rev(pos_(), 27.89) == "gap_legitimo"
    assert rev(pos_(), 28.10) == "limpar_legitimo"


# cada linha: uma condicao falsa, as outras duas verdadeiras
_C_FALSA = [
    pytest.param({"ref": None}, id="ref_ausente_ii"),
    pytest.param({"ref": 27.5}, id="ref_do_lado_errado_iii_erro_de_digitacao"),
    pytest.param({"ref": 28.0}, id="ref_igual_ao_stop_iii_estrito"),
    pytest.param({"ref": "x"}, id="ref_string"),
    pytest.param({"ref": float("nan")}, id="ref_nan"),
    pytest.param({"ref": 0}, id="ref_zero"),
    pytest.param({"ref": -1}, id="ref_negativa"),
    pytest.param({"ref": True}, id="ref_bool"),
    pytest.param({"salvo": "2026-12-11T10:05:00-03:00"}, id="salvo_no_continuo_i"),
    pytest.param({"salvo": "lixo"}, id="salvo_ilegivel"),
    pytest.param({"salvo": "2026-12-10T18:00:00"}, id="salvo_sem_fuso"),
    pytest.param({"salvo": None}, id="salvo_ausente"),
    pytest.param({"salvo": "2026-12-11T10:00:00-03:00"}, id="salvo_igual_ao_inicio_estrito"),
]


@pytest.mark.parametrize("kw", _C_FALSA)
def test_c_falsa_cruzado_lado_errado_e_do_lado_certo_rearme(kw):
    # T1 sem referência / erro de digitação noturno (27,50) / MGLU3: nunca vende na abertura
    assert rev(pos_(**kw), 27.89) == "lado_errado"
    assert rev(pos_(**kw), 28.10) == "limpar_rearme"


def test_mglu3_salvo_no_continuo_qualquer_referencia():
    sv = "2026-12-11T11:40:00-03:00"
    for ref, ref_em in ((9.90, "2026-12-05T17:00:00-03:00"),   # cache de dias
                        (9.90, "2026-12-11T11:20:00-03:00"),   # cache de 20 min
                        (None, None), (9.80, "2026-12-10T17:00:00-03:00")):
        p = pos_(gatilho=9.85, salvo=sv, ref=ref, ref_em=ref_em)
        assert rev(p, 9.75, h=11, m=41) == "lado_errado", (ref, ref_em)


def test_salvo_quinta_no_continuo_e_primeira_valida_so_na_sexta_e_gap():
    # vale o pregao da cotacao, nao o dia do salvamento (datas fixas, nao "+1 dia")
    assert pregao.is_trading_day(date(2026, 12, 10)) and pregao.is_trading_day(date(2026, 12, 11))
    p = pos_(gatilho=9.85, salvo="2026-12-10T11:40:00-03:00", ref=9.90,
             ref_em="2026-12-10T11:20:00-03:00")
    assert rev(p, 9.80, h=10, m=5) == "gap_legitimo"


def test_bordas_da_grade():
    # pre-abertura 09:55 -> 1a valida 10:01 do mesmo dia
    p = pos_(salvo="2026-12-11T09:55:00-03:00", ref_em="2026-12-10T17:00:00-03:00")
    assert rev(p, 27.89, h=10, m=1) == "gap_legitimo"
    # Quarta-feira de Cinzas 2027: contínuo abre 13:00 (nao 10:00 do legado `pregao.ABERTURA`)
    cinzas = date(2027, 2, 10)
    assert CAL.inicio_continuo(cinzas) == datetime(2027, 2, 10, 13, 0, tzinfo=BRT)
    assert pregao.is_trading_day(cinzas) and not pregao.is_trading_day(date(2027, 2, 9))
    ref_em = "2027-02-05T17:00:00-03:00"
    p = pos_(salvo="2027-02-10T11:00:00-03:00", ref_em=ref_em)
    q = quote(27.89, dt(10, 13, 5, mes=2, ano=2027))
    assert ee.revalidar_nao_validado(p, "stop", q, dt(10, 13, 5, 30, mes=2, ano=2027), CAL) == "gap_legitimo"
    p = pos_(salvo="2027-02-10T13:00:00-03:00", ref_em=ref_em)
    assert ee.revalidar_nao_validado(p, "stop", q, dt(10, 13, 5, 30, mes=2, ano=2027), CAL) == "lado_errado"


# ------------------------------------------------------- pendente: sem cotação
def test_pendente_cotacao_velha_ou_ausente():
    q = quote(27.89, dt(11, 10, 12))
    assert ee.revalidar_nao_validado(pos_(), "stop", q, dt(11, 10, 40), CAL) == "pendente"
    assert ee.revalidar_nao_validado(pos_(), "stop", None, dt(11, 10, 40), CAL) == "pendente"


# ------------------------------------------------------- lado_errado (adendo)
def test_lado_errado_so_limpa_do_lado_certo_e_como_rearme():
    p = pos_(gatilho=9.85, estado="lado_errado", salvo=VESP, ref=9.9)
    assert rev(p, 9.90, h=11, m=41) == "limpar_rearme"   # nunca limpar_legitimo
    assert rev(p, 9.80, h=11, m=41) == "lado_errado"


def test_armadilha_lado_errado_nao_refaz_composicao_no_pregao_seguinte():
    p = pos_(gatilho=9.85, estado="lado_errado", salvo="2026-12-10T11:40:00-03:00", ref=9.90,
             ref_em="2026-12-10T11:20:00-03:00")
    assert rev(p, 9.80, h=10, m=5, d=11) == "lado_errado"   # nunca gap_legitimo


def test_lado_errado_cotacao_velha():
    p = pos_(estado="lado_errado")
    q = quote(28.10, dt(11, 10, 12))
    assert ee.revalidar_nao_validado(p, "stop", q, dt(11, 10, 40), CAL) == "lado_errado"


def _marca(**kw):
    base = {"estado": "pendente", "salvoEm": VESP, "precoRefSalvar": 28.4, "fonteRef": "brapi",
            "refEm": REF_EM}
    base.update(kw)
    return base


@pytest.mark.parametrize("marca", [
    _marca(estado="validado"), _marca(estado=None),
    {k: v for k, v in _marca().items() if k != "estado"}, "x", None], ids=[
    "validado", "None", "sem_chave", "nao_dict", "marca_none"])
def test_estado_desconhecido_fail_closed(monkeypatch, marca):
    logs = []
    monkeypatch.setattr(obslog, "log", lambda *a, **k: logs.append((a, k)))
    p = pos_()
    p["marcoNaoValidado"]["stop"] = marca
    assert rev(p, 27.89) == "lado_errado"          # nunca gap_legitimo (as 3 condicoes valem)
    assert len([1 for a, k in logs if k.get("level") == "warn"]) == 1
    logs.clear()
    assert rev(p, 28.10) == "limpar_rearme"


# --------------------------------------------------------- guarda de entrada
@pytest.mark.parametrize("g", [None, "x", 0, -1, True, float("nan")])
@pytest.mark.parametrize("estado", ["pendente", "lado_errado"])
def test_marco_inativo_nao_levanta_nem_chama_validar(monkeypatch, g, estado):
    chamadas = []
    monkeypatch.setattr(motor_insumos, "validar_ao_salvar",
                        lambda *a, **k: chamadas.append(a) or {"status": "ok"})
    p = pos_(estado=estado)
    p["stop"] = g
    antes = repr(p)
    assert rev(p, 27.89) == "marco_inativo"
    assert chamadas == [] and repr(p) == antes


@pytest.mark.parametrize("qty", ["x", 0, None, 10.5])
def test_qty_ilegivel_dado_corrompido(monkeypatch, qty):
    monkeypatch.setattr(motor_insumos, "validar_ao_salvar",
                        lambda *a, **k: pytest.fail("não deve chamar"))
    assert rev(pos_(qty=qty), 27.89) == "dado_corrompido"


# -------------------------------------------------------------------- alvo
def test_alvo_simetrico():
    kw = dict(marco="alvo", gatilho=30.0)
    assert rev(pos_(ref=29.0, **kw), 30.5, marco="alvo") == "gap_legitimo"
    assert rev(pos_(ref=29.0, **kw), 29.5, marco="alvo") == "limpar_legitimo"
    assert rev(pos_(ref=31.0, **kw), 30.5, marco="alvo") == "lado_errado"
    # salvo no continuo, ref abaixo, 1a valida acima -> lado_errado
    p = pos_(ref=29.0, salvo="2026-12-11T10:05:00-03:00", **kw)
    assert rev(p, 30.5, marco="alvo") == "lado_errado"


# ---------------------------------------------------- regra (4): fora do contínuo
@pytest.mark.parametrize("p,preco", [
    (pos_(), 27.89), (pos_(ref=None), 28.10), (pos_(estado="lado_errado"), 28.10),
    (pos_(estado="validado"), 28.10)])
def test_fora_do_continuo_17_58(p, preco):
    fim = CAL.fim_continuo(date(2026, 12, 11))
    assert fim == dt(11, 17, 55)
    assert CAL.sessao_em(dt(11, 17, 54)) is Sessao.CONTINUO
    assert CAL.sessao_em(dt(11, 17, 58)) is not Sessao.CONTINUO
    q = quote(preco, dt(11, 17, 54))
    # pré-condição: a cotação passa na R1 por idade (senão o teste passaria pelo motivo errado)
    assert motor_insumos.validar_ao_salvar("RENT3", "stop", 28.0, 500, q, dt(11, 17, 58),
                                           CAL)["status"] in ("ok", "lado_errado")
    antes = repr(p)
    assert ee.revalidar_nao_validado(p, "stop", q, dt(11, 17, 58), CAL) == "fora_do_continuo"
    assert repr(p) == antes


def test_guarda_de_entrada_vem_antes_do_continuo():
    p = pos_()
    p["stop"] = None
    q = quote(28.1, dt(11, 17, 54))
    assert ee.revalidar_nao_validado(p, "stop", q, dt(11, 17, 58), CAL) == "marco_inativo"


# -------------------------------------------------------- _composicao_gap direta
@pytest.mark.parametrize("g", [None, "x", True, float("nan"), 0, -1])
def test_composicao_fail_closed_com_marco_invalido(g):
    p = pos_()
    p["stop"] = g
    c = motor_insumos.cotacao_do_getter("RENT3", quote(28.10, dt(11, 10, 12)), dt(11, 10, 12, 30), CAL)
    assert ee._composicao_gap(p, "stop", p["marcoNaoValidado"]["stop"], c, CAL) is False


def test_composicao_contraste_verdadeira():
    p = pos_()
    c = motor_insumos.cotacao_do_getter("RENT3", quote(28.10, dt(11, 10, 12)), dt(11, 10, 12, 30), CAL)
    assert ee._composicao_gap(p, "stop", p["marcoNaoValidado"]["stop"], c, CAL) is True


# -------------------------------------------------- item 5: idade da referência
_ITEM5 = [
    # (salvo, refEm, esperado_cruzado, esperado_certo)
    (VESP, "2026-12-10T17:00:00-03:00", "gap_legitimo", "limpar_legitimo"),
    (VESP, "2026-12-10T10:00:00-03:00", "gap_legitimo", "limpar_legitimo"),   # >= inicio
    (VESP, "2026-12-10T09:59:59-03:00", "lado_errado", "limpar_rearme"),
    (VESP, "2026-12-08T17:00:00-03:00", "lado_errado", "limpar_rearme"),      # dois pregoes antes
    (VESP, None, "lado_errado", "limpar_rearme"),
    (VESP, "x", "lado_errado", "limpar_rearme"),
    (VESP, "2026-12-10T17:00:00", "lado_errado", "limpar_rearme"),            # sem fuso
    # sabado: d_ref = sexta 11/12
    ("2026-12-12T12:00:00-03:00", "2026-12-11T17:00:00-03:00", "gap_legitimo", "limpar_legitimo"),
    ("2026-12-12T12:00:00-03:00", "2026-12-10T17:00:00-03:00", "lado_errado", "limpar_rearme"),
    # pre-abertura: d_ref = quinta 10/12; refEm de 09/12 e velha
    ("2026-12-11T09:55:00-03:00", "2026-12-09T17:00:00-03:00", "lado_errado", "limpar_rearme"),
]


@pytest.mark.parametrize("salvo,ref_em,cruzado,certo", _ITEM5)
def test_item5_idade_da_referencia(salvo, ref_em, cruzado, certo):
    # Referencia velha nao prova que o marco estava do lado certo do ultimo fechamento
    # (DECISIONS item 5); a 1a valida sai na segunda 14/12 10:05 no caso do sabado.
    d, h, m = (14, 10, 5) if salvo.startswith("2026-12-12") else (11, 10, 12)
    assert rev(pos_(salvo=salvo, ref_em=ref_em), 27.89, h=h, m=m, d=d) == cruzado
    assert rev(pos_(salvo=salvo, ref_em=ref_em), 28.10, h=h, m=m, d=d) == certo


# =========================================================================
# Parte 2 (Task 2): decidir_escopo com o motor REAL
# =========================================================================
import json
import os
import tempfile

import boris_engine
from app import db, store
from boris_engine.tipos import Acao, EstadoMotor, Lado, Ordem, TipoOrdem

PAR = {"rules": {"stop": True, "alvo": True}}
ESC = "u1"


def _conn(positions):
    d = tempfile.mkdtemp(prefix="b3_d13_")
    c = db.connect(os.path.join(d, "b3.db"))
    store.ensure_defaults(c, user_id=ESC)
    db.kv_set(c, "positions", positions, user_id=ESC)
    return c


def _kvpos(c):
    return db.kv_get(c, "positions", [], user_id=ESC)


def _rent3(ref=28.4, estado="pendente", **kw):
    p = pos_(ref=ref, estado=estado, **kw)
    p["alvo"] = None
    return p


def _tick(c, preco, h, m, *, s=30, persistir=True, lacuna_s=180, ticker="RENT3", registrar=True,
          quotes=None, tick_em="auto", posicoes=None, opts=None, **qkw):
    qkw.setdefault("open", 27.6)
    qkw.setdefault("low", 27.5)
    qkw.setdefault("high", 28.2)
    when = dt(11, h, m)
    agora = dt(11, h, m, s)
    db.kv_set(c, ee.CHAVE_ULTIMO_TICK, {"ts": agora.timestamp() - lacuna_s}, user_id=None)
    te = ee.registrar_tick(agora, CAL) if (tick_em == "auto" and registrar) else (
        None if tick_em in (None, "auto") else tick_em)
    qd = quotes if quotes is not None else {ticker: quote(preco, when, **qkw)}
    return ee.decidir_escopo(c, ESC, posicoes if posicoes is not None else _kvpos(c), opts or [],
                             PAR, qd, agora, persistir_marcas=persistir, tick_em=te)


def _exec(ctx):
    return [d for d in ctx.decisoes if d.acao is Acao.EXECUTAR]


def _puro(ordem_ctx, quote_dict, agora, criada_em, ultimo_tick=None):
    """Contraste: o motor puro com o carimbo da vespera (sem piso)."""
    o, _, _ = next(iter(ordem_ctx.ordens.values()))
    import dataclasses
    o = dataclasses.replace(o, criada_em=criada_em)
    cot = motor_insumos.cotacao_do_getter("RENT3", quote_dict, agora, CAL)
    return boris_engine.decidir(EstadoMotor(ordens=(o,), ultimo_tick_em=ultimo_tick),
                                {"RENT3": cot}, agora, CAL)


def _marcador(c):
    v = db.kv_get(c, ee.CHAVE_PISO, None, user_id=None)
    return v["tickers"] if v else {}


def test_t1_com_referencia_vende_na_abertura_r2():
    c = _conn([_rent3()])
    ctx = _tick(c, 27.89, 10, 12, persistir=True, open=27.89, low=27.85, high=28.4)
    ex = _exec(ctx)
    assert [(d.regra_id, d.execucao.preco_execucao) for d in ex] == [("R2-GAP-ABERTURA", 27.89)]
    (o, _, _), = ctx.ordens.values()
    assert o.criada_em == dt(10, 18, 0) and ctx.pisos["RENT3"] is None
    assert "marcoNaoValidado" not in _kvpos(c)[0]            # gap_legitimo limpou a marca
    assert _kvpos(c)[0]["stopCriadaEm"] == VESP              # carimbo nunca regravado


def test_t1_variante_laco_ja_observando():
    c = _conn([_rent3()])
    _tick(c, 28.4, 10, 5, s=30, quotes={"RENT3": quote(28.4, dt(10, 17, 0))})  # cotação velha
    ctx = _tick(c, 27.89, 10, 12, open=27.89, low=27.85, high=28.4)
    assert [d.regra_id for d in _exec(ctx)] == ["R2-GAP-ABERTURA"]


@pytest.mark.parametrize("ref", [None, 27.5])
def test_t1_sem_referencia_ou_do_lado_errado_nao_executa(ref):
    c = _conn([_rent3(ref=ref)])
    ctx = _tick(c, 27.89, 10, 12)
    assert _exec(ctx) == [] and ctx.ordens == {}
    assert [b["motivo"] for b in ctx.bloqueios] == ["lado_errado_ao_salvar"]
    assert _kvpos(c)[0]["marcoNaoValidado"]["stop"]["estado"] == "lado_errado"


def test_mglu3_e_rearme_depois():
    p = pos_(gatilho=9.85, ref=9.90, salvo="2026-12-11T11:40:00-03:00",
             ref_em="2026-12-11T11:20:00-03:00", qty=100, stopCriadaEm="2026-12-11T11:40:00-03:00")
    p["t"] = "MGLU3"
    c = _conn([p])
    kw = dict(ticker="MGLU3", open=9.9, low=9.7, high=10.0)
    ctx = _tick(c, 9.75, 11, 41, **kw)
    assert _exec(ctx) == [] and [b["motivo"] for b in ctx.bloqueios] == ["lado_errado_ao_salvar"]
    assert _kvpos(c)[0]["marcoNaoValidado"]["stop"]["estado"] == "lado_errado"
    ctx = _tick(c, 9.90, 11, 45, **kw)
    assert [r["resultado"] for r in ctx.revalidacoes] == ["limpar_rearme"]
    assert "marcoNaoValidado" not in _kvpos(c)[0]
    assert _kvpos(c)[0]["stopCriadaEm"] == "2026-12-11T11:40:00-03:00"
    (o, _, _), = ctx.ordens.values()
    assert o.criada_em == dt(11, 11, 45)                      # piso de rearme = as_of que limpou
    ctx = _tick(c, 9.80, 11, 50, **kw)
    ex = _exec(ctx)
    assert [(d.regra_id, d.motivo, d.execucao.preco_execucao) for d in ex] == [
        ("R3-PREGAO-CONTINUO", "gatilho_atingido", 9.8)]
    (o, _, _), = ctx.ordens.values()
    assert o.criada_em == dt(11, 11, 41)                      # piso do marcador (9,75 de 11:41)


@pytest.mark.parametrize("ref", [None, 27.5])
def test_sombra_copia_local_sem_marca_e_kv_intacto(ref, monkeypatch):
    c = _conn([_rent3(ref=ref)])
    antes = json.dumps(_kvpos(c), sort_keys=True)
    vistos = []
    orig = ee.montar_ordens
    monkeypatch.setattr(ee, "montar_ordens", lambda e, ps, par: (vistos.extend(ps), orig(e, ps, par))[1])
    ctx = _tick(c, 27.89, 10, 12, persistir=False)
    assert _exec(ctx) == [] and ctx.ordens == {}
    assert [b["motivo"] for b in ctx.bloqueios] == ["lado_errado_ao_salvar"]   # sem duplicata
    assert json.dumps(_kvpos(c), sort_keys=True) == antes
    assert vistos[0]["stop"] is None and "stop" not in (vistos[0].get("marcoNaoValidado") or {})


def test_sombra_t1_com_referencia_perde_a_marca_na_copia():
    c = _conn([_rent3()])
    antes = json.dumps(_kvpos(c), sort_keys=True)
    ctx = _tick(c, 27.89, 10, 12, persistir=False, open=27.89, low=27.85, high=28.4)
    assert [d.regra_id for d in _exec(ctx)] == ["R2-GAP-ABERTURA"]
    assert json.dumps(_kvpos(c), sort_keys=True) == antes


def test_mesmo_cal_na_revalidacao_e_no_decidir(monkeypatch):
    vistos = []
    orig_r, orig_d = ee.revalidar_nao_validado, ee.decidir
    monkeypatch.setattr(ee, "revalidar_nao_validado",
                        lambda pos, marco, q, agora, cal: (vistos.append(cal), orig_r(pos, marco, q, agora, cal))[1])
    monkeypatch.setattr(ee, "decidir",
                        lambda *a, **k: (vistos.append(a[3]), orig_d(*a, **k))[1])
    _tick(_conn([_rent3()]), 27.89, 10, 12)
    assert len(vistos) == 2 and vistos[0] is vistos[1]


def test_gap_legitimo_usa_criada_em_da_vigencia():
    """D-05 x D-13: a catraca subiu o stop hoje 10:30; o gap legitimo NAO usa salvoEm."""
    p = _rent3(stopCriadaEm="2026-12-11T10:30:00-03:00")
    c = _conn([p])
    assert motor_insumos.cotacao_do_getter("RENT3", quote(27.95, dt(11, 11, 0), open=27.9, low=27.85,
                                                           high=29.1), dt(11, 11, 0, 30), CAL).abertura == 27.9
    ctx = _tick(c, 27.95, 11, 0, lacuna_s=210, open=27.9, low=27.85, high=29.1)
    assert [r["resultado"] for r in ctx.revalidacoes] == ["gap_legitimo"]
    (o, _, _), = ctx.ordens.values()
    assert o.criada_em == dt(11, 10, 30)
    (d,) = _exec(ctx)
    assert (d.regra_id, d.motivo, d.execucao.preco_execucao) == (
        "R3-PREGAO-CONTINUO", "gatilho_atingido", 27.95)
    assert d.execucao.hora_gatilho == dt(11, 11, 0) and d.execucao.atrasada is False
    # contraste: criada_em = salvoEm (regressão) venderia o gap tardio a 27,90 com hora 10:00
    errada = _puro(ctx, quote(27.95, dt(11, 11, 0), open=27.9, low=27.85, high=29.1),
                   dt(11, 11, 0, 30), dt(10, 18, 0))
    assert (errada[0].motivo, errada[0].execucao.preco_execucao) == (
        "gap_da_abertura_executado_a_mercado", 27.9)
    assert errada[0].execucao.hora_gatilho == dt(11, 10, 0)


# ---------------------------------------------- marco_inativo e exceção por marco
def _duas_posicoes():
    hoje = "2026-12-11T10:30:00-03:00"
    petr = {"t": "PETR4", "qty": 100, "avg": 30.0, "stop": 28.0, "alvo": None,
            "posicaoId": "a", "stopCriadaEm": hoje,
            "marcoNaoValidado": {"alvo": {"estado": "pendente", "salvoEm": VESP,
                                          "precoRefSalvar": 29.0, "fonteRef": "brapi", "refEm": REF_EM}}}
    vale = {"t": "VALE3", "qty": 100, "avg": 30.0, "stop": 28.0, "alvo": None,
            "posicaoId": "b", "stopCriadaEm": hoje}
    return petr, vale


def _quotes2():
    return {t: quote(27.9, dt(11, 11, 0), open=28.5, low=27.8, high=28.6) for t in ("PETR4", "VALE3")}


def test_marco_inativo_nao_derruba_as_outras_posicoes():
    petr, vale = _duas_posicoes()
    c = _conn([petr, vale])
    antes = json.dumps([petr, vale], sort_keys=True)
    ctx = _tick(c, 0, 11, 0, quotes=_quotes2(), posicoes=[petr, vale])
    assert sorted(d.ticker for d in _exec(ctx)) == ["PETR4", "VALE3"]
    assert ctx.bloqueios == []
    assert [r["resultado"] for r in ctx.revalidacoes] == ["marco_inativo"]
    assert json.dumps([petr, vale], sort_keys=True) == antes          # marca intacta


def test_excecao_por_marco_vira_bloqueio_so_dele(monkeypatch):
    petr, vale = _duas_posicoes()
    petr["marcoNaoValidado"] = {}
    vale["marcoNaoValidado"] = {"stop": {"estado": "pendente", "salvoEm": VESP,
                                         "precoRefSalvar": 29.0, "fonteRef": "brapi", "refEm": REF_EM}}
    petr["stop"] = 28.0
    orig = ee.revalidar_nao_validado

    def falha(pos, marco, q, agora, cal):
        if pos["t"] == "VALE3":
            raise RuntimeError("boom")
        return orig(pos, marco, q, agora, cal)
    monkeypatch.setattr(ee, "revalidar_nao_validado", falha)
    petr.pop("marcoNaoValidado")
    petr["marcoNaoValidado"] = {"stop": {"estado": "pendente", "salvoEm": VESP, "precoRefSalvar": 29.0,
                                         "fonteRef": "brapi", "refEm": REF_EM}}
    petr["stopCriadaEm"] = VESP
    petr["marcoNaoValidado"]["stop"]["precoRefSalvar"] = 28.4
    c = _conn([petr, vale])
    ctx = _tick(c, 0, 11, 0, quotes=_quotes2(), posicoes=[petr, vale])
    assert [b for b in ctx.bloqueios if b["t"] == "VALE3"] == [
        {"t": "VALE3", "marco": "stop", "motivo": "dado_corrompido", "preco_gatilho": 28.0}]
    assert [d.ticker for d in _exec(ctx)] == ["PETR4"]
    assert vale["marcoNaoValidado"]["stop"]["estado"] == "pendente"


# ---------------------------------------------------- piso de armação (motor real)
def _piso_inicial(ref=None, **kw):
    return _conn([_rent3(ref=ref, **kw)])


def test_piso_t1_sem_referencia_tres_ticks():
    c = _piso_inicial(ref=None)
    assert ee.ler_marcadores(c, date(2026, 12, 11)) == {}
    ctx = _tick(c, 27.89, 10, 12)
    assert [r["resultado"] for r in ctx.revalidacoes] == ["lado_errado"] and _exec(ctx) == []
    assert [b["motivo"] for b in ctx.bloqueios] == ["lado_errado_ao_salvar"]
    assert _marcador(c)["RENT3"] == {"asOf": "2026-12-11T10:12:00-03:00",
                                     "tick": "2026-12-11T10:12:30-03:00"}
    ctx = _tick(c, 28.10, 10, 40)
    assert [r["resultado"] for r in ctx.revalidacoes] == ["limpar_rearme"]
    assert "marcoNaoValidado" not in _kvpos(c)[0]
    (o, _, _), = ctx.ordens.values()
    assert o.criada_em == dt(11, 10, 40) and ctx.pisos["RENT3"] == "2026-12-11T10:12:00-03:00"
    assert [(d.acao, d.regra_id, d.motivo) for d in ctx.decisoes] == [
        (Acao.NADA, "R3-PREGAO-CONTINUO", "gatilho_nao_atingido")]
    qd = quote(28.10, dt(11, 10, 40), open=27.6, low=27.5, high=28.2)
    puro = _puro(ctx, qd, dt(11, 10, 40, 30), dt(10, 18, 0))
    assert (puro[0].acao, puro[0].motivo, puro[0].execucao.preco_execucao) == (
        Acao.EXECUTAR, "gap_da_abertura_executado_a_mercado", 27.6)     # venda retroativa evitada
    ctx = _tick(c, 27.95, 11, 0)
    (d,) = _exec(ctx)
    assert (d.regra_id, d.motivo, d.execucao.preco_execucao, d.execucao.hora_gatilho,
            d.execucao.atrasada) == ("R3-PREGAO-CONTINUO", "gatilho_atingido", 27.95,
                                     dt(11, 11, 0), False)
    (o, _, _), = ctx.ordens.values()
    assert o.criada_em == dt(11, 10, 12) and o.id.endswith(":stop:" + VESP)
    assert _kvpos(c)[0]["stopCriadaEm"] == VESP
    puro = _puro(ctx, quote(27.95, dt(11, 11, 0), open=27.6, low=27.5, high=28.2),
                 dt(11, 11, 0, 30), dt(10, 18, 0))
    assert puro[0].motivo == "gap_da_abertura_executado_a_mercado" and puro[0].execucao.preco_execucao == 27.6


@pytest.mark.parametrize("ref", [27.5, None], ids=["rb_ref_lado_errado", "rc_sem_referencia"])
def test_piso_rearme_no_primeiro_tick(ref):
    c = _piso_inicial(ref=ref)
    ctx = _tick(c, 28.10, 10, 12)
    assert [r["resultado"] for r in ctx.revalidacoes] == ["limpar_rearme"]
    (o, _, _), = ctx.ordens.values()
    assert o.criada_em == dt(11, 10, 12)
    assert [d.acao for d in ctx.decisoes] == [Acao.NADA]
    puro = _puro(ctx, quote(28.10, dt(11, 10, 12), open=27.6, low=27.5, high=28.2),
                 dt(11, 10, 12, 30), dt(10, 18, 0))
    assert (puro[0].regra_id, puro[0].execucao.preco_execucao) == ("R2-GAP-ABERTURA", 27.6)


def test_legitimo_com_volta_no_primeiro_tick_vende_na_abertura():
    c = _piso_inicial(ref=28.4)
    ctx = _tick(c, 28.10, 10, 12)
    assert [r["resultado"] for r in ctx.revalidacoes] == ["limpar_legitimo"]
    assert ctx.pisos["RENT3"] is None
    (o, _, _), = ctx.ordens.values()
    assert o.criada_em == dt(10, 18, 0)
    (d,) = _exec(ctx)
    assert (d.regra_id, d.motivo, d.execucao.preco_execucao) == (
        "R2-GAP-ABERTURA", "gatilho_cruzado_na_abertura", 27.6)
    assert "marcoNaoValidado" not in _kvpos(c)[0]


@pytest.mark.parametrize("variante", ["cotacao_velha", "sem_ticker"])
def test_legitimo_com_volta_com_laco_ja_rodando_vende_no_gap(variante):
    c = _piso_inicial(ref=28.4)
    q0 = {"RENT3": quote(28.4, dt(10, 17, 0))} if variante == "cotacao_velha" else {}
    _tick(c, 0, 10, 5, quotes=q0)                       # avaliou RENT3 sem cotação válida
    assert _marcador(c) == {}
    ctx = _tick(c, 28.10, 10, 12)
    assert ctx.pisos["RENT3"] is None
    (d,) = _exec(ctx)
    assert (d.regra_id, d.motivo, d.execucao.preco_execucao, d.execucao.hora_gatilho) == (
        "R2-GAP-ABERTURA", "gatilho_cruzado_na_abertura", 27.6, dt(11, 10, 0))
    (o, _, _), = ctx.ordens.values()
    assert o.criada_em == dt(10, 18, 0)


def test_legitimo_com_volta_ticker_nao_observado_nao_vende_no_gap():
    c = _piso_inicial(ref=28.4)
    ee.registrar_tick(dt(11, 10, 5, 30), CAL)           # só registrar_tick: conta inelegível
    ctx = _tick(c, 28.10, 10, 12)
    assert [r["resultado"] for r in ctx.revalidacoes] == ["limpar_legitimo"]
    (o, _, _), = ctx.ordens.values()
    assert o.criada_em == dt(11, 10, 5, 30)
    assert [(d.acao, d.motivo) for d in ctx.decisoes] == [(Acao.NADA, "gatilho_nao_atingido")]
    puro = _puro(ctx, quote(28.10, dt(11, 10, 12), open=27.6, low=27.5, high=28.2),
                 dt(11, 10, 12, 30), dt(10, 18, 0))
    assert (puro[0].regra_id, puro[0].execucao.preco_execucao) == ("R2-GAP-ABERTURA", 27.6)


class _EspiaoStore:
    def __init__(self, monkeypatch):
        self.chamadas = []
        monkeypatch.setattr(store, "atualizar_marca_nao_validado",
                            lambda *a, **k: self.chamadas.append((a, k)) or True)


@pytest.mark.parametrize("ref,estado,esperado,bloq", [
    (27.5, "pendente", "limpar_rearme", "nao_validado_aguardando"),
    (28.4, "pendente", "limpar_legitimo", "nao_validado_aguardando"),
    (27.5, "lado_errado", "limpar_rearme", "lado_errado_ao_salvar")])
def test_fora_do_laco_nao_limpa_nem_nasce(monkeypatch, ref, estado, esperado, bloq):
    c = _piso_inicial(ref=ref, estado=estado)
    antes = json.dumps(_kvpos(c), sort_keys=True)
    esp = _EspiaoStore(monkeypatch)
    ctx = _tick(c, 28.10, 10, 12, tick_em=None)
    assert [r["resultado"] for r in ctx.revalidacoes] == [esperado]
    assert esp.chamadas == [] and json.dumps(_kvpos(c), sort_keys=True) == antes
    assert ctx.ordens == {} and [b["motivo"] for b in ctx.bloqueios] == [bloq]
    assert db.kv_get(c, ee.CHAVE_PISO, None, user_id=None) is None
    assert ee._ESTADO_TICK["observados"] == {} and ee._ESTADO_TICK["espelho"] == {}


def test_fora_do_laco_sem_marca_vende_pela_r3_e_marca_so_piora():
    p = _rent3()
    del p["marcoNaoValidado"]
    c = _conn([p])
    ctx = _tick(c, 27.89, 10, 12, tick_em=None)
    assert ctx.pisos["RENT3"] == dt(11, 10, 12, 30).isoformat()
    (d,) = _exec(ctx)
    assert (d.regra_id, d.motivo, d.execucao.preco_execucao) == (
        "R3-PREGAO-CONTINUO", "gatilho_atingido", 27.89)
    c = _conn([_rent3(ref=27.5)])
    ctx = _tick(c, 27.89, 10, 12, tick_em=None)
    assert [r["resultado"] for r in ctx.revalidacoes] == ["lado_errado"]
    assert _kvpos(c)[0]["marcoNaoValidado"]["stop"]["estado"] == "lado_errado"


@pytest.mark.parametrize("estado", ["pendente", "lado_errado"])
@pytest.mark.parametrize("ref", [28.4, 27.5])
@pytest.mark.parametrize("preco", [27.89, 28.10])
def test_fora_do_continuo_marca_nao_muda(monkeypatch, estado, ref, preco):
    c = _piso_inicial(ref=ref, estado=estado)
    antes = json.dumps(_kvpos(c), sort_keys=True)
    esp = _EspiaoStore(monkeypatch)
    quotes = {"RENT3": quote(preco, dt(11, 17, 54), open=27.6, low=27.5, high=28.2)}
    ctx = _tick(c, 0, 17, 58, s=0, quotes=quotes)
    assert [r["resultado"] for r in ctx.revalidacoes] == ["fora_do_continuo"]
    assert esp.chamadas == [] and json.dumps(_kvpos(c), sort_keys=True) == antes
    assert ctx.ordens == {}
    assert [b["motivo"] for b in ctx.bloqueios] == [
        "nao_validado_aguardando" if estado == "pendente" else "lado_errado_ao_salvar"]
    assert db.kv_get(c, ee.CHAVE_PISO, None, user_id=None) is None


def test_sombra_r_f_ate_10_40():
    c = _piso_inicial(ref=None)
    antes = json.dumps(_kvpos(c), sort_keys=True)
    _tick(c, 27.89, 10, 12, persistir=False)
    ctx = _tick(c, 28.10, 10, 40, persistir=False)
    assert json.dumps(_kvpos(c), sort_keys=True) == antes
    (o, _, _), = ctx.ordens.values()
    assert o.criada_em == dt(11, 10, 40)
    assert _marcador(c)["RENT3"] == {"asOf": "2026-12-11T10:12:00-03:00",
                                     "tick": "2026-12-11T10:12:30-03:00"}
