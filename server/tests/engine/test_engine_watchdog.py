"""R9 watchdog puro (Fase 52, plano 04, T3). Só o veredito: push/health/log
ERROR são Fase 4 (D-16).

Divergência registrada: `agent.saude_laco` (quick 0.5) considera o laço vivo
até 750 s (300 s x 2,5); o motor usa 600 s default (D-10). Vai ao ADR-028.
"""
from datetime import datetime

import pytest

from boris_engine import BRT, CalendarioB3, R9_WATCHDOG, SaudeLaco
from boris_engine.watchdog import avaliar_watchdog, segundos_sem_tick, severidade_snapshot

CAL = CalendarioB3()


def dt(d, h, m, s=0, mes=12):
    return datetime(2026, mes, d, h, m, s, tzinfo=BRT)


T0 = dt(10, 10, 0, 0)


@pytest.mark.parametrize("agora,estado", [
    (dt(10, 10, 9, 59), "ok"),
    (dt(10, 10, 10, 0), "ok"),  # 600 s não é "mais de 10 min"
    (dt(10, 10, 10, 1), "degradado"),
    (dt(10, 12, 41, 59), "degradado"),
])
def test_t3_watchdog_com_ultimo_tick_10_00(agora, estado):
    s = avaliar_watchdog(T0, agora, CAL)
    assert isinstance(s, SaudeLaco)
    assert s.estado == estado and s.regra_id == R9_WATCHDOG and s.limiar_s == 600


def test_motivo_do_degradado_traz_os_segundos():
    s = avaliar_watchdog(T0, dt(10, 10, 10, 1), CAL)
    assert s.segundos_sem_tick == 601 and s.motivo == "sem_tick_ha_601s"


def test_sem_tick_algum_conta_do_inicio_do_continuo():
    assert avaliar_watchdog(None, dt(10, 10, 5), CAL).estado == "ok"
    assert avaliar_watchdog(None, dt(10, 10, 10, 1), CAL).estado == "degradado"
    assert segundos_sem_tick(None, dt(10, 10, 5), CAL) == 300


def test_tick_da_vespera_conta_do_inicio_do_continuo():
    s = avaliar_watchdog(dt(9, 17, 0), dt(10, 10, 5), CAL)
    assert s.estado == "ok" and s.segundos_sem_tick == 300


@pytest.mark.parametrize("agora", [dt(12, 11, 0), dt(10, 17, 56), dt(10, 9, 0), dt(25, 11, 0)])
def test_fora_do_continuo_e_fora_do_pregao(agora):
    s = avaliar_watchdog(T0, agora, CAL)
    assert (s.estado, s.segundos_sem_tick) == ("fora_do_pregao", None)
    assert segundos_sem_tick(T0, agora, CAL) is None


def test_limiar_parametrizavel():
    assert avaliar_watchdog(T0, dt(10, 10, 1, 1), CAL, limiar_s=60).estado == "degradado"
    assert avaliar_watchdog(T0, dt(10, 10, 1, 0), CAL, limiar_s=60).estado == "ok"


def test_tick_no_futuro_tem_piso_zero():
    assert segundos_sem_tick(dt(10, 10, 5), dt(10, 10, 1), CAL) == 0


def test_agora_ingenuo_levanta():
    with pytest.raises(ValueError):
        avaliar_watchdog(T0, datetime(2026, 12, 10, 10, 5), CAL)
    with pytest.raises(ValueError):
        segundos_sem_tick(datetime(2026, 12, 10, 10, 0), dt(10, 10, 5), CAL)


def test_severidade_snapshot():
    assert severidade_snapshot(0, 15) == "ERROR"
    assert severidade_snapshot(14, 15) == "ERROR"
    assert severidade_snapshot(15, 15) == "INFO"
    assert severidade_snapshot(0, 0) == "INFO"
    with pytest.raises(ValueError):
        severidade_snapshot(-1, 5)
    with pytest.raises(ValueError):
        severidade_snapshot(1, -5)
