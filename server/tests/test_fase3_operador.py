"""FASE 3 (Revisão Total) — Operador IA instrumentado: observabilidade e
controle que resolvem o timeout relatado na ativação/execução.

Cobre: status com próxima passada + histórico de passadas; ciclo com origem e
duração no Diário (agentLog); ERRO de ciclo vira log (nunca silêncio); guard
de sobreposição; scheduler alimenta o anel de passadas.
"""
import asyncio
import os
import tempfile

from app import agent, db, store

import pytest as _pytest_vai

from .relogio_pregao import abrir_pregao as _abrir_pregao_vai


@_pytest_vai.fixture(autouse=True)
def _pregao_aberto(monkeypatch):
    # 2026-10-13 (quick 261013-vai): o ciclo não executa fora do pregão; este
    # arquivo testa execução, então fixa o relógio em pregão (quarta 14:00 BRT).
    _abrir_pregao_vai(monkeypatch)


def _conn():
    d = tempfile.mkdtemp(prefix="b3_f3_")
    c = db.connect(os.path.join(d, "b3.db"))
    store.ensure_defaults(c)
    return c


def _user(c, uid="u1", positions=None, ag=None):
    store.ensure_defaults(c, user_id=uid)
    db.kv_set(c, "positions", positions or [], user_id=uid)
    db.kv_set(c, "agent", {"serverEnabled": True, **(ag or {})}, user_id=uid)
    db.kv_set(c, "agentLog", [], user_id=uid)
    return uid


async def _quotes_ok(tickers):
    return {t: {"price": 10.0, "change": 0} for t in tickers}


async def _quotes_boom(_tickers):
    raise RuntimeError("simulando rate-limit do provedor")


def test_status_tem_proxima_passada_e_historico():
    c = _conn()
    _user(c)
    st = agent.status_snapshot(c, interval_s=60)
    assert "proximaPassadaEmS" in st and "passadas" in st
    assert isinstance(st["passadas"], list)
    c.close()


def test_ciclo_grava_duracao_e_origem_no_diario():
    c = _conn()
    uid = _user(c, positions=[{"t": "PETR4", "qty": 100, "avg": 9.0, "stop": None, "alvo": None}])
    asyncio.run(agent.run_cycle_for(c, uid, _quotes_ok, origem="manual"))
    log = db.kv_get(c, "agentLog", [], user_id=uid)
    assert log, "ciclo deve registrar no Diário"
    resumo = log[-1]["text"]
    assert "manual" in resumo and "s ·" in resumo  # origem + duração
    c.close()


def test_erro_do_ciclo_vira_log_nunca_silencio():
    c = _conn()
    uid = _user(c, positions=[{"t": "PETR4", "qty": 100, "avg": 9.0, "stop": None, "alvo": None}])
    try:
        asyncio.run(agent.run_cycle_for(c, uid, _quotes_boom, origem="manual"))
        assert False, "deveria propagar o erro"
    except RuntimeError:
        pass
    log = db.kv_get(c, "agentLog", [], user_id=uid)
    assert log and log[-1]["kind"] == "error" and "rate-limit" in log[-1]["text"]
    c.close()


def test_guard_de_sobreposicao_nao_roda_dois_ciclos_do_mesmo_usuario():
    c = _conn()
    uid = _user(c, positions=[{"t": "PETR4", "qty": 100, "avg": 9.0, "stop": None, "alvo": None}])

    async def _lento(tickers):
        await asyncio.sleep(0.15)
        return {}

    async def _dois():
        a = asyncio.create_task(agent.run_cycle_for(c, uid, _lento, origem="manual"))
        await asyncio.sleep(0.02)
        b = await agent.run_cycle_for(c, uid, _lento, origem="manual")
        ra = await a
        return ra, b

    ra, rb = asyncio.run(_dois())
    assert rb.get("skipped"), "segundo ciclo simultâneo deve ser pulado"
    assert not ra.get("skipped")
    c.close()


def test_scheduler_alimenta_historico_de_passadas():
    c = _conn()
    _user(c)
    agent.RUN_HISTORY.clear()
    # qa/42: LAST_USER_RUN é estado global do módulo (gate de intervalMin por
    # usuário) e test_agent.py também roda o scheduler_loop — rodando a suíte
    # INTEIRA, o uid chegava aqui já "rodado há <15min" e era pulado
    # (usuarios=0). Passava isolado e falhava em conjunto. Não é bug de
    # produção: lá cada boot começa com o dict vazio.
    agent.LAST_USER_RUN.clear()
    # força "pregão aberto" e sem kill-switch monkeypatchando a janela
    orig = agent.in_market_hours
    agent.in_market_hours = lambda now=None: True
    try:
        asyncio.run(agent.scheduler_loop(c, _quotes_ok, interval_s=1, once=True))
    finally:
        agent.in_market_hours = orig
    assert agent.RUN_HISTORY, "passada do scheduler deve entrar no anel"
    p = agent.RUN_HISTORY[-1]
    assert "duracaoS" in p and p["usuarios"] >= 1 and isinstance(p["erros"], list)
    c.close()


def test_cotacao_ausente_gera_aviso_diagnostico():
    c = _conn()
    uid = _user(c, positions=[{"t": "XPTO9", "qty": 100, "avg": 9.0, "stop": 8.0, "alvo": 12.0}])

    async def _sem_preco(tickers):
        return {t: {"price": None, "error": "429"} for t in tickers}

    asyncio.run(agent.run_cycle_for(c, uid, _sem_preco, origem="agendado"))
    log = db.kv_get(c, "agentLog", [], user_id=uid)
    joined = " ".join(e["text"] for e in log)
    # 261209-cot (auditoria A2, 2026-12-09): o Diário dizia "provável
    # rate-limit do provedor" — um PALPITE que escondeu, em produção, a cota
    # da brapi esgotada desde as 15:15 BRT. Agora o texto carrega o motivo que
    # a fonte devolveu (aqui, "429") e diz o que deixou de ser avaliado.
    assert "SEM cotação" in joined and "XPTO9" in joined and "429" in joined
    assert "provável rate-limit" not in joined and "stop/alvo" in joined
    c.close()


def test_push_send_to_user_sem_configuracao_e_diagnostico():
    """FASE 3 (observabilidade do push): send_to_user devolve um diagnóstico
    rico (não mais um int) — a causa raiz do relato do Alex era mensagens de
    erro que escondiam se o problema era 'não configurado' vs 'sem token'."""
    from app import push
    c = _conn()
    uid = _user(c)
    os.environ.pop("APNS_TEAM_ID", None)  # garante "não configurado" neste teste
    r = asyncio.run(push.send_to_user(c, uid, "t", "b"))
    assert r["sent"] == 0 and r["total"] == 0 and "não configurado" in r["detalhes"][0]
    c.close()


def test_push_sem_token_registrado():
    from app import push
    c = _conn()
    uid = _user(c)
    os.environ["APNS_TEAM_ID"] = "X"
    os.environ["APNS_KEY_ID"] = "Y"
    os.environ["APNS_AUTH_KEY"] = "-----BEGIN PRIVATE KEY-----\nZmFrZQ==\n-----END PRIVATE KEY-----"
    os.environ["APNS_TOPIC"] = "com.alexandrecamerini.bolsia"
    try:
        r = asyncio.run(push.send_to_user(c, uid, "t", "b"))
        assert r["sent"] == 0 and r["total"] == 0
    finally:
        for k in ("APNS_TEAM_ID", "APNS_KEY_ID", "APNS_AUTH_KEY", "APNS_TOPIC"):
            os.environ.pop(k, None)
    c.close()


# ---------------------------------------------------------------------------
# qa/41 (H6) — "proteção armada" x "Operador no servidor" são controles
# SEPARADOS. Quem arma stop/alvo sem ligar o serverEnabled é ignorado pelo laço
# (por contrato) mas executa via /api/cycle com o app ABERTO — daí o sintoma
# "o Operador só funciona quando abro o app", sem bug nenhum no laço.
# ---------------------------------------------------------------------------

def test_protecao_sem_operador_detecta_stop_armado_com_server_desligado():
    c = _conn()
    _user(c, uid="u1", positions=[{"t": "PETR4", "qty": 100, "avg": 10, "stop": 9.5}],
          ag={"serverEnabled": False})
    assert agent.list_server_users(c) == [], "u1 não deve ser cuidado pelo laço"
    assert agent.list_protecao_sem_operador(c) == ["u1"], \
        "u1 tem stop armado e Operador desligado — tem que ser detectado"
    c.close()


def test_protecao_sem_operador_ignora_quem_tem_operador_ligado():
    """Quem ligou o Operador NÃO está desprotegido — o laço cuida dele."""
    c = _conn()
    _user(c, uid="u1", positions=[{"t": "PETR4", "qty": 100, "avg": 10, "stop": 9.5}],
          ag={"serverEnabled": True})
    assert agent.list_server_users(c) == ["u1"]
    assert agent.list_protecao_sem_operador(c) == []
    c.close()


def test_protecao_sem_operador_ignora_quem_nao_tem_nada_armado():
    """Sem stop nem alvo não há proteção para avaliar — não é caso do H6."""
    c = _conn()
    _user(c, uid="u1", positions=[{"t": "PETR4", "qty": 100, "avg": 10}],
          ag={"serverEnabled": False})
    assert agent.list_protecao_sem_operador(c) == []
    c.close()


def test_protecao_sem_operador_respeita_regra_desligada():
    """Stop no papel mas rules.stop=False: o agente não avaliaria mesmo."""
    c = _conn()
    _user(c, uid="u1", positions=[{"t": "PETR4", "qty": 100, "avg": 10, "stop": 9.5}],
          ag={"serverEnabled": False, "rules": {"stop": False, "alvo": False}})
    assert agent.list_protecao_sem_operador(c) == []
    c.close()


def test_list_server_users_nao_mudou_de_contrato():
    """_agent_rows foi extraído de list_server_users — o retorno é o MESMO.
    Guardião: é a função que decide quem o laço atende (provado em produção)."""
    c = _conn()
    _user(c, uid="u1", ag={"serverEnabled": True})
    _user(c, uid="u2", ag={"serverEnabled": False})
    _user(c, uid="u3", ag={"serverEnabled": True})
    assert sorted(agent.list_server_users(c)) == ["u1", "u3"]
    c.close()


def test_aviso_de_protecao_sem_operador_entra_no_diario_1x_por_dia():
    """O laço ignora essa gente por contrato — mas em SILÊNCIO ela achava que
    estava protegida. O aviso não pode repetir a cada passada (5 min)."""
    c = _conn()
    _user(c, uid="u1", positions=[{"t": "PETR4", "qty": 100, "avg": 10, "stop": 9.5}],
          ag={"serverEnabled": False})
    assert agent._avisar_protecao_sem_operador(c) == 1
    log = db.kv_get(c, "agentLog", [], user_id="u1")
    assert len(log) == 1 and log[0]["kind"] == "warn"
    assert "Operador no servidor está DESLIGADO" in log[0]["text"]
    assert "app fechado" in log[0]["text"], "o aviso tem que explicar o efeito real"
    # 2ª passada no mesmo dia: nada de novo (gate persistido no kv)
    assert agent._avisar_protecao_sem_operador(c) == 0
    assert len(db.kv_get(c, "agentLog", [], user_id="u1")) == 1, "aviso repetiu no mesmo dia"
    c.close()


def test_gate_do_aviso_e_persistido_e_sobrevive_ao_deploy():
    """Em memória, o gate zeraria a cada deploy e o Diário encheria de avisos."""
    c = _conn()
    _user(c, uid="u1", positions=[{"t": "PETR4", "qty": 100, "avg": 10, "stop": 9.5}],
          ag={"serverEnabled": False})
    agent._avisar_protecao_sem_operador(c)
    assert db.kv_get(c, "avisoProtecaoSemOperador", None, user_id="u1") == agent._today()
    c.close()


def test_status_expoe_protecao_sem_operador_sem_pii():
    """O status devolve CONTAGEM, nunca a identidade de quem está exposto."""
    c = _conn()
    _user(c, uid="u1", positions=[{"t": "PETR4", "qty": 100, "avg": 10, "stop": 9.5}],
          ag={"serverEnabled": False})
    _user(c, uid="u2", positions=[{"t": "VALE3", "qty": 100, "avg": 10, "alvo": 12.0}],
          ag={"serverEnabled": False})
    st = agent.status_snapshot(c)
    assert st["protecaoSemOperador"] == 2
    assert st["usuariosHabilitados"] == 0
    assert "u1" not in repr(st) and "u2" not in repr(st), "status não pode vazar uid"
    c.close()


def test_laco_avisa_dentro_do_pregao():
    """Ancoragem: sem a chamada no laço, o aviso nunca sai."""
    import pathlib
    src = (pathlib.Path(__file__).resolve().parents[1] / "app" / "agent.py").read_text(encoding="utf-8")
    assert src.count("                _avisar_protecao_sem_operador(conn)") == 1, \
        "o laço tem que avisar (1 chamada, dentro do gate de pregão)"
    assert src.count("def _avisar_protecao_sem_operador") == 1
    assert src.count("def list_protecao_sem_operador") == 1
    # o aviso vive DENTRO do gate de pregão (não gasta passada de madrugada)
    # 2026-10-13 (quick 261013-vai): o portão novo de _run_cycle_inner usa outro
    # texto; a âncora passa a ser o corpo do scheduler para não depender da
    # ordem das funções no arquivo.
    scheduler = src.split("async def scheduler_loop", 1)[1]
    corpo = scheduler.split("if not kill_switch_on() and in_market_hours():", 1)[1]
    # NOTA 2026-12-12 Fase 53 (D-06/R-11): o sleep virou espera acordável; âncora
    # movida, asserção de presença acrescentada para o guardião não ficar vácuo.
    assert "await _esperar_ou_acordar(" in corpo, "a âncora do fim do tick sumiu (guardião vácuo)"
    assert "_avisar_protecao_sem_operador(conn)" in corpo.split("await _esperar_ou_acordar(", 1)[0]


def _corpo(src: str, assinatura: str) -> str:
    """Corpo de uma função top-level: da assinatura até o próximo def/async def
    de coluna 0."""
    import re
    resto = src.split(assinatura, 1)[1]
    return re.split(r"\n(?:async )?def |\n# ----", resto, maxsplit=1)[0]


def test_portao_de_pregao_antes_de_qualquer_execucao_no_ciclo():
    """quick 261013-vai (guardião novo): o portão `if not in_market_hours():`
    precede toda execução em `_run_cycle_inner`, e fora do pregão só o
    VENCIMENTO de opção (`somente_vencimento=True`) roda — nunca trailing/
    stop/alvo de opção nem leitura de cota de opção por fora de `_avaliar_opcoes`."""
    import pathlib
    src = (pathlib.Path(__file__).resolve().parents[1] / "app" / "agent.py").read_text(encoding="utf-8")
    ciclo = _corpo(src, "async def _run_cycle_inner(")
    portao = ciclo.index("if not in_market_hours():")
    for marca in ("store.set_position(", "store.sell(", "_avaliar_entradas(", "snapshot_getter("):
        assert portao < ciclo.index(marca), f"o portão precisa vir antes de {marca}"
    # ramo fechado: do portão até o primeiro "return {" depois dele
    fechado = ciclo[portao:ciclo.index("return {", portao)]
    assert fechado.count("_avaliar_opcoes(") == 1 and "somente_vencimento=True" in fechado
    assert "option_quotes_getter(" not in fechado.replace("_avaliar_opcoes(conn, scope, ag, par, option_quotes_getter", "")
    assert "_avaliar_entradas(" not in fechado and "store.sell" not in fechado
    # fora do ramo fechado a chamada de opções é a de execução plena
    aberto = ciclo[ciclo.index("return {", portao):]
    assert "somente_vencimento=False" in aberto
    opcoes = _corpo(src, "async def _avaliar_opcoes(")
    corte = opcoes.index("if somente_vencimento:\n            continue")
    assert corte < opcoes.index("nivel_trailing(") and corte < opcoes.index("store.sell_option(")
    avisar = _corpo(src, "def _avisar_fora_pregao(")
    assert "option_quotes_getter" not in avisar, "aviso fora do pregão não lê cota (D2-emenda)"


if __name__ == "__main__":
    import sys
    fails = 0
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok " + name)
            except AssertionError as e:
                fails += 1
                print("FALHOU " + name + " :: " + str(e))
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("ERRO " + name + " :: " + repr(e))
    print()
    print("TODOS OS TESTES DO OPERADOR F3 PASSARAM" if fails == 0 else str(fails) + " TESTE(S) FALHARAM")
    sys.exit(0 if fails == 0 else 1)
