"""R9-WATCHDOG puro (Fase 52, plano 04). Só o VEREDITO; push, health e log
ERROR são Fase 4 (D-16).

Medida de lacuna única: `segundos_sem_tick` também alimenta a R5 em
`decidir`, para "watchdog degradado" e "execução atrasada" nunca discordarem
com o mesmo limiar.

Divergência registrada (ADR-028): `agent.saude_laco` (quick 0.5) considera o
laço vivo até 750 s (intervalo 300 s x 2,5); o motor usa 600 s por default
(D-10, "mais de 10 min sem tick"). O limiar é parâmetro, não env.
"""
from __future__ import annotations

from datetime import datetime

from .tipos import BRT, R9_WATCHDOG, Calendario, SaudeLaco, Sessao


def segundos_sem_tick(ultimo_tick_em: datetime | None, agora: datetime,
                      calendario: Calendario) -> int | None:
    """Segundos sem tick DENTRO do contínuo; None fora dele.

    Conta de `max(ultimo_tick_em, início do contínuo do dia de agora)`: tick da
    véspera (ou ausente) não gera lacuna antes de o pregão abrir. Piso 0.
    """
    if agora.tzinfo is None:
        raise ValueError("agora deve ter fuso")
    if ultimo_tick_em is not None and ultimo_tick_em.tzinfo is None:
        raise ValueError("ultimo_tick_em deve ter fuso")
    if calendario.sessao_em(agora) is not Sessao.CONTINUO:
        return None
    base = calendario.inicio_continuo(agora.astimezone(BRT).date())
    if base is None:  # defensivo: contínuo sem início seria inconsistência do calendário
        return None
    if ultimo_tick_em is not None and ultimo_tick_em > base:
        base = ultimo_tick_em
    return max(0, int((agora - base).total_seconds()))


def avaliar_watchdog(ultimo_tick_em: datetime | None, agora: datetime,
                     calendario: Calendario, *, limiar_s: int = 600) -> SaudeLaco:
    s = segundos_sem_tick(ultimo_tick_em, agora, calendario)
    if s is None:
        return SaudeLaco("fora_do_pregao", None, limiar_s, R9_WATCHDOG, "fora_do_pregao_continuo")
    if s > limiar_s:
        return SaudeLaco("degradado", s, limiar_s, R9_WATCHDOG, f"sem_tick_ha_{s}s")
    return SaudeLaco("ok", s, limiar_s, R9_WATCHDOG, "tick_recente")


def severidade_snapshot(gravadas: int, total: int) -> str:
    """R9, 2ª metade: snapshot que grava menos do que o esperado é ERROR."""
    if gravadas < 0 or total < 0:
        raise ValueError("gravadas e total devem ser >= 0")
    return "ERROR" if gravadas < total else "INFO"
