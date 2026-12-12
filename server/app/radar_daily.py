"""FASE 4 (1.3) — Radar diário: uma varredura automática por dia + sob demanda.

Comportamento aprovado:
  • O servidor roda UMA varredura automática por dia útil às B3_RADAR_DAILY_HHMM
    (default 08:45 BRT — candle diário da véspera fechado, antes do pregão).
  • O resultado fica armazenado GLOBALMENTE (kv sem user_id — o universo é o
    mesmo para todos); abrir a aba Radar passa a servir o armazenado na hora.
  • Varredura manual (?force=1) recomputa e SUBSTITUI o resultado do dia.
  • Push opcional de PRÉVIA PRÉ-ABERTURA para quem tem token registrado
    (mesma permissão do push do Operador IA — best-effort, nunca derruba).
    Título e corpo saem de `skill_ref.PUSH_RADAR`: às 08:45 o pregão ainda não
    abriu, e o texto tem que dizer isso (260824-i45, item 6) sob pena de ler
    como alerta fora de hora.
  • O mesmo corpo vira EVENTO em `agent.events` para a mesma audiência — o
    rastro durável da tela "EVENTOS E AVISOS RECENTES", independente de a
    entrega do push dar certo.

Reusa a infraestrutura existente: roda DENTRO do scheduler_loop do agent.py
(sem segundo scheduler) e todo o custo de rede passa pelo candle_cache do
scanner (delta-only + fallback stale — resiliente ao rate-limit do Yahoo).
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from . import db, pregao, scanner, skill_ref, store
from . import candles as candles_mod

BRT = timezone(timedelta(hours=-3))
HHMM_DEFAULT = "08:45"
# Hora em que a vela DIÁRIA de um pregão está consolidada (após o leilão de
# fechamento e o after-market). Não é o horário do pregão: é o instante a
# partir do qual uma leitura que não enxergou aquele dia está atrasada.
#
# 2026-12-12 (quick 261212-men, CONSUMIDORES-02): `FECHAMENTO_H` fica só como
# LEGADO de verão. A hora vem da grade do dia — fim do call + 60 min (o mesmo
# deslocamento que o verão tinha): 18:00 no verão, 19:00 no inverno americano.
FECHAMENTO_H = 18
DESLOC_CONSOLIDACAO_MIN = 60

# Telemetria em memória (aparece no status_snapshot da Observabilidade)
LAST_DAILY = {"date": None, "atLabel": None, "duracaoS": None, "erro": None}
# 260911-axj: nome do marcador PERSISTIDO deste job (chave `jobMarcador:<nome>`
# no kv global, via `db.marcar_job`). É o MESMO nome da chave que o painel lê no
# `status_snapshot` — um job, um nome, um lugar.
JOB_NOME = "radarDiario"


def _hhmm() -> str:
    raw = (os.environ.get("B3_RADAR_DAILY_HHMM") or HHMM_DEFAULT).strip()
    try:
        h, m = raw.split(":")
        assert 0 <= int(h) <= 23 and 0 <= int(m) <= 59
        return f"{int(h):02d}:{int(m):02d}"
    except Exception:  # noqa: BLE001 — valor inválido cai no default
        return HHMM_DEFAULT


def janela_hhmm() -> str:
    """O horário-alvo configurado deste job. 260911-axj: exposto no
    `status_snapshot` para que a tela possa distinguir "ainda não chegou a
    janela de hoje" de "nunca rodou" — sem reimplementar a validação do env."""
    return _hhmm()


def enabled() -> bool:
    return not os.environ.get("B3_RADAR_DAILY_OFF")


def should_run(now: Optional[datetime] = None, last_date: Optional[str] = None) -> bool:
    """Gating PURO (testável): dia útil, horário atingido, ainda não rodou hoje."""
    now = now or datetime.now(BRT)
    if now.weekday() >= 5:  # sáb/dom — feriado B3 apenas re-serve o de sexta
        return False
    hh, mm = _hhmm().split(":")
    alvo = now.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
    if now < alvo:
        return False
    return last_date != now.date().isoformat()


def _key(period: str) -> str:
    return "radarDaily:" + period


# ---------------------- arquivo diário (Fase 51, ENG-01) --------------------
# `radarDaily:<period>` é SOBRESCRITO a cada leitura e `get_stored` devolve None
# depois que um pregão fecha: a leitura de ontem some. O "e se" do card de
# fechamento precisa dela, então cada leitura (automática ou manual) grava
# também uma cópia enxuta por data BRT. Retenção de 45 dias corridos: cobre o
# horizonte de 10 pregões + o placar de 4 semanas; nada além disso é exigido
# porque o registro de "visto" copia os preços (não relê o arquivo).
RETENCAO_ARQUIVO_DIAS = 45
_PREFIXO_ARQUIVO = "radarDailyArquivo:"


def _key_arquivo(data: str) -> str:
    return _PREFIXO_ARQUIVO + data


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _linha_arquivo(r: dict) -> Optional[dict]:
    """Linha operável (COMPRAR/VENDER com entrada/stop/alvo numéricos) ou None."""
    plano = r.get("plano") if isinstance(r, dict) else None
    if not isinstance(plano, dict):
        return None
    if str(plano.get("decisao") or "").upper() not in ("COMPRAR", "VENDER"):
        return None
    if not all(_num(plano.get(k)) for k in ("entrada", "stop", "alvo")):
        return None
    tipo = plano.get("tipo")
    return {
        "ticker": r.get("ticker"),
        "setup": plano.get("setup"),
        "decisao": str(plano.get("decisao")).upper(),
        "tipo": tipo,
        "entrada": plano.get("entrada"),
        "stop": plano.get("stop"),
        "alvo": plano.get("alvo"),
        "entradaAMercado": str(tipo or "").startswith("a mercado"),
        "close": r.get("close"),
    }


def _pregao_anterior(d):
    x = d - timedelta(days=1)
    for _ in range(15):
        if pregao.is_trading_day(x):
            return x
        x -= timedelta(days=1)
    return None


def _podar_arquivo(conn, hoje) -> None:
    """Remove `radarDailyArquivo:*` (user_id NULL) com data < hoje - retenção."""
    corte = (hoje - timedelta(days=RETENCAO_ARQUIVO_DIAS)).isoformat()
    rows = conn.execute("SELECT key FROM kv WHERE key LIKE ?",
                        (_PREFIXO_ARQUIVO + "%",)).fetchall()
    velhas = [k for (k,) in rows if k[len(_PREFIXO_ARQUIVO):] < corte]
    for k in velhas:
        conn.execute("DELETE FROM kv WHERE key = ?", (k,))
    if velhas:
        conn.commit()


def _gravar_arquivo(conn, now: datetime, payload: dict, annotated: dict) -> None:
    hoje = now.date()
    results = [r for r in (payload.get("results") or []) if isinstance(r, dict)]
    linhas = [l for l in (_linha_arquivo(r) for r in results) if l]
    base = _pregao_anterior(hoje)
    db.kv_set(conn, _key_arquivo(hoje.isoformat()), {
        "data": hoje.isoformat(),
        "dataBase": base.isoformat() if base else None,
        "scanAt": annotated.get("scanAt"),
        "linhas": linhas,
        "universo": [r.get("ticker") for r in results if r.get("ticker")],
    }, user_id=None)
    _podar_arquivo(conn, hoje)


def get_arquivo(conn, data: str) -> Optional[dict]:
    hit = db.kv_get(conn, _key_arquivo(data), user_id=None)
    return hit if isinstance(hit, dict) and "linhas" in hit else None


def arquivo_ate(conn, data: str, max_dias: int = 7) -> Optional[tuple]:
    """Arquivo do dia, ou o mais recente até `max_dias` antes: `(data, dict)`."""
    try:
        d = datetime.strptime(data, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    for i in range(max_dias + 1):
        k = (d - timedelta(days=i)).isoformat()
        hit = get_arquivo(conn, k)
        if hit is not None:
            return k, hit
    return None


def store_result(conn, period: str, payload: dict, origem: str) -> dict:
    """Grava o resultado do dia (cópia anotada — nunca muta o cache do scanner)."""
    now = datetime.now(BRT)
    annotated = dict(payload)
    annotated["scanAt"] = now.isoformat()
    annotated["scanAtLabel"] = now.strftime("%d/%m %H:%M")
    annotated["scanOrigem"] = origem  # "automática" | "manual"
    annotated["scanAuto"] = origem == "automática"
    db.kv_set(conn, _key(period), annotated, user_id=None)
    try:  # o arquivo é best-effort: nunca derruba a varredura do dia
        _gravar_arquivo(conn, now, payload, annotated)
    except Exception as e:  # noqa: BLE001
        print(f"[radar-daily] arquivo diário falhou: {type(e).__name__}")
    if origem == "automática":
        db.kv_set(conn, "radarDailyLastRun", now.date().isoformat(), user_id=None)
    return annotated


def get_bruto(conn, period: str) -> Optional[dict]:
    """O armazenado como está, sem julgar validade — é nele que a herança
    escreve (`merge_leituras`) e dele que a telemetria lê."""
    hit = db.kv_get(conn, _key(period), user_id=None)
    return hit if isinstance(hit, dict) and hit.get("results") is not None else None


def ultimo_fechamento(now: Optional[datetime] = None) -> Optional[datetime]:
    """Último fechamento de pregão já consolidado antes de `now`."""
    now = now or datetime.now(BRT)
    for i in range(0, 10):          # 10 dias cobrem qualquer emenda de feriado
        d = now - timedelta(days=i)
        if d.weekday() >= 5:
            continue
        h, m = pregao.apos_fim_call(d.date(), DESLOC_CONSOLIDACAO_MIN)
        fech = d.replace(hour=h, minute=m, second=0, microsecond=0)
        if fech <= now:
            return fech
    return None


def esta_vencida(scan_at: Optional[str], now: Optional[datetime] = None) -> bool:
    """A leitura armazenada venceu quando um pregão FECHOU depois dela.

    Este é o portão que faltava. `get_stored` só perguntava se o dict tinha
    `results`, então sábado e domingo (quando `should_run` não roda) o payload
    de sexta 08:45 — que enxergou até quinta — era servido indefinidamente,
    enquanto a Watchlist recalculava e já lia o fechamento de sexta. Resultado:
    o mesmo papel com dois vereditos ao mesmo tempo.

    Não é uma janela de tempo arbitrária ("expira em 24h"): o que invalida uma
    leitura técnica é o mercado ter produzido um candle que ela não viu.

    Carimbo ausente ou ilegível conta como vencido — servir sem saber a idade é
    afirmar o que não se sabe.
    """
    if not scan_at:
        return True
    try:
        t = datetime.fromisoformat(str(scan_at))
    except (TypeError, ValueError):
        return True
    if t.tzinfo is None:
        t = t.replace(tzinfo=BRT)
    fech = ultimo_fechamento(now)
    return bool(fech and t < fech)


def get_stored(conn, period: str, now: Optional[datetime] = None) -> Optional[dict]:
    """A leitura que o Radar pode servir — ou None, se um pregão já a venceu.

    Devolver None é o contrato: quem chamou recomputa. É mais barato recomputar
    uma vez por pregão fechado do que exibir duas verdades sobre o mesmo ativo.
    """
    hit = get_bruto(conn, period)
    if hit is None:
        return None
    return None if esta_vencida(hit.get("scanAt"), now=now) else hit


def _ordena(results: list) -> list:
    """Mesma chave do `scanner.run_scan` — confluência, intensidade, ticker."""
    return sorted(results, key=lambda r: (-(r.get("confluencia") or 0),
                                          -(r.get("score_tecnico") or 0),
                                          r.get("ticker") or ""))


def merge_leituras(conn, period: str, rows: Optional[list]) -> Optional[dict]:
    """"Atualizou o ativo numa tela, todas as outras herdam."

    A Watchlist recalcula a cada request (subconjunto pequeno, barato); o Radar
    serve o armazenado. Sem esta herança, durante o próprio pregão as duas
    divergem de novo — o diário mantém de propósito a vela do dia em formação
    (`technical_snapshot._descarta_barra_em_formacao`), então a leitura viva
    anda durante o dia enquanto o retrato das 08:45 fica parado.

    Escreve no armazenado só o que de fato mudou (`snapshotId` diferente) e
    reordena, porque o Radar é rankeado por confluência. Custo: zero varredura
    nova — aproveita o que a outra tela já calculou.
    """
    bruto = get_bruto(conn, period)
    if bruto is None:
        return None
    novos = {r.get("ticker"): r for r in (rows or []) if isinstance(r, dict) and r.get("ticker")}
    if not novos:
        return bruto
    results = list(bruto.get("results") or [])
    mudou = False
    for i, r in enumerate(results):
        n = novos.get(r.get("ticker"))
        if n and n.get("snapshotId") and n.get("snapshotId") != r.get("snapshotId"):
            results[i] = n
            mudou = True
    if not mudou:
        return bruto
    atualizado = dict(bruto)
    atualizado["results"] = _ordena(results)
    db.kv_set(conn, _key(period), atualizado, user_id=None)
    return atualizado


def last_run_date(conn) -> Optional[str]:
    return db.kv_get(conn, "radarDailyLastRun", user_id=None)


def _push_audience(conn) -> list:
    """Usuários com token de push registrado (mesma permissão do Operador IA)."""
    try:
        rows = conn.execute("SELECT id FROM users").fetchall()
    except Exception:  # noqa: BLE001 — sem tabela (modo legado) = sem audiência
        return []
    out = []
    for (uid,) in rows:
        if db.kv_get(conn, "pushTokens", [], user_id=uid):
            out.append(uid)
    return out


PUSH_TOP_N = 3          # qa/43: quantos destaques cabem no corpo do push


def push_body(payload: dict, top: int = PUSH_TOP_N, extra: str = "") -> str:
    """qa/43: corpo do push do Radar diário.

    Antes dizia só "Varredura automática concluída: 74 ativo(s) analisados" —
    o ranking JÁ estava calculado (run_scan ordena por confluência) e o push
    jogava fora, mandando o usuário garimpar 74 linhas. Agora nomeia o top-N.

    O VEREDITO é obrigatório, não enfeite: o ranking é por confluência PURA e
    não separa alta de baixa (scanner: sort por -confluencia). O topo pode ser
    "Estudar baixa" — foi o caso de VALE3 100% em 16/07. Dizer só "VALE3 100%"
    faria o usuário ler como alta e comprar na queda. Vocabulário do produto
    ("confluência" = aderência ao padrão de estudo, como o DISCLAIMER define),
    sem verbo de ordem de operação — o guardrail regulatório vale aqui também.

    260824-i45 (item 6): o texto passa a declarar que é PRÉVIA PRÉ-ABERTURA.
    Este job roda às 08:45 por desenho (decisão D1) e o corpo não dizia isso,
    o que fazia o push ler como alerta fora de hora — e pior, sugeria preços
    que a abertura ainda pode mudar. O vocabulário vive em
    `skill_ref.PUSH_RADAR`; o texto novo ENVELOPA o de qa/43 (top-N, veredito,
    contagem), não o substitui.
    """
    results = payload.get("results") or []
    n = len(results)
    destaques = [r for r in results[:top]
                 if (r.get("confluencia") or 0) > 0 and r.get("ticker") and r.get("veredito")]
    if not destaques:
        base = skill_ref.PUSH_RADAR["corpo_vazio"].replace("{n}", str(n))
        return _com_extra(base, extra)

    def _monta(k: int) -> str:
        itens = " · ".join(f"{r['ticker']} {int(r['confluencia'])}% {str(r['veredito']).lower()}"
                           for r in destaques[:k])
        return skill_ref.PUSH_RADAR["corpo_destaques"].replace("{itens}", itens).replace("{n}", str(n))

    if not extra:
        return _monta(len(destaques))
    # 261128: a linha "Ontem: …" (Fase 51) entrava por concatenação e passava de
    # 110 caracteres — o banner cortava justo o final. Com `extra`, cede espaço
    # tirando destaques do FIM (o ranking já está ordenado) até caber; a linha
    # "Ontem" é a parte personalizada e a ressalva "Pode mudar ao abrir" fica
    # sempre. Se nem com 1 destaque cabe, `_com_extra` descarta a linha.
    for k in range(len(destaques), 0, -1):
        base = _monta(k)
        if len(base) + 1 + len(extra) <= skill_ref.PUSH_CORPO_MAX:
            return base + " " + extra
    return _monta(1)


def _com_extra(base: str, extra: str) -> str:
    """Anexa `extra` ao corpo só se o resultado couber no limite do banner."""
    if extra and len(base) + 1 + len(extra) <= skill_ref.PUSH_CORPO_MAX:
        return base + " " + extra
    return base


async def run_daily(conn, fetch, notify_push=None, origem: str = "automática") -> dict:
    """Roda a varredura do dia, armazena e (opcional) avisa por push."""
    t0 = time.monotonic()
    period = candles_mod.normalize_period(None)
    payload = await scanner.run_scan(period=period, fetch=fetch)
    annotated = store_result(conn, period, payload, origem)
    LAST_DAILY.update(
        date=datetime.now(BRT).date().isoformat(),
        atLabel=annotated["scanAtLabel"],
        duracaoS=round(time.monotonic() - t0, 1),
        erro=None,
    )
    # 260911-axj: o registro também vai pro kv — o dict acima zera a cada
    # reinício do processo e o painel passava a dizer "nunca rodou" sobre um job
    # que tinha rodado. `radarDailyLastRun` (store_result) guarda só a DATA e só
    # na varredura automática; aqui vai o registro COMPLETO, nos dois modos.
    # Best-effort por desenho: `marcar_job` nunca levanta.
    db.marcar_job(conn, JOB_NOME, LAST_DAILY)
    if notify_push and origem == "automática":
        corpo = push_body(payload)   # qa/43: nomeia o top-N em vez de só contar
        # SEM `extra` aqui, e é deliberado (260824-i45): a prévia nomeia N
        # tickers e não tem destino único — eleger `destaques[0]` cometeria o
        # erro de ticker trocado que `agent.py:1008-1015` existe para evitar. E
        # `extra` só com `kind`, sem `t`, seria peso morto: `notify.js:382`
        # filtra por `^[A-Z]{4}\d{1,2}$` ANTES de chamar o handler, então um
        # payload sem `t` válido nunca chega a lugar nenhum. Rotear o toque por
        # `kind` exigiria mudar o contrato de navegação do cliente — fora de
        # escopo.
        #
        # Limite deliberado: o evento entra só para `_push_audience` (quem tem
        # token), a MESMA audiência do push — escrever para toda a base seria um
        # `kv_set` por usuário por dia sem push correspondente.
        from . import push  # import local (só `db`): sem ciclo de import
        for uid in _push_audience(conn):
            # Fase 51 / D-14 (ENG-10): o "e se" de ontem é POR USUÁRIO — o
            # `corpo` acima era único para toda a audiência. Sem push novo:
            # a linha entra neste mesmo push (teto de engajamento intacto).
            # Sem "e se" (ou qualquer falha) = corpo idêntico ao de antes.
            corpo_uid = corpo
            try:
                from . import dia_na_bolsa
                eses = dia_na_bolsa.e_se_de_ontem(conn, uid, datetime.now(BRT).date())
                if eses:
                    corpo_ontem = skill_ref.PUSH_RADAR[eses["chave"]].replace("{T}", eses["T"])
                    corpo_uid = push_body(payload, extra=corpo_ontem)
            except Exception:  # noqa: BLE001 — a linha é decoração; o push segue
                corpo_uid = corpo
            # `try` PRÓPRIO: o registro do evento é o rastro DURÁVEL (a tela
            # "EVENTOS E AVISOS RECENTES", App.jsx:4301); a entrega do push é
            # efêmera. Um `except` só, como antes, fazia a falha de um matar o
            # outro — e o Radar era o único call site sem rastro nenhum.
            try:
                store.push_events(conn, [{"time": store.now_str(), "kind": "info",
                                          "tag": "radar-diario", "text": corpo_uid}], user_id=uid)
            except Exception:  # noqa: BLE001 — registro é best-effort
                pass
            # 260824-kc2: a preferência silencia a INTERRUPÇÃO, não o RASTRO.
            # Por isso o gate fica SÓ sobre o `notify_push`, e nunca sobre o
            # `store.push_events` acima nem sobre `_push_audience` — quem
            # desligou o banner da prévia continua encontrando a leitura do dia
            # em "EVENTOS E AVISOS RECENTES" (o rastro que o 260824-i45 criou).
            # Filtrar a audiência apagaria o registro junto.
            #
            # `try` PRÓPRIO degradando para ENVIAR (fail-open, coerente com o
            # resto do desenho): as duas operações deste laço são guardadas
            # individualmente de propósito, e um `prefs_for` que levantasse
            # escaparia do laço, subiria até `maybe_run` e mataria a varredura
            # do dia para TODOS os usuários restantes. Custo: uma leitura de kv
            # por usuário com token, uma vez por dia.
            try:
                _quer_radar = push.prefs_for(conn, uid).get("radar", True)
            except Exception:  # noqa: BLE001 — na dúvida, avisa
                _quer_radar = True
            if not _quer_radar:
                continue
            # Teto de 2 pushes de engajamento/dia (Fase 51, D-13), contador
            # compartilhado com o fechamento. Semântica OPOSTA à pref acima:
            # aqui é FAIL-CLOSED — exceção ao reservar = o push do Radar não
            # sai para este uid (melhor calar que estourar o teto). A pref
            # `radar` segue fail-open; o rastro em `push_events` já foi gravado.
            try:
                if not push.reservar_engajamento(
                        conn, uid, datetime.now(BRT).date().isoformat(), "radar"):
                    continue
            except Exception:  # noqa: BLE001 — teto indeterminado: não envia
                continue
            try:
                await notify_push(uid, skill_ref.PUSH_RADAR["titulo"], corpo_uid)
            except Exception:  # noqa: BLE001 — push é best-effort
                pass
    return annotated


async def maybe_run(conn, fetch, notify_push=None) -> Optional[dict]:
    """Hook do scheduler: roda no máximo 1x/dia útil no horário configurado."""
    if not enabled():
        return None
    if not should_run(last_date=last_run_date(conn)):
        return None
    try:
        return await run_daily(conn, fetch, notify_push=notify_push)
    except Exception as e:  # noqa: BLE001 — nunca derruba o laço do agente
        LAST_DAILY["erro"] = str(e)[:200]
        print(f"[radar-daily] varredura automática falhou: {e}")
        return None
