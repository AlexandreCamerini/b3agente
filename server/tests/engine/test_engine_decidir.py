"""decidir(): precedência R1 -> R2 -> R3 -> R8 (Fase 52, plano 03, tarefa 2)."""
from datetime import date, datetime

import pytest

from boris_engine import (
    BRT, VERSAO_MOTOR, Acao, CalendarioB3, Cotacao, EstadoMotor, Lado, Ordem,
    Sessao, TipoOrdem,
)
from boris_engine.decidir import decidir
from boris_engine.idempotencia import chave_idempotencia

CAL = CalendarioB3()


def dt(d, h, m, s=0):
    return datetime(2026, 12, d, h, m, s, tzinfo=BRT)


def cot(preco, as_of, abertura=None, ticker="RENT3", sessao=Sessao.CONTINUO, negocio=True):
    # A1: a abertura só vale com prova; a faixa do dia aqui é a mínima coerente
    # (abertura e último dentro dela).
    mn = mx = None
    if abertura is not None:
        mn, mx = min(abertura, preco), max(abertura, preco)
    return Cotacao(ticker=ticker, preco=preco, as_of=as_of, fonte="brapi",
                   sessao=sessao, houve_negocio_no_dia=negocio, abertura=abertura,
                   minima=mn, maxima=mx)


def ordem(id_="O1", tipo=TipoOrdem.STOP_LOSS, lado=Lado.VENDA, gatilho=28.0,
          ticker="RENT3", criada_em=None, qtd=500):
    return Ordem(id=id_, tipo=tipo, lado=lado, ticker=ticker, qtd=qtd,
                 gatilho=gatilho, criada_em=criada_em)


def estado(*ordens, chaves=frozenset()):
    return EstadoMotor(ordens=tuple(ordens), chaves_executadas=frozenset(chaves))


def test_relogio_ingenuo_levanta():
    with pytest.raises(ValueError):
        decidir(estado(ordem()), {}, datetime(2026, 12, 11, 10, 12), CAL)


def test_criada_em_ingenua_levanta():
    o = ordem(criada_em=datetime(2026, 12, 9, 15, 0))
    with pytest.raises(ValueError):
        decidir(estado(o), {}, dt(11, 10, 12), CAL)


def test_ordem_crescente_de_id_e_determinismo():
    os_ = [ordem("B"), ordem("A"), ordem("C")]
    cots = {"RENT3": cot(27.94, dt(11, 10, 11), abertura=27.89)}
    a = decidir(estado(*os_), cots, dt(11, 10, 12), CAL)
    b = decidir(estado(*os_), cots, dt(11, 10, 12), CAL)
    assert [d.ordem_id for d in a] == ["A", "B", "C"]
    assert a == b


def test_sem_cotacao_enfileira_r1():
    [d] = decidir(estado(ordem()), {}, dt(11, 10, 12), CAL)
    assert (d.acao, d.regra_id, d.motivo) == (Acao.ENFILEIRAR, "R1-FRESCOR", "sem_cotacao")


def test_cotacao_reprovada_na_r1_enfileira_com_o_motivo():
    c = cot(27.16, dt(10, 17, 0))
    [d] = decidir(estado(ordem()), {"RENT3": c}, dt(11, 10, 5, 47), CAL)
    assert (d.acao, d.regra_id, d.motivo) == (Acao.ENFILEIRAR, "R1-FRESCOR", "fora_do_pregao_corrente")
    assert d.execucao is None


def test_calendario_fora_do_continuo_enfileira_mesmo_com_cotacao_continuo():
    # sábado 12/12/2026, 17:56; cotação do mesmo dia dizendo CONTINUO.
    c = cot(27.94, dt(12, 17, 55))
    [d] = decidir(estado(ordem()), {"RENT3": c}, dt(12, 17, 56), CAL)
    assert (d.acao, d.regra_id, d.motivo) == (
        Acao.ENFILEIRAR, "R1-FRESCOR", "fora_do_pregao_pelo_calendario")


def test_armada_antes_da_abertura_passa_pela_r2():
    o = ordem(criada_em=dt(9, 15, 0))
    [d] = decidir(estado(o), {"RENT3": cot(27.80, dt(11, 10, 11), abertura=27.89)},
                  dt(11, 10, 12), CAL)
    assert (d.acao, d.regra_id) == (Acao.EXECUTAR, "R2-GAP-ABERTURA")
    assert d.execucao.preco_execucao == 27.89


def test_criada_durante_o_pregao_pula_r2_e_vai_a_r3():
    o = ordem(criada_em=dt(11, 10, 3))
    [d] = decidir(estado(o), {"RENT3": cot(27.80, dt(11, 10, 11), abertura=27.89)},
                  dt(11, 10, 12), CAL)
    assert (d.acao, d.regra_id) == (Acao.EXECUTAR, "R3-PREGAO-CONTINUO")
    assert d.execucao.preco_execucao == 27.80


def test_criada_em_none_conta_como_criada_agora_r3():
    # NOTA (revisão A2): este guardião antes travava "None = armada antes da
    # abertura" (R2). Revertido: o default perigoso executava na abertura uma
    # ordem salva no meio do pregão (incidente 3, MGLU3). Sem prova -> R3.
    [d] = decidir(estado(ordem(criada_em=None)),
                  {"RENT3": cot(27.80, dt(11, 10, 11), abertura=27.89)}, dt(11, 10, 12), CAL)
    assert d.regra_id == "R3-PREGAO-CONTINUO"
    assert d.execucao.preco_execucao == 27.80


def test_a2_salva_no_meio_do_pregao_nao_executa_na_abertura():
    """11/12, abertura 27,89, mercado 28,50 às 14:00; stop de venda 28,00
    salvo sem criada_em: a R4 aceita e o tick de 14:01 NÃO pode executar a 27,89."""
    [d] = decidir(estado(ordem(criada_em=None)),
                  {"RENT3": cot(28.50, dt(11, 14, 1), abertura=27.89)}, dt(11, 14, 1, 5), CAL)
    assert (d.acao, d.regra_id) == (Acao.NADA, "R3-PREGAO-CONTINUO")


def test_execucao_traz_todos_os_campos_r2():
    o = ordem(criada_em=dt(9, 15, 0))
    c = cot(27.94, dt(11, 10, 11), abertura=27.89)
    [d] = decidir(estado(o), {"RENT3": c}, dt(11, 10, 12), CAL)
    k = chave_idempotencia("O1", date(2026, 12, 11), "R2-GAP-ABERTURA")
    e = d.execucao
    assert d.chave_idempotencia == k == e.chave_idempotencia
    assert (d.ticker, d.lado, d.qtd) == ("RENT3", Lado.VENDA, 500)
    assert e.ordem_id == "O1" and e.preco_gatilho == 28.0
    assert e.hora_gatilho == dt(11, 10, 0)
    assert e.hora_execucao == dt(11, 10, 12)
    assert e.cotacao_as_of == c.as_of and e.fonte == "brapi"
    assert e.regra_id == "R2-GAP-ABERTURA"
    assert e.versao_motor == VERSAO_MOTOR and e.atrasada is False


def test_execucao_r3_hora_gatilho_e_o_carimbo_da_cotacao():
    o = ordem(gatilho=9.70, ticker="MGLU3", criada_em=dt(4, 11, 0))
    c = cot(9.68, dt(4, 11, 51), ticker="MGLU3")
    [d] = decidir(estado(o), {"MGLU3": c}, dt(4, 11, 52), CAL)
    assert d.regra_id == "R3-PREGAO-CONTINUO"
    assert d.execucao.hora_gatilho == c.as_of
    assert d.execucao.preco_execucao == 9.68


def test_chave_ja_executada_vira_nada_r8():
    o = ordem(criada_em=dt(9, 15, 0))
    cots = {"RENT3": cot(27.94, dt(11, 10, 11), abertura=27.89)}
    [d1] = decidir(estado(o), cots, dt(11, 10, 12), CAL)
    [d2] = decidir(estado(o, chaves={d1.chave_idempotencia}), cots, dt(11, 10, 13), CAL)
    assert (d2.acao, d2.regra_id, d2.motivo) == (Acao.NADA, "R8-IDEMPOTENCIA", "ja_executada")
    assert d2.chave_idempotencia == d1.chave_idempotencia and d2.execucao is None


def test_chave_de_outra_regra_no_mesmo_pregao_tambem_bloqueia():
    """Executou pela R2 às 10:12; às 10:16 a R3 não pode executar a mesma ordem de novo."""
    o = ordem(criada_em=dt(9, 15, 0))
    k = chave_idempotencia("O1", date(2026, 12, 11), "R2-GAP-ABERTURA")
    # criada antes da abertura -> R2 de novo (mesma chave) ...
    [d] = decidir(estado(o, chaves={k}), {"RENT3": cot(27.80, dt(11, 10, 15, 30))},
                  dt(11, 10, 16), CAL)
    assert d.acao is Acao.NADA and d.regra_id == "R8-IDEMPOTENCIA"
    # ... e ordem criada no pregão (R3) com chave da R2 gravada também é barrada.
    o2 = ordem(criada_em=dt(11, 10, 3))
    [d] = decidir(estado(o2, chaves={chave_idempotencia("O1", date(2026, 12, 11), "R2-GAP-ABERTURA")}),
                  {"RENT3": cot(27.80, dt(11, 10, 15, 30))}, dt(11, 10, 16), CAL)
    assert d.acao is Acao.NADA and d.regra_id == "R8-IDEMPOTENCIA"


def test_gatilho_nao_atingido_devolve_nada_r3():
    o = ordem(gatilho=27.0, criada_em=dt(11, 10, 3))
    [d] = decidir(estado(o), {"RENT3": cot(27.94, dt(11, 10, 11))}, dt(11, 10, 12), CAL)
    assert (d.acao, d.regra_id, d.motivo) == (Acao.NADA, "R3-PREGAO-CONTINUO", "gatilho_nao_atingido")


def test_abertura_ausente_enfileira_r2():
    o = ordem(criada_em=dt(9, 15, 0))
    [d] = decidir(estado(o), {"RENT3": cot(27.80, dt(11, 10, 11))}, dt(11, 10, 12), CAL)
    assert (d.acao, d.regra_id, d.motivo) == (Acao.ENFILEIRAR, "R2-GAP-ABERTURA", "sem_abertura")


def test_vencimento_despachado_antes_do_portao_r1():
    """Sábado 18:00, sem cotação da opção: não pode sair ENFILEIRAR R1."""
    v = Ordem(id="V1", tipo=TipoOrdem.VENCIMENTO, lado=Lado.VENDA, ticker="VIVTL364W1",
              qtd=100, gatilho=36.4, perna_vinculada_id="P1")
    [d] = decidir(estado(v), {}, dt(12, 18, 0), CAL)
    # Atualizado no plano 04 (o ramo R7 ganhou corpo; antes devolvia NADA
    # "vencimento_avaliado_no_plano_04"). A intenção do guardião segue: o
    # vencimento nunca passa pelo portão R1 da opção. Sem a posição no estado
    # a R7 rejeita com motivo próprio.
    assert (d.acao, d.regra_id, d.motivo) == (Acao.REJEITAR, "R7-VENCIMENTO", "posicao_opcao_ausente")


def test_toda_decisao_tem_versao_do_motor():
    os_ = [ordem("A"), ordem("B", criada_em=dt(11, 10, 3)),
           Ordem(id="V", tipo=TipoOrdem.VENCIMENTO, lado=Lado.VENDA, ticker="X", qtd=1, gatilho=1.0)]
    ds = decidir(estado(*os_), {"RENT3": cot(27.80, dt(11, 10, 11), abertura=27.89)},
                 dt(11, 10, 12), CAL)
    assert len(ds) == 3 and all(d.versao_motor == VERSAO_MOTOR for d in ds)
    assert all(d.execucao is None or d.execucao.versao_motor == VERSAO_MOTOR for d in ds)


def test_a15_dedupe_vem_antes_do_portao_r1():
    """Revisão A15: ordem já executada hoje não volta como 'na fila' (ENFILEIRAR
    R1) quando a cotação do tick seguinte está velha ou o pregão não é contínuo:
    é NADA R8, para o executor não reexibi-la como pendente."""
    o = ordem(criada_em=dt(9, 15, 0))
    k = chave_idempotencia("O1", date(2026, 12, 11), "R2-GAP-ABERTURA")
    velha = cot(27.80, dt(11, 10, 12), abertura=27.89)
    [d] = decidir(estado(o, chaves={k}), {"RENT3": velha}, dt(11, 10, 40), CAL)
    assert (d.acao, d.regra_id, d.motivo) == (Acao.NADA, "R8-IDEMPOTENCIA", "ja_executada")
    assert d.chave_idempotencia == k
    # sem cotação nenhuma, ou fora do contínuo, o resultado é o mesmo
    [d] = decidir(estado(o, chaves={k}), {}, dt(11, 10, 40), CAL)
    assert d.regra_id == "R8-IDEMPOTENCIA"
    [d] = decidir(estado(o, chaves={k}), {"RENT3": velha}, dt(11, 18, 30), CAL)
    assert d.regra_id == "R8-IDEMPOTENCIA"


def test_a3_r2_so_na_janela_da_abertura_depois_vira_pior_caso():
    """Stop de venda 28,00 armado antes, abertura 27,89. 1ª cotação fresca só
    às 15:00 com último 26,00: nunca vender a 27,89 (R$ 1,89 acima do mercado)."""
    o = ordem(criada_em=dt(10, 15, 0))
    [d] = decidir(estado(o), {"RENT3": cot(26.00, dt(11, 15, 0), abertura=27.89)},
                  dt(11, 15, 1), CAL)
    assert d.acao is Acao.EXECUTAR and d.regra_id == "R3-PREGAO-CONTINUO"
    assert d.execucao.preco_execucao == 26.00
    assert d.execucao.hora_gatilho == dt(11, 10, 0)  # o gap foi na abertura
    # mesmo caso dentro da janela (10:12) mantém o T1: 27,89
    [d] = decidir(estado(o), {"RENT3": cot(27.80, dt(11, 10, 11), abertura=27.89)},
                  dt(11, 10, 12), CAL)
    assert (d.regra_id, d.execucao.preco_execucao) == ("R2-GAP-ABERTURA", 27.89)


def test_a3_t3_gap_real_com_lacuna_executa_no_1o_tick_valido_r5():
    """VIVT3 abre a 34,40 < stop 34,50, laço parado, 1º tick válido a 33,00:
    R5 a 33,00, nunca R2 a 34,40."""
    o = ordem("V", gatilho=34.50, ticker="VIVT3", criada_em=dt(9, 18, 0), qtd=100)
    est = EstadoMotor(ordens=(o,), ultimo_tick_em=dt(10, 10, 0))
    [d] = decidir(est, {"VIVT3": cot(33.00, dt(10, 12, 41), abertura=34.40, ticker="VIVT3")},
                  dt(10, 12, 42), CAL)
    assert (d.acao, d.regra_id, d.execucao.preco_execucao, d.execucao.atrasada) == (
        Acao.EXECUTAR, "R5-ATRASO", 33.00, True)


def test_a4_alvo_armado_antes_com_ultimo_abaixo_do_limite_nao_executa():
    o = ordem(tipo=TipoOrdem.ALVO, gatilho=28.0, criada_em=dt(10, 15, 0))
    [d] = decidir(estado(o), {"RENT3": cot(27.50, dt(11, 14, 1), abertura=28.10)},
                  dt(11, 14, 1, 5), CAL)
    assert d.acao is Acao.NADA and d.execucao is None


def test_a1_abertura_do_dia_anterior_nao_vira_execucao():
    """Cotação com abertura 27,16 e mínima do dia 27,68: ENFILEIRAR, nunca 27,16."""
    o = ordem(criada_em=dt(10, 15, 0))
    c = Cotacao(ticker="RENT3", preco=27.80, as_of=dt(11, 10, 6), fonte="brapi",
                sessao=Sessao.CONTINUO, houve_negocio_no_dia=True,
                abertura=27.16, minima=27.68, maxima=27.95)
    [d] = decidir(estado(o), {"RENT3": c}, dt(11, 10, 7), CAL)
    assert (d.acao, d.regra_id, d.motivo) == (Acao.ENFILEIRAR, "R2-GAP-ABERTURA",
                                              "abertura_inconsistente")
    assert d.execucao is None


def test_a1_abertura_confere_com_o_primeiro_candle_5m_do_dia():
    from boris_engine import Candle5m
    o = ordem(criada_em=dt(10, 15, 0))
    c = Cotacao(ticker="RENT3", preco=27.80, as_of=dt(11, 10, 11), fonte="brapi",
                sessao=Sessao.CONTINUO, houve_negocio_no_dia=True, abertura=27.16)
    cand = {"RENT3": (Candle5m(dt(11, 10, 10), 27.89, 28.16, 27.78, 27.94),)}
    est = EstadoMotor(ordens=(o,), candles5m=cand)
    [d] = decidir(est, {"RENT3": c}, dt(11, 10, 12), CAL)
    assert d.motivo == "abertura_inconsistente"


def test_a13_stop_e_trailing_da_mesma_posicao_geram_uma_execucao_so():
    """RENT3 posição 500, STOP_LOSS 28,00 e TRAILING 28,50, último 27,80: antes
    saíam duas vendas de 500 (1.000 de uma posição de 500)."""
    a = ordem("A-STOP", TipoOrdem.STOP_LOSS, gatilho=28.0, criada_em=dt(11, 10, 3))
    b = ordem("B-TRAIL", TipoOrdem.TRAILING, gatilho=28.5, criada_em=dt(11, 10, 3))
    cots = {"RENT3": cot(27.80, dt(11, 10, 11))}
    ds = decidir(estado(b, a), cots, dt(11, 10, 12), CAL)
    assert [(d.ordem_id, d.acao) for d in ds] == [
        ("A-STOP", Acao.EXECUTAR), ("B-TRAIL", Acao.NADA)]
    assert ds[1].motivo == "saida_concorrente_na_mesma_posicao" and ds[1].execucao is None
    # tick seguinte, com a chave da executada gravada: nenhuma das duas sai
    ds2 = decidir(estado(b, a, chaves={ds[0].chave_idempotencia}), cots, dt(11, 10, 14), CAL)
    assert [d.acao for d in ds2] == [Acao.NADA, Acao.NADA]
    assert [d.regra_id for d in ds2] == ["R8-IDEMPOTENCIA"] * 2


def test_a13_ordens_de_tickers_ou_lados_diferentes_nao_se_excluem():
    a = ordem("A", criada_em=dt(11, 10, 3))
    b = ordem("B", ticker="VIVT3", gatilho=34.5, criada_em=dt(11, 10, 3))
    c = ordem("C", lado=Lado.COMPRA, tipo=TipoOrdem.STOP_LOSS, gatilho=27.5, criada_em=dt(11, 10, 3))
    cots = {"RENT3": cot(27.80, dt(11, 10, 11)),
            "VIVT3": cot(34.0, dt(11, 10, 11), ticker="VIVT3")}
    ds = decidir(estado(a, b, c), cots, dt(11, 10, 12), CAL)
    assert [d.acao for d in ds] == [Acao.EXECUTAR, Acao.EXECUTAR, Acao.EXECUTAR]
