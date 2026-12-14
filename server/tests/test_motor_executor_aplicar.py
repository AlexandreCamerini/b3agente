"""Fase 53-06: executor.aplicar (atomicidade, idempotência, R6, lock, guardião AST)
e eventos/motivos do executor."""
import ast
import os
import pathlib
import sqlite3
import tempfile
from datetime import datetime

import pytest

from app import db, executor, obslog, skill_ref, store
from boris_engine.tipos import (
    BRT, R6_PERNA, VERSAO_MOTOR, Acao, Decisao, Execucao, Lado, Ordem, TipoOrdem,
)

AGORA = datetime(2026, 12, 14, 13, 0, 10, tzinfo=BRT)
AS_OF = datetime(2026, 12, 14, 13, 0, 4, tzinfo=BRT)
CHAVE = "u1:PETR4:abc:stop:car|2026-12-14|R3"


def _conn():
    d = tempfile.mkdtemp(prefix="b3_aplicar_")
    c = db.connect(os.path.join(d, "b3.db"))
    store.ensure_defaults(c, user_id="u1")
    db.kv_set(c, "positions", [{"t": "PETR4", "qty": 100, "avg": 40.0, "stop": 37.5, "alvo": 50.0,
                                "posicaoId": "abc"}], user_id="u1")
    db.kv_set(c, "cash", 1000.0, user_id="u1")
    db.kv_set(c, "history", [], user_id="u1")
    db.kv_set(c, "agent", {"maxOpsDia": 3, "maxValorOp": 0}, user_id="u1")
    return c


def _ordem(**kw):
    base = dict(id="u1:PETR4:abc:stop:car", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA,
                ticker="PETR4", qtd=100, gatilho=37.5)
    base.update(kw)
    return Ordem(**base)


def _decisao(chave=CHAVE, **kw):
    exe = Execucao(ordem_id="u1:PETR4:abc:stop:car", preco_gatilho=37.5, hora_gatilho=None,
                   preco_execucao=37.5, hora_execucao=AGORA, cotacao_as_of=AS_OF, fonte="brapi",
                   regra_id="R3-PREGAO-CONTINUO", versao_motor=VERSAO_MOTOR, atrasada=False,
                   chave_idempotencia=chave, motivo_hora_gatilho="sem_barra")
    base = dict(ordem_id=exe.ordem_id, acao=Acao.EXECUTAR, regra_id="R3-PREGAO-CONTINUO",
                motivo="stop", chave_idempotencia=chave, execucao=exe)
    base.update(kw)
    return Decisao(**base)


def _estado(c):
    return {k: db.kv_get(c, k, None, user_id="u1") for k in ("positions", "cash", "history", "agent")}


def _n_exec(c):
    return c.execute("SELECT COUNT(*) FROM execucoes").fetchone()[0]


def _aplicar(c, dec=None, ordem=None):
    return executor.aplicar(c, "u1", dec or _decisao(), ordem or _ordem(), {}, agora=AGORA)


def _logs(level):
    return [e for e in obslog.recent(200) if e.get("cat") == "motor" and e.get("level") == level] \
        if hasattr(obslog, "recent") else []


# ------------------------------------------------------------------ sucesso
def test_executa_grava_tudo_na_mesma_transacao():
    c = _conn()
    r = _aplicar(c)
    assert r.executada and r.motivo is None and r.qtd == 100 and r.preco == 37.5
    e = _estado(c)
    assert e["positions"] == [] and e["cash"] == 4750.0
    h = e["history"][0]
    assert h["type"] == "VENDA" and h["pnl"] == -250.0 and h["motivo"] == "stop"
    assert h["regra_id"] == "R3-PREGAO-CONTINUO" and h["execucao_id"] == r.execucao_id
    assert e["agent"]["opsToday"] == 1 and e["agent"]["opsDate"] == "2026-12-14"
    row = c.execute("SELECT modo, idade_cotacao_s, fonte, qtd, lado, user_id FROM execucoes").fetchone()
    assert tuple(row) == ("on", 6, "brapi", 100, "venda", "u1")


def test_segunda_chamada_ja_executada_nao_muda_nada():
    c = _conn()
    _aplicar(c)
    antes = _estado(c)
    r = _aplicar(c)
    assert not r.executada and r.motivo == "ja_executada"
    assert _estado(c) == antes and _n_exec(c) == 1


# ------------------------------------------------------------------ atomicidade
def test_excecao_apos_insert_reverte_tudo(monkeypatch):
    c = _conn()
    antes = _estado(c)
    original = db.kv_set
    chamadas = {"n": 0}

    def explode(*a, **kw):
        chamadas["n"] += 1
        if chamadas["n"] == 3:
            raise ValueError("boom")
        return original(*a, **kw)

    monkeypatch.setattr(db, "kv_set", explode)
    with pytest.raises(ValueError):
        _aplicar(c)
    monkeypatch.setattr(db, "kv_set", original)
    assert _estado(c) == antes and _n_exec(c) == 0 and not c.in_transaction


def test_excecao_no_nucleo_reverte(monkeypatch):
    c = _conn()
    antes = _estado(c)

    def explode(*a, **kw):
        raise RuntimeError("nucleo")

    monkeypatch.setattr(store, "venda_nucleo", explode)
    with pytest.raises(RuntimeError):
        _aplicar(c)
    assert _estado(c) == antes and _n_exec(c) == 0


# ------------------------------------------------------------------ obsoleta / lastro
def test_posicao_removida_obsoleta():
    c = _conn()
    db.kv_set(c, "positions", [], user_id="u1")
    r = _aplicar(c)
    assert not r.executada and r.motivo == "obsoleta" and _n_exec(c) == 0


def test_qty_diferente_obsoleta():
    c = _conn()
    db.kv_set(c, "positions", [{"t": "PETR4", "qty": 50, "avg": 40.0, "stop": 37.5}], user_id="u1")
    assert _aplicar(c).motivo == "obsoleta"


def test_marco_mudou_obsoleta():
    c = _conn()
    db.kv_set(c, "positions", [{"t": "PETR4", "qty": 100, "avg": 40.0, "stop": 38.5}], user_id="u1")
    antes = _estado(c)
    assert _aplicar(c).motivo == "obsoleta"
    assert _estado(c) == antes and _n_exec(c) == 0


def test_marca_nao_validado_obsoleta():
    c = _conn()
    db.kv_set(c, "positions", [{"t": "PETR4", "qty": 100, "avg": 40.0, "stop": 37.5,
                                "marcoNaoValidado": {"stop": {"estado": "pendente"}}}], user_id="u1")
    assert _aplicar(c).motivo == "obsoleta"


def test_qty_travada_lastro():
    c = _conn()
    db.kv_set(c, "positions", [{"t": "PETR4", "qty": 100, "avg": 40.0, "stop": 37.5,
                                "qtyTravada": 100}], user_id="u1")
    antes = _estado(c)
    r = _aplicar(c)
    assert not r.executada and r.motivo == "lastro"
    assert _estado(c) == antes and _n_exec(c) == 0


# ------------------------------------------------------------------ R-04 / D-09
@pytest.mark.parametrize("dec_kw,ordem_kw", [
    ({"grupo": "g1"}, {}),
    ({"regra_id": R6_PERNA}, {}),
    ({"lado": Lado.COMPRA}, {}),
    ({"ticker": "VALE3"}, {}),
    ({}, {"lado": Lado.COMPRA}),
    ({"acao": Acao.ENFILEIRAR}, {}),
])
def test_recusa_r6_e_lado_ticker(dec_kw, ordem_kw):
    c = _conn()
    antes = _estado(c)
    r = _aplicar(c, _decisao(**dec_kw), _ordem(**ordem_kw))
    assert not r.executada and r.motivo == "lastro"
    assert _estado(c) == antes and _n_exec(c) == 0


def test_recusa_sem_execucao():
    c = _conn()
    assert _aplicar(c, _decisao(execucao=None)).motivo == "lastro"


# ------------------------------------------------------------------ tetos
def test_teto_diario():
    c = _conn()
    db.kv_set(c, "agent", {"maxOpsDia": 2, "opsToday": 2, "opsDate": "2026-12-14"}, user_id="u1")
    antes = _estado(c)
    r = _aplicar(c)
    assert r.motivo == "teto_diario" and _estado(c) == antes and _n_exec(c) == 0


def test_teto_diario_de_outro_dia_nao_conta():
    c = _conn()
    db.kv_set(c, "agent", {"maxOpsDia": 1, "opsToday": 5, "opsDate": "2026-12-11"}, user_id="u1")
    assert _aplicar(c).executada


def test_teto_operacao():
    c = _conn()
    db.kv_set(c, "agent", {"maxOpsDia": 3, "maxValorOp": 1000}, user_id="u1")
    r = _aplicar(c)
    assert r.motivo == "teto_operacao" and _n_exec(c) == 0


# ------------------------------------------------------------------ transação alheia / corrida / lock
def test_transacao_alheia_nao_comita():
    c = _conn()
    c.execute("BEGIN")
    c.execute("INSERT INTO kv(key, value) VALUES('alheio', '1')")
    r = _aplicar(c)
    assert not r.executada and r.motivo == "transacao_alheia"
    assert c.in_transaction  # nada foi comitado nem revertido por nós
    c.rollback()
    assert db.kv_get(c, "alheio", None) is None and _n_exec(c) == 0


def test_integrity_error_vira_ja_executada(monkeypatch):
    c = _conn()
    antes = _estado(c)
    original = db.inserir_execucao

    def corrida(conn, linha):
        original(conn, linha)
        raise sqlite3.IntegrityError("UNIQUE constraint failed")

    monkeypatch.setattr(db, "inserir_execucao", corrida)
    r = _aplicar(c)
    assert not r.executada and r.motivo == "ja_executada"
    assert _estado(c) == antes and _n_exec(c) == 0


def test_integrity_error_unique_real_da_chave_r8_vira_ja_executada():
    # WR-02: a violação UNIQUE REAL (índice da chave R8), sem simular a mensagem.
    c = _conn()
    c.execute("INSERT INTO execucoes (user_id, chave_idempotencia, ordem_id, ticker, lado, qtd,"
              " preco_gatilho, preco_execucao, hora_execucao, cotacao_as_of, idade_cotacao_s,"
              " fonte, regra_id, versao_motor, atrasada, modo, criado_em) VALUES"
              " ('u1', ?, 'o', 'PETR4', 'venda', 100, 37.5, 37.5, 'h', 'h', 1, 'brapi', 'R', 'v', 0, 'on', 'x')",
              (CHAVE,))
    c.commit()
    original = db.inserir_execucao
    # esconde a checagem prévia (SELECT) simulando a corrida: o INSERT bate no UNIQUE de verdade
    real_execute = c.execute

    class _Conn:
        def __getattr__(self, n):
            return getattr(c, n)

        def execute(self, sql, *a):
            if sql.lstrip().startswith("SELECT 1 FROM execucoes"):
                return real_execute("SELECT 1 WHERE 0")
            return real_execute(sql, *a)
    r = executor.aplicar(_Conn(), "u1", _decisao(), _ordem(), {}, agora=AGORA)
    assert not r.executada and r.motivo == "ja_executada"
    assert db.inserir_execucao is original


def test_integrity_error_nao_unique_vira_falha_interna_e_nao_grava(monkeypatch):
    # WR-02: NOT NULL/CHECK não é idempotência; nada gravado, motivo próprio, log de erro.
    c = _conn()
    antes = _estado(c)

    def viola(conn, linha):
        raise sqlite3.IntegrityError("NOT NULL constraint failed: execucoes.regra_id")
    monkeypatch.setattr(db, "inserir_execucao", viola)
    r = _aplicar(c)
    assert not r.executada and r.motivo == "falha_interna"
    assert "falha_interna" in executor._MOTIVOS_FALHA_INTERNA
    assert _estado(c) == antes and _n_exec(c) == 0


def test_lock_no_begin_vira_banco_ocupado(monkeypatch):
    c = _conn()
    antes = _estado(c)

    def lock(conn):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(db, "transacao", lock)
    r = _aplicar(c)
    assert not r.executada and r.motivo == "banco_ocupado"
    monkeypatch.undo()
    assert _estado(c) == antes and _n_exec(c) == 0
    assert _aplicar(c).executada  # a mesma decisão executa na passada seguinte


def test_lock_no_meio_do_bloco_vira_banco_ocupado(monkeypatch):
    c = _conn()
    antes = _estado(c)
    original = db.kv_set
    n = {"i": 0}

    def trava(*a, **kw):
        n["i"] += 1
        if n["i"] == 2:
            raise sqlite3.OperationalError("database is locked")
        return original(*a, **kw)

    monkeypatch.setattr(db, "kv_set", trava)
    r = _aplicar(c)
    assert not r.executada and r.motivo == "banco_ocupado"
    monkeypatch.setattr(db, "kv_set", original)
    assert _estado(c) == antes and _n_exec(c) == 0 and not c.in_transaction
    assert _aplicar(c).executada


def test_lock_real_de_outra_conexao(tmp_path):
    caminho = str(tmp_path / "x.db")
    c = db.connect(caminho)
    store.ensure_defaults(c, user_id="u1")
    db.kv_set(c, "positions", [{"t": "PETR4", "qty": 100, "avg": 40.0, "stop": 37.5}], user_id="u1")
    db.kv_set(c, "agent", {}, user_id="u1")
    c.execute("PRAGMA busy_timeout=50")
    outra = sqlite3.connect(caminho, isolation_level=None)
    outra.execute("BEGIN IMMEDIATE")
    try:
        r = _aplicar(c)
    finally:
        outra.execute("ROLLBACK")
        outra.close()
    assert not r.executada and r.motivo == "banco_ocupado"


# ------------------------------------------------------------------ guardião AST
_ARQ = pathlib.Path(executor.__file__)
_PURAS = {"round", "int", "float", "abs", "len", "dict", "list", "str", "isinstance", "max", "min"}
_METODOS_PUROS = {"get", "isoformat", "date", "total_seconds", "fetchone"}


def _nome(f):
    partes = []
    while isinstance(f, ast.Attribute):
        partes.append(f.attr)
        f = f.value
    if isinstance(f, ast.Name):
        partes.append(f.id)
    return ".".join(reversed(partes))


def _infracoes(src: str):
    """Lista de PERMITIDAS dentro de todo `with db.transacao(...)`. Devolve as violações."""
    arvore = ast.parse(src)
    out = []
    for w in [n for n in ast.walk(arvore) if isinstance(n, ast.With)]:
        if not any(isinstance(i.context_expr, ast.Call) and _nome(i.context_expr.func) == "db.transacao"
                   for i in w.items):
            continue
        for n in [x for stmt in w.body for x in ast.walk(stmt)]:
            if isinstance(n, ast.Await):
                out.append("await")
            if not isinstance(n, ast.Call):
                continue
            nome = _nome(n.func)
            if nome in ("store.get", "store.qty_livre", "store.venda_nucleo", "db.kv_get",
                        "db.inserir_execucao") or nome in _PURAS:
                continue
            if nome == "db.kv_set":
                kws = {k.arg: k.value for k in n.keywords}
                v = kws.get("commit")
                if isinstance(v, ast.Constant) and v.value is False:
                    continue
                out.append("db.kv_set sem commit=False")
                continue
            if nome == "conn.execute":
                a0 = n.args[0] if n.args else None
                if isinstance(a0, ast.Constant) and isinstance(a0.value, str) \
                        and a0.value.lstrip().upper().startswith("SELECT"):
                    continue
                out.append("conn.execute não-SELECT")
                continue
            if isinstance(n.func, ast.Attribute) and n.func.attr in _METODOS_PUROS:
                continue
            out.append(nome)
    return out


def test_guardiao_aplicar_nao_e_async_e_bloco_limpo():
    src = _ARQ.read_text(encoding="utf-8")
    arvore = ast.parse(src)
    assert not [n for n in ast.walk(arvore) if isinstance(n, ast.AsyncFunctionDef)]
    assert [n for n in arvore.body if isinstance(n, ast.FunctionDef) and n.name == "aplicar"]
    assert any("with db.transacao(" in ln for ln in src.splitlines())
    assert _infracoes(src) == []


def test_guardiao_detecta_await_e_chamada_fora_da_lista():
    com_await = ("async def f(conn):\n    with db.transacao(conn):\n        await x()\n")
    assert "await" in _infracoes(com_await)
    com_rej = ("def f(conn):\n    with db.transacao(conn):\n        store.registrar_rejeicao(conn)\n")
    assert "store.registrar_rejeicao" in _infracoes(com_rej)
    kv_commit = ("def f(conn):\n    with db.transacao(conn):\n        db.kv_set(conn, 'a', 1)\n")
    assert _infracoes(kv_commit) == ["db.kv_set sem commit=False"]


def test_sem_aritmetica_de_pnl_no_executor():
    src = _ARQ.read_text(encoding="utf-8")
    assert "(price - " not in src and "* sold" not in src and 'avg"]) *' not in src
    assert src.count("commit=False") >= 4
    assert "store.venda_nucleo(" in src


# ------------------------------------------------------------------ eventos / motivos
@pytest.mark.parametrize("motivo,esperado", [
    ("cotacao_atrasada", "cotacao_atrasada"), ("fora_do_pregao_corrente", "cotacao_atrasada"),
    ("sem_negocio_no_dia", "cotacao_atrasada"), ("carimbo_sem_fuso", "cotacao_atrasada"),
    ("sem_cotacao", "cotacao_atrasada"), ("fora_do_pregao_pelo_calendario", "cotacao_atrasada"),
    ("perna_vinculada_sem_cotacao_valida:ABCDE", "lastro"),
    ("sem_abertura", "sem_abertura_confiavel"), ("abertura_sem_prova", "sem_abertura_confiavel"),
    ("abertura_inconsistente", "sem_abertura_confiavel"),
    ("lado_errado_ao_salvar", "lado_errado_ao_salvar"),
    ("lastro", "lastro"), ("teto_diario", "teto_diario"), ("teto_operacao", "teto_operacao"),
    ("falha_interna", "falha_interna"), ("motivo_desconhecido", "falha_interna"), (None, "falha_interna"),
])
def test_motivo_push(motivo, esperado):
    assert executor.motivo_push(motivo) == esperado


def test_motivos_push_tem_frase_nos_dois_modos():
    for modo in ("operador", "educacional"):
        for m in ("cotacao_atrasada", "lastro", "teto_diario", "teto_operacao",
                  "sem_abertura_confiavel", "lado_errado_ao_salvar", "falha_interna"):
            assert m in skill_ref.PUSH_CORPOS_NAO_EXECUTADO[modo]


def test_evento_execucao_molde_legado_e_aditivos():
    c = _conn()
    dec, ordem = _decisao(), _ordem()
    r = _aplicar(c, dec, ordem)
    ev = executor.evento_execucao(ordem, dec, r, {"source": "brapi", "fallback": True}, "stop")
    assert ev["kind"] == "buy" and ev["tag"] == "stop" and ev["t"] == "PETR4"
    assert ev["pnl"] == -250.0 and ev["fonte"] == "brapi" and ev["fallback"] is True
    assert ev["idadeCotacaoS"] == 6 and ev["asOf"] == AS_OF.isoformat() and ev["preco"] == 37.5
    assert ev["regraId"] == "R3-PREGAO-CONTINUO" and ev["execucaoId"] == r.execucao_id
    assert ev["atrasada"] is False
    assert ev["text"] == ("Proteção simulada: PETR4 vendido (stop) a R$ 37,50."
                          " Resultado realizado: R$ -250,00.")


def test_evento_nao_executado_sem_tag_e_com_campo_estruturado():
    ev = executor.evento_nao_executado("PETR4", "stop", "sem_abertura", 37.5, None, "brapi")
    assert ev["kind"] == "warn" and "tag" not in ev
    assert ev["naoExecutado"] == {"tipo": "stop", "motivo": "sem_abertura_confiavel", "t": "PETR4",
                                  "preco": 37.5, "limite": None, "fonte": "brapi"}
    assert "Nada foi vendido" in ev["text"]


# ------------------------------------------------------------------ frases novas (D-13 estreita)
@pytest.mark.parametrize("modo", ["operador", "educacional"])
def test_frase_lado_errado_ao_salvar_d13(modo):
    c = skill_ref.push_corpo_nao_executado(modo, "stop", "lado_errado_ao_salvar",
                                           {"preco": 1234.56, "limite": None}, "fb")
    b = c.lower()
    assert "1ª cotação válida" in c and len(c) <= 110
    for proibido in ("quando foi salvo", "referência", "sempre", "permanente"):
        assert proibido not in b, c


@pytest.mark.parametrize("modo", ["operador", "educacional"])
def test_frase_falha_interna_e_sem_abertura(modo):
    f = skill_ref.push_corpo_nao_executado(modo, "alvo", "falha_interna", {"preco": 1234.56}, "fb")
    assert "falha interna" in f and len(f) <= 110
    s = skill_ref.push_corpo_nao_executado(modo, "alvo", "sem_abertura_confiavel", {"preco": 1234.56}, "fb")
    assert "abertura" in s and len(s) <= 110


# ------------------------------------------------------------------ WR-03
@pytest.mark.parametrize("preco", [None, float("nan"), float("inf"), 0, -1.0, True, "37.5"])
def test_venda_nucleo_recusa_preco_invalido_sem_tocar_estado(preco):
    pos = [{"t": "PETR4", "qty": 100, "avg": 40.0}]
    cash, hist = 1000.0, []
    with pytest.raises(ValueError, match="Preço de venda inválido"):
        store.venda_nucleo(pos, cash, hist, "PETR4", preco, 100, "stop", "automatico")
    assert pos == [{"t": "PETR4", "qty": 100, "avg": 40.0}] and cash == 1000.0 and hist == []


def test_venda_nucleo_preco_valido_inalterado():
    novas, cash, hist, pnl, ent = store.venda_nucleo(
        [{"t": "PETR4", "qty": 100, "avg": 40.0}], 1000.0, [], "PETR4", 37.5, 100, "stop",
        "automatico", data="d")
    assert novas == [] and cash == 4750.0 and pnl == -250.0 and ent["price"] == 37.5


def test_aplicar_preco_invalido_vira_falha_interna_e_reverte():
    c = _conn()
    antes = _estado(c)
    exe = _decisao().execucao
    from dataclasses import replace
    dec = _decisao(execucao=replace(exe, preco_execucao=float("nan")))
    r = _aplicar(c, dec=dec)
    assert not r.executada and r.motivo == "falha_interna"
    assert _estado(c) == antes and _n_exec(c) == 0 and not c.in_transaction


def test_sell_preco_invalido_nao_corrompe_caixa():
    c = _conn()
    antes = _estado(c)
    with pytest.raises(ValueError, match="Preço de venda inválido"):
        store.sell(c, "PETR4", float("nan"), user_id="u1")
    assert _estado(c) == antes
