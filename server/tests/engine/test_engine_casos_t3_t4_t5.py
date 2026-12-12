"""Casos de referência T3, T4 e T5 (Fase 52, plano 04). Toda Execucao com
candle passa por `checar_faixa` (D-15).

T3 — lacuna do incidente 1: laço parado de 10:00 a 12:41 de 10/12/2026 (deploy
do PR #64 às 12:41); na retomada os stops acumulados executam juntos. Os
gatilhos reais dos stops de VIVT3 e WEGE3 NÃO constam em nenhuma fonte lida:
34,50 e 48,10 são SINTÉTICOS, escolhidos para cruzar dentro da lacuna (VIVT3 na
barra 11:40, WEGE3 na barra 10:15 da fixture).
"""
from datetime import date, datetime

from boris_engine import (
    BRT, Acao, CalendarioB3, Cotacao, EstadoMotor, Evento, Lado, Ordem, Sessao, TipoOrdem,
)
from boris_engine.decidir import decidir
from tests.engine.apoio_fixtures import candles_do_dia, checar_faixa

CAL = CalendarioB3()


def dt(d, h, m, s=0, mes=12):
    return datetime(2026, mes, d, h, m, s, tzinfo=BRT)


def cot(ticker, preco, as_of, fonte="brapi", abertura=None, negocio=True,
        sessao=Sessao.CONTINUO):
    return Cotacao(ticker=ticker, preco=preco, as_of=as_of, fonte=fonte, sessao=sessao,
                   houve_negocio_no_dia=negocio, abertura=abertura)


# ------------------------------------------------------------ T3

O_VIVT = Ordem(id="T3-VIVT3", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, ticker="VIVT3",
               qtd=100, gatilho=34.50, criada_em=dt(9, 18, 0))
O_WEGE = Ordem(id="T3-WEGE3", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, ticker="WEGE3",
               qtd=100, gatilho=48.10, criada_em=dt(9, 18, 0))


def candles_lacuna():
    return {t: tuple(c for c in candles_do_dia(t, date(2026, 12, 10)) if c.inicio < dt(10, 12, 42))
            for t in ("VIVT3", "WEGE3")}


def estado_t3(com_candles=True, chaves=frozenset()):
    return EstadoMotor(ordens=(O_VIVT, O_WEGE), chaves_executadas=frozenset(chaves),
                       ultimo_tick_em=dt(10, 10, 0, 0),
                       candles5m=candles_lacuna() if com_candles else {})


def cotacoes_retomada():
    as_of = dt(10, 12, 41)
    return {"VIVT3": cot("VIVT3", 34.40, as_of, abertura=34.70),
            "WEGE3": cot("WEGE3", 48.05, as_of, abertura=48.34)}


def test_t3_retomada_executa_os_dois_atrasados_com_hora_reconstruida():
    ds = decidir(estado_t3(), cotacoes_retomada(), dt(10, 12, 42), CAL)
    assert [d.acao for d in ds] == [Acao.EXECUTAR, Acao.EXECUTAR]
    por = {d.ordem_id: d for d in ds}
    v, w = por["T3-VIVT3"], por["T3-WEGE3"]
    for d in (v, w):
        assert d.regra_id == "R5-ATRASO" and d.execucao.regra_id == "R5-ATRASO"
        assert d.execucao.atrasada is True
        assert d.execucao.motivo_hora_gatilho is None
    assert (v.execucao.preco_execucao, w.execucao.preco_execucao) == (34.40, 48.05)
    assert v.execucao.hora_gatilho == dt(10, 11, 40)
    assert w.execucao.hora_gatilho == dt(10, 10, 15)
    assert v.chave_idempotencia != w.chave_idempotencia
    checar_faixa(v.execucao, "VIVT3")
    checar_faixa(w.execucao, "WEGE3")


def test_t3_sem_candles_mesmos_precos_e_hora_gatilho_none_com_motivo():
    ds = decidir(estado_t3(com_candles=False), cotacoes_retomada(), dt(10, 12, 42), CAL)
    assert [d.execucao.preco_execucao for d in ds] == [34.40, 48.05]
    for d in ds:
        assert d.execucao.atrasada is True and d.regra_id == "R5-ATRASO"
        assert d.execucao.hora_gatilho is None
        assert d.execucao.motivo_hora_gatilho == "sem_candles"


def test_t3_candles_sem_cruzamento_motivo_proprio():
    est = EstadoMotor(ordens=(O_VIVT,), ultimo_tick_em=dt(10, 10, 0, 0),
                      candles5m={"VIVT3": tuple(c for c in candles_do_dia("VIVT3", date(2026, 12, 10))
                                                if c.inicio < dt(10, 11, 0))})
    [d] = decidir(est, {"VIVT3": cotacoes_retomada()["VIVT3"]}, dt(10, 12, 42), CAL)
    assert d.execucao.hora_gatilho is None
    assert d.execucao.motivo_hora_gatilho == "gatilho_nao_encontrado_nos_candles"


def test_t3_reprocessar_com_chaves_gravadas_vira_nada():
    ds = decidir(estado_t3(), cotacoes_retomada(), dt(10, 12, 42), CAL)
    ds2 = decidir(estado_t3(chaves={d.chave_idempotencia for d in ds}),
                  cotacoes_retomada(), dt(10, 12, 43), CAL)
    assert [(d.acao, d.regra_id) for d in ds2] == [(Acao.NADA, "R8-IDEMPOTENCIA")] * 2


def test_t3_controle_as_10_00_nenhum_dispara():
    as_of = dt(10, 10, 0, 0)
    cs = {"VIVT3": cot("VIVT3", 34.70, as_of, abertura=34.70),
          "WEGE3": cot("WEGE3", 48.21, as_of, abertura=48.34)}
    est = EstadoMotor(ordens=(O_VIVT, O_WEGE), ultimo_tick_em=dt(10, 10, 0, 0))
    ds = decidir(est, cs, dt(10, 10, 0, 30), CAL)
    assert [d.acao for d in ds] == [Acao.NADA, Acao.NADA]
    assert all(d.execucao is None for d in ds)


def test_t3_sem_historico_de_tick_nao_marca_atrasada():
    """Sem `ultimo_tick_em` não há prova de tick perdido: R3 comum."""
    est = EstadoMotor(ordens=(O_VIVT,))
    [d] = decidir(est, {"VIVT3": cotacoes_retomada()["VIVT3"]}, dt(10, 12, 42), CAL)
    assert (d.regra_id, d.execucao.atrasada) == ("R3-PREGAO-CONTINUO", False)


def test_t3_a5_gatilho_cruzado_na_lacuna_e_preco_voltou_executa_no_1o_tick_valido():
    """Revisão A5: o stop de VIVT3 34,50 foi atravessado na barra 11:40 (mínima
    34,49) durante a lacuna e o preço da retomada voltou para 34,60. A R3 pelo
    último daria NADA e o stop nunca sairia. Executa no pior caso permitido,
    min(gatilho, último) = 34,50, atrasada, com hora reconstruída dos candles."""
    c = {"VIVT3": cot("VIVT3", 34.60, dt(10, 12, 41))}
    est = EstadoMotor(ordens=(O_VIVT,), ultimo_tick_em=dt(10, 10, 0, 0),
                      candles5m={"VIVT3": candles_lacuna()["VIVT3"]})
    [d] = decidir(est, c, dt(10, 12, 42), CAL)
    assert (d.acao, d.regra_id) == (Acao.EXECUTAR, "R5-ATRASO")
    e = d.execucao
    assert e.preco_execucao == 34.50 and e.atrasada is True
    assert e.hora_gatilho == dt(10, 11, 40)
    assert e.preco_execucao <= 34.60  # nunca acima do último


def test_t3_a5_sem_candles_ou_sem_cruzamento_segue_nada():
    c = {"VIVT3": cot("VIVT3", 34.60, dt(10, 12, 41))}
    est = EstadoMotor(ordens=(O_VIVT,), ultimo_tick_em=dt(10, 10, 0, 0))
    [d] = decidir(est, c, dt(10, 12, 42), CAL)
    assert d.acao is Acao.NADA
    # barras até 11:00 não cruzam o gatilho
    pre = tuple(b for b in candles_lacuna()["VIVT3"] if b.inicio < dt(10, 11, 0))
    est = EstadoMotor(ordens=(O_VIVT,), ultimo_tick_em=dt(10, 10, 0, 0),
                      candles5m={"VIVT3": pre})
    [d] = decidir(est, c, dt(10, 12, 42), CAL)
    assert d.acao is Acao.NADA


def test_t3_a5_barra_anterior_a_criacao_da_ordem_nao_conta():
    o = Ordem(id="NOVA", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, ticker="VIVT3",
              qtd=100, gatilho=34.38, criada_em=dt(10, 12, 20))
    # a barra 11:55 (mínima 34,38) cruza, mas é anterior à ordem; as de 12:20
    # em diante (mínima 34,39) não cruzam.
    est = EstadoMotor(ordens=(o,), ultimo_tick_em=dt(10, 10, 0, 0),
                      candles5m={"VIVT3": candles_lacuna()["VIVT3"]})
    [d] = decidir(est, {"VIVT3": cot("VIVT3", 34.60, dt(10, 12, 41))}, dt(10, 12, 42), CAL)
    assert d.acao is Acao.NADA


def test_t3_a5_alvo_nao_executa_abaixo_do_limite():
    o = Ordem(id="ALVO", tipo=TipoOrdem.ALVO, lado=Lado.VENDA, ticker="VIVT3",
              qtd=100, gatilho=34.80, criada_em=dt(9, 18, 0))
    est = EstadoMotor(ordens=(o,), ultimo_tick_em=dt(10, 10, 0, 0),
                      candles5m={"VIVT3": candles_lacuna()["VIVT3"]})
    [d] = decidir(est, {"VIVT3": cot("VIVT3", 34.60, dt(10, 12, 41))}, dt(10, 12, 42), CAL)
    assert d.acao is Acao.NADA


# ------------------------------------------------------------ T5 (R6, call descoberta)
from boris_engine import PosicaoOpcao  # noqa: E402

CALL = PosicaoOpcao(id="CALL-VIVTL364W1", ticker="VIVTL364W1", subjacente="VIVT3",
                    tipo_opcao="CALL", posicao="VENDIDA", qtd=100, strike=36.40,
                    vencimento=date(2026, 12, 4))
# Valores sintéticos (sem fonte real): gatilho 34,50, VIVT3 34,30, call 0,05,
# ordem sem criada_em. Atomicidade transacional (gravar as duas pernas ou
# nenhuma) é do store, Fase 3 (D-07): aqui só a DECISÃO composta.
O_T5 = Ordem(id="T5", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, ticker="VIVT3", qtd=100,
             gatilho=34.50, perna_vinculada_id="CALL-VIVTL364W1")


def cotacoes_t5(com_call=True):
    as_of = dt(2, 11, 59)
    cs = {"VIVT3": cot("VIVT3", 34.30, as_of, abertura=34.80)}
    if com_call:
        cs["VIVTL364W1"] = cot("VIVTL364W1", 0.05, as_of)
    return cs


def estado_t5(chaves=frozenset()):
    return EstadoMotor(ordens=(O_T5,), posicoes_opcao=(CALL,), chaves_executadas=frozenset(chaves))


def test_t5_stop_da_acao_gera_duas_pernas_no_mesmo_grupo():
    ds = decidir(estado_t5(), cotacoes_t5(), dt(2, 12, 0), CAL)
    assert [d.acao for d in ds] == [Acao.EXECUTAR, Acao.EXECUTAR]
    acao, perna = ds
    assert acao.ordem_id == "T5" and acao.regra_id == "R3-PREGAO-CONTINUO"
    assert (acao.ticker, acao.lado, acao.qtd, acao.execucao.preco_execucao) == (
        "VIVT3", Lado.VENDA, 100, 34.30)
    assert perna.ordem_id == "T5#perna:CALL-VIVTL364W1" and perna.regra_id == "R6-PERNA-VINCULADA"
    assert (perna.ticker, perna.lado, perna.qtd, perna.execucao.preco_execucao) == (
        "VIVTL364W1", Lado.COMPRA, 100, 0.05)
    assert perna.execucao.preco_gatilho == 34.50
    assert acao.grupo is not None and acao.grupo == perna.grupo == acao.chave_idempotencia
    assert acao.chave_idempotencia != perna.chave_idempotencia
    # 02/12 12:00 e a call 0,05 são sintéticos: sem candle de referência, sem checar_faixa.


def test_t5_call_sem_cotacao_bloqueia_a_acao_nunca_uma_perna_so():
    ds = decidir(estado_t5(), cotacoes_t5(com_call=False), dt(2, 12, 0), CAL)
    assert [(d.ordem_id, d.acao, d.regra_id) for d in ds] == [
        ("T5", Acao.ENFILEIRAR, "R6-PERNA-VINCULADA")]
    assert "perna_vinculada_sem_cotacao_valida" in ds[0].motivo
    assert not any(d.acao is Acao.EXECUTAR for d in ds)


def test_t5_chave_da_acao_ja_executada_nada_e_sem_perna():
    [d0, _] = decidir(estado_t5(), cotacoes_t5(), dt(2, 12, 0), CAL)
    ds = decidir(estado_t5(chaves={d0.chave_idempotencia}), cotacoes_t5(), dt(2, 12, 1), CAL)
    assert [(d.acao, d.regra_id) for d in ds] == [(Acao.NADA, "R8-IDEMPOTENCIA")]


def test_t5_sem_disparo_so_nada_sem_perna():
    cs = cotacoes_t5()
    cs["VIVT3"] = cot("VIVT3", 34.90, dt(2, 11, 59), abertura=34.80)
    ds = decidir(estado_t5(), cs, dt(2, 12, 0), CAL)
    assert [(d.acao) for d in ds] == [Acao.NADA]


def test_t5_posicao_ausente_bloqueia():
    est = EstadoMotor(ordens=(O_T5,))
    ds = decidir(est, cotacoes_t5(), dt(2, 12, 0), CAL)
    assert [(d.acao, d.regra_id, d.motivo) for d in ds] == [
        (Acao.ENFILEIRAR, "R6-PERNA-VINCULADA", "perna_vinculada_ausente")]


def _t5_sem_link(link=None):
    o = Ordem(id="T5S", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, ticker="VIVT3", qtd=100,
              gatilho=34.50, perna_vinculada_id=link)
    return EstadoMotor(ordens=(o,), posicoes_opcao=(CALL,))


def test_t5_a6_call_vendida_aberta_sem_link_tambem_gera_as_duas_pernas():
    """Revisão A6: o prompt condiciona a R6 à EXISTÊNCIA da call vendida, não
    ao link. Sem link, a venda da ação não sai sozinha (call descoberta)."""
    ds = decidir(_t5_sem_link(None), cotacoes_t5(), dt(2, 12, 0), CAL)
    assert [(d.regra_id, d.lado) for d in ds] == [
        ("R3-PREGAO-CONTINUO", Lado.VENDA), ("R6-PERNA-VINCULADA", Lado.COMPRA)]
    assert ds[0].grupo == ds[1].grupo is not None
    assert ds[1].ticker == "VIVTL364W1" and ds[1].qtd == 100


def test_t5_a6_sem_link_e_sem_cotacao_da_call_bloqueia():
    ds = decidir(_t5_sem_link(None), cotacoes_t5(com_call=False), dt(2, 12, 0), CAL)
    assert [(d.acao, d.regra_id) for d in ds] == [(Acao.ENFILEIRAR, "R6-PERNA-VINCULADA")]


def test_t5_a6_link_para_outra_posicao_nao_libera_a_acao():
    put = PosicaoOpcao(id="PUT1", ticker="VIVTX1", subjacente="VIVT3", tipo_opcao="PUT",
                       posicao="VENDIDA", qtd=100, strike=34.0, vencimento=date(2026, 12, 18))
    o = Ordem(id="T5L", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, ticker="VIVT3", qtd=100,
              gatilho=34.50, perna_vinculada_id="PUT1")
    est = EstadoMotor(ordens=(o,), posicoes_opcao=(CALL, put))
    ds = decidir(est, cotacoes_t5(), dt(2, 12, 0), CAL)
    assert [(d.acao, d.motivo) for d in ds] == [(Acao.ENFILEIRAR, "perna_vinculada_nao_casa")]


def test_t5_a6_ordem_de_compra_ou_outro_subjacente_nao_aciona_r6():
    o = Ordem(id="T5W", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, ticker="WEGE3", qtd=100,
              gatilho=48.10)
    est = EstadoMotor(ordens=(o,), posicoes_opcao=(CALL,))
    cs = {"WEGE3": cot("WEGE3", 48.00, dt(2, 11, 59))}
    [d] = decidir(est, cs, dt(2, 12, 0), CAL)
    assert d.acao is Acao.EXECUTAR and d.grupo is None


# ------------------------------------------------------------ T4 (R7, vencimento)

O_T4 = Ordem(id="T4", tipo=TipoOrdem.VENCIMENTO, lado=Lado.COMPRA, ticker="VIVTL364W1",
             qtd=100, gatilho=36.40, perna_vinculada_id="CALL-VIVTL364W1")
# Fechamento oficial de VIVT3 em 04/12 não está na fixture (última barra 16:55,
# C 34,38) `[a confirmar]`: 34,38 é usado como "fechamento abaixo do strike".
# 36,90 é sintético (claramente acima do strike, sem depender do empate).


def est_t4():
    return EstadoMotor(ordens=(O_T4,), posicoes_opcao=(CALL,))


def fech(preco, as_of=None):
    return {"VIVT3": cot("VIVT3", preco, as_of or dt(4, 18, 0, 0), sessao=Sessao.FECHADO)}


def sem_preco_zero(ds):
    for d in ds:
        assert d.execucao is None or d.execucao.preco_execucao != 0.0
        assert not (d.lado is Lado.COMPRA and d.ticker == "VIVTL364W1")


def test_t4_as_10_00_do_incidente_enfileira():
    ds = decidir(est_t4(), fech(34.38, dt(3, 17, 0)), dt(4, 10, 0), CAL)
    assert [(d.acao, d.regra_id, d.motivo) for d in ds] == [
        (Acao.ENFILEIRAR, "R7-VENCIMENTO", "antes_do_fim_do_pregao")]
    sem_preco_zero(ds)


def test_t4_17_59_59_ainda_enfileira():
    ds = decidir(est_t4(), fech(34.38), dt(4, 17, 59, 59), CAL)
    assert [(d.acao, d.motivo) for d in ds] == [(Acao.ENFILEIRAR, "antes_do_fim_do_pregao")]


def test_t4_18_00_fechamento_abaixo_do_strike_vence_sem_exercicio():
    ds = decidir(est_t4(), fech(34.38), dt(4, 18, 0, 0), CAL)
    [d] = ds
    assert (d.acao, d.regra_id, d.evento) == (Acao.EXECUTAR, "R7-VENCIMENTO",
                                              Evento.VENCIMENTO_SEM_EXERCICIO)
    assert d.execucao is None and d.chave_idempotencia
    sem_preco_zero(ds)


def test_t4_fechamento_acima_do_strike_atribuicao_e_so_proposta():
    """NOTA (revisão A7): antes saía EXECUTAR com Execucao a 36,40, que um
    executor genérico aplicaria como venda real. D-08: sem efeito, proposto,
    aguarda o juiz de opções (Fase 3): ENFILEIRAR, sem Execucao nem chave."""
    [d] = decidir(est_t4(), fech(36.90), dt(4, 18, 1, 0), CAL)
    assert (d.acao, d.evento, d.motivo) == (
        Acao.ENFILEIRAR, Evento.ATRIBUICAO, "proposto_aguarda_juiz")
    assert (d.ticker, d.lado, d.qtd) == ("VIVT3", Lado.VENDA, 100)
    assert d.execucao is None and d.chave_idempotencia is None
    sem_preco_zero([d])


def test_t4_empate_e_sem_exercicio_regra_estrita():
    """OC 055/2026-VNC Anexo 3 nota 1: call exercida só se referência > strike.
    Diverge do "≥" do prompt: pendência do juiz da Fase 3 (ADR-028)."""
    [d] = decidir(est_t4(), fech(36.40), dt(4, 18, 0, 0), CAL)
    assert d.evento is Evento.VENCIMENTO_SEM_EXERCICIO


def test_t4_a12_laco_parado_na_noite_do_vencimento_usa_o_fechamento_historico():
    """CALL vence 04/12, laço parado até 07/12 10:30; a cotação corrente do
    VIVT3 já é de 07/12. Com o fechamento oficial de 04/12 no estado a R7
    processa (e a chave usa a data do vencimento)."""
    hoje = {"VIVT3": cot("VIVT3", 35.0, dt(7, 10, 29), sessao=Sessao.CONTINUO)}
    est = EstadoMotor(ordens=(O_T4,), posicoes_opcao=(CALL,),
                      fechamentos={("VIVT3", date(2026, 12, 4)):
                                   cot("VIVT3", 34.38, dt(4, 18, 0), sessao=Sessao.FECHADO)})
    [d] = decidir(est, hoje, dt(7, 10, 30), CAL)
    assert (d.acao, d.evento) == (Acao.EXECUTAR, Evento.VENCIMENTO_SEM_EXERCICIO)
    [ref] = decidir(est_t4(), fech(34.38), dt(4, 18, 0, 0), CAL)
    assert d.chave_idempotencia == ref.chave_idempotencia


def test_t4_a12_sem_fechamento_historico_o_atraso_e_explicito():
    hoje = {"VIVT3": cot("VIVT3", 35.0, dt(7, 10, 29))}
    [d] = decidir(est_t4(), hoje, dt(7, 10, 30), CAL)
    assert (d.acao, d.regra_id, d.motivo) == (
        Acao.ENFILEIRAR, "R7-VENCIMENTO", "vencimento_atrasado_sem_fechamento_historico")
    # no próprio dia, a espera pelo fechamento continua com o motivo antigo
    [d] = decidir(est_t4(), hoje, dt(4, 18, 0), CAL)
    assert d.motivo == "sem_fechamento_do_dia"


def test_t4_a11_cotacao_do_meio_do_call_de_fechamento_nao_e_fechamento():
    """Vencimento 04/12 (inverno): contínuo até 17:55, call até 18:00. Cotação
    de 17:56 ou 17:55:00 exato é do meio do leilão e pode inverter o exercício."""
    for as_of in (dt(4, 17, 55), dt(4, 17, 56), dt(4, 17, 59, 59)):
        ds = decidir(est_t4(), fech(36.50, as_of), dt(4, 18, 0, 0), CAL)
        assert [(d.acao, d.motivo) for d in ds] == [(Acao.ENFILEIRAR, "sem_fechamento_do_dia")]
    [d] = decidir(est_t4(), fech(36.50, dt(4, 18, 0)), dt(4, 18, 0, 0), CAL)
    assert d.motivo == "proposto_aguarda_juiz"


def test_t4_cotacao_das_16_00_nao_e_fechamento():
    ds = decidir(est_t4(), fech(34.38, dt(4, 16, 0)), dt(4, 18, 0, 0), CAL)
    assert [(d.acao, d.motivo) for d in ds] == [(Acao.ENFILEIRAR, "sem_fechamento_do_dia")]


def test_t4_processado_dias_depois_gera_a_mesma_decisao_e_chave():
    [a] = decidir(est_t4(), fech(34.38), dt(4, 18, 0, 0), CAL)
    [b] = decidir(est_t4(), fech(34.38), dt(7, 10, 0), CAL)
    assert a == b


def test_t4_reprocessar_com_chave_gravada_vira_nada():
    [a] = decidir(est_t4(), fech(34.38), dt(4, 18, 0, 0), CAL)
    [b] = decidir(EstadoMotor(ordens=(O_T4,), posicoes_opcao=(CALL,),
                              chaves_executadas=frozenset({a.chave_idempotencia})),
                  fech(34.38), dt(4, 18, 5), CAL)
    assert (b.acao, b.regra_id) == (Acao.NADA, "R8-IDEMPOTENCIA")


def test_t4_antes_do_dia_do_vencimento_nada():
    [d] = decidir(est_t4(), fech(34.38), dt(3, 12, 0), CAL)
    assert (d.acao, d.motivo) == (Acao.NADA, "antes_do_vencimento")
