#!/usr/bin/env python3
"""Vigia externo do Boris+ (incidente de 2026-12-22). Só biblioteca padrão.

Lê /api/health de fora do Railway e guarda o estado numa issue do próprio repo:
  - fora do ar e sem issue aberta  -> abre UMA issue, atribuída ao dono (é o aviso);
  - fora do ar e com issue aberta  -> não faz nada (sem repetir aviso);
  - de volta e com issue aberta    -> comenta e fecha.

"Fora do ar" = três tentativas seguidas sem HTTP 200 com JSON `ok: true`, ou com
`degradado: true` (pregão aberto e laço do agente parado; ver /api/health).
Só lê o Boris. A única escrita é a issue.

O repo é público, então a issue também é: o texto traz só o tipo da falha, nunca
corpo de resposta.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

URL_PADRAO = "https://boris.semente.dev/api/health"
ETIQUETA = "boris-fora-do-ar"
TITULO = "Boris fora do ar"
TENTATIVAS = 3
ESPERA_S = 20
TIMEOUT_S = 15


def avaliar(status, corpo) -> str:
    """PURA. Devolve "" se saudável ou o motivo da falha, em texto fixo."""
    if status != 200:
        return f"HTTP {status}"
    try:
        dados = json.loads(corpo)
    except (ValueError, TypeError):
        return "resposta 200 sem JSON válido"
    if not isinstance(dados, dict) or dados.get("ok") is not True:
        return "resposta 200 sem ok=true"
    if dados.get("degradado") is True:
        return "pregão aberto e laço do agente parado (degradado)"
    return ""


def sondar(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "vigia-boris"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            return avaliar(r.status, r.read(65536))
    except urllib.error.HTTPError as e:
        return avaliar(e.code, b"")
    except Exception as e:  # noqa: BLE001 — timeout, DNS, TLS, conexão recusada
        return f"sem resposta ({type(e).__name__})"


def verificar(url: str, sonda=sondar, dormir=time.sleep) -> str:
    """Só acusa se TODAS as tentativas falharem; devolve o último motivo."""
    motivo = ""
    for i in range(TENTATIVAS):
        motivo = sonda(url)
        if not motivo:
            return ""
        if i < TENTATIVAS - 1:
            dormir(ESPERA_S)
    return motivo


def decidir(motivo: str, issue_aberta) -> str:
    """PURA. "abrir" | "fechar" | "nada"."""
    if motivo and issue_aberta is None:
        return "abrir"
    if not motivo and issue_aberta is not None:
        return "fechar"
    return "nada"


class GitHub:
    def __init__(self, repo: str, token: str, api: str):
        self.base, self.token = f"{api}/repos/{repo}", token

    def _pedir(self, metodo: str, caminho: str, dados=None):
        req = urllib.request.Request(
            self.base + caminho, method=metodo,
            data=None if dados is None else json.dumps(dados).encode(),
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                     "Content-Type": "application/json", "User-Agent": "vigia-boris"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"null")

    def issue_aberta(self):
        # `creator`: num repo público, issue de terceiro não pode calar o alerta.
        # Casa pelo título, não pela etiqueta: a API descarta etiqueta em silêncio
        # quando falta permissão, e aí cada rodada abriria uma issue nova.
        achadas = self._pedir("GET", "/issues?state=open&creator=github-actions%5Bbot%5D&per_page=100")
        return next((i["number"] for i in achadas if i.get("title") == TITULO), None)

    def abrir(self, motivo: str, dono: str):
        self._pedir("POST", "/issues", {
            "title": TITULO, "labels": [ETIQUETA], "assignees": [dono],
            "body": (f"A checagem externa falhou {TENTATIVAS} vezes seguidas. Motivo: {motivo}.\n\n"
                     "O painel do Railway pode continuar mostrando \"Online\": em 22/12/2026 mostrou por quase 25 h.\n\n"
                     "1. Abra os logs do serviço `b3agente` e veja a hora da última linha.\n"
                     "2. Se os logs pararam, faça um novo deploy (troca a réplica) ou reinicie.\n"
                     "3. Se foi em horário de pregão, confira stops e alvos das posições abertas.\n\n"
                     "Esta issue fecha sozinha quando o Boris voltar.")})

    def fechar(self, numero: int):
        self._pedir("POST", f"/issues/{numero}/comments", {"body": "O Boris voltou a responder. Fechando."})
        self._pedir("PATCH", f"/issues/{numero}", {"state": "closed"})


def main() -> int:
    motivo = verificar(os.environ.get("VIGIA_URL") or URL_PADRAO)
    gh = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"],
                os.environ.get("GITHUB_API_URL") or "https://api.github.com")
    aberta = gh.issue_aberta()
    acao = decidir(motivo, aberta)
    if acao == "abrir":
        gh.abrir(motivo, os.environ["GITHUB_REPOSITORY_OWNER"])
    elif acao == "fechar":
        gh.fechar(aberta)
    print(f"boris: {motivo or 'ok'} | issue aberta: {aberta or '-'} | acao: {acao}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
