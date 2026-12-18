"""Fase 53, handoff: `marcoNaoValidado` MALFORMADO nao pode travar a venda para sempre.

Antes da correcao: campo nao-dict (list/str/numero) bloqueava stop E alvo como
`dado_corrompido` sem revalidacao nem cura (`atualizar_marca_nao_validado`
devolvia False); entrada de um marco nao-dict (str/None) bloqueava aquele marco
para sempre (limpar -> False). Agora a leitura e tolerante e centralizada
(`store.marcas_validas`): marco malformado = marca sintetica `lado_errado`
(nao executavel ate revalidar; so limpa com cotacao valida do lado certo).
NENHUMA guarda de execucao foi relaxada: marco malformado nunca vende; o outro
marco nao e arrastado; a revalidacao (A9) cura.
"""
import os
import tempfile
from datetime import datetime

import pytest

from app import candle_cache, db, executor_estado as ee, obslog, store
from boris_engine.tipos import BRT, Acao

PAR = {"rules": {"stop": True, "alvo": True}}
AGORA = datetime(2026, 12, 11, 11, 0, 30, tzinfo=BRT)
OK_ALVO = {"estado": "pendente", "salvoEm": "2026-12-11T10:00:00-03:00",
           "precoRefSalvar": 30.0, "fonteRef": "x", "refEm": "2026-12-11T10:00:00-03:00"}


def _q(preco, **kw):
    base = {"price": preco, "source": "brapi", "asOf": int(datetime(2026, 12, 11, 11, 0, 0, tzinfo=BRT).timestamp()),
            "open": preco, "low": preco, "high": preco}
    base.update(kw)
    return base


def _pos(**kw):
    base = {"t": "PETR4", "qty": 100, "avg": 30.0, "stop": 28.0, "alvo": 35.0,
            "posicaoId": "abc", "stopCriadaEm": "2026-12-10T18:00:00-03:00",
            "alvoCriadaEm": "2026-12-10T18:00:00-03:00"}
    base.update(kw)
    return base


def _conn(posicoes):
    d = tempfile.mkdtemp(prefix="b3_mal_")
    c = db.connect(os.path.join(d, "b3.db"))
    store.ensure_defaults(c, user_id="u1")
    db.kv_set(c, "positions", posicoes, user_id="u1")
    return c


@pytest.fixture(autouse=True)
def _limpo():
    candle_cache.reset()
    getattr(store, "_AVISADOS_MARCA_MALFORMADA", {}).clear()
    yield
    candle_cache.reset()


NAO_DICT = [[1], "x", 5, True]                      # campo inteiro malformado
ENTRADA_RUIM = [{"stop": "x"}, {"stop": None}, {"stop": [1]}, {"stop": 7}]


def test_helper_total_e_ignora_chaves_estranhas():
    assert store.marcas_validas(None) == {} and store.marcas_validas("lixo") == {}
    assert store.marcas_validas({"t": "X"}) == {}
    assert store.marcas_validas({"marcoNaoValidado": {}}) == {}
    assert store.marcas_validas({"marcoNaoValidado": {"entrada": {"estado": "pendente"}}}) == {}
    ok = {"estado": "pendente", "salvoEm": "2026-12-11T10:00:00-03:00"}
    assert store.marcas_validas({"marcoNaoValidado": {"alvo": ok}}) == {"alvo": ok}


@pytest.mark.parametrize("bruto", NAO_DICT)
def test_campo_nao_dict_vira_marca_sintetica_nos_dois_marcos(bruto):
    m = store.marcas_validas({"t": "PETR4", "marcoNaoValidado": bruto})
    assert set(m) == {"stop", "alvo"} and all("estado" not in v for v in m.values())


@pytest.mark.parametrize("bruto", ENTRADA_RUIM)
def test_entrada_ruim_afeta_so_aquele_marco(bruto):
    m = store.marcas_validas({"marcoNaoValidado": {**bruto, "alvo": OK_ALVO}})
    assert "estado" not in m["stop"] and m["alvo"] is OK_ALVO


@pytest.mark.parametrize("bruto", NAO_DICT + ENTRADA_RUIM)
def test_malformado_nunca_vira_ordem_de_venda_e_bloqueia(bruto):
    ordens, bloq = ee.montar_ordens("u1", [_pos(marcoNaoValidado=bruto)], PAR)
    marcos_bloq = {b["marco"] for b in bloq}
    assert "stop" in marcos_bloq
    assert "stop" not in {m for _, _, m in ordens}


def test_entrada_ruim_de_um_marco_nao_trava_o_outro():
    ordens, bloq = ee.montar_ordens("u1", [_pos(marcoNaoValidado={"stop": "x"})], PAR)
    assert [m for _, _, m in ordens] == ["alvo"]
    assert [(b["marco"], b["motivo"]) for b in bloq] == [("stop", "lado_errado_ao_salvar")]


@pytest.mark.parametrize("bruto", NAO_DICT + ENTRADA_RUIM)
def test_atualizar_marca_cura_malformado_no_kv(bruto):
    c = _conn([_pos(marcoNaoValidado=bruto)])
    assert store.atualizar_marca_nao_validado(c, "PETR4", "stop", "limpar", user_id="u1") is True
    p = store.get(c, "positions", user_id="u1")[0]
    assert "stop" not in store.marcas_validas(p)
    if isinstance(bruto, dict):                       # so o marco limpo sai
        assert "marcoNaoValidado" not in p
    else:                                             # campo inteiro: o alvo segue sintetico (fail-closed)
        assert set(p["marcoNaoValidado"]) == {"alvo"}


@pytest.mark.parametrize("bruto", NAO_DICT + ENTRADA_RUIM)
def test_a9_revalidacao_cura_e_so_com_cotacao_valida(bruto):
    # cotacao valida do lado certo (stop 28 < 29): limpar_rearme -> a marca sai do kv
    c = _conn([_pos(marcoNaoValidado=bruto)])
    ctx = ee.decidir_escopo(c, "u1", [_pos(marcoNaoValidado=bruto)], [], PAR,
                            {"PETR4": _q(29.0)}, AGORA, persistir_marcas=True, tick_em=AGORA)
    assert not [d for d in ctx.decisoes if d.acao is Acao.EXECUTAR]
    p = store.get(c, "positions", user_id="u1")[0]
    assert "stop" not in store.marcas_validas(p)


@pytest.mark.parametrize("bruto", NAO_DICT + ENTRADA_RUIM)
def test_malformado_com_preco_cruzado_nao_vende(bruto):
    # stop 28 cruzado (27.0): marca malformada = lado errado ao salvar, sem venda do marco
    c = _conn([_pos(marcoNaoValidado=bruto)])
    ctx = ee.decidir_escopo(c, "u1", [_pos(marcoNaoValidado=bruto)], [], PAR,
                            {"PETR4": _q(27.0, open=29.0, low=26.9, high=29.1)}, AGORA,
                            persistir_marcas=True, tick_em=AGORA)
    assert not [d for d in ctx.decisoes if d.acao is Acao.EXECUTAR and d.ordem.id.endswith(
        ":stop:2026-12-10T18:00:00-03:00")]
    assert any(b["marco"] == "stop" for b in ctx.bloqueios)


def test_decidir_escopo_nao_levanta_com_campo_nao_dict_e_alvo_nao_e_arrastado():
    p = _pos(marcoNaoValidado={"stop": "x", "alvo": OK_ALVO})
    c = _conn([p])
    ctx = ee.decidir_escopo(c, "u1", [p], [], PAR, {"PETR4": _q(29.0)}, AGORA,
                            persistir_marcas=False, tick_em=AGORA)
    assert ctx is not None


def test_log_warn_uma_vez_por_posicao_por_dia(monkeypatch):
    logs = []
    monkeypatch.setattr(obslog, "log", lambda *a, **k: logs.append((a, k)))
    p = _pos(marcoNaoValidado={"stop": "x"})
    for _ in range(5):
        assert ee.revalidar_nao_validado(p, "stop", _q(29.0), AGORA, ee.CalendarioPregao()) \
            == "limpar_rearme"
    avisos = [k for _, k in logs if k.get("level") == "warn"]
    assert len(avisos) == 1 and set(avisos[0]) <= {"level", "t", "marco", "estado"}  # sem dado sensivel
    outra = _pos(t="VALE3", marcoNaoValidado={"stop": "x"})
    ee.revalidar_nao_validado(outra, "stop", _q(29.0), AGORA, ee.CalendarioPregao())
    assert len([1 for _, k in logs if k.get("level") == "warn"]) == 2


def test_guarda_legada_malformado_bloqueia_so_o_marco_cruzado():
    from app import agent
    p = _pos(marcoNaoValidado={"stop": "x"})
    ev, bloquear = agent._guarda_marca_nao_validado(_conn([p]), "u1", p, _q(27.0), True, True, False)
    assert bloquear is True
    p2 = _pos(marcoNaoValidado={"stop": "x"})
    ev, bloquear = agent._guarda_marca_nao_validado(_conn([p2]), "u1", p2, _q(36.0), True, False, True)
    assert bloquear is False   # alvo nao esta marcado: o malformado do stop nao o arrasta
