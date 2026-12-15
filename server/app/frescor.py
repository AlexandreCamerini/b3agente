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

`B3_MOTOR_MAX_IDADE_COTACAO_S` (default 1200) é lida ao vivo: válvula de
emergência sem deploy.

LIMITE = ATRASO NOMINAL + TOLERÂNCIA (decisão do Alex, 2026-12-15: "com a
arquitetura atual a cotação sempre estará atrasada, temos que mudar").
Medição em produção, 15/12 10:39–11:56 BRT (logs Railway): TODAS as cotações
do Yahoo chegam com idadeS entre 900 e 925 s (asOf ≈ agora − 15 min, o atraso
nominal da B3 em dado gratuito). Com limite 900 o motor barrava tudo
(`cotacao_atrasada`, `atrasadas=N`, `executadas=0` o dia inteiro) e stop/alvo
nunca executavam. O atraso nominal (15 min) é declarado ao usuário como "dados
atrasados 15 min" (princípio 3 do CLAUDE.md); fonte PARADA é outro caso: brapi
com asOf congelado (PETR4 asOf 10:54:30, idadeS crescendo até 2821 s) continua
barrada, pois passa de 1200 s. As regras 1 e 2 (sem_carimbo, fora do pregão
corrente) ficam intactas: o incidente RENT3 não reabre.

`B3_DEV_MERCADO_ABERTO` (só dev/staging, nunca produção) força
`in_market_hours` verdadeiro fora do horário real; com ela o carimbo real da
fonte estaria sempre "fora do pregão", então SÓ o motivo
"fora_do_pregao_corrente" é liberado (motivo "pregao_forcado_por_flag").
Carimbo ausente ou velho demais continua barrado. `B3_AFTER_MARKET` é toggle de
PRODUÇÃO e NÃO libera nada aqui: reabriria o incidente RENT3 (carimbo da
véspera às 10:05). Cotação de after-market é do mesmo dia e depois da
ABERTURA, então a regra 2 nunca a barrou.
"""
import math
import os
from datetime import datetime, timezone

from . import pregao

ATRASO_NOMINAL_S = 900   # 15 min: atraso nominal da B3 em dado gratuito
TOLERANCIA_S = 300       # folga p/ jitter de coleta; acima disso é fonte parada
MAX_IDADE_PADRAO_S = ATRASO_NOMINAL_S + TOLERANCIA_S


def _epoch_plausivel(n):
    """Epoch em SEGUNDOS entre 2001 e 2100, senão None. Revisão adversarial
    (2026-12-11): epoch em milissegundos ou lixo estourava `fromtimestamp` em
    `avaliar` (ValueError/OverflowError) e derrubava o lote inteiro de cotações."""
    try:
        if n != n or not (1_000_000_000 <= n <= 4_102_444_800):
            return None
        return int(n)
    except (TypeError, ValueError, OverflowError):
        return None


def carimbo_epoch(v):
    """Normaliza o carimbo da fonte para epoch int, ou None (fail-closed).

    int/float > 0 -> int; string só de dígitos -> int; ISO com fuso -> epoch.
    ISO SEM fuso é ambíguo -> None. bool nunca é carimbo."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return _epoch_plausivel(v)
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        if s.isdigit():
            return _epoch_plausivel(int(s))
        try:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
        if dt.tzinfo is None:
            return None
        return int(dt.timestamp())
    return None


def max_idade_s() -> int:
    """Limite de idade, lido ao vivo da env. Ausente/inválido/<=0 -> MAX_IDADE_PADRAO_S (1200)."""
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
    try:
        dt = datetime.fromtimestamp(int(as_of), tz=timezone.utc).astimezone(pregao.BRT)
    except (ValueError, OverflowError, OSError, TypeError):
        return {"ok": False, "motivo": "sem_carimbo", "idadeS": None,
                "asOf": None, "maxIdadeS": limite}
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
            # ceil: 915 s não pode virar "15 min, acima de 15 min" (contraditório).
            return (f"a cotação ({fonte_txt}) tem {math.ceil(idade / 60)} min, "
                    f"acima do limite de {round(lim / 60)} min")
        return f"a cotação ({fonte_txt}) está atrasada"
    return f"a cotação ({fonte_txt}) não é do pregão atual"
