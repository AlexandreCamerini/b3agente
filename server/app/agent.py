"""FASE 3 — Agente autônomo SERVER-SIDE.

O ciclo que rodava só com o app aberto (setInterval no App.jsx chamando
/api/cycle) agora TAMBÉM roda no servidor, por usuário logado com o agente
habilitado — o app pode estar fechado. A lógica do /api/cycle foi PORTADA
para cá (run_cycle_for) e o endpoint passou a reusá-la: uma implementação só.

Parâmetros por usuário (seção `agent`, decisão 3.2):
  serverEnabled  bool   — liga o modo servidor (exige conta; anônimo segue foreground)
  mode           str    — "executar" (vende no stop/alvo) | "sinalizar" (só registra/avisa)
  rules          dict   — {stop: bool, alvo: bool, trailing: bool}
  trailingMode   str    — "percentual" (default) | "atr" | "estrutura"   [F2]
  trailingPct    float  — distância do trailing PERCENTUAL (default 5%)
  trailingAtrMult float — múltiplo do ATR(14) no modo "atr" (default 2,0) [F2]
  trailingLookback int  — nº de candles da mínima no modo "estrutura" (default 5) [F2]
  alvoDinamico   bool   — estende o alvo por ATR em vez de fechar, opt-in (default False) [F3]
  maxOpsDia      int    — teto de operações executadas por dia (default 3)
  maxValorOp     float  — teto de valor por operação (0 = sem teto)

Guardrails: opera SOMENTE a carteira simulada; textos descritivos, nunca
imperativos; kill-switch global (env B3_AGENT_KILL=1) e por usuário
(serverEnabled=false). Fora do pregão (~10h–18h BRT, seg–sex) não roda.
"""
import asyncio
import copy
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

from . import db, despertador, frescor, motor_insumos, obslog, setups, skill_ref, store

INTERVAL_S_DEFAULT = 300
BRT = timezone(timedelta(hours=-3))

# ESPELHO DELIBERADO de `web/src/notify.js:382`: o app valida o ticker do
# payload contra este MESMO formato e DESCARTA EM SILÊNCIO o que não casar.
# Mandar `t` fora do formato (contrato de opção, por ex.) é peso morto no
# payload e ruído no diagnóstico — filtramos na origem.
_TICKER_PUSH_RE = re.compile(r"^[A-Z]{4}\d{1,2}$")

# BLOCO D3 — visibilidade: o scheduler grava aqui o resultado da última
# passada; GET /api/agent/status expõe (fim do "não sei por que não roda").
LAST_RUN = {"at": None, "usuarios": 0, "executadas": 0, "erro": None}

# Fase 2 (MERC-02, plano 02-03): mesmo padrão de LAST_RUN, mas para a
# execução de ordens pendentes — que varre `store.scopes_com_pendentes` (ver
# comentário completo no bloco novo dentro de `scheduler_loop`), então
# precisa do próprio contador (um usuário pode aparecer aqui sem nunca ter
# ligado o Operador).
LAST_PENDING = {"at": None, "escopos": 0, "executadas": 0, "canceladas": 0, "erro": None}

# FASE 3 (Operador): observabilidade de verdade — anel com as últimas passadas
# (duração, usuários, execuções, erros) + próxima passada + guard de
# sobreposição de ciclo por usuário (um run-now não colide com o scheduler).
RUN_HISTORY: list = []           # [{at, duracaoS, usuarios, executadas, erros:[..]}]
RUN_HISTORY_MAX = 12
NEXT_RUN_AT = {"ts": None}       # epoch da próxima passada do scheduler
# 260911-axj: quando ESTE processo subiu. Entra no `status_snapshot` porque é o
# que falta para separar "nunca rodou" de "o processo subiu depois da janela do
# job" — sem ele, quatro deploys num dia fazem as duas coisas parecerem iguais.
PROCESSO_DESDE_TS = time.time()
_CYCLE_BUSY: set = set()          # escopos com ciclo em andamento
# Intervalo do ciclo POR USUÁRIO (agent.intervalMin, min): o laço acorda na
# cadência base (env B3_AGENT_INTERVAL_S) e só roda o ciclo de um usuário se já
# passou o intervalo DELE desde a última passada — assim cada conta escolhe a
# frequência (default 15 min). A granularidade mínima é a cadência base.
LAST_USER_RUN: dict = {}          # {uid: epoch da última passada efetiva}
# ADR-001 (item 7): quando a última passada INTRADAY global rodou (monotonic).
# Global e não por usuário — a passada é uma só para todo mundo.
_LAST_INTRADAY: dict = {"ts": None}

# qa/46 (Fase 2, item "push automático falho"): antes disto a falha de push
# de uma ação EXECUTADA pelo agente era `except: pass` silencioso — ninguém
# sabia que uma ordem rodou e o aviso não chegou. Contador reseta por dia
# (mesmo padrão de fundamentals.LAST_WARM), incrementado só na falha real.
PUSH_FAIL_TODAY: dict = {"date": None, "falhas": 0}


def _registrar_push_falho() -> None:
    hoje = _today()
    if PUSH_FAIL_TODAY["date"] != hoje:
        PUSH_FAIL_TODAY["date"] = hoje
        PUSH_FAIL_TODAY["falhas"] = 0
    PUSH_FAIL_TODAY["falhas"] += 1


def _contar_entrega(resultado) -> None:
    """Quick 261209-psh (A5): falha de ENTREGA também conta, não só exceção.
    `send_to_user` nunca levanta nos casos que importam (sem APNs, sem
    aparelho, token rejeitado) — devolve `sent=0`. `None` (os espiões dos
    testes e qualquer `notify_push` que não devolve diagnóstico) é resultado
    desconhecido: não conta."""
    if isinstance(resultado, dict) and not resultado.get("sent"):
        _registrar_push_falho()


async def _avisar(notify_push, uid, titulo, corpo, extra) -> None:
    """Um envio do funil, best-effort: exceção e entrega zero contam falha."""
    try:
        _contar_entrega(await notify_push(uid, titulo, corpo, extra=extra))
    except Exception:  # noqa: BLE001 — push é best-effort
        _registrar_push_falho()


PUSH_NAO_EXECUTADO_KV = "pushMarcoNaoExecutado"


def _marco_nao_executado(tipo: str, motivo: str, ticker: str, preco, limite=None, fonte=None) -> dict:
    """Campo estruturado `naoExecutado` do evento (261211-nex): o servidor
    executaria stop/alvo, mas um guarda barrou. Nunca vai no topo do evento
    (`t`/`tag` mudariam roteamento e classe) — precedente `marcoMotor`."""
    return {"tipo": tipo, "motivo": motivo, "t": ticker, "preco": preco,
            "limite": limite, "fonte": fonte}


def tem_marco_nao_executado(res) -> bool:
    """True se o retorno do ciclo traz algum evento com `naoExecutado`."""
    return any(isinstance(e, dict) and isinstance(e.get("naoExecutado"), dict)
               for e in ((res or {}).get("events") or []))


def _reservar_push_nao_executado(conn, uid, chave: str) -> bool:
    """Dedupe 1 push por chave por dia BRT, kv persistida. Marca ANTES de
    enviar (get+set sem await entre eles). Falha de kv: fail-open (envia) + warn no obslog."""
    hoje = _today()
    try:
        est = db.kv_get(conn, PUSH_NAO_EXECUTADO_KV, None, user_id=uid)
        chaves = list(est.get("chaves") or []) if isinstance(est, dict) and est.get("data") == hoje else []
        if chave in chaves:
            return False
        chaves.append(chave)
        db.kv_set(conn, PUSH_NAO_EXECUTADO_KV, {"data": hoje, "chaves": chaves}, user_id=uid)
    except Exception as exc:  # noqa: BLE001 — fail-open: o único alerta do marco vale mais que o risco de repetir
        # Mesmo sinal do precedente `_push_sem_cotacao`, mas aquele é fail-closed;
        # aqui a falha só aparece no obslog (261211-nex, revisão).
        obslog.log("agent", f"push não-executado: dedupe falhou ({type(exc).__name__}); enviando mesmo assim",
                   level="warn", uid=uid)
    return True


async def push_eventos_executados(conn, uid, res, notify_push) -> int:
    """Funil ÚNICO de push das execuções de um ciclo (quick 261209-psh, A6).

    Antes este bloco morava inline no `scheduler_loop`, e `/api/cycle`, o ciclo
    imediato e o run-now chamavam `run_cycle_for` sem push: um stop executado
    por eles nunca notificava, e o laço não repete porque a posição já foi
    vendida. Agora os quatro caminhos passam por aqui.

    260824-i45 (itens 1 e 2): itera sobre os EVENTOS, preservando o filtro
    `kind == "buy"` (execução). O modo vem do próprio retorno do ciclo.
    260824-kc2: gate por CLASSE antes do envio — o evento já foi persistido por
    `run_cycle_for`, desligar a classe silencia a interrupção, nunca o rastro.
    Classe silenciada não é falha. Devolve quantos envios foram tentados.

    261211-nex (decisão do Alex, 2026-12-11): marco atingido e barrado por guarda
    (teto diário, teto por operação, lastro) passa a gerar push, porque o alerta
    local do iPhone calou (261210-sil) quando o servidor executa. Eventos com
    `naoExecutado` saem mesmo com `executed == 0`, 1x por (ticker, tipo, motivo)
    por dia BRT por usuário, na classe `protecao`. Eventos `buy` seguem só com
    execução."""
    if not uid or notify_push is None:
        return 0
    executou = bool((res or {}).get("executed"))
    if not executou and not tem_marco_nao_executado(res):
        return 0
    from . import push  # import local: sem ciclo de import
    _modo = "operador" if res.get("appMode") == "operador" else "educacional"
    _prefs = push.prefs_for(conn, uid)
    n = 0
    for e in res.get("events") or []:
        ne = e.get("naoExecutado") if isinstance(e.get("naoExecutado"), dict) else None
        if ne is not None:
            _tipo = "alvo" if ne.get("tipo") == "alvo" else "stop"
            _tag = f"{_tipo}-nao-executado"
            _tk = str(ne.get("t") or e.get("t") or "")
        elif executou and e.get("kind") == "buy":
            _tag = e.get("tag")
            _tk = str(e.get("t") or "")
        else:
            continue
        _classe = push.classe_do_evento(_tag)
        if _classe and not (_prefs or {}).get(_classe, True):
            continue  # classe desligada: não marca o dedupe (religar no dia avisa; vale p/ teto_diario/teto_operacao — lastro é 1x/dia na fonte)
        if ne is not None and not _reservar_push_nao_executado(conn, uid, f"{_tk}|{_tipo}|{ne.get('motivo')}"):
            continue
        _extra = {"kind": "operador"}
        if _TICKER_PUSH_RE.match(_tk):
            _extra["t"] = _tk
        _corpo = (skill_ref.push_corpo_nao_executado(_modo, _tipo, ne.get("motivo"), ne, fallback=e.get("text", ""))
                  if ne is not None else skill_ref.push_corpo(_modo, e.get("tag"), e, e["text"]))
        await _avisar(notify_push, uid, skill_ref.push_titulo(_modo, _tag, _tk), _corpo, _extra)
        n += 1
    return n


# ADR-012 (Fase 4): campos hoje só em memória, capturados 1x/dia pro portal
# admin ganhar tendência (Visão Geral/Custos). Gate persistido — mesmo
# motivo de qa/42 pra analysis_outcomes: memória zera no deploy, sem gate
# persistido um dia com vários deploys gravaria o snapshot várias vezes
# (idempotente aqui, mas ainda assim redundante).
LAST_METRICAS_DIARIAS: dict = {"date": None}


def _coletar_metricas_diarias(conn) -> dict:
    """Cada valor é o que os módulos em memória diziam NO MOMENTO em que o
    job rodou — ver docstring de analytics.registrar_metricas_diarias sobre
    a diferença pra rollup de eventos. Import local: sem ciclo de import."""
    from . import candle_cache, candle_provider, managed, metering, llm, radar_daily

    usage = llm.usage_snapshot()
    tokens_dia = sum(
        (m.get("inputTokens", 0) or 0) + (m.get("outputTokens", 0) or 0)
        for m in (usage.get("porModelo") or {}).values()
    )
    ger = metering.global_snapshot(conn, managed.global_daily_cap())
    cp = candle_provider.snapshot()

    return {
        "custo_ia_tokens_dia": tokens_dia,
        "ia_analises_gerenciadas_dia": ger.get("used", 0),
        # candle_provider.snapshot() é janela de 3 dias (_JANELA_DIAS), não
        # só hoje — nome da métrica deixa isso explícito, não esconde.
        "brapi_requisicoes_janela3d": cp.get("requisicoes", 0),
        "brapi_erros_janela3d": cp.get("erros", 0),
        "cache_candles_series": len(candle_cache.stats() or {}),
        "push_automatico_falhas_dia": PUSH_FAIL_TODAY.get("falhas", 0),
        "radar_diario_duracao_s": radar_daily.LAST_DAILY.get("duracaoS"),
        # Fase 51 (ENG-12): o WAU exige o banco de analytics, que esta função
        # não recebe; _maybe_registrar_metricas_diarias preenche o valor real.
        # null (nunca 0) quando o cálculo não roda ou falha.
        "wau_7d": None,
    }


def _maybe_registrar_metricas_diarias(conn, analytics_conn) -> None:
    hoje = _today()
    if LAST_METRICAS_DIARIAS["date"] == hoje:
        return
    from . import analytics as analytics_mod  # import local: sem ciclo de import
    metricas = _coletar_metricas_diarias(conn)
    # _coletar_metricas_diarias não recebe o banco de analytics; o WAU exato
    # vem do bruto de eventos (Fase 51, ENG-12).
    try:
        metricas["wau_7d"] = analytics_mod.wau(analytics_conn)
    except Exception:
        pass
    analytics_mod.registrar_metricas_diarias(analytics_conn, hoje, metricas)
    LAST_METRICAS_DIARIAS["date"] = hoje


def _push_run_history(entry: dict):
    RUN_HISTORY.append(entry)
    del RUN_HISTORY[:-RUN_HISTORY_MAX]


def _agora_brt() -> datetime:
    """Instante corrente em BRT. Ponto único de leitura do relógio do Diário e
    do vencimento — existe para o teste fixar data/hora sem tocar em
    `datetime` global (quick 261013-vai)."""
    return datetime.now(BRT)


def _today() -> str:
    return _agora_brt().strftime("%Y-%m-%d")


def _now_str() -> str:
    return _agora_brt().strftime("%d/%m %H:%M")


# ADR-013 (Decisão "Rotas NOVAS propostas", grupo "Execução de ordens
# automáticas"): o kill-switch ganha um toggle em runtime (admin_config),
# além do env — mesmo padrão memória→DB→env que brapi_budget.py já usa,
# generalizado aqui em vez de inventado de novo. Nenhum call site muda de
# assinatura (kill_switch_on() continua sem args) — só passa a checar mais
# uma fonte, na ordem memória → DB → env, antes de cair no default (off).
_DB_CONN = None
_DB_ENABLED = False
_KILL_MEM = None       # None = sem override explícito ainda; True/False = override achado (DB ou set_kill_switch)
_KILL_DB_CHECKED = False  # já confirmamos que o DB NÃO tem override neste processo? evita reconsultar a cada chamada


def configure_db(conn) -> None:
    global _DB_CONN, _DB_ENABLED
    _DB_CONN = conn
    _DB_ENABLED = True


def reset_kill_switch_cache() -> None:
    """Só para testes — mesmo padrão de `brapi_budget.reset()`: a memória
    NÃO é limpa por `configure_db` de propósito (produção nunca deveria
    perder o cache num reconnect); testes que trocam de banco entre casos
    chamam isto explicitamente para não vazar estado de um teste pro outro."""
    global _KILL_MEM, _KILL_DB_CHECKED
    _KILL_MEM = None
    _KILL_DB_CHECKED = False


def set_kill_switch(on: bool, actor: str = None) -> bool:
    """Chamado pela rota admin (`PUT /api/admin/agent/kill-switch`). Persiste
    e atualiza a memória imediatamente — sem esperar o próximo boot. `actor`
    é o user_id de quem mudou (achado de revisão: ficava sempre None, sem
    correspondência com quem `admin_audit_log` já registrava corretamente).
    A escrita no banco é best-effort (try/except): falhar aqui não pode
    impedir o kill-switch de valer NA MEMÓRIA — é o controle de emergência,
    tem que responder mesmo com o SQLite indisponível."""
    global _KILL_MEM
    _KILL_MEM = bool(on)
    if _DB_ENABLED:
        try:
            from . import db
            db.admin_config_set(_DB_CONN, "agentKillSwitch", bool(on), updated_by=actor)
        except Exception:  # noqa: BLE001 — mesmo padrão de brapi_budget.set_spot_intervalo
            pass
    return _KILL_MEM


def kill_switch_on() -> bool:
    """Memória → DB (best-effort, só até confirmar se existe override) →
    env (SEMPRE lido ao vivo) → default (desligado).

    Achados de revisão corrigidos aqui: (a) a leitura do DB não tinha
    try/except — uma falha do SQLite propagava pro `scheduler_loop` e podia
    pular o ciclo INTEIRO (todas as checagens de stop/alvo) por causa só
    desta checagem; (b) quando ninguém nunca mexeu no toggle (override
    ausente, o caso mais comum), a função batia no SQLite em TODO tick do
    scheduler — `_KILL_DB_CHECKED` faz essa consulta correr NO MÁXIMO uma
    vez por processo quando não há override.

    IMPORTANTE: ao contrário do intervalo da brapi, o resultado do ENV
    nunca é cacheado em `_KILL_MEM` — só um override explícito (do DB ou de
    `set_kill_switch`) é. `B3_AGENT_KILL` continua sendo lido AO VIVO em
    toda chamada sem override (guardião: test_agent.py::
    test_kill_switch_e_janela_de_pregao muda a env em runtime e espera
    efeito imediato)."""
    global _KILL_MEM, _KILL_DB_CHECKED
    if _KILL_MEM is not None:
        return _KILL_MEM
    if _DB_ENABLED and not _KILL_DB_CHECKED:
        try:
            from . import db
            override = db.admin_config_get(_DB_CONN, "agentKillSwitch")
            if isinstance(override, bool):
                _KILL_MEM = override
                return _KILL_MEM
        except Exception:  # noqa: BLE001
            pass
        _KILL_DB_CHECKED = True
    return (os.environ.get("B3_AGENT_KILL") or "").strip() in ("1", "true", "TRUE", "yes")


def kill_switch_ligado_desde(conn) -> Optional[str]:
    """`at` (ISO) da última transição do kill-switch para LIGADO, best-effort
    a partir do `admin_audit_log` — ou `None` quando não há como saber.

    C-37 / D-04 (03-CONTEXT.md): a ativação via rota admin
    (`PUT /api/admin/agent/kill-switch`) grava auditoria
    (`entity="agent_kill_switch", field="on"`); a ativação por
    `B3_AGENT_KILL` no ambiente é lida AO VIVO por `kill_switch_on()` e NÃO
    passa por `set_kill_switch`/`audit.record` — não deixa rastro nenhum.

    `None` significa "não rastreável" (kill-switch desligado, OU ligado mas
    sem registro de auditoria correspondente) — NUNCA "zero horas". Quem
    chama esta função nunca deve inventar uma duração quando ela devolve
    `None` (princípio 4 do CLAUDE.md).
    """
    try:
        if not kill_switch_on():
            return None
        reg = db.audit_last(conn, "agent_kill_switch", "on")
        if not reg or not reg.get("newValue"):
            return None
        return reg.get("at")
    except Exception:  # noqa: BLE001 — best-effort, nunca propaga
        return None


# C-37 (REPORT-01): o sinal do kill-switch era 100% passivo — o heartbeat
# continuava verde, mascarando "vivo, mas parado" como "vivo, normal" e foi
# isso que deixou a execução automática de TODA a base parada por 2,5 dias
# sem que ninguém notasse. `_ALERTA_KILL_LIMIAR_H` é só o limiar de TOM
# (negativo) usado pela UI/push, não um gate de disparo — o alerta dispara
# desde a 1ª passada dentro do pregão com o kill-switch ligado.
_ALERTA_KILL_LIMIAR_H = 4
_ALERTA_KILL_REPETE_S = 4 * 3600


async def _alertar_kill_switch(conn, client=None) -> int:
    """Hook do `scheduler_loop` (C-37): enquanto o kill-switch do agente
    estiver ligado DENTRO do pregão, avisa ATIVAMENTE quem tem papel
    administrativo — em vez de depender de alguém abrir o portal e notar o
    KPI vermelho (D-04: "o admin também é um usuário, pode usar o push").

    Dedupe persistido em kv (`agentKillSwitchAlerta`) — sobrevive a
    redeploy: no máximo 1 push por episódio a cada `_ALERTA_KILL_REPETE_S`.
    "Episódio" muda quando `desde` muda (reset do kill-switch limpa o
    estado). Nunca consulta `push.prefs_for`: isto NÃO é uma classe de
    aviso de mercado opt-in do usuário final, é aviso operacional para quem
    tem papel administrativo — se o admin não tiver aparelho registrado,
    `send_to_user` devolve `sent=0` sem levantar.

    260824-kc2: a exceção vale TAMBÉM para as três classes novas
    (`radar`/`execucao`/`protecao`). A audiência aqui é por RBAC
    (`db.user_ids_with_roles`), não a conta de mercado do usuário final —
    preferência de aviso de carteira não pode silenciar aviso operacional de
    admin. Foi o kill-switch ligado sem querer que parou a execução de toda a
    base por 2,5 dias; o alerta que denuncia isso não tem interruptor.
    """
    from . import push, rbac  # imports locais: sem ciclo de import

    if not kill_switch_on():
        try:
            db.kv_set(conn, "agentKillSwitchAlerta", {}, user_id=None)
        except Exception:  # noqa: BLE001 — reset é best-effort
            pass
        return 0
    if not in_market_hours():
        return 0

    estado = db.kv_get(conn, "agentKillSwitchAlerta", {}, user_id=None) or {}
    desde = kill_switch_ligado_desde(conn)
    ultimo_aviso_ts = estado.get("ultimoAvisoTs")
    if (estado.get("desde") == desde and isinstance(ultimo_aviso_ts, (int, float))
            and (time.time() - ultimo_aviso_ts) < _ALERTA_KILL_REPETE_S):
        return 0

    horas = None
    if desde is not None:
        try:
            agora = datetime.now(timezone.utc)
            momento = datetime.fromisoformat(desde)
            if momento.tzinfo is None:
                momento = momento.replace(tzinfo=timezone.utc)
            horas = int((agora - momento).total_seconds() // 3600)
        except Exception:  # noqa: BLE001 — parse ruim não pode derrubar o alerta
            horas = None

    if horas is not None:
        titulo = f"Kill-switch ligado há {horas}h em horário de pregão"
        desde_brt = "?"
        try:
            momento = datetime.fromisoformat(desde)
            if momento.tzinfo is None:
                momento = momento.replace(tzinfo=timezone.utc)
            desde_brt = momento.astimezone(BRT).strftime("%d/%m %H:%M")
        except Exception:  # noqa: BLE001
            pass
        corpo = (f"A execução automática do Operador está parada desde {desde_brt}. "
                 "Verifique no portal admin (aba Automação) se isso é intencional.")
    else:
        titulo = "Kill-switch do Operador ligado em horário de pregão"
        corpo = ("O kill-switch do Operador está ligado, mas o horário exato não pôde ser "
                 "determinado (ativado por variável de ambiente, sem registro de auditoria). "
                 "Verifique no portal admin.")

    enviados = 0
    try:
        import httpx

        # 25-02 (2026-09-12): `rbac.OWNER` entrou junto do `ROLE_ADMIN` porque
        # esta varredura enumera GRUPOS, e papel FORA de `GRUPOS` fica
        # invisível para ela — o dono do produto seria o único a não ser
        # avisado de que a execução automática da base inteira está parada,
        # que é exatamente o incidente que este alerta existe para não repetir.
        destinatarios = db.user_ids_with_roles(
            conn, [rbac.ROLE_ADMIN, rbac.OWNER] + [g for g in rbac.GRUPOS if "execucao_automatica.ver" in rbac.GRUPOS[g]]
        )

        async def _fan_out(cli):
            nonlocal enviados
            for uid in destinatarios:
                try:
                    r = await push.send_to_user(conn, uid, titulo, corpo, som=True, prioridade="10",
                                                client=cli, extra={"kind": "admin_kill_switch"})
                    if r.get("sent"):
                        enviados += 1
                except Exception as e:  # noqa: BLE001 — cada envio é best-effort, isolado
                    print(f"[kill-switch-alerta] envio para {uid[:8]}… falhou: {e}")

        if client is not None:
            await _fan_out(client)
        else:
            async with httpx.AsyncClient(http2=True, timeout=10) as cliente:
                await _fan_out(cliente)
    except Exception as e:  # noqa: BLE001 — o hook inteiro nunca derruba o laço
        print(f"[kill-switch-alerta] {e}")

    try:
        db.kv_set(conn, "agentKillSwitchAlerta", {"desde": desde, "ultimoAvisoTs": time.time()}, user_id=None)
    except Exception:  # noqa: BLE001 — dedupe é best-effort
        pass
    return enviados


def in_market_hours(now: datetime = None) -> bool:
    """A bolsa está negociando agora. Delega para `pregao.py`, que é a fonte
    única — por aqui passam também intraday, timing e timing_watch.

    Era `seg–sex, 10 <= hora < 18` ("janela aproximada", dizia o docstring):
    tratava como pregão o call de fechamento, a zona morta até 17:30 e TODOS os
    feriados da B3. Cada uma dessas janelas custava passada intraday (65 ativos)
    e consulta de cotação por usuário, sem dado novo para buscar.

    2026-12-12 (quick 261212-men): a grade é POR DATA (`pregao.grade(d)`):
    contínuo até 16:55 no verão americano e até 17:55 no inverno.
    """
    from . import pregao  # import local: sem ciclo (pregao não importa agent)
    return pregao.in_market_hours(now)


# ---------------------------------------------------------------------------
# F2 — Trailing dinâmico (segue estrutura/volatilidade, não um % fixo)
#
# O trailing percentual continua sendo o DEFAULT: quem já tem `trailingPct`
# configurado não muda de comportamento por causa desta entrega. Os modos
# técnicos são opt-in explícito.
#
# A INVARIANTE é a mesma dos três modos e não é negociável: o stop só SOBE.
# `nivel_trailing` calcula o nível bruto; quem aplica compara com o stop atual
# e só grava se for maior. O guardião `test_trailing_sobe_o_stop_e_nunca_desce`
# cobre o modo percentual; `test_trailing_dinamico_nunca_afrouxa` cobre os outros.
# ---------------------------------------------------------------------------
TRAILING_MODES = ("percentual", "atr", "estrutura")
ATR_MULT_DEFAULT, ATR_MULT_MIN, ATR_MULT_MAX = 2.0, 1.0, 4.0
LOOKBACK_DEFAULT, LOOKBACK_MIN, LOOKBACK_MAX = 5, 2, 20


def contexto_trailing(snap: dict) -> dict:
    """Extrai do STU só o que o trailing precisa — ATR(14) e as velas.

    Isola a regra da FORMA do snapshot: `nivel_trailing` fica pura e testável
    com um dict de duas chaves, sem montar um STU inteiro no teste.
    """
    ind = (snap or {}).get("indicators") or {}
    atr = None
    for v in reversed(ind.get("atr14") or []):
        if isinstance(v, (int, float)):
            atr = float(v)
            break
    return {"atr": atr, "candles": (snap or {}).get("candles") or []}


def _minima_recente(candles: list, n: int):
    """Menor mínima das últimas `n` velas — o nível que invalida a tese de alta
    (Princípio 6 da skill: sempre declarar o ponto de invalidação)."""
    lows = [c.get("low") for c in (candles or [])[-n:] if isinstance(c.get("low"), (int, float))]
    return min(lows) if lows else None


def nivel_trailing(mode: str, price: float, par: dict, ctx: dict = None):
    """Nível BRUTO do trailing, ANTES da monotonicidade. PURO.

    Devolve (nivel|None, descricao). A descrição vai para o Diário — o app
    ensina o mecanismo, então ela nomeia o critério e o número que o gerou.

    Sem o insumo técnico (ATR ou velas ausentes), cai para o percentual e DIZ
    que caiu. Silêncio aqui deixaria a posição protegida por uma regra que o
    usuário não escolheu, sem nada no Diário denunciando a troca.
    """
    ctx = ctx or {}
    pct = par.get("trailingPct") or 5.0

    def _percentual(sufixo: str = ""):
        return round(price * (1 - pct / 100.0), 2), f"{pct:.0f}% abaixo do preço{sufixo}"

    if mode == "atr":
        atr = ctx.get("atr")
        if not atr or atr <= 0:
            return _percentual(" (sem ATR disponível — critério técnico indisponível)")
        k = par.get("trailingAtrMult") or ATR_MULT_DEFAULT
        return round(price - k * atr, 2), f"{k:.1f}× o ATR(14) de R$ {skill_ref.num_br(atr)} abaixo do preço"

    if mode == "estrutura":
        n = int(par.get("trailingLookback") or LOOKBACK_DEFAULT)
        minima = _minima_recente(ctx.get("candles"), n)
        if minima is None:
            return _percentual(" (sem candles disponíveis — critério técnico indisponível)")
        return round(minima, 2), f"na mínima das últimas {n} velas (R$ {skill_ref.num_br(minima)})"

    return _percentual()


GESTAO_BREAKEVEN_R = 1.0   # Fase 50 D-14: ao andar 1R a favor o stop sobe para o preço médio


def _gestao_ligada(pos: dict) -> bool:
    """Gestão padrão (Fase 50 D-14): ausente/None conta como LIGADO quando a
    posição tem stop e avg numéricos; só `gestaoAuto is False` desliga.
    Posições legadas sem a chave entram na gestão padrão — decisão D-14,
    revisão do plan-checker."""
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)  # noqa: E731
    return pos.get("gestaoAuto") is not False and num(pos.get("stop")) and num(pos.get("avg"))


def nivel_gestao(pos: dict, price: float, ctx: dict = None):
    """Nível BRUTO da gestão padrão (breakeven a 1R + trailing 2×ATR), ANTES da
    monotonicidade. PURO. Devolve (nivel|None, chave) com chave em
    {"gestao_breakeven", "gestao_trailing"} (a frase vem de
    `skill_ref.marcos_plano_txt` no chamador, por modo).

    R = avg − (stopInicial ou stop). R > 0: antes de avg + 1R não age; depois,
    max(avg, price − 2×ATR) (sem ATR, só o breakeven). R ≤ 0 (legado com
    stop ≥ PM): breakeven já satisfeito, só o trailing age (sem ATR, None)."""
    if not _gestao_ligada(pos):
        return None, None
    avg = float(pos["avg"])
    base = pos.get("stopInicial")
    if not (isinstance(base, (int, float)) and not isinstance(base, bool)):
        base = pos["stop"]
    r = avg - float(base)
    atr = (ctx or {}).get("atr")
    atr = atr if isinstance(atr, (int, float)) and atr > 0 else None
    trailing = round(price - ATR_MULT_DEFAULT * atr, 2) if atr else None
    if r > 0:
        if price < avg + GESTAO_BREAKEVEN_R * r:
            return None, None
        if trailing is not None and trailing > avg:
            return trailing, "gestao_trailing"
        return round(avg, 2), "gestao_breakeven"
    if trailing is None:
        return None, None
    return trailing, "gestao_trailing"


# ---------------------------------------------------------------------------
# F3 — Alvo dinâmico. Quando o preço já bateu o alvo com força (extensão de
# ATR clara), estende em vez de fechar — decisão do Alex (2026-08-03): o
# critério é ATR (reusa o mesmo ATR(14) do trailing técnico), opt-in via
# `agent.alvoDinamico` (quem não ligou continua fechando no alvo, como sempre).
#
# O que trava a corrida atrás do preço: MAX_ALVO_EXTENSOES por posição é o
# freio de verdade (não configurável — v1 simples, decisão do Alex). O R:R
# recalculado (Princípio 5, mínimo 1,5:1) é a segunda trava — garante que uma
# extensão nunca é aplicada sobre uma geometria degenerada (ex.: stop já
# quase colado no preço). Nenhuma das duas muda o stop; quem sobe o stop é o
# trailing (F2), sempre monotônico.
# ---------------------------------------------------------------------------
MAX_ALVO_EXTENSOES = 2
ALVO_ATR_MULT = 1.5      # multiplicador de ATR do alvo dinâmico — NÃO é o R:R mínimo, não consolidar com RR_MINIMO
RR_MINIMO = skill_ref.RR_MIN  # ADR15-05: fonte única em skill_ref (era literal 1.5 solto)


def _rr(avg, stop, alvo):
    """R:R do plano (Princípio 5 da skill). None se a geometria não fecha."""
    if avg is None or stop is None or alvo is None:
        return None
    risco = avg - stop
    if risco <= 0:
        return None
    return (alvo - avg) / risco


def avaliar_alvo_dinamico(price: float, pos: dict, ctx: dict = None):
    """F3, PURA: se o preço já bateu o alvo e ainda sobra ATR/R:R, devolve
    (novo_alvo, descricao) para ESTENDER em vez de fechar a posição. Devolve
    (None, None) quando não há extensão a fazer — nesse caso o chamador segue
    o fechamento normal de stop/alvo."""
    alvo, stop, avg = pos.get("alvo"), pos.get("stop"), pos.get("avg")
    if alvo is None or price < alvo:
        return None, None
    usadas = int(pos.get("alvoExtensoes") or 0)
    if usadas >= MAX_ALVO_EXTENSOES:
        return None, None
    atr = (ctx or {}).get("atr")
    if not atr or atr <= 0:
        return None, None
    novo_alvo = round(alvo + ALVO_ATR_MULT * atr, 2)
    # Fase 50 review CR-01: o R:R se mede contra o risco ORIGINAL. Com a gestão
    # padrão (D-14) o stop já está em breakeven/trailing (risco = avg − stop ≤ 0)
    # quando o alvo é batido, e medir contra ele tornaria a extensão impossível.
    # Base: `stopInicial` (se abaixo do PM); legado sem ele, o stop atual só
    # enquanto estiver abaixo do PM; sem base de risco, não estende.
    base = pos.get("stopInicial")
    if not (isinstance(base, (int, float)) and not isinstance(base, bool)
            and avg is not None and base < avg):
        base = stop
    rr = _rr(avg, base, novo_alvo)
    if rr is None or rr < RR_MINIMO:
        return None, None
    return novo_alvo, (f"extensão {usadas + 1}/{MAX_ALVO_EXTENSOES}: alvo levado a R$ {skill_ref.num_br(novo_alvo)} "
                        f"({ALVO_ATR_MULT:.1f}× o ATR(14) de R$ {skill_ref.num_br(atr)} além do alvo batido; R:R {rr:.1f}:1)")


# ---------------------------------------------------------------------------
# Opções (v2) — ADR-003 (coleção própria `optionPositions`), ADR-004 (só age
# sobre cotação com providerStatus "ok" — nunca simula execução sobre dado
# degradado) e ADR-005 (fechamento por vencimento, motivo estruturado).
#
# `option_quotes_getter(underlying, expiration) -> payload` é injetado (fake
# nos testes; `options_provider.get_options` em produção — seletor por env,
# Fase 9). 1 fetch por VENCIMENTO aberto, não por contrato — várias posições
# no mesmo ativo/vencimento dividem a mesma chamada.
# ---------------------------------------------------------------------------
def intrinseco_opcao(pos: dict, spot: float) -> float:
    """Valor intrínseco na liquidação por vencimento — pode ser ZERO (perda
    total do prêmio). PURA."""
    strike = pos.get("strike") or 0.0
    if pos.get("optionType") == "put":
        return max(0.0, float(strike) - float(spot))
    return max(0.0, float(spot) - float(strike))


async def _option_quotes(option_quotes_getter, opts: list) -> dict:
    pares = sorted({(p.get("underlying"), p.get("expiration")) for p in opts
                     if p.get("underlying") and p.get("expiration")})
    out = {}
    for underlying, expiration in pares:
        try:
            out[(underlying, expiration)] = await option_quotes_getter(underlying, expiration)
        except Exception:  # noqa: BLE001 — 1 vencimento indisponível não derruba o ciclo
            out[(underlying, expiration)] = None
    return out


def vencimento_liquidavel(expiration: str, agora) -> bool:
    """R7 (quick 261211-psj, 2026-12-11): a opção vencida já pode ser liquidada?
    Vencimento passado: sim. NO DIA do vencimento: só a partir do FECHAMENTO do
    pregão — antes disso o contrato ainda negocia e o único spot disponível é o
    da véspera. Vencimento futuro: não.

    Revisão adversarial (2026-12-11): o corte do próprio dia é `pregao.corte_vencimento(d)`
    = fim do call + 60 min (18:00 no verão, 19:00 no inverno; decisão do Alex
    2026-12-12, que trocou o 18:00 fixo), NÃO o fim do contínuo do dia. O ciclo roda fora do pregão (`/api/cycle`,
    run-now, laço com `B3_AFTER_MARKET`) e o candle diário do dia do vencimento é
    "vela em formação" até o after-market acabar: às 16:56 o close ainda é
    parcial e a liquidação é irreversível. Depois das 18:00 o candle é o final.
    Incidente: o sistema registrou "COMPRA a R$ 0,00" às 10:00 do próprio dia do
    vencimento, com o `underlyingPrice` da cadeia (fechamento da véspera)."""
    from . import pregao as _pregao  # import local: pregao não importa agent
    hoje = agora.date().isoformat()
    exp = str(expiration)[:10]
    if exp < hoje:
        return True
    if exp == hoje:
        return (agora.hour, agora.minute) >= _pregao.corte_vencimento(agora.date())
    return False


def fechamento_do_dia(candles, data: str):
    """Fechamento (`close` numérico > 0) do candle diário com `date == data`,
    senão None. Puro."""
    for c in candles or []:
        if isinstance(c, dict) and str(c.get("date"))[:10] == str(data)[:10]:
            v = c.get("close")
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
                return float(v)
            return None
    return None


async def _fechamento_vencimento(snapshot_getter, underlying: str, expiration: str, cache: dict,
                                 hoje: str = ""):
    """Fechamento diário do ativo-objeto NA DATA DO VENCIMENTO, pelo
    `snapshot_getter` do ciclo (produção: `main._snapshot_para_trailing` →
    `technical_snapshot.get`, o mesmo STU/candle_cache — nenhuma fonte nova,
    ADR-020). Fail-closed: sem getter, exceção, retorno vazio ou candle ausente
    → None (quem chama NÃO liquida e tenta no próximo ciclo). Cache por
    ativo-objeto dentro da chamada de `_avaliar_opcoes` (1 snapshot por ativo
    por ciclo). Janela: o snapshot padrão cobre ~1 ano de pregões; opção vencida
    há mais que isso nunca acha o candle e fica presa (avisa 1x/dia)."""
    if snapshot_getter is None or not underlying:
        return None
    if underlying not in cache:
        try:
            snap = await snapshot_getter(underlying)
        except Exception:  # noqa: BLE001 — falha do insumo = não liquida
            snap = None
        cache[underlying] = snap
    snap = cache[underlying]
    if not isinstance(snap, dict):
        return None
    # Revisão adversarial (2026-12-11): no PRÓPRIO dia do vencimento, snapshot servido
    # do cache velho (`cacheStatus == "stale"`, delta falhou) pode trazer o close
    # parcial do dia — não liquida. Vencimento passado usa candle já final.
    if str(expiration)[:10] == str(hoje)[:10] and snap.get("cacheStatus") == "stale":
        return None
    return fechamento_do_dia(snap.get("candles"), expiration)


async def _avaliar_opcoes(conn, scope, ag, par, option_quotes_getter, executed: int, events: list,
                           app_mode=None, somente_vencimento: bool = False, snapshot_getter=None) -> int:
    """Segunda passada do ciclo: `optionPositions`, separada da de `positions`
    porque a unidade (prêmio, não preço do ativo) e o terceiro motivo de saída
    (vencimento) não têm equivalente em ação. Retorna o `executed` atualizado.

    Fase 14 (Plano 04): posição com `lastro` (CALL coberta vendida ou PUT de
    proteção, `abrir_call_coberta`/`comprar_put_protecao`) tem um ramo PRÓPRIO,
    checado ANTES do caminho legado — o ciclo de vida dela é só
    abrir/fechar/vencer (D-1 de `.planning/notes/opcoes-mecanica-lastreada-
    decisoes.md`), nunca as regras de saída técnica (stop/alvo/trailing) do
    modelo antigo. `app_mode` decide o vocabulário do texto do vencimento
    forçado (Estudo explica, Operador registra — mesmo padrão de `skill_ref`)."""
    opts = store.get(conn, "optionPositions", user_id=scope) or []
    hoje = _today()
    # R7 (261211-psj): UM relógio para filtro e liquidação (`fixar_instante` vale).
    _agora = _agora_brt()
    _cache_ref: dict = {}
    if somente_vencimento:
        # quick 261013-vai (2026-10-13): fora do pregão o ciclo só liquida
        # VENCIMENTO — evento de calendário, não ordem; nada de trailing/stop/
        # alvo. Filtra ANTES de consultar o provedor (sem vencida, zero cota
        # gasta). Dia do vencimento antes da abertura: pula — o pregão do
        # vencimento ainda não aconteceu e o spot disponível seria da véspera.
        #
        # 261211-psj (2026-12-11, R7): o corte deixou de ser "antes da ABERTURA do dia
        # do vencimento" e passou a ser `vencimento_liquidavel` — no próprio dia só
        # depois do fim do pregão do dia (corte = fim do call + 60, `pregao.corte_vencimento`: 18:00 verão, 19:00 inverno). Às 10:00 o spot disponível era o da véspera
        # e o sistema registrou "COMPRA a R$ 0,00". Segue ANTES do provedor.
        opts = [p for p in opts
                if p.get("expiration") and vencimento_liquidavel(str(p["expiration"]), _agora)]
    if not opts or option_quotes_getter is None:
        return executed
    quotes = await _option_quotes(option_quotes_getter, opts)
    for pos in list(opts):
        payload = quotes.get((pos.get("underlying"), pos.get("expiration")))
        exp = pos.get("expiration")
        venceu = bool(exp) and str(exp) <= hoje
        liquidavel = venceu and vencimento_liquidavel(str(exp), _agora)
        # ADR-004: sem cotação confiável da cadeia, não avalia stop/alvo neste
        # ciclo — o mesmo tratamento best-effort que ação já tem para "sem
        # cotação"; tenta de novo no próximo ciclo.
        # 2026-12-21 (opções vencidas não liquidadas): a LIQUIDAÇÃO por vencimento
        # NÃO depende da cadeia. O preço do intrínseco é o fechamento diário do
        # ativo-objeto (R7, `_fechamento_vencimento`, fail-closed sem o candle) e a
        # cadeia de um vencimento que já passou não existe nos provedores (mydata:
        # "Vencimento X não está disponível"; sem cota idem). Exigir
        # `providerStatus == "ok"` aqui descartava a vencida em silêncio, ciclo
        # após ciclo. Só a avaliação de stop/alvo (posição NÃO liquidável) segue
        # exigindo cadeia ok.
        if not liquidavel and (not payload or payload.get("providerStatus") != "ok"):
            continue
        payload = payload or {}
        ref = None
        if liquidavel:
            # R7 (261211-psj, 2026-12-11): o preço de referência do intrínseco é o
            # FECHAMENTO DIÁRIO do ativo-objeto na data do vencimento, NÃO o
            # `underlyingPrice` da cadeia (que no 1º ciclo do pregão seguinte já é
            # o spot do dia seguinte). O gate `providerStatus == "ok"` (ADR-004)
            # segue acima. Sem o candle: NÃO liquida (fail-closed), avisa 1x/dia e
            # tenta no próximo ciclo.
            _und = (pos.get("lastro") or {}).get("t") if isinstance(pos.get("lastro"), dict) else None
            _und = _und or pos.get("underlying")
            ref = await _fechamento_vencimento(snapshot_getter, _und, str(exp), _cache_ref, hoje)
            if ref is None:
                _dd = "/".join(str(exp)[:10].split("-")[::-1][:2])
                events.extend(_aviso_diario(
                    conn, scope, "avisoVencimentoSemFechamento", "venc:" + str(pos.get("id")), _und or "",
                    f"Vencimento de {pos.get('id')} ({_und}): o fechamento de {_dd} do ativo-objeto ainda não "
                    f"está disponível. Nada foi liquidado; o sistema tenta de novo no próximo ciclo. "
                    f"Este aviso aparece uma vez por dia."))
                continue
        _referencia = ({"tipo": "fechamento_diario", "data": str(exp)[:10], "preco": ref}
                       if ref is not None else None)

        lastro = pos.get("lastro")
        if isinstance(lastro, dict):
            if not liquidavel:
                continue  # lastreada: sem stop/alvo/trailing (D-1) — vence só no fechamento do vencimento (R7)
            pnl = store.liquidar_lastreada_vencida(conn, pos["id"], float(ref), user_id=scope)
            executed += 1
            # 261211-psj (D-11 do plano): MANTIDO o `_bump_ops` do vencimento. O plano
            # propunha removê-lo (o vencimento é evento de calendário, e passou a rodar
            # às 10:00 do dia seguinte, quando consome o teto de stop real), mas o D2 de
            # docs/plano-operador-entrada-e-modos.md fala em "MESMO maxOpsDia" e a ordem
            # foi não mudar decisão de produto — pendência para o Alex (ver SUMMARY).
            _bump_ops(conn, scope, store.get(conn, "agent", user_id=scope) or ag)
            _modo = "operador" if app_mode == "operador" else "educacional"
            underlying = lastro.get("t") or pos.get("underlying")
            if pos.get("side") == "comprada":
                # PUT de proteção vencida — crédito do intrínseco, pode ser
                # zero (perda total do prêmio: o resultado comum, Plano 04).
                texto = (f"Vencimento: put de proteção {pos['id']} ({underlying}) liquidada "
                         f"pelo intrínseco. Resultado realizado: R$ {skill_ref.num_br_sinal(pnl)}.")
            else:
                intrinseco = intrinseco_opcao(pos, float(ref))
                if intrinseco > 0:
                    texto = skill_ref.opcoes_lastreadas_txt(
                        _modo, "liquidacao_forcada", ticker=underlying, valor=skill_ref.num_br(intrinseco))
                else:
                    texto = (f"A call coberta {pos['id']} ({underlying}) venceu fora do dinheiro — "
                             f"o prêmio integral ficou com quem vendeu e as ações foram destravadas.")
            # `tag="protecao-opcao"` (não o literal "protecao"): é a mesma tag
            # já usada linhas abaixo para stop/alvo de opção — CLASSE_POR_TAG
            # (push.py) só conhece essa chave; uma tag nova sem entrada na
            # tabela cairia no fail-open de `classe_do_evento` (T-14-16 exige
            # o contrário: nenhum evento de proteção escapa do consentimento).
            events.append({"time": _now_str(), "kind": "warn", "t": underlying,
                           "tag": "protecao-opcao", "pnl": pnl, "text": texto,
                           "referencia": _referencia})
            continue

        contrato = next((c for c in (payload.get("calls") or []) + (payload.get("puts") or [])
                          if c.get("contractSymbol") == pos.get("id")), None)
        price = contrato.get("lastPrice") if contrato else None
        if liquidavel:
            intrinseco = intrinseco_opcao(pos, float(ref))
            store.close_option_vencida(conn, pos["id"], intrinseco, user_id=scope)
            executed += 1
            _bump_ops(conn, scope, store.get(conn, "agent", user_id=scope) or ag)  # ver nota 261211-psj acima
            events.append({"time": _now_str(), "kind": "warn",
                           "text": f"Vencimento: {pos['id']} ({pos.get('underlying')}) liquidado pelo "
                                   f"intrínseco (R$ {skill_ref.num_br(intrinseco)}/ação).",
                           "referencia": _referencia})
            continue
        if somente_vencimento:
            continue  # nunca entra em trailing/stop/alvo de opção fora do pregão
        if price is None:
            continue
        # F2 (trailing técnico): ATR é em R$ do ativo-objeto, unidade incompatível
        # com prêmio — cai sempre no percentual, nomeado no Diário quando o modo
        # configurado era técnico (proposta §3, "o que quebra em agent.py").
        if par["rules"]["trailing"] and pos.get("stop") is not None:
            novo, criterio = nivel_trailing("percentual", price, par, None)
            if par["trailingMode"] != "percentual":
                criterio += " — trailing técnico não se aplica a prêmio de opção, caiu no percentual"
            if novo is not None and novo > pos["stop"]:
                store.set_option_position(conn, pos["id"], stop=novo, has_stop=True, user_id=scope)
                events.append({"time": _now_str(), "kind": "info",
                               "text": f"Trailing: stop de {pos['id']} ajustado para R$ {skill_ref.num_br(novo)} ({criterio})."})
                pos = {**pos, "stop": novo}
        breach_stop = par["rules"]["stop"] and pos.get("stop") is not None and price <= pos["stop"]
        hit_alvo = par["rules"]["alvo"] and pos.get("alvo") is not None and price >= pos["alvo"]
        # F3 (alvo dinâmico) não se aplica a opção — mesma unidade quebrada do
        # trailing técnico; opção sempre fecha no alvo, sem extensão.
        if not (breach_stop or hit_alvo):
            continue
        motivo = "stop" if breach_stop else "alvo"
        valor_op = price * (pos.get("qty") or 0)
        if par["mode"] != "executar":
            events.append({"time": _now_str(), "kind": "warn",
                           "text": f"Sinal do agente: opção {pos['id']} com {motivo} atingido (R$ {skill_ref.num_br(price)}). "
                                   f"Modo 'apenas sinalizar' — nenhuma operação feita."})
            continue
        if _ops_today(ag) + executed >= par["maxOpsDia"]:
            events.append({"time": _now_str(), "kind": "warn",
                           "text": f"Teto diário de operações atingido ({par['maxOpsDia']}). "
                                   f"{pos['id']} com {motivo} atingido ficou registrado, sem execução."})
            continue
        if par["maxValorOp"] > 0 and valor_op > par["maxValorOp"]:
            events.append({"time": _now_str(), "kind": "warn",
                           "text": f"Teto por operação (R$ {skill_ref.num_br(par['maxValorOp'])}) excedido em {pos['id']} "
                                   f"(R$ {skill_ref.num_br(valor_op)}). Registrado, sem execução."})
            continue
        store.sell_option(conn, pos["id"], price, user_id=scope, motivo=motivo, origem="automatico")  # ADR-012 (Fase 3)
        executed += 1
        _bump_ops(conn, scope, store.get(conn, "agent", user_id=scope) or ag)
        # `tag` de CONSENTIMENTO (260824-kc2): este evento vira push pelo funil
        # D3 (filtro `kind == "buy"`) e saía SEM tag nenhuma — com o fail-open
        # de `push.classe_do_evento`, ele escaparia do controle e o usuário
        # desligaria "Proteção" continuando a receber proteção de OPÇÃO. O
        # TÍTULO não muda: `skill_ref.push_titulo` devolve o genérico do modo
        # para tag sem frase (skill_ref.py:325-327), que é exatamente o título
        # que este push já tem hoje — não completar `PUSH_TITULOS` por causa
        # desta tag.
        events.append({"time": _now_str(), "kind": "buy", "tag": "protecao-opcao",
                       "text": f"Proteção simulada: opção {pos['id']} ({pos.get('underlying')}) vendida "
                               f"({motivo} atingido) a R$ {skill_ref.num_br(price)}."})
    return executed


# ---------------------------------------------------------------------------
# Fase B (plano operador-entrada-e-modos) — entrada automática. Compra 1 lote
# quando o TIMING do dia (não o Radar diário sozinho) confirma que a condição
# de entrada foi atingida AGORA, dentro do % do caixa configurado. D5: só o
# lado COMPRA é executável — `store.py` não tem posição vendida/short, então
# um plano de baixa (`decisaoDiaria == "VENDER"`) nunca vira ordem automática,
# só o aviso/push de sempre.
# ---------------------------------------------------------------------------
# ADR-017 (Decisão 3, 2026-08-20 → Adendo 2, 2026-08-21): a antiga suspensão
# cega (uma flag booleana que bloqueava TODO setup incondicionalmente) sempre
# foi um gate reversível esperando o Bloco 1 (ledger de sinais + seleção
# dinâmica, Fase 7). Com o Bloco 1 em produção desde 2026-08-21, a suspensão
# vira um gate por elegibilidade MEDIDA do setup do gatilho: só executa quem a
# janela anterior fechada mediu como positivo (`elegivel is True`). Hoje isso
# restringe a entrada automática a 5 pares setup×lado (123 de fundo alta,
# IFR2 alta, PFR alta, Setup 9.1 alta, Setup 9.3 alta) — sem lista hardcodada,
# o dado decide e muda sozinho a cada virada de janela (ver Adendo 2 do
# ADR-017).
async def _avaliar_entradas(conn, scope, ag, par, app_mode, positions, executed: int, events: list,
                            agora=None) -> int:
    """Terceira passada do ciclo (depois de saída e de opções): watchlist menos
    quem já está em `positions` (a MESMA lista carregada no topo do ciclo, de
    propósito — reentrar no ticker que talvez tenha acabado de ser vendido
    NESTE ciclo não faz sentido). Só roda em Modo Operador com `entradaAuto`
    ligado (D1, aplicado aqui por defesa em profundidade — `set_agent` já
    impede `entradaAuto=True` de ser salvo fora do Operador). Retorna o
    `executed` atualizado."""
    if not (par["entradaAuto"] and app_mode == "operador"):
        return executed
    # imports locais: mesmo padrão do resto do arquivo — evita ciclo de import
    # (timing_watch → timing → intraday; radar_daily/intraday não dependem de
    # agent; signal_ledger idem, mesmo padrão de `signal_ledger_job` abaixo).
    # Carregados SÓ aqui dentro do guard acima: quem não ligou a feature não
    # paga a leitura extra de kv por ciclo.
    from . import candles as candles_mod, intraday, radar_daily, signal_ledger, timing, timing_watch
    p = candles_mod.normalize_period(None)   # período CANÔNICO do Radar diário
    radar_stored = radar_daily.get_stored(conn, p)
    intra_stored = intraday.get_stored(conn)

    watchlist = store.get(conn, "watchlist", user_id=scope) or []
    em_posicao = {pos["t"] for pos in (positions or [])}
    candidatos = [t for t in watchlist if t not in em_posicao]
    if not candidatos:
        return executed

    # ADR-017 Adendo 2: uma leitura só por chamada, fora do laço — o snapshot
    # não muda entre candidatos do mesmo ciclo, e `historico_snapshot` já tem
    # cache próprio (TTL 300s) e nunca levanta (devolve `{}` em falha de banco,
    # o que faz o gate abaixo fechar para todos os candidatos, nunca abrir).
    hist = signal_ledger.historico_snapshot(conn) or {}

    # `hoje` precisa vir de `agora` quando fornecido (mesmo idioma de
    # timing.py:179) — `_today()` sozinho usa o relógio REAL, e um teste com
    # `agora` fixo no passado gravaria `timingWatch.dia` com a data de hoje
    # de verdade; na leitura seguinte a data não bateria, `_zera_se_virou_o_dia`
    # descartaria o estado de dedup, e o vigia reavisaria um ticker que a
    # entrada automática já comprou neste mesmo ciclo.
    hoje = (agora or datetime.now(BRT)).date().isoformat()
    tw_estado = timing_watch._zera_se_virou_o_dia(
        db.kv_get(conn, "timingWatch", None, user_id=scope) or {"dia": "", "ultimo": {}, "avisados": []}, hoje)
    tw_mudou = False

    for ticker in candidatos:
        r = timing.montar(radar_stored, intra_stored, ticker, "operador", agora=agora)
        if r.get("estado") != "gatilho" or r.get("decisaoDiaria") != "COMPRAR":
            continue  # D5: só COMPRAR executa; VENDER/demais estados seguem só informativos
        nome_setup = r.get("setup")
        if not nome_setup:
            continue  # sem setup identificado, não há o que qualificar — bloqueia
        # ADR-017 Adendo 2: só `elegivel is True` passa. `is not True` cobre no
        # MESMO predicado os três casos negativos (False medido, None por
        # amostra insuficiente/nunca medido, e chave ausente do snapshot) —
        # bloqueio SILENCIOSO (sem events.append, sem log), porque isto não é
        # erro, é o gate funcionando (08-CONTEXT.md, "Religamento do Operador").
        if (hist.get(nome_setup) or {}).get("elegivel") is not True:
            continue
        price = r.get("fechamento15m")
        if not isinstance(price, (int, float)) or price <= 0:
            continue
        # Fase 50 D-06/D-08: marcos do plano do Radar, revalidados no preço
        # EXECUTADO (fechamento15m) — geometria, perseguição e R:R mínimo.
        stop, alvo = r.get("stop"), r.get("alvo")
        modo_txt = "operador" if app_mode == "operador" else "educacional"
        num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)  # noqa: E731
        fmt_rr = lambda v: f"{v:.1f}".replace(".", ",")  # noqa: E731
        if not (num(stop) and num(alvo)):
            events.extend(_aviso_diario(
                conn, scope, "avisoEntradaRecusada", "entrada:" + ticker, ticker,
                skill_ref.marcos_plano_txt(modo_txt, "entrada_recusada", ticker=ticker,
                                           motivo="o plano do Radar não traz stop e alvo numéricos do motor.")))
            continue
        rv = setups.revalidar_na_execucao(stop, alvo, price, gatilho=r.get("gatilho"),
                                          invalidacao=r.get("invalidacao"))
        if not rv["ok"]:
            so_rr = (num(rv.get("rr")) and rv["rr"] < setups.RR_MINIMO
                     and rv["motivo"] != setups.MOTIVO_PERSEGUICAO
                     and setups.validar_marcos(stop, alvo, preco=price) is None)
            if so_rr:
                texto = skill_ref.marcos_plano_txt(
                    modo_txt, "entrada_rr_baixo", ticker=ticker, preco=skill_ref.num_br(price),
                    alvo=skill_ref.num_br(alvo), rr=fmt_rr(rv["rr"]), rr_min=skill_ref.RR_MIN_TXT)
            else:
                texto = skill_ref.marcos_plano_txt(modo_txt, "entrada_recusada", ticker=ticker, motivo=rv["motivo"])
            events.extend(_aviso_diario(conn, scope, "avisoEntradaRecusada", "entrada:" + ticker, ticker, texto))
            continue
        cash = store.get(conn, "cash", user_id=scope) or 0.0
        # D-07: quantidade = risco por operação ÷ (entrada − stop), lote de 100
        # SEMPRE para baixo, limitada por allocPct do caixa. Mesma régua de
        # capital do `sizingPlano` do front: risco.capital, senão initialBudget.
        # `store.buy` sozinho arredondaria para CIMA; a decisão de não executar
        # é tomada AQUI, antes dele.
        cfg_e = store.get(conn, "config", user_id=scope) or {}
        risco_cfg = cfg_e.get("risco") if isinstance(cfg_e.get("risco"), dict) else {}
        capital = risco_cfg.get("capital") if num(risco_cfg.get("capital")) and risco_cfg.get("capital") > 0 \
            else cfg_e.get("initialBudget")
        sz = setups.sizing_por_risco(capital, risco_cfg.get("pctPorTrade"), price, stop,
                                     caixa=cash, alloc_pct=par["allocPct"])
        qty = sz["qtd"]
        if qty < 100:
            events.append({"time": _now_str(), "kind": "warn",
                           "text": f"Entrada automática em {ticker}: {sz['aviso']} Sem execução, aviso mantido."})
            continue
        if _ops_today(ag) + executed >= par["maxOpsDia"]:
            events.append({"time": _now_str(), "kind": "warn",
                           "text": f"Teto diário de operações atingido ({par['maxOpsDia']}). Entrada "
                                   f"automática em {ticker} (gatilho de entrada atingido) ficou registrada, "
                                   f"sem execução."})
            continue
        valor_op = qty * price
        if par["maxValorOp"] > 0 and valor_op > par["maxValorOp"]:
            events.append({"time": _now_str(), "kind": "warn",
                           "text": f"Teto por operação (R$ {skill_ref.num_br(par['maxValorOp'])}) excedido na entrada "
                                   f"automática de {ticker} (R$ {skill_ref.num_br(valor_op)}). Registrado, sem execução."})
            continue
        store.buy(conn, ticker, qty, price, user_id=scope, meta={"setup": r.get("setup")}, origem="automatico",  # ADR-012 (Fase 3)
                  marcos={"stop": stop, "alvo": alvo})
        executed += 1
        _bump_ops(conn, scope, store.get(conn, "agent", user_id=scope) or ag)
        # `t`/`tag` (260824-i45, itens 1 e 2): destino do toque e marco do
        # título. O `text` fica byte a byte como estava.
        events.append({"time": _now_str(), "kind": "buy", "t": ticker, "tag": "entrada-auto",
                       "preco": price, "qty": qty, "pctCaixa": par["allocPct"],   # 261127: corpo curto do push
                       "text": f"Entrada automática: {ticker} comprado ({qty} ações, "
                               f"{par['allocPct']:.0f}% do caixa) a R$ {skill_ref.num_br(price)} — gatilho de entrada "
                               f"atingido."})
        events.append({"time": _now_str(), "kind": "info", "t": ticker,
                       "text": skill_ref.marcos_plano_txt(
                           modo_txt, "entrada_marcos_gravados", ticker=ticker, stop=skill_ref.num_br(stop),
                           alvo=skill_ref.num_br(alvo), rr=fmt_rr(rv["rr"]), preco=skill_ref.num_br(price))})
        # Dedupe com o push do vigia (timing_watch): marca o ticker como já
        # avisado hoje, senão o push "condição atingida" competiria com a
        # compra real já feita neste mesmo ciclo — mesma chave/formato que
        # `timing_watch._estado` usa, só gravada aqui em vez de por ele.
        tw_estado["ultimo"][ticker] = "gatilho"
        if ticker not in tw_estado["avisados"]:
            tw_estado["avisados"].append(ticker)
        tw_mudou = True

    if tw_mudou:
        db.kv_set(conn, "timingWatch", tw_estado, user_id=scope)
    return executed


def agent_params(ag: dict, app_mode: str = None) -> dict:
    """Normaliza a seção agent para os parâmetros do servidor (defaults sãos).

    `app_mode` é o `config.appMode` do usuário (não a seção `agent`) — quem
    chama e SABE o modo do usuário deve passar; `None` (default) preserva o
    comportamento de antes desta trava, para os poucos chamadores que varrem
    muitos usuários sem carregar a config de cada um (ver
    `list_protecao_sem_operador`)."""
    ag = ag or {}
    rules = ag.get("rules") if isinstance(ag.get("rules"), dict) else {}
    mode = ag.get("mode") if ag.get("mode") in ("executar", "sinalizar") else ("executar" if ag.get("autonomous") else "sinalizar")
    # Trava estrutural (Fase A do plano, D1): Modo Estudo é educacional — o
    # agente NUNCA executa ordem automática ali, e isso não é preferência
    # configurável, é filosofia do app. `store.set_agent` já evita gravar
    # "executar" fora do Modo Operador, mas a leitura precisa da MESMA trava:
    # dado antigo (de antes desta entrega) ou escrito por outra via não pode
    # reabrir a lacuna. `app_mode is None` é o único jeito de pular a trava —
    # reservado a quem não tem o appMode do usuário à mão (ver acima).
    if app_mode is not None and app_mode != "operador":
        mode = "sinalizar"
    return {
        "serverEnabled": bool(ag.get("serverEnabled")),
        "mode": mode,
        "rules": {"stop": rules.get("stop", True) is not False,
                  "alvo": rules.get("alvo", True) is not False,
                  "trailing": bool(rules.get("trailing"))},
        # F2: default "percentual" preserva o comportamento de quem já usa o agente.
        "trailingMode": ag.get("trailingMode") if ag.get("trailingMode") in TRAILING_MODES else "percentual",
        "trailingAtrMult": max(ATR_MULT_MIN, min(ATR_MULT_MAX, float(ag.get("trailingAtrMult") or ATR_MULT_DEFAULT))),
        "trailingLookback": max(LOOKBACK_MIN, min(LOOKBACK_MAX, int(ag.get("trailingLookback") or LOOKBACK_DEFAULT))),
        "trailingPct": float(ag.get("trailingPct") or 5.0),
        # F3: default False preserva quem já usa `rules.alvo` como fecha-no-alvo.
        "alvoDinamico": bool(ag.get("alvoDinamico")),
        "maxOpsDia": int(ag.get("maxOpsDia") or 3),
        "maxValorOp": float(ag.get("maxValorOp") or 0),
        "intervalMin": max(1, min(240, int(ag.get("intervalMin") or 15))),
        # Fase B (entrada automática): default False preserva quem nunca ligou;
        # a trava de MODO (Operador) fica em `_avaliar_entradas`, que recebe o
        # `app_mode` separadamente — mesma razão de `mode` acima, mas o teste
        # de defesa em profundidade cobre a função, não este dict.
        "entradaAuto": bool(ag.get("entradaAuto")),
        # D4: `allocPct` já existia (UI + modelo de dados) mas era decorativo —
        # agora alimenta o cálculo de quantidade da entrada automática. Mesmo
        # range/default de sempre (1–20%, default 5%), teto absoluto no backend.
        "allocPct": max(1, min(20, float(ag.get("allocPct") or 5))),
    }


def _ops_today(ag: dict) -> int:
    return int(ag.get("opsToday") or 0) if ag.get("opsDate") == _today() else 0


def _bump_ops(conn, scope, ag):
    n = _ops_today(ag) + 1
    db.kv_set(conn, "agent", {**ag, "opsToday": n, "opsDate": _today()}, user_id=scope)
    return n


async def run_cycle_for(conn, scope, quotes_getter, origem: str = "agendado", snapshot_getter=None,
                        option_quotes_getter=None, somente_protecao: bool = False,
                        tick_em: datetime | None = None) -> dict:
    """UM ciclo do agente para UM escopo (usuário ou anônimo). Portado do
    /api/cycle e estendido com modo/tetos/trailing. Retorna {events, executed}.
    `quotes_getter(tickers) -> {t: {price, ...}}` é injetado (fake nos testes).
    `option_quotes_getter(underlying, expiration) -> payload` (v2, ADR-003/004/005)
    avalia `optionPositions` — None desliga a segunda passada sem quebrar quem
    ainda não tem contratos abertos.

    FASE 3 (Operador): instrumentado — guard de sobreposição, duração medida,
    início/erros registrados no agentLog (o Diário da UI mostra o que houve)."""
    key = scope or "__anon__"
    if key in _CYCLE_BUSY:
        return {"events": [], "executed": 0, "skipped": "ciclo já em andamento"}
    _CYCLE_BUSY.add(key)
    t0 = time.monotonic()
    try:
        return await _run_cycle_inner(conn, scope, quotes_getter, origem, t0, snapshot_getter, option_quotes_getter,
                                      somente_protecao=somente_protecao, tick_em=tick_em)
    except Exception as e:  # noqa: BLE001 — erro do ciclo vira LOG, nunca silêncio
        if scope:
            store.push_agent_log(conn, [{"time": _now_str(), "kind": "error",
                                         "text": f"Ciclo ({origem}) FALHOU após {time.monotonic()-t0:.1f}s: {e}"}], user_id=scope)
        raise
    finally:
        _CYCLE_BUSY.discard(key)


def marcos_efetivos(pos: dict):
    """Fase 50 review WR-02 (D-13 por marco): avalia stop e alvo SEPARADAMENTE.
    Devolve (stop_vale, alvo_vale, motivo|None). PURA.

    Só o marco inválido é neutralizado: um stop válido por si (positivo) segue
    protegendo mesmo com alvo ≤ PM ou alvo ≤ stop; o alvo inválido (≤ PM,
    ≤ stop, não positivo) nunca vira "alvo atingido". Stop não positivo é
    suprimido (e então o alvo é checado sozinho)."""
    stop, alvo, avg = pos.get("stop"), pos.get("alvo"), pos.get("avg")
    motivo_stop = setups.validar_marcos(stop, None) if stop is not None else None
    stop_vale = stop is not None and motivo_stop is None
    motivo_alvo = None
    if alvo is not None:
        motivo_alvo = setups.validar_marcos(stop if stop_vale else None, alvo, avg=avg)
    alvo_vale = alvo is not None and motivo_alvo is None
    return stop_vale, alvo_vale, (motivo_stop or motivo_alvo)


def _pos_efetiva(pos: dict):
    """`pos` com o marco inválido zerado (só para decidir gatilho de saída)."""
    stop_vale, alvo_vale, motivo = marcos_efetivos(pos)
    if motivo is None:
        return pos, None, True
    return ({**pos, "stop": pos.get("stop") if stop_vale else None,
             "alvo": pos.get("alvo") if alvo_vale else None}, motivo, stop_vale and alvo_vale)


def _gatilho_saida(par: dict, pos: dict, price) -> tuple:
    """(breach_stop, hit_alvo) de uma posição de AÇÃO para o preço dado.
    Pura e reusada pelo laço de execução e pelo aviso fora do pregão (quick
    261013-vai): a pergunta "stop/alvo atingido?" tem UMA resposta no código."""
    breach_stop = par["rules"]["stop"] and pos.get("stop") is not None and price <= pos["stop"]
    hit_alvo = par["rules"]["alvo"] and pos.get("alvo") is not None and price >= pos["alvo"]
    return breach_stop, hit_alvo


def _avisar_fora_pregao(conn, scope, par: dict, app_mode, positions, quotes_data,
                        option_positions=()) -> list:
    """Eventos de Diário do ciclo com o mercado FECHADO (quick 261013-vai,
    D2/D2-emenda). Nada aqui executa ordem.

    - AÇÃO: a cotação já foi buscada pelo ciclo; se stop/alvo seria atingido
      (stop vence alvo), 1 aviso por (ticker, dia BRT), chave `acao:<ticker>`.
    - OPÇÃO (não vencida, com stop e/ou alvo): aviso GENÉRICO, chave
      `opcao:<contractId>`, SEM preço e sem afirmar que seria atingido — fora
      do pregão não se lê prêmio nem cota de opção (D2-emenda, 2026-10-14).

    Dedupe em kv `avisoForaPregao` = {"data": "YYYY-MM-DD", "chaves": [...]};
    data diferente zera a lista. Eventos `kind:"warn"` SEM `tag`: o funil de
    push só considera `kind == "buy"`, então não há push."""
    modo = "operador" if app_mode == "operador" else "educacional"
    hoje = _today()
    try:
        estado = db.kv_get(conn, "avisoForaPregao", None, user_id=scope)
    except Exception:  # noqa: BLE001 — dedupe é best-effort
        estado = None
    chaves = list(estado.get("chaves") or []) if isinstance(estado, dict) and estado.get("data") == hoje else []
    novos = []

    def _emitir(chave, ticker, texto):
        if chave in chaves:
            return
        chaves.append(chave)
        novos.append({"time": _now_str(), "kind": "warn", "t": ticker, "text": texto})

    for pos in positions or []:
        price = (quotes_data.get(pos["t"]) or {}).get("price")
        if price is None:
            continue
        # Fase 50 D-13/T-50-17 + review WR-02: marco inválido não vira "alvo
        # atingido"; o outro marco (válido) continua valendo.
        pos_ef, _motivo, _ok = _pos_efetiva(pos)
        breach_stop, hit_alvo = _gatilho_saida(par, pos_ef, price)
        if not (breach_stop or hit_alvo):
            continue
        motivo = "stop" if breach_stop else "alvo"
        _emitir("acao:" + pos["t"], pos["t"],
                skill_ref.execucao_fora_pregao_txt(modo, "aviso_diario", ticker=pos["t"], motivo=motivo))
    for op in option_positions or []:
        if not op.get("id") or isinstance(op.get("lastro"), dict):
            continue  # lastreada não tem stop/alvo (D-1)
        if op.get("expiration") and str(op["expiration"]) <= hoje:
            continue  # vencida: é calendário, trata o vencimento
        if op.get("stop") is None and op.get("alvo") is None:
            continue
        _emitir("opcao:" + str(op["id"]), op.get("underlying"),
                skill_ref.execucao_fora_pregao_txt(modo, "aviso_opcao", contrato=op["id"]))
    if novos:
        try:
            db.kv_set(conn, "avisoForaPregao", {"data": hoje, "chaves": chaves}, user_id=scope)
        except Exception:  # noqa: BLE001
            pass
    return novos


def _avisar_lastro_travado(conn, scope, ticker: str, texto: str, tipo: str | None = None) -> list:
    """Aviso de Diário (kind "warn", SEM `tag`: o push só olha "buy") de posição
    100% travada como lastro com stop/alvo atingido — 1x por (ticker, dia BRT),
    kv `avisoLastroTravado` no mesmo formato de `avisoForaPregao`. Dedupe é
    best-effort: falha de kv no máximo repete o aviso (quick 261021-spd).
    261211-nex: com `tipo` ("stop"/"alvo") a chave inclui o marco, para o segundo
    marco do dia (whipsaw) não ser engolido; sem `tipo`, chave antiga."""
    hoje = _today()
    chave = "lastro:" + ticker + (":" + tipo if tipo else "")
    try:
        estado = db.kv_get(conn, "avisoLastroTravado", None, user_id=scope)
    except Exception:  # noqa: BLE001
        estado = None
    chaves = list(estado.get("chaves") or []) if isinstance(estado, dict) and estado.get("data") == hoje else []
    if chave in chaves:
        return []
    chaves.append(chave)
    try:
        db.kv_set(conn, "avisoLastroTravado", {"data": hoje, "chaves": chaves}, user_id=scope)
    except Exception:  # noqa: BLE001
        pass
    return [{"time": _now_str(), "kind": "warn", "t": ticker, "text": texto}]


def _aviso_diario(conn, scope, kv_key: str, chave: str, ticker: str, texto: str) -> list:
    """Aviso de Diário (kind "warn", SEM `tag`: o push só olha "buy"),
    deduplicado 1x por (chave, dia BRT) em kv `kv_key` — molde de
    `_avisar_lastro_travado` (Fase 50 D-13/D-06; dedupe best-effort)."""
    hoje = _today()
    try:
        estado = db.kv_get(conn, kv_key, None, user_id=scope)
    except Exception:  # noqa: BLE001
        estado = None
    chaves = list(estado.get("chaves") or []) if isinstance(estado, dict) and estado.get("data") == hoje else []
    if chave in chaves:
        return []
    chaves.append(chave)
    try:
        db.kv_set(conn, kv_key, {"data": hoje, "chaves": chaves}, user_id=scope)
    except Exception:  # noqa: BLE001
        pass
    return [{"time": _now_str(), "kind": "warn", "t": ticker, "text": texto}]


def _avisar_plano_invalido(conn, scope, ticker: str, texto: str) -> list:
    """Fase 50 D-13: posição com marcos de geometria inválida — 1x por
    (ticker, dia BRT), kv `avisoPlanoInvalido`."""
    return _aviso_diario(conn, scope, "avisoPlanoInvalido", "invalido:" + ticker, ticker, texto)


# ---------------------------------------------------------------------------
# 261209-cot — auditoria de disparo de ordens (2026-12-09), A1/A2
# ---------------------------------------------------------------------------
# Antes: posição sem preço era `continue` mudo; o Diário dizia "provável
# rate-limit do provedor" (palpite) e o servidor não registrava nada. Em
# produção a brapi negava por orçamento desde as 15:15 BRT e ninguém sabia.
# Agora o motivo é o que a fonte DISSE (marcador de
# `candle_provider.get_quotes_exclusive`: `motivo`/`motivoBrapi`/`error`).
def _motivo_sem_cotacao(q) -> str:
    """Frase do motivo REAL de um ticker sem preço. Nunca palpite."""
    if not isinstance(q, dict) or not q:
        return "a fonte não devolveu este ticker"
    if q.get("error"):
        return str(q["error"])[:200]
    from .candle_provider import MOTIVOS_SEM_COTACAO  # import local: sem ciclo
    m = q.get("motivo") or q.get("motivoBrapi")
    return MOTIVOS_SEM_COTACAO.get(m, "a fonte não devolveu preço")


def _fontes_do_ciclo(positions, quotes_data) -> tuple:
    """({fonte: n}, [(ticker, motivoBrapi)] servidos pelo backup)."""
    fontes, backup = {}, []
    for p in positions or []:
        q = quotes_data.get(p.get("t")) or {}
        if q.get("price") is None:
            continue
        src = str(q.get("source") or "desconhecida")
        fontes[src] = fontes.get(src, 0) + 1
        if q.get("fallback"):
            backup.append((p.get("t"), q.get("motivoBrapi")))
    return fontes, backup


PUSH_SEM_COTACAO_KV = "pushSemCotacao"


async def _push_sem_cotacao(conn, uid, r: dict, push_mod) -> None:
    """A2: push "sem cotação — stop/alvo não avaliados", no máximo 1x por
    usuário por dia (kv persistido: sobrevive a deploy), só pelo laço
    agendado (as rotas de ciclo são da sessão fix-push-sync), respeitando a
    classe `protecao` do usuário. O resultado de `send_to_user` vai para o
    obslog — `sent=0` não pode virar silêncio (achado A5)."""
    tickers = list(r.get("semCotacao") or [])
    if not tickers:
        return
    hoje = _today()
    try:
        if not (push_mod.prefs_for(conn, uid) or {}).get("protecao", True):
            return
        est = db.kv_get(conn, PUSH_SEM_COTACAO_KV, None, user_id=uid)
        if isinstance(est, dict) and est.get("data") == hoje:
            return
        db.kv_set(conn, PUSH_SEM_COTACAO_KV, {"data": hoje, "tickers": tickers[:10]}, user_id=uid)
    except Exception as e:  # noqa: BLE001 — sem dedupe confiável, não arrisca spam
        obslog.log("agent", f"push sem cotação: dedupe falhou ({type(e).__name__})", level="warn",
                   uid=str(uid)[:8])
        return
    lista = ", ".join(tickers[:4]) + (f" e mais {len(tickers) - 4}" if len(tickers) > 4 else "")
    titulo = "Sem cotação — stop/alvo não avaliados"
    corpo = (f"{lista}: sem cotação agora, então stop/alvo não foram avaliados (simulação). "
             f"O Operador tenta de novo a cada passada; o motivo está no Diário.")
    try:
        res = await push_mod.send_to_user(conn, uid, titulo, corpo, extra={"kind": "operador"})
    except Exception as e:  # noqa: BLE001 — push é best-effort, mas não mudo
        _registrar_push_falho()
        obslog.log("push", f"sem cotação: envio falhou ({type(e).__name__})", level="warn",
                   uid=str(uid)[:8])
        return
    res = res if isinstance(res, dict) else {}
    enviados = int(res.get("sent") or 0)
    obslog.log("push", f"sem cotação: sent={enviados}/{res.get('total')}",
               level="info" if enviados else "warn", uid=str(uid)[:8],
               detalhes="; ".join(str(d) for d in (res.get("detalhes") or []))[:200])


def _cotacao_barrada(q) -> bool:
    """R1 (quick 261211-psj, 2026-12-11): True se a cotação traz o veredito de
    frescor E ele é negativo. Cotação SEM a chave `frescor` (testes antigos que
    injetam `{price}`) mantém o comportamento de antes: o getter de produção
    (`candle_provider.get_quotes_exclusive`) SEMPRE anexa a chave, e o guardião
    `test_frescor_getter.py` trava isso — então "sem chave" nunca ocorre em
    produção."""
    fr = (q or {}).get("frescor") if isinstance(q, dict) else None
    return isinstance(fr, dict) and fr.get("ok") is False


def _guarda_marca_nao_validado(conn, scope, pos: dict, q, fr_ok, breach_stop, hit_alvo, *,
                               fora_do_laco: bool = False) -> tuple:
    """Fase 53 (D-02/D-13, rollback; revisão pós-gate): guarda do ramo LEGADO (modo != on).
    Marca "não validado" gravada em on nunca vira venda pelo legado, nem o gap legítimo (o
    legado não tem a prova de abertura da R2). Devolve (eventos, bloquear).

    Sem `marcoNaoValidado` é inerte (retorno antecipado, sem import nem kv: golden do off).
    Não reimplementa a checagem: usa `executor_estado.revalidar_nao_validado` (mesma R1 do
    motor, regra de sessão e o fail-closed de marca com estado fora do esperado; o `fr_ok` do legado só olha
    a idade e NÃO é o critério). Escreve SÓ a marca, via `store.atualizar_marca_nao_validado`;
    NUNCA grava carimbo (item 4 revisado, DECISIONS 2026-12-13): a venda retroativa na volta
    para on é barrada pelo piso de armação do executor, não por aqui.
    `fora_do_laco` (sombra sem tick do laço): só PIORA a marca (lado_errado); limpar e
    gap_legitimo não escrevem, espelhando o on fora do laço. `pos` é uma cópia local: a marca
    é reatribuída (dict novo), nunca mutada."""
    marcas = pos.get("marcoNaoValidado")
    if marcas is None:
        return [], False
    from . import executor_estado  # import local: só com marca presente
    from .calendario_pregao import CalendarioPregao
    agora = _agora_brt()
    cal = CalendarioPregao()
    t = pos["t"]
    marcados = [m for m in ("stop", "alvo") if (not isinstance(marcas, dict) or m in marcas)]
    for marco in marcados:
        try:
            r = executor_estado.revalidar_nao_validado(pos, marco, q, agora, cal)
        except Exception as e:  # noqa: BLE001 — marca não muda, segue bloqueando
            obslog.log("agent", "revalidar marca nao validado falhou", level="warn", t=t,
                       marco=marco, erro=repr(e))
            r = "pendente"
        atual = marcas.get(marco) if isinstance(marcas, dict) else None
        estado = atual.get("estado") if isinstance(atual, dict) else None
        acao = None
        if r in ("limpar_legitimo", "limpar_rearme") and not fora_do_laco:
            acao = "limpar"
        elif r in ("gap_legitimo", "lado_errado") and estado == "pendente" \
                and not (fora_do_laco and r == "gap_legitimo"):
            acao = "lado_errado"
        if acao is None:
            continue
        try:
            gravou = store.atualizar_marca_nao_validado(conn, t, marco, acao, user_id=scope)
        except Exception as e:  # noqa: BLE001
            obslog.log("agent", "gravar marca nao validado falhou", level="warn", t=t,
                       marco=marco, erro=repr(e))
            gravou = False
        if gravou and isinstance(marcas, dict):
            if acao == "limpar":
                marcas = {k: v for k, v in marcas.items() if k != marco}
            else:
                marcas = {**marcas, marco: {**atual, "estado": "lado_errado"}}
            if marcas:
                pos["marcoNaoValidado"] = marcas
            else:
                pos.pop("marcoNaoValidado", None)
    marco_cruzado = "stop" if breach_stop else ("alvo" if hit_alvo else None)
    if marco_cruzado is None:
        return [], False
    restante = pos.get("marcoNaoValidado")
    if restante is None or (isinstance(restante, dict) and marco_cruzado not in restante):
        return [], False
    texto = (f"{t}: o {marco_cruzado} foi salvo sem conferir com a cotação e ainda não foi "
             f"confirmado; nenhuma venda simulada foi feita. Revise o {marco_cruzado} para "
             f"reativar a proteção automática.")
    return _aviso_diario(conn, scope, "avisoMarcoNaoValidado", f"{marco_cruzado}:{t}", t, texto), True


async def _run_cycle_inner(conn, scope, quotes_getter, origem: str, t0: float, snapshot_getter=None,
                           option_quotes_getter=None, somente_protecao: bool = False,
                           tick_em: datetime | None = None) -> dict:
    # Fase 53 (D-01): o modo é lido UMA vez por ciclo. off = caminho legado intacto
    # (golden de test_motor_off_equivalencia); sombra = legado igual + comparação;
    # on = A1 (stop/alvo de ação) só por executor.ciclo_a1 (D-03).
    _modo = motor_insumos.modo()
    positions = store.get(conn, "positions", user_id=scope) or []
    ag = store.get(conn, "agent", user_id=scope) or {}
    # Trava estrutural (Fase A): o ciclo PRECISA saber o appMode real do
    # usuário para decidir se "executar" vale — sem isto, `agent_params`
    # ficaria cego e um `mode="executar"` salvo (migração incompleta, escrita
    # por outra via) executaria ordem em Modo Estudo.
    cfg = store.get(conn, "config", user_id=scope) or {}
    app_mode = cfg.get("appMode") if isinstance(cfg, dict) else None
    par = agent_params(ag, app_mode=app_mode)
    _modo_txt = "operador" if app_mode == "operador" else "educacional"
    quotes_data = await quotes_getter([p["t"] for p in positions]) if positions else {}
    sem_cotacao = [p["t"] for p in positions if (quotes_data.get(p["t"]) or {}).get("price") is None]
    # 261209-cot (A2/A3): motivo real de cada ticker sem preço e contagem por
    # fonte — viajam no retorno para o laço logar o tick e decidir o push.
    motivos_sem = {t: _motivo_sem_cotacao(quotes_data.get(t)) for t in sem_cotacao}
    fontes, backup = _fontes_do_ciclo(positions, quotes_data)
    # 261211-psj (2026-12-11, R1 mínimo): posições COM preço cuja cotação o
    # getter de produção marcou como não-fresca (`frescor.ok is False`). Lista
    # SEPARADA de `semCotacao` de propósito: aquela dispara `_push_sem_cotacao`
    # (segundo push) e o resumo diria "não avaliados". `marcos_barrados` guarda só
    # os tickers cujo stop/alvo FOI tocado e barrado — é o que devolve o
    # intervalo do usuário no scheduler (com o Yahoo de backup quase toda posição
    # fica "atrasada"; devolver por todas poria todo usuário no ciclo de 5 min).
    cotacao_atrasada = [p["t"] for p in positions
                        if (quotes_data.get(p["t"]) or {}).get("price") is not None
                        and _cotacao_barrada(quotes_data.get(p["t"]))]
    marcos_barrados: list = []
    diag = {"posicoes": len(positions), "semCotacao": sem_cotacao,
            "motivosSemCotacao": motivos_sem, "fontes": fontes,
            "cotacaoAtrasada": cotacao_atrasada, "marcosBarrados": marcos_barrados}
    events, executed = [], 0

    # PORTÃO DE PREGÃO (quick 261013-vai, D1/D2; achado W4 da 261013-u7w):
    # nenhuma EXECUÇÃO simulada — stop, alvo, trailing, alvo dinâmico, opções,
    # entrada automática — acontece fora do pregão. O ciclo é disparável fora
    # do scheduler (PUT /api/position, buy/sell, run-now, /api/cycle), então o
    # portão mora AQUI e vale para todo chamador, atual ou futuro. Usa o
    # wrapper `in_market_hours` (→ pregao.in_market_hours: feriados,
    # B3_AFTER_MARKET, B3_DEV_MERCADO_ABERTO). Fica DEPOIS das cotações
    # (o aviso precisa do preço) e ANTES de snapshot_getter/opções/entradas.
    # Na abertura o 1º ciclo reavalia com o preço corrente (gap real).
    if not in_market_hours():
        eventos = _avisar_fora_pregao(conn, scope, par, app_mode, positions, quotes_data,
                                      store.get(conn, "optionPositions", user_id=scope) or [])
        if somente_protecao:
            # Fase 53 (D-04): tick H-01 só protege; vencimento de opção é do ciclo acordado.
            executed = 0
        else:
            executed = await _avaliar_opcoes(conn, scope, ag, par, option_quotes_getter, 0, eventos,
                                              app_mode=app_mode, somente_vencimento=True,
                                              snapshot_getter=snapshot_getter)
        if eventos:
            store.push_events(conn, eventos, user_id=scope)
            if scope:
                store.push_agent_log(conn, eventos, user_id=scope)
        return {"events": eventos, "executed": executed, "appMode": app_mode, "mercadoFechado": True, **diag}

    # F2/F3: insumo técnico (ATR) do trailing dinâmico E do alvo dinâmico — os
    # dois reusam o mesmo contexto. Só busca quando algum dos dois PRECISA; no
    # percentual sem alvo dinâmico o ciclo continua custando o que custava.
    # Falha de um ticker não derruba o ciclo: cada critério cai para o default
    # dele e a descrição no Diário denuncia a troca.
    ctxs = {}
    # Fase 50 D-14: a gestão padrão (trailing 2×ATR) também precisa do ATR —
    # custo: 1 snapshot por posição com stop (cache L2 do provedor).
    if ((par["rules"]["trailing"] and par["trailingMode"] != "percentual") or par["alvoDinamico"]
            or any(_gestao_ligada(p) for p in positions or [])) \
            and snapshot_getter is not None and positions and not somente_protecao:
        for p in positions:
            try:
                snap = await snapshot_getter(p["t"])
                if snap:
                    ctxs[p["t"]] = contexto_trailing(snap)
            except Exception as e:  # noqa: BLE001 — insumo técnico é best-effort
                events.append({"time": _now_str(), "kind": "warn",
                               "text": f"Contexto técnico de {p['t']}: indisponível ({e}). "
                                       f"Usando os defaults neste ciclo."})
    # Fase 53 (D-01/D-05, leitura (A) da D-13): em on e sombra o motor observa os tickers de
    # TODAS as posições do escopo, também os sem cotação (o loop faz `continue` neles antes
    # do ponto de coleta abaixo). `_a1_tickers`/`_sombra_pos`/`_legado` são só coletores
    # locais: inertes em off.
    _tickers_escopo = ([p["t"] for p in positions if p.get("t")] if _modo != "off" else [])
    _a1_tickers: list = []
    _sombra_pos: list = []
    _legado: dict = {}
    for pos in list(positions):
        # M9 (auditoria 2026-12-09): try POR POSIÇÃO. Antes, um dado
        # corrompido numa posição (ex.: `qty` string) levantava e derrubava o
        # ciclo inteiro do usuário — o stop das OUTRAS posições não era
        # avaliado. O `continue` de cada ramo abaixo segue valendo.
        try:
            q = quotes_data.get(pos["t"]) or {}
            price = q.get("price")
            if price is None:
                continue
            # R1 (261211-psj): cotação não-fresca nunca move marco nem executa.
            fr_ok = not _cotacao_barrada(q)
            # Fase 50 D-13 (T-50-17) + review WR-02: avalia cada marco SEPARADAMENTE.
            # O marco inválido (alvo ≤ PM, alvo ≤ stop…) nunca dispara venda; o
            # válido segue protegendo (um stop positivo vende no rompimento mesmo
            # com alvo inválido). Aviso 1x/dia. Gestão/trailing só ajustam stop
            # quando o par está íntegro (set_position recusaria o par inválido).
            pos_ef, motivo_inv, plano_ok = _pos_efetiva(pos)
            if motivo_inv:
                events.extend(_avisar_plano_invalido(
                    conn, scope, pos["t"],
                    skill_ref.marcos_plano_txt(_modo_txt, "plano_invalido_diario", ticker=pos["t"], motivo=motivo_inv)))
            # Stop sobe conforme o preço avança; nunca desce. Duas fontes, mesma
            # monotonicidade (a comparação ÚNICA abaixo): a regra global opcional
            # `trailing` (F2: percentual | atr | estrutura) e a gestão padrão da
            # Fase 50 D-14 (breakeven a 1R + 2×ATR). Vale o MAIOR nível — ligar a
            # regra global nunca enfraquece a gestão, nem o contrário.
            gestao_on = plano_ok and _gestao_ligada(pos)
            # Review WR-03: posição legada sem `stopInicial` — ancora o 1R na PRIMEIRA
            # avaliação da gestão (stop ainda abaixo do PM), antes de o trailing
            # subir o stop e encolher o R a cada ajuste.
            if gestao_on and not isinstance(pos.get("stopInicial"), (int, float)) \
                    and float(pos["stop"]) < float(pos["avg"]) and not somente_protecao:
                try:
                    store.set_position(conn, pos["t"], stop_inicial=pos["stop"], user_id=scope)
                    pos = {**pos, "stopInicial": float(pos["stop"])}
                except Exception:  # noqa: BLE001 — âncora é best-effort
                    pass
            trail_on = plano_ok and par["rules"]["trailing"] and pos.get("stop") is not None
            # 261211-psj: sem frescor, gestão/trailing NÃO ajustam o stop (o preço
            # pode ser o fechamento de outro pregão; nenhum marco do usuário muda
            # por dado velho). `_gatilho_saida` segue calculado só para avisar.
            if fr_ok and (gestao_on or trail_on) and not somente_protecao:
                ctx_p = ctxs.get(pos["t"])
                cands = []
                if gestao_on:
                    n_g, chave_g = nivel_gestao(pos, price, ctx_p)
                    if n_g is not None:
                        cands.append((n_g, "gestao", chave_g))
                if trail_on:
                    n_t, crit_t = nivel_trailing(par["trailingMode"], price, par, ctx_p)
                    if n_t is not None:
                        cands.append((n_t, "trail", crit_t))
                novo, origem_n, info_n = max(cands, key=lambda c: c[0]) if cands else (None, None, None)
                if novo is not None and novo > pos["stop"] and novo < price:
                    try:
                        # preco_ref=None: só estrutura (stop<alvo, alvo>PM). O alvo
                        # pode já estar ≤ preço neste mesmo tick (alvo batido) e a
                        # checagem contra a cotação recusaria subir o stop; stop<preço
                        # é garantido acima (`novo < price`).
                        store.set_position(conn, pos["t"], stop=novo, alvo=None, has_stop=True, has_alvo=False,
                                           user_id=scope)
                    except ValueError as e:
                        # Review IN-04: 1x por posição/dia (o ciclo roda a cada poucos minutos).
                        events.extend(_aviso_diario(conn, scope, "avisoStopNaoAjustado", "stop:" + pos["t"], pos["t"],
                                                    f"Stop de {pos['t']} não ajustado: {e}"))
                    else:
                        if origem_n == "gestao":
                            texto_g = skill_ref.marcos_plano_txt(
                                _modo_txt, info_n, ticker=pos["t"], stop=skill_ref.num_br(novo),
                                atr=skill_ref.num_br((ctx_p or {}).get("atr") or 0))
                        else:
                            texto_g = f"Trailing: stop de {pos['t']} ajustado para R$ {skill_ref.num_br(novo)} ({info_n})."
                        # `marcoMotor` (Fase 51): campo ESTRUTURADO para a família 2 do card "Seu dia na bolsa" — o card nunca lê `text`. Sem `t` nem `tag` de propósito: `t` mudaria o roteamento do toque do push e `tag` a classe do evento (`classe_do_evento` segue recebendo None para este evento, como antes).
                        events.append({"time": _now_str(), "kind": "info", "text": texto_g,
                                       "marcoMotor": {"tipo": "breakeven" if info_n == "gestao_breakeven" else "stop_subiu",
                                                      "ticker": pos["t"], "stop": novo, "motivo": info_n}})
                        pos = {**pos, "stop": novo}
                        pos_ef = {**pos_ef, "stop": novo}
            breach_stop, hit_alvo = _gatilho_saida(par, pos_ef, price)
            # F3: alvo batido, sem stop rompido — antes de fechar, tenta ESTENDER.
            # Só quando o Alex ligou (`alvoDinamico`); senão o comportamento de
            # sempre (fecha no alvo) continua intacto.
            if fr_ok and hit_alvo and not breach_stop and par["alvoDinamico"] and not somente_protecao:
                novo_alvo, criterio = avaliar_alvo_dinamico(price, pos, ctxs.get(pos["t"]))
                if novo_alvo is not None:
                    usadas = int(pos.get("alvoExtensoes") or 0) + 1
                    try:
                        store.set_position(conn, pos["t"], alvo=novo_alvo, has_alvo=True,
                                            alvo_extensoes=usadas, user_id=scope, preco_ref=price)
                    except ValueError as e:
                        events.append({"time": _now_str(), "kind": "warn",
                                       "text": f"Alvo de {pos['t']} não estendido: {e}"})
                    else:
                        events.append({"time": _now_str(), "kind": "info",
                                       "text": f"Alvo dinâmico: {pos['t']} {criterio}."})
                        pos = {**pos, "alvo": novo_alvo, "alvoExtensoes": usadas}
                        pos_ef = {**pos_ef, "alvo": novo_alvo}  # Fase 53: a sombra enxerga o alvo estendido
                        hit_alvo = False
            # Fase 53 (D-01/D-03/D-05): a partir daqui o A1 legado (venda de stop/alvo) é do
            # modo. Em on o `continue` abaixo impede o bloco legado inteiro (D-03): a venda
            # sai só por executor.ciclo_a1 -> executor.aplicar, DEPOIS do loop, com a posição
            # já catracada relida do kv (D-05). O bloco legado continua no código, atrás de
            # `_modo != "on"`; nada foi apagado ou movido.
            if _modo in ("on", "sombra"):
                _a1_tickers.append(pos["t"])
                if _modo == "on":
                    continue
                # sombra: cópia de ANTES da guarda e da venda legada; o dict aninhado da marca
                # é copiado fundo (a guarda nunca muta o snapshot que a sombra recebe).
                _sombra_pos.append(
                    {**pos_ef, "marcoNaoValidado": copy.deepcopy(pos_ef["marcoNaoValidado"])}
                    if "marcoNaoValidado" in pos_ef else dict(pos_ef))
            # Fase 53 (D-02/D-13, rollback): marca "não validado" gravada em on nunca vira
            # venda pelo legado (modo != on). Sem marca é inerte (golden do off).
            if pos.get("marcoNaoValidado") is not None:
                pos = dict(pos)  # a guarda reatribui a marca na cópia local
                _ev_g, _bloq_g = _guarda_marca_nao_validado(
                    conn, scope, pos, q, fr_ok, breach_stop, hit_alvo,
                    fora_do_laco=(_modo == "sombra" and tick_em is None))
                events.extend(_ev_g)
                if _bloq_g:
                    _legado[(pos["t"], "stop" if breach_stop else "alvo")] = {
                        "executou": False, "preco": None, "motivo": "marco_nao_validado"}
                    continue
            if not (breach_stop or hit_alvo):
                continue
            motivo = "stop atingido" if breach_stop else "alvo atingido"
            valor_op = price * (pos.get("qty") or 0)
            if not fr_ok:
                # R1 (quick 261211-psj, 2026-12-11) — incidente RENT3: 11/12 10:05:47
                # o ciclo vendeu 500 a R$ 27,16 = fechamento de 10/12, antes do
                # primeiro negócio do dia. Aqui o marco tocado com cotação sem
                # carimbo / de outro pregão / atrasada NÃO executa e segue ARMADO
                # (não cancela, não consome teto, não chama `store.sell`). O gate
                # vem ANTES do modo (o aviso vale também em "apenas sinalizar": o
                # "Sinal do agente" com dado de véspera é o mesmo defeito) e ANTES
                # de lastro/teto, que afirmariam algo sobre um rompimento medido em
                # dado velho. Diário 1x/dia por (ticker, marco); o push sai pelo
                # funil do 261211-nex (`naoExecutado`, motivo `cotacao_atrasada`),
                # só quando o servidor de fato executaria (executar + serverEnabled).
                _tipo_fr = "stop" if breach_stop else "alvo"
                _fr = q["frescor"]
                _legado[(pos["t"], _tipo_fr)] = {"executou": False, "preco": None,
                                                 "motivo": _fr.get("motivo")}
                # Revisão adversarial (2026-12-11): só "fora do pregão corrente"/"sem
                # carimbo" devolvem o intervalo do usuário (o dado novo pode chegar no
                # próximo tick). "cotacao_atrasada" é dado válido porém velho: re-rodar a
                # cada 300 s só queimaria a cota brapi (fatia agente transborda p/ reserva).
                if _fr.get("motivo") != "cotacao_atrasada":
                    marcos_barrados.append(pos["t"])
                _txt_fr = (f"{pos['t']} com {motivo} (cotação R$ {skill_ref.num_br(price)}), mas "
                           f"{frescor.frase(_fr, q.get('source'))}. Nenhuma venda simulada foi feita: "
                           f"o {_tipo_fr} segue armado e o ciclo tenta de novo com cotação do pregão "
                           f"atual. Este aviso aparece uma vez por dia.")
                for _ev_f in _aviso_diario(conn, scope, "avisoCotacaoAtrasada",
                                           f"{_tipo_fr}:{pos['t']}", pos["t"], _txt_fr):
                    if par["mode"] == "executar" and ag.get("serverEnabled"):
                        _ev_f["naoExecutado"] = _marco_nao_executado(
                            _tipo_fr, "cotacao_atrasada", pos["t"], price, None, q.get("source"))
                    events.append(_ev_f)
                continue
            if par["mode"] != "executar":
                _legado[(pos["t"], "stop" if breach_stop else "alvo")] = {
                    "executou": False, "preco": None, "motivo": "sinalizar"}
                events.append({"time": _now_str(), "kind": "warn",
                               "text": f"Sinal do agente: {pos['t']} com {motivo} (R$ {skill_ref.num_br(price)}). Modo 'apenas sinalizar' — nenhuma operação feita."})
                continue
            # quick 261021-spd: posição 100% travada como lastro de CALL coberta
            # não tem o que vender. Antes o ciclo chamava `store.sell` a cada tick,
            # o motor gravava uma rejeição nova no histórico (a poda por
            # CAP_REJEICOES descartava rejeições legítimas) e o Diário ganhava um
            # warn novo. Pré-checa pela fonte única `store.qty_livre`, avisa 1x
            # por posição/dia e segue o laço — sem rejeição, sem consumir teto.
            livre = store.qty_livre(pos)
            if livre <= 0:
                _legado[(pos["t"], "stop" if breach_stop else "alvo")] = {
                    "executou": False, "preco": None, "motivo": "lastro"}
                # 261211-nex (decisão do Alex, 2026-12-11): com o servidor ligado, o
                # aviso do dia leva `naoExecutado` (o funil manda o push).
                _tipo_ne = "stop" if breach_stop else "alvo"
                for _ev_l in _avisar_lastro_travado(
                    conn, scope, pos["t"],
                    f"{pos['t']} com {motivo} (R$ {skill_ref.num_br(price)}): nenhuma venda foi feita porque "
                    f"{pos.get('qtyTravada')} ação(ões) estão travadas como lastro de uma CALL "
                    f"coberta aberta — recompre a call para liberar. Nada foi debitado do teto "
                    f"diário de operações. Este aviso aparece uma vez por dia.", _tipo_ne):
                    if ag.get("serverEnabled"):
                        _ev_l["naoExecutado"] = _marco_nao_executado(
                            _tipo_ne, "lastro", pos["t"], price, None, q.get("source"))
                    events.append(_ev_l)
                continue
            if _ops_today(ag) + executed >= par["maxOpsDia"]:
                _legado[(pos["t"], "stop" if breach_stop else "alvo")] = {
                    "executou": False, "preco": None, "motivo": "teto_diario"}
                # 261211-nex: marca o evento para o funil de push (só com serverEnabled);
                # o `text` segue byte-idêntico.
                _ev_t = {"time": _now_str(), "kind": "warn",
                         "text": f"Teto diário de operações atingido ({par['maxOpsDia']}). {pos['t']} com {motivo} ficou registrado, sem execução."}
                if ag.get("serverEnabled"):
                    _ev_t["naoExecutado"] = _marco_nao_executado(
                        "stop" if breach_stop else "alvo", "teto_diario", pos["t"], price,
                        par["maxOpsDia"], q.get("source"))
                events.append(_ev_t)
                continue
            if par["maxValorOp"] > 0 and valor_op > par["maxValorOp"]:
                _legado[(pos["t"], "stop" if breach_stop else "alvo")] = {
                    "executou": False, "preco": None, "motivo": "teto_operacao"}
                _ev_t = {"time": _now_str(), "kind": "warn",
                         "text": f"Teto por operação (R$ {skill_ref.num_br(par['maxValorOp'])}) excedido em {pos['t']} (R$ {skill_ref.num_br(valor_op)}). Registrado, sem execução."}
                if ag.get("serverEnabled"):
                    _ev_t["naoExecutado"] = _marco_nao_executado(
                        "stop" if breach_stop else "alvo", "teto_operacao", pos["t"], price,
                        par["maxValorOp"], q.get("source"))
                events.append(_ev_t)
                continue
            # 260824-i45 (item 3): o `pnl` vem do RETORNO de `store.sell`
            # (`store.py:650`), o motor determinístico — recompor
            # `(price - avg) * qty` aqui violaria o princípio 5 do CLAUDE.md
            # (número de carteira só sai do motor). Este call site vende sempre
            # TOTAL (sem `qty=`), então o valor é realizado, em R$ e com o sinal
            # certo. `pnl is None` (posição sumiu entre a leitura e a venda)
            # mantém o texto de antes — sem inventar resultado.
            pnl = store.sell(conn, pos["t"], price, user_id=scope, motivo="stop" if breach_stop else "alvo",
                             origem="automatico")  # ADR-012 (Fase 3) / ADR15-04
            # (quick 261021-spd: o caso de lastro agora é barrado ANTES, acima; o
            # ramo abaixo cobre a corrida "posição sumiu" e segue defensivo para o
            # lastro.)
            # A-08 (auditoria 2026-09-10): `pnl is None` significa que o motor NÃO
            # vendeu nada (`store.py:709` posição já sumiu — outro caminho vendeu
            # entre a leitura e esta chamada; ou `:712` lastro travado de CALL
            # coberta, que já registra rejeição). Antes, só o TEXTO do resultado
            # era condicional: `executed`, `_bump_ops` e o evento `kind:"buy"`
            # rodavam do mesmo jeito. Consequência medida: o Diário registrava uma
            # venda que não houve, o funil de push disparava "Proteção simulada: X
            # vendido" (o filtro do push é exatamente `kind == "buy"`), e o teto
            # diário de operações era consumido por operação inexistente. Nenhum
            # número de carteira era afetado — o motor é a fonte única e ele não
            # mexeu em nada; o defeito é afirmar ao usuário algo falso
            # (princípio 9: estado correto, nunca inventado).
            #
            # ORDER_LOCK não é a correção: o ciclo teria de segurar a trava
            # atravessando espera de rede (o `await` das cotações), o que o
            # repositório proíbe. A venda perdida é legítima — quem vendeu primeiro
            # vendeu; o que o ciclo tem de fazer é não mentir sobre isso.
            if pnl is None:
                # Evento, não silêncio (princípio 9) — mas `kind:"warn"`, que o
                # funil de push ignora, e SEM `tag` de execução: não houve
                # operação, então não existe classe de push a notificar. O estado
                # real é distinguido relendo a posição pelo motor, nunca inferido.
                _ainda = next((p for p in (store.get(conn, "positions", user_id=scope) or [])
                               if p.get("t") == pos["t"]), None)
                if _ainda is None:
                    _motivo_nao = "a posição já não estava na carteira (fechada por outro caminho)"
                else:
                    _motivo_nao = ("o motor recusou a venda — as ações estão travadas como "
                                   "lastro de uma CALL coberta aberta")
                _ev_p = {"time": _now_str(), "kind": "warn", "t": pos["t"],
                         "text": (f"{pos['t']} com {motivo} (R$ {skill_ref.num_br(price)}): nenhuma venda "
                                  f"foi feita porque {_motivo_nao}. Nada foi debitado do "
                                  f"teto diário de operações.")}
                # 261211-nex: só o recusa-por-lastro do motor é marco barrado; posição
                # que sumiu (`_ainda is None`) não é falha de guarda.
                if _ainda is not None and ag.get("serverEnabled"):
                    _ev_p["naoExecutado"] = _marco_nao_executado(
                        "stop" if breach_stop else "alvo", "lastro", pos["t"], price, None, q.get("source"))
                events.append(_ev_p)
                continue
            _legado[(pos["t"], "stop" if breach_stop else "alvo")] = {
                "executou": True, "preco": price, "motivo": "stop" if breach_stop else "alvo"}
            executed += 1
            _bump_ops(conn, scope, store.get(conn, "agent", user_id=scope) or ag)
            if livre < (pos.get("qty") or 0):
                # parcial: o motor vendeu só o livre (`livre` lido dele antes da venda)
                _txt = (f"Proteção simulada: {pos['t']} — {livre} de {pos.get('qty')} ação(ões) vendidas "
                        f"({motivo}) a R$ {skill_ref.num_br(price)}; {pos.get('qtyTravada')} seguem travadas como "
                        f"lastro. Resultado realizado: R$ {skill_ref.num_br_sinal(pnl)}.")
            else:
                _txt = (f"Proteção simulada: {pos['t']} vendido ({motivo}) a R$ {skill_ref.num_br(price)}."
                        f" Resultado realizado: R$ {skill_ref.num_br_sinal(pnl)}.")
            # `t`/`tag` (item 2): o marco já existia como `breach_stop`/`motivo` e
            # morria aqui — só `text` viajava até o push, que caía no genérico.
            # 261127: `preco` alimenta o CORPO curto do push (`skill_ref.push_corpo`).
            # Venda PARCIAL não leva `preco`: o corpo curto não diria quantas ações
            # ficaram travadas, então ela cai no `text` completo (cortado em 110).
            # 261209-cot (A1): a FONTE do preço que decidiu a venda viaja
            # estruturada (`fonte`, `fallback`) — rotulada, nunca no `text` (os
            # guardiões do corpo do push leem o texto).
            # 261211-psj: carimbo e idade da cotação que decidiu a venda (aditivo;
            # `text` byte-idêntico) — é a medição do atraso real da brapi no pregão.
            _fr_v = q.get("frescor") if isinstance(q.get("frescor"), dict) else None
            events.append({"time": _now_str(), "kind": "buy", "t": pos["t"],
                           "tag": "stop" if breach_stop else "alvo", "pnl": pnl,
                           "fonte": q.get("source"), **({"fallback": True} if q.get("fallback") else {}),
                           **({"asOf": _fr_v.get("asOf"), "idadeCotacaoS": _fr_v.get("idadeS")} if _fr_v else {}),
                           **({"preco": price} if livre >= (pos.get("qty") or 0) else {}),
                           "text": _txt})
        except Exception as e:  # noqa: BLE001 — 1 posição não derruba as demais
            _t_err = str(pos.get("t") if isinstance(pos, dict) else pos)
            obslog.log("agent", f"posição {_t_err} falhou na avaliação: {type(e).__name__}: {str(e)[:120]}",
                       level="warn", uid=str(scope)[:8], origem=origem)
            events.append({"time": _now_str(), "kind": "warn", "t": _t_err,
                           "text": (f"{_t_err}: erro ao avaliar a posição neste ciclo ({type(e).__name__}). "
                                    f"Nenhuma operação foi feita nela; as demais posições seguiram "
                                    f"normalmente. Tento de novo no próximo ciclo.")})
            continue
    # Fase 53 (D-01/D-03/D-05): A1 pelo motor. Roda DEPOIS do loop (trailing, gestão e alvo
    # dinâmico já gravaram: o executor recebe a posição catracada, relida do kv) e ANTES de
    # A2-A5, que seguem pelo legado (D-04). Chamado também com `_a1_tickers` vazio: o motor
    # observa os tickers sem cotação (leitura (A) da D-13).
    if _modo == "on":
        _a1_pos_aviso = []
        try:
            from . import executor  # import local: executor importa agent só dentro de funções
            _pos_kv = store.get(conn, "positions", user_id=scope) or []
            _a1_pos = [_pos_efetiva(p)[0] for p in _pos_kv if p.get("t") in _a1_tickers]
            _a1_pos_aviso = _a1_pos
            _par_a1 = par
            if somente_protecao and par["alvoDinamico"]:
                # tick H-01 é cache-only (D-08), sem ATR: não decide estender alvo; o alvo dessas
                # contas só é decidido no ciclo acordado. Cópia: `par` é usado por A2-A5.
                _par_a1 = {**par, "rules": {**par["rules"], "alvo": False}}
            _r_a1 = executor.ciclo_a1(
                conn, scope, _a1_pos, store.get(conn, "optionPositions", user_id=scope) or [],
                _par_a1, ag, app_mode, quotes_data, _agora_brt(),
                server_enabled=par["serverEnabled"], silenciar_cotacao=somente_protecao,
                tick_em=tick_em, tickers_observados=_tickers_escopo)
            events.extend(_r_a1["events"])
            executed += _r_a1["executed"]
            marcos_barrados.extend(t for t in _r_a1["marcosBarrados"] if t not in marcos_barrados)
        except Exception as e:  # noqa: BLE001 — falha do motor não derruba A2-A5 nem cai no legado
            obslog.log("agent", "motor ciclo_a1 falhou", level="error",
                       escopo=str(scope)[:8], erro=repr(e))
            try:  # WR-01: a falha total não pode ser muda (princípio 9); nunca religa o A1 legado
                from . import executor
                events.extend(executor.falha_total_ciclo(
                    conn, scope, _a1_pos_aviso, par, quotes_data))
            except Exception as e2:  # noqa: BLE001
                obslog.log("agent", "aviso de falha do motor falhou", level="error",
                           escopo=str(scope)[:8], erro=repr(e2))
    elif _modo == "sombra":
        try:
            from . import executor
            executor.sombra(conn, scope, _sombra_pos,
                            store.get(conn, "optionPositions", user_id=scope) or [], par, ag,
                            quotes_data, _agora_brt(), _legado,
                            conta_sem_server_enabled=not par["serverEnabled"], tick_em=tick_em,
                            tickers_observados=_tickers_escopo)
        except Exception as e:  # noqa: BLE001 — a sombra nunca derruba o ciclo
            obslog.log("agent", "motor sombra falhou", level="warn", escopo=str(scope)[:8],
                       erro=repr(e))
    if not somente_protecao:  # Fase 53 (D-04): tick H-01 só protege
        executed = await _avaliar_opcoes(conn, scope, ag, par, option_quotes_getter, executed, events,
                                          app_mode=app_mode, somente_vencimento=False,
                                          snapshot_getter=snapshot_getter)
    # Fase B: entrada automática — DEPOIS da saída (stop/alvo) e das opções,
    # de propósito (não faz sentido abrir posição nova no mesmo ciclo em que
    # talvez feche outra do mesmo ticker). Early return interno cobre
    # entradaAuto=False/Modo Estudo sem custo extra de kv.
    if not somente_protecao:
        executed = await _avaliar_entradas(conn, scope, ag, par, app_mode, positions, executed, events)
    # Fase 53 (H-01, revisão 2): tick cache-only sem execução não escreve no Diário (evita
    # empurrar eventos reais para fora do limite da lista e aviso de cotação de ontem).
    # Com somente_protecao=False é sempre falso e o bloco abaixo é byte a byte o de hoje.
    _silencioso = bool(somente_protecao and executed == 0 and not events)
    dur = time.monotonic() - t0
    resumo = f"Ciclo ({origem}) em {dur:.1f}s · {len(positions)} posição(ões) · {executed} execução(ões)"
    if backup:
        # A1: preço servido pelo backup é dado REAL e ROTULADO (princípio 3/4).
        from .candle_provider import MOTIVOS_SEM_COTACAO  # import local: sem ciclo
        resumo += (" · cotação de reserva (Yahoo, backup oficial) em "
                   + ", ".join(f"{t} (brapi: {MOTIVOS_SEM_COTACAO.get(m, m or 'sem cotação')})"
                               for t, m in backup))
    if cotacao_atrasada:
        # R1 (261211-psj): o resumo nunca pode dizer "Nenhum stop/alvo atingido"
        # quando há cotação não-fresca — a posição NÃO foi avaliada de verdade.
        _det = "; ".join(
            f"{t} ({frescor.frase(quotes_data[t]['frescor'], quotes_data[t].get('source'))})"
            for t in cotacao_atrasada)
        resumo += (" · cotação fora do pregão atual/atrasada: " + _det
                   + " — stop/alvo dessas posições não executam até chegar cotação nova;"
                     " tento de novo no próximo ciclo")
        obslog.log("agent", f"cotação atrasada: {', '.join(cotacao_atrasada)} — stop/alvo não executam",
                   level="info" if _silencioso else "warn", uid=str(scope)[:8], origem=origem,
                   detalhe="; ".join(
                       f"{t}:{quotes_data[t]['frescor'].get('motivo')}/idadeS="
                       f"{quotes_data[t]['frescor'].get('idadeS')}/asOf="
                       f"{quotes_data[t]['frescor'].get('asOf')}/fonte={quotes_data[t].get('source')}"
                       for t in cotacao_atrasada))
    if sem_cotacao:
        # A2: o motivo é o que a fonte disse — antes era o palpite "provável
        # rate-limit do provedor" (guardião em test_fase3_operador atualizado).
        resumo += (" · SEM cotação: "
                   + "; ".join(f"{t} ({motivos_sem[t]})" for t in sem_cotacao)
                   + " — stop/alvo dessas posições NÃO foram avaliados nesta passada; "
                     "tento de novo no próximo ciclo")
        if not _silencioso:
            events.append({"time": _now_str(), "kind": "warn", "text": resumo})
        obslog.log("agent", f"sem cotação: {', '.join(sem_cotacao)} — stop/alvo não avaliados",
                   level="info" if _silencioso else "warn", uid=str(scope)[:8], origem=origem,
                   motivos="; ".join(
                       f"{t}:{(quotes_data.get(t) or {}).get('motivoBrapi') or '-'}/"
                       f"{(quotes_data.get(t) or {}).get('motivo') or '-'}" for t in sem_cotacao),
                   detalhe=motivos_sem[sem_cotacao[0]])
    elif cotacao_atrasada:
        if not _silencioso:
            events.append({"time": _now_str(), "kind": "warn", "text": resumo})
    elif not events:
        if not _silencioso:
            events.append({"time": _now_str(), "kind": "info",
                           "text": resumo + ". Nenhum stop/alvo atingido."})
    else:
        events.append({"time": _now_str(), "kind": "info", "text": resumo})
    if not _silencioso:
        store.push_events(conn, events, user_id=scope)
        if scope:  # log persistente do agente (3.3a) só faz sentido por usuário
            store.push_agent_log(conn, events, user_id=scope)
    # `appMode` (260824-i45, item 2): o modo já foi lido acima para o
    # `agent_params`; devolvê-lo poupa o funil D3 de uma leitura de kv por
    # usuário por tick só para escolher o vocabulário do título.
    return {"events": events, "executed": executed, "appMode": app_mode, **diag}


def _agent_rows(conn) -> list:
    """(uid, ag) de todo usuário com seção `agent` no kv. Extraído de
    list_server_users para ser reusado sem duplicar a query — o contrato de
    list_server_users NÃO muda (mesma varredura, mesmo retorno)."""
    rows = conn.execute("SELECT key, value FROM kv WHERE key LIKE 'u:%:agent'").fetchall()
    out = []
    import json as _json
    for key, value in rows:
        try:
            ag = _json.loads(value)
        except (ValueError, TypeError):
            continue
        if isinstance(ag, dict):
            out.append((key[len("u:"):-len(":agent")], ag))
    return out


def list_server_users(conn) -> list:
    """Usuários com o agente server-side LIGADO (varre o kv 'u:<id>:agent')."""
    return [uid for uid, ag in _agent_rows(conn) if ag.get("serverEnabled")]


def list_protecao_sem_operador(conn) -> list:
    """qa/41 (H6): usuários com stop/alvo ARMADO numa posição e o Operador no
    servidor DESLIGADO.

    Por que isto existe: "proteção armada" (stop/alvo na posição) e "Operador
    no servidor" (serverEnabled) são controles SEPARADOS, e armar o primeiro
    não liga o segundo. `/api/cycle` e `/api/agent/run-now` — os caminhos do
    app ABERTO — chamam run_cycle_for direto, sem consultar serverEnabled;
    este laço consulta. Resultado: quem arma o stop sem ligar o Operador vê a
    ordem executar com o app aberto e NADA acontecer com o app fechado.
    Parece bug do agente; é assimetria de contrato entre os dois caminhos.

    O laço não pode ligar o Operador por conta própria (é decisão do usuário —
    e ligar sozinho seria pior: executaria ordem que ninguém pediu). O que ele
    PODE é parar de ser silencioso: contar no status e avisar no Diário."""
    out = []
    for uid, ag in _agent_rows(conn):
        if ag.get("serverEnabled"):
            continue                                   # já é cuidado pelo laço
        # Sem app_mode de propósito: esta função varre TODO usuário com seção
        # `agent` no kv (via _agent_rows) sem carregar a config de cada um —
        # custaria uma leitura extra por usuário só para contar. Não é um
        # ponto de execução (só conta quem tem stop/alvo ARMADO), então a
        # trava da Fase A não se aplica aqui: `rules.stop`/`rules.alvo` não
        # mudam com o appMode.
        # Isolamento POR USUÁRIO: `agent_params` faz int()/float() diretos, e um
        # valor corrompido na seção `agent` de UM usuário não pode derrubar a
        # varredura (e, via `scheduler_loop`, pendentes + stop/alvo de todos).
        # Só esta varredura de AVISO é tolerante; execução não passa por aqui.
        try:
            par = agent_params(ag)
            if not (par["rules"]["stop"] or par["rules"]["alvo"]):
                continue                               # nem stop nem alvo valem para ele
            for p in (store.get(conn, "positions", user_id=uid) or []):
                if ((par["rules"]["stop"] and p.get("stop") is not None) or
                        (par["rules"]["alvo"] and p.get("alvo") is not None)):
                    out.append(uid)
                    break
        except Exception as e:  # noqa: BLE001 — um usuário ruim não trava os demais
            _log_falha_uma_vez_por_dia(
                uid, "varredura de proteção sem operador", "ignorado nesta varredura", e)
    return out


_FALHAS_LOGADAS: set = set()


def _log_falha_uma_vez_por_dia(uid, contexto: str, acao: str, exc: Exception) -> None:
    """Loga a falha por usuário no máximo 1x/dia/processo (a varredura roda a
    cada tick e em /api/status). Só o TIPO da exceção: a mensagem carrega o
    valor corrompido, que é conteúdo do usuário."""
    chave = (str(uid), contexto, _today())
    if chave in _FALHAS_LOGADAS:
        return
    if len(_FALHAS_LOGADAS) > 5000:      # teto: nunca cresce sem limite
        _FALHAS_LOGADAS.clear()
    _FALHAS_LOGADAS.add(chave)
    print(f"[agent] {contexto} falhou para {str(uid)[:8]}… "
          f"(ação: {acao}): {type(exc).__name__}")


def _avisar_protecao_sem_operador(conn) -> int:
    """qa/41 (H6): avisa NO DIÁRIO, 1x/dia, quem tem proteção armada sem o
    Operador ligado. Gate persistido no kv (não em memória) — senão o deploy
    zeraria e o aviso repetiria. Best-effort: nunca derruba o laço."""
    n = 0
    hoje = _today()
    for uid in list_protecao_sem_operador(conn):
        try:
            if db.kv_get(conn, "avisoProtecaoSemOperador", None, user_id=uid) == hoje:
                continue
            store.push_agent_log(conn, [{"time": _now_str(), "kind": "warn", "text": (
                "Você tem stop/alvo armado numa posição, mas o Operador no servidor está "
                "DESLIGADO. Sem ele, a proteção só é avaliada enquanto o app está aberto — "
                "com o app fechado, ninguém acompanha o preço por você. Ligue em "
                "Perfil → Operador para o servidor acompanhar suas posições no pregão."
            )}], user_id=uid)
            db.kv_set(conn, "avisoProtecaoSemOperador", hoje, user_id=uid)
            n += 1
        except Exception as e:  # noqa: BLE001 — aviso nunca derruba o laço
            _log_falha_uma_vez_por_dia(uid, "aviso de proteção sem operador", "aviso não gravado", e)
    return n


async def _avisar_gatilhos(conn) -> int:
    """Vigia do gatilho: varre quem consentiu e envia o aviso de condição
    atingida. Isolado do `notify_push` do Operador de propósito — esta classe
    vai SILENCIOSA (priority 5, sem som) e com o payload carregando o ticker,
    para o toque na notificação ter destino.

    O fan-out é concorrente com UM cliente HTTP compartilhado: `send_to_user`
    abre uma conexão por chamada e espera até 10 s por token, em série. Com N
    usuários isso travaria a passada intraday e o ciclo de todo mundo atrás.
    """
    # imports locais: sem ciclo de import (timing_watch → timing → intraday)
    from . import candles as candles_mod, intraday, push, radar_daily, timing_watch
    if timing_watch.kill_switch_on():
        return 0
    import httpx
    p = candles_mod.normalize_period(None)   # período CANÔNICO do Radar diário
    radar_stored = radar_daily.get_stored(conn, p)
    intra_stored = intraday.get_stored(conn)
    async with httpx.AsyncClient(http2=True, timeout=10) as cliente:
        async def _enviar(uid, titulo, corpo, tickers):
            # `t` SÓ no aviso de um ativo. No agregado ("3 ativos · condição
            # atingida"), mandar `tickers[0]` faria o toque levar em silêncio a
            # UM deles e fixar a explicação nos números dele — o mesmo erro de
            # ticker trocado que a reserva da eleição existe para evitar, e
            # justamente no caminho da abertura, quando mais gente é avisada.
            extra = {"kind": "timing"}
            if len(tickers) == 1:
                extra["t"] = tickers[0]
            # 260824-i45 (item 4): registra o EVENTO DE MERCADO em
            # `agent.events` — a tela "EVENTOS E AVISOS RECENTES"
            # (App.jsx:4301). Até aqui o único rastro do gatilho era a linha de
            # ENTREGA logo abaixo ("Aviso de condição atingida enviado a
            # N/M aparelho(s)"), que vai para o `agentLog` (tela técnica) e
            # registra o ENVIO, não o evento — ela continua existindo, sem
            # alteração. Vem ANTES do `try` do envio de propósito: o evento de
            # mercado aconteceu independentemente de a entrega dar certo.
            # `t` só no caso de UM ativo, pela mesma razão do comentário acima.
            try:
                store.push_events(conn, [{"time": _now_str(), "kind": "info",
                                          "tag": "timing-gatilho",
                                          "t": tickers[0] if len(tickers) == 1 else None,
                                          "text": corpo}], user_id=uid)
            except Exception as e:  # noqa: BLE001 — registro nunca derruba o aviso
                print(f"[timing_watch] registro do evento para {uid[:8]}… falhou: {e}")
            try:
                # `send_to_user` NÃO levanta nos casos que importam: devolve
                # sent=0 para APNs não configurado, aparelho sem token, HTTP
                # não-200 e token rejeitado. Logar "enviado" sem ler o retorno
                # faria o Diário afirmar uma entrega que não houve — e a vaga
                # do dia já foi gasta (`avisados` é gravado antes do envio).
                # Todo o `_REASON_HELP` existe para não perder essa distinção.
                r = await push.send_to_user(conn, uid, titulo, corpo, som=False,
                                            prioridade="5", client=cliente, extra=extra)
                alvos = ", ".join(tickers)
                if r.get("sent"):
                    txt, kind = (f"Aviso de condição atingida enviado a {r['sent']}/{r['total']} "
                                 f"aparelho(s): {alvos}."), "info"
                else:
                    detalhes = "; ".join(r.get("detalhes") or []) or "nenhum aparelho registrado"
                    txt, kind = (f"Aviso de condição atingida NÃO entregue ({alvos}): {detalhes}. "
                                 "O aviso deste ativo não se repete hoje — abra o app para ver o "
                                 "estado atual."), "warn"
                store.push_agent_log(conn, [{"time": _now_str(), "kind": kind, "text": txt}],
                                     user_id=uid)
            except Exception as e:  # noqa: BLE001 — push é best-effort
                print(f"[timing_watch] envio para {uid[:8]}… falhou: {e}")
        return await timing_watch.maybe_run(conn, radar_stored, intra_stored, _enviar)


# --------------------------------------------------------------------------
# Fase 53 (D-06 / D-04 / H-01 / D-12): scheduler acordável, passada rápida,
# varredura das contas H-01 só com cache e vivacidade global (2026-12-14).
# --------------------------------------------------------------------------
_REENFILEIRA_APOS_S = 1.0   # escopo ocupado volta à fila daqui a 1 s (não gira em CPU)


_FALHAS_PASSADA: dict = {}          # WR-04: escopo -> falhas seguidas de run_cycle_for na passada
_MAX_RETENTATIVAS_PASSADA = 3


async def _passada_rapida(conn, evento, quotes_getter, notify_push, snapshot_getter,
                          option_quotes_getter) -> int:
    """D-06: roda `run_cycle_for` SÓ dos escopos que as rotas pediram (despertador),
    sem repetir radar, intraday, pendentes nem hooks globais do tick. Só em `on`;
    kill-switch e pregão são re-checados aqui (fail-closed: pedido descartado).

    NÃO é tick: não chama `registrar_tick` e roda `run_cycle_for` sem `tick_em`
    (fora do laço, D-13 opção (P) confirmada em 2026-12-13: piso = agora, sem
    observação, sem marcador; é o mesmo que o ciclo direto das rotas faz em sombra).

    NÃO escreve LAST_USER_RUN (2026-12-13, revisão rodada 1, blocker adversarial):
    paridade com o /api/cycle de hoje, que não o toca. Se a passada o avançasse, o
    app aberto chamando /api/cycle a cada intervalMin manteria fechado o gate do
    laço, o usuário nunca rodaria com `tick_em`, a marca D-13 nunca seria limpa e o
    stop ficaria morto o pregão inteiro. O gate intervalMin do laço mede só as
    passadas do próprio laço. Devolve quantos escopos foram re-enfileirados."""
    pedidos = despertador.drenar()
    if not pedidos:
        return 0
    if motor_insumos.modo() != "on":
        obslog.log("agent", "despertar descartado: motor fora de on", level="info",
                   escopos=len(pedidos))
        return 0
    if kill_switch_on() or not in_market_hours():
        obslog.log("agent", "despertar descartado: kill-switch ou fora do pregão",
                   level="info", escopos=len(pedidos))
        return 0
    reenfileirados = 0
    for escopo, (origem, t_pedido) in pedidos.items():
        uid = None if escopo == despertador.ANON else escopo
        try:
            if escopo in _CYCLE_BUSY:
                despertador.reenfileirar(uid, origem)
                reenfileirados += 1
                continue
            latencia = time.monotonic() - t_pedido
            r = await run_cycle_for(conn, uid, quotes_getter, origem=origem,
                                    snapshot_getter=snapshot_getter,
                                    option_quotes_getter=option_quotes_getter)
            if r.get("skipped"):
                despertador.reenfileirar(uid, origem)
                reenfileirados += 1
                continue
            _FALHAS_PASSADA.pop(escopo, None)
            obslog.log("agent", "passada rápida", level="info", origem=origem,
                       uid=str(uid or "anon")[:8], latenciaS=round(latencia, 2),
                       executadas=r.get("executed", 0))
            if uid:
                await push_eventos_executados(conn, uid, r, notify_push)
        except Exception as e:  # noqa: BLE001 — um escopo ruim não derruba a passada
            # WR-04: o pedido já foi drenado; sem reenfileirar ele se perderia até o próximo tick.
            n = _FALHAS_PASSADA.get(escopo, 0) + 1
            _FALHAS_PASSADA[escopo] = n
            if n <= _MAX_RETENTATIVAS_PASSADA:
                obslog.log("agent", "passada rápida falhou; escopo reenfileirado", level="error",
                           uid=str(escopo)[:8], tentativa=n, erro=repr(e))
                despertador.reenfileirar(uid, origem)
                reenfileirados += 1
            else:  # não gira para sempre num escopo quebrado; o tick regular segue protegendo
                _FALHAS_PASSADA.pop(escopo, None)
                obslog.log("agent", "passada rápida falhou de novo; pedido descartado até o tick",
                           level="error", uid=str(escopo)[:8], tentativas=n, erro=repr(e))
    if reenfileirados:
        # `reenfileirar` acorda o laço na hora; sem este respiro o escopo ocupado
        # giraria em CPU. Deixa o set pendente rodar, zera e re-arma em 1 s.
        await asyncio.sleep(0)
        evento.clear()
        asyncio.get_running_loop().call_later(_REENFILEIRA_APOS_S, evento.set)
    return reenfileirados


async def _esperar_ou_acordar(conn, evento, quotes_getter, notify_push, snapshot_getter,
                              option_quotes_getter) -> None:
    """D-06: substitui o `sleep(interval)` do fim do tick. Espera até
    `NEXT_RUN_AT["ts"]` ou até o despertador acordar o laço; ao acordar roda a
    passada rápida e volta a esperar o tempo que falta."""
    while True:
        restante = (NEXT_RUN_AT["ts"] or 0) - time.time()
        if restante <= 0:
            return
        try:
            await asyncio.wait_for(evento.wait(), timeout=restante)
        except asyncio.TimeoutError:
            return
        except asyncio.CancelledError:
            # Cancelamento (shutdown/teste) durante a espera: não deixa evento de
            # loop morto registrado. Sem try/finally no corpo do laço de propósito:
            # reindentar o `while True` quebraria guardiões de fonte (qa46, kill-switch).
            despertador.desregistrar()
            raise
        evento.clear()
        try:
            await _passada_rapida(conn, evento, quotes_getter, notify_push,
                                  snapshot_getter, option_quotes_getter)
        except Exception as e:  # noqa: BLE001 — a passada nunca derruba o laço
            print(f"[agent] passada rápida: {e}")


async def _quotes_so_cache(tickers) -> dict:
    """D-08: getter das contas H-01 no tick. SÓ `candle_provider.peek_quote`
    (cache de processo): zero rede, zero orçamento da brapi."""
    from . import candle_provider  # import local: sem ciclo
    out = {}
    for t in tickers or []:
        q = candle_provider.peek_quote(t)
        if isinstance(q, dict):
            out[t] = q
    return out


def list_contas_protecao_h01(conn) -> list:
    """H-01: contas de Modo Operador com stop/alvo armado e SEM serverEnabled.
    Reusa `list_protecao_sem_operador` (inalterada) e filtra por appMode."""
    out = []
    for uid in list_protecao_sem_operador(conn):
        try:
            cfg = store.get(conn, "config", user_id=uid) or {}
            if isinstance(cfg, dict) and cfg.get("appMode") == "operador":
                out.append(uid)
        except Exception as e:  # noqa: BLE001 — conta ruim não trava as demais
            _log_falha_uma_vez_por_dia(uid, "varredura H-01", "ignorada neste tick", e)
    return out


async def _ciclo_contas_h01(conn, notify_push, agora, tick_em=None) -> None:
    """H-01 (D-04/D-08): proteção das contas Operador SEM serverEnabled no tick,
    só com cotação de cache, SEM requisição nova (a assinatura não recebe os
    getters de produção). `on`: run_cycle_for(somente_protecao=True) — sem
    entradas, sem opções, sem A2, sem push de "sem cotação"; `sombra`:
    executor.sombra_somente; `off`: nada. `tick_em` é o id do tick (53-05/53-09)."""
    modo = motor_insumos.modo()
    if modo not in ("on", "sombra"):
        return
    from . import candle_provider, executor  # import local: executor importa agent só em funções
    c = {"contas": 0, "tickers": 0, "sem_cache": 0, "cache_velho": 0, "cache_fresco": 0,
         "executou": 0, "decidiu": 0}
    _agora_ts = time.time()
    for uid in list_contas_protecao_h01(conn):
        _ult = LAST_USER_RUN.get(uid, 0)
        try:
            _ag = store.get(conn, "agent", user_id=uid) or {}
            _cfg = store.get(conn, "config", user_id=uid) or {}
            par = agent_params(_ag, app_mode=_cfg.get("appMode") if isinstance(_cfg, dict) else None)
            if _agora_ts - _ult < par["intervalMin"] * 60 - 1:
                continue  # mesmo gate intervalMin/LAST_USER_RUN do loop de serverEnabled
            LAST_USER_RUN[uid] = _agora_ts
            c["contas"] += 1
            # classificação (W-e): só peek_quote, antes da chamada
            fresco_da_conta = 0
            for p in (store.get(conn, "positions", user_id=uid) or []):
                if not isinstance(p, dict) or not p.get("t"):
                    continue
                if not ((par["rules"]["stop"] and p.get("stop") is not None)
                        or (par["rules"]["alvo"] and p.get("alvo") is not None)):
                    continue
                c["tickers"] += 1
                q = candle_provider.peek_quote(p["t"])
                if not isinstance(q, dict):
                    c["sem_cache"] += 1
                elif frescor.avaliar(q.get("asOf"), agora)["ok"]:
                    c["cache_fresco"] += 1
                    fresco_da_conta += 1
                else:
                    c["cache_velho"] += 1
            if modo == "on":
                r = await run_cycle_for(conn, uid, _quotes_so_cache, origem="agendado",
                                        snapshot_getter=None, option_quotes_getter=None,
                                        somente_protecao=True, tick_em=tick_em)
                c["executou"] += int(r.get("executed") or 0)
                if r.get("semCotacao") or r.get("marcosBarrados"):
                    LAST_USER_RUN[uid] = _ult   # M4/R1: não consome o intervalo
                # nunca `_push_sem_cotacao` aqui (T-53-10-07): só o funil de execução
                await push_eventos_executados(conn, uid, r, notify_push)
            else:
                executor.sombra_somente(conn, uid, agora, tick_em=tick_em)
            if fresco_da_conta:
                c["decidiu"] += 1
        except Exception as e:  # noqa: BLE001 — 1 conta não derruba as demais
            LAST_USER_RUN[uid] = _ult
            print(f"[agent] ciclo H-01 de {str(uid)[:8]}… falhou: {e}")
    if c["contas"] > 0:
        obslog.log("agent", "motor h01 tick", level="info", modo=modo, **c)


def _gravar_ultimo_tick(conn) -> None:
    """D-12: vivacidade GLOBAL do laço (kv user_id=None, nenhum dado por usuário),
    persistida para a R5 medir a lacuna real depois de um restart (R-18). Em `off`
    é delta INERTE: nenhum caminho de off lê a chave. NÃO serve de piso de armação
    (persistido x estado de processo, DECISIONS D-13 item 4 revisado)."""
    try:
        from . import executor_estado  # import local: sem ciclo
        db.kv_set(conn, executor_estado.CHAVE_ULTIMO_TICK,
                  {"ts": time.time(), "em": _agora_brt().isoformat()}, user_id=None)
    except Exception as e:  # noqa: BLE001 — vivacidade nunca derruba o laço
        print(f"[agent] motorUltimoTick: {e}")


async def scheduler_loop(conn, quotes_getter, notify_push=None, interval_s: int = None, once: bool = False,
                         radar_fetch=None, snapshot_getter=None, intraday_fetch=None, option_quotes_getter=None,
                         analytics_conn=None):
    """Laço do servidor: a cada N min (env B3_AGENT_INTERVAL_S), dentro do
    pregão e sem kill-switch, roda o ciclo de cada usuário habilitado.
    `notify_push(user_id, title, body)` (opcional) envia APNs por ação executada.
    FASE 4 (1.3): `radar_fetch` (opcional) habilita a varredura diária do Radar
    — 1x/dia útil no horário configurado, FORA do gate de pregão (8h45 é
    pré-abertura), reusando este mesmo laço (sem segundo scheduler).
    qa/30 (Fase A): o mesmo `radar_fetch` também alimenta a avaliação diária
    das análises pendentes (analysis_outcomes) — outro hook no mesmo laço,
    sem scheduler novo.
    qa/47: `analytics_conn` (opcional, banco SEPARADO — ver analytics.py)
    habilita o rollup+purga diário de eventos de comportamento — hook próprio,
    independente do kill-switch do agente (não é execução de ordem) e do
    gate de pregão (não depende de cotação).
    ADR-017 (Bloco 1): o mesmo laço também avança o ledger de sinais
    resolvidos — hook próprio, gate próprio (`B3_LEDGER_DAILY_HHMM`, default
    09:15), lendo do `candle_cache` sem custo de rede.
    Fase 10: o mesmo laço arma a ponte gatilho→put — hook próprio, gate próprio (`B3_PUT_BRIDGE_HHMM`, default 09:30), lendo o Radar já armazenado, sem custo de rede extra e sem scheduler novo.
    Fase 11: o mesmo laço avança o ciclo de vida das sugestões de put — hook próprio, gate próprio (`B3_PUT_LIFECYCLE_HHMM`, default 09:45), lendo o cache de candles, sem custo de rede e sem scheduler novo.
    quick 261013-u7w: o mesmo laço grava o snapshot de fechamento do patrimônio de cada conta (`snapshot_diario`, janela relativa ao fim do call do dia — verão 17:05-17:15, inverno 18:05-18:15 BRT — de dia de pregão) — hook próprio, fora do kill-switch, usa o `quotes_getter` do laço (um lote por tick)."""
    interval = interval_s or int(os.environ.get("B3_AGENT_INTERVAL_S") or INTERVAL_S_DEFAULT)
    # 260824-kc2: preferência por classe de push. Import local (padrão do
    # arquivo, ex.: `_alertar_kill_switch` e os hooks abaixo) e FORA do
    # `while`: a tabela tag→classe e o `prefs_for` são consultados a cada
    # passada dos dois funis de push deste laço.
    from . import push  # import local: sem ciclo de import
    # Fase 53 (D-06): o Event nasce DENTRO do laço (liga ao loop corrente no 1º
    # wait) e é registrado no despertador; as rotas acordam o laço por ele.
    _WAKE = asyncio.Event()
    despertador.registrar(asyncio.get_running_loop(), _WAKE)
    while True:
        # P2 (liveness): heartbeat PERSISTIDO a CADA tick, FORA do gate de pregão.
        # O corpo do ciclo (e o registro de passada) só roda dentro do pregão, então
        # off-hours não havia sinal nenhum e o deploy zerava o estado em memória —
        # impossível distinguir "vivo, pregão fechado" de "morto". O heartbeat bate
        # sempre, sobrevive ao deploy (kv/SQLite) e é o que o status expõe como lacoVivo.
        try:
            db.kv_set(conn, "agentHeartbeat", {
                "ts": time.time(),
                "pregaoAberto": in_market_hours(),
                "atBRT": datetime.now(BRT).strftime("%d/%m %H:%M"),
            }, user_id=None)
        except Exception as e:  # noqa: BLE001 — heartbeat nunca derruba o laço
            print(f"[agent] heartbeat: {e}")
        # REGRA-03 (2026-12-12): grade da B3 sem vigência cadastrada => aviso 1x/dia.
        try:
            from . import pregao as _pregao
            _pregao.avisar_grade_a_confirmar()
        except Exception as e:  # noqa: BLE001
            print(f"[agent] aviso de grade: {e}")
        # C-37: alerta ATIVO de kill-switch ligado — pendurado AQUI, logo
        # após o heartbeat e ANTES do primeiro portão do kill-switch mais
        # abaixo neste laço (dentro do gate de pregão). Atrás do portão, o
        # alerta seria silenciado exatamente pelo estado que precisa
        # denunciar — é o mesmo erro do heartbeat que mascarou o incidente
        # real (2,5 dias de execução automática parada sem ninguém notar).
        # `try` PRÓPRIO, no padrão dos demais hooks deste laço: nenhuma
        # falha do alerta pode derrubar o ciclo de stop/alvo de todos os
        # usuários.
        try:
            await _alertar_kill_switch(conn)
        except Exception as e:  # noqa: BLE001
            print(f"[kill-switch-alerta] {e}")
        if analytics_conn is not None:
            try:
                from . import analytics as analytics_mod  # import local: sem ciclo de import
                await analytics_mod.maybe_run(analytics_conn)
            except Exception as e:  # noqa: BLE001 — analytics nunca derruba o laço
                print(f"[analytics] hook do scheduler falhou: {e}")
            try:
                from . import automacao  # ADR-012 (Fase 3): import local, sem ciclo de import
                automacao.maybe_refresh_cache(conn, analytics_conn)
            except Exception as e:  # noqa: BLE001 — automação nunca derruba o laço
                print(f"[automacao] hook do scheduler falhou: {e}")
            try:
                _maybe_registrar_metricas_diarias(conn, analytics_conn)
            except Exception as e:  # noqa: BLE001 — métricas nunca derrubam o laço
                print(f"[obs-metricas] hook do scheduler falhou: {e}")
        try:
            # `is_trading_day` (e não `in_market_hours`): estes jobs rodam FORA
            # da janela de horário de propósito — o radar diário é 8h45, na
            # pré-abertura. Mas em sábado, domingo e feriado da B3 não há dado
            # novo para buscar, e antes eles rodavam assim mesmo.
            from . import pregao  # import local: sem ciclo de import
            if radar_fetch is not None and not kill_switch_on() and pregao.is_trading_day():
                from . import radar_daily  # import local: sem ciclo de import
                await radar_daily.maybe_run(conn, radar_fetch, notify_push=notify_push)
                from . import analysis_outcomes  # qa/30 (Fase A): import local, sem ciclo de import
                await analysis_outcomes.maybe_run(conn, radar_fetch, cache_conn=analytics_conn)  # ADR-012 (Fase 1)
                # qa/36 (F10.2): aquece o cache de fundamentos do universo 1x/dia
                # (o TTL de 7 dias garante que só rebusca o vencido). Cache-only
                # no scan → o job é a única via de rede; best-effort.
                from . import fundamentals, scanner  # import local: sem ciclo
                await fundamentals.maybe_warm(conn, scanner.get_universe())
                # ADR-017 (Bloco 1): manutenção diária do ledger de sinais
                # resolvidos — DEPOIS de radar_daily/fundamentals de propósito:
                # o candle_cache já foi preenchido pelo Radar minutos antes, e
                # este hook lê exatamente esse cache via `candle_cache.peek`,
                # sem gastar requisição nova de brapi (ADR-008). `try/except`
                # PRÓPRIO — segundo cinto além do try/except interno de
                # `signal_ledger_job.maybe_run` (que já nunca propaga): nenhuma
                # falha aqui pode chegar ao heartbeat, ao kill-switch ou ao
                # ciclo de stop/alvo dos usuários, mesmo padrão de
                # `_alertar_kill_switch`/`analytics_mod.maybe_run` acima.
                try:
                    from . import signal_ledger_job  # import local: sem ciclo de import
                    await signal_ledger_job.maybe_run(conn)
                except Exception as e:  # noqa: BLE001 — ledger nunca derruba o laço
                    print(f"[ledger-diario] hook do scheduler falhou: {e}")
                # Fase 10 (PUT-01/PUT-02): ponte gatilho→put. DEPOIS do ledger de
                # propósito — o Radar diário já armazenou o resultado EOD que este
                # hook lê (`radar_daily.get_stored`), sem gastar requisição nova.
                # `try/except` PRÓPRIO, segundo cinto além do try/except interno de
                # `put_bridge.maybe_run` (que já nunca propaga): nenhuma falha da
                # ponte pode chegar ao heartbeat, ao kill-switch ou ao ciclo de
                # stop/alvo dos usuários — mesma regra de `signal_ledger_job` acima.
                try:
                    from . import put_bridge  # import local: sem ciclo de import
                    await put_bridge.maybe_run(conn)
                except Exception as e:  # noqa: BLE001 — a ponte nunca derruba o laço
                    print(f"[put-bridge] hook do scheduler falhou: {e}")
            # Fase 11 (PUTLIFE-04): ciclo de vida das sugestões de put — DEPOIS da ponte de propósito (o cache do Radar já está quente) e FORA do gate de pregão/kill-switch, porque é medição interna, nunca execução de ordem.
            # `try/except` PRÓPRIO, segundo cinto além do try/except interno da varredura diária do ciclo de vida (que já nunca propaga) — nenhuma falha daqui chega ao heartbeat, ao kill-switch ou ao ciclo de stop/alvo.
            try:
                from . import put_lifecycle  # import local: sem ciclo de import
                await put_lifecycle.maybe_run(conn)
            except Exception as e:  # noqa: BLE001 — o ciclo de vida nunca derruba o laço
                print(f"[put-lifecycle] hook do scheduler falhou: {e}")
            # quick 261013-u7w (2026-10-13): snapshot de FECHAMENTO do patrimônio de cada conta — janela [fim do call+5, +15) BRT de dia de pregão (verão 17:05–17:15, inverno 18:05–18:15; quick 261212-men), contas pendentes retentadas a cada tick. FORA do gate de kill-switch e de in_market_hours de propósito: mede, nunca executa ordem, e o pregão intraday já fechou (fim do contínuo do dia, 16:55 verão / 17:55 inverno). `try/except` PRÓPRIO: nenhuma falha daqui chega ao heartbeat nem ao ciclo de stop/alvo.
            try:
                from . import snapshot_diario  # import local: sem ciclo de import
                await snapshot_diario.maybe_run(conn, quotes_getter)
            except Exception as e:  # noqa: BLE001 — o snapshot nunca derruba o laço
                print(f"[snapshot-diario] hook do scheduler falhou: {e}")
            # Fase 51 (51-05): card "Seu dia na bolsa" — depois do snapshot de fechamento de propósito (o job espera o ponto da carteira até fim do call+40: 17:40 no verão, 18:40 no inverno). FORA do gate de kill-switch e de in_market_hours: mede e avisa, nunca executa ordem. `try/except` PRÓPRIO: nenhuma falha daqui chega ao heartbeat nem ao ciclo de stop/alvo.
            try:
                from . import dia_na_bolsa  # import local: sem ciclo de import
                await dia_na_bolsa.maybe_run(conn)
            except Exception as e:  # noqa: BLE001 — o card nunca derruba o laço
                print(f"[dia-na-bolsa] hook do scheduler falhou: {e}")
            if not kill_switch_on() and in_market_hours():
                # Fase 53 (D-13 item 4 revisado, leitura (A) confirmada pelo Alex em
                # 2026-12-13; DECISIONS 'Item 4 (revisado, 2026-12-13): piso de armação'):
                # o 1º tick do contínuo, os observados e o espelho do 1º asOf são estado
                # de PROCESSO alimentado SÓ por este laço, em on e sombra (nunca off), ANTES
                # de qualquer ciclo do tick. O id do tick viaja por parâmetro (`tick_em`) a
                # todas as contas, sem janela de tempo (tick lento não perde gap legítimo).
                # `motorUltimoTick` NÃO serve de piso: é persistido (sobrevive ao restart,
                # R-18) e o DECISIONS exige que no restart "o 1º tick é o atual".
                # Falha aqui deixa `_tick_em` None = fora do laço, sem decisão de gap.
                _tick_em = None
                if motor_insumos.modo() in ("on", "sombra"):
                    try:
                        from . import executor_estado  # import local: sem ciclo
                        from .calendario_pregao import CalendarioPregao
                        _tick_em = executor_estado.registrar_tick(_agora_brt(), CalendarioPregao())
                    except Exception as e:  # noqa: BLE001 — tick sem piso, nunca derruba o laço
                        obslog.log("motor", "registrar_tick falhou; tick sem piso", level="error",
                                   erro=repr(e))
                # ADR-001 (item 7): passada INTRADAY, GLOBAL, uma por acordar do
                # laço. Roda ANTES do ciclo por usuário de propósito — assim o
                # Radar intraday do pregão já está fresco quando cada usuário é
                # avaliado. Custo O(1) em usuários (65 requisições, 0,45 s
                # medidos), chave de cache e de armazenamento próprias: o
                # caminho do Radar DIÁRIO não é tocado.
                if intraday_fetch is not None:
                    from . import intraday  # import local: sem ciclo de import
                    if await intraday.maybe_run(conn, intraday_fetch, last_ts=_LAST_INTRADAY["ts"]):
                        _LAST_INTRADAY["ts"] = time.monotonic()
                        # Vigia do gatilho. Ele próprio ignora barra já varrida
                        # (`timing_watch._ULTIMA_BARRA`), então pendurar aqui é
                        # só para casar com dado fresco — não é o que evita
                        # repetir. `try` PRÓPRIO: sem ele, uma falha
                        # aqui (get_stored, httpx, qualquer coisa a montante do
                        # `maybe_run`, que se protege sozinho) cairia no except
                        # do laço e stop/alvo de TODOS os usuários deixariam de
                        # ser avaliados nesta passada. O componente mais novo
                        # não pode derrubar o mais crítico.
                        if notify_push is not None:
                            try:
                                await _avisar_gatilhos(conn)
                            except Exception as e:  # noqa: BLE001
                                print(f"[timing_watch] gancho falhou: {e}")
                # qa/41 (H6): durante o pregão, quem tem proteção armada e o
                # Operador desligado é avisado no Diário (1x/dia). O laço passa
                # por cima dessa gente por contrato — mas em silêncio ela achava
                # que estava protegida.
                # `try` PRÓPRIO: é só aviso; falha aqui não pode abortar pendentes
                # nem stop/alvo (execução) de ninguém.
                try:
                    _avisar_protecao_sem_operador(conn)
                except Exception as e:  # noqa: BLE001
                    print(f"[agent] aviso de proteção sem operador falhou: {e}")
                # Fase 2 (MERC-02, plano 02-03): execução de ordens pendentes —
                # MESMO gate do resto do bloco (kill-switch + pregão aberto).
                # Roda ANTES do ciclo por usuário, logo abaixo, de propósito:
                # uma ordem que acabou de executar já entra como posição
                # avaliável pelo stop/alvo do Operador NESTA MESMA passada,
                # não só na próxima. `try` PRÓPRIO: o comentário da linha 950
                # explica a regra da casa — componente novo não pode derrubar
                # o ciclo mais crítico (T-02-16).
                try:
                    from . import pending_orders  # import local: sem ciclo de import
                    # Varre quem TEM ordem pendente gravada, não quem está no
                    # Operador (a função abaixo do bloco, chamada logo mais):
                    # ordem pendente é um pedido MANUAL do usuário,
                    # independente do Operador estar ligado — senão quem está
                    # em Modo Estudo ficaria com ordem presa pra sempre só por
                    # nunca ter ligado o Operador no servidor.
                    escopos = store.scopes_com_pendentes(conn)
                    if escopos:
                        # Reúne os tickers DISTINTOS de todas as ordens de
                        # todos os escopos e pede UM lote só — orçamento da
                        # brapi é de 15k requisições/mês pro app inteiro
                        # (ADR-008), então a passada tem que ser O(tickers
                        # distintos), nunca O(ordens).
                        tickers = sorted({o["t"] for uid in escopos
                                          for o in pending_orders.listar(conn, user_id=uid)})
                        cotacoes = await quotes_getter(tickers) if tickers else {}

                        def _price_getter(t, _c=cotacoes):
                            # Sem rede — só LÊ do lote já buscado acima.
                            return _c.get(t) or {"price": None}

                        _executadas = 0
                        _canceladas = 0
                        for uid in escopos:
                            try:
                                eventos = await pending_orders.executar_pendentes(conn, uid, _price_getter)
                            except Exception as e:  # noqa: BLE001 — 1 escopo não derruba os outros
                                print(f"[pending-orders] escopo {str(uid)[:8]}…: {e}")
                                continue
                            # 260824-i45 (item 2): leitura do modo CONDICIONAL
                            # — `executar_pendentes` devolve lista vazia na
                            # esmagadora maioria dos ticks, e uma leitura de
                            # `config` por uid por tick sem nenhum push a
                            # emitir seria trabalho jogado fora. Mapeamento de
                            # nomes: `config.appMode` é "operador"|"estudo";
                            # as chaves de `skill_ref` são "operador"|
                            # "educacional".
                            # 260824-kc2: as PREFS entram na MESMA condicional,
                            # pela mesma razão — uma leitura de kv por uid por
                            # tick sem push a emitir é trabalho jogado fora.
                            # Uma leitura só por uid serve todos os eventos.
                            _modo = "educacional"
                            _prefs = None
                            if eventos:
                                _modo = "operador" if (store.get(conn, "config", user_id=uid) or {}).get("appMode") == "operador" else "educacional"
                                _prefs = push.prefs_for(conn, uid)
                            for ev in eventos:
                                _executou = ev.get("kind") == "buy"
                                _cancelou = ev.get("tag") == "pendente-cancelada"
                                if _executou:
                                    _executadas += 1
                                elif _cancelou:
                                    _canceladas += 1
                                # Push best-effort para execução E para
                                # auto-cancelamento (mesmo padrão das linhas
                                # 990-996: falha de push nunca propaga). O
                                # filtro roda só sobre os eventos devolvidos
                                # por `executar_pendentes` — nunca sobre o
                                # `agentLog` inteiro, senão qualquer `warn` do
                                # Operador viraria notificação. O `warn` de
                                # cancelamento entra aqui de propósito: a
                                # ordem some da seção "Pendentes" e o caixa
                                # volta sozinho — sem push (e sem o toast do
                                # plano 02-06) o usuário veria a ordem
                                # evaporar sem motivo (T-02-36).
                                if notify_push is not None and (_executou or _cancelou):
                                    # 260824-kc2: gate por CLASSE, depois da
                                    # contabilização acima (preferência de
                                    # aviso não mexe em métrica de execução) e
                                    # antes do envio. O evento já foi
                                    # persistido por `executar_pendentes`:
                                    # desligar a classe silencia a
                                    # INTERRUPÇÃO, nunca o rastro.
                                    # Fail-open: tag sem classe conhecida
                                    # (`classe_do_evento` devolve None) envia.
                                    _classe = push.classe_do_evento(ev.get("tag"))
                                    if _classe and not (_prefs or {}).get(_classe, True):
                                        continue
                                    # Título derivado do `tag` que o evento já
                                    # carregava, e `t` no payload para o toque
                                    # ter destino (260824-i45, itens 1 e 2).
                                    _tk = str(ev.get("t") or "")
                                    _extra = {"kind": "ordem"}
                                    if _TICKER_PUSH_RE.match(_tk):
                                        _extra["t"] = _tk
                                    # 261209-psh (A5): `_avisar` conta também a
                                    # entrega zero, não só a exceção.
                                    await _avisar(notify_push, uid,
                                                  skill_ref.push_titulo(_modo, ev.get("tag"), _tk),
                                                  skill_ref.push_corpo(_modo, ev.get("tag"), ev, ev["text"]),
                                                  _extra)
                        LAST_PENDING.update(at=datetime.now(BRT).strftime("%d/%m %H:%M"),
                                            escopos=len(escopos), executadas=_executadas,
                                            canceladas=_canceladas, erro=None)
                except Exception as e:  # noqa: BLE001 — bloco novo não derruba o ciclo do Operador
                    LAST_PENDING["erro"] = str(e)[:300]
                    print(f"[pending-orders] bloco: {e}")
                _t0 = time.monotonic()
                _erros = []
                LAST_RUN.update(at=datetime.now(BRT).strftime("%d/%m %H:%M"), usuarios=0, executadas=0, erro=None)
                _agora = time.time()
                # A3 (auditoria 2026-12-09): agregado do tick para UMA linha de
                # log — antes o caminho normal não logava nada e era impossível
                # saber, pelos logs, se o Operador tinha rodado.
                _tick = {"posicoes": 0, "fontes": {}, "semCotacao": 0, "atrasadas": 0}
                for uid in list_server_users(conn):
                    # Gate por usuário: respeita o intervalMin DELE (default 15).
                    # Sem app_mode de propósito: só o campo `intervalMin` é lido
                    # aqui, e ele não muda com o appMode — buscar `config` a
                    # cada usuário a cada tick só para isto seria leitura extra
                    # sem efeito. A trava de verdade (mode="executar" só em
                    # Modo Operador) mora dentro de `run_cycle_for`/
                    # `_run_cycle_inner`, chamado logo abaixo — é lá que a
                    # execução de fato acontece.
                    # Isolamento POR USUÁRIO: `agent_params` levanta ValueError
                    # com campo corrompido (maxOpsDia/intervalMin/trailingPct).
                    # Fora de try, um usuário ruim derrubaria o laço e o ciclo
                    # (stop/alvo/trailing) de TODOS os demais. Config corrompida
                    # é inexecutável de qualquer forma: pula só este usuário.
                    try:
                        _ag = store.get(conn, "agent", user_id=uid) or {}
                        _int_s = agent_params(_ag)["intervalMin"] * 60
                    except Exception as e:  # noqa: BLE001 — 1 usuário não derruba o laço
                        _log_falha_uma_vez_por_dia(uid, "gate de intervalo do ciclo",
                                                   "usuário pulado neste tick", e)
                        continue
                    _ult = LAST_USER_RUN.get(uid, 0)
                    if _agora - _ult < _int_s - 1:
                        continue  # ainda não deu o intervalo deste usuário
                    LAST_USER_RUN[uid] = _agora
                    LAST_RUN["usuarios"] += 1
                    try:
                        r = await run_cycle_for(conn, uid, quotes_getter, origem="agendado", snapshot_getter=snapshot_getter,
                                                option_quotes_getter=option_quotes_getter, tick_em=_tick_em)
                        LAST_RUN["executadas"] += r["executed"]
                        _tick["posicoes"] += int(r.get("posicoes") or 0)
                        for _f, _n in (r.get("fontes") or {}).items():
                            _tick["fontes"][_f] = _tick["fontes"].get(_f, 0) + _n
                        if r.get("semCotacao"):
                            _tick["semCotacao"] += len(r["semCotacao"])
                            # M4: passada sem cotação NÃO consome o intervalo
                            # do usuário — o próximo tick (cadência base)
                            # tenta de novo, em vez de esperar intervalMin.
                            LAST_USER_RUN[uid] = _ult
                            # A2: aviso ativo, 1x/usuário/dia, classe protecao.
                            await _push_sem_cotacao(conn, uid, r, push)
                        if r.get("cotacaoAtrasada"):
                            _tick["atrasadas"] += len(r["cotacaoAtrasada"])
                        if r.get("marcosBarrados"):
                            # R1 (261211-psj): marco tocado e barrado por cotação não-fresca
                            # não consome o intervalo (como "sem cotação"), para o próximo
                            # tick tentar de novo com cotação nova. SEM `_push_sem_cotacao`
                            # (o push é o `naoExecutado` do funil). Posição só "atrasada",
                            # sem marco tocado, consome o intervalo normalmente.
                            LAST_USER_RUN[uid] = _ult
                        # Quick 261209-psh (A6): funil único — o mesmo de /api/cycle,
                        # ciclo imediato e run-now (filtro buy, prefs, `t`, contagem
                        # de entrega). Ver `push_eventos_executados`.
                        await push_eventos_executados(conn, uid, r, notify_push)
                    except Exception as e:  # noqa: BLE001 — 1 usuário não derruba o laço
                        LAST_USER_RUN[uid] = _ult   # M4: ciclo com erro não consome o intervalo
                        _erros.append(f"{uid[:8]}…: {e}")
                        print(f"[agent] ciclo de {uid} falhou: {e}")
                # H-01 (D-04/D-08): contas Operador com marcos e SEM serverEnabled, só
                # proteção, só cotação de cache (zero requisição nova). Off: no-op.
                try:
                    await _ciclo_contas_h01(conn, notify_push, _agora_brt(), _tick_em)
                except Exception as e:  # noqa: BLE001 — H-01 nunca derruba o laço
                    print(f"[agent] contas H-01: {e}")
                _push_run_history({"at": LAST_RUN["at"], "duracaoS": round(time.monotonic() - _t0, 1),
                                   "usuarios": LAST_RUN["usuarios"], "executadas": LAST_RUN["executadas"],
                                   "erros": _erros})
                if _erros:
                    LAST_RUN["erro"] = "; ".join(_erros)[:300]
                obslog.log("agent",
                           f"tick: usuarios={LAST_RUN['usuarios']} posicoes={_tick['posicoes']} "
                           f"fontes={','.join(f'{k}:{v}' for k, v in sorted(_tick['fontes'].items())) or '-'} "
                           f"semCotacao={_tick['semCotacao']} executadas={LAST_RUN['executadas']} "
                           f"erros={len(_erros)} atrasadas={_tick['atrasadas']}",
                           level="warn" if (_tick["semCotacao"] or _tick["atrasadas"] or _erros) else "info")
        except Exception as e:  # noqa: BLE001
            print(f"[agent] laço: {e}")
        _gravar_ultimo_tick(conn)  # D-12: vivacidade global, todos os modos, também com once
        # Fita de 1 minuto em sombra (`B3_FITA_1M`, padrão off = no-op). Por ÚLTIMO e
        # fora do gate de pregão de propósito: não atrasa stop/alvo e ainda avalia as
        # barras do fim do contínuo, que chegam 15 min depois. Só mede; nunca levanta.
        from . import fita_1m  # import local: sem ciclo de import
        await fita_1m.maybe_run(conn, intraday_fetch)
        if once:
            despertador.desregistrar()
            return
        NEXT_RUN_AT["ts"] = time.time() + interval
        await _esperar_ou_acordar(conn, _WAKE, quotes_getter, notify_push, snapshot_getter,
                                  option_quotes_getter)


def _marcador_job(conn, nome: str, memoria: dict) -> tuple:
    """O registro de execução de um job + DE ONDE ele veio — 260911-axj.

    Devolve `(registro, origem)` com origem em "memoria" | "kv" | None. As três
    origens são exatamente os três estados que o painel precisa distinguir:

      • "memoria" — este processo viu o job rodar (caminho rápido, e sempre o
        mais recente: o dict de memória é atualizado SEMPRE, a gravação no kv é
        best-effort e pode ter falhado);
      • "kv"      — o job rodou antes deste processo e o registro sobreviveu ao
        reinício (era justamente o caso que o painel chamava de "nunca rodou");
      • None      — não há registro em lugar nenhum, e só aí "nunca rodou" é
        verdade.

    O registro devolvido tem EXATAMENTE as chaves do dict de memória: um
    marcador gravado por uma versão anterior (ou futura) do código não muda a
    forma do `status_snapshot`, que é contrato com o portal admin. Um `erro`
    que só a memória conhece (job falhou NESTE processo, antes de registrar
    execução) prevalece sobre o persistido — a falha é deste processo.
    """
    mem = dict(memoria or {})
    if any(mem.get(k) for k in ("date", "at")):
        return mem, "memoria"
    persistido = db.ler_job(conn, nome)   # nunca levanta
    if not persistido:
        return mem, None
    registro = {k: persistido.get(k, v) for k, v in mem.items()}
    if mem.get("erro"):
        registro["erro"] = mem["erro"]
    return registro, "kv"


def saude_laco(conn, interval_s: int = None) -> dict:
    """Heartbeat persistido do laço, só kv (sem rede, barato) — extraído de
    `status_snapshot` (quick 261211-psj, 2026-12-11) para o `/api/health` poder
    expor `lacoVivo` sem montar o payload inteiro do painel. `status_snapshot`
    monta `heartbeat` a partir daqui: payload byte-idêntico."""
    intervalo = interval_s or int(os.environ.get("B3_AGENT_INTERVAL_S") or INTERVAL_S_DEFAULT)
    hb = db.kv_get(conn, "agentHeartbeat", None, user_id=None) or {}
    hb_ha_s = int(time.time() - hb["ts"]) if hb.get("ts") else None
    # vivo se bateu dentro de ~2,5 intervalos (tolera 1 tick perdido + folga)
    laco_vivo = hb_ha_s is not None and hb_ha_s < intervalo * 2.5
    return {
        "atBRT": hb.get("atBRT"),
        "haS": hb_ha_s,
        "pregaoAbertoNoTick": hb.get("pregaoAberto"),
        "lacoVivo": laco_vivo,
    }


def status_snapshot(conn, interval_s: int = None) -> dict:
    """BLOCO D3 — estado observável do Operador IA no servidor."""
    prox = None
    if NEXT_RUN_AT["ts"]:
        prox = max(0, int(NEXT_RUN_AT["ts"] - time.time()))
    from . import radar_daily  # import local: sem ciclo de import
    from . import analysis_outcomes  # qa/30 (Fase A): import local, sem ciclo de import
    from . import fundamentals  # qa/46 (Fase 2): aquecimento de cache — hoje sem contador exposto
    from . import intraday  # qa/46 (Fase 2): passada intraday global — hoje sem contador exposto
    from . import pending_orders  # Fase 2 (MERC-02, plano 02-03): import local, sem ciclo de import
    from . import snapshot_diario  # quick 261013-u7w: import local, sem ciclo de import
    # Fase 2 (MERC-02, plano 02-03): fila de ordens pendentes observável no
    # mesmo payload que já mostra `killSwitch`. Lição direta do incidente do
    # kill-switch de v1.0 (ligado sem querer, parou a execução de toda a base
    # por 2,5 dias) — foi mascarado justamente porque o heartbeat batia antes
    # do portão. Com ordens pendentes na jogada, um kill-switch esquecido
    # deixa dinheiro reservado e ordem parada indefinidamente; o contador ao
    # lado do `killSwitch`, no mesmo payload, é o que torna isso visível.
    # Contagem, nunca identidade (sem PII) — mesma regra de
    # `protecaoSemOperador`, logo abaixo.
    _escopos_pendentes = store.scopes_com_pendentes(conn)
    _total_pendentes = sum(len(pending_orders.listar(conn, user_id=uid)) for uid in _escopos_pendentes)
    # P2 (liveness): heartbeat persistido (sobrevive a deploy e bate fora do pregão).
    intervalo = interval_s or int(os.environ.get("B3_AGENT_INTERVAL_S") or INTERVAL_S_DEFAULT)
    # 260911-axj: os quatro marcadores de job passam a ser lidos do kv quando
    # este processo não tem registro próprio (ver `_marcador_job`). Mesma lição
    # do heartbeat logo abaixo: estado de observabilidade que zera no deploy não
    # distingue "não aconteceu" de "não me lembro".
    _mk_radar, _org_radar = _marcador_job(conn, radar_daily.JOB_NOME, radar_daily.LAST_DAILY)
    _mk_aval, _org_aval = _marcador_job(conn, analysis_outcomes.JOB_NOME, analysis_outcomes.LAST_EVAL)
    _mk_fund, _org_fund = _marcador_job(conn, fundamentals.JOB_NOME, fundamentals.LAST_WARM)
    _mk_intra, _org_intra = _marcador_job(conn, intraday.JOB_NOME, intraday.LAST_PASS)
    _mk_snap, _org_snap = _marcador_job(conn, snapshot_diario.JOB_NOME, snapshot_diario.LAST_RUN)  # quick 261013-u7w
    return {
        "killSwitch": kill_switch_on(),
        "pregaoAberto": in_market_hours(),
        "heartbeat": saude_laco(conn, intervalo),
        # MESMA FORMA de antes (as chaves saem do próprio dict de memória);
        # 260911-axj só trocou a FONTE quando este processo não tem registro.
        "radarDiario": _mk_radar,  # FASE 4 (1.3)
        "avaliacaoAnalises": _mk_aval,  # qa/30 (Fase A)
        # qa/46 (Fase 2): 3 contadores que existiam só em memória, sem endpoint —
        # a função que os calcula já rodava; isto só liga o fio até o snapshot.
        "aquecimentoFundamentos": _mk_fund,
        "intraday": _mk_intra,
        # ADITIVA 2026-10-13 (quick 261013-u7w): snapshot de fechamento do patrimônio — nenhuma chave existente mudou.
        "snapshotDiario": _mk_snap,
        # 260911-axj — bloco ADITIVO (nenhuma chave existente mudou de nome ou
        # tipo): o que falta para a tela dizer "aguardando a próxima janela" em
        # vez de "nunca rodou" quando o processo subiu depois da janela do job.
        # O front ainda NÃO lê isto (pendência registrada na entrega): o dado
        # fica pronto no backend, que é o lado que sabe a janela de cada job.
        "jobs": {
            "processoDesdeBRT": datetime.fromtimestamp(PROCESSO_DESDE_TS, BRT).strftime("%d/%m %H:%M"),
            "processoHaS": int(time.time() - PROCESSO_DESDE_TS),
            "origem": {
                "radarDiario": _org_radar,
                "avaliacaoAnalises": _org_aval,
                "aquecimentoFundamentos": _org_fund,
                "intraday": _org_intra,
                "snapshotDiario": _org_snap,  # ADITIVA 2026-10-13 (quick 261013-u7w)
            },
            "janelas": {
                # horário-alvo real (valida o env) + dia útil: antes dele, hoje,
                # ausência de registro não é defeito nenhum.
                "radarDiario": {"hhmm": radar_daily.janela_hhmm(), "diaUtil": True},
                "intraday": {"pregao": True, "gapMinS": intraday.GAP_MIN_S},
                "avaliacaoAnalises": {"porDia": 1},
                "aquecimentoFundamentos": {"porDia": 1},
                # ADITIVA 2026-10-13 (quick 261013-u7w): janela [hhmm, ate) e se o intervalo do laço cabe nela.
                "snapshotDiario": {"hhmm": snapshot_diario.janela()[0], "ate": snapshot_diario.janela()[1], "diaUtil": True,
                                   "intervaloOk": snapshot_diario.intervalo_ok()},
            },
        },
        "pushAutomaticoFalhasHoje": dict(PUSH_FAIL_TODAY),
        "ordensPendentes": {
            "total": _total_pendentes,
            "escopos": len(_escopos_pendentes),
            "ultimoCiclo": dict(LAST_PENDING),
        },
        "intervaloS": interval_s or int(os.environ.get("B3_AGENT_INTERVAL_S") or INTERVAL_S_DEFAULT),
        "usuariosHabilitados": len(list_server_users(conn)),
        # qa/41 (H6): quantos têm stop/alvo armado com o Operador DESLIGADO —
        # o laço os ignora por contrato e eles executam só com o app aberto.
        # > 0 aqui explica "o Operador só funciona quando abro o app" sem que
        # exista bug nenhum no laço. Contagem, nunca identidade (sem PII).
        "protecaoSemOperador": len(list_protecao_sem_operador(conn)),
        "ultimoCiclo": dict(LAST_RUN),
        "proximaPassadaEmS": prox,
        "passadas": list(reversed(RUN_HISTORY)),  # mais recente primeiro
        "agoraBRT": datetime.now(BRT).strftime("%d/%m %H:%M"),
    }
