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
