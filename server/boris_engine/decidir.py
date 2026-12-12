"""decidir() — o coração do motor (Fase 52, plano 03).

Ordem de avaliação, por ordem (em ordem crescente de `ordem.id`):

  R1 portão   cotação fresca, do contínuo, e o calendário concorda que o
              `relogio` está em CONTINUO; senão ENFILEIRAR (fail-closed);
  R2 gap      ordem armada ANTES da abertura do dia: stop atravessado executa
              na abertura real; alvo no limite;
  R3 contínuo ordem criada durante o pregão (ou R2 "não se aplica"): pior caso
              permitido pelo último negócio;
  R8 dedupe   chave sha256 de (ordem, pregão BRT, regra); chave já gravada em
              `estado.chaves_executadas` vira NADA.

Por que R2 vem antes da R3 (T1, RENT3 11/12/2026): o primeiro tick válido do
dia pode chegar com último 27,80 depois de a abertura real ter sido 27,89; a
execução certa é a abertura (preço negociado), nunca 27,16 (fechamento da
véspera) nem o último.

Ordens VENCIMENTO são despachadas ANTES do portão R1/calendário: o vencimento
é processado com o pregão FECHADO e lê o SUBJACENTE, não a opção. O corpo do
ramo é do plano 04 (R7); aqui devolve NADA.

`decidir` NÃO muda estado nem lê relógio: quem grava a chave em
`chaves_executadas` e atualiza `ultimo_tick_em` é o executor da Fase 2.
`limiar_lacuna_s` e `corte_vencimento` fazem parte da assinatura final da
fase; o plano 04 os consome (R5/R7).
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, time

from .idempotencia import chave_idempotencia
from .watchdog import segundos_sem_tick
from .regras import (
    ResultadoRegra, avaliar_continuo, avaliar_frescor, avaliar_gap_abertura,
)
from .tipos import (
    BRT, R1_FRESCOR, R2_GAP, R3_CONTINUO, R5_ATRASO, R7_VENCIMENTO, R8_IDEMPOTENCIA,
    VERSAO_MOTOR, Acao, Calendario, Cotacao, Decisao, EstadoMotor, Execucao,
    Sessao, TipoOrdem,
)
from .tipos import Candle5m, Lado, Ordem

# Regras que produzem EXECUTAR: a ordem executa UMA vez por pregão, qualquer
# que seja a regra (R2 às 10:12 não pode virar R3 às 10:16). O dedupe vem
# antes de R2/R3 para uma ordem já executada não ser reavaliada.
_REGRAS_EXECUTAVEIS = (R2_GAP, R3_CONTINUO, R5_ATRASO)


def _hora_gatilho_pelos_candles(o: Ordem, candles: tuple[Candle5m, ...] | None,
                               ultimo_tick_em: datetime, agora: datetime
                               ) -> tuple[datetime | None, str | None]:
    """R5: primeira barra 5m, a partir do piso de 5 min do último tick e até o
    relógio, que cruza o gatilho. Stop de venda / alvo de compra: mínima <=
    gatilho; stop de compra / alvo de venda: máxima >= gatilho. Devolve
    (hora, None) ou (None, motivo) — nunca inventa a hora (D-06)."""
    if not candles:
        return None, "sem_candles"
    u = ultimo_tick_em.astimezone(BRT)
    piso = u.replace(minute=u.minute - u.minute % 5, second=0, microsecond=0)
    venda = o.lado is Lado.VENDA
    stop = o.tipo in (TipoOrdem.STOP_LOSS, TipoOrdem.TRAILING)
    for b in sorted(candles, key=lambda x: x.inicio):
        if b.inicio < piso or b.inicio > agora:
            continue
        cruzou = b.minima <= o.gatilho if venda == stop else b.maxima >= o.gatilho
        if cruzou:
            return b.inicio, None
    return None, "gatilho_nao_encontrado_nos_candles"


def decidir(estado: EstadoMotor, cotacoes: Mapping[str, Cotacao], relogio: datetime,
            calendario: Calendario, *, max_idade_s: int = 900,
            limiar_lacuna_s: int = 600,
            corte_vencimento: time = time(18, 0)) -> list[Decisao]:
    if relogio.tzinfo is None:
        raise ValueError("relogio deve ter fuso")
    for o in estado.ordens:
        if o.criada_em is not None and o.criada_em.tzinfo is None:
            raise ValueError(f"Ordem {o.id}: criada_em deve ter fuso")
    agora = relogio.astimezone(BRT)
    dia = agora.date()
    inicio = calendario.inicio_continuo(dia)
    no_continuo = calendario.sessao_em(agora) is Sessao.CONTINUO
    # R5: mesma medida do watchdog. Sem histórico de tick (None) não há prova
    # de tick perdido, então não se marca atraso.
    lacuna = segundos_sem_tick(estado.ultimo_tick_em, agora, calendario)
    atrasada = (estado.ultimo_tick_em is not None and lacuna is not None
                and lacuna > limiar_lacuna_s)

    saida: list[Decisao] = []
    for o in sorted(estado.ordens, key=lambda x: x.id):
        if o.tipo is TipoOrdem.VENCIMENTO:
            saida.append(Decisao(o.id, Acao.NADA, R7_VENCIMENTO,
                                 "vencimento_avaliado_no_plano_04"))
            continue
        c = cotacoes.get(o.ticker)
        if c is None:
            saida.append(Decisao(o.id, Acao.ENFILEIRAR, R1_FRESCOR, "sem_cotacao"))
            continue
        ok, motivo = avaliar_frescor(c, agora, max_idade_s, inicio_continuo=inicio)
        if not ok:
            saida.append(Decisao(o.id, Acao.ENFILEIRAR, R1_FRESCOR, motivo))
            continue
        if not no_continuo:
            saida.append(Decisao(o.id, Acao.ENFILEIRAR, R1_FRESCOR,
                                 "fora_do_pregao_pelo_calendario"))
            continue

        ja = next((k for k in (chave_idempotencia(o.id, dia, rid) for rid in _REGRAS_EXECUTAVEIS)
                   if k in estado.chaves_executadas), None)
        if ja is not None:
            saida.append(Decisao(o.id, Acao.NADA, R8_IDEMPOTENCIA, "ja_executada",
                                 chave_idempotencia=ja))
            continue

        armada_antes = inicio is not None and (o.criada_em is None or o.criada_em < inicio)
        r: ResultadoRegra | None = avaliar_gap_abertura(o, c) if armada_antes else None
        if r is None:
            r = avaliar_continuo(o, c)
        if r.acao is not Acao.EXECUTAR:
            saida.append(Decisao(o.id, r.acao, r.regra_id, r.motivo))
            continue

        regra_id, motivo_hg = r.regra_id, None
        if r.regra_id == R2_GAP:
            hora_gatilho = inicio
        elif atrasada:
            regra_id = R5_ATRASO
            hora_gatilho, motivo_hg = _hora_gatilho_pelos_candles(
                o, estado.candles5m.get(o.ticker), estado.ultimo_tick_em, agora)
        else:
            hora_gatilho = c.as_of
        chave = chave_idempotencia(o.id, dia, regra_id)
        ex = Execucao(
            ordem_id=o.id, preco_gatilho=o.gatilho, hora_gatilho=hora_gatilho,
            preco_execucao=r.preco_execucao, hora_execucao=agora,
            cotacao_as_of=c.as_of, fonte=c.fonte, regra_id=regra_id,
            versao_motor=VERSAO_MOTOR, atrasada=atrasada, chave_idempotencia=chave,
            motivo_hora_gatilho=motivo_hg)
        saida.append(Decisao(o.id, Acao.EXECUTAR, regra_id, r.motivo,
                             chave_idempotencia=chave, execucao=ex,
                             ticker=o.ticker, lado=o.lado, qtd=o.qtd))
    return saida
