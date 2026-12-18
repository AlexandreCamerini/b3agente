"""53-REVIEW IN-01: retenção da trilha `execucoes_sombra` (purga por criado_em)."""
import os
import tempfile
from datetime import datetime, timedelta, timezone

import pytest

from app import db, motor_sombra as ms

BRT = timezone(timedelta(hours=-3))
AGORA = datetime(2026, 12, 18, 10, 5, tzinfo=BRT)


@pytest.fixture
def conn(monkeypatch):
    monkeypatch.delenv("B3_SOMBRA_RETENCAO_DIAS", raising=False)
    monkeypatch.setattr(ms, "_PURGA_DIA", "")
    with tempfile.TemporaryDirectory() as d:
        c = db.connect(os.path.join(d, "t.db"))
        db.init_db(c)
        yield c
        c.close()


def _iso(dias_atras):
    return (AGORA.astimezone(timezone.utc) - timedelta(days=dias_atras)).replace(microsecond=0).isoformat()


def _seed(c, dias_atras, ordem):
    db.inserir_sombra(c, {"user_id": "u", "ticker": "PETR4", "ordem_id": ordem,
                          "divergente": 0, "criado_em": _iso(dias_atras)})


def _ordens(c):
    return sorted(r[0] for r in c.execute("SELECT ordem_id FROM execucoes_sombra"))


def _linha(ordem):
    return {"ticker": "VALE3", "ordem_id": ordem, "tipo_marco": "stop", "divergente": False,
            "rotulos": []}


def test_purga_remove_antigas_e_preserva_recentes(conn):
    _seed(conn, 31, "velha")
    _seed(conn, 45, "velha2")
    _seed(conn, 29, "recente")
    _seed(conn, 0, "hoje")
    assert db.purgar_sombra(conn, 30, AGORA) == 2
    assert _ordens(conn) == ["hoje", "recente"]


def test_registrar_purga_na_primeira_escrita_do_dia(conn):
    _seed(conn, 40, "velha")
    _seed(conn, 1, "recente")
    ms.registrar(conn, "u", [_linha("nova")], AGORA)
    assert _ordens(conn) == ["nova", "recente"]


def test_purga_so_uma_vez_por_dia_brt(conn):
    ms.registrar(conn, "u", [_linha("a")], AGORA)
    _seed(conn, 40, "velha_depois")  # surgiu após a purga do dia
    ms.registrar(conn, "u", [_linha("b")], AGORA + timedelta(minutes=15))
    assert "velha_depois" in _ordens(conn)  # mesmo dia: não purgou de novo
    ms.registrar(conn, "u", [_linha("c")], AGORA + timedelta(days=1))
    assert "velha_depois" not in _ordens(conn)  # dia seguinte: purgou


def test_sem_linhas_nao_purga_nem_consome_o_dia(conn):
    _seed(conn, 40, "velha")
    ms.registrar(conn, "u", [], AGORA)
    assert _ordens(conn) == ["velha"]
    assert ms._PURGA_DIA == ""


def test_purga_idempotente(conn):
    _seed(conn, 40, "velha")
    assert db.purgar_sombra(conn, 30, AGORA) == 1
    assert db.purgar_sombra(conn, 30, AGORA) == 0


@pytest.mark.parametrize("valor", ["abc", "", "0", "-5", "1.5", "  "])
def test_env_invalida_cai_no_default(monkeypatch, valor):
    monkeypatch.setenv("B3_SOMBRA_RETENCAO_DIAS", valor)
    assert ms.retencao_dias() == ms.RETENCAO_SOMBRA_DIAS_PADRAO == 30


def test_env_valida_e_respeitada(conn, monkeypatch):
    monkeypatch.setenv("B3_SOMBRA_RETENCAO_DIAS", "7")
    assert ms.retencao_dias() == 7
    _seed(conn, 10, "dez_dias")
    _seed(conn, 3, "tres_dias")
    ms.registrar(conn, "u", [_linha("n")], AGORA)
    assert _ordens(conn) == ["n", "tres_dias"]


def test_falha_na_purga_nao_propaga_e_nao_marca_o_dia(conn, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(db, "purgar_sombra", boom)
    assert ms.registrar(conn, "u", [_linha("n")], AGORA) is True
    assert ms._PURGA_DIA == ""
    assert _ordens(conn) == ["n"]
