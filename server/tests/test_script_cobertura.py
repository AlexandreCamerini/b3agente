"""Guardião do scripts/cobertura.sh (achado C-29): existe, é executável, usa
modo estrito, aceita --rapido e não define limiar de reprovação."""
import os
import pathlib
import subprocess

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "cobertura.sh"


def test_script_existe_e_e_executavel():
    assert SCRIPT.is_file()
    assert os.access(SCRIPT, os.X_OK)


def test_script_modo_estrito_e_rapido():
    txt = SCRIPT.read_text(encoding="utf-8")
    assert "set -euo pipefail" in txt
    assert "--rapido" in txt
    assert "--fail-under" not in txt  # limiar é decisão do Alex


def test_script_sintaxe_bash_valida():
    r = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
