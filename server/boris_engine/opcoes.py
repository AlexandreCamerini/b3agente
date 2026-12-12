"""R6 (perna vinculada) e R7 (vencimento) como funções PURAS (Fase 52, plano 04).

D-07: aqui só a DECISÃO composta (duas pernas no mesmo grupo, ou bloqueio). A
atomicidade transacional (gravar as duas ou nenhuma) é do store, Fase 3.

D-08: o corte do vencimento é 18:00 BRT (parâmetro `corte`, alinhado a
`pregao.AFTER_FIM`, decisão do Alex de 2026-12-12). Contexto oficial (OC
055/2026-VNC Anexo 3): exercício automático a partir de 19:15 e séries
vincendas encerram 16:45; o motor NÃO modela esses horários, só exige
fechamento do dia do vencimento (as_of >= fim do call de fechamento daquele dia).

ATRIBUICAO é decisão SEM EFEITO, "proposta, aguarda o juiz de opções (Fase 3)":
contradiz o ADR-023 D1/D2 (opção lastreada sem exercício simulado); o registro
da divergência é do ADR-028 (plano 05). O ADR-023 não é editado aqui.

Regra de exercício: ESTRITA, da fonte oficial lida (OC 055/2026-VNC Anexo 3
nota 1): call exercida se o preço de referência do objeto for SUPERIOR ao
strike, put se INFERIOR. O empate vira VENCIMENTO_SEM_EXERCICIO e diverge do
"fechamento >= strike" do prompt: pendência do juiz da Fase 3.

Não assume estilo americano/europeu nem exercício antecipado `[a confirmar]`.
A regra do R$ 0,01 de exercício automático do material de 2021 é
`[a confirmar]` e NÃO é aplicada.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, time

from .regras import avaliar_frescor
from .tipos import BRT, Acao, Calendario, Cotacao, Evento, Lado, Ordem, PosicaoOpcao


@dataclass(frozen=True)
class ResultadoPerna:
    aplica: bool  # False = link irrelevante, a ordem segue sozinha
    bloqueio_motivo: str | None = None
    preco_recompra: float | None = None


@dataclass(frozen=True)
class ResultadoVencimento:
    acao: Acao
    motivo: str
    evento: Evento | None = None
    preco_referencia: float | None = None


def calls_vendidas_abertas(posicoes, ticker: str, dia) -> tuple[PosicaoOpcao, ...]:
    """A6: toda CALL VENDIDA não vencida (`vencimento >= dia`) sobre `ticker`,
    com ou sem vínculo explícito na ordem. É a cobertura da ação: o prompt
    condiciona a R6 à EXISTÊNCIA da call vendida aberta, não ao link."""
    return tuple(sorted(
        (p for p in posicoes if p.tipo_opcao == "CALL" and p.posicao == "VENDIDA"
         and p.subjacente == ticker and p.vencimento >= dia),
        key=lambda p: p.id))


def avaliar_perna_coberta(pos: PosicaoOpcao, cot_opcao: Cotacao | None, agora: datetime, *,
                          max_idade_s: int,
                          inicio_continuo: datetime | None) -> ResultadoPerna:
    """Recompra da call coberta exige cotação VÁLIDA (R1) da call; senão
    bloqueia a ação. Nunca devolve "uma perna só"."""
    if cot_opcao is None:
        return ResultadoPerna(True, "perna_vinculada_sem_cotacao_valida:sem_cotacao")
    ok, motivo = avaliar_frescor(cot_opcao, agora, max_idade_s, inicio_continuo=inicio_continuo)
    if not ok:
        return ResultadoPerna(True, f"perna_vinculada_sem_cotacao_valida:{motivo}")
    return ResultadoPerna(True, None, round(cot_opcao.preco, 2))


def avaliar_perna_vinculada(ordem: Ordem, pos: PosicaoOpcao | None,
                            cot_opcao: Cotacao | None, agora: datetime, *,
                            max_idade_s: int,
                            inicio_continuo: datetime | None) -> ResultadoPerna:
    """R6 pelo link explícito `perna_vinculada_id`: venda da ação com CALL
    vendida sobre ela exige recompra da call na MESMA decisão, com cotação
    válida (R1) da call; senão bloqueia a ação. Link para posição inexistente
    ou que NÃO casa (put, comprada, outro subjacente) também bloqueia (A6,
    fail-closed). A descoberta SEM link é `calls_vendidas_abertas` (decidir)."""
    if ordem.perna_vinculada_id is None or ordem.lado is not Lado.VENDA:
        return ResultadoPerna(False)
    if pos is None:
        return ResultadoPerna(True, "perna_vinculada_ausente")
    if not (pos.tipo_opcao == "CALL" and pos.posicao == "VENDIDA"
            and pos.subjacente == ordem.ticker):
        return ResultadoPerna(True, "perna_vinculada_nao_casa")
    return avaliar_perna_coberta(pos, cot_opcao, agora, max_idade_s=max_idade_s,
                                 inicio_continuo=inicio_continuo)


def avaliar_vencimento(ordem: Ordem, pos: PosicaoOpcao | None,
                       cot_subjacente: Cotacao | None, agora: datetime,
                       calendario: Calendario, *,
                       corte: time = time(18, 0)) -> ResultadoVencimento:
    """R7: só depois do corte do dia do vencimento e com fechamento do
    subjacente daquele dia. Nunca há "COMPRA a 0,00": sem exercício não há
    preço nem execução."""
    if agora.tzinfo is None:
        raise ValueError("agora deve ter fuso")
    if pos is None:
        return ResultadoVencimento(Acao.REJEITAR, "posicao_opcao_ausente")
    a = agora.astimezone(BRT)
    if a.date() < pos.vencimento:
        return ResultadoVencimento(Acao.NADA, "antes_do_vencimento")
    if a.date() == pos.vencimento and a.time() < corte:
        return ResultadoVencimento(Acao.ENFILEIRAR, "antes_do_fim_do_pregao")

    # A11: fechamento = cotação a partir do FIM DO CALL de fechamento (o preço
    # oficial sai do leilão); cotação do meio do call (17:55-18:00 no inverno)
    # pode inverter exercício e não exercício.
    fim = calendario.fim_call(pos.vencimento)
    c = cot_subjacente
    if (c is None or fim is None or c.as_of is None or c.as_of.tzinfo is None
            or c.as_of.astimezone(BRT).date() != pos.vencimento
            or c.as_of < fim or c.as_of > agora):
        return ResultadoVencimento(Acao.ENFILEIRAR, "sem_fechamento_do_dia")
    p = c.preco
    if (isinstance(p, bool) or not isinstance(p, (int, float))
            or not math.isfinite(p) or p <= 0):
        return ResultadoVencimento(Acao.ENFILEIRAR, "fechamento_invalido")

    if pos.tipo_opcao == "CALL":
        dentro = p > pos.strike
    else:
        dentro = p < pos.strike
    if not dentro:
        return ResultadoVencimento(Acao.EXECUTAR, "vencimento_sem_exercicio",
                                   Evento.VENCIMENTO_SEM_EXERCICIO, p)
    if pos.posicao == "VENDIDA":
        # A7/D-08: ATRIBUICAO é PROPOSTA, sem efeito, até o juiz da Fase 3
        # (contradiz o ADR-023 D1/D2). Nunca EXECUTAR: um executor genérico
        # aplicaria a venda/compra ao strike como se fosse ordem real.
        return ResultadoVencimento(Acao.ENFILEIRAR, "proposto_aguarda_juiz",
                                   Evento.ATRIBUICAO, p)
    return ResultadoVencimento(Acao.ENFILEIRAR, "exercicio_do_titular_aguarda_juiz",
                               None, p)
