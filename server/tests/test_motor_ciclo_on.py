"""Fase 53-09, Task 1 (e Task 3): orquestracao A1 do motor (executor.ciclo_a1,
executor.sombra, executor.sombra_somente, executor.politica_a1) e o ciclo real em on.

O motor e sempre chamado pelo atributo do modulo: o monkeypatch alvo e
`executor_estado.decidir_escopo` (nao `executor.decidir_escopo`)."""
import ast
import json
import os
import pathlib
import tempfile
from datetime import datetime

import pytest

from app import (agent, candle_cache, candle_provider, db, executor, executor_estado,
                 motor_sombra, obslog, store)
from app.executor_estado import ContextoDecisao
from boris_engine.tipos import (BRT, R1_FRESCOR, R2_GAP, R3_CONTINUO, VERSAO_MOTOR, Acao,
                                Decisao, Execucao, Lado, Ordem, TipoOrdem)

from .relogio_pregao import injetar_data

AGORA = datetime(2026, 12, 14, 13, 0, 10, tzinfo=BRT)      # segunda, contínuo
AS_OF = datetime(2026, 12, 14, 13, 0, 4, tzinfo=BRT)
PAR_EXEC = {"serverEnabled": True, "mode": "executar", "rules": {"stop": True, "alvo": True},
            "maxOpsDia": 3, "maxValorOp": 0.0}


@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    candle_cache.reset()
    executor._FALHAS_INTERNAS.clear()
    injetar_data(monkeypatch, AGORA)
    yield
    candle_cache.reset()
    executor._FALHAS_INTERNAS.clear()


def _conn(positions=None):
    d = tempfile.mkdtemp(prefix="b3_ciclo_on_")
    c = db.connect(os.path.join(d, "b3.db"))
    store.ensure_defaults(c, user_id="u1")
    db.kv_set(c, "positions", positions or [], user_id="u1")
    db.kv_set(c, "cash", 1000.0, user_id="u1")
    db.kv_set(c, "history", [], user_id="u1")
    db.kv_set(c, "agent", {"maxOpsDia": 3, "maxValorOp": 0}, user_id="u1")
    return c


def mk(t="PETR4", marco="stop", gatilho=37.5, qtd=100, acao=Acao.EXECUTAR, regra=R3_CONTINUO,
       motivo=None, preco_exec=None, pos_extra=None):
    oid = f"u1:{t}:p1:{marco}:car"
    ordem = Ordem(id=oid, tipo=TipoOrdem.STOP_LOSS if marco == "stop" else TipoOrdem.ALVO,
                  lado=Lado.VENDA, ticker=t, qtd=qtd, gatilho=gatilho)
    pos = {"t": t, "qty": qtd, "avg": 40.0, "stop": gatilho if marco == "stop" else 30.0,
           "alvo": gatilho if marco == "alvo" else 60.0, "posicaoId": "p1", **(pos_extra or {})}
    exe = None
    if acao is Acao.EXECUTAR:
        pe = gatilho if preco_exec is None else preco_exec
        exe = Execucao(ordem_id=oid, preco_gatilho=gatilho, hora_gatilho=None, preco_execucao=pe,
                       hora_execucao=AGORA, cotacao_as_of=AS_OF, fonte="brapi", regra_id=regra,
                       versao_motor=VERSAO_MOTOR, atrasada=False, chave_idempotencia=f"{oid}|d|R3",
                       motivo_hora_gatilho="sem_barra")
    dec = Decisao(ordem_id=oid, acao=acao, regra_id=regra, motivo=motivo or marco,
                  chave_idempotencia=exe.chave_idempotencia if exe else None, execucao=exe)
    return ordem, dec, pos, marco


def ctx_de(itens, bloqueios=()):
    return ContextoDecisao(decisoes=[d for _, d, _, _ in itens],
                           ordens={o.id: (o, p, m) for o, _, p, m in itens},
                           bloqueios=list(bloqueios))


def quotes(**precos):
    return {t: {"price": p, "source": "brapi", "asOf": int(AS_OF.timestamp())}
            for t, p in precos.items()}


def rodar(monkeypatch, itens, par=None, bloqueios=(), q=None, server_enabled=True, ag=None,
          silenciar=False, c=None, escopo="u1"):
    monkeypatch.setattr(executor_estado, "decidir_escopo",
                        lambda *a, **k: ctx_de(itens, bloqueios))
    c = c or _conn()
    posicoes = [p for _, _, p, _ in itens]
    return executor.ciclo_a1(c, escopo, posicoes, [], par or dict(PAR_EXEC), ag or {}, "operador",
                             q if q is not None else quotes(PETR4=37.4, VALE3=37.4), AGORA,
                             server_enabled=server_enabled, silenciar_cotacao=silenciar)


def res(executada, motivo=None, **kw):
    return executor.ResultadoAplicar(executada=executada, motivo=motivo, **kw)


# ------------------------------------------------------------------ execucao
def test_executar_chama_aplicar_uma_vez(monkeypatch):
    chamadas = []

    def falso(conn, escopo, d, o, par, *, agora):
        chamadas.append(o.id)
        return res(True, pnl=-250.0, qtd=100, preco=37.5, execucao_id=7)
    monkeypatch.setattr(executor, "aplicar", falso)
    r = rodar(monkeypatch, [mk()])
    assert len(chamadas) == 1 and r["executed"] == 1
    ev = r["events"][0]
    assert ev["kind"] == "buy" and ev["tag"] == "stop" and ev["execucaoId"] == 7


def test_sinalizar_nao_chama_aplicar(monkeypatch):
    monkeypatch.setattr(executor, "aplicar", lambda *a, **k: pytest.fail("aplicar chamado"))
    r = rodar(monkeypatch, [mk()], par={**PAR_EXEC, "mode": "sinalizar"})
    assert r["executed"] == 0
    assert [e["text"] for e in r["events"]] == [
        "Sinal do agente: PETR4 com stop atingido (R$ 37,40). "
        "Modo 'apenas sinalizar' — nenhuma operação feita."]
    assert not any(e.get("naoExecutado") for e in r["events"])


@pytest.mark.parametrize("motivo,limite", [("teto_diario", 3), ("teto_operacao", 0.0), ("lastro", None)])
def test_aplicar_barrado_vira_nao_executado(monkeypatch, motivo, limite):
    avisos = []
    orig = agent._avisar_lastro_travado
    monkeypatch.setattr(agent, "_avisar_lastro_travado",
                        lambda *a, **k: (avisos.append(a), orig(*a, **k))[1])
    monkeypatch.setattr(executor, "aplicar", lambda *a, **k: res(False, motivo))
    r = rodar(monkeypatch, [mk()])
    assert r["executed"] == 0
    ne = [e["naoExecutado"] for e in r["events"] if e.get("naoExecutado")]
    assert len(ne) == 1 and ne[0]["motivo"] == motivo and ne[0]["t"] == "PETR4"
    assert (len(avisos) == 1) == (motivo == "lastro")
    if motivo != "lastro":
        assert ne[0]["limite"] == limite


@pytest.mark.parametrize("motivo", ["ja_executada", "obsoleta"])
def test_aplicar_sem_efeito_nao_gera_evento(monkeypatch, motivo):
    monkeypatch.setattr(executor, "aplicar", lambda *a, **k: res(False, motivo))
    r = rodar(monkeypatch, [mk()])
    assert r["events"] == [] and r["executed"] == 0 and r["marcosBarrados"] == []


def test_transacao_alheia_barra_o_ticker(monkeypatch):
    monkeypatch.setattr(executor, "aplicar", lambda *a, **k: res(False, "transacao_alheia"))
    r = rodar(monkeypatch, [mk()])
    assert r["events"] == [] and r["marcosBarrados"] == ["PETR4"]


def test_banco_ocupado_isola_decisoes_e_executa_no_ciclo_seguinte(monkeypatch):
    # Revisao 2: PETR4 volta banco_ocupado, VALE3 executa; no ciclo seguinte PETR4 executa de verdade.
    c = _conn([{"t": "PETR4", "qty": 100, "avg": 40.0, "stop": 37.5, "alvo": 60.0, "posicaoId": "p1"},
               {"t": "VALE3", "qty": 100, "avg": 40.0, "stop": 37.5, "alvo": 60.0, "posicaoId": "p1"}])
    real = executor.aplicar
    estado = {"falhar": True}

    def alvo(conn, escopo, d, o, par, *, agora):
        if o.ticker == "PETR4" and estado["falhar"]:
            return res(False, "banco_ocupado")
        return real(conn, escopo, d, o, par, agora=agora)
    monkeypatch.setattr(executor, "aplicar", alvo)
    itens = [mk("PETR4"), mk("VALE3")]
    r = rodar(monkeypatch, itens, c=c)
    assert r["executed"] == 1 and r["marcosBarrados"] == ["PETR4"]
    assert [e["t"] for e in r["events"]] == ["VALE3"]
    estado["falhar"] = False
    r2 = rodar(monkeypatch, [itens[0]], c=c)
    assert r2["executed"] == 1 and r2["events"][0]["t"] == "PETR4"
    assert [p["t"] for p in db.kv_get(c, "positions", [], user_id="u1")] == []


def test_excecao_numa_decisao_nao_derruba_as_outras(monkeypatch):
    def alvo(conn, escopo, d, o, par, *, agora):
        if o.ticker == "PETR4":
            raise RuntimeError("boom")
        return res(True, pnl=1.0, qtd=100, preco=37.5, execucao_id=2)
    monkeypatch.setattr(executor, "aplicar", alvo)
    r = rodar(monkeypatch, [mk("PETR4"), mk("VALE3")])
    assert r["executed"] == 1 and r["marcosBarrados"] == ["PETR4"]
    assert [e["t"] for e in r["events"]] == ["VALE3"]


# --------------------------------------------------------------- ENFILEIRAR
def enf(regra, motivo, marco="stop", gatilho=37.5):
    return mk(marco=marco, gatilho=gatilho, acao=Acao.ENFILEIRAR, regra=regra, motivo=motivo)


def test_r1_cruzado_aviso_e_nao_executado_so_com_mode_executar(monkeypatch):
    r = rodar(monkeypatch, [enf(R1_FRESCOR, "cotacao_atrasada")], q=quotes(PETR4=37.4))
    assert len(r["events"]) == 1 and r["events"][0]["naoExecutado"]["motivo"] == "cotacao_atrasada"
    assert r["marcosBarrados"] == []  # cotacao_atrasada nao devolve o intervalo
    # sinalizar: so o aviso
    r2 = rodar(monkeypatch, [enf(R1_FRESCOR, "cotacao_atrasada")], q=quotes(PETR4=37.4),
               par={**PAR_EXEC, "mode": "sinalizar"}, c=_conn())
    assert len(r2["events"]) == 1 and "naoExecutado" not in r2["events"][0]


def test_r1_sem_cruzar_nada(monkeypatch):
    r = rodar(monkeypatch, [enf(R1_FRESCOR, "cotacao_atrasada")], q=quotes(PETR4=40.0))
    assert r["events"] == [] and r["marcosBarrados"] == []


def test_r1_outro_motivo_barra_o_ticker(monkeypatch):
    r = rodar(monkeypatch, [enf(R1_FRESCOR, "fora_do_pregao_corrente")], q=quotes(PETR4=37.4))
    assert r["marcosBarrados"] == ["PETR4"] and len(r["events"]) == 1


def test_r2_cruzado_sem_abertura(monkeypatch):
    r = rodar(monkeypatch, [enf(R2_GAP, "sem_abertura")], q=quotes(PETR4=37.4))
    assert r["marcosBarrados"] == ["PETR4"]
    assert r["events"][0]["naoExecutado"]["motivo"] == "sem_abertura_confiavel"
    r2 = rodar(monkeypatch, [enf(R2_GAP, "sem_abertura")], q=quotes(PETR4=40.0), c=_conn())
    assert r2["events"] == [] and r2["marcosBarrados"] == []


def test_silenciar_cotacao_tick_h01(monkeypatch):
    for regra, motivo in ((R1_FRESCOR, "fora_do_pregao_corrente"), (R2_GAP, "sem_abertura")):
        r = rodar(monkeypatch, [enf(regra, motivo)], q=quotes(PETR4=37.4), silenciar=True, c=_conn())
        assert r["events"] == [] and r["marcosBarrados"] == [] and r["executed"] == 0


# ------------------------------------------------------------------ bloqueios
def bloq(motivo, t="PETR4", marco="stop", preco=37.5):
    return {"t": t, "marco": marco, "motivo": motivo, "preco_gatilho": preco}


def test_lado_errado_avisa_uma_vez_por_dia_com_nao_executado(monkeypatch):
    c = _conn()
    evs = []
    for _ in range(3):
        evs += rodar(monkeypatch, [], bloqueios=[bloq("lado_errado_ao_salvar")], c=c)["events"]
    assert len(evs) == 1 and evs[0]["naoExecutado"]["motivo"] == "lado_errado_ao_salvar"
    r = rodar(monkeypatch, [], bloqueios=[bloq("lado_errado_ao_salvar")],
              par={**PAR_EXEC, "mode": "sinalizar"}, c=_conn())
    assert len(r["events"]) == 1 and "naoExecutado" not in r["events"][0]


def test_pendente_so_aviso_e_dado_corrompido_warn(monkeypatch):
    r = rodar(monkeypatch, [], bloqueios=[bloq("nao_validado_aguardando")])
    assert len(r["events"]) == 1 and "naoExecutado" not in r["events"][0]
    r = rodar(monkeypatch, [], bloqueios=[bloq("dado_corrompido")], c=_conn())
    assert len(r["events"]) == 1 and r["events"][0]["kind"] == "warn"


def test_d11_server_enabled_false_mode_executar_sai_nao_executado(monkeypatch):
    monkeypatch.setattr(executor, "aplicar", lambda *a, **k: res(False, "teto_diario"))
    r = rodar(monkeypatch, [mk()], server_enabled=False)
    assert r["events"][0]["naoExecutado"]["motivo"] == "teto_diario"
    r = rodar(monkeypatch, [], bloqueios=[bloq("lado_errado_ao_salvar")], server_enabled=False,
              par={**PAR_EXEC, "mode": "sinalizar"}, c=_conn())
    assert "naoExecutado" not in r["events"][0]


def test_d09_lastro_bloqueado_cruzado_vira_aviso_e_nao_executado(monkeypatch):
    pos = {"qtyTravada": 100}
    item = mk(acao=Acao.NADA, motivo="x", pos_extra=pos)
    r = rodar(monkeypatch, [], bloqueios=[bloq("lastro")], q=quotes(PETR4=37.4))
    assert len(r["events"]) == 1 and r["events"][0]["naoExecutado"]["motivo"] == "lastro"
    r = rodar(monkeypatch, [], bloqueios=[bloq("lastro")], q=quotes(PETR4=40.0), c=_conn())
    assert r["events"] == []
    assert item  # builder aceita pos_extra


# ------------------------------------------------------------- politica_a1
def test_politica_contador_simulado_e_mode():
    a, da, pa, _ = mk("PETR4")
    b, db_, pb, _ = mk("VALE3")
    ordens = {a.id: (a, pa, "stop"), b.id: (b, pb, "stop")}
    par = {**PAR_EXEC, "maxOpsDia": 1}
    out = executor.politica_a1([da, db_], ordens, par, {}, [pa, pb], AGORA)
    assert out == {a.id: None, b.id: "teto_diario"}
    ag = {"opsToday": 1, "opsDate": "2026-12-14"}
    assert executor.politica_a1([da], ordens, par, ag, [pa], AGORA) == {a.id: "teto_diario"}
    ag_velho = {"opsToday": 5, "opsDate": "2026-12-13"}
    assert executor.politica_a1([da], ordens, par, ag_velho, [pa], AGORA) == {a.id: None}
    assert executor.politica_a1([da], ordens, {**par, "mode": "sinalizar"}, {}, [pa], AGORA) == {
        a.id: "sinalizar"}
    assert executor.politica_a1([da], ordens, {**par, "maxValorOp": 100.0}, {}, [pa], AGORA) == {
        a.id: "teto_operacao"}
    ordem_t, dec_t, pos_t, _ = mk(pos_extra={"qtyTravada": 100})
    assert executor.politica_a1([dec_t], {ordem_t.id: (ordem_t, pos_t, "stop")}, PAR_EXEC, {},
                                [pos_t], AGORA) == {ordem_t.id: "lastro"}
    assert executor.politica_a1([enf(R1_FRESCOR, "x")[1]], ordens, PAR_EXEC, {}, [], AGORA) == {}


def test_ciclo_a1_usa_a_mesma_politica(monkeypatch):
    visto = []
    orig = executor.politica_a1
    monkeypatch.setattr(executor, "politica_a1", lambda *a: (visto.append(1), orig(*a))[1])
    monkeypatch.setattr(executor, "aplicar", lambda *a, **k: res(False, "obsoleta"))
    rodar(monkeypatch, [mk()])
    assert visto


# --------------------------------------------------------------------- sombra
def _posicao_real(**kw):
    base = {"t": "PETR4", "qty": 100, "avg": 40.0, "stop": 38.0, "alvo": 50.0, "posicaoId": "p1",
            "stopCriadaEm": "2026-12-10T18:00:00-03:00", "alvoCriadaEm": "2026-12-10T18:00:00-03:00"}
    base.update(kw)
    return base


def _q_real(preco, quando=AS_OF, **kw):
    base = {"price": preco, "source": "brapi", "asOf": int(quando.timestamp()),
            "open": preco, "low": preco, "high": preco}
    base.update(kw)
    return base


def _linhas_sombra(c):
    cur = c.execute("SELECT * FROM execucoes_sombra")
    cols = [x[0] for x in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _rotulos(linha):
    r = linha["rotulos"]
    return json.loads(r) if isinstance(r, str) else r


def test_sombra_conta_estudo_stop_rompido_nunca_nao_explicada():
    c = _conn()
    par = {**PAR_EXEC, "mode": "sinalizar"}
    executor.sombra(c, "u1", [_posicao_real()], [], par, {}, {"PETR4": _q_real(37.5)}, AGORA,
                    {("PETR4", "stop"): {"executou": False, "preco": None, "motivo": "sinalizar"}})
    linhas = _linhas_sombra(c)
    assert len(linhas) == 1 and linhas[0]["divergente"] == 0
    assert all("nao_explicada" not in _rotulos(x) for x in linhas)


def test_sombra_registra_so_em_execucoes_sombra():
    c = _conn([_posicao_real()])
    antes = {k: db.kv_get(c, k, None, user_id="u1") for k in ("positions", "cash", "history", "agent")}
    executor.sombra(c, "u1", [_posicao_real()], [], dict(PAR_EXEC), {}, {"PETR4": _q_real(37.5)},
                    AGORA, {("PETR4", "stop"): {"executou": True, "preco": 37.5, "motivo": "stop"}})
    depois = {k: db.kv_get(c, k, None, user_id="u1") for k in antes}
    assert depois == antes
    assert c.execute("SELECT COUNT(*) FROM execucoes").fetchone()[0] == 0
    assert len(_linhas_sombra(c)) == 1


def test_sombra_chama_decidir_com_chaves_vazias_e_sem_persistir(monkeypatch):
    visto = {}

    def esp(*a, **k):
        visto.update(k)
        return ContextoDecisao()
    monkeypatch.setattr(executor_estado, "decidir_escopo", esp)
    executor.sombra(_conn(), "u1", [], [], dict(PAR_EXEC), {}, {}, AGORA, {}, tick_em=AGORA,
                    tickers_observados=["X"])
    assert visto["chaves"] == frozenset() and visto["persistir_marcas"] is False
    assert visto["tick_em"] == AGORA and visto["tickers_observados"] == ["X"]


def test_sombra_nao_propaga_quando_decidir_levanta(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(executor_estado, "decidir_escopo", boom)
    executor.sombra(_conn(), "u1", [], [], dict(PAR_EXEC), {}, {}, AGORA, {})


def test_ciclo_a1_repassa_tick_e_observados(monkeypatch):
    visto = {}

    def esp(*a, **k):
        visto.update(k)
        return ContextoDecisao()
    monkeypatch.setattr(executor_estado, "decidir_escopo", esp)
    executor.ciclo_a1(_conn(), "u1", [], [], dict(PAR_EXEC), {}, "operador", {}, AGORA,
                      server_enabled=True, tick_em=AGORA, tickers_observados=["A", "B"])
    assert visto["tick_em"] == AGORA and visto["tickers_observados"] == ["A", "B"]


def test_ciclo_a1_nao_chama_comparar(monkeypatch):
    monkeypatch.setattr(motor_sombra, "comparar", lambda *a, **k: pytest.fail("comparar em on"))
    rodar(monkeypatch, [])


# ---- Simplificacao da sombra: marcas = snapshot de ANTES da guarda ----------
def _espiao_comparar(monkeypatch):
    visto = {}
    orig = motor_sombra.comparar

    def esp(*a, **k):
        visto.update(k)
        return orig(*a, **k)
    monkeypatch.setattr(motor_sombra, "comparar", esp)
    return visto


def _sombra_com(monkeypatch, posicoes):
    visto = _espiao_comparar(monkeypatch)
    executor.sombra(_conn(), "u1", posicoes, [], dict(PAR_EXEC), {}, {}, AGORA, {})
    return visto


def test_marcas_do_snapshot_casos(monkeypatch):
    p = {"t": "RENT3", "qty": 1, "avg": 1.0}
    assert _sombra_com(monkeypatch, [{**p, "marcoNaoValidado": {"stop": {"estado": "pendente"}}}]
                       )["marcas"] == {("RENT3", "stop")}
    assert _sombra_com(monkeypatch, [{**p, "marcoNaoValidado": {"stop": {}, "alvo": {}}}]
                       )["marcas"] == {("RENT3", "stop"), ("RENT3", "alvo")}
    assert _sombra_com(monkeypatch, [{**p, "marcoNaoValidado": {"stop": "x"}}]
                       )["marcas"] == {("RENT3", "stop")}
    assert _sombra_com(monkeypatch, [{**p, "marcoNaoValidado": "x"}]
                       )["marcas"] == {("RENT3", "stop"), ("RENT3", "alvo")}
    assert _sombra_com(monkeypatch, [p])["marcas"] == frozenset()
    assert _sombra_com(monkeypatch, ["lixo", {"qty": 1, "marcoNaoValidado": {"stop": {}}}]
                       )["marcas"] == frozenset()


def test_builder_levantando_passa_marcas_none(monkeypatch):
    def boom(_):
        raise RuntimeError("x")
    monkeypatch.setattr(executor, "_marcas_do_snapshot", boom)
    visto = _espiao_comparar(monkeypatch)
    executor.sombra(_conn(), "u1", [], [], dict(PAR_EXEC), {}, {}, AGORA, {})
    assert visto["marcas"] is None


# ---------------------------------------------------------------- sombra_somente
def test_sombra_somente_so_cache_e_nao_toca_carteira(monkeypatch):
    c = _conn([_posicao_real(t="PETR4"), _posicao_real(t="VALE3")])
    db.kv_set(c, "agent", {"serverEnabled": False, "mode": "executar", "autonomous": True},
              user_id="u1")
    store.set_config(c, {"operadorTermo": {"aceitoEm": "2026-01-01", "versao": "1"},
                         "appMode": "operador"}, user_id="u1")
    monkeypatch.setattr(candle_provider, "peek_quote",
                        lambda t: _q_real(37.5) if t == "PETR4" else None)
    visto = {}

    def esp(*a, **k):
        visto["quotes"] = a[5]
        visto["observados"] = k["tickers_observados"]
        visto["tick_em"] = k["tick_em"]
        return ContextoDecisao()
    monkeypatch.setattr(executor_estado, "decidir_escopo", esp)
    antes = {k: db.kv_get(c, k, None, user_id="u1") for k in ("positions", "cash", "history")}
    executor.sombra_somente(c, "u1", AGORA, tick_em=AGORA)
    assert list(visto["quotes"]) == ["PETR4"]
    assert visto["observados"] == ["PETR4", "VALE3"] and visto["tick_em"] == AGORA
    assert {k: db.kv_get(c, k, None, user_id="u1") for k in antes} == antes


def test_sombra_somente_nao_usa_getters_nem_rede():
    src = pathlib.Path(executor.__file__).read_text(encoding="utf-8")
    fn = next(n for n in ast.parse(src).body
              if isinstance(n, ast.FunctionDef) and n.name == "sombra_somente")
    nomes = {x.id for x in ast.walk(fn) if isinstance(x, ast.Name)} | \
            {x.attr for x in ast.walk(fn) if isinstance(x, ast.Attribute)}
    assert not ({"quotes_getter", "snapshot_getter", "get_quotes_exclusive"} & nomes)
    assert not any(isinstance(n, (ast.Await, ast.AsyncFunctionDef)) for n in ast.walk(fn))


def test_medir_abertura_uma_vez_com_vesperas(monkeypatch):
    vistos = []
    monkeypatch.setattr(motor_sombra, "medir_abertura",
                        # 2026-12-21: medir_abertura ganhou `intraday` (só medição, D-08);
                        # o guardião continua provando vesperas/uma-vez, aceitando o kwarg.
                        lambda q, agora, cal, vesperas=None, intraday=None: vistos.append(vesperas))
    monkeypatch.setattr(executor_estado, "vela_do_pregao_anterior",
                        lambda t, dia: {"open": 36.0} if t == "PETR4" else None)
    rodar(monkeypatch, [], q=quotes(PETR4=37.4, VALE3=37.4))
    assert vistos == [{"PETR4": 36.0}]
    executor.sombra(_conn(), "u1", [], [], dict(PAR_EXEC), {}, quotes(PETR4=37.4), AGORA, {})
    assert len(vistos) == 2


def test_so_funcoes_sincronas_novas():
    src = pathlib.Path(executor.__file__).read_text(encoding="utf-8")
    assert "registrar_tick(" not in src and "push_titulo" not in src
    nomes = {n.name for n in ast.parse(src).body if isinstance(n, ast.AsyncFunctionDef)}
    assert nomes == set()


# ===========================================================================
# Task 3: ciclo real (run_cycle_for) em on
# ===========================================================================
import asyncio                                         # noqa: E402
from datetime import timedelta                        # noqa: E402

from app import frescor, yahoo                         # noqa: E402
from app.calendario_pregao import CalendarioPregao     # noqa: E402

from .relogio_pregao import fixar_instante             # noqa: E402

T13 = datetime(2026, 12, 14, 13, 0, 30, tzinfo=BRT)   # segunda, contínuo
CAL = CalendarioPregao()


@pytest.fixture(autouse=True)
def _estado_tick_limpo():
    executor_estado.reiniciar_estado_tick()
    yield
    executor_estado.reiniciar_estado_tick()


def conn_real(positions, ag=None, app_mode="operador", option_positions=None):
    d = tempfile.mkdtemp(prefix="b3_ciclo_real_")
    c = db.connect(os.path.join(d, "b3.db"))
    store.ensure_defaults(c)
    store.ensure_defaults(c, user_id="u1")
    store.set_config(c, {"operadorTermo": {"aceitoEm": "2026-01-01", "versao": "1"},
                         "appMode": app_mode}, user_id="u1")
    db.kv_set(c, "positions", positions, user_id="u1")
    db.kv_set(c, "cash", 100000.0, user_id="u1")
    db.kv_set(c, "history", [], user_id="u1")
    db.kv_set(c, "agent", {"serverEnabled": True, "autonomous": True, "mode": "executar",
                           "maxOpsDia": 5, **(ag or {})}, user_id="u1")
    db.kv_set(c, "agentLog", [], user_id="u1")
    if option_positions is not None:
        db.kv_set(c, "optionPositions", option_positions, user_id="u1")
    return c


def pos_real(t="PETR4", stop=38.0, alvo=50.0, qty=100, avg=40.0, **kw):
    base = {"t": t, "qty": qty, "avg": avg, "stop": stop, "alvo": alvo, "posicaoId": "p1",
            "stopCriadaEm": "2026-12-10T18:00:00-03:00", "alvoCriadaEm": "2026-12-10T18:00:00-03:00"}
    base.update(kw)
    return base


def getter_real(instante, **specs):
    """specs: t=(price, open, low, high[, as_of_dt]) -> cotacao do getter com frescor real."""
    async def g(tickers):
        out = {}
        for t in tickers:
            if t not in specs:
                continue
            s = specs[t]
            preco, aberto, minima, maxima = s[:4]
            as_of = s[4] if len(s) > 4 else instante - timedelta(seconds=30)
            ep = int(as_of.timestamp())
            out[t] = {"t": t, "price": preco, "source": "brapi", "asOf": ep, "open": aberto,
                      "low": minima, "high": maxima,
                      "frescor": frescor.avaliar(ep, instante)}
        return out
    return g


def ciclo(monkeypatch, c, env, instante, getter, *, tick=True, escopo="u1", **kw):
    if env is None:
        monkeypatch.delenv("B3_MOTOR_EXECUTOR", raising=False)
    else:
        monkeypatch.setenv("B3_MOTOR_EXECUTOR", env)
    fixar_instante(monkeypatch, instante)
    agent.LAST_USER_RUN.clear()
    monkeypatch.setattr(agent, "kill_switch_on", lambda: False)

    async def _sem_rede(*a, **k):
        raise RuntimeError("sem rede no teste")
    monkeypatch.setattr(yahoo, "_yfetch", _sem_rede)
    db.kv_set(c, "motorUltimoTick", {"ts": (instante - timedelta(minutes=3)).timestamp()},
              user_id=None)
    tick_em = executor_estado.registrar_tick(instante, CAL) if tick else None
    return asyncio.run(agent.run_cycle_for(c, escopo, getter, tick_em=tick_em, **kw))


def kv(c, chave, padrao=None):
    return db.kv_get(c, chave, padrao, user_id="u1")


def n_execucoes(c):
    return c.execute("SELECT COUNT(*) FROM execucoes").fetchone()[0]


def proibir_venda_legada(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("store.sell chamada fora de executor.aplicar")
    monkeypatch.setattr(store, "sell", boom)


COT_STOP = (37.5, 38.1, 37.5, 38.2)   # price, open, low, high: stop 38 rompido, faixa coerente


def test_on_stop_rompido_vende_so_pelo_executor(monkeypatch):
    c = conn_real([pos_real()])
    proibir_venda_legada(monkeypatch)
    r = ciclo(monkeypatch, c, "on", T13, getter_real(T13, PETR4=COT_STOP))
    assert r["executed"] == 1
    assert n_execucoes(c) == 1
    row = c.execute("SELECT modo, fonte, idade_cotacao_s FROM execucoes").fetchone()
    assert row[0] == "on" and row[1] == "brapi" and row[2] is not None
    h = kv(c, "history")[0]
    assert h.get("regra_id") and h.get("execucao_id")
    assert kv(c, "positions") == [] and kv(c, "cash") == 100000.0 + 100 * 37.5
    buy = [e for e in r["events"] if e.get("kind") == "buy"]
    assert len(buy) == 1 and buy[0]["tag"] == "stop"


def test_on_segundo_ciclo_no_mesmo_instante_nao_duplica(monkeypatch):
    c = conn_real([pos_real(), pos_real(t="VALE3")])
    proibir_venda_legada(monkeypatch)
    g = getter_real(T13, PETR4=COT_STOP, VALE3=(40.0, 40.0, 39.9, 40.1))
    assert ciclo(monkeypatch, c, "on", T13, g)["executed"] == 1
    assert ciclo(monkeypatch, c, "on", T13, g)["executed"] == 0
    assert n_execucoes(c) == 1


def test_on_conta_sem_server_enabled_executa_h01_e_avisa_barrado(monkeypatch):
    c = conn_real([pos_real()], ag={"serverEnabled": False})
    proibir_venda_legada(monkeypatch)
    assert ciclo(monkeypatch, c, "on", T13, getter_real(T13, PETR4=COT_STOP))["executed"] == 1
    # D-11: barrado por teto diario, sem serverEnabled, mode executar -> naoExecutado sai
    c2 = conn_real([pos_real()], ag={"serverEnabled": False, "maxOpsDia": 1,
                                     "opsToday": 1, "opsDate": "2026-12-14"})
    r = ciclo(monkeypatch, c2, "on", T13, getter_real(T13, PETR4=COT_STOP))
    ne = [e["naoExecutado"] for e in r["events"] if e.get("naoExecutado")]
    assert r["executed"] == 0 and len(ne) == 1 and ne[0]["motivo"] == "teto_diario"


def test_on_estudo_nunca_recebe_nao_executado(monkeypatch):
    c = conn_real([pos_real()], app_mode="educacional", ag={"maxOpsDia": 1, "opsToday": 1,
                                                          "opsDate": "2026-12-14"})
    r = ciclo(monkeypatch, c, "on", T13, getter_real(T13, PETR4=COT_STOP))
    assert r["executed"] == 0 and not [e for e in r["events"] if e.get("naoExecutado")]
    assert any("Sinal do agente" in e["text"] for e in r["events"])
    assert n_execucoes(c) == 0


def test_on_call_vendida_nao_vende_e_avisa_lastro(monkeypatch):
    c = conn_real([pos_real(qtyTravada=100)])
    proibir_venda_legada(monkeypatch)
    r = ciclo(monkeypatch, c, "on", T13, getter_real(T13, PETR4=COT_STOP))
    assert r["executed"] == 0 and n_execucoes(c) == 0
    ne = [e["naoExecutado"] for e in r["events"] if e.get("naoExecutado")]
    assert len(ne) == 1 and ne[0]["motivo"] == "lastro"
    assert any("lastro" in e["text"] for e in r["events"])


def test_on_alvo_dinamico_estende_e_nao_vende(monkeypatch):
    c = conn_real([pos_real(stop=30.0, alvo=45.0, avg=40.0)], ag={"alvoDinamico": True})
    proibir_venda_legada(monkeypatch)
    monkeypatch.setattr(agent, "avaliar_alvo_dinamico", lambda price, pos, ctx=None: (52.0, "estendido"))
    r = ciclo(monkeypatch, c, "on", T13, getter_real(T13, PETR4=(46.0, 45.0, 44.9, 46.1)))
    assert r["executed"] == 0 and n_execucoes(c) == 0
    p = kv(c, "positions")[0]
    assert p["alvo"] == 52.0 and p["qty"] == 100


def test_on_trailing_sobe_stop_antes_das_ordens(monkeypatch):
    c = conn_real([pos_real(t="DDDD3", stop=9.0, alvo=None, avg=10.0)],
                  ag={"rules": {"trailing": True}, "trailingPct": 5})
    carimbo0 = kv(c, "positions")[0]["stopCriadaEm"]
    visto = {}
    orig = executor_estado.decidir_escopo

    def esp(conn, escopo, posicoes, *a, **k):
        visto["pos"] = [dict(p) for p in posicoes]
        return orig(conn, escopo, posicoes, *a, **k)
    monkeypatch.setattr(executor_estado, "decidir_escopo", esp)
    proibir_venda_legada(monkeypatch)
    ciclo(monkeypatch, c, "on", T13, getter_real(T13, DDDD3=(12.0, 11.9, 11.8, 12.1)))
    assert visto["pos"][0]["stop"] == 11.4
    assert visto["pos"][0]["stopCriadaEm"] != carimbo0
    assert kv(c, "positions")[0]["stop"] == 11.4


def _espioes_a2_a5(monkeypatch):
    n = {"opcoes": 0, "entradas": 0}

    async def f_op(conn, scope, ag, par, oqg, executed, events, **k):
        n["opcoes"] += 1
        return executed

    async def f_en(conn, scope, ag, par, app_mode, positions, executed, events):
        n["entradas"] += 1
        return executed
    monkeypatch.setattr(agent, "_avaliar_opcoes", f_op)
    monkeypatch.setattr(agent, "_avaliar_entradas", f_en)
    return n


def test_on_somente_protecao_pula_a2_a5_e_com_false_chama(monkeypatch):
    n = _espioes_a2_a5(monkeypatch)
    c = conn_real([pos_real()], ag={"entradaAuto": True})
    g = getter_real(T13, PETR4=(40.0, 40.0, 39.9, 40.1))
    ciclo(monkeypatch, c, "on", T13, g, somente_protecao=True)
    assert n == {"opcoes": 0, "entradas": 0}
    ciclo(monkeypatch, c, "on", T13, g)
    assert n == {"opcoes": 1, "entradas": 1}


def test_on_somente_protecao_cache_velho_cruzado_fica_em_silencio(monkeypatch):
    ontem = T13 - timedelta(days=1)
    velha = (37.5, 38.1, 37.5, 38.2, ontem)
    c = conn_real([pos_real(), pos_real(t="DDDD3", stop=9.0, alvo=None, avg=10.0),
                   pos_real(t="XXXX3", stop=30.0, alvo=45.0, avg=40.0)],
                  ag={"rules": {"trailing": True}, "trailingPct": 5, "alvoDinamico": True})
    antes = kv(c, "positions")
    ev0, log0 = kv(c, "agent"), kv(c, "agentLog")
    proibir_venda_legada(monkeypatch)
    monkeypatch.setattr(agent, "avaliar_alvo_dinamico",
                        lambda *a, **k: pytest.fail("alvo dinamico no tick H-01"))
    r = ciclo(monkeypatch, c, "on", T13,
              getter_real(T13, PETR4=velha, DDDD3=(12.0, 11.9, 11.8, 12.1, ontem),
                          XXXX3=(46.0, 45.0, 44.9, 46.1, ontem)), somente_protecao=True)
    assert r["events"] == [] and r["executed"] == 0 and r["marcosBarrados"] == []
    assert kv(c, "positions") == antes and n_execucoes(c) == 0
    assert kv(c, "agentLog") == log0 and kv(c, "agent") == ev0


def test_on_somente_protecao_alvo_dinamico_atingido_nao_vende(monkeypatch):
    c = conn_real([pos_real(stop=30.0, alvo=45.0, avg=40.0)], ag={"alvoDinamico": True})
    proibir_venda_legada(monkeypatch)
    r = ciclo(monkeypatch, c, "on", T13, getter_real(T13, PETR4=(46.0, 45.0, 44.9, 46.1)),
              somente_protecao=True)
    assert r["executed"] == 0 and n_execucoes(c) == 0
    assert kv(c, "positions")[0]["alvo"] == 45.0


def test_resumo_silencioso_so_no_tick_h01(monkeypatch):
    # Revisao 2: quotes vazio, nada executado, somente_protecao -> kv intacto e obslog info
    c = conn_real([pos_real()])
    obslog.reset()
    r = ciclo(monkeypatch, c, "on", T13, getter_real(T13), somente_protecao=True)
    assert r["events"] == [] and kv(c, "agentLog") == [] and kv(c, "agent").get("events") is None
    logs = [e for e in obslog.recent(100, cat="agent") if e["msg"].startswith("sem cotação")]
    assert logs and all(e["level"] == "info" for e in logs)
    # somente_protecao=False: o resumo SEM cotacao e gravado como hoje (warn)
    obslog.reset()
    r = ciclo(monkeypatch, c, "on", T13, getter_real(T13))
    assert any("SEM cotação" in e["text"] for e in r["events"])
    assert any("SEM cotação" in str(e) for e in kv(c, "agentLog"))
    logs = [e for e in obslog.recent(100, cat="agent") if e["msg"].startswith("sem cotação")]
    assert logs and all(e["level"] == "warn" for e in logs)


def test_on_decidir_levantando_nao_derruba_a2_a5_nem_vende(monkeypatch):
    n = _espioes_a2_a5(monkeypatch)
    c = conn_real([pos_real()])
    proibir_venda_legada(monkeypatch)

    def boom(*a, **k):
        raise RuntimeError("motor quebrado")
    monkeypatch.setattr(executor_estado, "decidir_escopo", boom)
    obslog.reset()
    r = ciclo(monkeypatch, c, "on", T13, getter_real(T13, PETR4=COT_STOP))
    assert r["executed"] == 0 and n == {"opcoes": 1, "entradas": 1}
    assert [e for e in obslog.recent(50) if e["msg"] == "motor ciclo_a1 falhou"
            and e["level"] == "error"]
    assert n_execucoes(c) == 0 and kv(c, "positions")[0]["qty"] == 100
    assert executor._FALHAS_INTERNAS.get("u1") == 1


def test_observacao_sem_cotacao_mantem_gap(monkeypatch):
    # leitura (A): ticker sem cotacao no tick 10:05:30 e observado; a 1a cotacao valida em
    # 10:12:30 e o tick de nascimento (sem piso) -> gap da abertura executa a 27,60.
    c = conn_real([pos_real(t="RENT3", stop=28.0, alvo=40.0, qty=500, avg=30.0)])
    candle_cache.reset()
    proibir_venda_legada(monkeypatch)
    t1 = datetime(2026, 12, 11, 10, 5, 30, tzinfo=BRT)
    t2 = datetime(2026, 12, 11, 10, 12, 30, tzinfo=BRT)
    r1 = ciclo(monkeypatch, c, "on", t1, getter_real(t1))
    assert r1["executed"] == 0
    r2 = ciclo(monkeypatch, c, "on", t2, getter_real(
        t2, RENT3=(27.89, 27.60, 27.50, 28.20, datetime(2026, 12, 11, 10, 12, 0, tzinfo=BRT))))
    assert r2["executed"] == 1
    row = c.execute("SELECT regra_id, preco_execucao, hora_gatilho FROM execucoes").fetchone()
    assert row[0] == "R2-GAP-ABERTURA" and row[1] == 27.60 and "10:00" in row[2]


def test_observacao_contraste_tick_so_registrado_vira_piso_do_primeiro_tick(monkeypatch):
    c = conn_real([pos_real(t="RENT3", stop=28.0, alvo=40.0, qty=500, avg=30.0)])
    candle_cache.reset()
    proibir_venda_legada(monkeypatch)
    t1 = datetime(2026, 12, 11, 10, 5, 30, tzinfo=BRT)
    t2 = datetime(2026, 12, 11, 10, 12, 30, tzinfo=BRT)
    executor_estado.registrar_tick(t1, CAL)           # tick sem ciclo de u1
    r2 = ciclo(monkeypatch, c, "on", t2, getter_real(
        t2, RENT3=(27.89, 27.60, 27.50, 28.20, datetime(2026, 12, 11, 10, 12, 0, tzinfo=BRT))))
    assert r2["executed"] == 1
    row = c.execute("SELECT regra_id, preco_execucao, motivo_hora_gatilho FROM execucoes").fetchone()
    assert row[0] == "R3-PREGAO-CONTINUO" and row[1] == 27.89


# ---------------------------------------------------------------------------
# WR-01 (53-REVIEW): falha total de ciclo_a1 em `on` não pode ser muda
# ---------------------------------------------------------------------------
def test_on_ciclo_a1_levanta_avisa_apos_limite_e_nunca_vende_pelo_legado(monkeypatch):
    c = conn_real([pos_real()])
    proibir_venda_legada(monkeypatch)

    def boom(*a, **k):
        raise RuntimeError("banco corrompido no kv_get")
    monkeypatch.setattr(executor_estado, "decidir_escopo", boom)
    g = getter_real(T13, PETR4=COT_STOP)
    for _ in range(executor._LIMITE_FALHAS):
        r = ciclo(monkeypatch, c, "on", T13, g)
        assert r["executed"] == 0
        assert not [e for e in r["events"] if e.get("naoExecutado")]
    r = ciclo(monkeypatch, c, "on", T13, g)       # 4ª falha seguida: passou do limite
    ne = [e["naoExecutado"] for e in r["events"] if e.get("naoExecutado")]
    assert r["executed"] == 0 and n_execucoes(c) == 0
    assert {x["motivo"] for x in ne} == {"falha_interna"} and {x["t"] for x in ne} == {"PETR4"}
    assert kv(c, "positions")[0]["t"] == "PETR4"   # nada vendido (A1 legado segue desligado)


def test_falha_total_ciclo_sinalizar_avisa_sem_nao_executado():
    c = _conn()
    pos = [{"t": "PETR4", "qty": 100, "avg": 40.0, "stop": 37.5, "alvo": 60.0}]
    par = {**PAR_EXEC, "mode": "sinalizar"}
    for _ in range(executor._LIMITE_FALHAS):
        assert executor.falha_total_ciclo(c, "u1", pos, par, {}) == []
    evs = executor.falha_total_ciclo(c, "u1", pos, par, {})
    assert evs and all("naoExecutado" not in e for e in evs)


def test_medir_abertura_passa_intraday_sem_rede(monkeypatch):
    """2026-12-21: o executor lê a 1ª barra de 15 min do cache e a entrega só como
    medição; barra sem open válido não entra."""
    vistos = []
    monkeypatch.setattr(motor_sombra, "medir_abertura",
                        lambda q, agora, cal, vesperas=None, intraday=None: vistos.append(intraday))
    monkeypatch.setattr(executor_estado, "vela_do_pregao_anterior", lambda t, dia: None)
    monkeypatch.setattr(executor_estado, "primeira_barra_intraday_do_dia",
                        lambda t, dia: {"open": 37.2, "date": "x"} if t == "PETR4" else {"open": None, "date": "y"})
    executor._medir_abertura(quotes(PETR4=37.4, VALE3=60.0), AGORA)
    assert vistos == [{"PETR4": {"open": 37.2, "date": "x"}}]
