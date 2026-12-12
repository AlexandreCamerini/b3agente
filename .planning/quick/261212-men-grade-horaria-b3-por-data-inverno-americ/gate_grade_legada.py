"""Gate da quick 261212-men: nenhum código de server/app lê a grade LEGADA de verão.

Uso (de dentro de server/): python ../.planning/quick/261212-men-grade-horaria-b3-por-data-inverno-americ/gate_grade_legada.py
Sai 0 com "ok", 1 listando arquivo:linha:nome. Por AST: comentário e docstring não contam.

Regras:
  1. Fora de pregao.py, ninguém acessa pregao.FECHAMENTO / AFTER_INICIO / AFTER_FIM.
  2. As constantes LEGADO de verão mantidas por compatibilidade só podem ser ATRIBUÍDAS
     no próprio módulo, nunca lidas (Load) por código de app/ (no módulo ou fora dele).
"""
import ast
import pathlib
import sys

APP = pathlib.Path("app")
PREGAO_LEGADO = {"FECHAMENTO", "AFTER_INICIO", "AFTER_FIM"}
LEGADO_POR_MODULO = {
    "snapshot_diario": {"HHMM_DEFAULT", "INICIO_MIN", "FIM"},
    "dia_na_bolsa": {"HHMM_DEFAULT", "INICIO_MIN", "ESPERA_SNAPSHOT", "EOD_FINAL"},
    "brapi_budget": {"_ORCAMENTO_FIM"},
}

bad = []
for p in sorted(APP.glob("*.py")):
    arvore = ast.parse(p.read_text(encoding="utf-8"))
    mod = p.stem
    for n in ast.walk(arvore):
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name):
            base, attr = n.value.id, n.attr
            if mod != "pregao" and base in ("pregao", "_pregao") and attr in PREGAO_LEGADO:
                bad.append(f"{p}:{n.lineno}:{base}.{attr}")
            if base in LEGADO_POR_MODULO and attr in LEGADO_POR_MODULO[base]:
                bad.append(f"{p}:{n.lineno}:{base}.{attr}")
        if (isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
                and mod in LEGADO_POR_MODULO and n.id in LEGADO_POR_MODULO[mod]):
            bad.append(f"{p}:{n.lineno}:{n.id}")

if bad:
    print("grade legada ainda lida:\n  " + "\n  ".join(bad))
    sys.exit(1)
print("ok: nenhum consumidor da grade legada")
