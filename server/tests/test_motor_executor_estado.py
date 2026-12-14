"""Fase 53-05, Task 1: ids, ordens, opcoes, cotacoes, ultimo tick e chamada ao motor."""
import ast
import os
import pathlib
import tempfile
from datetime import date, datetime

import pytest

from app import candle_cache, db, executor_estado as ee, frescor, motor_insumos, store
from app.calendario_pregao import CalendarioPregao
from boris_engine.tipos import BRT, Acao, Lado, TipoOrdem

CAL = CalendarioPregao()
PAR = {"rules": {"stop": True, "alvo": True}}
FONTE = pathlib.Path(ee.__file__)


def dt(d, h, m, s=0, mes=12, ano=2026):
    return datetime(ano, mes, d, h, m, s, tzinfo=BRT)


def q(preco, when, **kw):
    base = {"price": preco, "source": "brapi", "asOf": int(when.timestamp()),
            "open": preco, "low": preco, "high": preco}
    base.update(kw)
    return base


def pos(t="PETR4", **kw):
    base = {"t": t, "qty": 100, "avg": 30.0, "stop": 28.0, "alvo": 35.0,
            "posicaoId": "abc", "stopCriadaEm": "2026-12-10T18:00:00-03:00",
            "alvoCriadaEm": "2026-12-10T18:00:00-03:00"}
    base.update(kw)
    return base


@pytest.fixture(autouse=True)
def _cache_limpo():
    candle_cache.reset()
    yield
    candle_cache.reset()


def _conn():
    d = tempfile.mkdtemp(prefix="b3_exec_")
    c = db.connect(os.path.join(d, "b3.db"))
    store.ensure_defaults(c, user_id="u1")
    return c


# ------------------------------------------------------------------ ordem_id
def test_ordem_id_formato_e_fallbacks():
    assert ee.ordem_id("u1", pos(), "stop") == "u1:PETR4:abc:stop:2026-12-10T18:00:00-03:00"
    p = pos()
    del p["posicaoId"], p["stopCriadaEm"]
    assert ee.ordem_id("u1", p, "stop") == "u1:PETR4:legado:stop:sem-carimbo"
    assert ee.ordem_id(None, p, "alvo").startswith("__anon__:")


def test_ordem_id_recompra_no_mesmo_instante_difere():
    a, b = pos(posicaoId="p1"), pos(posicaoId="p2")
    assert ee.ordem_id("u1", a, "stop") != ee.ordem_id("u1", b, "stop")


# ------------------------------------------------------------- montar_ordens
def test_regra_desligada_nao_monta():
    o, bl = ee.montar_ordens("u1", [pos()], {"rules": {"stop": False, "alvo": True}})
    assert [x[2] for x in o] == ["alvo"] and bl == []
    assert o[0][0].tipo is TipoOrdem.ALVO and o[0][0].lado is Lado.VENDA


@pytest.mark.parametrize("qty,esperado", [("100", 100), (100.0, 100)])
def test_qty_coagida(qty, esperado):
    o, _ = ee.montar_ordens("u1", [pos(qty=qty)], PAR)
    assert o and o[0][0].qtd == esperado and isinstance(o[0][0].qtd, int)


@pytest.mark.parametrize("qty", [100.5, "x", 0, True, None])
def test_qty_corrompida_bloqueia_sem_excecao(qty):
    o, bl = ee.montar_ordens("u1", [pos(qty=qty)], PAR)
    assert o == [] and {b["motivo"] for b in bl} == {"dado_corrompido"}


@pytest.mark.parametrize("v", [None, 0, -1, "x", True, float("nan")])
def test_marco_invalido_sem_ordem(v):
    o, bl = ee.montar_ordens("u1", [pos(stop=v, alvo=None)], PAR)
    assert o == []


def test_lastro_bloqueia_ambos_marcos():
    o, bl = ee.montar_ordens("u1", [pos(qtyTravada=100)], PAR)
    assert o == [] and sorted((b["marco"], b["motivo"]) for b in bl) == [
        ("alvo", "lastro"), ("stop", "lastro")]


def test_marcas_defesa_fail_closed():
    for marca, motivo in [({"estado": "lado_errado"}, "lado_errado_ao_salvar"),
                          ({"estado": "pendente"}, "nao_validado_aguardando"),
                          ({"estado": "validado"}, "lado_errado_ao_salvar"),
                          ({}, "lado_errado_ao_salvar"), (None, "lado_errado_ao_salvar"),
                          ("x", "lado_errado_ao_salvar")]:
        o, bl = ee.montar_ordens("u1", [pos(alvo=None, marcoNaoValidado={"stop": marca})], PAR)
        assert o == [] and [b["motivo"] for b in bl] == [motivo], marca


def test_criada_em_iso_valido_invalido_sem_fuso():
    o, _ = ee.montar_ordens("u1", [pos()], PAR)
    assert o[0][0].criada_em == dt(10, 18, 0)
    for ruim in ("lixo", "2026-12-10T18:00:00", None):
        o, _ = ee.montar_ordens("u1", [pos(stopCriadaEm=ruim, alvo=None)], PAR)
        assert o[0][0].criada_em is None


# ----------------------------------------------------------- opcoes (D-09)
CALL = {"id": "PETRH340", "underlying": "PETR4", "optionType": "call", "strike": 34.0,
        "expiration": "2026-12-18", "qty": 100, "side": "vendida",
        "lastro": {"t": "PETR4", "qty": 100}}


def test_call_vendida_montada_com_contract_symbol():
    ps, blq, glob = ee.montar_posicoes_opcao([CALL, {**CALL, "id": "X", "side": None}])
    assert len(ps) == 1 and blq == set() and glob is False
    p = ps[0]
    assert (p.id, p.ticker, p.subjacente) == ("PETRH340", "PETRH340", "PETR4")
    assert (p.tipo_opcao, p.posicao, p.vencimento) == ("CALL", "VENDIDA", date(2026, 12, 18))


def test_call_corrompida_bloqueia_subjacente_ou_global():
    ps, blq, glob = ee.montar_posicoes_opcao([{**CALL, "strike": 0}])
    assert ps == () and blq == {"PETR4"} and glob is False
    ps, blq, glob = ee.montar_posicoes_opcao([{**CALL, "underlying": None}])
    assert glob is True
    assert ee.montar_posicoes_opcao("lixo")[2] is True


def test_nunca_perna_vinculada_nem_vencimento_em_codigo():
    tree = ast.parse(FONTE.read_text())
    nomes = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    kws = {k.arg for n in ast.walk(tree) if isinstance(n, ast.Call) for k in n.keywords}
    attrs = {(n.value.id, n.attr) for n in ast.walk(tree)
             if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)}
    assert "perna_vinculada_id" not in kws | nomes
    assert ("TipoOrdem", "VENCIMENTO") not in attrs and ("TipoOrdem", "TRAILING") not in attrs


# ---------------------------------------------------------------- cotacoes
def test_cotacoes_so_de_acao():
    agora = dt(14, 11, 0, 30)
    qd = {"PETR4": q(30.0, dt(14, 11, 0)), "PETRA123": q(1.0, dt(14, 11, 0)),
          "VALE3": q(0, dt(14, 11, 0))}  # preço inválido: não entra; velha entraria (a R1 do motor recusa)
    r = ee.montar_cotacoes(["PETR4", "VALE3", "XXXX3"], qd, agora, CAL)
    assert list(r) == ["PETR4"]


def _vela(d, open_):
    return {"date": d, "open": open_, "high": open_ + 1, "low": open_ - 1, "close": open_}


def _semear(t, velas):
    candle_cache._CACHE[candle_cache._key(t, "1d")] = {"candles": velas}


def test_vespera_escolhida_por_data_nao_pela_ultima(monkeypatch):
    # getter com open 9,50 (= ontem); a vela de HOJE (9,85, parcial) é a última da série
    _semear("MGLU3", [_vela("2026-12-09", 9.2), _vela("2026-12-10", 9.5), _vela("2026-12-11", 9.85)])
    assert ee.vela_do_pregao_anterior("MGLU3", date(2026, 12, 11))["open"] == 9.5
    agora = dt(11, 10, 12, 30)
    qd = {"MGLU3": q(9.5, dt(11, 10, 12), open=9.5, low=9.4, high=9.6)}
    c = ee.montar_cotacoes(["MGLU3"], qd, agora, CAL)["MGLU3"]
    assert c.abertura is None and c.minima is None and c.maxima is None  # trio zerado
    # contraste: um `[-1]` ingênuo compararia 9,50 com 9,85 e aceitaria o trio
    assert motor_insumos.cotacao_do_getter("MGLU3", qd["MGLU3"], agora, CAL,
                                           vespera=_vela("2026-12-11", 9.85)).abertura == 9.5


def test_vespera_segunda_usa_sexta_e_sem_vela_aceita_trio():
    _semear("VALE3", [_vela("2026-12-10", 1.0), _vela("2026-12-11", 7.0)])
    assert ee.vela_do_pregao_anterior("VALE3", date(2026, 12, 14))["open"] == 7.0
    _semear("RENT3", [_vela("2026-12-09", 5.0)])  # série termina antes da véspera
    assert ee.vela_do_pregao_anterior("RENT3", date(2026, 12, 11)) is None
    qd = {"RENT3": q(27.9, dt(11, 10, 12), open=27.6, low=27.5, high=28.2)}
    c = ee.montar_cotacoes(["RENT3"], qd, dt(11, 10, 12, 30), CAL)["RENT3"]
    assert c.abertura == 27.6


def test_vespera_le_so_peek(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("rede/get/load proibidos")
    for nome in ("get", "load", "fetch"):
        if hasattr(candle_cache, nome):
            monkeypatch.setattr(candle_cache, nome, boom)
    assert ee.vela_do_pregao_anterior("ZZZZ3", date(2026, 12, 11)) is None


# --------------------------------------------------------- ultimo tick (D-12)
def test_ler_ultimo_tick():
    c = _conn()
    assert ee.ler_ultimo_tick(c) is None
    db.kv_set(c, "motorUltimoTick", {"ts": dt(11, 10, 0).timestamp()}, user_id=None)
    assert ee.ler_ultimo_tick(c) == dt(11, 10, 0)
    for ruim in ({"ts": "x"}, {"ts": True}, "lixo", {"ts": float("nan")}, {}):
        db.kv_set(c, "motorUltimoTick", ruim, user_id=None)
        assert ee.ler_ultimo_tick(c) is None


# ----------------------------------------------------- decidir_escopo (motor real)
def _rodar(c, posicoes, quotes, agora, opts=None, **kw):
    kw.setdefault("persistir_marcas", False)
    return ee.decidir_escopo(c, "u1", posicoes, opts or [], PAR, quotes, agora, **kw)


def test_t2_igual_ao_teste_puro():
    c = _conn()
    agora = dt(4, 11, 51, 30)
    p = pos("MGLU3", qty=100, stop=9.70, alvo=None, stopCriadaEm="2026-12-03T18:00:00-03:00")
    qd = {"MGLU3": q(9.68, dt(4, 11, 51), open=9.9, low=9.6, high=10.1)}
    ctx = _rodar(c, [p], qd, agora)
    ex = [d for d in ctx.decisoes if d.acao is Acao.EXECUTAR]
    assert len(ex) == 1 and ex[0].execucao.preco_execucao == 9.68


def test_call_vendida_aberta_nao_executa_acao():
    c = _conn()
    agora = dt(11, 11, 0, 30)
    qd = {"PETR4": q(27.0, dt(11, 11, 0), open=29.0, low=26.9, high=29.1),
          "PETRH340": q(0.5, dt(11, 11, 0))}
    for p in (pos(qtyTravada=100, alvo=None), pos(alvo=None)):
        ctx = _rodar(c, [p], qd, agora, [CALL])
        assert not [d for d in ctx.decisoes if d.acao is Acao.EXECUTAR]
    ctx = _rodar(c, [pos(alvo=None, qtyTravada=100)], qd, agora, [CALL])
    assert [b["motivo"] for b in ctx.bloqueios] == ["lastro"]


def test_opcao_corrompida_bloqueia_acao():
    c = _conn()
    qd = {"PETR4": q(27.0, dt(11, 11, 0), open=29.0, low=26.9, high=29.1)}
    ctx = _rodar(c, [pos(alvo=None)], qd, dt(11, 11, 0, 30), [{**CALL, "strike": 0}])
    assert not [d for d in ctx.decisoes if d.acao is Acao.EXECUTAR]
    assert [b["motivo"] for b in ctx.bloqueios] == ["lastro"]


def test_ultimo_tick_global_define_atraso():
    agora = dt(11, 11, 0, 30)
    p = pos(stopCriadaEm="2026-12-11T10:30:00-03:00", alvo=None)
    qd = {"PETR4": q(27.9, dt(11, 11, 0), open=28.5, low=27.8, high=28.6)}
    for antes, atrasada in ((20, True), (4, False)):
        c = _conn()
        db.kv_set(c, "motorUltimoTick", {"ts": (agora.timestamp() - antes * 60)}, user_id=None)
        db.kv_set(c, "motorUltimoTick", {"ts": 1}, user_id="u1")  # por usuário: ignorado
        db.kv_set(c, "motorUltimoTick", {"ts": (agora.timestamp() - antes * 60)}, user_id=None)
        ctx = _rodar(c, [p], qd, agora)
        ex = [d for d in ctx.decisoes if d.acao is Acao.EXECUTAR]
        assert len(ex) == 1 and ex[0].execucao.atrasada is atrasada


def test_chaves_on_vs_sombra():
    c = _conn()
    agora = dt(11, 11, 0, 30)
    p = pos(stopCriadaEm="2026-12-11T10:30:00-03:00", alvo=None)
    qd = {"PETR4": q(27.9, dt(11, 11, 0), open=28.5, low=27.8, high=28.6)}
    ctx = _rodar(c, [p], qd, agora)
    d0 = next(d for d in ctx.decisoes if d.acao is Acao.EXECUTAR)
    chave = d0.chave_idempotencia
    ctx_on = _rodar(c, [p], qd, agora, chaves=frozenset({chave}))
    assert [(d.acao, d.motivo) for d in ctx_on.decisoes] == [(Acao.NADA, "ja_executada")]
    assert [d.acao for d in _rodar(c, [p], qd, agora, chaves=frozenset()).decisoes] == [Acao.EXECUTAR]


def test_parametros_do_motor(monkeypatch):
    chamadas = {}

    def espiao(estado, cot, relogio, cal, **kw):
        chamadas.update(kw, cal=cal)
        return []
    monkeypatch.setattr(ee, "decidir", espiao)
    monkeypatch.setenv("B3_MOTOR_MAX_IDADE_COTACAO_S", "60")
    c = _conn()
    _rodar(c, [pos()], {}, dt(11, 11, 0, 30))
    assert chamadas["max_idade_s"] == 60 == frescor.max_idade_s()
    assert isinstance(chamadas["cal"], CalendarioPregao)
    assert chamadas["corte_vencimento"] == motor_insumos.corte_vencimento_do_dia(date(2026, 12, 11))
    assert "limiar_lacuna_s" not in chamadas


def test_max_idade_ao_vivo_muda_resultado(monkeypatch):
    c = _conn()
    p = pos(stopCriadaEm="2026-12-11T10:30:00-03:00", alvo=None)
    qd = {"PETR4": q(27.9, dt(11, 11, 0), open=28.5, low=27.8, high=28.6)}
    assert [d.acao for d in _rodar(c, [p], qd, dt(11, 11, 3)).decisoes] == [Acao.EXECUTAR]
    monkeypatch.setenv("B3_MOTOR_MAX_IDADE_COTACAO_S", "60")
    assert [d.acao for d in _rodar(c, [p], qd, dt(11, 11, 3)).decisoes] == [Acao.ENFILEIRAR]


def test_fonte_sem_last_user_run_nem_hardcode_18h():
    src = FONTE.read_text()
    assert "LAST_USER_RUN" not in src and "time(18, 0)" not in src
    assert "corte_vencimento=" in src
