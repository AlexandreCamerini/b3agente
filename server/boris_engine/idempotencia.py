"""R8 — chave de idempotência (R8-IDEMPOTENCIA, D-09).

Fonte: Nautilus 8 / LEAN 8 (um fill por ordem). Por quê: o laço repete o mesmo
tick (retry, sobreposição de ciclos); a chave é função só de
(ordem, data do pregão BRT, regra), nunca do timestamp do tick nem de `hash()`
(que é aleatório por processo), então dois processos chegam à mesma chave.
"""
from __future__ import annotations

import hashlib
from datetime import date


def chave_idempotencia(ordem_id: str, data_pregao: date, regra_id: str) -> str:
    """sha256 hex de "ordem_id|AAAA-MM-DD|regra_id" (estável entre processos)."""
    bruto = "|".join([ordem_id, data_pregao.isoformat(), regra_id])
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()
