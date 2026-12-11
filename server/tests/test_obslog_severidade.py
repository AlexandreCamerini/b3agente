"""A-01 (backlog 2026-12-10): severidade dos logs no Railway.

O handler do logger `b3` escrevia em stderr e o Railway marca toda linha de
stderr como `error`: o painel mostrava 100% dos logs como erro. O uvicorn
fazia o mesmo com o INFO de startup (`uvicorn.error` -> stderr). Guardiões:
  - nada do app nem do uvicorn sai em stderr;
  - no Railway cada linha é JSON com `level` em debug/info/warn/error;
  - o padrão [b3][cat] e o ring buffer continuam como estavam.
"""
import io
import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from app import obslog

SERVER_DIR = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _restaura_logging():
    obslog.reset()
    yield
    obslog.configurar_logging()
    obslog.reset()


def _linhas_json(buf: io.StringIO) -> list:
    return [json.loads(l) for l in buf.getvalue().splitlines() if l.strip()]


@pytest.mark.parametrize("levelno,esperado", [
    (logging.DEBUG, "debug"),
    (logging.INFO, "info"),
    (logging.WARNING, "warn"),
    (logging.ERROR, "error"),
    (logging.CRITICAL, "error"),
])
def test_mapeia_nivel_para_o_vocabulario_do_railway(levelno, esperado):
    assert obslog.railway_level(levelno) == esperado


def test_log_do_app_sai_em_json_com_o_nivel_certo():
    buf = io.StringIO()
    obslog.configurar_logging(stream=buf, formato="json")
    obslog.log("req", "GET /api/state", ip="1.2.3.4")
    obslog.log("slow", "GET /api/scan levou 3.2s", level="warn", dur="3.2")
    obslog.log("err", "explodiu", level="error")
    linhas = _linhas_json(buf)
    assert [l["level"] for l in linhas] == ["info", "warn", "error"]
    assert linhas[0]["message"] == "[b3][req] GET /api/state ip=1.2.3.4"
    assert linhas[0]["cat"] == "req" and linhas[0]["ip"] == "1.2.3.4"
    assert linhas[1]["dur"] == "3.2"
    # Uma linha por registro (o Railway só parseia JSON de linha única).
    assert buf.getvalue().count("\n") == 3


def test_extra_com_nome_reservado_nao_sobrescreve_message_nem_level():
    buf = io.StringIO()
    obslog.configurar_logging(stream=buf, formato="json")
    obslog.log("x", "ok", level="info", message="intruso", level_="y")
    linha = _linhas_json(buf)[0]
    assert linha["message"].startswith("[b3][x] ok")
    assert linha["level"] == "info"
    assert linha["x_message"] == "intruso"


def test_excecao_fica_na_mesma_linha():
    buf = io.StringIO()
    obslog.configurar_logging(stream=buf, formato="json")
    try:
        raise ValueError("quebrou\nem duas linhas")
    except ValueError:
        logging.getLogger("b3").exception("falha no tick")
    linhas = _linhas_json(buf)
    assert len(linhas) == 1
    assert linhas[0]["level"] == "error"
    assert "ValueError" in linhas[0]["exc"]


def test_info_nao_vai_para_stderr(capsys):
    obslog.configurar_logging(formato="texto")
    obslog.log("req", "GET /api/health")
    obslog.log("err", "falhou de verdade", level="error")
    cap = capsys.readouterr()
    assert cap.err == ""
    assert "INFO [b3][req] GET /api/health" in cap.out
    assert "ERROR [b3][err] falhou de verdade" in cap.out


def test_warning_de_biblioteca_sai_em_stdout_e_info_de_biblioteca_nao_polui(capsys):
    obslog.configurar_logging(formato="json")
    logging.getLogger("httpx").warning("aviso %s", "da lib")
    logging.getLogger("httpx").info("ruido")
    cap = capsys.readouterr()
    assert cap.err == ""
    linhas = [json.loads(l) for l in cap.out.splitlines() if l.strip()]
    assert [(l["logger"], l["level"], l["message"]) for l in linhas] == [("httpx", "warn", "aviso da lib")]


def test_configurar_e_idempotente():
    for _ in range(3):
        obslog.configurar_logging(formato="json")
    raiz = [h for h in logging.getLogger().handlers if getattr(h, "_b3_obslog", False)]
    assert len(raiz) == 1
    assert len(logging.getLogger("b3").handlers) == 1


def test_ring_buffer_inalterado():
    obslog.configurar_logging(stream=io.StringIO(), formato="json")
    obslog.log("req", "a", ip="1")
    obslog.log("err", "b", level="error")
    r = obslog.recent(10)
    assert [e["cat"] for e in r] == ["err", "req"]
    assert r[1]["extra"] == {"ip": "1"}
    assert obslog.stats()["porCategoria"]["err"]["error"] == 1


@pytest.mark.parametrize("env,esperado", [
    ({}, "texto"),
    ({"RAILWAY_ENVIRONMENT_NAME": "production"}, "json"),
    ({"RAILWAY_ENVIRONMENT": "staging"}, "json"),
    ({"RAILWAY_ENVIRONMENT_NAME": "production", "B3_LOG_FORMAT": "texto"}, "texto"),
    ({"B3_LOG_FORMAT": "JSON"}, "json"),
    ({"B3_LOG_FORMAT": "banana"}, "texto"),
])
def test_formato_escolhido_pelo_ambiente(env, esperado):
    assert obslog.formato_log(env) == esperado


def test_uvicorn_real_nao_escreve_em_stderr(tmp_path):
    """Integração: sobe o uvicorn de verdade (como o startCommand do Railway)
    com um app mínimo que importa o obslog e confere que o INFO de startup do
    `uvicorn.error` saiu em stdout, como JSON `info`, e nada em stderr."""
    (tmp_path / "mini_app.py").write_text(
        "from app import obslog\n"
        "obslog.log('boot', 'app importado')\n"
        "async def app(scope, receive, send):\n"
        "    if scope['type'] == 'lifespan':\n"
        "        while True:\n"
        "            m = await receive()\n"
        "            if m['type'] == 'lifespan.startup':\n"
        "                await send({'type': 'lifespan.startup.complete'})\n"
        "            elif m['type'] == 'lifespan.shutdown':\n"
        "                await send({'type': 'lifespan.shutdown.complete'})\n"
        "                return\n"
    )
    env = dict(os.environ, B3_LOG_FORMAT="json",
               PYTHONPATH=os.pathsep.join([str(SERVER_DIR), str(tmp_path)]))
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "mini_app:app", "--host", "127.0.0.1", "--port", "0"],
        cwd=str(tmp_path), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    try:
        fim = time.time() + 30
        linhas = []
        while time.time() < fim:
            linha = proc.stdout.readline()
            if not linha:
                break
            linhas.append(linha)
            if "startup complete" in linha:
                break
    finally:
        proc.terminate()
        try:
            out_rest, err = proc.communicate(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            out_rest, err = proc.communicate()
    linhas += out_rest.splitlines()
    registros = [json.loads(l) for l in linhas if l.strip().startswith("{")]
    assert err.strip() == "", f"uvicorn escreveu em stderr: {err[:500]}"
    startup = [r for r in registros if "startup complete" in r["message"]]
    assert startup and startup[0]["level"] == "info" and startup[0]["logger"] == "uvicorn.error"
    assert any(r.get("cat") == "boot" and r["level"] == "info" for r in registros)
