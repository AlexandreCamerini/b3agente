"""Montagem do estado do motor por escopo e chamada a `boris_engine.decidir`
(Fase 53, plano 05).

Separa "o que o motor vê" (aqui) de "como a decisão é aplicada" (53-06) e "quem
chama" (53-09/53-10). Síncrono, sem rede, sem `await`: recebe `quotes_data` já
buscado pelo ciclo. Não importa `agent` nem `main`.

Escritas: nenhuma na carteira, exceto a marca D-13 (só com `persistir_marcas`,
via `store.atualizar_marca_nao_validado`; o carimbo `<marco>CriadaEm` NUNCA é
regravado aqui) e o marcador GLOBAL do piso de armação (`motorPisoArmacao`,
user_id=None), em on e em sombra.

Decisões que moram aqui:
- D-04: só A1 (STOP_LOSS e ALVO de ação). Nenhuma Ordem VENCIMENTO/TRAILING,
  nenhuma entrada; `fechamentos` e `candles5m` vão vazios ao EstadoMotor.
- D-09 (trade-off aceito pelo Alex): o motor recebe TODAS as CALLs vendidas
  abertas e nenhuma Ordem tem `perna_vinculada_id`; opção com dado corrompido
  bloqueia a ação (ou o usuário todo), nunca é omitida; só cotação de AÇÃO
  chega ao motor; guarda determinística `qty_livre(pos) < qty` (lastro).
- D-05: a Ordem usa o marco já catracado (posição efetiva) e o carimbo gravado
  (`stopCriadaEm`/`alvoCriadaEm`) como `criada_em`; sem carimbo = None (R3).
- D-12: `ultimo_tick_em` vem do kv global `motorUltimoTick`, nunca por usuário.
- H-02/H-05/H-06/H-08: `max_idade_s` ao vivo, `CalendarioPregao`,
  `corte_vencimento_do_dia`; `limiar_lacuna_s` fica no padrão do motor.
- D-13 (Gate 53-13 item 4 e Esclarecimento; DECISIONS "Fase 53: regra da D-13
  depois do gate 53-13", itens 1, 3, 5 e 6 e "Item 4 (revisado, 2026-12-13):
  piso de armação", confirmados pelo Alex em 2026-12-13, resposta literal "A").
- A13: o motor executa UMA saída por posição por tick e devolve NADA para a
  irmã; a venda total remove a posição e as irmãs deixam de ser montadas.
"""
from __future__ import annotations

import dataclasses
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from boris_engine import decidir, regras
from boris_engine.tipos import (BRT, EstadoMotor, Lado, Ordem, PosicaoOpcao, Sessao,
                                TipoOrdem)

from . import candle_cache, db, frescor, motor_insumos, obslog, pregao, store
from .calendario_pregao import CalendarioPregao

CHAVE_ULTIMO_TICK = "motorUltimoTick"
CHAVE_PISO = "motorPisoArmacao"

RESULTADOS_REVALIDACAO = ("pendente", "fora_do_continuo", "limpar_legitimo",
                          "limpar_rearme", "gap_legitimo", "lado_errado",
                          "marco_inativo", "dado_corrompido")

_MARCOS = ("stop", "alvo")
_AUSENTE = object()


# --------------------------------------------------------------------------
# helpers puros
# --------------------------------------------------------------------------
def _num_ok(v) -> bool:
    return (isinstance(v, (int, float)) and not isinstance(v, bool)
            and math.isfinite(v) and v > 0)


def _qty_int(v):
    """qty int > 0 (aceita "100" e 100.0; recusa 100.5, "x", 0, bool) ou None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v if v > 0 else None
    if isinstance(v, str):
        try:
            v = float(v.strip())
        except ValueError:
            return None
    if isinstance(v, float) and math.isfinite(v) and v.is_integer() and v > 0:
        return int(v)
    return None


def _iso_aware(v):
    if not isinstance(v, str) or not v.strip():
        return None
    try:
        dt = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else None


def _marca_do(pos: dict, marco: str):
    marcas = pos.get("marcoNaoValidado") if isinstance(pos, dict) else None
    return marcas.get(marco, _AUSENTE) if isinstance(marcas, dict) else _AUSENTE


def ordem_id(escopo, pos: dict, marco: str) -> str:
    """R-05/D-05: escopo:ticker:posicaoId:marco:carimbo. Recompra gera posicaoId
    novo; carimbo ausente = 'sem-carimbo'; posição sem posicaoId = 'legado'."""
    return ":".join([
        str(escopo) if escopo else "__anon__",
        str(pos.get("t")),
        str(pos.get("posicaoId") or "legado"),
        marco,
        str(pos.get(f"{marco}CriadaEm") or "sem-carimbo"),
    ])


def _bloqueio(pos: dict, marco: str, motivo: str) -> dict:
    return {"t": pos.get("t"), "marco": marco, "motivo": motivo,
            "preco_gatilho": pos.get(marco)}


def _tickers_de(posicoes) -> list:
    vistos: list = []
    for p in posicoes or []:
        t = p.get("t") if isinstance(p, dict) else None
        if isinstance(t, str) and t and t not in vistos:
            vistos.append(t)
    return vistos


# --------------------------------------------------------------------------
# ordens (D-04, D-05, D-09)
# --------------------------------------------------------------------------
def montar_ordens(escopo, posicoes_efetivas, par):
    """(ordens [(Ordem, pos, marco)], bloqueios). Recebe posições EFETIVAS já
    catracadas pelo agente (D-05). Dado corrompido vira bloqueio, nunca
    exceção (R-17). Tipo de stop é sempre STOP_LOSS (OQ6; rótulos na Fase 4)."""
    rules = (par or {}).get("rules") or {}
    ordens: list = []
    bloqueios: list = []
    for pos in posicoes_efetivas or []:
        if not isinstance(pos, dict):
            continue
        try:
            armados = [m for m in _MARCOS if rules.get(m) and _num_ok(pos.get(m))]
            if not armados:
                continue
            qtd = _qty_int(pos.get("qty"))
            if qtd is None:
                bloqueios += [_bloqueio(pos, m, "dado_corrompido") for m in armados]
                continue
            if store.qty_livre(pos) < qtd:
                bloqueios += [_bloqueio(pos, m, "lastro") for m in armados]
                continue
            marcas = pos.get("marcoNaoValidado")
            if marcas is not None and not isinstance(marcas, dict):
                bloqueios += [_bloqueio(pos, m, "dado_corrompido") for m in armados]
                continue
            for m in armados:
                if isinstance(marcas, dict) and m in marcas:
                    marca = marcas[m]
                    estado = marca.get("estado") if isinstance(marca, dict) else None
                    motivo = ("nao_validado_aguardando" if estado == "pendente"
                              else "lado_errado_ao_salvar")
                    bloqueios.append(_bloqueio(pos, m, motivo))
                    continue
                o = Ordem(id=ordem_id(escopo, pos, m),
                          tipo=TipoOrdem.STOP_LOSS if m == "stop" else TipoOrdem.ALVO,
                          lado=Lado.VENDA, ticker=pos["t"], qtd=qtd,
                          gatilho=float(pos[m]),
                          criada_em=_iso_aware(pos.get(f"{m}CriadaEm")))
                ordens.append((o, pos, m))
        except Exception as e:  # noqa: BLE001 - R-17: dado ruim não derruba o ciclo
            obslog.log("motor", "posicao ilegivel ao montar ordens", level="warn",
                       t=pos.get("t"), erro=repr(e))
            bloqueios += [_bloqueio(pos, m, "dado_corrompido") for m in _MARCOS
                          if rules.get(m) and pos.get(m) is not None]
    return ordens, bloqueios


def montar_posicoes_opcao(option_positions):
    """(posicoes, subjacentes_bloqueados, bloqueio_global). D-09. Nunca preenche
    `perna_vinculada_id`. `id` e `ticker` da opção = `id` de optionPositions
    (contractSymbol, ADR-003 `docs/adr/003-identidade-posicao-opcao.md`);
    `subjacente` = `underlying`."""
    posicoes: list = []
    bloqueados: set = set()
    if option_positions is None:
        return (), bloqueados, False
    if not isinstance(option_positions, (list, tuple)):
        return (), bloqueados, True
    glob = False
    for op in option_positions:
        if not isinstance(op, dict):
            glob = True
            continue
        if str(op.get("side") or "").strip().lower() != "vendida":
            continue  # comprada: sem obrigação de lastro
        tipo = str(op.get("optionType") or "").strip().lower()
        if tipo == "put":
            continue
        und = op.get("underlying")
        if not isinstance(und, str) or not und.strip():
            glob = True
            continue
        und = und.strip()
        try:
            if tipo != "call":
                raise ValueError("optionType ilegível")
            cid = op.get("id")
            if not isinstance(cid, str) or not cid.strip():
                raise ValueError("id ilegível")
            qtd = _qty_int(op.get("qty"))
            if qtd is None:
                raise ValueError("qty ilegível")
            strike = op.get("strike")
            if isinstance(strike, bool) or not isinstance(strike, (int, float)):
                raise ValueError("strike ilegível")
            venc = date.fromisoformat(str(op.get("expiration"))[:10])
            posicoes.append(PosicaoOpcao(id=cid.strip(), ticker=cid.strip(),
                                         subjacente=und, tipo_opcao="CALL",
                                         posicao="VENDIDA", qtd=qtd,
                                         strike=float(strike), vencimento=venc))
        except (ValueError, TypeError, OverflowError) as e:
            obslog.log("motor", "opcao vendida ilegivel; subjacente bloqueado",
                       level="warn", underlying=und, erro=repr(e))
            bloqueados.add(und)
    return tuple(posicoes), bloqueados, glob


# --------------------------------------------------------------------------
# cotações (R-04.1, D-08)
# --------------------------------------------------------------------------
def vela_do_pregao_anterior(t: str, hoje: date):
    """D-08 (revisão 2): vela diária do PREGÃO ANTERIOR a `hoje`, só de
    `candle_cache.peek` (sem rede, sem orçamento). Escolhida por `date`, nunca
    `[-1]` (a última vela pode ser a de hoje, via `atualiza_vela_do_dia`).
    None se ausente. Filtro heurístico: a garantia é a medição D-08 (53-12)."""
    alvo = None
    for i in range(1, 11):
        d = hoje - timedelta(days=i)
        if pregao.is_trading_day(d):
            alvo = d.isoformat()
            break
    if alvo is None:
        return None
    try:
        velas = candle_cache.peek(t, "1d")
    except Exception:  # noqa: BLE001 - cache ilegível = sem filtro
        return None
    for c in velas or []:
        if isinstance(c, dict) and c.get("date") == alvo:
            return c
    return None


def primeira_barra_intraday_do_dia(t: str, hoje: date):
    """D-08 (medição, 2026-12-21): 1ª barra de 15 min de `hoje` no cache intraday,
    só de `candle_cache.peek` (sem rede, sem orçamento; o intraday vive em memória,
    L2 desligado). Escolhida pelo prefixo da `date` ("AAAA-MM-DD HH:MM", fuso da
    bolsa), a mais cedo do dia. None se ausente. SÓ MEDIÇÃO: nada no motor lê isto;
    serve para decidir, com dado real, se o open da vela intraday cabe na janela de
    20 min do D-08."""
    try:
        velas = candle_cache.peek(t, "15m")
    except Exception:  # noqa: BLE001 - cache ilegível = sem medição
        return None
    pref = hoje.isoformat()
    melhor = None
    for c in velas or []:
        d = c.get("date") if isinstance(c, dict) else None
        if isinstance(d, str) and d.startswith(pref) and (melhor is None or d < melhor["date"]):
            melhor = c
    return melhor


def montar_cotacoes(tickers_acao, quotes_data, agora, cal) -> dict:
    """R-04.1: só cotação de AÇÃO dos tickers pedidos; ticker sem cotação válida
    não entra; o que mais houver no getter (opções) é descartado."""
    agora_brt = agora.astimezone(BRT)
    saida: dict = {}
    if not isinstance(quotes_data, Mapping):
        return saida
    for t in tickers_acao:
        c = motor_insumos.cotacao_do_getter(
            t, quotes_data.get(t), agora_brt, cal,
            vespera=vela_do_pregao_anterior(t, agora_brt.date()))
        if c is not None:
            saida[t] = c
    return saida


# --------------------------------------------------------------------------
# D-13: revalidação da marca "não validado"
# --------------------------------------------------------------------------
def _marco_efetivo_ok(pos: dict, marco: str) -> bool:
    return _num_ok(pos.get(marco))


def _composicao_gap(pos, marco, marca, cotacao, cal) -> bool:
    """C = (i) ∧ (ii) ∧ (iii) (Esclarecimento do item 4 + item 5). Total e
    fail-closed: qualquer defeito ou exceção -> False.
    (i) salvoEm (instante do SALVAMENTO, não refEm) < início do contínuo do
        pregão da 1ª cotação válida (estrito);
    (ii) precoRefSalvar numérico finito > 0 E refEm com fuso >= início do
        contínuo do último pregão ENCERRADO antes de salvoEm (referência velha
        não prova o lado certo do último fechamento, DECISIONS item 5);
    (iii) referência estritamente do lado certo do marco EFETIVO (stop: ref >
        gatilho; alvo: ref < gatilho)."""
    try:
        if not _marco_efetivo_ok(pos, marco) or not isinstance(marca, dict) \
                or cotacao is None or cotacao.as_of is None:
            return False
        g = float(pos[marco])
        salvo = _iso_aware(marca.get("salvoEm"))
        if salvo is None:
            return False
        dia = cotacao.as_of.astimezone(BRT).date()
        ini = cal.inicio_continuo(dia)
        if ini is None or not (salvo < ini):
            return False
        ref = marca.get("precoRefSalvar")
        if not _num_ok(ref):
            return False
        ref_em = _iso_aware(marca.get("refEm"))
        if ref_em is None:
            return False
        d_ref = None
        d0 = salvo.astimezone(BRT).date()
        for i in range(11):
            d = d0 - timedelta(days=i)
            fim = cal.fim_continuo(d)
            if fim is not None and fim <= salvo:
                d_ref = d
                break
        if d_ref is None or ref_em < cal.inicio_continuo(d_ref):
            return False
        return ref > g if marco == "stop" else ref < g
    except Exception:  # noqa: BLE001 - fail-closed
        return False


def revalidar_nao_validado(pos, marco, q, agora, cal) -> str:
    """D-13 (variante estreita com adendo; Gate 53-13 item 4). Devolve um de
    RESULTADOS_REVALIDACAO; nunca levanta por dado de posição. Nunca lê nem
    escreve `criada_em`/`<marco>CriadaEm`: depois de gap_legitimo ou
    limpar_legitimo a Ordem usa o carimbo gravado (D-05), nunca salvoEm; o
    rearme de limpar_rearme é do `decidir_escopo` (piso de armação).

    Caso T1 (stop salvo na véspera): com referência do lado certo vira
    gap_legitimo (vende na abertura); sem referência, com 27,50 (erro de
    digitação noturno) ou igual ao stop vira lado_errado. Caminho MGLU3 (stop
    salvo durante o contínuo, já cruzado) é lado_errado qualquer que seja a
    referência. Marca lado_errado/desconhecida só limpa com cotação válida do
    lado certo (adendo, sempre limpar_rearme) e NUNCA refaz (i)(ii)(iii)."""
    # Guarda de entrada: agent._pos_efetiva/marcos_efetivos zeram o marco
    # inválido sem apagar a marca; validar_ao_salvar faria float(None).
    if not _marco_efetivo_ok(pos, marco):
        return "marco_inativo"
    qtd = _qty_int(pos.get("qty"))
    if qtd is None:
        return "dado_corrompido"
    marca = _marca_do(pos, marco)
    estado = marca.get("estado") if isinstance(marca, dict) else None
    if estado not in ("pendente", "lado_errado"):
        obslog.log("motor", "marca nao validado com estado desconhecido", level="warn",
                   t=pos.get("t"), marco=marco, estado=repr(estado))
        estado = "lado_errado"
    agora_brt = agora.astimezone(BRT)
    # Regra (4): cotação válida = a checagem do decidir (R1 + contínuo).
    if cal.sessao_em(agora_brt) is not Sessao.CONTINUO:
        return "fora_do_continuo"
    t = pos["t"]
    v = motor_insumos.validar_ao_salvar(t, marco, pos[marco], qtd, q, agora_brt, cal)
    status = v.get("status")
    if estado == "lado_errado":
        return "limpar_rearme" if status == "ok" else "lado_errado"
    if status == "nao_validado":
        return "pendente"
    cotacao = motor_insumos.cotacao_do_getter(t, q, agora_brt, cal)
    c_vale = _composicao_gap(pos, marco, marca, cotacao, cal)
    if status == "ok":
        return "limpar_legitimo" if c_vale else "limpar_rearme"
    if status == "lado_errado":
        return "gap_legitimo" if c_vale else "lado_errado"
    return "pendente"


# --------------------------------------------------------------------------
# último tick (D-12) e piso de armação (D-13 item 4 revisado, leitura (A))
# --------------------------------------------------------------------------
def ler_ultimo_tick(conn):
    v = db.kv_get(conn, CHAVE_ULTIMO_TICK, None, user_id=None)
    ts = v.get("ts") if isinstance(v, dict) else None
    if isinstance(ts, bool) or not isinstance(ts, (int, float)) or not math.isfinite(ts) or ts <= 0:
        return None
    try:
        return datetime.fromtimestamp(ts, tz=BRT)
    except (OverflowError, OSError, ValueError):
        return None


# Estado de PROCESSO (nunca persistido: no restart "o 1º tick é o atual").
_ESTADO_TICK: dict = {"primeiro": {}, "observados": {}, "espelho": {}}


def reiniciar_estado_tick() -> None:
    for k in _ESTADO_TICK:
        _ESTADO_TICK[k] = {}


def _dia_estado(chave: str, dia: date, padrao):
    """Estado do dia; o dict de outro pregão é descartado."""
    d = _ESTADO_TICK[chave]
    if dia not in d:
        d.clear()
        d[dia] = padrao
    return d[dia]


def registrar_tick(agora: datetime, cal) -> datetime:
    """Início de cada tick do laço (53-10): devolve `tick_em` (agora em BRT) e
    fixa o 1º tick do contínuo do dia neste processo. Não guarda "tick atual":
    o tick viaja por parâmetro."""
    b = agora.astimezone(BRT)
    if cal.sessao_em(b) is Sessao.CONTINUO:
        d = _ESTADO_TICK["primeiro"]
        if b.date() not in d:
            d.clear()
            d[b.date()] = b
    return b


def ler_marcadores(conn, dia: date) -> dict:
    v = db.kv_get(conn, CHAVE_PISO, _AUSENTE, user_id=None)
    if v is _AUSENTE:
        existe = conn.execute("SELECT 1 FROM kv WHERE key = ?",
                              (db._scoped(CHAVE_PISO, None),)).fetchone()
        if existe:
            obslog.log("motor", "marcador do piso de armacao corrompido", level="warn")
        return {}
    if not isinstance(v, dict) or not isinstance(v.get("tickers"), dict):
        obslog.log("motor", "marcador do piso de armacao corrompido", level="warn")
        return {}
    if v.get("pregao") != dia.isoformat():
        return {}
    return dict(v["tickers"])


def piso_de_armacao(marcadores, espelho, observado_em, t, tick_em, primeiro, agora):
    """PURA. Piso de armação do ticker `t` (None = sem piso). Ordem:
    fora do laço -> agora; marcador de tick anterior -> seu asOf; marcador
    malformado -> tick_em (fail-closed); espelho de tick anterior -> seu asOf;
    ticker observado antes do tick -> None (tick de nascimento: o gap pode
    sair); 1º tick do processo anterior ao atual (ticker não observado) -> ele;
    senão None."""
    if tick_em is None:
        return agora
    m = (marcadores or {}).get(t)
    if m is not None:
        as_of = _iso_aware(m.get("asOf")) if isinstance(m, dict) else None
        tk = _iso_aware(m.get("tick")) if isinstance(m, dict) else None
        if as_of is None or tk is None:
            obslog.log("motor", "marcador do piso malformado", level="warn", t=t)
            return tick_em
        if tk < tick_em:
            return as_of
    e = (espelho or {}).get(t)
    if isinstance(e, dict):
        as_of = _iso_aware(e.get("asOf")) if isinstance(e.get("asOf"), str) else e.get("asOf")
        tk = _iso_aware(e.get("tick")) if isinstance(e.get("tick"), str) else e.get("tick")
        if isinstance(as_of, datetime) and isinstance(tk, datetime) and tk < tick_em:
            return as_of
    if observado_em is not None and observado_em < tick_em:
        return None
    if primeiro is not None and primeiro < tick_em:
        return primeiro
    return None


def cotacao_valida_para_motor(c, agora_brt, cal) -> bool:
    """A mesma checagem do `decidir`: R1 (frescor ao vivo) E contínuo."""
    if c is None:
        return False
    ok, _ = regras.avaliar_frescor(c, agora_brt, frescor.max_idade_s(),
                                   inicio_continuo=cal.inicio_continuo(agora_brt.date()))
    return bool(ok) and cal.sessao_em(agora_brt) is Sessao.CONTINUO


# --------------------------------------------------------------------------
# decidir_escopo
# --------------------------------------------------------------------------
@dataclass
class ContextoDecisao:
    decisoes: list = field(default_factory=list)
    ordens: dict = field(default_factory=dict)       # ordem_id -> (Ordem, pos, marco)
    cotacoes: dict = field(default_factory=dict)
    bloqueios: list = field(default_factory=list)
    revalidacoes: list = field(default_factory=list)  # {t, marco, resultado, referencia, piso_rearme}
    pisos: dict = field(default_factory=dict)         # ticker -> ISO do piso aplicado | None
    tick_em: datetime | None = None
    ultimo_tick_em: datetime | None = None
    agora: datetime | None = None


def _sem_marco(pos: dict, marco: str, *, desarmar: bool) -> dict:
    """Cópia local (nunca muta `pos` nem o dict aninhado). A marca do marco
    sai sempre; o valor do marco só sai se `desarmar`."""
    novo = dict(pos)
    marcas = {k: v for k, v in (pos.get("marcoNaoValidado") or {}).items() if k != marco}
    if marcas:
        novo["marcoNaoValidado"] = marcas
    else:
        novo.pop("marcoNaoValidado", None)
    if desarmar:
        novo[marco] = None
    return novo


def decidir_escopo(conn, escopo, posicoes_efetivas, option_positions, par, quotes_data,
                   agora, *, chaves=None, persistir_marcas=True, tick_em=None,
                   tickers_observados=None) -> ContextoDecisao:
    agora_brt = agora.astimezone(BRT)
    dia = agora_brt.date()
    cal = CalendarioPregao()  # UM por chamada: o mesmo vai à D-13, às cotações e ao decidir
    posicoes = [p for p in (posicoes_efetivas or []) if isinstance(p, dict)]
    tickers_acao = _tickers_de(posicoes)
    ctx = ContextoDecisao(tick_em=tick_em, agora=agora_brt)

    # 0b) piso de armação, ANTES de qualquer escrita deste tick (retratos lidos UMA vez)
    if tick_em is None:
        pisos = {t: agora_brt for t in tickers_acao}
        marcadores: dict = {}
        espelho_antes: dict = {}
        observados_antes: dict = {}
    else:
        primeiro = _ESTADO_TICK["primeiro"].get(dia)
        marcadores = ler_marcadores(conn, dia)
        espelho_antes = dict(_ESTADO_TICK["espelho"].get(dia) or {})
        observados_antes = dict(_ESTADO_TICK["observados"].get(dia) or {})
        pisos = {t: piso_de_armacao(marcadores, espelho_antes, observados_antes.get(t), t,
                                    tick_em, primeiro, agora_brt) for t in tickers_acao}
    ctx.pisos = {t: (p.isoformat() if p is not None else None) for t, p in pisos.items()}

    # 1) revalidação D-13 por (posição, marco), cada uma no seu try (R-17)
    quotes = quotes_data if isinstance(quotes_data, Mapping) else {}
    piso_rearme: dict = {}
    efetivas: list = []
    for pos in posicoes:
        nova = pos
        marcas = pos.get("marcoNaoValidado")
        if isinstance(marcas, dict):
            for marco in _MARCOS:
                t = pos.get("t")
                if marco not in marcas or not isinstance(t, str):
                    continue
                marca = marcas[marco]
                estado = marca.get("estado") if isinstance(marca, dict) else None
                bloq_estado = ("nao_validado_aguardando" if estado == "pendente"
                               else "lado_errado_ao_salvar")
                try:
                    q = quotes.get(t)
                    res = revalidar_nao_validado(pos, marco, q, agora, cal)
                    reg = {"t": t, "marco": marco, "resultado": res,
                           "referencia": marca.get("precoRefSalvar") if isinstance(marca, dict) else None,
                           "piso_rearme": None}
                    desarmar, bloq = True, None
                    if res == "marco_inativo":
                        obslog.log("motor", "marco inativo com marca; pulado", t=t, marco=marco)
                    elif res == "dado_corrompido":
                        bloq = "dado_corrompido"
                    elif res == "pendente":
                        bloq = "nao_validado_aguardando"
                    elif res == "lado_errado":
                        bloq = "lado_errado_ao_salvar"
                        if persistir_marcas and estado != "lado_errado":
                            store.atualizar_marca_nao_validado(conn, t, marco, "lado_errado",
                                                               user_id=escopo)
                    elif res == "fora_do_continuo" or tick_em is None:
                        # Fora do laço a marca só PIORA (revisão final, warning (b)):
                        # limpar não nasce marcador e o piso de rearme é só do tick.
                        bloq = bloq_estado
                    else:  # gap_legitimo | limpar_legitimo | limpar_rearme, dentro do laço
                        desarmar = False
                        if persistir_marcas:
                            store.atualizar_marca_nao_validado(conn, t, marco, "limpar",
                                                               user_id=escopo)
                        if res == "limpar_rearme":
                            c = motor_insumos.cotacao_do_getter(t, q, agora_brt, cal)
                            piso_rearme[(t, marco)] = c.as_of
                            reg["piso_rearme"] = c.as_of.isoformat()
                    ctx.revalidacoes.append(reg)
                    if bloq:
                        ctx.bloqueios.append(_bloqueio(pos, marco, bloq))
                    nova = _sem_marco(nova, marco, desarmar=desarmar)
                except Exception as e:  # noqa: BLE001 - R-17: só este marco, fail-closed
                    obslog.log("motor", "revalidacao D-13 falhou; marco bloqueado",
                               level="warn", t=t, marco=marco, erro=repr(e))
                    ctx.revalidacoes.append({"t": t, "marco": marco,
                                             "resultado": "dado_corrompido",
                                             "referencia": None, "piso_rearme": None})
                    ctx.bloqueios.append(_bloqueio(pos, marco, "dado_corrompido"))
                    nova = _sem_marco(nova, marco, desarmar=True)
        efetivas.append(nova)

    # 2) ordens
    ordens, bloq_ord = montar_ordens(escopo, efetivas, par)
    ctx.bloqueios += bloq_ord

    # 2b) criada_em efetivo (item 4 revisado + piso de rearme do tick de nascimento);
    #     o id continua derivado do carimbo GRAVADO (R-05); nada vai ao kv.
    ordens_ef: list = []
    for o, pos, marco in ordens:
        if o.criada_em is not None:
            ef = o.criada_em
            p = pisos.get(o.ticker)
            if p is not None:
                ef = max(ef, p)
            pr = piso_rearme.get((o.ticker, marco))
            if pr is not None:
                ef = max(ef, pr)
            o = dataclasses.replace(o, criada_em=ef)
        ordens_ef.append((o, pos, marco))

    # 3) opções (D-09) e bloqueio de lastro
    posicoes_opcao, bloq_subj, bloq_glob = montar_posicoes_opcao(option_positions)
    if bloq_glob or bloq_subj:
        mantidas = []
        for o, pos, marco in ordens_ef:
            if bloq_glob or o.ticker in bloq_subj:
                ctx.bloqueios.append(_bloqueio(pos, marco, "lastro"))
            else:
                mantidas.append((o, pos, marco))
        ordens_ef = mantidas
    ctx.ordens = {o.id: (o, pos, marco) for o, pos, marco in ordens_ef}

    # 4) cotações só dos tickers das ordens
    tickers_ordens = sorted({o.ticker for o, _, _ in ordens_ef})
    ctx.cotacoes = montar_cotacoes(tickers_ordens, quotes, agora_brt, cal)

    # 4b) observação e marcadores novos (só dentro do laço; em on e em sombra)
    if tick_em is not None:
        _observar_e_marcar(conn, dia, tick_em, agora_brt, cal, tickers_acao,
                           tickers_observados, quotes, marcadores)

    # 5/6) EstadoMotor + decidir (H-02, H-05, H-06, H-08)
    ctx.ultimo_tick_em = ler_ultimo_tick(conn)
    estado = EstadoMotor(
        ordens=tuple(o for o, _, _ in ordens_ef),
        posicoes_opcao=posicoes_opcao,
        chaves_executadas=(chaves if chaves is not None
                           else db.chaves_executadas(conn, escopo or "__anon__")),
        ultimo_tick_em=ctx.ultimo_tick_em)
    ctx.decisoes = decidir(estado, ctx.cotacoes, agora_brt, cal,
                           max_idade_s=frescor.max_idade_s(),
                           corte_vencimento=motor_insumos.corte_vencimento_do_dia(dia))
    return ctx


def _observar_e_marcar(conn, dia, tick_em, agora_brt, cal, tickers_acao, tickers_observados,
                       quotes, marcadores) -> None:
    obs = _dia_estado("observados", dia, {})
    for t in (tickers_observados if tickers_observados is not None else tickers_acao):
        if isinstance(t, str) and t not in obs:
            obs[t] = tick_em
    esp = _dia_estado("espelho", dia, {})
    novos: dict = {}
    for t in tickers_acao:
        if t in marcadores or t not in quotes:
            continue
        c = motor_insumos.cotacao_do_getter(t, quotes.get(t), agora_brt, cal,
                                            vespera=vela_do_pregao_anterior(t, dia))
        if not cotacao_valida_para_motor(c, agora_brt, cal):
            continue
        par_ = {"asOf": c.as_of.isoformat(), "tick": tick_em.isoformat()}
        if t not in esp:
            esp[t] = dict(par_)
        # kv ausente com espelho presente (escrita que falhou): regrava o 1º par
        novos[t] = dict(esp[t])
    if not novos:
        return
    if conn.in_transaction:
        obslog.log("motor", "marcador do piso nao gravado: conexao em transacao",
                   level="error")
        return
    try:
        db.kv_set(conn, CHAVE_PISO,
                  {"pregao": dia.isoformat(), "tickers": {**marcadores, **novos}},
                  user_id=None)
    except Exception as e:  # noqa: BLE001 - a decisão do tick segue; o espelho cobre
        obslog.log("motor", "falha ao gravar marcador do piso", level="error", erro=repr(e))
