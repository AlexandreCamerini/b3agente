"""GUARDIAO D-01 (Fase 53, plano 04): o ciclo legado (`agent.run_cycle_for`) com
`B3_MOTOR_EXECUTOR` ausente, `off`, invalido ou `sombra` produz o MESMO retrato
que o golden `fixtures/motor_off_golden.json`.

Golden capturado em 2026-12-12 sobre producao F10-20261212-01, com store.py e
agent.py intocados pela Fase 53. REGERAR SO com nota datada e aval do Alex: este
arquivo e guardiao e nao se apaga. Nenhum verify/plano usa `MOTOR_GOLDEN_REGERAR`
(a captura foi unica, na Task 1 do 53-04).

Retrato = dict devolvido por `run_cycle_for` + kv positions/cash/history/agent/
agentLog de u1 (sem as tabelas execucoes/execucoes_sombra). Os getters de
cotacao sao injetados, entao brapi/yahoo/candle_provider ficam fora do caminho.
"""
import asyncio
import json
import os
import re
import tempfile
from datetime import datetime, timedelta

import pytest

from app import agent, db, frescor, store, yahoo

from .relogio_pregao import (QUARTA_ABERTA, SABADO_FECHADO, abrir_pregao,
                             fixar_instante)

# 2026-12-12 Fase 53: relogio de parede (store.now_str/agent._now_str/_today).
CHAVES_TEMPO = ("date", "time", "abertaEm", "opsDate", "at", "ts", "duracaoS")
# 2026-12-12 Fase 53: campos ADITIVOS que o 53-04/05 passam a gravar so quando o
# motor esta ligado ou na posicao nova; nao fazem parte do contrato legado.
CHAVES_ADITIVAS = ("posicaoId", "stopCriadaEm", "alvoCriadaEm",
                   "marcoNaoValidado", "regra_id", "execucao_id")
# Revisao 2: o resumo do ciclo carrega a duracao ("Ciclo (agendado) em 0.0s").
REGEX_DURACAO = r"em \d+\.\ds"

GOLDEN = os.path.join(os.path.dirname(__file__), "fixtures", "motor_off_golden.json")
AGORA = QUARTA_ABERTA
ENVS = ["__ausente__", "off", "talvez", "sombra"]


def _ep(dt):
    return int(dt.timestamp())


def _fr_ok(idade_s=120):
    return frescor.avaliar(_ep(AGORA - timedelta(seconds=idade_s)), AGORA)


def _fr_ruim():
    return frescor.avaliar(_ep(datetime(2026, 10, 13, 17, 7, tzinfo=AGORA.tzinfo)), AGORA)


def _getter(price, fr="__sem__", fonte="brapi"):
    async def g(tickers):
        out = {}
        for t in tickers:
            q = {"t": t, "price": price, "source": fonte}
            if fr != "__sem__":
                q["frescor"] = fr
            out[t] = q
        return out
    return g


def _pos(t="PETR4", stop=38.0, alvo=45.0, qty=100, avg=40.0, **kw):
    return {"t": t, "qty": qty, "avg": avg, "stop": stop, "alvo": alvo, **kw}


# nome -> (posicoes, agent_extra, preco, frescor, relogio, app_mode)
def _cenarios():
    ok = _fr_ok()
    return {
        "01_stop_rompido_frescor_ok": ([_pos()], {}, 37.5, ok, AGORA, "operador"),
        "02_alvo_atingido": ([_pos()], {}, 46.0, ok, AGORA, "operador"),
        "03_cotacao_atrasada_marco_tocado": ([_pos()], {}, 37.5, _fr_ruim(), AGORA, "operador"),
        "04_lastro_travado": ([_pos(qtyTravada=100)], {}, 37.5, ok, AGORA, "operador"),
        "05_teto_diario_esgotado": ([_pos()], {"maxOpsDia": 1, "opsDate": "2026-10-14", "opsToday": 1},
                                    37.5, ok, AGORA, "operador"),
        "06_mode_sinalizar": ([_pos()], {"mode": "sinalizar"}, 37.5, ok, AGORA, "operador"),
        "07_mercado_fechado": ([_pos()], {}, 37.5, ok, SABADO_FECHADO, "operador"),
        "08_nada_cruzado": ([_pos()], {}, 41.0, ok, AGORA, "operador"),
        "09_trailing_sobe_stop": ([_pos(t="DDDD3", stop=9.0, alvo=None, qty=100, avg=10.0)],
                                  {"rules": {"trailing": True}, "trailingPct": 5},
                                  12.0, ok, AGORA, "operador"),
        "10_getter_sem_frescor": ([_pos()], {}, 37.5, "__sem__", AGORA, "operador"),
        "11_modo_estudo": ([_pos()], {}, 37.5, ok, AGORA, "educacional"),
    }


def _conn(positions, ag, app_mode):
    d = tempfile.mkdtemp(prefix="b3_motor_off_")
    c = db.connect(os.path.join(d, "b3.db"))
    store.ensure_defaults(c)
    store.ensure_defaults(c, user_id="u1")
    store.set_config(c, {"operadorTermo": {"aceitoEm": "2026-01-01", "versao": "1"},
                         "appMode": app_mode}, user_id="u1")
    db.kv_set(c, "positions", positions, user_id="u1")
    db.kv_set(c, "cash", 100000.0, user_id="u1")
    db.kv_set(c, "agent", {"serverEnabled": True, "autonomous": True, "mode": "executar",
                           "maxOpsDia": 5, **ag}, user_id="u1")
    db.kv_set(c, "agentLog", [], user_id="u1")
    return c


def _norm(v):
    if isinstance(v, dict):
        return {k: _norm(x) for k, x in v.items()
                if k not in CHAVES_TEMPO and k not in CHAVES_ADITIVAS}
    if isinstance(v, list):
        return [_norm(x) for x in v]
    if isinstance(v, str):
        return re.sub(REGEX_DURACAO, "em <dur>s", v)
    return v


def _retrato(nome, monkeypatch, valor_env):
    pos, ag, preco, fr, relogio, app_mode = _cenarios()[nome]
    fixar_instante(monkeypatch, relogio)
    agent.LAST_USER_RUN.clear()
    monkeypatch.setattr(agent, "kill_switch_on", lambda: False)

    async def _sem_rede(*a, **k):
        raise RuntimeError("sem rede no teste")
    monkeypatch.setattr(yahoo, "_yfetch", _sem_rede)
    if valor_env == "__ausente__":
        monkeypatch.delenv("B3_MOTOR_EXECUTOR", raising=False)
    else:
        monkeypatch.setenv("B3_MOTOR_EXECUTOR", valor_env)
    c = _conn(pos, ag, app_mode)
    try:
        g = _getter(preco, fr)
        r = asyncio.run(agent.run_cycle_for(c, "u1", g))
        kv = {k: db.kv_get(c, k, None, user_id="u1")
              for k in ("positions", "cash", "history", "agent", "agentLog")}
    finally:
        c.close()
        agent.LAST_USER_RUN.clear()
    # round-trip JSON: o golden compara exatamente o que o arquivo guarda.
    return json.loads(json.dumps(_norm({"retorno": r, "kv": kv}), sort_keys=True, default=str))


@pytest.fixture(autouse=True)
def _pregao(monkeypatch):
    abrir_pregao(monkeypatch)


def test_cenarios_sao_os_11_do_plano():
    assert len(_cenarios()) == 11


def test_captura_do_golden(monkeypatch):
    if not os.environ.get("MOTOR_GOLDEN_REGERAR"):
        pytest.skip("captura so com MOTOR_GOLDEN_REGERAR=1 (uma vez, 53-04 Task 1)")
    out = {n: _retrato(n, monkeypatch, "__ausente__") for n in _cenarios()}
    os.makedirs(os.path.dirname(GOLDEN), exist_ok=True)
    with open(GOLDEN, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def test_retrato_e_deterministico(monkeypatch):
    for n in _cenarios():
        assert _retrato(n, monkeypatch, "__ausente__") == _retrato(n, monkeypatch, "__ausente__"), n


@pytest.mark.skipif(bool(os.environ.get("MOTOR_GOLDEN_REGERAR")), reason="modo captura")
@pytest.mark.parametrize("valor_env", ENVS)
@pytest.mark.parametrize("nome", sorted(_cenarios()))
def test_ciclo_legado_identico_ao_golden(nome, valor_env, monkeypatch):
    with open(GOLDEN, encoding="utf-8") as f:
        golden = json.load(f)
    assert sorted(golden) == sorted(_cenarios())
    assert _retrato(nome, monkeypatch, valor_env) == golden[nome]
