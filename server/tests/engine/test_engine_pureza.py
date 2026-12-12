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
import subprocess
import sys
from pathlib import Path

import pytest

# Revisão P-01/P-02: o guardião deixou de ser LISTA NEGRA (contornável por
# alias, import dinâmico, pathlib, io, ctypes...) e passou a LISTA BRANCA de
# imports absolutos da stdlib pura. Qualquer módulo fora dela é violação, e
# módulos internos entram só por import relativo de nível 1.
PERMITIDOS = {"__future__", "dataclasses", "enum", "datetime", "typing", "hashlib",
              "math", "bisect", "decimal", "collections", "functools", "itertools",
              "boris_engine"}
# Atributos que leem relógio, ambiente ou o sistema, MESMO sem chamada
# (`f = datetime.now; f()`, `dt.now()` com alias, `x.environ`).
ATRIBUTOS_PROIBIDOS = {"now", "utcnow", "today", "fromtimestamp", "utcfromtimestamp",
                       "time_ns", "monotonic", "perf_counter", "process_time",
                       "localtime", "gmtime", "getenv", "environ",
                       "__import__", "__builtins__", "__globals__", "__subclasses__"}
# Nomes que abrem import dinâmico, execução de texto, I/O ou reflexão.
NOMES_PROIBIDOS = {"__import__", "eval", "exec", "compile", "open", "getattr", "setattr",
                   "delattr", "globals", "locals", "vars", "input", "breakpoint",
                   "__builtins__"}


def violacoes(fonte: str) -> list[str]:
    achados = []
    for no in ast.walk(ast.parse(fonte)):
        linha = getattr(no, "lineno", 0)
        if isinstance(no, ast.Import):
            for a in no.names:
                if a.name.split(".")[0] not in PERMITIDOS:
                    achados.append(f"linha {linha}: import {a.name}")
        elif isinstance(no, ast.ImportFrom):
            if no.level == 0:
                if not no.module or no.module.split(".")[0] not in PERMITIDOS:
                    achados.append(f"linha {linha}: from {no.module} import ...")
            elif no.level >= 2:
                achados.append(f"linha {linha}: import relativo acima do pacote")
        elif isinstance(no, ast.Attribute) and no.attr in ATRIBUTOS_PROIBIDOS:
            achados.append(f"linha {linha}: atributo .{no.attr}")
        elif isinstance(no, ast.Name) and no.id in NOMES_PROIBIDOS:
            achados.append(f"linha {linha}: nome {no.id}")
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
    # P-01: alias do relógio, referência sem chamada, atributo encadeado
    "from datetime import datetime as dt\ndt.now()",
    "from datetime import datetime\nf = datetime.now\nf()",
    "import datetime as d\nx = d.datetime.now\nx()",
    "import datetime as d\nd.date.today()",
    "from datetime import datetime\ndatetime.fromtimestamp(1)",
    # P-02: import dinâmico, I/O, estado global, reflexão
    "import importlib", "import builtins", "__import__('os')", "eval('1')", "exec('x=1')",
    "compile('1', 'f', 'eval')", "getattr(__import__('os'), 'environ')",
    "import pathlib\npathlib.Path('x').read_text()", "from pathlib import Path",
    "import io", "import ctypes", "import threading", "import logging", "import json",
    "import pandas", "import shelve", "import tempfile", "import shutil", "import sys",
    "import pickle", "import re", "__import__('time').time()", "vars()", "globals()",
]
NEGATIVOS = [
    "from __future__ import annotations",
    "from datetime import datetime, date, time, timedelta, timezone",
    "time(18, 0)", "datetime(2026, 12, 11, tzinfo=BRT)",
    "from . import tipos", "from .tipos import Cotacao", "import hashlib",
    "import math", "from collections.abc import Mapping", "from dataclasses import dataclass",
    "from enum import Enum", "from typing import Protocol", "from bisect import bisect_right",
    "from decimal import Decimal", "a.time()", "datetime.combine(d, t, tzinfo=BRT)",
]
RAIZ = Path(__file__).resolve().parents[2] / "boris_engine"
TESTES = Path(__file__).resolve().parent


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


# ------------------------------------------------------------------ P-03

REDE = {"socket", "httpx", "requests", "urllib", "http", "ftplib", "smtplib",
        "aiohttp", "subprocess"}
RELOGIO_HELPER = {"now", "utcnow", "today", "time_ns", "monotonic", "perf_counter"}
HELPERS = ("apoio_fixtures.py", "apoio_replay.py", "oraculo_t7.py")


def violacoes_helper(fonte: str) -> list[str]:
    """Helpers de teste que alimentam T1-T7: sem relógio global e sem rede
    (`fromtimestamp` com valor dado é determinístico e permitido)."""
    achados = []
    for no in ast.walk(ast.parse(fonte)):
        linha = getattr(no, "lineno", 0)
        if isinstance(no, ast.Import):
            achados += [f"linha {linha}: import {a.name}" for a in no.names
                        if a.name.split(".")[0] in REDE]
        elif isinstance(no, ast.ImportFrom):
            if no.level == 0 and no.module and no.module.split(".")[0] in REDE:
                achados.append(f"linha {linha}: from {no.module} import ...")
        elif isinstance(no, ast.Attribute) and no.attr in RELOGIO_HELPER:
            achados.append(f"linha {linha}: relógio .{no.attr}")
    return achados


@pytest.mark.parametrize("trecho,esperado", [
    ("datetime.now()", True), ("from datetime import datetime as d\nd.utcnow()", True),
    ("import requests", True), ("from urllib import request", True),
    ("datetime.fromtimestamp(ts, tz=timezone.utc)", False), ("import json", False),
])
def test_guardiao_dos_helpers_nao_e_vacuo(trecho, esperado):
    assert bool(violacoes_helper(trecho)) is esperado


def test_helpers_de_teste_sao_deterministicos_e_sem_rede():
    for nome in HELPERS:
        arq = TESTES / nome
        assert arq.exists(), nome
        v = violacoes_helper(arq.read_text(encoding="utf-8"))
        assert v == [], f"{nome}: {v}"


def test_importar_boris_engine_nao_carrega_app_nem_rede_em_runtime():
    """Complementa o guardião textual: pega import indireto (import_module,
    __import__ em dependência) que a leitura da AST não vê."""
    server = RAIZ.parent
    codigo = (
        "import sys\n"
        f"sys.path.insert(0, {str(server)!r})\n"
        "import boris_engine, boris_engine.decidir\n"
        "ruins = sorted(m for m in sys.modules if m.split('.')[0] in "
        "{'app', 'httpx', 'requests', 'sqlite3', 'asyncio', 'urllib', 'socket'})\n"
        "print(','.join(ruins))\n"
    )
    r = subprocess.run([sys.executable, "-I", "-c", codigo], capture_output=True,
                       text=True, cwd=str(server), timeout=60)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "", f"módulos carregados pelo motor: {r.stdout.strip()}"
