"""Guardião AST de pureza do pacote `boris_engine` (Fase 52, D-02).

Por quê: o incidente RENT3/MGLU3 nasceu de decisão de execução dependente de
relógio global e de cotação sem carimbo. O motor recebe `relogio` e cotações
como PARÂMETRO; qualquer I/O, rede, env ou relógio global dentro do pacote
quebra a reprodutibilidade (T6/T7) e é barrado aqui.

Mais estrito que D-02 de propósito: `os` e `time` inteiros são proibidos (não só
environ/getenv/time.time/monotonic) — o motor não precisa de nenhum dos dois.
Isso também garante que limiares (900 s, 600 s, 18:00) só entram como parâmetro
com default, nunca por env. `datetime.time(18, 0)` (construtor) é permitido.
"""
import ast
from pathlib import Path

import pytest

PROIBIDOS = {"app", "httpx", "requests", "socket", "sqlite3", "asyncio",
             "urllib", "os", "time", "random", "uuid", "secrets", "subprocess"}
RELOGIO = {"now", "utcnow", "today"}


def _termina_em_datetime(no):
    if isinstance(no, ast.Name):
        return no.id in ("datetime", "date")
    if isinstance(no, ast.Attribute):
        return no.attr in ("datetime", "date")
    return False


def violacoes(fonte: str) -> list[str]:
    achados = []
    for no in ast.walk(ast.parse(fonte)):
        linha = getattr(no, "lineno", 0)
        if isinstance(no, ast.Import):
            for a in no.names:
                if a.name.split(".")[0] in PROIBIDOS:
                    achados.append(f"linha {linha}: import {a.name}")
        elif isinstance(no, ast.ImportFrom):
            if no.level == 0 and no.module and no.module.split(".")[0] in PROIBIDOS:
                achados.append(f"linha {linha}: from {no.module} import ...")
            elif no.level >= 2:
                achados.append(f"linha {linha}: import relativo acima do pacote")
        elif isinstance(no, ast.Call):
            f = no.func
            if (isinstance(f, ast.Attribute) and f.attr in RELOGIO
                    and _termina_em_datetime(f.value)):
                achados.append(f"linha {linha}: relógio global .{f.attr}()")
            elif isinstance(f, ast.Name) and f.id == "open":
                achados.append(f"linha {linha}: open()")
    return achados


POSITIVOS = [
    "import app", "from app import pregao", "from app.pregao import BRT",
    "import httpx", "import requests", "import socket", "import sqlite3",
    "import asyncio", "import urllib.request", "from urllib import parse",
    "import os", "from os import environ", "from os import getenv",
    "import time", "from time import monotonic", "import random",
    "import uuid", "import secrets", "import subprocess",
    "datetime.now()", "datetime.datetime.now()", "datetime.utcnow()",
    "datetime.today()", "date.today()", 'open("x")', "from .. import x",
]
NEGATIVOS = [
    "from datetime import datetime, date, time, timedelta, timezone",
    "time(18, 0)", "datetime(2026, 12, 11, tzinfo=BRT)",
    "from . import tipos", "from .tipos import Cotacao", "import hashlib",
    "import math",
]
RAIZ = Path(__file__).resolve().parents[2] / "boris_engine"


@pytest.mark.parametrize("trecho", POSITIVOS)
def test_detecta_padrao_proibido(trecho):
    assert violacoes(trecho), trecho


@pytest.mark.parametrize("trecho", NEGATIVOS)
def test_nao_acusa_uso_legitimo(trecho):
    assert violacoes(trecho) == [], trecho


def test_pacote_boris_engine_e_puro():
    arquivos = sorted(RAIZ.rglob("*.py"))
    assert len(arquivos) >= 2, f"varredura vácua: {arquivos}"
    for arq in arquivos:
        v = violacoes(arq.read_text(encoding="utf-8"))
        assert v == [], f"{arq.relative_to(RAIZ.parent)}: {v}"
