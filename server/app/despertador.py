"""Fase 53 (D-06): despertador do laço do Operador.

Em `B3_MOTOR_EXECUTOR=on` as rotas HTTP (/api/cycle, run-now, ciclo imediato
de buy/sell, PUT /api/position) NÃO executam: só pedem ao `scheduler_loop`
que acorde e rode a passada rápida do escopo. Este módulo é o ponto de
encontro entre as threads das rotas e o laço, sem que um importe o outro
(não importa `agent` nem `main`).

O `asyncio.Event` é criado DENTRO de `scheduler_loop` e entregue por
`registrar(loop, evento)`: no Python 3.12 o Event liga ao loop no primeiro
`wait`, então nunca nasce no import do módulo.

Estado de módulo:
- `_PEDIDOS`: escopo -> (origem mais recente, instante monotônico do pedido
  mais antigo). Pedidos repetidos do mesmo escopo coalescem.
- `_LOCK`: handlers síncronos rodam no threadpool; todo acesso é sob lock.
"""
from __future__ import annotations

import threading
import time
from typing import Optional

from . import obslog

ANON = "__anon__"

_LOCK = threading.Lock()
_PEDIDOS: dict = {}
_LOOP = None
_EVENTO = None


def _chave(escopo: Optional[str]) -> str:
    return escopo or ANON


def registrar(loop, evento) -> None:
    """Chamado de dentro do scheduler (no loop). Pedido que chegou antes do
    registro (startup, reinício do laço) não pode esperar até o intervalo
    inteiro: se há pendentes, seta o evento já — set direto é seguro aqui,
    porque o chamador roda no próprio loop."""
    global _LOOP, _EVENTO
    with _LOCK:
        _LOOP = loop
        _EVENTO = evento
        if _PEDIDOS:
            evento.set()


def desregistrar() -> None:
    global _LOOP, _EVENTO
    with _LOCK:
        _LOOP = None
        _EVENTO = None


def _setar(loop, evento) -> bool:
    try:
        loop.call_soon_threadsafe(evento.set)
        return True
    except RuntimeError as e:  # loop fechado (reinício/teardown): o pedido fica na fila
        obslog.log("despertador", "loop indisponível, pedido mantido na fila", level="warn",
                   erro=str(e))
        return False


def ativo() -> bool:
    """Há laço registrado para consumir a fila? (WR-04: a rota não pode dizer
    "conferido em instantes" sem consumidor.)"""
    with _LOCK:
        return _LOOP is not None and _EVENTO is not None


def acordar(escopo: Optional[str], origem: str = "manual") -> bool:
    """Enfileira o escopo e, se há laço registrado, acorda-o. Thread-safe.
    Devolve True SÓ se há laço registrado e o evento foi acionado. Sem laço (ou laço
    fechado) o pedido fica na fila (o `registrar` seguinte seta o evento) e devolve
    False: quem chama não deve prometer execução imediata (WR-04)."""
    k = _chave(escopo)
    with _LOCK:
        anterior = _PEDIDOS.get(k)
        t0 = anterior[1] if anterior else time.monotonic()
        _PEDIDOS[k] = (origem, t0)
        loop, evento = _LOOP, _EVENTO
    if loop is not None and evento is not None:
        return _setar(loop, evento)
    return False


def drenar() -> dict:
    """Devolve {escopo: (origem, t_pedido_monotonic)} e esvazia a fila."""
    with _LOCK:
        out = dict(_PEDIDOS)
        _PEDIDOS.clear()
    return out


def reenfileirar(escopo: Optional[str], origem: str = "manual") -> None:
    """Recoloca um pedido (passada ocupada/falha) e acorda de novo."""
    acordar(escopo, origem)


def pendentes() -> set:
    with _LOCK:
        return set(_PEDIDOS)


def limpar() -> None:
    """Zera pedidos e registro (teste e fim do scheduler)."""
    global _LOOP, _EVENTO
    with _LOCK:
        _PEDIDOS.clear()
        _LOOP = None
        _EVENTO = None
