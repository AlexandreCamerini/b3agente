"""Frescor da cotação — R1 mínimo do Motor (quick 261211-psj, 2026-12-11).

POR QUE EXISTE: em 11/12 às 10:05:47 o ciclo vendeu 500 RENT3 a R$ 27,16, que
era o FECHAMENTO de 10/12. A cotação chegava sem carimbo e o portão do ciclo só
olhava o relógio (`pregao.in_market_hours` abre às 10:00, antes do primeiro
negócio do dia). Aqui a cotação passa a carregar a hora em que foi produzida
(`asOf`) e quem executa pergunta `avaliar(...)` antes de vender.

Módulo PURO: sem rede, sem kv, sem `agent` (evita ciclo de import). Só `os`,
`datetime` e `pregao`.

Regras de `avaliar`, em ordem:
  1. sem carimbo                         -> ok False, "sem_carimbo"
  2. carimbo de outro dia BRT ou antes
     de `pregao.ABERTURA` do dia         -> ok False, "fora_do_pregao_corrente"
  3. agora - carimbo > max_idade_s       -> ok False, "cotacao_atrasada"
  4. senão                               -> ok True

Carimbo no FUTURO (relógio torto) conta como idade 0, sem motivo novo.

`B3_MOTOR_MAX_IDADE_COTACAO_S` (default 900) é lida ao vivo: válvula de
emergência sem deploy, porque o atraso real da brapi gratuita nunca foi medido
em pregão (ADR-008).

`B3_DEV_MERCADO_ABERTO` (só dev/staging, nunca produção) força
`in_market_hours` verdadeiro fora do horário real; com ela o carimbo real da
fonte estaria sempre "fora do pregão", então SÓ o motivo
"fora_do_pregao_corrente" é liberado (motivo "pregao_forcado_por_flag").
Carimbo ausente ou velho demais continua barrado. `B3_AFTER_MARKET` é toggle de
PRODUÇÃO e NÃO libera nada aqui: reabriria o incidente RENT3 (carimbo da
véspera às 10:05). Cotação de after-market é do mesmo dia e depois da
ABERTURA, então a regra 2 nunca a barrou.
"""
import os
from datetime import datetime, timezone

from . import pregao

MAX_IDADE_PADRAO_S = 900


def carimbo_epoch(v):
    """Normaliza o carimbo da fonte para epoch int, ou None (fail-closed).

    int/float > 0 -> int; string só de dígitos -> int; ISO com fuso -> epoch.
    ISO SEM fuso é ambíguo -> None. bool nunca é carimbo."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v) if v > 0 else None
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        if s.isdigit():
            n = int(s)
            return n if n > 0 else None
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
        if dt.tzinfo is None:
            return None
        return int(dt.timestamp())
    return None


def max_idade_s() -> int:
    """Limite de idade, lido ao vivo da env. Ausente/inválido/<=0 -> 900."""
    try:
        n = int((os.environ.get("B3_MOTOR_MAX_IDADE_COTACAO_S") or "").strip())
    except ValueError:
        return MAX_IDADE_PADRAO_S
    return n if n > 0 else MAX_IDADE_PADRAO_S


def agora_brt() -> datetime:
    """Ponto único do relógio do frescor (monkeypatchável nos testes)."""
    return datetime.now(pregao.BRT)


def avaliar(as_of, agora, max_idade_s_=None) -> dict:
    """Veredito de frescor. `agora` sem fuso é tratado como BRT."""
    limite = max_idade_s() if max_idade_s_ is None else int(max_idade_s_)
    if agora.tzinfo is None:
        agora = agora.replace(tzinfo=pregao.BRT)
    agora = agora.astimezone(pregao.BRT)
    if as_of is None:
        return {"ok": False, "motivo": "sem_carimbo", "idadeS": None,
                "asOf": None, "maxIdadeS": limite}
    dt = datetime.fromtimestamp(int(as_of), tz=timezone.utc).astimezone(pregao.BRT)
    idade = max(0, int((agora - dt).total_seconds()))
    base = {"idadeS": idade, "asOf": dt.isoformat(), "maxIdadeS": limite}
    motivo = None
    if dt.date() != agora.date() or (dt.hour, dt.minute) < pregao.ABERTURA:
        motivo = "fora_do_pregao_corrente"
    elif (agora - dt).total_seconds() > limite:
        motivo = "cotacao_atrasada"
    if motivo is None:
        return {"ok": True, "motivo": None, **base}
    if motivo == "fora_do_pregao_corrente" and pregao.dev_mercado_aberto_forcado():
        return {"ok": True, "motivo": "pregao_forcado_por_flag", **base}
    return {"ok": False, "motivo": motivo, **base}


def frase(fr: dict, fonte) -> str:
    """Frase PT-BR do motivo do bloqueio (sem None, sem placeholder cru)."""
    fonte_txt = str(fonte).strip() if fonte else "fonte não informada"
    motivo = (fr or {}).get("motivo")
    if motivo == "sem_carimbo":
        return f"a fonte ({fonte_txt}) não informou o horário da cotação"
    asof = (fr or {}).get("asOf")
    quando = ""
    if asof:
        try:
            quando = datetime.fromisoformat(asof).strftime("%d/%m %H:%M")
        except ValueError:
            quando = ""
    if motivo == "fora_do_pregao_corrente":
        if quando:
            return f"a cotação ({fonte_txt}) é de {quando}, anterior ao pregão de hoje"
        return f"a cotação ({fonte_txt}) é anterior ao pregão de hoje"
    if motivo == "cotacao_atrasada":
        idade = (fr or {}).get("idadeS")
        lim = (fr or {}).get("maxIdadeS")
        if idade is not None and lim is not None:
            return (f"a cotação ({fonte_txt}) tem {round(idade / 60)} min, "
                    f"acima do limite de {round(lim / 60)} min")
        return f"a cotação ({fonte_txt}) está atrasada"
    return f"a cotação ({fonte_txt}) não é do pregão atual"
