"""Fase 53-11, Task 2: prova do ESCRITOR UNICO (D-03) por comportamento e por fonte.

(a) comportamento: em `on`, ciclo real com stop rompido -> `store.sell` substituida por funcao que
    levanta nao e chamada; `executor.aplicar` e chamada 1 vez e grava 1 linha em `execucoes`. Em
    `off` o mesmo cenario chama `store.sell` (1) e nao chama `aplicar`.
(b) guardiao por AST: todo sitio de store.sell/buy/sell_option/buy_option/abrir_call_coberta/
    fechar_call_coberta/comprar_put_protecao/abrir_collar/close_option_vencida/
    liquidar_lastreada_vencida em `server/app/*.py`, pela FUNCAO que o contem, comparado com a lista
    nominal LITERAL abaixo (D-04: A2..A5 e P1 continuam no legado nesta fase). `venda_nucleo(` so em
    store.sell e executor.aplicar. Falha = o sinal; a lista NAO se edita para acomodar a falha
    (o plano dono e reaberto com --gaps).
(c) ordem textual em `_run_cycle_inner`: o desvio de `on` (`continue`) vem antes de
    `pnl = store.sell(`, que continua com contagem 1 (legado atras de modo != on, nao apagado)."""
import ast
import pathlib
from collections import Counter

import pytest

from app import agent, executor, store
from tests.engine import apoio_loop as al
from tests.engine.apoio_loop import D
from tests.fonte_python import sem_comentarios

from .test_motor_ciclo_on import conn_real, kv, pos_real

APP = pathlib.Path(__file__).resolve().parents[1] / "app"

FAMILIA = ("sell", "buy", "sell_option", "buy_option", "abrir_call_coberta", "fechar_call_coberta",
           "comprar_put_protecao", "abrir_collar", "close_option_vencida",
           "liquidar_lastreada_vencida")

# Lista NOMINAL LITERAL (medida pelo planejador na HEAD 89b43e24, 2026-12-12, com aliases,
# imports por nome e nomes soltos em store.py): (modulo, funcao, nome) -> contagem. 19 chamadas.
SITIOS_ESPERADOS = Counter([
    ("agent.py", "_run_cycle_inner", "sell"),                       # A1 (so atras de modo != on)
    ("agent.py", "_avaliar_opcoes", "sell_option"),                 # A2
    ("agent.py", "_avaliar_opcoes", "close_option_vencida"),        # A3
    ("agent.py", "_avaliar_opcoes", "liquidar_lastreada_vencida"),  # A4
    ("agent.py", "_avaliar_entradas", "buy"),                       # A5
    ("pending_orders.py", "executar_pendentes", "buy"),             # P1
    ("pending_orders.py", "executar_pendentes", "sell"),            # P1
    ("main.py", "buy", "buy"),                                      # M1
    ("main.py", "sell", "sell"),                                    # M1
    ("main.py", "buy_option", "buy_option"),                        # M2
    ("main.py", "sell_option", "sell_option"),                      # M2
    ("main.py", "options_lastreada_fechar", "sell_option"),         # M2
    ("main.py", "options_curadoria_abrir_collar", "abrir_collar"),  # M3
    ("main.py", "options_lastreada_abrir", "abrir_call_coberta"),   # M3
    ("main.py", "options_lastreada_abrir", "comprar_put_protecao"),  # M3
    ("main.py", "options_lastreada_abrir_collar", "abrir_collar"),  # M3
    ("main.py", "options_lastreada_fechar", "fechar_call_coberta"),  # M3
    # S-int (revisao pos-gate rodada 1): vencimento de opcao chamado pelo A3/A4, sem caminho novo
    # de venda de acao
    ("store.py", "close_option_vencida", "sell_option"),            # S-int
    ("store.py", "liquidar_lastreada_vencida", "close_option_vencida"),  # S-int
])

SEM_SITIOS = ("executor.py", "executor_estado.py", "motor_sombra.py", "motor_insumos.py",
              "despertador.py", "calendario_pregao.py")


# ------------------------------------------------------------------ walker AST
def _aliases_de_store(arvore):
    """(nomes que resolvem para o modulo store, {nome local: nome original} importados de store)."""
    modulo, por_nome = set(), {}
    for no in ast.walk(arvore):
        if isinstance(no, ast.ImportFrom):
            base = (no.module or "")
            if no.level >= 1 and base == "" or (no.level == 0 and base == "app"):
                for a in no.names:                       # from . import store [as X] / from app import store
                    if a.name == "store":
                        modulo.add(a.asname or "store")
            elif base == "store" or base == "app.store":     # from .store import sell [as y]
                for a in no.names:
                    por_nome[a.asname or a.name] = a.name
        elif isinstance(no, ast.Import):
            for a in no.names:
                if a.name == "app.store":                  # import app.store [as X]
                    modulo.add(a.asname or "app.store")
    return modulo, por_nome


def _cadeia(no):
    """'a.b.c' de um Attribute/Name, ou None."""
    partes = []
    while isinstance(no, ast.Attribute):
        partes.append(no.attr)
        no = no.value
    if isinstance(no, ast.Name):
        partes.append(no.id)
        return ".".join(reversed(partes))
    return None


def _funcao_envolvente(arvore):
    pais = {}
    for pai in ast.walk(arvore):
        for filho in ast.iter_child_nodes(pai):
            pais[filho] = pai
    def de(no):
        while no in pais:
            no = pais[no]
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return no.name
        return "<modulo>"
    return de


def achar_sitios(fonte: str, modulo: str, familia=FAMILIA) -> list:
    """Sitios (modulo, funcao, nome ORIGINAL) das chamadas a nomes da `familia` que resolvem para o
    modulo store: `store.x(`, alias de store, `app.store.x(`, nome importado de store (contado pelo
    nome original) e, dentro de store.py, o nome solto."""
    arvore = ast.parse(fonte)
    mod_alias, por_nome = _aliases_de_store(arvore)
    mod_alias = mod_alias | ({"store"} if modulo != "store.py" else set())
    envolvente = _funcao_envolvente(arvore)
    out = []
    for no in ast.walk(arvore):
        if not isinstance(no, ast.Call):
            continue
        f = no.func
        nome = None
        if isinstance(f, ast.Attribute) and f.attr in familia:
            if _cadeia(f.value) in mod_alias:
                nome = f.attr
        elif isinstance(f, ast.Name):
            if f.id in por_nome and por_nome[f.id] in familia:
                nome = por_nome[f.id]
            elif modulo == "store.py" and f.id in familia:
                nome = f.id
        if nome:
            out.append((modulo, envolvente(no), nome))
    return out


def achar_venda_nucleo(fonte: str, modulo: str) -> list:
    """Chamadas a `store.venda_nucleo(` (qualquer alias) ou `venda_nucleo(` solto."""
    arvore = ast.parse(fonte)
    mod_alias, por_nome = _aliases_de_store(arvore)
    mod_alias = mod_alias | {"store"}
    envolvente = _funcao_envolvente(arvore)
    out = []
    for no in ast.walk(arvore):
        if not isinstance(no, ast.Call):
            continue
        f = no.func
        if isinstance(f, ast.Attribute) and f.attr == "venda_nucleo" and _cadeia(f.value) in mod_alias:
            out.append((modulo, envolvente(no)))
        elif isinstance(f, ast.Name) and (f.id == "venda_nucleo" or por_nome.get(f.id) == "venda_nucleo"):
            out.append((modulo, envolvente(no)))
    return out


def sitios_do_app(familia=FAMILIA) -> Counter:
    c = Counter()
    for arq in sorted(APP.glob("*.py")):
        c.update(achar_sitios(arq.read_text(encoding="utf-8"), arq.name, familia))
    return c


# ------------------------------------------------------------------ (b) guardiao nominal
def test_sitios_de_escrita_sao_exatamente_os_19_nominais():
    achados = sitios_do_app()
    assert sum(SITIOS_ESPERADOS.values()) == 19
    a_mais = achados - SITIOS_ESPERADOS
    a_menos = SITIOS_ESPERADOS - achados
    assert not a_mais and not a_menos, (
        f"sitios de escrita da carteira divergem da lista nominal.\n  NOVOS (a mais): {sorted(a_mais.items())}\n"
        f"  FALTANTES (a menos): {sorted(a_menos.items())}")


def test_executor_e_modulos_do_motor_nao_tem_nenhum_sitio():
    for nome in SEM_SITIOS:
        arq = APP / nome
        assert arq.exists(), nome
        assert achar_sitios(arq.read_text(encoding="utf-8"), nome) == [], nome


def test_a2_a5_e_p1_ficam_no_legado_nesta_fase():
    """D-04: os caminhos que continuam no legado estao NA LISTA (excecoes nominais)."""
    for t in (("agent.py", "_avaliar_opcoes", "sell_option"), ("agent.py", "_avaliar_opcoes", "close_option_vencida"),
              ("agent.py", "_avaliar_opcoes", "liquidar_lastreada_vencida"),
              ("agent.py", "_avaliar_entradas", "buy"), ("pending_orders.py", "executar_pendentes", "buy"),
              ("pending_orders.py", "executar_pendentes", "sell")):
        assert SITIOS_ESPERADOS[t] == 1, t


def test_venda_nucleo_so_em_store_sell_e_executor_aplicar():
    achados = []
    for arq in sorted(APP.glob("*.py")):
        achados += achar_venda_nucleo(arq.read_text(encoding="utf-8"), arq.name)
    assert sorted(achados) == [("executor.py", "aplicar"), ("store.py", "sell")], achados


# ---- testes sinteticos: o guardiao DETECTA cada forma (nao e vacuo)
def test_sintetico_sitio_novo_com_store_sell_e_detectado():
    fonte = "from . import store\n\ndef nova_rota():\n    store.sell(1, 'X', 1.0)\n"
    assert achar_sitios(fonte, "novo.py") == [("novo.py", "nova_rota", "sell")]
    assert Counter(achar_sitios(fonte, "novo.py")) - SITIOS_ESPERADOS, "sitio fora da lista nao falharia"


def test_sintetico_alias_de_import_from_ponto():
    fonte = "from . import store as s\n\ndef vende():\n    s.sell(1, 'X', 1.0)\n"
    assert achar_sitios(fonte, "x.py") == [("x.py", "vende", "sell")]


def test_sintetico_alias_import_app_store():
    fonte = "import app.store as loja\n\ndef vende():\n    loja.buy(1, 'X', 1.0)\n"
    assert achar_sitios(fonte, "x.py") == [("x.py", "vende", "buy")]
    fonte2 = "import app.store\n\ndef vende():\n    app.store.sell(1, 'X', 1.0)\n"
    assert achar_sitios(fonte2, "x.py") == [("x.py", "vende", "sell")]


def test_sintetico_import_por_nome_conta_pelo_nome_original():
    fonte = "from .store import sell as vender\n\ndef vende():\n    vender(1, 'X', 1.0)\n"
    assert achar_sitios(fonte, "x.py") == [("x.py", "vende", "sell")]
    fonte2 = "from app.store import abrir_collar\n\nasync def f():\n    abrir_collar(1)\n"
    assert achar_sitios(fonte2, "x.py") == [("x.py", "f", "abrir_collar")]


def test_sintetico_nome_solto_dentro_de_store_py():
    fonte = "def outra():\n    return sell_option(1)\n\ndef sell_option(x):\n    return x\n"
    assert achar_sitios(fonte, "store.py") == [("store.py", "outra", "sell_option")]
    assert achar_sitios(fonte, "agent.py") == [], "nome solto fora de store.py sem import nao conta"


def test_sintetico_rota_chamada_sell_sem_import_de_store_nao_conta():
    fonte = "from fastapi import APIRouter\n\ndef sell():\n    return sell\n\ndef usa():\n    sell()\n    buy()\n"
    assert achar_sitios(fonte, "main.py") == []


def test_sintetico_venda_nucleo_em_outra_funcao_e_detectada():
    fonte = "from . import store\n\ndef intrusa():\n    return store.venda_nucleo([], 0, [], 'X', 1.0, 1, 'm')\n"
    assert achar_venda_nucleo(fonte, "x.py") == [("x.py", "intrusa")]
    solto = "from .store import venda_nucleo\n\ndef intrusa():\n    venda_nucleo()\n"
    assert achar_venda_nucleo(solto, "x.py") == [("x.py", "intrusa")]
    assert Counter(achar_venda_nucleo(fonte, "x.py")) != Counter([("executor.py", "aplicar"), ("store.py", "sell")])


# ------------------------------------------------------------------ (c) ordem textual
def _corpo_run_cycle_inner():
    fonte = sem_comentarios((APP / "agent.py").read_text(encoding="utf-8"))
    ini = fonte.index("def _run_cycle_inner")
    prox = fonte.find("\nasync def ", ini + 10)
    prox2 = fonte.find("\ndef ", ini + 10)
    fim = min(x for x in (prox, prox2) if x != -1)
    return fonte[ini:fim]


def test_desvio_de_on_vem_antes_do_pnl_store_sell_e_a_venda_legada_nao_foi_apagada():
    corpo = _corpo_run_cycle_inner()
    assert corpo.count("pnl = store.sell(") == 1, "legado atras de modo != on, NAO apagado"
    i_sell = corpo.index("pnl = store.sell(")
    desvios = [i for i in range(len(corpo)) if corpo.startswith('if _modo == "on":', i)]
    assert desvios, 'desvio `if _modo == "on":` ausente'
    # o desvio de on que termina em `continue` antes da venda legada
    anteriores = [i for i in desvios if i < i_sell]
    assert anteriores, "o desvio de on tem de vir ANTES de `pnl = store.sell(`"
    trecho = corpo[anteriores[-1]:i_sell]
    assert "continue" in trecho, "o desvio de on tem de terminar em `continue` antes da venda legada"


# ------------------------------------------------------------------ (a) comportamento
@pytest.fixture(autouse=True)
def _limpo(monkeypatch):
    al.preparar_ambiente(monkeypatch)
    yield
    al.zerar_processo()


def _cenario_stop_rompido(monkeypatch, modo):
    c = conn_real([pos_real(t="PETR4", stop=38.0, alvo=50.0, qty=100, avg=40.0)])
    inst = D(13, 0, 10)
    spec = dict(price=37.5, as_of=D(13, 0, 4), open=38.1, low=37.5, high=38.2)
    g = al.getter_de_ticks(inst, {"PETR4": spec})
    al.semear_ultimo_tick(c, D(12, 57, 10))
    return c, inst, g


def test_on_stop_rompido_vende_so_por_executor_aplicar(monkeypatch):
    c, inst, g = _cenario_stop_rompido(monkeypatch, "on")

    def proibida(*a, **k):
        raise AssertionError("store.sell chamada fora de executor.aplicar")
    monkeypatch.setattr(store, "sell", proibida)
    chamadas = []
    original = executor.aplicar

    def espiao(*a, **k):
        chamadas.append(1)
        return original(*a, **k)
    monkeypatch.setattr(executor, "aplicar", espiao)
    r = al.rodar_tick(c, inst, g, monkeypatch, modo="on")
    assert len(chamadas) == 1, "executor.aplicar chamada exatamente 1 vez"
    assert r["executed"] == 1 and al.n_execucoes(c) == 1
    assert kv(c, "positions") == []


def test_off_stop_rompido_chama_store_sell_e_nao_chama_aplicar(monkeypatch):
    c, inst, g = _cenario_stop_rompido(monkeypatch, "off")
    vendas = []
    original = store.sell

    def espiao_sell(*a, **k):
        vendas.append(1)
        return original(*a, **k)
    monkeypatch.setattr(store, "sell", espiao_sell)
    monkeypatch.setattr(executor, "aplicar",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("aplicar chamada em off")))
    r = al.rodar_tick(c, inst, g, monkeypatch, modo="off")
    assert len(vendas) == 1 and r["executed"] == 1
    assert al.n_execucoes(c) == 0, "off nao grava em execucoes"
