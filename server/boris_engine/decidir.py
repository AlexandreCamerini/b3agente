"""decidir() — o coração do motor (Fase 52, plano 03).

Ordem de avaliação, por ordem (em ordem crescente de `ordem.id`):

  R8 dedupe   (primeiro, revisão A15) chave sha256 de (ordem, pregão BRT,
              regra) já gravada em `estado.chaves_executadas` vira NADA;
  R1 portão   cotação fresca, do contínuo, e o calendário concorda que o
              `relogio` está em CONTINUO; senão ENFILEIRAR (fail-closed);
  R2 gap      ordem armada ANTES da abertura do dia: stop atravessado executa
              na abertura real; alvo no limite;
  R3 contínuo ordem criada durante o pregão (ou R2 "não se aplica"): pior caso
              permitido pelo último negócio.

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
from .opcoes import (
    avaliar_perna_coberta, avaliar_perna_vinculada, avaliar_vencimento,
    calls_vendidas_abertas,
)
from .watchdog import segundos_sem_tick
from .regras import (
    ResultadoRegra, avaliar_continuo, avaliar_frescor, avaliar_gap_abertura,
    avaliar_gap_tardio,
)
from .tipos import (
    BRT, R1_FRESCOR, R2_GAP, R3_CONTINUO, R5_ATRASO, R6_PERNA, R7_VENCIMENTO, R8_IDEMPOTENCIA,
    VERSAO_MOTOR, Acao, Calendario, Cotacao, Decisao, EstadoMotor, Execucao,
    Sessao, TipoOrdem,
)
from .tipos import Candle5m, Evento, Lado, Ordem, PosicaoOpcao

# Regras que produzem EXECUTAR: a ordem executa UMA vez por pregão, qualquer
# que seja a regra (R2 às 10:12 não pode virar R3 às 10:16). O dedupe vem
# antes de R2/R3 para uma ordem já executada não ser reavaliada.
_REGRAS_EXECUTAVEIS = (R2_GAP, R3_CONTINUO, R5_ATRASO)

# A13: ordens de saída sobre a mesma posição (mesmo ticker e lado) são
# mutuamente exclusivas por pregão (OCO). PREMISSA (a Fase 2 confirma): o
# estado não traz a quantidade da posição, então duas saídas do mesmo ticker e
# lado são tratadas como a MESMA posição; saída parcial legítima em lotes
# separados exige o modelo da Fase 2 e fica fora desta regra.
_TIPOS_SAIDA = (TipoOrdem.STOP_LOSS, TipoOrdem.STOP_GAIN, TipoOrdem.TRAILING, TipoOrdem.ALVO)
_MOTIVO_OCO = "saida_concorrente_na_mesma_posicao"


def _abertura_do_candle(candles: tuple[Candle5m, ...] | None, dia) -> float | None:
    """A1: abertura do 1º candle 5m do pregão `dia` (prova da abertura do dia)."""
    do_dia = [b for b in (candles or ()) if b.inicio.astimezone(BRT).date() == dia]
    return min(do_dia, key=lambda b: b.inicio).abertura if do_dia else None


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
    if o.criada_em is not None:
        # só vale barra que termina depois de a ordem existir
        c0 = o.criada_em.astimezone(BRT)
        piso = max(piso, c0.replace(minute=c0.minute - c0.minute % 5, second=0, microsecond=0))
    for b in sorted(candles, key=lambda x: x.inicio):
        if b.inicio < piso or b.inicio > agora:
            continue
        cruzou = b.minima <= o.gatilho if venda == stop else b.maxima >= o.gatilho
        if cruzou:
            return b.inicio, None
    return None, "gatilho_nao_encontrado_nos_candles"


def _decidir_vencimento(o: Ordem, estado: EstadoMotor, cotacoes: Mapping[str, Cotacao],
                        agora: datetime, calendario: Calendario,
                        corte: time) -> list[Decisao]:
    """R7: lê o SUBJACENTE da posição (não a opção) e roda com o pregão
    fechado. A chave usa a data do VENCIMENTO, para reprocessar em dia
    posterior sem duplicar."""
    pos = next((p for p in estado.posicoes_opcao if p.id == o.perna_vinculada_id), None)
    if pos is not None:
        ja = chave_idempotencia(o.id, pos.vencimento, R7_VENCIMENTO)
        if ja in estado.chaves_executadas:
            return [Decisao(o.id, Acao.NADA, R8_IDEMPOTENCIA, "ja_executada",
                            chave_idempotencia=ja)]
    cot = None
    if pos is not None:
        # A12: o fechamento histórico do dia do vencimento tem precedência.
        cot = (estado.fechamentos.get((pos.subjacente, pos.vencimento))
               or cotacoes.get(pos.subjacente))
    v = avaliar_vencimento(o, pos, cot, agora, calendario, corte=corte)
    if (v.acao is Acao.ENFILEIRAR and v.motivo == "sem_fechamento_do_dia"
            and agora.date() > pos.vencimento):
        # A12: já passou o dia do vencimento e não há fechamento daquele dia
        # (nem na cotação nem em `estado.fechamentos`): atraso explícito para
        # o watchdog/ADR registrarem, em vez de enfileirar mudo para sempre.
        return [Decisao(o.id, Acao.ENFILEIRAR, R7_VENCIMENTO,
                        "vencimento_atrasado_sem_fechamento_historico")]
    if v.evento is Evento.ATRIBUICAO:
        # A7/D-08: PROPOSTA sem efeito, aguarda o juiz de opções (Fase 3):
        # ENFILEIRAR, sem Execucao nem chave de idempotência (nada foi
        # executado). Call vendida entregaria a ação (VENDA ao strike); put
        # vendida receberia (COMPRA ao strike): ticker/lado/qtd são informativos.
        lado = Lado.VENDA if pos.tipo_opcao == "CALL" else Lado.COMPRA
        return [Decisao(o.id, Acao.ENFILEIRAR, R7_VENCIMENTO, v.motivo,
                        evento=v.evento, ticker=pos.subjacente, lado=lado, qtd=pos.qtd)]
    if v.acao is not Acao.EXECUTAR:
        return [Decisao(o.id, v.acao, R7_VENCIMENTO, v.motivo)]
    # VENCIMENTO_SEM_EXERCICIO: baixa da posição da opção, sem preço nem
    # Execucao (`execucao=None` é por desenho: não há trade a executar).
    chave = chave_idempotencia(o.id, pos.vencimento, R7_VENCIMENTO)
    return [Decisao(o.id, Acao.EXECUTAR, R7_VENCIMENTO, v.motivo,
                    chave_idempotencia=chave, evento=v.evento)]


def _perna_de_recompra(o: Ordem, pos: PosicaoOpcao, preco: float, grupo: str,
                       ex_acao: Execucao, cot_call: Cotacao, agora: datetime, dia) -> Decisao:
    """R6: recompra da call vinculada, no mesmo grupo da venda da ação. Não tem
    Ordem própria: ordem_id sintético `<ordem>#perna:<posição>`."""
    oid = f"{o.id}#perna:{pos.id}"
    chave = chave_idempotencia(oid, dia, R6_PERNA)
    ex = Execucao(
        ordem_id=oid, preco_gatilho=o.gatilho, hora_gatilho=ex_acao.hora_gatilho,
        preco_execucao=preco, hora_execucao=agora, cotacao_as_of=cot_call.as_of,
        fonte=cot_call.fonte, regra_id=R6_PERNA, versao_motor=VERSAO_MOTOR,
        atrasada=ex_acao.atrasada, chave_idempotencia=chave,
        motivo_hora_gatilho=ex_acao.motivo_hora_gatilho)
    return Decisao(oid, Acao.EXECUTAR, R6_PERNA, "recompra_da_call_vinculada",
                   chave_idempotencia=chave, execucao=ex, grupo=grupo,
                   ticker=pos.ticker, lado=Lado.COMPRA, qtd=pos.qtd)


def decidir(estado: EstadoMotor, cotacoes: Mapping[str, Cotacao], relogio: datetime,
            calendario: Calendario, *, max_idade_s: int = 900,
            limiar_lacuna_s: int = 600,
            janela_abertura_s: int = 1200,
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
    reservadas: set[tuple[str, Lado]] = set()
    for o in sorted(estado.ordens, key=lambda x: x.id):
        if o.tipo is TipoOrdem.VENCIMENTO:
            saida.extend(_decidir_vencimento(o, estado, cotacoes, agora, calendario,
                                             corte_vencimento))
            continue
        # R8 ANTES do portão R1 (revisão A15): ordem já executada hoje nunca
        # volta como "na fila" por cotação velha ou fora do contínuo.
        ja = next((k for k in (chave_idempotencia(o.id, dia, rid) for rid in _REGRAS_EXECUTAVEIS)
                   if k in estado.chaves_executadas), None)
        if ja is not None:
            saida.append(Decisao(o.id, Acao.NADA, R8_IDEMPOTENCIA, "ja_executada",
                                 chave_idempotencia=ja))
            continue

        if o.tipo in _TIPOS_SAIDA:
            # A13: irmã (mesmo ticker e lado) já executada hoje -> esta não sai.
            irma = next((k for x in estado.ordens
                         if x.id != o.id and x.tipo in _TIPOS_SAIDA
                         and x.ticker == o.ticker and x.lado == o.lado
                         for k in (chave_idempotencia(x.id, dia, rid)
                                   for rid in _REGRAS_EXECUTAVEIS)
                         if k in estado.chaves_executadas), None)
            if irma is not None:
                saida.append(Decisao(o.id, Acao.NADA, R8_IDEMPOTENCIA, _MOTIVO_OCO))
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

        # A2: `criada_em` ausente NÃO é "armada antes": sem prova de armação
        # prévia a ordem conta como criada agora (R3). Contrato Fase 2:
        # `criada_em` é o carimbo da vigência do GATILHO atual e deve ser
        # regravado a cada edição de gatilho.
        armada_antes = (inicio is not None and o.criada_em is not None
                        and o.criada_em < inicio)
        cand_ab = _abertura_do_candle(estado.candles5m.get(o.ticker), dia)
        # A3: R2 "pura" (preço da abertura, mesmo acima do último) só na JANELA
        # da abertura — é o 1º tick válido do dia (T1 10:12/10:16). Depois dela
        # a abertura vira o pior caso contra o último (gap tardio), nunca
        # execução melhor que o mercado.
        na_janela = (inicio is not None
                     and (agora - inicio).total_seconds() <= janela_abertura_s)
        r: ResultadoRegra | None = None
        tardio = False
        if armada_antes:
            if na_janela:
                r = avaliar_gap_abertura(o, c, candle_abertura=cand_ab)
            else:
                r = avaliar_gap_tardio(o, c, candle_abertura=cand_ab)
                tardio = r is not None
        if r is None:
            r = avaliar_continuo(o, c)
            if (r.acao is Acao.NADA and atrasada and o.criada_em is not None
                    and o.tipo in (TipoOrdem.STOP_LOSS, TipoOrdem.TRAILING)):
                # A5: gatilho cruzado durante a lacuna e preço de volta ao lado
                # bom. Só stop (alvo abaixo do limite violaria D-04).
                hg, _ = _hora_gatilho_pelos_candles(
                    o, estado.candles5m.get(o.ticker), estado.ultimo_tick_em, agora)
                if hg is not None:
                    u = c.preco
                    pior = min(o.gatilho, u) if o.lado is Lado.VENDA else max(o.gatilho, u)
                    r = ResultadoRegra(Acao.EXECUTAR, R3_CONTINUO,
                                       "gatilho_cruzado_na_lacuna", round(pior, 2))
        if r.acao is not Acao.EXECUTAR:
            saida.append(Decisao(o.id, r.acao, r.regra_id, r.motivo))
            continue

        regra_id, motivo_hg = r.regra_id, None
        if r.regra_id == R2_GAP or (tardio and not atrasada):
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
        # R6 (A6): a cobertura é a existência de CALL vendida aberta sobre a
        # ação, com ou sem link; o link, quando existe, também é conferido.
        pernas: list[tuple[PosicaoOpcao, float]] = []
        bloqueio = None
        if o.lado is Lado.VENDA:
            cobertas = {p.id: p for p in calls_vendidas_abertas(
                estado.posicoes_opcao, o.ticker, dia)}
            if o.perna_vinculada_id is not None:
                lk = next((p for p in estado.posicoes_opcao
                           if p.id == o.perna_vinculada_id), None)
                rl = avaliar_perna_vinculada(
                    o, lk, cotacoes.get(lk.ticker) if lk is not None else None,
                    agora, max_idade_s=max_idade_s, inicio_continuo=inicio)
                if rl.bloqueio_motivo is not None:
                    bloqueio = rl.bloqueio_motivo
                else:
                    cobertas.setdefault(lk.id, lk)
            for pid in sorted(cobertas):
                p = cobertas[pid]
                rp = avaliar_perna_coberta(p, cotacoes.get(p.ticker), agora,
                                           max_idade_s=max_idade_s, inicio_continuo=inicio)
                if rp.bloqueio_motivo is not None:
                    bloqueio = bloqueio or rp.bloqueio_motivo
                else:
                    pernas.append((p, rp.preco_recompra))
        if bloqueio is not None:
            # R6 fail-closed: nenhuma perna sai sozinha.
            saida.append(Decisao(o.id, Acao.ENFILEIRAR, R6_PERNA, bloqueio))
            continue
        if (o.ticker, o.lado) in reservadas:
            # A13: outra saída da mesma posição já executa neste tick (a de
            # menor id); esta vira NADA em vez de vender a posição de novo.
            saida.append(Decisao(o.id, Acao.NADA, R8_IDEMPOTENCIA, _MOTIVO_OCO))
            continue
        reservadas.add((o.ticker, o.lado))
        saida.append(Decisao(o.id, Acao.EXECUTAR, regra_id, r.motivo,
                             chave_idempotencia=chave, execucao=ex,
                             ticker=o.ticker, lado=o.lado, qtd=o.qtd,
                             grupo=chave if pernas else None))
        for p, preco_recompra in pernas:
            saida.append(_perna_de_recompra(o, p, preco_recompra, chave, ex,
                                            cotacoes[p.ticker], agora, dia))
    return saida
