#!/usr/bin/env python3
"""Leitor do parecer do subagente judge-opcoes (D-01, backlog 2026-12-10).

Lê o parecer (arquivo ou stdin) e decide o veredito EFETIVO aplicando as
regras do formato que `.claude/agents/judge-opcoes.md` fixa. O judge pode
escrever APROVA e se contradizer; este leitor não confia no rótulo:

- APROVA com qualquer achado `[bloqueia]` vira VETA;
- APROVA sem caso conferido à mão, ou com caso `confere: não`, vira VETA;
- parecer sem as seções obrigatórias ou sem VEREDITO único é MALFORMADO,
  e quem chama trata malformado como VETA.

Códigos de saída: 0 = APROVA, 1 = VETA, 2 = MALFORMADO.

Uso: python3 scripts/judge_veredito.py parecer.txt
     ... | python3 scripts/judge_veredito.py -

Puro e só stdlib: não chama LLM, rede nem o repositório. Serve de gate
mecânico (orquestrador da onda, CI futuro) em cima do texto do judge.
"""
from __future__ import annotations

import re
import sys

APROVA, VETA, MALFORMADO = "APROVA", "VETA", "MALFORMADO"
SAIDA = {APROVA: 0, VETA: 1, MALFORMADO: 2}

_SECOES = ("ACHADOS:", "CASOS CONFERIDOS À MÃO:", "TESTES RODADOS:")
_RE_VEREDITO = re.compile(r"^\s*VEREDITO:\s*(\S.*?)\s*$", re.MULTILINE)
_RE_CONFERE = re.compile(r"confere:\s*(sim|n[ãa]o)\b", re.IGNORECASE)


def _secao(texto: str, titulo: str) -> list[str]:
    """Itens `- …` sob `titulo` até a próxima seção conhecida."""
    linhas = texto.splitlines()
    itens, dentro = [], False
    for ln in linhas:
        s = ln.strip()
        if s == titulo:
            dentro = True
            continue
        if dentro and (s in _SECOES or s.startswith(("VEREDITO:", "MODO:"))):
            break
        if dentro and s.startswith("- "):
            itens.append(s[2:].strip())
    return itens


def avaliar(texto: str) -> dict:
    """Devolve {'veredito', 'declarado', 'motivos'}; nunca levanta."""
    texto = (texto or "").replace("\r\n", "\n")
    vereditos = _RE_VEREDITO.findall(texto)
    if len(vereditos) != 1:
        return {"veredito": MALFORMADO, "declarado": None,
                "motivos": [f"esperado 1 linha VEREDITO, achei {len(vereditos)}"]}
    declarado = vereditos[0].strip()
    if declarado not in (APROVA, VETA):
        return {"veredito": MALFORMADO, "declarado": declarado,
                "motivos": [f"VEREDITO deve ser APROVA ou VETA, veio {declarado!r}"]}
    faltando = [s for s in _SECOES if s not in [l.strip() for l in texto.splitlines()]]
    if faltando:
        return {"veredito": MALFORMADO, "declarado": declarado,
                "motivos": [f"seção ausente: {s}" for s in faltando]}

    achados = _secao(texto, "ACHADOS:")
    casos = [c for c in _secao(texto, "CASOS CONFERIDOS À MÃO:") if c.lower() != "nenhum"]
    bloqueios = [a for a in achados if a.lower().startswith("[bloqueia]")]

    motivos = []
    if bloqueios:
        motivos.append(f"{len(bloqueios)} achado(s) [bloqueia]")
    if not casos:
        motivos.append("nenhum caso conferido à mão")
    sem_confere = [c for c in casos if not _RE_CONFERE.search(c)]
    if sem_confere:
        motivos.append(f"{len(sem_confere)} caso(s) sem 'confere: sim|não'")
    nao_confere = [c for c in casos if (m := _RE_CONFERE.search(c)) and m.group(1).lower() != "sim"]
    if nao_confere:
        motivos.append(f"{len(nao_confere)} caso(s) com 'confere: não'")

    if declarado == VETA:
        return {"veredito": VETA, "declarado": declarado, "motivos": motivos or ["judge vetou"]}
    if motivos:
        return {"veredito": VETA, "declarado": declarado,
                "motivos": ["APROVA inconsistente com o formato"] + motivos}
    return {"veredito": APROVA, "declarado": declarado, "motivos": []}


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[0], file=sys.stderr)
        print("uso: judge_veredito.py <parecer.txt | ->", file=sys.stderr)
        return SAIDA[MALFORMADO]
    texto = sys.stdin.read() if argv[1] == "-" else open(argv[1], encoding="utf-8").read()
    r = avaliar(texto)
    print(f"veredito efetivo: {r['veredito']} (declarado: {r['declarado']})")
    for m in r["motivos"]:
        print(f"  - {m}")
    return SAIDA[r["veredito"]]


if __name__ == "__main__":
    sys.exit(main(sys.argv))
