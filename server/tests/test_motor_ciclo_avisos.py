"""Fase 53-09, Task 1 (revisao 4): W-c (dedupe do 'Sinal do agente' em conta H-01)
e W-f (falha interna repetida: transacao_alheia/banco_ocupado por mais de 3 ticks)."""
from datetime import timedelta

import pytest

from app import candle_cache, executor, executor_estado, obslog, skill_ref
from app.executor_estado import ContextoDecisao

from .relogio_pregao import injetar_data
from .test_motor_ciclo_on import (AGORA, PAR_EXEC, _conn, ctx_de, mk, quotes, res)


@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    candle_cache.reset()
    executor._FALHAS_INTERNAS.clear()
    injetar_data(monkeypatch, AGORA)
    yield
    candle_cache.reset()
    executor._FALHAS_INTERNAS.clear()


def _ciclo(monkeypatch, c, itens, par=None, server_enabled=True, escopo="u1", agora=AGORA):
    monkeypatch.setattr(executor_estado, "decidir_escopo", lambda *a, **k: ctx_de(itens))
    injetar_data(monkeypatch, agora)
    return executor.ciclo_a1(c, escopo, [p for _, _, p, _ in itens], [], par or dict(PAR_EXEC), {},
                             "operador", quotes(PETR4=37.4, VALE3=37.4), agora,
                             server_enabled=server_enabled)


# ------------------------------------------------------------------- W-c
def test_sinal_h01_dedupe_por_ticker_marco_e_dia(monkeypatch):
    monkeypatch.setattr(executor, "aplicar", lambda *a, **k: pytest.fail("aplicar chamado"))
    par = {**PAR_EXEC, "mode": "sinalizar"}
    c = _conn()
    evs = []
    for _ in range(3):
        evs += _ciclo(monkeypatch, c, [mk()], par, server_enabled=False)["events"]
    assert len(evs) == 1 and evs[0]["text"].startswith("Sinal do agente: PETR4 com stop atingido")
    # dia BRT seguinte: sai de novo 1x
    amanha = AGORA + timedelta(days=1)
    assert len(_ciclo(monkeypatch, c, [mk()], par, server_enabled=False, agora=amanha)["events"]) == 1
    assert len(_ciclo(monkeypatch, c, [mk()], par, server_enabled=False, agora=amanha)["events"]) == 0
    # marcos diferentes: chaves diferentes
    c2 = _conn()
    evs = _ciclo(monkeypatch, c2, [mk(marco="stop"), mk(t="PETR4", marco="alvo", gatilho=37.0)],
                 par, server_enabled=False)["events"]
    assert len(evs) == 2


def test_sinal_com_server_enabled_sai_por_ciclo(monkeypatch):
    par = {**PAR_EXEC, "mode": "sinalizar"}
    c = _conn()
    total = sum(len(_ciclo(monkeypatch, c, [mk()], par, server_enabled=True)["events"])
                for _ in range(3))
    assert total == 3


# ------------------------------------------------------------------- W-f
def _falha(monkeypatch, motivo="banco_ocupado"):
    monkeypatch.setattr(executor, "aplicar", lambda *a, **k: res(False, motivo))


@pytest.mark.parametrize("motivo", ["banco_ocupado", "transacao_alheia"])
def test_falha_interna_so_depois_de_tres_ticks(monkeypatch, motivo):
    _falha(monkeypatch, motivo)
    c = _conn()
    niveis = []
    orig = obslog.log
    monkeypatch.setattr(obslog, "log", lambda canal, msg, **k: (
        niveis.append((msg, k.get("level"), k.get("ticks"))), orig(canal, msg, **k))[1])
    for i in range(1, 4):
        r = _ciclo(monkeypatch, c, [mk()])
        assert r["events"] == [] and r["marcosBarrados"] == ["PETR4"], i
    assert not any(m == "motor falha interna repetida" for m, _, _ in niveis)
    r4 = _ciclo(monkeypatch, c, [mk()])
    assert ("motor falha interna repetida", "error", 4) in niveis
    assert len(r4["events"]) == 1
    ne = r4["events"][0]["naoExecutado"]
    assert ne["motivo"] == "falha_interna" and ne["t"] == "PETR4" and ne["tipo"] == "stop"
    assert "falha interna do servidor" in r4["events"][0]["text"]
    r5 = _ciclo(monkeypatch, c, [mk()])
    assert r5["events"] == [] and ("motor falha interna repetida", "error", 5) in niveis


def test_sucesso_zera_o_contador(monkeypatch):
    c = _conn()
    _falha(monkeypatch)
    for _ in range(3):
        _ciclo(monkeypatch, c, [mk()])
    monkeypatch.setattr(executor, "aplicar",
                        lambda *a, **k: res(True, pnl=1.0, qtd=100, preco=37.5, execucao_id=1))
    _ciclo(monkeypatch, c, [mk()])
    assert executor._FALHAS_INTERNAS == {}
    _falha(monkeypatch)
    assert _ciclo(monkeypatch, c, [mk()])["events"] == []   # volta a contar de 1


def test_sinalizar_nao_anda_o_contador(monkeypatch):
    _falha(monkeypatch)
    c = _conn()
    for _ in range(5):
        _ciclo(monkeypatch, c, [mk()], {**PAR_EXEC, "mode": "sinalizar"})
    assert executor._FALHAS_INTERNAS == {}


def test_escopos_independentes(monkeypatch):
    _falha(monkeypatch)
    c = _conn()
    for _ in range(3):
        _ciclo(monkeypatch, c, [mk()], escopo="u1")
    assert _ciclo(monkeypatch, c, [mk()], escopo="u2")["events"] == []
    assert executor._FALHAS_INTERNAS == {"u1": 3, "u2": 1}


def test_falha_interna_so_com_mode_executar(monkeypatch):
    # sinalizar nao chama aplicar, entao nao conta; o caminho do mode fica coberto
    # forcando o contador alto e um ciclo com falha em mode sinalizar -> sem evento.
    executor._FALHAS_INTERNAS["u1"] = 10
    _falha(monkeypatch)
    r = _ciclo(monkeypatch, _conn(), [mk()], {**PAR_EXEC, "mode": "sinalizar"})
    assert not any(e.get("naoExecutado") for e in r["events"])


def test_motivo_push_e_frase_de_falha_interna():
    assert executor.motivo_push("falha_interna") == "falha_interna"
    frase = skill_ref.push_corpo_nao_executado(
        "operador", "stop", "falha_interna", {"t": "PETR4", "preco": 37.5, "limite": None})
    assert isinstance(frase, str) and frase and "falha_interna" not in frase
