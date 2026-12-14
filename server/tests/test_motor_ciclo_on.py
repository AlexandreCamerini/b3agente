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
                        lambda q, agora, cal, vesperas=None: vistos.append(vesperas))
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
