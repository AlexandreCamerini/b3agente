"""Fase 53-11, Task 3: R-05 (recompra no mesmo instante), D-09/R-04 (venda coberta), D-13 ESTREITA
com adendo (Gate 53-13 item 4, 2026-12-12 + ajuste final pos-gate de 2026-12-13), reenvio (vi)/(vii),
despertar (iv) e as verdades negativas (motor intocado, VERSAO_MOTOR == 1.1.0).

Harness: `TestClient(main.app)` SEM `with` (o startup nao sobe o scheduler real) e fixture autouse
que zera o despertador no setup e no teardown (W-d). O PUT passa pela rota real; o ciclo roda pelo
loop real (`apoio_loop.rodar_tick` -> `agent.run_cycle_for` real sobre a MESMA conexao da rota).
As verificacoes de git (web/, boris_engine, SERVER_BUILD_ID) ficam no bloco `verification` do plano:
git em teste e fragil."""
import asyncio
import sys
from datetime import date, datetime

import pytest

from app import agent, brapi, db, despertador, pregao, store
from boris_engine.tipos import BRT, VERSAO_MOTOR, Acao
from tests.engine import apoio_loop as al
from tests.engine.apoio_fixtures import checar_faixa, primeiro_candle_do_dia
from tests.engine.apoio_loop import D

from .relogio_pregao import fixar_instante
from .test_motor_ciclo_on import conn_real, kv, pos_real
from .test_motor_rotas_on import _cache_brapi, _cliente

QUINTA_1800 = datetime(2026, 12, 10, 18, 0, tzinfo=BRT)
STOP_MGLU = 9.85
OPERADOR_TERMO = {"aceitoEm": "2026-01-01", "versao": "1"}


@pytest.fixture(autouse=True)
def _isolado(monkeypatch):
    original = sys.modules.get("app.main")
    despertador.limpar()
    despertador.desregistrar()
    al.preparar_ambiente(monkeypatch)
    yield
    al.zerar_processo()
    if original is not None:
        sys.modules["app.main"] = original
    else:
        sys.modules.pop("app.main", None)


# ------------------------------------------------------------------ helpers
def cliente_real(monkeypatch, relogio):
    """`_cliente` do 53-07 troca `run_cycle_for` por um fake; aqui o ciclo e o REAL."""
    real = agent.run_cycle_for
    c, m, h, uid, chamadas = _cliente(monkeypatch, relogio=relogio)
    monkeypatch.setattr(agent, "run_cycle_for", real)
    al.preparar_ambiente(monkeypatch)
    conn = m._conn
    store.set_config(conn, {"operadorTermo": OPERADOR_TERMO, "appMode": "operador"}, user_id=uid)
    ag = dict(store.get(conn, "agent", user_id=uid))
    ag.update({"serverEnabled": True, "autonomous": True, "mode": "executar", "maxOpsDia": 5})
    db.kv_set(conn, "agent", ag, user_id=uid)
    db.kv_set(conn, "cash", 100000.0, user_id=uid)
    return c, m, h, uid


def comprar(m, uid, t, qty, avg):
    store.buy(m._conn, t, qty, avg, user_id=uid)


def pos_de(m, uid, t):
    return next((p for p in store.get(m._conn, "positions", user_id=uid) if p["t"] == t), None)


def marca_stop(m, uid, t):
    p = pos_de(m, uid, t)
    mk = ((p or {}).get("marcoNaoValidado") or {}).get("stop")
    return mk


def estado_stop(m, uid, t):
    mk = marca_stop(m, uid, t)
    return mk.get("estado") if isinstance(mk, dict) else None


def n_exec(m, uid):
    return al.n_execucoes(m._conn, uid)


def naoexecutados(resultados, motivo=None):
    out = [e["naoExecutado"] for r in resultados for e in (r or {}).get("events", [])
           if e.get("naoExecutado")]
    return [n for n in out if motivo is None or n.get("motivo") == motivo]


def tick(m, uid, monkeypatch, inst, ticker, price, as_of, *, trio=None, ultimo=None, **kw):
    spec = dict(price=price, as_of=as_of, **(trio or {}))
    if ultimo is not None:
        al.semear_ultimo_tick(m._conn, ultimo)
    return al.rodar_tick(m._conn, inst, al.getter_de_ticks(inst, {ticker: spec}), monkeypatch,
                         escopo=uid, **kw)


def put(c, h, t, **body):
    return c.put(f"/api/position/{t}", json=body, headers=h)


# ===================================================================== R-05
def test_r05_recompra_no_mesmo_instante_executa_de_novo(monkeypatch):
    c = conn_real([pos_real(t="PETR4", stop=38.0, alvo=50.0, qty=100, avg=40.0)])
    inst = D(13, 0, 10)
    spec = dict(price=37.5, as_of=D(13, 0, 4), open=38.1, low=37.5, high=38.2)
    g = al.getter_de_ticks(inst, {"PETR4": spec})
    al.semear_ultimo_tick(c, D(12, 57, 10))
    r1 = al.rodar_tick(c, inst, g, monkeypatch)
    assert r1["executed"] == 1 and kv(c, "positions") == []
    store.buy(c, "PETR4", 100, 40.0, user_id="u1")                # posicaoId novo
    store.set_position(c, "PETR4", stop=38.0, has_stop=True, user_id="u1", manual=True)
    novo = kv(c, "positions")[0]
    assert novo["posicaoId"] != "p1" and novo["stop"] == 38.0
    r2 = al.rodar_tick(c, inst, g, monkeypatch)                   # MESMO instante congelado
    assert r2["executed"] == 1, "a recompra cruzou o stop novo e executa de novo"
    rows = c.execute("SELECT chave_idempotencia, ordem_id, regra_id, preco_execucao FROM execucoes "
                     "ORDER BY id").fetchall()
    assert len(rows) == 2 and rows[0][0] != rows[1][0] and rows[0][1] != rows[1][1], rows
    assert kv(c, "positions") == []


# ===================================================================== D-09 / R-04
CALL_PETR = {"id": "PETRC380", "underlying": "PETR4", "optionType": "call", "strike": 38.0,
             "expiration": "2027-03-19", "qty": 100, "avg": 0.8, "stop": None, "alvo": None,
             "abertaEm": "2026-12-09 12:00", "side": "vendida", "lastro": {"t": "PETR4", "qty": 100},
             "ivEntrada": None, "deltaEntrada": None, "hv21Entrada": None}


@pytest.mark.parametrize("strike", [38.0, 0], ids=["call_valida", "opcao_corrompida_strike_0"])
def test_d09_call_vendida_aberta_nada_vende_e_avisa_lastro(monkeypatch, strike):
    call = dict(CALL_PETR, strike=strike)
    c = conn_real([pos_real(t="PETR4", stop=38.0, alvo=50.0, qty=100, avg=40.0, qtyTravada=100)],
                  option_positions=[call])
    inst = D(13, 0, 10)
    specs = {"PETR4": dict(price=37.5, as_of=D(13, 0, 4), open=38.1, low=37.5, high=38.2),
             "PETRC380": dict(price=1.10, as_of=D(13, 0, 4))}     # cotacao fresca da call injetada
    al.semear_ultimo_tick(c, D(12, 57, 10))
    r = al.rodar_tick(c, inst, al.getter_de_ticks(inst, specs), monkeypatch)
    assert al.n_execucoes(c) == 0 and al.n_vendas_history(c) == 0
    assert kv(c, "positions")[0]["qty"] == 100, "nada vendeu"
    ne = naoexecutados([r], "lastro")
    assert len(ne) == 1 and ne[0]["t"] == "PETR4", r["events"]


# ===================================================================== D-13 estreita (MGLU3)
def cenario_mglu3(monkeypatch, ref):
    """MGLU3 04/12 (sexta): PUT de stop 9,85 as 11:40 com cache velho (25 min; era 20 até o limite subir p/ 1200 s em 2026-12-15) -> marca pendente."""
    inst = datetime(2026, 12, 4, 11, 40, tzinfo=BRT)
    c, m, h, uid = cliente_real(monkeypatch, inst)
    comprar(m, uid, "MGLU3", 3000, 10.50)
    brapi._quote_cache.clear()
    if ref is not None:
        _cache_brapi(ref, inst, idade_s=25 * 60, t="MGLU3")
    r = put(c, h, "MGLU3", stop=STOP_MGLU)
    assert r.status_code == 200, r.text
    mk = marca_stop(m, uid, "MGLU3")
    assert mk["estado"] == "pendente" and mk["salvoEm"] == "2026-12-04T11:40:00-03:00"
    assert mk["precoRefSalvar"] == ref
    assert uid in despertador.pendentes()
    return c, h, m, uid


def d4(h, mi, s=0):
    return D(h, mi, s, dia=4)


@pytest.mark.parametrize("ref", [9.90, None, 9.80], ids=["ref_lado_certo", "sem_referencia", "ref_lado_errado"])
def test_i_mglu3_salvo_durante_o_continuo_nao_vende_e_avisa_uma_vez(monkeypatch, ref):
    # Gate 53-13 item 4: a referencia do lado certo NAO libera a venda de um stop salvo DURANTE o
    # contínuo; o criterio e o instante do salvamento (salvoEm 11:40) x inicio do continuo da 1a
    # cotacao valida, mais a referencia (precoRefSalvar presente e do lado certo).
    c, h, m, uid = cenario_mglu3(monkeypatch, ref)
    r1 = tick(m, uid, monkeypatch, d4(11, 41, 30), "MGLU3", 9.75, d4(11, 41), ultimo=d4(11, 38, 30))
    assert n_exec(m, uid) == 0 and al.n_vendas_history(m._conn, uid) == 0
    assert pos_de(m, uid, "MGLU3")["qty"] == 3000
    assert estado_stop(m, uid, "MGLU3") == "lado_errado"
    r2 = tick(m, uid, monkeypatch, d4(11, 45, 30), "MGLU3", 9.75, d4(11, 45))
    assert n_exec(m, uid) == 0 and estado_stop(m, uid, "MGLU3") == "lado_errado"
    assert len(naoexecutados([r1, r2], "lado_errado_ao_salvar")) == 1, \
        "exatamente 1 naoExecutado no dia, mesmo com 2 ticks"
    assert len(naoexecutados([r2])) == 0, "o 2o tick nao repete o aviso"


def test_iii_adendo_marca_lado_errado_limpa_com_cotacao_do_lado_certo_e_r3_depois(monkeypatch):
    c, h, m, uid = cenario_mglu3(monkeypatch, 9.90)
    carimbo = pos_de(m, uid, "MGLU3")["stopCriadaEm"]
    assert carimbo == "2026-12-04T11:40:00-03:00"
    tick(m, uid, monkeypatch, d4(11, 41, 30), "MGLU3", 9.75, d4(11, 41), ultimo=d4(11, 38, 30))
    assert estado_stop(m, uid, "MGLU3") == "lado_errado"
    tick(m, uid, monkeypatch, d4(11, 50, 30), "MGLU3", 9.90, d4(11, 50), ultimo=d4(11, 47, 30))
    p = pos_de(m, uid, "MGLU3")
    assert "stop" not in (p.get("marcoNaoValidado") or {}), "marca limpa pela cotacao do lado certo"
    assert p["stopCriadaEm"] == carimbo, "limpar a marca NUNCA muda o stopCriadaEm"
    piso = db.kv_get(m._conn, "motorPisoArmacao", None, user_id=None)
    assert "MGLU3" in piso["tickers"] and "11:41:00" in repr(piso["tickers"]["MGLU3"])
    assert n_exec(m, uid) == 0
    inst = d4(11, 55, 30)
    ctxs = al.espiar_decisoes(monkeypatch)
    tick(m, uid, monkeypatch, inst, "MGLU3", 9.80, d4(11, 55), ultimo=d4(11, 52, 30))
    rows = m._conn.execute("SELECT regra_id, preco_execucao FROM execucoes WHERE user_id = ?",
                           (uid,)).fetchall()
    assert len(rows) == 1 and rows[0][0] == "R3-PREGAO-CONTINUO" and rows[0][1] <= STOP_MGLU, rows
    # igual ao decidir puro com a Ordem de criada_em EFETIVO = max(carimbo 11:40, piso 11:41:00)
    q = al.cotacao_de_tick("MGLU3", inst, price=9.80, as_of=d4(11, 55))
    [d] = al.decidir_puro("MGLU3", 3000, STOP_MGLU, d4(11, 41), q, inst, d4(11, 52, 30))
    assert (d.acao, d.regra_id, d.execucao.preco_execucao) == (Acao.EXECUTAR, rows[0][0], rows[0][1])


def test_v_armadilha_lado_errado_atravessa_a_noite_e_abertura_do_lado_errado_nao_vende(monkeypatch):
    c, h, m, uid = cenario_mglu3(monkeypatch, 9.90)
    tick(m, uid, monkeypatch, d4(11, 41, 30), "MGLU3", 9.75, d4(11, 41), ultimo=d4(11, 38, 30))
    assert estado_stop(m, uid, "MGLU3") == "lado_errado"
    # proximo DIA DE PREGAO: 05/12 e sabado (nenhuma cotacao seria valida); escolhido por calendario
    assert not pregao.is_trading_day(date(2026, 12, 5))
    prox = next(date(2026, 12, 4 + k) for k in range(1, 6) if pregao.is_trading_day(date(2026, 12, 4 + k)))
    assert prox == date(2026, 12, 7)
    inst = datetime(prox.year, prox.month, prox.day, 10, 5, 30, tzinfo=BRT)
    as_of = datetime(prox.year, prox.month, prox.day, 10, 5, 0, tzinfo=BRT)
    antes = pos_de(m, uid, "MGLU3")["qty"]
    tick(m, uid, monkeypatch, inst, "MGLU3", 9.70, as_of,
         trio=dict(open=9.72, low=9.68, high=9.80), ultimo=datetime(2026, 12, 7, 10, 2, 30, tzinfo=BRT))
    assert n_exec(m, uid) == 0 and pos_de(m, uid, "MGLU3")["qty"] == antes
    assert estado_stop(m, uid, "MGLU3") == "lado_errado", "a marca continua: cotacao do lado errado nao a limpa"


def test_vii_stop_armado_reenvio_e_cache_velho_executa_pela_r3(monkeypatch):
    d0 = datetime(2026, 12, 4, 10, 30, tzinfo=BRT)
    c, m, h, uid = cliente_real(monkeypatch, d0)
    comprar(m, uid, "MGLU3", 3000, 10.50)
    brapi._quote_cache.clear()
    _cache_brapi(9.90, d0, idade_s=0, t="MGLU3")                     # cotacao valida as 10:30
    r = put(c, h, "MGLU3", stop=STOP_MGLU)
    assert r.status_code == 200 and marca_stop(m, uid, "MGLU3") is None
    criada = pos_de(m, uid, "MGLU3")["stopCriadaEm"]
    i2 = datetime(2026, 12, 4, 11, 40, tzinfo=BRT)
    fixar_instante(monkeypatch, i2)
    brapi._quote_cache.clear()
    _cache_brapi(9.90, i2, idade_s=25 * 60, t="MGLU3")               # cache velho (asOf 11:15)
    r = put(c, h, "MGLU3", stop=STOP_MGLU, alvo=12.0)               # reenvio do stop + alvo novo
    assert r.status_code == 200, r.text
    assert marca_stop(m, uid, "MGLU3") is None, "o reenvio do stop intocado nao cria marca"
    assert pos_de(m, uid, "MGLU3")["stopCriadaEm"] == criada
    inst = d4(11, 41, 30)
    ctxs = al.espiar_decisoes(monkeypatch)
    tick(m, uid, monkeypatch, inst, "MGLU3", 9.75, d4(11, 41), ultimo=d4(11, 38, 30))
    rows = m._conn.execute("SELECT regra_id, preco_execucao FROM execucoes WHERE user_id = ?",
                           (uid,)).fetchall()
    assert len(rows) == 1 and rows[0][1] <= STOP_MGLU, rows
    q = al.cotacao_de_tick("MGLU3", inst, price=9.75, as_of=d4(11, 41))
    [d] = al.decidir_puro("MGLU3", 3000, STOP_MGLU, datetime.fromisoformat(criada), q, inst, d4(11, 38, 30))
    assert (d.acao, d.regra_id, d.execucao.preco_execucao) == (Acao.EXECUTAR, rows[0][0], rows[0][1])
    assert rows[0][0] == "R3-PREGAO-CONTINUO"


def test_iv_put_acorda_passada_rapida_com_cotacao_fresca_nao_vende_e_avisa_uma_vez(monkeypatch):
    c, h, m, uid = cenario_mglu3(monkeypatch, 9.90)          # PUT 11:40, cache de 25 min (acima de max_idade)
    resultados = []
    original = agent.run_cycle_for

    async def espia(conn, scope, g, origem="agendado", **kw):
        r = await original(conn, scope, g, origem=origem, **kw)
        resultados.append(r)
        return r
    monkeypatch.setattr(agent, "run_cycle_for", espia)

    def passada(inst, price, as_of):
        fixar_instante(monkeypatch, inst)
        monkeypatch.setattr(agent.time, "time", lambda: inst.timestamp())
        g = al.getter_de_ticks(inst, {"MGLU3": dict(price=price, as_of=as_of)})

        async def roda():
            evento = asyncio.Event()
            despertador.registrar(asyncio.get_running_loop(), evento)
            return await agent._passada_rapida(m._conn, evento, g, None, None, None)
        asyncio.run(roda())
        despertador.desregistrar()

    passada(d4(11, 41, 30), 9.75, d4(11, 41))
    assert n_exec(m, uid) == 0 and al.n_vendas_history(m._conn, uid) == 0
    assert estado_stop(m, uid, "MGLU3") == "lado_errado"
    assert len(naoexecutados(resultados, "lado_errado_ao_salvar")) == 1
    despertador.acordar(uid, "imediato")
    passada(d4(11, 45, 30), 9.75, d4(11, 45))
    assert len(resultados) == 2, "a 2a passada rodou"
    assert n_exec(m, uid) == 0
    assert len(naoexecutados(resultados, "lado_errado_ao_salvar")) == 1, "exatamente 1 em >= 2 passadas"


# ===================================================================== D-13 estreita (T1 / RENT3)
def c0_rent():
    c0 = primeiro_candle_do_dia("RENT3", date(2026, 12, 11))
    assert c0 is not None
    return c0


def cenario_t1(monkeypatch, ref):
    """RENT3 500: PUT de stop 28,00 em 10/12 18:00 (fora do pregao), referencia so em cache."""
    c, m, h, uid = cliente_real(monkeypatch, QUINTA_1800)
    comprar(m, uid, "RENT3", 500, 29.0)
    brapi._quote_cache.clear()
    if ref is not None:
        _cache_brapi(ref, QUINTA_1800, idade_s=3600, t="RENT3")      # asOf 10/12 17:00 = refEm
    r = put(c, h, "RENT3", stop=28.00)
    assert r.status_code == 200, r.text
    mk = marca_stop(m, uid, "RENT3")
    assert mk["estado"] == "pendente" and mk["precoRefSalvar"] == ref
    assert mk["salvoEm"] == "2026-12-10T18:00:00-03:00"
    assert pos_de(m, uid, "RENT3")["stopCriadaEm"] == "2026-12-10T18:00:00-03:00"
    return c, h, m, uid


def tick_t1_1012(m, uid, monkeypatch):
    c0 = c0_rent()
    inst = D(10, 12)
    ctxs = al.espiar_decisoes(monkeypatch)
    spec = dict(price=27.94, as_of=D(10, 11), open=c0.abertura, low=c0.minima, high=c0.maxima)
    al.semear_ultimo_tick(m._conn, D(10, 9, 30))
    r = al.rodar_tick(m._conn, inst, al.getter_de_ticks(inst, {"RENT3": spec}), monkeypatch, escopo=uid)
    return r, ctxs, spec, inst


def afirmar_t1_executa_r2(m, uid, spec, inst):
    rows = m._conn.execute("SELECT regra_id, preco_execucao FROM execucoes WHERE user_id = ?",
                           (uid,)).fetchall()
    assert rows == [("R2-GAP-ABERTURA", 27.89)], rows
    for e in al.execucoes_como_objetos(m._conn, uid):
        checar_faixa(e, "RENT3")
    q = al.cotacao_de_tick("RENT3", inst, **spec)
    # Ordem do puro com criada_em = stopCriadaEm GRAVADO (10/12 18:00), nunca salvoEm do reenvio
    [d] = al.decidir_puro("RENT3", 500, 28.0, D(18, 0, dia=10), q, inst, D(10, 9, 30))
    assert (d.acao, d.regra_id, d.execucao.preco_execucao) == (Acao.EXECUTAR, "R2-GAP-ABERTURA", 27.89)
    assert pos_de(m, uid, "RENT3") is None, "posicao vendida; marca saiu junto"


def test_ii_t1_com_referencia_do_lado_certo_executa_r2_a_27_89(monkeypatch):
    c, h, m, uid = cenario_t1(monkeypatch, 28.40)
    mk = marca_stop(m, uid, "RENT3")
    assert mk["refEm"] == "2026-12-10T17:00:00-03:00"
    r, ctxs, spec, inst = tick_t1_1012(m, uid, monkeypatch)        # 10:12 = tick de nascimento
    afirmar_t1_executa_r2(m, uid, spec, inst)


@pytest.mark.parametrize("ref,rotulo", [(None, "sem_referencia"), (27.50, "ref_lado_errado_27_50")])
def test_ii_b_c_t1_sem_referencia_ou_do_lado_errado_nao_vende(monkeypatch, ref, rotulo):
    # Limitacao aceita (53-12): stop salvo sem referencia fica sem protecao automatica ate a 1a
    # cotacao valida do lado certo ou edicao; erro de digitacao noturno (stop 28,00 acima do ultimo
    # preco conhecido 27,50; em off o PUT daria 400) nao vira venda na abertura (Esclarecimento do
    # item 4).
    c, h, m, uid = cenario_t1(monkeypatch, ref)
    r, ctxs, spec, inst = tick_t1_1012(m, uid, monkeypatch)
    assert n_exec(m, uid) == 0 and al.n_vendas_history(m._conn, uid) == 0
    assert pos_de(m, uid, "RENT3")["qty"] == 500
    assert estado_stop(m, uid, "RENT3") == "lado_errado"
    assert len(naoexecutados([r], "lado_errado_ao_salvar")) == 1


def test_vi_t1_com_reenvio_as_10h02_nao_renova_salvo_em_e_executa_r2(monkeypatch):
    c, h, m, uid = cenario_t1(monkeypatch, 28.40)
    antes = dict(marca_stop(m, uid, "RENT3"))
    carimbo = pos_de(m, uid, "RENT3")["stopCriadaEm"]
    i_put = datetime(2026, 12, 11, 10, 2, tzinfo=BRT)
    fixar_instante(monkeypatch, i_put)
    r = put(c, h, "RENT3", stop=28.00, alvo=40.0)                    # stop igual + alvo novo valido
    assert r.status_code == 200, r.text
    assert marca_stop(m, uid, "RENT3") == antes, "reenvio nao renova salvoEm"
    assert pos_de(m, uid, "RENT3")["stopCriadaEm"] == carimbo
    r, ctxs, spec, inst = tick_t1_1012(m, uid, monkeypatch)
    afirmar_t1_executa_r2(m, uid, spec, inst)


# ===================================================================== negativas
def test_negativa_versao_do_motor_nao_mudou():
    assert VERSAO_MOTOR == "1.1.0"
