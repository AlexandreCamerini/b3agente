"""Guardião do script de medição de restart (UAT 4, Fase 53): o autoteste embutido
(servidor falso local) tem que passar. Só lê; não toca produção."""
import pathlib
import subprocess
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]


def test_autoteste_do_script_medir_restart_railway():
    r = subprocess.run(
        [sys.executable, "-I", "scripts/medir_restart_railway.py", "--autoteste"],
        cwd=RAIZ, capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0, r.stdout + r.stderr
    assert "AUTOTESTE OK" in r.stdout
