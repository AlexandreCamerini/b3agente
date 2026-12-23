"""Vigia externo (scripts/vigia_boris.py, incidente 2026-12-22): sem rede."""
import importlib.util
import json
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("vigia_boris", RAIZ / "scripts" / "vigia_boris.py")
vigia = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vigia)

OK = json.dumps({"ok": True, "degradado": False}).encode()


@pytest.mark.parametrize("status,corpo,trecho", [
    (200, OK, ""),
    (502, b"", "HTTP 502"),                        # o que a borda devolveu no incidente
    (200, b"<html>", "sem JSON"),
    (200, b"[]", "sem ok=true"),
    (200, b'{"ok": false}', "sem ok=true"),
    (200, b'{"ok": true, "degradado": true}', "degradado"),
])
def test_avaliar(status, corpo, trecho):
    motivo = vigia.avaliar(status, corpo)
    assert (motivo == "") if trecho == "" else (trecho in motivo)


def test_uma_falha_isolada_nao_acusa():
    respostas = iter(["HTTP 502", ""])
    assert vigia.verificar("u", sonda=lambda _u: next(respostas), dormir=lambda _s: None) == ""


def test_tres_falhas_acusam_com_duas_esperas():
    esperas = []
    assert vigia.verificar("u", sonda=lambda _u: "HTTP 502", dormir=esperas.append) == "HTTP 502"
    assert esperas == [vigia.ESPERA_S] * 2


@pytest.mark.parametrize("motivo,aberta,acao", [
    ("HTTP 502", None, "abrir"), ("HTTP 502", 9, "nada"), ("", 9, "fechar"), ("", None, "nada"),
])
def test_decidir_avisa_uma_vez_por_queda(motivo, aberta, acao):
    assert vigia.decidir(motivo, aberta) == acao


def test_ciclo_completo_na_api(monkeypatch):
    chamadas = []

    def pedir(self, metodo, caminho, dados=None):
        chamadas.append((metodo, caminho.split("?")[0], dados))
        outra = {"number": 3, "title": "outra issue do bot"}
        return [outra] + ([{"number": 7, "title": vigia.TITULO}] if estado["aberta"] else []) if metodo == "GET" else {}

    estado = {"aberta": False}
    monkeypatch.setattr(vigia.GitHub, "_pedir", pedir)
    for k, v in {"GITHUB_REPOSITORY": "dono/repo", "GITHUB_TOKEN": "x", "GITHUB_REPOSITORY_OWNER": "dono"}.items():
        monkeypatch.setenv(k, v)

    monkeypatch.setattr(vigia, "verificar", lambda _u: "HTTP 502")
    assert vigia.main() == 0
    metodo, caminho, dados = chamadas[-1]
    assert (metodo, caminho) == ("POST", "/issues")
    assert dados["assignees"] == ["dono"] and dados["labels"] == [vigia.ETIQUETA]

    estado["aberta"], chamadas[:] = True, []
    assert vigia.main() == 0
    assert [c[0] for c in chamadas] == ["GET"]     # queda longa: não repete o aviso

    chamadas[:] = []
    monkeypatch.setattr(vigia, "verificar", lambda _u: "")
    assert vigia.main() == 0
    assert chamadas[-1] == ("PATCH", "/issues/7", {"state": "closed"})
