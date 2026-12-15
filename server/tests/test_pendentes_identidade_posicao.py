"""quick 261214: identidade da posição (posicaoId, carimbos do motor) nos
caminhos de `pending_orders` — pendência registrada no 53-05/53-09-SUMMARY e no
runbook `docs/OPERACAO-motor-executor.md` (Limitações).

- Compra pendente executada nasce como em `store.buy` (53-04): posicaoId de 12
  hex e carimbo dos marcos do motor (guarda de regressão: já passa por store.buy).
- Venda pendente TOTAL tira a posição de `positions`; cancelar ou executar
  devolve a MESMA instância (posicaoId), nunca uma posição anônima ('legado'
  em executor_estado.ordem_id).
- Recompra no mesmo dia pelo caminho pendente ganha nonce novo: a chave R8 da
  nova posição difere da chave da posição vendida.
"""
import asyncio
import os
import re
import tempfile

from app import db, executor_estado, pending_orders, store

MARCOS = {"stop": 19.5, "alvo": 23.5, "gatilho": 20.0, "invalidacao": 19.6}
HEX12 = re.compile(r"^[0-9a-f]{12}$")


def _fresh():
    conn = db.connect(os.path.join(tempfile.mkdtemp(prefix="b3_pend_ident_"), "t.db"))
    store.ensure_defaults(conn)
    return conn


def _rodar(conn, preco):
    return asyncio.run(pending_orders.executar_pendentes(
        conn, None, lambda t: {"price": preco, "source": "teste"}))


def _pos(conn, t="PETR4"):
    return next((p for p in store.get(conn, "positions") if p["t"] == t), None)


def test_compra_pendente_executada_nasce_com_posicaoid_e_carimbos():
    conn = _fresh()
    pending_orders.criar_compra(conn, None, "PETR4", 100, 20.0, marcos=MARCOS)
    _rodar(conn, 20.0)
    p = _pos(conn)
    assert HEX12.match(p["posicaoId"])
    assert (p["stop"], p["alvo"]) == (19.5, 23.5)
    assert p["stopCriadaEm"] and p["alvoCriadaEm"]
    assert p["marcosOrigem"] == "motor"
    oid = executor_estado.ordem_id("u", p, "stop")
    assert ":legado:" not in oid and not oid.endswith(":sem-carimbo")


def test_compra_pendente_sem_marcos_ainda_ganha_posicaoid():
    conn = _fresh()
    pending_orders.criar_compra(conn, None, "PETR4", 100, 20.0)
    _rodar(conn, 20.0)
    p = _pos(conn)
    assert HEX12.match(p["posicaoId"])
    assert "stopCriadaEm" not in p and p["stop"] is None


def test_cancelar_venda_total_devolve_mesma_posicaoid():
    conn = _fresh()
    store.buy(conn, "PETR4", 100, 20.0, marcos={"stop": 19.5, "alvo": 23.5})
    pid = _pos(conn)["posicaoId"]
    r = pending_orders.criar_venda(conn, None, "PETR4", 100)
    assert _pos(conn) is None
    assert r["posicaoReservada"]["posicaoId"] == pid
    pending_orders.cancelar(conn, None, r["id"])
    p = _pos(conn)
    assert p["posicaoId"] == pid
    assert (p["qty"], p["avg"]) == (100, 20.0)


def test_cancelar_venda_total_restaura_marcos_e_carimbos_originais():
    """Decisão do Alex (2026-12-14): cancelar devolve a posição inteira; antes
    o cancelamento apagava stop/alvo calado. Carimbos são os ORIGINAIS (D-05:
    valor não mudou), então a chave R8 é a mesma de antes da reserva."""
    conn = _fresh()
    store.buy(conn, "PETR4", 100, 20.0, marcos={"stop": 19.5, "alvo": 23.5})
    antes = _pos(conn)
    chaves = {m: executor_estado.ordem_id("u", antes, m) for m in ("stop", "alvo")}
    r = pending_orders.criar_venda(conn, None, "PETR4", 100)
    pending_orders.cancelar(conn, None, r["id"])
    p = _pos(conn)
    assert p == antes
    for m in ("stop", "alvo"):
        assert executor_estado.ordem_id("u", p, m) == chaves[m]


def test_venda_pendente_total_executada_nao_ressuscita_marcos():
    """Na execução só a identidade volta (histórico da venda no off igual ao
    de antes); a posição sai de `positions`."""
    conn = _fresh()
    store.buy(conn, "PETR4", 100, 20.0, marcos={"stop": 19.5, "alvo": 23.5})
    pending_orders.criar_venda(conn, None, "PETR4", 100)
    _rodar(conn, 21.0)
    assert _pos(conn) is None
    venda = [h for h in store.get(conn, "history") if h.get("type") == "VENDA"]
    assert len(venda) == 1 and venda[0]["qty"] == 100


def test_venda_parcial_nao_grava_snapshot():
    conn = _fresh()
    store.buy(conn, "PETR4", 300, 20.0)
    pid = _pos(conn)["posicaoId"]
    r = pending_orders.criar_venda(conn, None, "PETR4", 100)
    assert "posicaoReservada" not in r
    pending_orders.cancelar(conn, None, r["id"])
    assert _pos(conn)["posicaoId"] == pid


def test_registro_antigo_sem_snapshot_restaura_com_nonce_novo():
    """Venda pendente criada antes deste quick (sem posicaoReservada) não volta
    anônima: ganha nonce novo."""
    conn = _fresh()
    store.buy(conn, "PETR4", 100, 20.0)
    r = pending_orders.criar_venda(conn, None, "PETR4", 100)
    lista = pending_orders.listar(conn, None)
    for o in lista:
        o.pop("posicaoReservada", None)
    pending_orders._gravar(conn, None, lista)
    pending_orders.cancelar(conn, None, r["id"])
    assert HEX12.match(_pos(conn)["posicaoId"])


def test_recompra_no_mesmo_dia_via_pendente_gera_chave_r8_distinta():
    conn = _fresh()
    # 1) compra pendente com marcos, executada
    pending_orders.criar_compra(conn, None, "PETR4", 100, 20.0, marcos=MARCOS)
    _rodar(conn, 20.0)
    p1 = _pos(conn)
    chaves_1 = {m: executor_estado.ordem_id("u", p1, m) for m in ("stop", "alvo")}
    # 2) venda pendente total, executada
    pending_orders.criar_venda(conn, None, "PETR4", 100)
    _rodar(conn, 21.0)
    assert _pos(conn) is None
    # 3) recompra pendente no mesmo dia, mesmos marcos, executada
    pending_orders.criar_compra(conn, None, "PETR4", 100, 20.0, marcos=MARCOS)
    _rodar(conn, 20.0)
    p2 = _pos(conn)
    assert HEX12.match(p2["posicaoId"]) and p2["posicaoId"] != p1["posicaoId"]
    for m in ("stop", "alvo"):
        k2 = executor_estado.ordem_id("u", p2, m)
        assert k2 != chaves_1[m]
        assert ":legado:" not in k2


def test_cancelar_venda_total_com_recompra_no_meio_mantem_identidade_da_recompra():
    """Caso de mescla: a posição da recompra é a que existe; a restauração só
    repondera o avg e não troca o posicaoId dela."""
    conn = _fresh()
    store.buy(conn, "PETR4", 100, 10.0)
    r = pending_orders.criar_venda(conn, None, "PETR4", 100)
    store.buy(conn, "PETR4", 100, 20.0)
    pid_recompra = _pos(conn)["posicaoId"]
    pending_orders.cancelar(conn, None, r["id"])
    p = _pos(conn)
    assert p["posicaoId"] == pid_recompra
    assert (p["qty"], p["avg"]) == (200, 15.0)
