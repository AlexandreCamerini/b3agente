"""Cão de guarda do laço (incidente 2026-12-22). Os testes de comportamento rodam
em subprocesso: o caminho de disparo encerra o processo de propósito."""
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from app import cao_de_guarda

SERVER = Path(__file__).resolve().parent.parent


def _rodar(corpo: str, timeout: float = 20):
    codigo = "import asyncio, threading, time\nfrom app import cao_de_guarda\n" + textwrap.dedent(corpo)
    t0 = time.monotonic()
    r = subprocess.run([sys.executable, "-c", codigo], cwd=SERVER, capture_output=True, text=True, timeout=timeout)
    return r, time.monotonic() - t0


@pytest.mark.parametrize("env,esperado", [
    ({}, 0.0),                                                             # local e suíte: desligado
    ({"RAILWAY_ENVIRONMENT_NAME": "production"}, 45.0),
    ({"RAILWAY_ENVIRONMENT_NAME": "production", "B3_CAO_DE_GUARDA_S": "0"}, 0.0),   # kill-switch
    ({"RAILWAY_ENVIRONMENT_NAME": "production", "B3_CAO_DE_GUARDA_S": "60"}, 60.0),
    ({"RAILWAY_ENVIRONMENT_NAME": "production", "B3_CAO_DE_GUARDA_S": "1"}, 15.0),  # piso
    ({"RAILWAY_ENVIRONMENT_NAME": "production", "B3_CAO_DE_GUARDA_S": "abc"}, 45.0),
    ({"RAILWAY_ENVIRONMENT_NAME": "production", "B3_CAO_DE_GUARDA_S": "nan"}, 45.0),
    ({"RAILWAY_ENVIRONMENT_NAME": "production", "B3_CAO_DE_GUARDA_S": "inf"}, 45.0),
    ({"B3_CAO_DE_GUARDA_S": "30"}, 30.0),
])
def test_limite(env, esperado):
    assert cao_de_guarda.limite_s(env) == esperado


def test_laco_travado_imprime_a_pilha_e_sai_com_codigo_1():
    r, dur = _rodar("""
        def trava_simulada():
            time.sleep(60)
        async def main():
            t = asyncio.create_task(cao_de_guarda.vigiar(1.0))
            await asyncio.sleep(0.2)
            trava_simulada()
        asyncio.run(main())
    """)
    assert r.returncode == 1                 # não-zero: a política ON_FAILURE religa
    assert "trava_simulada" in r.stderr      # a causa fica no log
    assert dur < 15


def test_deadlock_em_lock_tambem_dispara():
    r, _ = _rodar("""
        async def main():
            t = asyncio.create_task(cao_de_guarda.vigiar(1.0))
            await asyncio.sleep(0.2)
            trava = threading.Lock(); trava.acquire(); trava.acquire()
        asyncio.run(main())
    """)
    assert r.returncode == 1 and "Timeout" in r.stderr


def test_laco_saudavel_nao_dispara_mesmo_passando_do_limite():
    r, _ = _rodar("""
        async def main():
            t = asyncio.create_task(cao_de_guarda.vigiar(1.0))
            for _ in range(25):
                await asyncio.sleep(0.1)
            print("vivo")
        asyncio.run(main())
    """)
    assert r.returncode == 0 and "vivo" in r.stdout


def test_cancelar_desarma():
    r, _ = _rodar("""
        async def main():
            t = asyncio.create_task(cao_de_guarda.vigiar(1.0))
            await asyncio.sleep(0.2)
            t.cancel()
            await asyncio.gather(t, return_exceptions=True)
            time.sleep(2)
            print("fim")
        asyncio.run(main())
    """)
    assert r.returncode == 0 and "fim" in r.stdout


def test_startup_liga_o_cao_so_com_limite_positivo():
    """Guardião de fonte: o gancho vive no startup e respeita o desligamento."""
    fonte = (SERVER / "app" / "main.py").read_text(encoding="utf-8")
    startup = fonte.split("async def _start_agent_scheduler():", 1)[1].split("\n# ----", 1)[0]
    assert "cao_de_guarda.limite_s()" in startup
    assert "if _limite_cao > 0:" in startup
    assert "cao_de_guarda.vigiar(_limite_cao)" in startup
