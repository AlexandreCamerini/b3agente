"""Fita de 1 minuto em sombra (`app/fita_1m.py`): só mede, nunca opera.

Sem rede: o `fetch` é sempre um fake com a MESMA forma de `yahoo.get_history`."""
import asyncio
import os
import tempfile
from datetime import datetime, timedelta

import pytest

from app import agent, candle_provider, db, fita_1m, frescor, obslog, pregao, store

from .relogio_pregao import fixar_instante

BRT = pregao.BRT
DIA = "2026-12-29"                       # terça, grade de inverno: contínuo 10:00-17:55
D = lambda h, m, s=0: datetime(2026, 12, 29, h, m, s, tzinfo=BRT)


@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    monkeypatch.setenv("B3_FITA_1M", "sombra")
    monkeypatch.setattr(agent, "kill_switch_on", lambda: False)
    monkeypatch.setattr(candle_provider, "peek_quote", lambda t: None)
    agent.LAST_USER_RUN.clear()
    obslog.reset()
    fita_1m._INVALIDOS_LOGADOS.clear()
    yield
    agent.LAST_USER_RUN.clear()
    obslog.reset()


# ------------------------------------------------------------------ helpers
def vela(hhmm, o, h=None, l=None, c=None, dia=DIA):
    h, l, c = (o if h is None else h), (o if l is None else l), (o if c is None else c)
    return {"date": f"{dia} {hhmm}", "open": o, "high": h, "low": l, "close": c, "volume": 100}


def serie(ate, preco=10.0, de=(10, 0), especiais=None, sem=()):
    """Barras minuto a minuto de `de` até `ate` (inclusive), todas em `preco`,
    com as `especiais` {"HH:MM": (o, h, l, c)} no lugar."""
    t, out = D(*de), []
    while t <= D(*ate):
        k = t.strftime("%H:%M")
        if k not in sem:
            out.append(vela(k, *(especiais or {}).get(k, (preco,))))
        t += timedelta(minutes=1)
    return out


def fake_fetch(series):
    async def f(t, rng, interval):
        f.chamadas.append((t, rng, interval))
        v = series[t]
        if isinstance(v, Exception):
            raise v
        return {"t": t, "candles": v, "source": "yahoo"}
    f.chamadas = []
    return f


def pos(t="PETR4", stop=9.5, alvo=11.0, **extra):
    return {"t": t, "qty": 100, "avg": 10.0, "stop": stop, "alvo": alvo,
            "abertaEm": "22/12/2026 11:00", "posicaoId": f"id-{t}",
            "stopCriadaEm": "2026-12-22T11:00:00-03:00", "alvoCriadaEm": "2026-12-22T11:00:00-03:00",
            **extra}


def conta(positions, uid="u1", c=None, **ag):
    c = c or db.connect(os.path.join(tempfile.mkdtemp(prefix="b3_fita_"), "b3.db"))
    store.ensure_defaults(c, user_id=uid)
    store.set_config(c, {"operadorTermo": {"aceitoEm": "2026-01-01", "versao": "1"},
                         "appMode": "operador"}, user_id=uid)
    db.kv_set(c, "positions", positions, user_id=uid)
    db.kv_set(c, "cash", 1000.0, user_id=uid)
    db.kv_set(c, "history", [], user_id=uid)
    db.kv_set(c, "agent", {"serverEnabled": True, "autonomous": True, "mode": "executar",
                           "maxOpsDia": 5, "maxValorOp": 0, **ag}, user_id=uid)
    return c


def robo_leu(monkeypatch, uid, instante, preco, atraso_min=15):
    """O robô avaliou a conta nesta passada com esta cotação em cache."""
    agent.LAST_USER_RUN[uid] = instante.timestamp()
    ep = int((instante - timedelta(minutes=atraso_min)).timestamp())
    monkeypatch.setattr(candle_provider, "peek_quote", lambda t: {
        "t": t, "price": preco, "asOf": ep, "source": "yahoo", "frescor": frescor.avaliar(ep, instante)})


def vender(c, hhmm, preco, motivo="stop", origem="automatico", uid="u1", t="PETR4"):
    db.kv_set(c, "positions", [p for p in store.get(c, "positions", user_id=uid) if p["t"] != t], user_id=uid)
    db.kv_set(c, "history", [{"date": f"29/12/2026 {hhmm}", "type": "VENDA", "t": t, "qty": 100,
                              "price": preco, "pnl": 0, "status": "executada", "motivo": motivo,
                              "origem": origem}], user_id=uid)


def passada(c, fetch, agora):
    return asyncio.run(fita_1m.maybe_run(c, fetch, agora))


def retrato(c):
    """Tudo o que há no banco, menos o que é da própria fita."""
    return {k: v for k, v in c.execute("SELECT key, value FROM kv").fetchall()
            if not k.endswith("fita1m") and not k.endswith("fita1mDias")}


def logs(trecho):
    return [e for e in obslog.recent(500, cat="fita") if trecho in e["msg"]]


# ------------------------------------------------------------------ válvula
@pytest.mark.parametrize("valor,esperado", [(None, "off"), ("", "off"), ("off", "off"),
                                            (" Sombra ", "sombra"), ("on", "off"), ("xyz", "off")])
def test_modo_so_conhece_sombra(monkeypatch, valor, esperado):
    monkeypatch.delenv("B3_FITA_1M", raising=False)
    if valor is not None:
        monkeypatch.setenv("B3_FITA_1M", valor)
    assert fita_1m.modo() == esperado
    fita_1m.modo()
    assert len(logs("valor inválido")) == (1 if valor in ("on", "xyz") else 0)


def test_desligada_nao_faz_requisicao_nem_escreve(monkeypatch):
    monkeypatch.delenv("B3_FITA_1M")
    c, f = conta([pos()]), fake_fetch({"PETR4": serie((11, 0))})
    antes = dict(c.execute("SELECT key, value FROM kv").fetchall())
    assert passada(c, f, D(11, 15)) is None
    assert f.chamadas == []
    assert dict(c.execute("SELECT key, value FROM kv").fetchall()) == antes


def test_kill_switch_e_fora_da_janela_nao_rodam(monkeypatch):
    c, f = conta([pos()]), fake_fetch({"PETR4": serie((11, 0))})
    assert passada(c, f, D(9, 59)) is None
    assert passada(c, f, D(18, 30)) is None
    assert passada(c, f, datetime(2026, 12, 25, 11, 0, tzinfo=BRT)) is None   # feriado
    assert passada(c, f, datetime(2026, 12, 27, 11, 0, tzinfo=BRT)) is None   # domingo
    monkeypatch.setattr(agent, "kill_switch_on", lambda: True)
    assert passada(c, f, D(11, 15)) is None
    assert f.chamadas == []


def test_janela_passa_do_fim_do_continuo():
    """As barras de 17:40 a 17:54 só chegam depois das 17:55."""
    assert fita_1m.should_run(D(18, 10)) is True


# ------------------------------------------------------------------- barras
def test_barra_em_formacao_fica_de_fora():
    b = fita_1m.barras_fechadas(serie((11, 0)), D(11, 15))
    assert b[-1]["m"] == f"{DIA} 10:59"


def test_ultima_barra_do_dia_entra_depois_do_fechamento():
    b = fita_1m.barras_fechadas(serie((17, 54)), D(18, 16))
    assert b[-1]["m"] == f"{DIA} 17:54" and len(b) == 475


def test_barra_do_call_nao_entra_mas_prova_que_a_anterior_fechou():
    velas = serie((17, 54)) + [vela("18:01", 5.0)]
    b = fita_1m.barras_fechadas(velas, D(18, 2))
    assert b[-1]["m"] == f"{DIA} 17:54" and min(x["l"] for x in b) == 10.0


def test_barra_de_outro_dia_e_barra_sem_preco_sao_ignoradas():
    ruim = {**vela("10:01", 10.0), "low": None}
    velas = [vela("17:00", 1.0, dia="2026-12-28"), vela("10:00", 10.0), ruim, vela("10:02", 10.0), vela("10:03", 10.0)]
    b = fita_1m.barras_fechadas(velas, D(10, 18))
    assert [x["m"][11:] for x in b] == ["10:00", "10:02"]
    assert fita_1m.cobertura(b, D(10, 18))["semBarra"] == ["10:01"]


def test_minuto_repetido_e_fundido():
    velas = [vela("10:00", 10.0, 10.2, 9.9, 10.1), vela("10:00", 10.1, 10.5, 10.0, 10.4), vela("10:01", 10.4)]
    assert fita_1m.barras_fechadas(velas, D(10, 16)) == [
        {"m": f"{DIA} 10:00", "o": 10.0, "h": 10.5, "l": 9.9, "c": 10.4}]


def test_cobertura_completa_so_no_fim_do_dia():
    velas = serie((17, 54), sem=("12:00", "12:01", "17:54"))
    parcial = fita_1m.cobertura(fita_1m.barras_fechadas(velas, D(18, 0)), D(18, 0))
    assert parcial["avaliados"] == 473 and parcial["esperados"] == 475
    fim = fita_1m.cobertura(fita_1m.barras_fechadas(velas, D(18, 16)), D(18, 16))
    assert fim["avaliados"] == 475 and fim["semBarra"] == ["12:00", "12:01", "17:54"] and fim["maiorBuraco"] == 2


# ------------------------------------------------------------------ decisão
B = lambda o, h, l, c=None: {"m": f"{DIA} 11:00", "o": o, "h": h, "l": l, "c": c or o}


@pytest.mark.parametrize("barra,esperado", [
    (B(10, 10.2, 9.8), None),
    (B(10, 10.2, 9.5), ("stop", 9.5, False)),
    (B(9.2, 9.4, 9.0), ("stop", 9.2, True)),       # abriu abaixo: preço da abertura
    (B(10, 11.0, 9.9), ("alvo", 11.0, False)),
    (B(11.3, 11.5, 11.2), ("alvo", 11.3, True)),
    (B(10, 11.5, 9.0), ("stop", 9.5, False)),      # os dois na mesma barra: stop vence
])
def test_toque_por_barra(barra, esperado):
    r = fita_1m.tocou(barra, 9.5, 11.0)
    assert (r and (r["marco"], r["preco"], r["gap"])) == esperado


def reg(stop=(), alvo=(), ate=None):
    f = lambda vs: [{"desde": f"{DIA} {h}", "valor": v} for h, v in vs]
    return {"t": "PETR4", "vistaEm": f"{DIA} 00:00", "ate": ate, "stop": f(stop), "alvo": f(alvo), "leituras": []}


def barras(*itens):
    return [{"m": f"{DIA} {k}", "o": o, "h": h, "l": l, "c": o} for k, o, h, l in itens]


def test_marco_so_vale_para_barra_que_comeca_depois_dele():
    bs = barras(("11:00", 10, 10, 9.4), ("11:01", 10, 10, 9.4))
    assert fita_1m.decidir(reg(stop=[("11:00", 9.5)]), bs)["minuto"] == f"{DIA} 11:01"


def test_stop_que_subiu_nao_julga_barra_antiga():
    """Trailing sobe o stop às 11:30; o toque de 11:10 no nível novo não conta."""
    r = reg(stop=[("00:00", 9.0), ("11:30", 9.8)])
    assert fita_1m.decidir(r, barras(("11:10", 10, 10, 9.7), ("11:20", 10, 10, 9.7))) is None
    assert fita_1m.decidir(r, barras(("11:10", 10, 10, 9.7), ("11:31", 10, 10, 9.7)))["preco"] == 9.8


def test_nada_depois_de_encerrada_a_posicao():
    assert fita_1m.decidir(reg(stop=[("00:00", 9.5)], ate=f"{DIA} 11:00"),
                           barras(("11:01", 9, 9, 9))) is None


def test_marcos_seguem_as_regras_do_robo():
    par = agent.agent_params({"rules": {"alvo": False}}, app_mode="operador")
    assert fita_1m._marcos_que_valem(pos(), par) == {"stop": 9.5, "alvo": None}
    par = agent.agent_params({}, app_mode="operador")
    assert fita_1m._marcos_que_valem(pos(alvo=9.9), par)["alvo"] is None          # alvo <= PM
    assert fita_1m._marcos_que_valem(pos(marcoNaoValidado={"stop": {}}), par) == {"stop": None, "alvo": 11.0}


# ------------------------------------------------- a passada e a comparação
def test_toque_entre_duas_leituras_do_robo(monkeypatch):
    """O defeito que a fita existe para medir: tocou às 11:07 e voltou."""
    c = conta([pos()])
    f = fake_fetch({"PETR4": serie((11, 0))})
    robo_leu(monkeypatch, "u1", D(11, 15), 10.0)
    assert passada(c, f, D(11, 15))["linhas"] == []
    antes = retrato(c)
    f = fake_fetch({"PETR4": serie((11, 15), especiais={"11:07": (10, 10, 9.4, 10)})})
    robo_leu(monkeypatch, "u1", D(11, 30), 10.0)
    r = passada(c, f, D(11, 30))
    linha = r["linhas"][0]
    assert (linha["classe"], linha["explicacao"]) == ("so_fita", "toque_entre_leituras")
    assert (linha["fitaMarco"], linha["fitaMinuto"], linha["fitaPreco"]) == ("stop", "11:07", 9.5)
    assert r["naoExplicadas"] == 0
    assert retrato(c) == antes                      # carteira, caixa, histórico, Diário: intactos
    passada(c, f, D(11, 35))
    assert len(logs("fita 1m x robô")) == 1         # mesma conclusão não repete no log


def test_os_dois_executam_e_a_diferenca_de_preco_aparece(monkeypatch):
    c = conta([pos()])
    passada(c, fake_fetch({"PETR4": serie((11, 0))}), D(11, 15))
    vender(c, "11:25", 9.3)
    r = passada(c, fake_fetch({"PETR4": serie((11, 15), especiais={"11:07": (10, 10, 9.4, 9.4)})}), D(11, 30))
    linha = r["linhas"][0]
    assert (linha["classe"], linha["explicacao"], linha["difPreco"], linha["atrasoRoboMin"]) == ("ambos", None, -0.2, 18)


def test_minutos_finais_que_o_robo_nunca_le(monkeypatch):
    c = conta([pos()])
    robo_leu(monkeypatch, "u1", D(17, 50), 10.0)    # última leitura do dia: preço de 17:35
    f = fake_fetch({"PETR4": serie((17, 54), especiais={"17:48": (10, 10, 9.4, 9.4)})})
    passada(c, f, D(17, 50))
    linha = passada(c, f, D(18, 16))["linhas"][0]
    assert (linha["fitaMinuto"], linha["explicacao"]) == ("17:48", "sem_leitura_depois")


def test_robo_viu_o_preco_e_nao_vendeu_e_nao_explicada(monkeypatch):
    c = conta([pos()])
    f = fake_fetch({"PETR4": serie((17, 54), especiais={"11:07": (10, 10, 9.4, 9.4)})})
    robo_leu(monkeypatch, "u1", D(11, 25), 9.4)
    assert passada(c, f, D(11, 25))["linhas"][0]["explicacao"] == "aguardando_robo"
    assert logs("fita 1m x robô") == []
    r = passada(c, f, D(18, 16))
    assert r["linhas"][0]["explicacao"] == "nao_explicada" and r["naoExplicadas"] == 1
    assert logs("fita 1m x robô")[0]["level"] == "warn"


@pytest.mark.parametrize("ag,extra,exp", [
    ({"mode": "sinalizar", "autonomous": False}, {}, "so_sinaliza"),
    ({}, {"qtyTravada": 100}, "lastro"),
    ({"opsToday": 5, "opsDate": "29/12/2026"}, {}, "teto_diario"),
    ({"maxValorOp": 100}, {}, "teto_operacao"),
])
def test_barreiras_do_robo_explicam(monkeypatch, ag, extra, exp):
    monkeypatch.setattr(agent, "_today", lambda: "29/12/2026")
    c = conta([pos(**extra)], **ag)
    robo_leu(monkeypatch, "u1", D(11, 25), 9.4)
    f = fake_fetch({"PETR4": serie((11, 10), especiais={"11:07": (10, 10, 9.4, 9.4)})})
    assert passada(c, f, D(11, 25))["linhas"][0]["explicacao"] == exp


def test_alvo_dinamico_e_venda_manual(monkeypatch):
    c = conta([pos()], alvoDinamico=True)
    f = fake_fetch({"PETR4": serie((11, 10), especiais={"11:07": (10, 11.2, 10, 11)})})
    assert passada(c, f, D(11, 25))["linhas"][0]["explicacao"] == "alvo_dinamico"
    c = conta([pos()])
    passada(c, fake_fetch({"PETR4": serie((11, 0))}), D(11, 15))
    vender(c, "11:20", 10.0, motivo="manual", origem="manual")
    f = fake_fetch({"PETR4": serie((11, 10), especiais={"11:07": (10, 10, 9.4, 9.4)})})
    assert passada(c, f, D(11, 25))["linhas"][0]["explicacao"] == "venda_manual"


def test_so_o_robo_vendeu_espera_a_barra_e_depois_explica(monkeypatch):
    c = conta([pos()])
    passada(c, fake_fetch({"PETR4": serie((11, 0))}), D(11, 15))
    vender(c, "11:14", 9.4)
    r = passada(c, fake_fetch({"PETR4": serie((11, 5))}), D(11, 20))
    assert r["linhas"][0]["explicacao"] == "aguardando_barra"
    r = passada(c, fake_fetch({"PETR4": serie((11, 20), sem=("11:12",))}), D(11, 35))
    assert (r["linhas"][0]["classe"], r["linhas"][0]["explicacao"]) == ("so_robo", "minuto_sem_barra")
    r = passada(c, fake_fetch({"PETR4": serie((11, 25))}), D(11, 40))
    assert r["linhas"][0]["explicacao"] == "nao_explicada"


def test_robo_vendeu_com_preco_de_antes_do_marco(monkeypatch):
    """Cotação de 15 min atrás executa um stop armado há 5: o toque é anterior."""
    c = conta([pos(stopCriadaEm="2026-12-29T11:10:30-03:00")])
    passada(c, fake_fetch({"PETR4": serie((11, 0))}), D(11, 12))
    vender(c, "11:16", 9.4)
    f = fake_fetch({"PETR4": serie((11, 25), especiais={"11:02": (10, 10, 9.4, 9.4)})})
    assert passada(c, f, D(11, 40))["linhas"][0]["explicacao"] == "cotacao_anterior_ao_marco"


def test_troca_de_stop_e_historico_sobrevivem_a_restart(monkeypatch):
    c = conta([pos(stop=9.0)])
    passada(c, fake_fetch({"PETR4": serie((11, 0))}), D(11, 15))
    db.kv_set(c, "positions", [pos(stop=9.8, stopCriadaEm="2026-12-29T11:22:00-03:00")], user_id="u1")
    agent.LAST_USER_RUN.clear()                      # o processo reiniciou
    f = fake_fetch({"PETR4": serie((11, 30), especiais={"11:10": (10, 10, 9.7, 10), "11:25": (10, 10, 9.7, 10)})})
    linha = passada(c, f, D(11, 45))["linhas"][0]
    assert (linha["fitaMinuto"], linha["fitaPreco"]) == ("11:25", 9.8)


def test_uma_requisicao_por_ticker_para_todos_os_usuarios():
    c = conta([pos(), pos("VALE3")])
    conta([pos()], uid="u2", c=c)
    conta([pos("ITUB4", stop=None, alvo=None)], uid="u3", c=c)
    f = fake_fetch({"PETR4": serie((11, 0)), "VALE3": serie((11, 0))})
    r = passada(c, f, D(11, 15))
    assert sorted(f.chamadas) == [("PETR4", "1d", "1m"), ("VALE3", "1d", "1m")]
    assert (r["contas"], r["tickers"]) == (3, 2)


def test_fonte_caida_nao_conclui_nada_e_guarda_os_marcos():
    c = conta([pos(), pos("VALE3")])
    f = fake_fetch({"PETR4": RuntimeError("429"), "VALE3": serie((11, 0))})
    r = passada(c, f, D(11, 15))
    assert r["erros"] == {"PETR4": "429"} and r["linhas"] == []
    assert db.kv_get(c, "fita1m", user_id="u1")["pos"]["id-PETR4"]["stop"][0]["valor"] == 9.5


def test_conta_corrompida_nao_derruba_as_outras():
    c = conta([pos()], maxOpsDia="abc")
    conta([pos()], uid="u2", c=c)
    r = passada(c, fake_fetch({"PETR4": serie((11, 0))}), D(11, 15))
    assert (r["contas"], r["contasComFalha"]) == (1, 1)


def test_fonte_travada_respeita_o_tempo_maximo(monkeypatch):
    monkeypatch.setattr(fita_1m, "TEMPO_MAX_S", 0.05)

    async def trava(*a):
        await asyncio.sleep(30)
    assert passada(conta([pos()]), trava, D(11, 15)) is None
    assert logs("passada falhou")


def test_fechamento_do_dia_sai_uma_vez_com_o_criterio_de_aceite():
    c = conta([pos()])
    f = fake_fetch({"PETR4": serie((17, 54), sem=("12:00",))})
    passada(c, f, D(18, 0))
    assert db.kv_get(c, "fita1mDias", user_id=None) is None
    passada(c, f, D(18, 16))
    passada(c, f, D(18, 21))
    dias = db.kv_get(c, "fita1mDias", user_id=None)
    assert len(dias) == 1 and len(logs("fechamento do dia")) == 1
    assert (dias[0]["esperados"], dias[0]["avaliadosMin"], dias[0]["semBarra"]) == (475, 475, {"PETR4": ["12:00"]})


def test_ticker_com_erro_nao_impede_o_fechamento_na_ultima_chance():
    c = conta([pos(), pos("VALE3")])
    f = fake_fetch({"PETR4": serie((17, 54)), "VALE3": RuntimeError("404")})
    passada(c, f, D(18, 16))
    assert logs("fechamento do dia") == []
    passada(c, f, D(18, 25))
    assert logs("fechamento do dia")[0]["extra"]["semDado"] == "VALE3"


def test_dia_novo_comeca_do_zero():
    c = conta([pos()])
    passada(c, fake_fetch({"PETR4": serie((11, 0))}), D(11, 15))
    amanha = datetime(2026, 12, 30, 11, 15, tzinfo=BRT)
    r = passada(c, fake_fetch({"PETR4": serie((17, 54), especiais={"11:07": (10, 10, 9, 9)})}), amanha)
    assert r["linhas"] == [] and r["cobertura"]["PETR4"]["avaliados"] == 0
    assert db.kv_get(c, "fita1m", user_id="u1")["dia"] == "2026-12-30"


# ------------------------------------------------------------- gancho no laço
def _sem_jobs(monkeypatch):
    from app import dia_na_bolsa, snapshot_diario

    async def _noop(*a, **k):
        return None
    monkeypatch.setattr(dia_na_bolsa, "maybe_run", _noop)
    monkeypatch.setattr(snapshot_diario, "maybe_run", _noop)


def test_laco_chama_a_fita_depois_dos_ciclos_e_fora_do_pregao(monkeypatch):
    from app import intraday
    _sem_jobs(monkeypatch)
    ordem = []

    async def ciclo(conn, uid, *a, **k):
        ordem.append("ciclo")
        return {"events": [], "executed": 0}

    async def fita(conn, fetch, agora=None):
        ordem.append("fita")

    async def intra(*a, **k):
        return None
    monkeypatch.setattr(agent, "run_cycle_for", ciclo)
    monkeypatch.setattr(fita_1m, "maybe_run", fita)
    monkeypatch.setattr(intraday, "maybe_run", intra)
    c = conta([pos()])

    async def quotes(ts):
        return {}
    for instante, esperado in ((D(11, 0), ["ciclo", "fita"]), (D(18, 10), ["fita"])):
        ordem.clear()
        agent.LAST_USER_RUN.clear()
        fixar_instante(monkeypatch, instante)
        asyncio.run(agent.scheduler_loop(c, quotes, once=True, intraday_fetch=fake_fetch({})))
        assert ordem == esperado


@pytest.mark.parametrize("modo", ["off", "sombra"])
def test_ligar_a_sombra_nao_muda_a_venda_do_robo(monkeypatch, modo):
    """O mesmo tick, com e sem a fita: a carteira final é idêntica."""
    from app import intraday
    _sem_jobs(monkeypatch)
    monkeypatch.setenv("B3_FITA_1M", modo)
    instante = D(11, 30)
    fixar_instante(monkeypatch, instante)

    async def intra(*a, **k):
        return None
    monkeypatch.setattr(intraday, "maybe_run", intra)
    c = conta([pos(), pos("VALE3")])
    ep = int((instante - timedelta(minutes=15)).timestamp())

    async def quotes(ts):
        return {t: {"t": t, "price": 9.4 if t == "PETR4" else 10.0, "source": "yahoo", "asOf": ep,
                    "frescor": frescor.avaliar(ep, instante)} for t in ts}
    # A fita diria que VALE3 também tocou; o robô não viu, e continua sem vender.
    f = fake_fetch({"PETR4": serie((11, 15)), "VALE3": serie((11, 15), especiais={"11:07": (10, 10, 9.4, 10)})})
    asyncio.run(agent.scheduler_loop(c, quotes, once=True, intraday_fetch=f))
    assert [p["t"] for p in store.get(c, "positions", user_id="u1")] == ["VALE3"]
    assert store.get(c, "cash", user_id="u1") == 1940.0
    assert len(store.get(c, "history", user_id="u1")) == 1
    assert bool(f.chamadas) is (modo == "sombra")
