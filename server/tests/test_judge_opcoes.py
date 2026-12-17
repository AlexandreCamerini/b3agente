"""Guardião do judge-opcoes (D-01, backlog 2026-12-10; plano das ondas, Onda 1).

O judge é um subagente do Claude Code (`.claude/agents/judge-opcoes.md`) que
revisa diffs de mecânica de opções e de ordens e devolve APROVA ou VETA. Ele
não roda no app nem em produção. O que este arquivo trava:

1. o contrato do agente: só leitura (sem Edit/Write), formato de saída fixo,
   não lê o resumo do implementador;
2. o checklist não apodrece: toda referência `server/...py::nome` e
   `web/...` de `docs/judge/checklist-opcoes.md` existe no repositório;
3. o leitor `scripts/judge_veredito.py`: caminho feliz (APROVA válido) e
   veto (VETA declarado, APROVA com `[bloqueia]`, APROVA sem caso à mão,
   caso `confere: não`, parecer malformado).
"""
from __future__ import annotations

import ast
import importlib.util
import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
AGENTE = RAIZ / ".claude" / "agents" / "judge-opcoes.md"
CHECKLIST = RAIZ / "docs" / "judge" / "checklist-opcoes.md"
LEITOR = RAIZ / "scripts" / "judge_veredito.py"


def _leitor():
    spec = importlib.util.spec_from_file_location("judge_veredito", LEITOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _frontmatter(texto: str) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", texto, re.DOTALL)
    assert m, "agente sem frontmatter YAML"
    campos = {}
    for ln in m.group(1).splitlines():
        k, _, v = ln.partition(":")
        campos[k.strip()] = v.strip()
    return campos


# ---------------------------------------------------------------------------
# 1. contrato do agente
# ---------------------------------------------------------------------------
def test_agente_existe_com_frontmatter_e_nome():
    fm = _frontmatter(AGENTE.read_text(encoding="utf-8"))
    assert fm.get("name") == "judge-opcoes"
    assert fm.get("description"), "description é o gatilho de uso do subagente"
    assert fm.get("model"), "modelo explícito: custo do judge é decisão, não default"


def test_agente_e_so_leitura():
    """O judge não corrige o que julga. Edit/Write/NotebookEdit fora."""
    fm = _frontmatter(AGENTE.read_text(encoding="utf-8"))
    tools = {t.strip() for t in fm.get("tools", "").split(",") if t.strip()}
    assert tools, "tools explícito: sem a lista o subagente herda todas"
    assert not tools & {"Edit", "Write", "NotebookEdit", "MultiEdit"}, tools


def test_agente_fixa_formato_e_isolamento():
    corpo = AGENTE.read_text(encoding="utf-8")
    for trecho in ("VEREDITO: APROVA | VETA", "ACHADOS:", "CASOS CONFERIDOS À MÃO:",
                   "TESTES RODADOS:", "docs/judge/checklist-opcoes.md",
                   "scripts/judge_veredito.py"):
        assert trecho in corpo, trecho
    # cuidado do plano: o judge nunca lê o raciocínio do implementador
    assert "NÃO lê a descrição do PR" in corpo
    assert "Parecer sem caso à mão conta como VETA" in corpo


# ---------------------------------------------------------------------------
# 2. checklist sem referência morta
# ---------------------------------------------------------------------------
_RE_REF = re.compile(r"`((?:server|web|docs)/[\w./\-]+?)(?:::([A-Za-z_]\w*))?`")


def _nomes_de_topo(arquivo: Path) -> set[str]:
    arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
    nomes = set()
    for no in arvore.body:
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            nomes.add(no.name)
        elif isinstance(no, ast.Assign):
            nomes |= {t.id for t in no.targets if isinstance(t, ast.Name)}
        elif isinstance(no, ast.AnnAssign) and isinstance(no.target, ast.Name):
            nomes.add(no.target.id)
    return nomes


def _refs():
    return sorted(set(_RE_REF.findall(CHECKLIST.read_text(encoding="utf-8"))))


def test_checklist_tem_referencias_e_ids():
    texto = CHECKLIST.read_text(encoding="utf-8")
    assert len(_refs()) >= 40, "checklist encolheu demais: perdeu regras?"
    ids = re.findall(r"^\| ((?:OPC|ORD|DAD|PUT|LIM)-[\w-]+) \|", texto, re.MULTILINE)
    assert len(ids) == len(set(ids)), "ID de regra duplicado no checklist"
    assert len(ids) >= 30


@pytest.mark.parametrize("caminho,nome", _refs())
def test_referencia_do_checklist_existe(caminho, nome):
    alvo = RAIZ / caminho
    assert alvo.exists(), f"{caminho} citado no checklist não existe"
    if nome:
        assert alvo.suffix == ".py", f"{caminho}::{nome}: '::' só vale para .py"
        assert nome in _nomes_de_topo(alvo), (
            f"{caminho}::{nome} não existe mais — atualize docs/judge/checklist-opcoes.md")


# ---------------------------------------------------------------------------
# 3. leitor do veredito: caminho feliz e veto
# ---------------------------------------------------------------------------
_APROVA_OK = """VEREDITO: APROVA
MODO: opções
ACHADOS:
- nenhum
CASOS CONFERIDOS À MÃO:
- OPC-VNC-05 | entrada: call K=10, spot=12, qty=100, avg=0,50 | esperado: caixa −200,00, pnl −150,00 | código: caixa −200,00, pnl −150,00 | confere: sim
TESTES RODADOS:
- python -m pytest -q tests/test_opcoes_lastreadas_vencimento.py | passou 12, falhou 0
"""


def _com(texto, velho, novo):
    assert velho in texto
    return texto.replace(velho, novo)


def test_leitor_caminho_feliz_aprova():
    r = _leitor().avaliar(_APROVA_OK)
    assert r["veredito"] == "APROVA" and r["motivos"] == []


def test_leitor_veta_declarado_continua_veta():
    txt = _com(_APROVA_OK, "VEREDITO: APROVA", "VEREDITO: VETA")
    assert _leitor().avaliar(txt)["veredito"] == "VETA"


def test_leitor_aprova_com_bloqueia_vira_veta():
    txt = _com(_APROVA_OK, "- nenhum",
               "- [bloqueia] server/app/store.py:1815 | OPC-VNC-05 | credita em vez de debitar | falta teste ITM")
    r = _leitor().avaliar(txt)
    assert r["veredito"] == "VETA"
    assert any("bloqueia" in m for m in r["motivos"])


def test_leitor_ressalva_sozinha_nao_veta():
    txt = _com(_APROVA_OK, "- nenhum", "- [ressalva] server/app/agent.py:821 | DAD-01 | teste depende de rede | rodar no CI")
    assert _leitor().avaliar(txt)["veredito"] == "APROVA"


def test_leitor_aprova_sem_caso_a_mao_vira_veta():
    inicio = _APROVA_OK.index("- OPC-VNC-05")
    fim = _APROVA_OK.index("TESTES RODADOS:")
    txt = _APROVA_OK[:inicio] + _APROVA_OK[fim:]
    r = _leitor().avaliar(txt)
    assert r["veredito"] == "VETA"
    assert "nenhum caso conferido à mão" in r["motivos"]


def test_leitor_caso_que_nao_confere_vira_veta():
    txt = _com(_APROVA_OK, "confere: sim", "confere: não")
    assert _leitor().avaliar(txt)["veredito"] == "VETA"


@pytest.mark.parametrize("estrago", [
    lambda t: t.replace("VEREDITO: APROVA\n", ""),                     # sem veredito
    lambda t: t.replace("VEREDITO: APROVA", "VEREDITO: APROVA COM RESSALVAS"),
    lambda t: "VEREDITO: VETA\n" + t,                                  # dois vereditos
    lambda t: t.replace("TESTES RODADOS:", "TESTES:"),                 # seção ausente
    lambda t: "Segue meu parecer:\n" + t.replace("VEREDITO:", "Veredito:"),
])
def test_leitor_parecer_malformado(estrago):
    r = _leitor().avaliar(estrago(_APROVA_OK))
    assert r["veredito"] == "MALFORMADO", r


def test_leitor_codigos_de_saida(tmp_path, capsys):
    mod = _leitor()
    casos = {
        "APROVA": _APROVA_OK,
        "VETA": _com(_APROVA_OK, "VEREDITO: APROVA", "VEREDITO: VETA"),
        "MALFORMADO": "texto livre sem formato",
    }
    for esperado, texto in casos.items():
        p = tmp_path / f"{esperado}.txt"
        p.write_text(texto, encoding="utf-8")
        assert mod.main(["judge_veredito.py", str(p)]) == mod.SAIDA[esperado]
    assert "veredito efetivo" in capsys.readouterr().out
