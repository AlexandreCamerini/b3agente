"""Fase 53 Plano 01 — transação do executor, tabelas execucoes/sombra."""
import sqlite3
import threading

import pytest

from app import db


@pytest.fixture
def caminho(tmp_path):
    return str(tmp_path / "t.db")


@pytest.fixture
def conn(caminho):
    c = db.connect(caminho)
    yield c
    c.close()


def _outra(caminho):
    return db.connect(caminho)


def _exec(chave="k1", uid="u1", **kw):
    base = dict(user_id=uid, chave_idempotencia=chave, ordem_id="o1", ticker="PETR4",
                lado="venda", qtd=100, preco_gatilho=10.0, hora_gatilho="2026-01-02T13:00:00-03:00",
                motivo_hora_gatilho="barra", preco_execucao=9.9,
                hora_execucao="2026-01-02T13:00:05-03:00", cotacao_as_of="2026-01-02T13:00:00-03:00",
                idade_cotacao_s=5, fonte="brapi", regra_id="stop", versao_motor="1",
                atrasada=0, modo="on")
    base.update(kw)
    return base


def test_kv_set_default_comita(conn, caminho):
    db.kv_set(conn, "a", 1)
    o = _outra(caminho)
    assert db.kv_get(o, "a") == 1
    o.close()


def test_rollback_em_excecao_reverte_as_duas(conn, caminho):
    db.kv_set(conn, "a", "velho")
    with pytest.raises(ValueError):
        with db.transacao(conn):
            db.kv_set(conn, "a", "novo", commit=False)
            db.kv_set(conn, "b", "novo", commit=False)
            raise ValueError("x")
    o = _outra(caminho)
    assert db.kv_get(o, "a") == "velho" and db.kv_get(o, "b") is None
    o.close()
    assert db.kv_get(conn, "a") == "velho"


def test_saida_normal_persiste(conn, caminho):
    with db.transacao(conn):
        db.kv_set(conn, "a", 1, commit=False)
        db.kv_set(conn, "b", 2, commit=False)
    o = _outra(caminho)
    assert (db.kv_get(o, "a"), db.kv_get(o, "b")) == (1, 2)
    o.close()


def test_recusa_transacao_alheia(conn, caminho):
    conn.execute("BEGIN IMMEDIATE")
    db.kv_set(conn, "alheia", 1, commit=False)
    with pytest.raises(RuntimeError, match="transação alheia"):
        with db.transacao(conn):
            pass
    assert conn.in_transaction  # não comitou nem reverteu a alheia
    conn.rollback()
    assert db.kv_get(conn, "alheia") is None


def test_segunda_conexao_nao_escreve_no_meio(conn, caminho):
    res = {}

    def escreve():
        o = _outra(caminho)
        o.execute("PRAGMA busy_timeout=200")
        try:
            db.kv_set(o, "z", 1)
            res["ok"] = True
        except sqlite3.OperationalError as e:
            res["erro"] = str(e)
        finally:
            o.close()

    with db.transacao(conn):
        db.kv_set(conn, "a", 1, commit=False)
        t = threading.Thread(target=escreve)
        t.start()
        t.join()
    assert "locked" in res.get("erro", "")
    assert db.kv_get(conn, "z") is None


def test_keyboardinterrupt_reverte(conn):
    with pytest.raises(KeyboardInterrupt):
        with db.transacao(conn):
            db.kv_set(conn, "a", 1, commit=False)
            raise KeyboardInterrupt()
    assert db.kv_get(conn, "a") is None
    assert not conn.in_transaction


def test_init_db_cria_tabelas_vazias_e_idempotente(conn):
    db.init_db(conn)
    for t in ("execucoes", "execucoes_sombra"):
        assert conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] == 0


def test_inserir_execucao_nao_comita_sozinho(conn):
    with pytest.raises(ValueError):
        with db.transacao(conn):
            assert db.inserir_execucao(conn, _exec()) >= 1
            raise ValueError("x")
    assert db.listar_execucoes(conn, "u1") == []


def test_inserir_execucao_exige_idade_e_fonte(conn):
    for campo in ("idade_cotacao_s", "fonte", "cotacao_as_of", "modo"):
        l = _exec()
        l.pop(campo)
        with pytest.raises(ValueError, match=campo):
            db.inserir_execucao(conn, l)


def test_unique_chave_por_usuario(conn):
    with db.transacao(conn):
        db.inserir_execucao(conn, _exec())
        db.inserir_execucao(conn, _exec(uid="u2"))
    with pytest.raises(sqlite3.IntegrityError):
        with db.transacao(conn):
            db.kv_set(conn, "marca", 1, commit=False)
            db.inserir_execucao(conn, _exec())
    assert db.kv_get(conn, "marca") is None  # transação inteira voltou


def test_chaves_executadas_ignora_sombra_e_outros_modos(conn):
    with db.transacao(conn):
        db.inserir_execucao(conn, _exec("on1"))
        db.inserir_execucao(conn, _exec("outro", modo="teste"))
        db.inserir_execucao(conn, _exec("de_outro_user", uid="u2"))
    db.inserir_sombra(conn, dict(user_id="u1", chave_idempotencia="so_sombra", rotulos=["a"]))
    assert db.chaves_executadas(conn, "u1") == frozenset({"on1"})


def test_sombra_comita_e_aceita_chave_repetida(conn, caminho):
    for _ in range(2):
        db.inserir_sombra(conn, dict(user_id="u1", chave_idempotencia="k", dia_pregao="2026-01-02"))
    o = _outra(caminho)
    assert o.execute("SELECT COUNT(*) FROM execucoes_sombra").fetchone()[0] == 2
    o.close()
