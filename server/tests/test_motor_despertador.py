"""Fase 53 plan 07 Task 1: despertador (D-06) thread-safe e sem Event no import."""
import asyncio
import threading

import pytest

from app import despertador


@pytest.fixture(autouse=True)
def _limpo():
    despertador.limpar()
    despertador.desregistrar()
    yield
    despertador.limpar()
    despertador.desregistrar()


def test_acordar_sem_loop_enfileira():
    # NOTA 2026-12-14 (WR-04): antes assertava `is True`; o contrato mudou: sem laço registrado
    # o pedido SÓ enfileira e `acordar` devolve False (a rota não pode prometer "em instantes").
    assert despertador.acordar("u1", "imediato") is False
    assert despertador.ativo() is False
    assert despertador.pendentes() == {"u1"}
    despertador.acordar(None, "manual")
    assert despertador.pendentes() == {"u1", "__anon__"}


def test_acordar_de_outra_thread_seta_o_evento():
    async def main():
        ev = asyncio.Event()
        despertador.registrar(asyncio.get_running_loop(), ev)
        th = threading.Thread(target=despertador.acordar, args=("u1", "imediato"))
        th.start()
        await asyncio.wait_for(ev.wait(), 1)
        th.join()
        assert "u1" in despertador.pendentes()

    asyncio.run(main())


def test_drenar_coalesce_e_esvazia():
    despertador.acordar("u1", "a")
    primeiro = despertador.pendentes()
    despertador.acordar("u1", "b")
    d = despertador.drenar()
    assert set(d) == {"u1"} and primeiro == {"u1"}
    assert d["u1"][0] == "b"  # origem mais recente
    assert despertador.drenar() == {}


def test_coalescencia_mantem_pedido_mais_antigo():
    despertador.acordar("u1", "a")
    t0 = despertador._PEDIDOS["u1"][1]
    despertador.acordar("u1", "b")
    assert despertador._PEDIDOS["u1"][1] == t0


def test_reenfileirar_recoloca_e_seta_evento():
    async def main():
        ev = asyncio.Event()
        despertador.registrar(asyncio.get_running_loop(), ev)
        assert not ev.is_set()
        despertador.reenfileirar("u2", "x")
        await asyncio.wait_for(ev.wait(), 1)
        assert "u2" in despertador.pendentes()

    asyncio.run(main())


def test_dois_asyncio_run_seguidos_sem_loop_diferente():
    for _ in range(2):
        async def main():
            ev = asyncio.Event()
            despertador.registrar(asyncio.get_running_loop(), ev)
            despertador.acordar("u1")
            await asyncio.wait_for(ev.wait(), 1)
            despertador.drenar()
            despertador.desregistrar()

        asyncio.run(main())


def test_limpar_zera_tudo():
    despertador.acordar("u1")
    despertador.limpar()
    assert despertador.pendentes() == set()
    assert despertador._LOOP is None and despertador._EVENTO is None


def test_acordar_antes_de_registrar_seta_evento_no_registro():
    despertador.acordar("u1", "imediato")

    async def main():
        ev = asyncio.Event()
        despertador.registrar(asyncio.get_running_loop(), ev)
        await asyncio.wait_for(ev.wait(), 1)
        assert set(despertador.drenar()) == {"u1"}

    asyncio.run(main())


def test_registrar_sem_pendentes_nao_seta():
    async def main():
        ev = asyncio.Event()
        despertador.registrar(asyncio.get_running_loop(), ev)
        assert not ev.is_set()

    asyncio.run(main())


def test_acordar_com_loop_registrado_devolve_true_e_ativo():
    async def main():
        ev = asyncio.Event()
        despertador.registrar(asyncio.get_running_loop(), ev)
        assert despertador.ativo() is True
        assert despertador.acordar("u1", "imediato") is True
        await asyncio.wait_for(ev.wait(), 1)
    asyncio.run(main())


def test_acordar_com_loop_fechado_devolve_false_e_mantem_a_fila():
    loop = asyncio.new_event_loop()
    ev = asyncio.Event()
    despertador.registrar(loop, ev)
    loop.close()
    assert despertador.acordar("u1", "imediato") is False
    assert despertador.pendentes() == {"u1"}
