"""Regras puras R1–R4 do motor (Fase 52, plano 03). Sem I/O, sem relógio global.

Classificação usada por R2/R3/R4 (lado x tipo, D-04):
  - "stop"  = STOP_LOSS e TRAILING (o gatilho vigente): dispara quando o preço
    ATRAVESSA contra a posição (venda: último <= gatilho; compra: último >= gatilho)
    e executa no PIOR dos dois (venda: min(gatilho, último); compra: max).
  - "alvo"  = ALVO e STOP_GAIN (ordem limite): dispara quando o preço atinge o
    limite a favor e executa NO limite — nunca melhor que o limite.

Decisões de implementação:
  (a) R2 de venda executa na abertura mesmo com o último já abaixo dela, mas
      SÓ na janela da abertura (1º tick válido do dia; `decidir` decide a
      janela): a abertura é preço negociado real e é o que um stop em repouso
      receberia (LEAN `StopMarketFill`, Nautilus `process_trades_from_bar`).
      Fora da janela vale `avaliar_gap_tardio` (A3): pior entre abertura e
      último. O "nunca acima do último" de D-04 vale para R3 e gap tardio.
      Alvo nunca executa acima do último na venda (A4). A abertura só vale com
      prova de que é a do dia (A1).
  (b) Abertura ausente com disparo possível ENFILEIRA (D-03) em vez de cair na
      R3: sem a abertura não se sabe se o gap já ocorreu.
  (c) `preco_execucao` é arredondado com round(x, 2) (tick da B3 = R$ 0,01).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime

from .tipos import (
    BRT, R2_GAP, R3_CONTINUO, R4_LADO,
    Acao, Cotacao, Lado, Ordem, ResultadoValidacao, Sessao, TipoOrdem,
)

_TIPOS_STOP = (TipoOrdem.STOP_LOSS, TipoOrdem.TRAILING)
_TIPOS_ALVO = (TipoOrdem.ALVO, TipoOrdem.STOP_GAIN)


@dataclass(frozen=True)
class ResultadoRegra:
    acao: Acao
    regra_id: str
    motivo: str
    preco_execucao: float | None = None


def _preco_valido(p) -> bool:
    return (isinstance(p, (int, float)) and not isinstance(p, bool)
            and math.isfinite(p) and p > 0)


# ------------------------------------------------------------------ R1

def avaliar_frescor(cotacao: Cotacao, agora: datetime, max_idade_s: int = 900, *,
                    inicio_continuo: datetime | None = None,
                    tolerancia_futuro_s: int = 60) -> tuple[bool, str | None]:
    """R1-FRESCOR (LEAN 1b, Nautilus 1a): fail-closed. Devolve (ok, motivo).

    Ordem de checagem (o 1º defeito vence): sessao_nao_continua,
    sem_negocio_no_dia, carimbo_sem_fuso, preco_invalido,
    fora_do_pregao_corrente (outro dia BRT, ou anterior ao início do contínuo
    quando informado — leilão de pré-abertura não é negócio), cotacao_no_futuro,
    cotacao_atrasada.
    Incidente RENT3 11/12 10:05:47: cotação de 10/12 17:00 (27,16) seria
    barrada aqui. Carimbo além de `agora + tolerancia_futuro_s` (60 s) é
    recusado (revisão A8): erro de fuso (UTC rotulado BRT) desloca o carimbo
    3 h para o futuro e deixaria passar cotação velha como fresca. Diverge de
    `app.frescor`, que conta idade 0 (decisão do motor: fail-closed).
    """
    if agora.tzinfo is None:
        raise ValueError("agora deve ter fuso")
    if cotacao.sessao is not Sessao.CONTINUO:
        return False, "sessao_nao_continua"
    if not cotacao.houve_negocio_no_dia:
        return False, "sem_negocio_no_dia"
    as_of = cotacao.as_of
    if as_of is None or as_of.tzinfo is None:
        return False, "carimbo_sem_fuso"
    if not _preco_valido(cotacao.preco):
        return False, "preco_invalido"
    if as_of.astimezone(BRT).date() != agora.astimezone(BRT).date():
        return False, "fora_do_pregao_corrente"
    if inicio_continuo is not None and as_of < inicio_continuo:
        return False, "fora_do_pregao_corrente"
    idade = (agora - as_of).total_seconds()
    if idade < -tolerancia_futuro_s:
        return False, "cotacao_no_futuro"
    if idade > max_idade_s:
        return False, "cotacao_atrasada"
    return True, None


# ------------------------------------------------------------------ R2

def _cruzou(ordem: Ordem, p: float) -> bool:
    """O preço `p` já atravessou o gatilho no sentido que dispara a ordem?
    stop venda / alvo compra: p <= g ; stop compra / alvo venda: p >= g."""
    venda = ordem.lado is Lado.VENDA
    stop = ordem.tipo in _TIPOS_STOP
    return p <= ordem.gatilho if venda == stop else p >= ordem.gatilho


def _motivo_abertura_nao_confiavel(cotacao: Cotacao, candle_abertura: float | None) -> str | None:
    """A1: `abertura` não tem carimbo nem data próprios, então só vale com
    PROVA de que é a do dia: (i) confere com a abertura do 1º candle 5m do
    dia, quando o estado o traz; (ii) cai dentro de [mínima, máxima] do dia,
    quando a cotação as traz. Sem nenhuma das duas provas, ou com contradição
    em qualquer uma, não se executa nela (ENFILEIRAR). Devolve o motivo ou None."""
    ab = cotacao.abertura
    prova = False
    if candle_abertura is not None:
        if abs(ab - candle_abertura) > 0.005:
            return "abertura_inconsistente"
        prova = True
    mn, mx = cotacao.minima, cotacao.maxima
    if mn is not None or mx is not None:
        if not (_preco_valido(mn) and _preco_valido(mx)) or not (mn <= ab <= mx):
            return "abertura_inconsistente"
        prova = True
    return None if prova else "abertura_sem_prova"


def avaliar_gap_abertura(ordem: Ordem, cotacao: Cotacao, *,
                         candle_abertura: float | None = None) -> ResultadoRegra | None:
    """R2-GAP-ABERTURA (LEAN 2b, Nautilus 2a/2b): ordem armada ANTES do início
    do contínuo do dia. None = "R2 não se aplica, siga para R3".

    Stop atravessado na abertura executa NA ABERTURA (preço real), não no
    gatilho nem no fechamento da véspera. Alvo executa no limite (D-04; segue
    Nautilus 2b, diverge do LEAN 2b) e só se o último ainda estiver no limite
    ou além (A4: venda nunca acima do último negócio). Abertura ausente ou sem
    prova (A1) com disparo possível ENFILEIRA. Incidente RENT3 11/12: gatilho
    28,00, abertura 27,89 -> 27,89.

    O chamador (decidir) só usa esta função na JANELA da abertura; depois dela
    vale `avaliar_gap_tardio` (A3).
    """
    if ordem.tipo not in _TIPOS_STOP + _TIPOS_ALVO:
        return None
    stop = ordem.tipo in _TIPOS_STOP
    g = ordem.gatilho
    ab = cotacao.abertura

    if ab is None or not _preco_valido(ab):
        if _cruzou(ordem, cotacao.preco):
            return ResultadoRegra(Acao.ENFILEIRAR, R2_GAP, "sem_abertura")
        return None
    motivo_ruim = _motivo_abertura_nao_confiavel(cotacao, candle_abertura)
    if motivo_ruim is not None:
        if _cruzou(ordem, cotacao.preco):
            return ResultadoRegra(Acao.ENFILEIRAR, R2_GAP, motivo_ruim)
        return None
    if not _cruzou(ordem, ab):
        return None
    if not stop:
        # Alvo = limite: nunca melhor que o limite nem além do último negócio.
        if not _cruzou(ordem, cotacao.preco):
            return None
        return ResultadoRegra(Acao.EXECUTAR, R2_GAP, "limite_atingido_na_abertura", round(g, 2))
    return ResultadoRegra(Acao.EXECUTAR, R2_GAP, "gatilho_cruzado_na_abertura", round(ab, 2))


def avaliar_gap_tardio(ordem: Ordem, cotacao: Cotacao, *,
                       candle_abertura: float | None = None) -> ResultadoRegra | None:
    """A3/A5: stop armado antes cuja abertura JÁ atravessou o gatilho, mas que
    só é avaliado fora da janela da abertura (R1 falhou, laço parado). Executar
    na abertura seria vender acima do mercado de agora: o preço é o PIOR entre
    a abertura e o último (venda: min; compra: max), no 1º tick válido.
    None = não se aplica (alvo, abertura sem prova ou gatilho não cruzado na
    abertura); a R3 segue.
    """
    if ordem.tipo not in _TIPOS_STOP:
        return None
    ab = cotacao.abertura
    if ab is None or not _preco_valido(ab) or not _preco_valido(cotacao.preco):
        return None
    if _motivo_abertura_nao_confiavel(cotacao, candle_abertura) is not None:
        return None
    if not _cruzou(ordem, ab):
        return None
    venda = ordem.lado is Lado.VENDA
    preco = min(ab, cotacao.preco) if venda else max(ab, cotacao.preco)
    return ResultadoRegra(Acao.EXECUTAR, R3_CONTINUO, "gap_da_abertura_executado_a_mercado",
                          round(preco, 2))


# ------------------------------------------------------------------ R3

def avaliar_continuo(ordem: Ordem, cotacao: Cotacao) -> ResultadoRegra:
    """R3-PREGAO-CONTINUO (LEAN 1b/3, Nautilus 3a): no contínuo, stop de venda
    executa a min(gatilho, último), stop de compra a max(gatilho, último), alvo
    no limite — nunca melhor que o mercado (D-04). Incidente MGLU3 04/12: stop
    9,70 com último 9,68 executa a 9,68, nunca a 9,85.
    """
    nada = ResultadoRegra(Acao.NADA, R3_CONTINUO, "gatilho_nao_atingido")
    if ordem.tipo not in _TIPOS_STOP + _TIPOS_ALVO:
        return ResultadoRegra(Acao.NADA, R3_CONTINUO, "tipo_nao_avaliado_no_continuo")
    venda = ordem.lado is Lado.VENDA
    stop = ordem.tipo in _TIPOS_STOP
    g, u = ordem.gatilho, cotacao.preco
    if venda == stop:  # stop de venda ou alvo de compra: dispara com u <= g
        if not u <= g:
            return nada
        preco = min(g, u) if stop else g
    else:  # stop de compra ou alvo de venda: dispara com u >= g
        if not u >= g:
            return nada
        preco = max(g, u) if stop else g
    return ResultadoRegra(Acao.EXECUTAR, R3_CONTINUO, "gatilho_atingido", round(preco, 2))


# ------------------------------------------------------------------ R4

def validar_ordem_ao_salvar(ordem: Ordem, cotacao: Cotacao, agora: datetime, *,
                            max_idade_s: int = 900,
                            inicio_continuo: datetime | None = None) -> ResultadoValidacao:
    """R4-LADO-ERRADO (LEAN 4, Nautilus 4a): recusa ao SALVAR o gatilho que já
    estaria disparado (stop de venda >= mercado, stop de compra <= mercado,
    alvo de venda <= mercado, alvo de compra >= mercado). Devolve
    ResultadoValidacao, nunca Decisao: R4 não vira execução implícita (D-05).
    Incidente MGLU3 04/12: stop de venda 9,85 com mercado 9,75.

    Revisão A9: a validação só vale contra cotação VÁLIDA (R1, `avaliar_frescor`
    com `agora`): cotação velha, fechada, sem negócio, de outro dia, no futuro
    ou com preço NaN/0/None não prova o lado do mercado e aceitar o stop contra
    ela é a "execução implícita" que a R4 proíbe. Sem cotação válida devolve
    recusa 409 `sem_cotacao_valida_para_validar:<motivo>` (nunca ok). Limitação
    para a Fase 2: à noite/fim de semana não se salva stop (a rota deve mostrar
    o estado "mercado fechado" em vez de tentar validar).
    """
    def recusa(motivo: str, sugestao: str) -> ResultadoValidacao:
        return ResultadoValidacao(False, 422, R4_LADO, motivo, sugestao, cotacao.as_of)

    ok = ResultadoValidacao(True, None, R4_LADO, None, None, cotacao.as_of)
    if ordem.tipo not in _TIPOS_STOP + _TIPOS_ALVO:
        return ok
    valida, motivo_r1 = avaliar_frescor(cotacao, agora, max_idade_s,
                                        inicio_continuo=inicio_continuo)
    if not valida:
        return ResultadoValidacao(
            False, 409, R4_LADO, f"sem_cotacao_valida_para_validar:{motivo_r1}",
            "Sem cotação válida e recente não dá para conferir o gatilho; "
            "aguarde o pregão contínuo com dados atualizados.", cotacao.as_of)
    g, u = ordem.gatilho, cotacao.preco
    venda = ordem.lado is Lado.VENDA
    if ordem.tipo in _TIPOS_STOP:
        if venda and g >= u:
            return recusa("stop_de_venda_acima_do_mercado",
                          "O stop de venda precisa ficar abaixo do preço atual; para sair agora, use vender a mercado.")
        if not venda and g <= u:
            return recusa("stop_de_compra_abaixo_do_mercado",
                          "O stop de compra precisa ficar acima do preço atual; para entrar agora, use comprar a mercado.")
    else:
        if venda and g <= u:
            return recusa("alvo_de_venda_abaixo_do_mercado",
                          "O alvo de venda precisa ficar acima do preço atual; para sair agora, use vender a mercado.")
        if not venda and g >= u:
            return recusa("alvo_de_compra_acima_do_mercado",
                          "O alvo de compra precisa ficar abaixo do preço atual; para entrar agora, use comprar a mercado.")
    return ok
