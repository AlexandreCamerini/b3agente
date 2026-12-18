"""Operacoes de estado sobre o kv store. Funcoes recebem a conexao para
ficarem testaveis (o pytest cria a sua propria conexao em arquivo temporario).
"""
import re
import math
import threading
import uuid
from datetime import datetime, timedelta, timezone

from . import db, defaults, frescor, setups
from .catalog import CATALOG, CATALOG_TICKERS, is_catalog_ticker

SECTIONS = ["config", "skill", "skillOperador", "llmPrompts", "watchlist", "cash", "positions", "history", "agent", "analyses", "profile", "custom", "optionPositions", "pendingOrders"]

# DECISÃO (260909-oyu): produção roda no Railway com o container em UTC;
# `datetime.now()` naive carimbava o histórico 3h à frente e, das 21:00 às
# 23:59 BRT, no dia seguinte. Offset fixo -3h porque o Brasil não tem horário
# de verão desde 2019 (mesma justificativa de `brapi.py:31-33`). BRT local ao
# módulo é o padrão do repo (`agent.py`, `ai_activity`, `brapi_budget`,
# `pregao`) — não há módulo compartilhado de fuso.
BRT = timezone(timedelta(hours=-3))

# Fase 2 (MERC-02..04): trava ÚNICA de PROCESSO sobre o read-modify-write de
# `cash`/`positions`. Nasce aqui (não em pending_orders.py) porque o dono
# desses dois campos é este módulo, e o caminho de ordem IMEDIATA
# (/api/buy, /api/sell em main.py, plano 02-02) precisa adquirir EXATAMENTE
# esta mesma trava — pending_orders.ORDER_LOCK é um ALIAS deste objeto, não
# uma trava distinta. Motivo: `db._ThreadLocalConnection` dá uma conexão
# SQLite por thread do pool do FastAPI, então o SQLite sozinho não serializa
# duas requisições concorrentes lendo e escrevendo o mesmo `cash` — sem esta
# trava, duas escritas concorrentes reservariam/gastariam o mesmo caixa
# (lost update / double-spend, ameaça T-02-02). Vale para UM processo; o
# deploy do Railway é um serviço único (server/railway.json), então basta.
# NÃO criar uma segunda trava de processo para ordens em nenhum outro módulo
# do backend — esta é a ÚNICA.
ORDER_LOCK = threading.RLock()

# WR-01 (12-REVIEW.md): trava dedicada para o read-modify-write de
# `watchlist` (PUT /api/watchlist, POST /api/watchlist/add em main.py).
# Mesma classe de bug que ORDER_LOCK resolve para cash/positions — sem
# trava, dois PUT/ADD concorrentes leem o mesmo `atual`, e o último a
# escrever vence, perdendo a adição do outro. Deliberadamente NÃO é
# ORDER_LOCK: watchlist não é domínio de ordem de compra/venda, e o
# comentário acima proíbe uma segunda trava para ESSE domínio — não
# proíbe travas dedicadas para domínios diferentes.
WATCHLIST_LOCK = threading.RLock()


def _sob_order_lock(fn):
    """IN-02 (53-REVIEW, auditoria 2026-12-18): serializa o read-modify-write
    de `positions`/`optionPositions`/`history`/`cash` com a ORDER_LOCK ÚNICA.
    ORDER_LOCK é RLock: chamador que já a segura (executor, /api/buy) reentra
    sem deadlock. Corpo síncrono, sem `await`/rede dentro — a trava nunca
    atravessa I/O. Sem isto, rota síncrona do thread-pool relia fora da trava e
    regravava o blob depois do COMMIT do executor (lost update)."""
    import functools

    @functools.wraps(fn)
    def _envolvida(*a, **kw):
        with ORDER_LOCK:
            return fn(*a, **kw)
    return _envolvida


# Plano 04-02 (FIX-C02): teto de entradas `status == "rejeitada"` mantidas em
# `history` — a poda em `registrar_rejeicao` descarta só as rejeições MAIS
# ANTIGAS acima deste teto; execuções nunca são descartadas por ele (T-04-02).
CAP_REJEICOES = 100


def _eh_default_antigo(conn, chave: str, texto: str) -> bool:
    """O texto salvo é um default de GERAÇÃO ANTERIOR (nunca editado)? Duas
    fontes de hash conhecido, UNIÃO: `defaults.LEGACY_PROMPT_SHA256` (gerações
    de código, commits antigos) + `prompt_default_history` no banco (ADR-013:
    gerações publicadas por um admin em runtime). Texto que não bate com
    nenhuma das duas é edição de verdade do usuário — fica intocado."""
    import hashlib
    legado = set(defaults.LEGACY_PROMPT_SHA256.get(chave) or set())
    legado |= db.prompt_history_hashes(conn, chave)
    return hashlib.sha256(texto.encode()).hexdigest() in legado


def ensure_defaults(conn, user_id=None) -> None:
    d = defaults.default_state()
    # ADR-013 (Decisão 5a): o default de llmPrompts que semeia conta nova e
    # que a migração abaixo compara é o ATIVO (override do admin, se houver)
    # — nunca o código puro isolado do que o admin publicou.
    d["llmPrompts"] = defaults.default_llm_prompts_ativo(conn)
    for key in SECTIONS:
        # `user_id` faltava nas DUAS chamadas: o laço lia e escrevia sempre no
        # escopo legado, então semear a conta de um usuário novo não gravava
        # nada no escopo dele — funcionava só porque `store.get` cai no default
        # na leitura. Passou a importar quando o web deixou de herdar o escopo
        # anônimo: agora esta é a única semeadura de uma conta nova.
        if db.kv_get(conn, key, None, user_id=user_id) is None:
            db.kv_set(conn, key, d[key], user_id=user_id)
    # backfill de campos novos em estados ja existentes
    ag = db.kv_get(conn, "agent", None, user_id=user_id)
    if isinstance(ag, dict) and "intervalMin" not in ag:
        ag["intervalMin"] = d["agent"]["intervalMin"]
        db.kv_set(conn, "agent", ag, user_id=user_id)
    cfg = db.kv_get(conn, "config", None, user_id=user_id)
    if isinstance(cfg, dict) and "initialBudget" not in cfg:
        # usa o caixa atual como orcamento inicial, senao o padrao
        cur_cash = db.kv_get(conn, "cash", None, user_id=user_id)
        cfg["initialBudget"] = float(cur_cash) if isinstance(cur_cash, (int, float)) else d["config"]["initialBudget"]
        db.kv_set(conn, "config", cfg, user_id=user_id)
    cfg = db.kv_get(conn, "config", None, user_id=user_id)
    if isinstance(cfg, dict) and ("theme" not in cfg or "userName" not in cfg or "notif" not in cfg or "onboarded" not in cfg or "streak" not in cfg or "diasDecisao" not in cfg or "candlePeriod" not in cfg or "appMode" not in cfg or "vozAtiva" not in cfg):
        cfg.setdefault("theme", d["config"]["theme"])
        cfg.setdefault("userName", d["config"]["userName"])
        cfg.setdefault("notif", dict(d["config"]["notif"]))
        cfg.setdefault("onboarded", d["config"]["onboarded"])
        cfg.setdefault("streak", dict(d["config"]["streak"]))
        cfg.setdefault("diasDecisao", [])  # Fase 51: dias de decisao (data BRT)
        cfg.setdefault("candlePeriod", d["config"].get("candlePeriod", "1y"))
        # FASE 7 (F7.1): modo de trabalho + risco (backfill de docs antigos)
        cfg.setdefault("appMode", "estudo")
        cfg.setdefault("operadorTermo", None)
        # FASE 29: backfill de doc antigo — conta legada ganha o flag de
        # opção a descoberto DESLIGADO, nunca ligado (SC-1, sem migração
        # silenciosa para ligado).
        cfg.setdefault("permitirOpcaoADescoberto", False)
        cfg.setdefault("descobertoTermo", None)
        cfg.setdefault("risco", dict(d["config"].get("risco") or {"pctPorTrade": 1.0, "capital": None}))
        # Tela de configuração do Boris (backfill de docs antigos)
        cfg.setdefault("vozAtiva", d["config"]["vozAtiva"])
        cfg.setdefault("vozId", d["config"]["vozId"])
        cfg.setdefault("fabVisivel", d["config"]["fabVisivel"])
        db.kv_set(conn, "config", cfg, user_id=user_id)
    # FASE 2: backfill da coleção de prompts e de chaves novas, preservando
    # prompts já editados pelo usuário.
    lp = db.kv_get(conn, "llmPrompts", None, user_id=user_id)
    if not isinstance(lp, dict):
        lp = {}
    changed = False
    for k, v in d["llmPrompts"].items():
        if not isinstance(lp.get(k), str):
            lp[k] = v
            changed = True
        elif lp[k] != v and _eh_default_antigo(conn, k, lp[k]):
            # Migração (auditoria 2026-08-01): o texto salvo é um DEFAULT de
            # geração anterior — o usuário nunca editou; sobe para o default
            # novo (que compõe do canônico). Texto editado nunca entra aqui.
            lp[k] = v
            changed = True
    if changed:
        db.kv_set(conn, "llmPrompts", lp, user_id=user_id)
    migrar_carteira_demo(conn, user_id=user_id)


# Assinatura EXATA da carteira fabricada que o app trazia de fábrica até
# F10-20260809-05 (defaults.py e catalog.js). Fica aqui, e não em defaults,
# porque é história: o default novo já nasce vazio.
_CARTEIRA_DEMO = [("PETR4", 300, 36.8), ("ITUB4", 200, 31.1), ("VALE3", 100, 63.4)]


def _e_a_carteira_demo(positions, cash, cfg) -> bool:
    """As posições são a carteira de fábrica, e NUNCA foram pagas?

    Os dois lados importam. A assinatura sozinha não basta (alguém poderia ter
    comprado esses papéis nessas quantidades); o caixa INTACTO no orçamento é o
    que prova que ninguém pagou por elas — numa carteira real, comprar debita.
    """
    if not isinstance(positions, list) or len(positions) != len(_CARTEIRA_DEMO):
        return False
    achado = {(p.get("t"), p.get("qty"), p.get("avg")) for p in positions if isinstance(p, dict)}
    if achado != set(_CARTEIRA_DEMO):
        return False
    orcamento = (cfg or {}).get("initialBudget")
    return isinstance(cash, (int, float)) and isinstance(orcamento, (int, float)) \
        and round(float(cash), 2) == round(float(orcamento), 2)


def migrar_carteira_demo(conn, user_id=None) -> bool:
    """Remove a carteira de fábrica de estados JÁ EXISTENTES.

    Corrigir `defaults.py` só resolveu instalações novas: quem já tinha o app
    seguia com R$ 23.600 em ações não pagas, retorno acumulado de +236% na
    abertura e três COMPRAS de junho no histórico que ninguém fez.

    Não é um reset: só apaga o que casa com a assinatura de fábrica E tem o
    caixa intacto. Qualquer operação real (uma compra, uma venda, um ajuste de
    quantidade) quebra a assinatura ou move o caixa, e o estado passa incólume.
    Idempotente — rodar de novo não faz nada.
    """
    positions = db.kv_get(conn, "positions", None, user_id=user_id)
    cash = db.kv_get(conn, "cash", None, user_id=user_id)
    cfg = db.kv_get(conn, "config", None, user_id=user_id)
    if not _e_a_carteira_demo(positions, cash, cfg):
        return False
    db.kv_set(conn, "positions", [], user_id=user_id)
    # O histórico some junto: eram os registros das MESMAS compras fabricadas.
    hist = db.kv_get(conn, "history", None, user_id=user_id) or []
    tickers = {t for t, _q, _a in _CARTEIRA_DEMO}
    sobra = [h for h in hist if not (isinstance(h, dict) and h.get("type") == "COMPRA"
                                     and h.get("t") in tickers)]
    db.kv_set(conn, "history", sobra, user_id=user_id)
    # A série de patrimônio foi medida sobre esse patrimônio inflado.
    db.kv_set(conn, "equitySnapshots", [], user_id=user_id)
    print(f"[migracao] carteira de fábrica removida (user={user_id or 'legado'})")
    return True


def get(conn, key, user_id=None):
    return db.kv_get(conn, key, defaults.default_state().get(key), user_id=user_id)


def put(conn, key, value, user_id=None) -> None:
    db.kv_set(conn, key, value, user_id=user_id)


def now_str() -> str:
    return datetime.now(BRT).strftime("%d/%m/%Y %H:%M")


# ---------- mutadores ----------
DIAS_DECISAO_MAX = 60
_DATA_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def set_config(conn, patch: dict, user_id=None) -> dict:
    cfg = get(conn, "config", user_id=user_id)
    for k in ("provider", "model", "baseUrl"):
        if isinstance(patch.get(k), str):
            cfg[k] = patch[k]
    if patch.get("keySource") in ("env", "manual"):
        cfg["keySource"] = patch["keySource"]
    if isinstance(patch.get("apiKey"), str) and patch["apiKey"]:
        cfg["apiKey"] = patch["apiKey"]
    if patch.get("clearKey") is True:
        cfg["apiKey"] = ""
    # qa/49: parâmetros por-modelo (temperatura / teto de saída). null com a chave
    # presente = limpar → volta ao default do catálogo (llm._params_efetivos).
    if "maxTokens" in patch:
        mt = patch.get("maxTokens")
        if isinstance(mt, (int, float)) and not isinstance(mt, bool):
            cfg["maxTokens"] = max(256, min(200_000, int(mt)))
        elif mt is None:
            cfg.pop("maxTokens", None)
    if "temperature" in patch:
        tp = patch.get("temperature")
        if isinstance(tp, (int, float)) and not isinstance(tp, bool):
            cfg["temperature"] = max(0.0, min(2.0, round(float(tp), 2)))
        elif tp is None:
            cfg.pop("temperature", None)
    if isinstance(patch.get("initialBudget"), (int, float)):
        cfg["initialBudget"] = max(100.0, min(100_000_000.0, round(float(patch["initialBudget"]), 2)))
        # O CAIXA ACOMPANHA — enquanto a simulação não começou. Escolher o
        # orçamento (no onboarding ou na Config) só mexia em `config`, e o
        # "disponível" continuava no valor antigo: a pessoa punha R$ 50.000 e
        # via R$ 10.000 para operar. Com posição ou histórico já existentes o
        # caixa NÃO é mexido — ali ele é resultado das operações, e sobrescrever
        # seria inventar ou destruir dinheiro no meio da simulação.
        if not get(conn, "positions", user_id=user_id) and not get(conn, "history", user_id=user_id):
            db.kv_set(conn, "cash", cfg["initialBudget"], user_id=user_id)
    if patch.get("theme") in ("dark", "light", "system"):
        cfg["theme"] = patch["theme"]
    if isinstance(patch.get("userName"), str):
        cfg["userName"] = patch["userName"].strip()[:40]
    if "onboarded" in patch:
        cfg["onboarded"] = bool(patch["onboarded"])
    if "tourSeen" in patch:  # qa/38 (Help): tour de 1º uso só aparece 1x
        cfg["tourSeen"] = bool(patch["tourSeen"])
    if "borisIntroVisto" in patch:  # F6: apresentação do Boris só aparece 1x
        cfg["borisIntroVisto"] = bool(patch["borisIntroVisto"])
    if patch.get("candlePeriod") in ("1mo", "3mo", "6mo", "1y", "2y"):
        cfg["candlePeriod"] = patch["candlePeriod"]
    if isinstance(patch.get("streak"), dict):
        st = patch["streak"]
        days = st.get("days"); last = st.get("last")
        cfg["streak"] = {"days": int(days) if isinstance(days, (int, float)) else 0, "last": str(last or "")}
    # Fase 51 (D-16, ENG-11): dias de decisao (datas BRT AAAA-MM-DD) por UNIAO,
    # mesmo motivo de `conceitosVistos` — dois aparelhos nao se apagam. Espelho:
    # `deviceStore.putConfig` (persistence.js). `streak` legado fica intocado.
    if isinstance(patch.get("diasDecisao"), list):
        atual = cfg.get("diasDecisao") if isinstance(cfg.get("diasDecisao"), list) else []
        todos = {d for d in atual if isinstance(d, str) and _DATA_ISO_RE.match(d)}
        for d in patch["diasDecisao"]:
            if isinstance(d, str) and _DATA_ISO_RE.match(d):
                todos.add(d)
        cfg["diasDecisao"] = sorted(todos)[-DIAS_DECISAO_MAX:]
    if isinstance(patch.get("notif"), dict):
        base = cfg.get("notif") if isinstance(cfg.get("notif"), dict) else {}
        # 260824-kc2: as três classes de push do SERVIDOR entram na mesma
        # allowlist — chave ausente daqui é descartada em SILÊNCIO pelo
        # PUT /api/config (o modo de falha que já queimou o `agent.*`). A
        # paridade é com `deviceStore.putConfig` (persistence.js), na MESMA
        # ordem: as duas listas são uma coisa só.
        for k in ("enabled", "stop", "alvo", "agente", "variacao", "gatilho",
                  "radar", "execucao", "protecao"):
            if k in patch["notif"]:
                base[k] = bool(patch["notif"][k])
        cfg["notif"] = base
    # Camada de entendimento: UNIÃO, nunca substituição — dois aparelhos do
    # mesmo usuário não podem apagar o que o outro já marcou como visto.
    if isinstance(patch.get("conceitosVistos"), list):
        atual = cfg.get("conceitosVistos") if isinstance(cfg.get("conceitosVistos"), list) else []
        for cid in patch["conceitosVistos"]:
            cid = str(cid or "")[:40]
            if cid and cid not in atual:
                atual.append(cid)
        cfg["conceitosVistos"] = atual[:200]
    # Toque longo: contadores MONOTÔNICOS (max, nunca substituição) — dois
    # aparelhos do mesmo usuário não rebobinam a dica nem a medição um do outro.
    if isinstance(patch.get("gestoUso"), dict):
        base = cfg.get("gestoUso") if isinstance(cfg.get("gestoUso"), dict) else {}
        for k in ("aberturas", "gesto", "botao"):
            v = patch["gestoUso"].get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                base[k] = max(int(base.get(k) or 0), min(int(v), 100_000))
        cfg["gestoUso"] = base
    # FASE 7 (F7.1) — Modo Operador: modo de trabalho, termo aceito e risco.
    # Regra: ativar "operador" EXIGE o termo (aceitoEm+versao) já registrado ou
    # vindo no MESMO patch — nunca liga sem aceite explícito.
    if isinstance(patch.get("operadorTermo"), dict):
        t = patch["operadorTermo"]
        if t.get("aceitoEm") and t.get("versao"):
            cfg["operadorTermo"] = {"aceitoEm": str(t["aceitoEm"])[:40], "versao": str(t["versao"])[:10]}
    if patch.get("appMode") in ("estudo", "operador"):
        if patch["appMode"] == "operador" and not isinstance(cfg.get("operadorTermo"), dict):
            pass  # sem termo aceito, o modo NÃO muda (silencioso e seguro)
        else:
            cfg["appMode"] = patch["appMode"]
            # Fase A, D1 — migração silenciosa: quem SAI do Modo Operador com
            # `agent.mode="executar"` salvo não pode ficar em Modo Estudo com
            # uma ordem automática ainda armada até o próximo set_agent. A
            # trava de LEITURA (agent.agent_params) já cobre o ciclo, mas o
            # dado salvo ficaria inconsistente com o que a UI e o Diário
            # mostram. Só mexe ao SAIR de "operador" — entrar nele não
            # precisa (set_agent já trava a escrita de "executar" fora dele).
            if cfg["appMode"] != "operador":
                ag = get(conn, "agent", user_id=user_id)
                mudou = False
                if ag.get("mode") == "executar":
                    ag["mode"] = "sinalizar"
                    mudou = True
                # Fase B — mesma migração: entrada automática armada não pode
                # sobreviver à saída do Operador (a trava de LEITURA em
                # `_avaliar_entradas` já cobre o ciclo, mas o dado salvo
                # ficaria inconsistente com a UI/Diário até o próximo set_agent).
                desligou_execucao = mudou
                desligou_entrada = False
                if ag.get("entradaAuto"):
                    ag["entradaAuto"] = False
                    mudou = True
                    desligou_entrada = True
                if mudou:
                    # Quick 261014-upj (2026-10-14): a migração deixou de ser
                    # SILENCIOSA. Voltar ao Operador não religa nada (guardião
                    # test_entrar_no_operador_nao_mexe_no_mode_sinalizar), então
                    # o desligamento precisa de rastro: marcador no `agent` (o
                    # que distingue "rebaixado aqui" de "escolheu sinalizar",
                    # lido pelo aviso da tela do Operador via /api/agent/status)
                    # e um `warn` no Diário. Sem push: push_agent_log não
                    # notifica. Só grava quando algo mudou — sair de novo com
                    # nada ligado não duplica o evento.
                    from . import skill_ref
                    ant = ag.get("rebaixadoOperador") if isinstance(ag.get("rebaixadoOperador"), dict) else {}
                    ag["rebaixadoOperador"] = {
                        "em": datetime.now(BRT).isoformat(timespec="seconds"),
                        "execucao": bool(ant.get("execucao")) or desligou_execucao,
                        "entradaAuto": bool(ant.get("entradaAuto")) or desligou_entrada,
                    }
                    db.kv_set(conn, "agent", ag, user_id=user_id)
                    chave = ("diario_ambos" if desligou_execucao and desligou_entrada
                             else "diario_execucao" if desligou_execucao else "diario_entrada")
                    push_agent_log(conn, [{"time": now_str(), "kind": "warn", "tag": "rebaixamento-operador",
                                           "text": skill_ref.rebaixamento_operador_txt("educacional", chave)}],
                                   user_id=user_id)
    # FASE 29: flag de opção a descoberto (sem lastro) — mesma regra de
    # aceite de operadorTermo/appMode acima: ligar EXIGE descobertoTermo
    # (aceitoEm+versao) já registrado ou vindo no MESMO patch.
    if isinstance(patch.get("descobertoTermo"), dict):
        t = patch["descobertoTermo"]
        if t.get("aceitoEm") and t.get("versao"):
            cfg["descobertoTermo"] = {"aceitoEm": str(t["aceitoEm"])[:40], "versao": str(t["versao"])[:10]}
    if "permitirOpcaoADescoberto" in patch:
        if patch["permitirOpcaoADescoberto"] and not isinstance(cfg.get("descobertoTermo"), dict):
            pass  # sem termo aceito, o flag NÃO liga (silencioso e seguro, igual appMode="operador")
        else:
            # Desligar é sempre livre — não exige termo, não dispara migração
            # nenhuma (nada em agent/positions depende deste flag), espelha
            # "voltar ao Estudo é livre" do Modo Operador. `descobertoTermo`
            # NÃO é apagado ao desligar: religar não pede releitura do termo,
            # igual a operadorTermo.
            cfg["permitirOpcaoADescoberto"] = bool(patch["permitirOpcaoADescoberto"])
    # Tela de configuração do Boris: voz, presença do FAB. O aviso espontâneo
    # (5º controle) não tem campo próprio — usa o `notif.gatilho` já tratado
    # acima, então não precisa de handler aqui.
    if "vozAtiva" in patch:
        cfg["vozAtiva"] = bool(patch["vozAtiva"])
    if isinstance(patch.get("vozId"), str):
        cfg["vozId"] = patch["vozId"][:200]
    if "fabVisivel" in patch:
        cfg["fabVisivel"] = bool(patch["fabVisivel"])
    if isinstance(patch.get("risco"), dict):
        base = cfg.get("risco") if isinstance(cfg.get("risco"), dict) else {}
        r = patch["risco"]
        if isinstance(r.get("pctPorTrade"), (int, float)):
            base["pctPorTrade"] = max(0.25, min(5.0, round(float(r["pctPorTrade"]), 2)))
        if r.get("capital") is None:
            base["capital"] = None
        elif isinstance(r.get("capital"), (int, float)):
            base["capital"] = max(100.0, min(100_000_000.0, round(float(r["capital"]), 2)))
        cfg["risco"] = base
    db.kv_set(conn, "config", cfg, user_id=user_id)
    return cfg


def reset_portfolio(conn, user_id=None) -> dict:
    """Recomeca do zero: caixa = orcamento inicial (config.initialBudget),
    sem posicoes nem historico. Mantem watchlist, skill, perfil e config."""
    cfg = get(conn, "config", user_id=user_id)
    budget = cfg.get("initialBudget")
    if not isinstance(budget, (int, float)):
        budget = defaults.default_state()["config"]["initialBudget"]
    db.kv_set(conn, "cash", round(float(budget), 2), user_id=user_id)
    db.kv_set(conn, "positions", [], user_id=user_id)
    db.kv_set(conn, "optionPositions", [], user_id=user_id)
    db.kv_set(conn, "history", [], user_id=user_id)
    ag = get(conn, "agent", user_id=user_id)
    ag["events"] = [{"time": "Inicio", "kind": "info", "text": "Carteira reiniciada com o orcamento simulado de R$ " + ("%.2f" % budget) + "."}]
    db.kv_set(conn, "agent", ag, user_id=user_id)
    db.kv_set(conn, "analyses", {}, user_id=user_id)
    # A SÉRIE DE PATRIMÔNIO TAMBÉM ZERA. Ela sobrevivia ao "Recomeçar do zero":
    # a curva exibida e o drawdown passavam a misturar os pontos da simulação
    # anterior com os da nova, com bases diferentes — número sem significado.
    db.kv_set(conn, "equitySnapshots", [], user_id=user_id)
    return public_state(conn, user_id=user_id)


# FASE 8B (R2): a instrução do agente tem UMA versão por modo — "skill"
# (Estudo, seção original intocada) e "skillOperador" (mesa). `modo` seleciona.
def _skill_section(modo=None) -> str:
    return "skillOperador" if modo == "operador" else "skill"


def set_skill(conn, name=None, text=None, user_id=None, modo=None) -> dict:
    sec = _skill_section(modo)
    sk = get(conn, sec, user_id=user_id)
    if isinstance(name, str):
        sk["name"] = name
    if isinstance(text, str):
        sk["text"] = text
    db.kv_set(conn, sec, sk, user_id=user_id)
    return sk


def restore_skill(conn, user_id=None, modo=None) -> dict:
    sec = _skill_section(modo)
    sk = get(conn, sec, user_id=user_id)
    sk["text"] = defaults.default_skill_text_operador() if modo == "operador" else defaults.default_skill_text()
    db.kv_set(conn, sec, sk, user_id=user_id)
    return sk


def set_llm_prompts(conn, patch: dict, user_id=None) -> dict:
    """FASE 2: salva/atualiza a coleção de prompts. Mescla apenas valores
    string; aceita chaves novas sem mudar a interface."""
    lp = get(conn, "llmPrompts", user_id=user_id)
    if not isinstance(lp, dict):
        lp = {}
    if isinstance(patch, dict):
        for k, v in patch.items():
            if isinstance(v, str):
                lp[str(k)] = v[:8000]
    db.kv_set(conn, "llmPrompts", lp, user_id=user_id)
    return lp


def custom_list(conn, user_id=None) -> list:
    c = get(conn, "custom", user_id=user_id)
    return c if isinstance(c, list) else []


def custom_tickers(conn, user_id=None) -> list:
    return [c["t"] for c in custom_list(conn, user_id=user_id) if isinstance(c, dict) and c.get("t")]


def known_tickers(conn, user_id=None) -> list:
    """Catalogo de 20 blue chips + tickers custom validados no Yahoo."""
    return list(CATALOG_TICKERS) + [t for t in custom_tickers(conn, user_id=user_id) if t not in CATALOG_TICKERS]


def is_known(conn, t: str, user_id=None) -> bool:
    return (t or "").upper() in set(known_tickers(conn, user_id=user_id))


def add_custom(conn, t: str, n: str = "", user_id=None) -> list:
    """Registra um ticker custom (ja validado no Yahoo). Idempotente."""
    t = (t or "").upper().strip()
    cur = custom_list(conn, user_id=user_id)
    if t and t not in CATALOG_TICKERS and not any(c.get("t") == t for c in cur):
        cur.append({"t": t, "n": n or t})
        db.kv_set(conn, "custom", cur, user_id=user_id)
    return cur


def set_profile(conn, patch: dict, user_id=None) -> dict:
    pf = dict(get(conn, "profile", user_id=user_id))
    if patch.get("risco") in ("conservador", "moderado", "agressivo"):
        pf["risco"] = patch["risco"]
    if patch.get("horizonte") in ("intraday", "swing", "posicao"):
        pf["horizonte"] = patch["horizonte"]
    if patch.get("objetivo") in ("preservacao", "renda", "crescimento"):
        pf["objetivo"] = patch["objetivo"]
    if patch.get("experiencia") in ("iniciante", "intermediario", "avancado"):
        pf["experiencia"] = patch["experiencia"]
    if isinstance(patch.get("toleranciaPerdaPct"), (int, float)):
        pf["toleranciaPerdaPct"] = max(0.5, min(20.0, round(float(patch["toleranciaPerdaPct"]), 2)))
    db.kv_set(conn, "profile", pf, user_id=user_id)
    return pf


def normalize_watchlist(conn, tickers: list, user_id=None) -> list:
    """Fonte unica do tamanho FINAL efetivo da watchlist (Fase 12, CAP-01).

    Extraida de set_watchlist: filtra a lista crua contra known_tickers,
    deduplica e reordena (catalogo+custom primeiro, escolhidos fora da
    ordenacao depois) SEM gravar nada. O gate de plano do PUT /api/watchlist
    precisa saber esse tamanho ANTES de escrever — duplicar esta regra no
    main.py criaria uma segunda fonte de verdade (o mesmo tipo de contador
    paralelo que o contrato C-32/C-33 proibe).
    """
    allowed = set(known_tickers(conn, user_id=user_id))
    ordered = known_tickers(conn, user_id=user_id)
    chosen = [t for t in tickers if (t or "").upper() in allowed]
    seen = set()
    valid = []
    # mantem a ordem do catalogo+custom, sem duplicar
    for t in ordered:
        if t in chosen and t not in seen:
            valid.append(t)
            seen.add(t)
    # inclui quaisquer escolhidos fora da ordenacao (defensivo)
    for t in chosen:
        tu = t.upper()
        if tu not in seen:
            valid.append(tu)
            seen.add(tu)
    return valid


def set_watchlist(conn, tickers: list, user_id=None) -> list:
    valid = normalize_watchlist(conn, tickers, user_id=user_id)
    db.kv_set(conn, "watchlist", valid, user_id=user_id)
    return valid


def set_agent(conn, patch: dict, user_id=None) -> dict:
    ag = get(conn, "agent", user_id=user_id)
    # Trava estrutural (Fase A, D1): Modo Estudo nunca executa ordem
    # automática — vale na ESCRITA, não só na leitura (agent.agent_params).
    # Sem isto, um patch {"mode": "executar"} gravaria o valor mesmo fora do
    # Modo Operador; a leitura protegeria o ciclo, mas o dado salvo ficaria
    # inconsistente com o que a UI mostra e com qualquer outro lugar que leia
    # `agent.mode` direto do kv.
    cfg = get(conn, "config", user_id=user_id)
    operador = isinstance(cfg, dict) and cfg.get("appMode") == "operador"
    if isinstance(patch.get("autonomous"), bool):
        # Campo legado (fallback de `mode` em agent_params): mesma trava —
        # "autonomous=True" fora do Operador equivale a "executar" fora dele.
        ag["autonomous"] = patch["autonomous"] and operador
    if isinstance(patch.get("allocPct"), (int, float)):
        ag["allocPct"] = max(1, min(20, round(patch["allocPct"])))
    if isinstance(patch.get("entradaAuto"), bool):
        # Fase B, mesma trava de `mode="executar"` acima: entrada automática
        # também exige Modo Operador — reusa a MESMA leitura de `cfg`/`operador`
        # já calculada nesta função, sem repetir a query.
        ag["entradaAuto"] = patch["entradaAuto"] if operador else False
    if isinstance(patch.get("intervalMin"), (int, float)):
        ag["intervalMin"] = max(1, min(240, round(patch["intervalMin"])))
    # FASE 3.2 — parâmetros do agente server-side (aditivo)
    if isinstance(patch.get("serverEnabled"), bool):
        ag["serverEnabled"] = patch["serverEnabled"]
    if patch.get("mode") in ("executar", "sinalizar"):
        novo_modo = patch["mode"]
        if novo_modo == "executar" and not operador:
            novo_modo = "sinalizar"  # trava: só o Modo Operador pode gravar "executar"
        ag["mode"] = novo_modo
        # Acoplamento mode="executar" ↔ serverEnabled (Fase A): "quero
        # executar" sem "rodar em background" é exatamente o estado ambíguo
        # descrito em agent.py:486-500 (proteção só avaliada com o app
        # aberto) — a hipótese principal do stop batido com a posição
        # mantida. Só liga quando o patch NÃO trouxe serverEnabled junto (não
        # sobrescreve uma escolha explícita do mesmo request) e o valor salvo
        # ainda não é True (idempotente).
        if novo_modo == "executar" and "serverEnabled" not in patch and ag.get("serverEnabled") is not True:
            ag["serverEnabled"] = True
    if isinstance(patch.get("rules"), dict):
        cur = ag.get("rules") if isinstance(ag.get("rules"), dict) else {}
        ag["rules"] = {**cur, **{k: bool(v) for k, v in patch["rules"].items() if k in ("stop", "alvo", "trailing")}}
    if isinstance(patch.get("trailingPct"), (int, float)):
        ag["trailingPct"] = max(1.0, min(20.0, float(patch["trailingPct"])))
    # F2 — trailing dinâmico. Os limites espelham os de `agent.agent_params`:
    # aqui é a fronteira de ENTRADA (nada inválido entra no kv), lá é a rede de
    # segurança de LEITURA (dado antigo ou escrito por outra via não quebra).
    if patch.get("trailingMode") in ("percentual", "atr", "estrutura"):
        ag["trailingMode"] = patch["trailingMode"]
    if isinstance(patch.get("trailingAtrMult"), (int, float)):
        ag["trailingAtrMult"] = max(1.0, min(4.0, float(patch["trailingAtrMult"])))
    if isinstance(patch.get("trailingLookback"), (int, float)):
        ag["trailingLookback"] = max(2, min(20, round(patch["trailingLookback"])))
    # F3 — alvo dinâmico: mesmo padrão de entrada validada do F2.
    if isinstance(patch.get("alvoDinamico"), bool):
        ag["alvoDinamico"] = patch["alvoDinamico"]
    if isinstance(patch.get("maxOpsDia"), (int, float)):
        ag["maxOpsDia"] = max(1, min(20, round(patch["maxOpsDia"])))
    if isinstance(patch.get("maxValorOp"), (int, float)):
        ag["maxValorOp"] = max(0.0, float(patch["maxValorOp"]))
    if isinstance(patch.get("lastSeenAt"), str):
        ag["lastSeenAt"] = patch["lastSeenAt"]
    # Quick 261014-upj: o marcador de rebaixamento (gravado na saída do
    # Operador, ver set_config) sai quando a conta, JÁ em Operador, decide de
    # novo `mode` ou `entradaAuto` — religar ou manter sinalizar é escolha
    # explícita, o aviso cumpriu o papel. Limpa POR CAMPO (`mode` responde por
    # `execucao`, `entradaAuto` por ele mesmo): mexer só na entrada não pode
    # esconder o aviso da execução ainda desligada. Fora do Operador não limpa:
    # a escolha ainda não pôde ser feita.
    reb = ag.get("rebaixadoOperador")
    if operador and isinstance(reb, dict):
        reb = dict(reb)
        if patch.get("mode") in ("executar", "sinalizar"):
            reb["execucao"] = False
        if isinstance(patch.get("entradaAuto"), bool):
            reb["entradaAuto"] = False
        if reb.get("execucao") or reb.get("entradaAuto"):
            ag["rebaixadoOperador"] = reb
        else:
            ag.pop("rebaixadoOperador", None)
    db.kv_set(conn, "agent", ag, user_id=user_id)
    return ag


def _marco_num(v):
    """Review IN-03: stop/alvo vindos do cliente. None/"" -> None (limpar);
    número ou string numérica -> float; qualquer outra coisa (texto, bool,
    NaN/inf) -> ValueError em PT-BR (nunca a mensagem crua do Python)."""
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        raise ValueError("Stop e alvo precisam ser valores positivos.")
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ValueError("Stop e alvo precisam ser valores positivos.") from None
    if f != f or f in (float("inf"), float("-inf")) or f <= 0:
        raise ValueError("Stop e alvo precisam ser valores positivos.")
    return f


def marco_igual(a, b) -> bool:
    """IN-03 (53-REVIEW): marco reenviado "igual ao gravado". Tolerância de meio
    centavo — o store grava preço arredondado a 2 casas (`buy`) e o cliente pode
    reenviar o valor digitado (10.005 vs 10.01); igualdade float estrita tratava
    isso como edição, renovando `<marco>CriadaEm` e o `salvoEm` da marca D-13.
    None só é igual a None."""
    if a is None or b is None:
        return a is None and b is None
    try:
        return abs(float(a) - float(b)) <= 0.005 + 1e-9
    except (TypeError, ValueError):
        return False


def _reancorar_stop_inicial(p: dict) -> None:
    """Review WR-03: reancora o 1R da gestão no stop vigente quando o preço médio
    muda (edição manual do usuário ou soma de lote sem marcos novos do motor).
    `stopInicial` = stop se existir e estiver abaixo do PM; senão remove a âncora
    (sem risco original, a gestão cai no ramo R ≤ 0). Espelho: `reancorarStopInicial`
    em web/src/persistence.js."""
    stop, avg_p = p.get("stop"), p.get("avg")
    if isinstance(stop, (int, float)) and not isinstance(stop, bool) and isinstance(avg_p, (int, float)) and stop < avg_p:
        p["stopInicial"] = stop
    else:
        p.pop("stopInicial", None)


# ---------------------------------------------------------------------------
# Fase 53 (53-04): vigência dos marcos, nonce de posição e marca "não validado".
#
# EXCEÇÃO AO GUARDRAIL DE PARIDADE deviceStore <-> serverStore (CLAUDE.md),
# aprovada pelo Alex em 2026-12-12 (Gate 53-13 item 10 = (a); confirmada em
# 2026-12-13): `posicaoId`, `stopCriadaEm`, `alvoCriadaEm`, `marcoNaoValidado`
# (salvoEm/precoRefSalvar/fonteRef/refEm) e `regra_id`/`execucao_id` no
# histórico são CAMPOS DE MOTOR DO SERVIDOR. O deviceStore não os produz porque
# não executa A1 em conta logada (H-07/D-06) e só os ADOTA
# (persistence.js `_adotarCarteiraDoServidor`); posição criada no aparelho
# deslogado nasce sem eles (id da Ordem cai em 'legado' + 'sem-carimbo', R3).
# Guardião estático: web/tests/test_motor_campos_servidor.mjs.
# ---------------------------------------------------------------------------
def _agora_iso() -> str:
    """Relógio ÚNICO do carimbo (frescor.agora_brt, patchável pelos testes).
    NUNCA `now_str`/`datetime.now`: o replay precisa controlar o instante."""
    return frescor.agora_brt().isoformat()


def novo_posicao_id() -> str:
    """D-07/R-05: nonce de instância da posição (12 hex). Fonte única para
    `buy` e para a posição restaurada por `pending_orders` (quick 261214)."""
    return uuid.uuid4().hex[:12]


def _carimbar_e_marcar(p: dict, marco: str, has_marco: bool, mudou: bool, novo,
                       manual: bool, nao_validado) -> None:
    """D-05 + D-13 sobre UM marco ('stop'|'alvo') da posição `p` (em memória;
    o kv_set é do chamador). Regras:
    - marco removido (None): sai com carimbo e marca (sem marco não há venda
      a proteger);
    - valor MUDOU: regrava `<marco>CriadaEm`; com `nao_validado[marco]` grava
      marca pendente (salvoEm = instante do salvamento, NÃO refEm); sem ele,
      edição MANUAL remove a marca; gravação do agente (manual=False: catraca,
      alvo dinâmico) PRESERVA a marca — revisão 4 W-a;
    - MESMO valor (reenvio do modal manda stop e alvo juntos): nem carimbo nem
      marca mudam e `nao_validado` é ignorado, para o salvoEm original não ser
      renovado (rodada 1 pós-gate; mesma lógica do WR-01)."""
    if not has_marco:
        return
    chave_c = f"{marco}CriadaEm"
    if novo is None:
        p.pop(chave_c, None)
        _marca_pop(p, marco)
        return
    if not mudou:
        return
    p[chave_c] = _agora_iso()
    ref = nao_validado.get(marco) if isinstance(nao_validado, dict) else None
    if isinstance(ref, dict):
        marcas = p.setdefault("marcoNaoValidado", {})
        marcas[marco] = {
            "estado": "pendente",
            "salvoEm": _agora_iso(),
            # D-13: gravado como veio (None continua None, nunca 0.0).
            "precoRefSalvar": ref.get("precoRefSalvar"),
            "fonteRef": ref.get("fonteRef"),
            "refEm": ref.get("refEm"),
        }
    elif manual:
        _marca_pop(p, marco)


_MARCOS_MARCA = ("stop", "alvo")
_AVISADOS_MARCA_MALFORMADA: dict = {}


def primeira_vez_hoje_marca_malformada(pos, marco: str) -> bool:
    """Dedupe do aviso de marca malformada/estado desconhecido: True só na 1a
    vez por (ticker, posicaoId, marco) no dia (BRT). Estado de processo, limpo
    pelo conftest. Total: nunca levanta."""
    try:
        dia = frescor.agora_brt().date().isoformat()
        chave = (str(pos.get("t")), str(pos.get("posicaoId") or ""), str(marco))
        if len(_AVISADOS_MARCA_MALFORMADA) > 2000:
            _AVISADOS_MARCA_MALFORMADA.clear()
        if _AVISADOS_MARCA_MALFORMADA.get(chave) == dia:
            return False
        _AVISADOS_MARCA_MALFORMADA[chave] = dia
        return True
    except Exception:  # noqa: BLE001 - dedupe nunca derruba a leitura
        return True


def _marca_malformada_substituta() -> dict:
    """Marca sintética de um marco cuja entrada em `marcoNaoValidado` está
    malformada. `estado` AUSENTE de propósito: `revalidar_nao_validado` trata
    estado desconhecido como lado_errado (nunca gap_legitimo; só limpa com
    cotação válida do lado certo) e emite o seu aviso 1x/posição/dia. O marco
    fica "não executável até revalidar", nunca vendido e nunca travado."""
    return {"salvoEm": None, "precoRefSalvar": None, "fonteRef": None, "refEm": None}


def marcas_validas(pos) -> dict:
    """Leitura TOLERANTE e única de `pos["marcoNaoValidado"]` -> {marco: marca}
    só com 'stop'/'alvo' (chaves fora disso são ignoradas). Total: nunca levanta,
    não escreve, não loga.

    - ausente/None/{} -> {} (sem marca);
    - campo inteiro que não é dict (list/str/número) -> os DOIS marcos viram a
      marca sintética (não dá para saber qual marco o campo descrevia;
      fail-closed e curável pela revalidação);
    - entrada de um marco que não é dict (str/None/list/...) -> SÓ aquele marco
      vira a marca sintética; o outro marco segue como está;
    - entrada dict é devolvida como veio (estado desconhecido é tratado como
      lado_errado por `executor_estado.revalidar_nao_validado`).

    Não relaxa guarda: marca (sintética ou não) continua bloqueando a venda."""
    if not isinstance(pos, dict):
        return {}
    bruto = pos.get("marcoNaoValidado")
    if bruto is None:
        return {}
    if not isinstance(bruto, dict):
        return {m: _marca_malformada_substituta() for m in _MARCOS_MARCA}
    out: dict = {}
    for m in _MARCOS_MARCA:
        if m in bruto:
            out[m] = bruto[m] if isinstance(bruto[m], dict) else _marca_malformada_substituta()
    return out


def _marca_pop(p: dict, marco: str) -> None:
    marcas = p.get("marcoNaoValidado")
    if isinstance(marcas, dict):
        marcas.pop(marco, None)
        if not marcas:
            p.pop("marcoNaoValidado", None)


@_sob_order_lock
def atualizar_marca_nao_validado(conn, t: str, marco: str, acao: str, user_id=None) -> bool:
    """Revalidação da marca D-13 (consumidores: executor_estado.decidir_escopo
    do 53-05 e a guarda de rollback do 53-09). `acao`: 'limpar' remove a marca
    do marco; 'lado_errado' só muda o estado (salvoEm, precoRefSalvar, fonteRef
    e refEm preservados). 1 kv_set. Devolve False, sem escrita, se a posição ou
    a marca não existe.

    2026-12-13 (item 4 revisado do Gate 53-13): a marca é a ÚNICA coisa que esta
    função escreve; o rearme sem venda retroativa é o piso de armação em
    executor_estado. Não toca carimbo, valor do marco, outro marco nem
    posicaoId; o carimbo só muda pela D-05 (gravação que muda o valor)."""
    if marco not in ("stop", "alvo"):
        raise ValueError("marco inválido: use 'stop' ou 'alvo'.")
    if acao not in ("limpar", "lado_errado"):
        raise ValueError("ação inválida: use 'limpar' ou 'lado_errado'.")
    positions = get(conn, "positions", user_id=user_id)
    p = next((x for x in positions if x["t"] == t), None)
    if p is None:
        return False
    marcas = marcas_validas(p)  # tolerante: marca malformada também pode ser curada
    if marco not in marcas:
        return False
    # normaliza o campo (marcas malformadas viram a sintética) antes de agir
    p["marcoNaoValidado"] = marcas
    if acao == "limpar":
        _marca_pop(p, marco)
    else:
        marcas[marco]["estado"] = "lado_errado"
    db.kv_set(conn, "positions", positions, user_id=user_id)
    return True


@_sob_order_lock
def set_position(conn, t: str, stop=None, alvo=None, has_stop=False, has_alvo=False,
                  alvo_extensoes=None, user_id=None, preco_ref=None, gestao_auto=None,
                  manual=False, stop_inicial=None, nao_validado=None) -> None:
    """...`manual=True` = edição do USUÁRIO (rota PUT): reancora o 1R da gestão
    (review WR-03) — `stopInicial` passa a ser o stop que ele assumiu, se estiver
    abaixo do PM; stop limpo ou ≥ PM remove a âncora (sem risco original, a
    gestão cai no ramo R ≤ 0). Ajuste do AGENTE (gestão/trailing, manual=False)
    NUNCA mexe em `stopInicial`: é a base fixa do 1R. `stop_inicial` grava a
    âncora explicitamente (legado sem ela, primeira avaliação da gestão)."""
    positions = get(conn, "positions", user_id=user_id)
    for p in positions:
        if p["t"] == t:
            novo_stop = p.get("stop")
            novo_alvo = p.get("alvo")
            if has_stop:
                novo_stop = _marco_num(stop)
            if has_alvo:
                novo_alvo = _marco_num(alvo)
            # Fase 50 D-11/D-12: geometria impossível é recusada ANTES de
            # mutar (kv inalterado); parecer (operar:false) continua aviso.
            # preco_ref=None valida só a estrutura (stop<alvo, alvo>PM); a
            # exigência de cotação é da rota/agente/deviceStore.
            if has_stop or has_alvo:
                motivo = setups.validar_marcos(novo_stop, novo_alvo, preco=preco_ref, avg=p.get("avg"))
                if motivo:
                    raise ValueError(motivo)
            mudou_stop = has_stop and not marco_igual(novo_stop, p.get("stop"))
            mudou_alvo = has_alvo and not marco_igual(novo_alvo, p.get("alvo"))
            if has_stop and (mudou_stop or novo_stop is None):
                p["stop"] = novo_stop
                # quick 261023-msp (review WR-01): "Aplicar" do marco já gravado
                # (modal lê o gravado primeiro) não é edição — o 1R fica intacto.
                if manual and mudou_stop:
                    _reancorar_stop_inicial(p)
            if has_alvo and (mudou_alvo or novo_alvo is None):
                p["alvo"] = novo_alvo
            # Fase 53 D-05/D-13/H-03 (2026-12-12): carimbo de vigência e marca
            # "não validado" por marco. Só gravação que MUDA o valor mexe neles.
            _carimbar_e_marcar(p, "stop", has_stop, mudou_stop, novo_stop, manual, nao_validado)
            _carimbar_e_marcar(p, "alvo", has_alvo, mudou_alvo, novo_alvo, manual, nao_validado)
            if stop_inicial is not None:
                p["stopInicial"] = float(stop_inicial)
            if gestao_auto is not None:
                p["gestaoAuto"] = bool(gestao_auto)
            # F3 — alvo dinâmico: contador de quantas vezes JÁ estendeu (o
            # freio de MAX_ALVO_EXTENSOES em agent.py lê daqui). None = não
            # mexe (chamadas antigas, ex. o trailing ajustando só o stop).
            if alvo_extensoes is not None:
                p["alvoExtensoes"] = int(alvo_extensoes)
    db.kv_set(conn, "positions", positions, user_id=user_id)


def scopes_com_history(conn) -> list:
    """ADR-012 (Fase 3): todo user_id (+ escopo legado, `None`) com `history`
    gravado — mesmo padrão de `analysis_outcomes._scopes_com_outcomes`,
    reaproveitado por `automacao.py` pra agregar ordens cross-usuário."""
    rows = conn.execute(
        "SELECT key FROM kv WHERE key LIKE 'u:%:history' OR key = 'history'"
    ).fetchall()
    out = []
    for (key,) in rows:
        if key == "history":
            out.append(None)
        else:
            out.append(key[len("u:"):-len(":history")])
    return out


def scopes_com_pendentes(conn) -> list:
    """Fase 2 (MERC-02..04): todo user_id (+ escopo legado, `None`) com
    `pendingOrders` gravado — mesma estrutura de `scopes_com_history`. É isto
    que o scheduler (plano 02-03) varre para executar ordens pendentes na
    abertura, e NÃO `agent.list_server_users`: uma ordem pendente é do
    usuário mesmo que ele nunca tenha ligado o Modo Operador."""
    rows = conn.execute(
        "SELECT key FROM kv WHERE key LIKE 'u:%:pendingOrders' OR key = 'pendingOrders'"
    ).fetchall()
    out = []
    for (key,) in rows:
        if key == "pendingOrders":
            out.append(None)
        else:
            out.append(key[len("u:"):-len(":pendingOrders")])
    return out


def scopes_com_carteira(conn) -> list:
    """quick 261013-u7w (D1): todo user_id com carteira gravada (`u:{uid}:cash`
    ou `u:{uid}:positions`), ordenado. Molde de `scopes_com_pendentes`, mas o
    escopo anonimo legado (chave sem prefixo `u:`) NUNCA entra — login e
    obrigatorio, o balde anonimo nao e conta. Varre o kv (e nao `list_users`,
    com limit) para nao perder conta alguma."""
    rows = conn.execute(
        "SELECT key FROM kv WHERE key LIKE 'u:%:cash' OR key LIKE 'u:%:positions'"
    ).fetchall()
    out = set()
    for (key,) in rows:
        if key.endswith(":cash"):
            out.add(key[len("u:"):-len(":cash")])
        else:
            out.add(key[len("u:"):-len(":positions")])
    return sorted(u for u in out if u)


def caixa_reservado(conn, user_id=None) -> float:
    """Soma dos `caixaReservado` das ordens pendentes de COMPRA — valor
    DERIVADO, calculado na leitura a partir da lista de `pendingOrders`, não
    é um segundo saldo persistido nem um segundo livro-caixa. É por isso que
    NÃO viola D-05: o que D-05 proibiu foi criar um campo de saldo paralelo a
    `cash` que precisasse ser sincronizado à mão (risco de dois ledgers
    divergirem); aqui `cash` continua sendo a única fonte de verdade do
    dinheiro livre, o débito segue o caminho de sempre (`buy`/`sell`), e
    `caixaReservado` é só a soma dos reservados, exposta porque MERC-03 exige
    mostrar esse valor na tela. Coincidência de nome com o termo citado em
    D-05 é isso: coincidência de nome.

    Implementado AQUI (não em `pending_orders.py`) para `public_state` poder
    chamá-lo sem import circular — `pending_orders` importa `store`, nunca o
    inverso. `pending_orders.caixa_reservado` delega para este (fonte
    ÚNICA da aritmética, sem duplicação)."""
    pendentes = get(conn, "pendingOrders", user_id=user_id) or []
    total = sum((o.get("caixaReservado") or 0) for o in pendentes if isinstance(o, dict) and o.get("tipo") == "COMPRA")
    return round(total, 2)


def valor_opcoes(option_positions, option_quotes=None) -> dict:
    """Valor das pernas de opcao no patrimonio — PURA, sem I/O.

    Espelho de web/src/finance.js portfolioMetrics — quick 261006-bwv,
    2026-10-06; paridade travada por
    server/tests/fixtures/patrimonio_opcoes_paridade.json.

    Regras: perna `side == "vendida"` e passivo (`-qty*preco`; o premio
    recebido ja esta em `cash`); qualquer outro side — inclusive AUSENTE, que
    e a perna de `buy_option` — e ativo (`+qty*preco`). Sem filtro de `lastro`.
    Preco = cotacao viva so se for numero (nao bool), finito e > 0; senao o
    custo de entrada (`avg`, nunca 0 nem valor inventado) e a perna conta em
    `sem_marcacao`. Sem arredondamento interno (e de exibicao)."""
    oq = option_quotes if isinstance(option_quotes, dict) else {}
    valor = 0.0
    pnl = 0.0
    sem_marcacao = 0

    def _num(x):
        # espelho de `Number(x) || 0`: str numerica converte, o resto le 0
        if isinstance(x, bool):
            return 0.0
        try:
            v = float(x)
        except (TypeError, ValueError):
            return 0.0
        return v if math.isfinite(v) else 0.0

    for op in (option_positions if isinstance(option_positions, (list, tuple)) else []):
        if not isinstance(op, dict):
            continue
        qty = _num(op.get("qty"))
        avg = _num(op.get("avg"))
        vivo = oq.get(op.get("id"))
        if isinstance(vivo, (int, float)) and not isinstance(vivo, bool) and math.isfinite(vivo) and vivo > 0:
            preco = float(vivo)
        else:
            preco = avg
            sem_marcacao += 1
        if op.get("side") == "vendida":
            valor -= qty * preco
            pnl += (avg - preco) * qty
        else:
            valor += qty * preco
            pnl += (preco - avg) * qty
    return {"valor": valor, "pnl": pnl, "sem_marcacao": sem_marcacao}


def patrimonio_conta(positions, quotes, cash, reservado=0, option_positions=None, option_quotes=None) -> dict:
    """Patrimonio de UMA conta — PURA, sem I/O, nao muta as entradas.

    Espelho de web/src/finance.js portfolioMetrics — quick 261013-u7w,
    2026-10-13; paridade travada por
    server/tests/fixtures/patrimonio_conta_paridade.json.

    `patr = cash + reservado + posVal + opcoesVal`. Preco da posicao = cotacao
    so se for numero (nao bool), finito e > 0; senao o fallback de `markPrice`
    (`avg` se for numero, senao 0) — identico ao front, para o NUMERO bater.

    DIVERGENCIA DELIBERADA: o fallback por `avg` existe so para a paridade do
    numero. Cada ticker com qty != 0 que caiu no fallback entra em `semCotacao`
    (sem duplicar, ordem de aparicao); quem GRAVA ponto (snapshot_diario)
    recusa a conta se `semCotacao` nao for vazia — o servidor nunca grava
    patrimonio com preco medio silencioso (CLAUDE.md, principio 4). Sem
    arredondamento interno (e de exibicao)."""
    def _num(x):
        if isinstance(x, bool):
            return 0.0
        try:
            v = float(x)
        except (TypeError, ValueError):
            return 0.0
        return v if math.isfinite(v) else 0.0

    def _numero(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool)

    qd = quotes if isinstance(quotes, dict) else {}
    pos_val = 0.0
    sem_cotacao = []
    for p in (positions if isinstance(positions, (list, tuple)) else []):
        if not isinstance(p, dict):
            continue
        qty = _num(p.get("qty"))
        t = p.get("t")
        q = qd.get(t)
        px = q.get("price") if isinstance(q, dict) else None
        if _numero(px) and math.isfinite(px) and px > 0:
            preco = float(px)
        else:
            avg = p.get("avg")
            preco = float(avg) if _numero(avg) and math.isfinite(avg) else 0.0
            if qty != 0 and t not in sem_cotacao:
                sem_cotacao.append(t)
        pos_val += qty * preco
    ops = valor_opcoes(option_positions, option_quotes)
    c = _num(cash)
    r = _num(reservado)
    return {
        "patr": c + r + pos_val + ops["valor"],
        "posVal": pos_val,
        "cash": c,
        "reservado": r,
        "opcoesVal": ops["valor"],
        "opcoesSemMarcacao": ops["sem_marcacao"],
        "semCotacao": sem_cotacao,
    }


def qty_livre(pos: dict) -> int:
    """Fase 14 (Plano 01, D-3 do 14-CONTEXT.md): quantidade de ações da
    posição que pode ser vendida — total menos o que está travado como
    lastro de uma CALL coberta aberta (`qtyTravada`).

    ÚNICA fonte da aritmética de quantidade vendável no BACKEND — proibido
    recalcular a subtração `qty - qtyTravada` em outro módulo (mesma
    disciplina de `caixa_reservado`, mesmo padrão de amarração entre camadas
    de `RR_MIN`/`RR_MIN_TXT` em `skill_ref.py` ↔ `finance.js`, ADR-015). O
    gêmeo desta função no FRONT é `qtyLivre(pos)` em `web/src/finance.js`
    (plano 14-05) — mesmo nome, mesma semântica; `persistence.js`/`App.jsx`
    importam de lá, nenhum dos dois reimplementa a subtração.

    `qtyTravada` ausente (posição do modelo antigo, sem CALL coberta) lê `0`
    via `.get` — sem migração, sem backfill (decisão em aberto no
    14-CONTEXT.md sobre retroatividade; a trava vale só para o modelo
    lastreado novo)."""
    return max(0, int(pos.get("qty") or 0) - int(pos.get("qtyTravada") or 0))


def _sanitize_trade_meta(meta) -> dict:
    """FASE 2 (2.4): contexto de ENTRADA registrado na compra — setup que a
    originou (do STU da F1), gatilho/invalidação e snapshotId. Só campos
    conhecidos, tipos validados; nada disso é recomendação (é telemetria
    didática para o card do Portfólio mostrar o status do gatilho)."""
    if not isinstance(meta, dict):
        return {}
    out = {}
    for k in ("setup", "lado", "veredito", "snapshotId"):
        v = meta.get(k)
        if isinstance(v, str) and v.strip():
            out[k] = v.strip()[:80]
    for k in ("gatilho", "invalidacao", "confluencia"):
        v = meta.get(k)
        if isinstance(v, (int, float)):
            out[k] = round(float(v), 2)
    return out


def buy(conn, t: str, qty: int, price: float, user_id=None, meta=None, origem: str = "manual",
        marcos=None) -> bool:
    """Devolve True quando os marcos do motor foram APLICADOS à posição; False
    quando não vieram ou não entraram (soma de lote em posição com marcos
    próprios válidos) — quick 261026-epr R3. Quem ignora o retorno segue igual."""
    # Normalização manual preservada (guardião F10-20260819): quem dimensiona
    # por risco (agente, sizing_por_risco) já entrega múltiplo de 100, então
    # a Fase 50 não muda esta linha (divergência 3 do 50-PATTERNS).
    qty = max(100, round(qty / 100) * 100)
    # Fase 50 D-08/D-09: marcos vêm SÓ do motor (parâmetro de servidor, nunca
    # de `meta`). Inválidos → ValueError antes de tocar caixa/posições.
    m_stop = m_alvo = None
    if isinstance(marcos, dict):
        m_stop, m_alvo = marcos.get("stop"), marcos.get("alvo")
        motivo = setups.validar_marcos(m_stop, m_alvo, preco=price, avg=price)
        if motivo:
            raise ValueError(motivo)
        if m_stop is None or m_alvo is None:
            m_stop = m_alvo = None
        else:
            m_stop, m_alvo = round(float(m_stop), 2), round(float(m_alvo), 2)
    positions = get(conn, "positions", user_id=user_id)
    cash = get(conn, "cash", user_id=user_id)
    history = get(conn, "history", user_id=user_id)
    m = _sanitize_trade_meta(meta)
    existing = next((p for p in positions if p["t"] == t), None)
    aplicou = False
    if existing:
        total = existing["qty"] + qty
        existing["avg"] = round((existing["avg"] * existing["qty"] + price * qty) / total, 2)
        existing["qty"] = total
        if m:
            existing["setupEntrada"] = m  # última entrada define o contexto
        # Claude's discretion (Fase 50): nunca sobrescrever marco válido do
        # usuário ao somar lote; sem marcos próprios, aplica os do motor.
        if m_stop is not None and not ((existing.get("stop") or existing.get("alvo"))
                                       and not setups.validar_marcos(existing.get("stop"), existing.get("alvo"),
                                                                     preco=price, avg=existing["avg"])):
            # D-05: carimba só o marco cujo valor de fato mudou; a marca
            # "não validado" (D-13) é preservada (W-a).
            if m_stop != existing.get("stop"):
                existing["stopCriadaEm"] = _agora_iso()
            if m_alvo != existing.get("alvo"):
                existing["alvoCriadaEm"] = _agora_iso()
            existing["stop"], existing["alvo"] = m_stop, m_alvo
            existing["stopInicial"] = m_stop
            existing["gestaoAuto"] = True
            existing["marcosOrigem"] = "motor"
            aplicou = True
        else:
            # WR-03(c): o PM mudou e os marcos do motor não entraram — o 1R
            # antigo (stopInicial) ficaria errado; reancora como na edição manual.
            _reancorar_stop_inicial(existing)
    else:
        pos = {"t": t, "qty": qty, "avg": round(price, 2), "stop": m_stop, "alvo": m_alvo,
               "abertaEm": now_str(),
               # D-07/R-05: nonce de instância (id da Ordem não colide entre
               # vender tudo e recomprar o mesmo ticker). Posição antiga sem
               # posicaoId segue válida.
               "posicaoId": novo_posicao_id()}
        if m_stop is not None:
            pos["stopCriadaEm"] = pos["alvoCriadaEm"] = _agora_iso()
            pos["stopInicial"] = m_stop
            pos["gestaoAuto"] = True
            pos["marcosOrigem"] = "motor"
            aplicou = True
        if m:
            pos["setupEntrada"] = m
        positions.append(pos)
    cash = round(cash - qty * price, 2)
    # ADR-012 (Fase 3): `origem` (manual|automatico) — quem disparou a ordem,
    # não confundir com `motivo` de sell_option (POR QUE vendeu). Sempre
    # gravado (nunca condicional como setup/snapshotId) — histórico ANTERIOR
    # a esta mudança fica sem a chave (None no .get), não é reescrito.
    entry = {"date": now_str(), "type": "COMPRA", "t": t, "qty": qty, "price": round(price, 2), "pnl": None,
             "status": "executada", "origem": origem}
    if m.get("setup"):
        entry["setup"] = m["setup"]
    if m.get("snapshotId"):
        entry["snapshotId"] = m["snapshotId"]
    history.insert(0, entry)
    db.kv_set(conn, "positions", positions, user_id=user_id)
    db.kv_set(conn, "cash", cash, user_id=user_id)
    db.kv_set(conn, "history", history, user_id=user_id)
    return aplicou


def venda_nucleo(positions, cash, history, t: str, price: float, qty: int, motivo: str,
                 origem: str, extra=None, data=None):
    """Fase 53 (53-04): aritmética de venda PURA (sem conn, sem kv), a ÚNICA
    fonte de `pnl = round((price - avg) * qty, 2)` (princípio 5). `store.sell`
    e o executor do motor chamam esta função; quem chama grava o kv.

    `qty` já é a quantidade a vender (o recorte por lastro/lote de 100 é do
    chamador). Venda total (qty >= posição) remove a posição; parcial reduz
    qty e preserva `avg`. Trabalha em CÓPIAS rasas: as listas/dicts recebidos
    não são mutados (um rollback do executor não deixa objeto alterado em
    memória). `extra` (ex.: regra_id, execucao_id) entra na entrada do
    histórico só quando fornecido; `data` default `now_str()`.
    Devolve (positions, cash, history, pnl, entrada)."""
    # WR-03 (fail-closed, princípio 4/5): preço ausente/NaN/inf/<=0 nunca vira dinheiro.
    if isinstance(price, bool) or not isinstance(price, (int, float)) \
            or not math.isfinite(price) or price <= 0:
        raise ValueError("Preço de venda inválido: deve ser um número finito maior que zero.")
    pos = next((p for p in positions if p["t"] == t), None)
    if pos is None:
        raise ValueError(f"Não há posição em {t} para vender.")
    if not isinstance(qty, (int, float)) or isinstance(qty, bool) or qty <= 0:
        raise ValueError("Quantidade de venda inválida: deve ser maior que zero.")
    if qty > pos["qty"]:
        raise ValueError(f"Quantidade de venda ({qty}) maior que a posição em {t} ({pos['qty']}).")
    pnl = round((price - pos["avg"]) * qty, 2)
    if qty >= pos["qty"]:
        novas = [p for p in positions if p["t"] != t]
    else:
        novas = [({**p, "qty": p["qty"] - qty} if p["t"] == t else p) for p in positions]  # parcial: avg preservado
    novo_cash = round(cash + qty * price, 2)
    entrada = {"date": data if data is not None else now_str(), "type": "VENDA", "t": t, "qty": qty,
               "price": round(price, 2), "pnl": pnl, "status": "executada", "motivo": motivo,
               "origem": origem}
    if extra:
        entrada.update(extra)
    return novas, novo_cash, [entrada] + list(history), pnl, entrada


def sell(conn, t: str, price: float, user_id=None, qty=None, motivo: str = "manual", origem: str = "manual"):
    """Venda simulada TOTAL (comportamento original, qty=None) ou PARCIAL
    (FASE 2/2.4): qty é normalizado para lotes de 100; parcial mantém o preço
    médio (PnL realizado proporcional); >= posição vira total.

    `motivo` (ADR-015/ADR15-04): POR QUE vendeu — 'manual'|'stop'|'alvo'|
    'vencimento' — mesmo contrato de `sell_option` (ADR-005), agora com
    paridade também do lado de AÇÃO. `origem` (ADR-012, Fase 3): QUEM
    disparou (manual|automatico|sistema), eixo independente de `motivo`. Um
    stop batido pelo Operador automático é motivo='stop', origem='automatico';
    o mesmo stop fechado à mão pelo usuário é motivo='stop', origem='manual'.

    Histórico gravado ANTES desta mudança não tem a chave `motivo` — fica
    `None` via `.get`, não é reescrito (mesmo padrão adotado quando `origem`
    entrou, ADR-012).

    Fase 14 (Plano 01, D-3): a parte da posição travada como lastro de uma
    CALL coberta (`qtyTravada`) NUNCA é vendida por este caminho — a venda
    fica limitada a `qty_livre(pos)`, e livre==0 vira rejeição registrada
    (T-14-01 do threat_model), sem tocar `cash`/`positions`/`history`
    executada. Com trava ativa a posição nunca some por venda total: a
    remoção só acontece quando `sold >= pos["qty"]` (qty TOTAL, não livre) —
    ou seja, nunca enquanto houver `qtyTravada` > 0 remanescente."""
    positions = get(conn, "positions", user_id=user_id)
    pos = next((p for p in positions if p["t"] == t), None)
    if not pos:
        return None
    livre = qty_livre(pos)
    if livre <= 0:
        registrar_rejeicao(
            conn, "VENDA", t, qty, price,
            f"{pos.get('qtyTravada')} ação(ões) de {t} estão travadas como lastro de "
            "uma CALL coberta aberta — recompre a call para liberar.",
            user_id=user_id, origem=origem)
        return None
    cash = get(conn, "cash", user_id=user_id)
    history = get(conn, "history", user_id=user_id)
    sold = livre
    if isinstance(qty, (int, float)) and qty > 0:
        sold = min(livre, max(100, round(qty / 100) * 100))
    positions, cash, history, pnl, _entrada = venda_nucleo(
        positions, cash, history, t, price, sold, motivo, origem)
    db.kv_set(conn, "positions", positions, user_id=user_id)
    db.kv_set(conn, "cash", cash, user_id=user_id)
    db.kv_set(conn, "history", history, user_id=user_id)
    return pnl


@_sob_order_lock
def registrar_rejeicao(conn, tipo: str, t: str, qty, price, motivo: str, user_id=None, origem: str = "manual") -> dict:
    """FIX-C02 (Plano 04-02): grava o rastro de uma tentativa de ordem que NÃO
    executou (caixa insuficiente, dado indisponível, etc.) — precedente exato
    é `ultimoErro`/`ultimaTentativaEm` de `pending_orders.py` (Fase 2): uma
    tentativa que falhou não pode sumir em silêncio, o caso mais educativo
    (estourou risco) precisa ficar revisável no histórico (CLAUDE.md, "Modelo
    de simulação").

    NÃO toca `cash`/`positions`/`pendingOrders`/`caixaReservado` — rejeição
    não move dinheiro nenhum. `price=None` é aceito e preservado como `None`
    (nunca 0.0 — convenção da casa, mesma razão de
    `test_m3_format_pede_null_nunca_zero`, aqui por CLAUDE.md item 4)."""
    if tipo not in ("COMPRA", "VENDA"):
        raise ValueError(f"tipo de ordem invalido: {tipo!r}")
    motivo_norm = str(motivo).strip()[:200]
    entry = {
        "date": now_str(), "type": tipo, "t": t, "qty": qty,
        "price": (round(price, 2) if isinstance(price, (int, float)) else None),
        "pnl": None, "status": "rejeitada", "motivo": motivo_norm, "origem": origem,
    }
    history = get(conn, "history", user_id=user_id)
    history.insert(0, entry)
    # Poda: mantém no máximo CAP_REJEICOES entradas rejeitadas, descartando as
    # mais antigas primeiro. Entradas executadas (ou legadas sem `status`)
    # nunca são tocadas por esta varredura (T-04-02).
    rejeitadas_idx = [i for i, h in enumerate(history) if isinstance(h, dict) and h.get("status") == "rejeitada"]
    if len(rejeitadas_idx) > CAP_REJEICOES:
        # rejeitadas_idx está em ordem de mais recente (índice menor) para
        # mais antiga (índice maior), pois `history` é populado com insert(0).
        descartar = set(rejeitadas_idx[CAP_REJEICOES:])
        history = [h for i, h in enumerate(history) if i not in descartar]
    db.kv_set(conn, "history", history, user_id=user_id)
    return entry


# ---------- optionPositions (ADR-003: coleção própria, nunca mistura com `positions`) ----------
# FASE 29: mensagem única do gate de opção a descoberto — fonte única,
# espelhada byte a byte em web/src/persistence.js pelo plano 29-02 (guardião
# compara os dois arquivos). Nenhuma variante, nenhuma segunda redação.
MOTIVO_DESCOBERTO_DESLIGADO = (
    "Operar opções a descoberto está desligado — ligue o flag em Preferências "
    "→ Operar opções a descoberto. Lastro obrigatório é o padrão desta conta."
)


def buy_option(conn, contract: dict, qty: int, price: float, user_id=None, meta=None, origem: str = "manual") -> None:
    """Compra simulada de UM contrato de opção. `contract` traz id (contractSymbol,
    chave primária e de cotação — ADR-003) / underlying / optionType / strike /
    expiration, vindos do provider. `price` é o PRÊMIO por ação, mesma unidade
    de `avg` — nunca o preço do ativo-objeto."""
    qty = max(100, round(qty / 100) * 100)
    cid = contract.get("id")
    # FASE 29 (SC-1/SC-2): gate de opção a descoberto. Decisões deliberadas:
    # 1. Fail-closed por ausência — `cfg.get(...)` devolve `None` para conta
    #    legada sem backfill; `None` é falsy e o gate BARRA. Ausência da
    #    chave nunca significa "liberado".
    # 2. Sem ORDER_LOCK (ao contrário de abrir_call_coberta): a trava lá
    #    existe porque `qty_livre` é recurso CONSUMÍVEL sob concorrência. Um
    #    flag booleano de config não é consumível — não há lost-update a
    #    fechar, e travar aqui mudaria a concorrência de uma função que nunca
    #    teve trava.
    # 3. `registrar_rejeicao` roda também para user_id=None, espelhando
    #    abrir_call_coberta — o caminho anônimo é legado (CLAUDE.md: login
    #    obrigatório), espelhar o irmão direto vale mais que otimizá-lo.
    cfg = get(conn, "config", user_id=user_id) or {}
    if not cfg.get("permitirOpcaoADescoberto"):
        registrar_rejeicao(conn, "COMPRA", cid, qty, price, MOTIVO_DESCOBERTO_DESLIGADO,
                            user_id=user_id, origem=origem)
        raise ValueError(MOTIVO_DESCOBERTO_DESLIGADO)
    opts = get(conn, "optionPositions", user_id=user_id)
    cash = get(conn, "cash", user_id=user_id)
    history = get(conn, "history", user_id=user_id)
    m = _sanitize_trade_meta(meta)
    existing = next((p for p in opts if p["id"] == cid), None)
    if existing:
        total = existing["qty"] + qty
        existing["avg"] = round((existing["avg"] * existing["qty"] + price * qty) / total, 2)
        existing["qty"] = total
        if m:
            existing["setupEntrada"] = m
    else:
        pos = {
            "id": cid, "underlying": contract.get("underlying"),
            "optionType": contract.get("optionType"), "strike": contract.get("strike"),
            "expiration": contract.get("expiration"),
            "qty": qty, "avg": round(price, 2), "stop": None, "alvo": None,
            "abertaEm": now_str(),
            "ivEntrada": contract.get("ivEntrada"), "deltaEntrada": contract.get("deltaEntrada"),
            "hv21Entrada": contract.get("hv21Entrada"),
        }
        if m:
            pos["setupEntrada"] = m
        opts.append(pos)
    cash = round(cash - qty * price, 2)
    entry = {"date": now_str(), "type": "COMPRA", "t": cid, "underlying": contract.get("underlying"),
             "kind": "opcao", "qty": qty, "price": round(price, 2), "pnl": None, "origem": origem}
    if m.get("setup"):
        entry["setup"] = m["setup"]
    if m.get("snapshotId"):
        entry["snapshotId"] = m["snapshotId"]
    history.insert(0, entry)
    db.kv_set(conn, "optionPositions", opts, user_id=user_id)
    db.kv_set(conn, "cash", cash, user_id=user_id)
    db.kv_set(conn, "history", history, user_id=user_id)


@_sob_order_lock
def set_option_position(conn, contract_id: str, stop=None, alvo=None, has_stop=False, has_alvo=False, user_id=None) -> None:
    # Valida ANTES de mutar (kv inalterado): texto/bool/NaN -> ValueError PT-BR
    # (a rota traduz em 400), nunca a mensagem crua do float().
    novo_stop = _marco_num(stop) if has_stop else None
    novo_alvo = _marco_num(alvo) if has_alvo else None
    opts = get(conn, "optionPositions", user_id=user_id)
    for p in opts:
        if p["id"] == contract_id:
            if has_stop:
                p["stop"] = novo_stop
            if has_alvo:
                p["alvo"] = novo_alvo
    db.kv_set(conn, "optionPositions", opts, user_id=user_id)


@_sob_order_lock
def sell_option(conn, contract_id: str, price: float, user_id=None, qty=None, motivo: str = "manual",
                 origem: str = "manual"):
    # FASE 29 (SC-4): esta função NUNCA recebe o gate de opção a descoberto.
    # Guardrail do CLAUDE.md ("Stop/alvo nunca são vetados") — impedir
    # alguém de SAIR de uma posição a seco que já tem seria pior que não ter
    # gate. Guardião: test_opcao_descoberto_gate.py (comportamento e source
    # assertion sobre a ausência do campo de config do flag neste corpo).
    """Venda simulada TOTAL ou PARCIAL de um contrato. `motivo` (ADR-005):
    'manual' | 'stop' | 'alvo' | 'vencimento' — estruturado desde o início,
    ao contrário do texto descartável que `positions`/history de ação usa
    hoje. Vencimento passa por `close_option_vencida`, nunca chama esta
    função com preço negociado.

    `origem` (ADR-012, Fase 3): manual|automatico — QUEM disparou a venda,
    independente de `motivo` (POR QUE). Um stop batido pelo Operador
    automático é motivo='stop', origem='automatico'; o mesmo stop fechado
    manualmente pelo usuário é motivo='stop', origem='manual'."""
    opts = get(conn, "optionPositions", user_id=user_id)
    pos = next((p for p in opts if p["id"] == contract_id), None)
    if not pos:
        return None
    cash = get(conn, "cash", user_id=user_id)
    history = get(conn, "history", user_id=user_id)
    sold = pos["qty"]
    if isinstance(qty, (int, float)) and qty > 0:
        sold = min(pos["qty"], max(100, round(qty / 100) * 100))
    pnl = round((price - pos["avg"]) * sold, 2)
    if sold >= pos["qty"]:
        opts = [p for p in opts if p["id"] != contract_id]
    else:
        pos["qty"] = pos["qty"] - sold  # parcial: avg preservado
    cash = round(cash + sold * price, 2)
    history.insert(0, {"date": now_str(), "type": "VENDA", "t": contract_id, "underlying": pos.get("underlying"),
                        "kind": "opcao", "qty": sold, "price": round(price, 2), "pnl": pnl, "motivo": motivo,
                        "origem": origem})
    db.kv_set(conn, "optionPositions", opts, user_id=user_id)
    db.kv_set(conn, "cash", cash, user_id=user_id)
    db.kv_set(conn, "history", history, user_id=user_id)
    return pnl


def close_option_vencida(conn, contract_id: str, valor_intrinseco: float, user_id=None):
    """ADR-005: liquidação por expiração. Preço = valor intrínseco na data do
    vencimento — pode ser ZERO (perda total do prêmio), sem que nenhum stop
    tenha sido rompido. Nunca chamada com preço negociado; motivo sempre
    'vencimento'.

    `origem='sistema'` (ADR-012, Fase 3): NÃO é 'automatico' — expiração é
    liquidação mecânica obrigatória, roda IGUAL com o Operador ligado ou
    desligado, não é uma decisão do agente. Misturar com 'automatico' inflaria
    ou distorceria a métrica de eficiência da automação com eventos que o
    Operador não escolheu."""
    return sell_option(conn, contract_id, max(0.0, float(valor_intrinseco)), user_id=user_id,
                       motivo="vencimento", origem="sistema")


# ---------- opções lastreadas (Fase 14, Plano 02) ----------
# Formato aditivo ao shape ADR-003 de `optionPositions`: nenhuma chave antiga
# muda de significado.
#   side: "vendida" (CALL coberta) | "comprada" (PUT de proteção). Chave
#     AUSENTE identifica posição do modelo antigo (long-only, não lastreada,
#     `buy_option`/`sell_option`) — discriminador que mantém esta fase
#     não-retroativa (14-CONTEXT.md, Claude's Discretion: retroatividade
#     deixada em aberto na exploração, decidida aqui como "não" pela ausência
#     da chave).
#   lastro: {"t": <ticker do ativo-objeto>, "qty": <ações travadas/protegidas>}.
#     Presença de `lastro` é o que define "posição desta fase".
#   stop/alvo: sempre None nas lastreadas — ciclo de vida é abrir/fechar/
#     vencer, não stop/alvo (D-1: substitui `setOptionStop`/`setOptionAlvo`,
#     não os conserta).
def abrir_call_coberta(conn, contract: dict, contratos: int, price: float, user_id=None, meta=None,
                        origem: str = "manual") -> None:
    """Venda de CALL coberta — "vender para abrir" (greenfield: `sell_option`
    só sabe "vender para fechar" uma posição comprada; nada no motor antes
    desta função credita prêmio na abertura nem reserva lastro).

    `contract` traz id (contractSymbol, ADR-003)/underlying/optionType/
    strike/expiration/ivEntrada — mesmo shape que `buy_option` recebe do
    provider. `contratos` é o NÚMERO DE CONTRATOS (cada um = 100 ações
    lastro); `price` é o PRÊMIO por ação. Sucesso CREDITA o caixa em
    `qty * price` — inverso de `buy_option`, que debita, porque quem vende a
    call recebe o prêmio na abertura.

    `meta` existe só por paridade de assinatura com `buy_option`/
    `comprar_put_protecao` — o plano 14-02 não lista `setupEntrada` entre os
    campos gravados nesta posição, então o parâmetro não é fiado a
    `_sanitize_trade_meta` aqui (evita funcionalidade fora do escopo pedido).

    Leitura (posição do lastro, `qty_livre`) + validação + escrita inteiras
    dentro de UMA aquisição de `ORDER_LOCK` (T-14-06): checar fora e escrever
    dentro reabriria o lost-update que a trava existe para fechar — duas
    requisições concorrentes não podem ler o mesmo `qty_livre` antes de
    qualquer uma travar. Nenhuma trava nova: reusa `store.ORDER_LOCK`
    existente (mesmo padrão de `pending_orders.py`, não o de `buy`/`sell`
    onde a trava vive na rota — aqui não há rota ainda, plano 14-04)."""
    if contratos < 1:
        raise ValueError("Número de contratos precisa ser pelo menos 1.")
    qty = int(contratos) * 100
    cid = contract.get("id")
    underlying = contract.get("underlying")
    with ORDER_LOCK:
        if contract.get("optionType") != "call":
            registrar_rejeicao(conn, "VENDA", cid, qty, price,
                                "Venda coberta exige um contrato de CALL.",
                                user_id=user_id, origem=origem)
            raise ValueError("Venda coberta exige um contrato de CALL.")
        positions = get(conn, "positions", user_id=user_id)
        pos_acao = next((p for p in positions if p["t"] == underlying), None)
        if not pos_acao:
            registrar_rejeicao(conn, "VENDA", cid, qty, price,
                                f"Sem posição em {underlying} para lastrear a CALL coberta.",
                                user_id=user_id, origem=origem)
            raise ValueError(f"Sem posição em {underlying} para lastrear a CALL coberta.")
        if qty_livre(pos_acao) < qty:
            registrar_rejeicao(
                conn, "VENDA", cid, qty, price,
                f"Lastro insuficiente: {qty_livre(pos_acao)} ação(ões) livres de {underlying}, "
                f"{qty} necessárias para {contratos} contrato(s).",
                user_id=user_id, origem=origem)
            raise ValueError(f"Lastro insuficiente em {underlying} para {contratos} contrato(s).")

        opts = get(conn, "optionPositions", user_id=user_id)
        cash = get(conn, "cash", user_id=user_id)
        history = get(conn, "history", user_id=user_id)
        existing = next((p for p in opts if p["id"] == cid and p.get("side") == "vendida"), None)
        if existing:
            total = existing["qty"] + qty
            existing["avg"] = round((existing["avg"] * existing["qty"] + price * qty) / total, 2)
            existing["qty"] = total
            existing["lastro"]["qty"] = existing["lastro"].get("qty", 0) + qty
        else:
            opts.append({
                "id": cid, "underlying": underlying, "optionType": "call",
                "strike": contract.get("strike"), "expiration": contract.get("expiration"),
                "qty": qty, "avg": round(price, 2), "stop": None, "alvo": None,
                "abertaEm": now_str(), "side": "vendida",
                "lastro": {"t": underlying, "qty": qty},
                "ivEntrada": contract.get("ivEntrada"), "deltaEntrada": contract.get("deltaEntrada"),
                "hv21Entrada": contract.get("hv21Entrada"),
            })
        cash = round(cash + qty * price, 2)
        pos_acao["qtyTravada"] = int(pos_acao.get("qtyTravada") or 0) + qty
        history.insert(0, {"date": now_str(), "type": "VENDA", "kind": "opcao", "acao": "abrir",
                            "t": cid, "underlying": underlying, "qty": qty, "price": round(price, 2),
                            "pnl": None, "origem": origem})
        db.kv_set(conn, "optionPositions", opts, user_id=user_id)
        db.kv_set(conn, "positions", positions, user_id=user_id)
        db.kv_set(conn, "cash", cash, user_id=user_id)
        db.kv_set(conn, "history", history, user_id=user_id)


def fechar_call_coberta(conn, contract_id: str, price: float, user_id=None, contratos=None,
                          motivo: str = "manual", origem: str = "manual"):
    """Recompra ("comprar para fechar") de uma CALL coberta aberta por
    `abrir_call_coberta` — inverso da abertura: DEBITA o caixa em
    `qty * price`. `pnl = (avg - price) * qty` — prêmio recebido menos custo
    de recompra, positivo quando a call perdeu valor; este é o número da
    carteira, nenhum outro módulo recompõe essa conta (CLAUDE.md princípio 5).

    Localiza a posição por `id` com `side == "vendida"`; sem ela (ou é uma
    posição comprada/long-only), devolve `None` — mesma convenção de
    `sell_option` (fechar algo que não existe é no-op do chamador, a rota
    valida antes, não uma tentativa recusada registrável).

    `qty` fechada = `contratos * 100` quando informado, limitada à quantidade
    aberta; sem `contratos`, fecha tudo. Destrava: decrementa `qtyTravada` da
    posição de ação de `pos["lastro"]["t"]` em `qty`, com piso em 0.
    Fechamento total remove a posição de opção; parcial mantém `avg` e reduz
    `qty` e `lastro["qty"]` na mesma medida (D-3: trava nunca fica negativa
    nem sobrevive ao fechamento total, T-14-08).

    Leitura+validação+escrita dentro de UMA aquisição de `ORDER_LOCK`, mesma
    razão de `abrir_call_coberta` (T-14-06)."""
    with ORDER_LOCK:
        opts = get(conn, "optionPositions", user_id=user_id)
        pos = next((p for p in opts if p["id"] == contract_id and p.get("side") == "vendida"), None)
        if not pos:
            return None
        qty = pos["qty"]
        if isinstance(contratos, (int, float)) and contratos > 0:
            qty = min(pos["qty"], int(contratos) * 100)
        cash = get(conn, "cash", user_id=user_id)
        history = get(conn, "history", user_id=user_id)
        pnl = round((pos["avg"] - price) * qty, 2)
        cash = round(cash - qty * price, 2)
        lastro_t = (pos.get("lastro") or {}).get("t")
        positions = get(conn, "positions", user_id=user_id)
        pos_acao = next((p for p in positions if p["t"] == lastro_t), None)
        if pos_acao:
            pos_acao["qtyTravada"] = max(0, int(pos_acao.get("qtyTravada") or 0) - qty)
        if qty >= pos["qty"]:
            opts = [p for p in opts if p["id"] != contract_id]
        else:
            pos["qty"] = pos["qty"] - qty  # parcial: avg preservado
            pos["lastro"]["qty"] = pos["lastro"].get("qty", 0) - qty
        history.insert(0, {"date": now_str(), "type": "COMPRA", "kind": "opcao", "acao": "fechar",
                            "t": contract_id, "underlying": pos.get("underlying"), "qty": qty,
                            "price": round(price, 2), "pnl": pnl, "motivo": motivo, "origem": origem})
        db.kv_set(conn, "optionPositions", opts, user_id=user_id)
        db.kv_set(conn, "positions", positions, user_id=user_id)
        db.kv_set(conn, "cash", cash, user_id=user_id)
        db.kv_set(conn, "history", history, user_id=user_id)
        return pnl


def comprar_put_protecao(conn, contract: dict, contratos: int, price: float, user_id=None, meta=None,
                           origem: str = "manual") -> None:
    """Compra de PUT de proteção vinculada a uma posição real do ativo-lastro
    (D-3 do 14-CONTEXT.md fala só da CALL coberta — a put protege o
    downside, NÃO compromete o lote para venda; ao contrário de
    `abrir_call_coberta`, esta função nunca escreve `qtyTravada`).

    Se o usuário vender as ações depois de comprar a put, a put fica "sem
    lastro" — esse estado é DERIVADO na leitura (nunca um campo persistido
    paralelo a `qty_livre`), tratado no plano 14-03, não aqui.

    Fechar uma PUT de proteção antes do vencimento REUSA `sell_option` já
    existente (é uma posição comprada, aritmética idêntica) — nenhuma
    função nova de fechamento é criada para isso.

    Recusa (ValueError + `registrar_rejeicao` tipo "COMPRA", sem tocar
    caixa/posições) quando: `optionType != "put"`; `contratos < 1`; sem
    posição no `underlying`; `qty_livre(pos) < contratos * 100`; ou
    `qty * price > cash` (caixa insuficiente). Sucesso DEBITA `qty * price` e
    grava a posição com `side="comprada"` e `lastro={"t","qty"}`.

    `meta`: mesma decisão de `abrir_call_coberta` — parâmetro existe por
    paridade de assinatura com `buy_option`, não fiado a `setupEntrada`
    (fora do escopo de campos que o plano 14-02 lista para esta posição).

    Leitura+validação+escrita dentro de UMA aquisição de `ORDER_LOCK`, mesma
    razão de `abrir_call_coberta` (T-14-06)."""
    if contratos < 1:
        raise ValueError("Número de contratos precisa ser pelo menos 1.")
    qty = int(contratos) * 100
    cid = contract.get("id")
    underlying = contract.get("underlying")
    with ORDER_LOCK:
        if contract.get("optionType") != "put":
            registrar_rejeicao(conn, "COMPRA", cid, qty, price,
                                "Put de proteção exige um contrato de PUT.",
                                user_id=user_id, origem=origem)
            raise ValueError("Put de proteção exige um contrato de PUT.")
        positions = get(conn, "positions", user_id=user_id)
        pos_acao = next((p for p in positions if p["t"] == underlying), None)
        if not pos_acao:
            registrar_rejeicao(conn, "COMPRA", cid, qty, price,
                                f"Sem posição em {underlying} para proteger com a PUT.",
                                user_id=user_id, origem=origem)
            raise ValueError(f"Sem posição em {underlying} para proteger com a PUT.")
        if qty_livre(pos_acao) < qty:
            registrar_rejeicao(
                conn, "COMPRA", cid, qty, price,
                f"Lastro insuficiente: {qty_livre(pos_acao)} ação(ões) livres de {underlying}, "
                f"{qty} necessárias para proteger {contratos} contrato(s).",
                user_id=user_id, origem=origem)
            raise ValueError(f"Lastro insuficiente em {underlying} para proteger {contratos} contrato(s).")
        cash = get(conn, "cash", user_id=user_id)
        if qty * price > cash:
            registrar_rejeicao(
                conn, "COMPRA", cid, qty, price,
                f"Caixa insuficiente para {contratos} contrato(s) de {cid} a R$ {price} — "
                f"disponível: R$ {cash}.",
                user_id=user_id, origem=origem)
            raise ValueError("Caixa insuficiente para a PUT de proteção.")

        opts = get(conn, "optionPositions", user_id=user_id)
        history = get(conn, "history", user_id=user_id)
        existing = next((p for p in opts if p["id"] == cid and p.get("side") == "comprada"), None)
        if existing:
            total = existing["qty"] + qty
            existing["avg"] = round((existing["avg"] * existing["qty"] + price * qty) / total, 2)
            existing["qty"] = total
            existing["lastro"]["qty"] = existing["lastro"].get("qty", 0) + qty
        else:
            opts.append({
                "id": cid, "underlying": underlying, "optionType": "put",
                "strike": contract.get("strike"), "expiration": contract.get("expiration"),
                "qty": qty, "avg": round(price, 2), "stop": None, "alvo": None,
                "abertaEm": now_str(), "side": "comprada",
                "lastro": {"t": underlying, "qty": qty},
                "ivEntrada": contract.get("ivEntrada"), "deltaEntrada": contract.get("deltaEntrada"),
                "hv21Entrada": contract.get("hv21Entrada"),
            })
        cash = round(cash - qty * price, 2)
        history.insert(0, {"date": now_str(), "type": "COMPRA", "kind": "opcao", "acao": "abrir",
                            "t": cid, "underlying": underlying, "qty": qty, "price": round(price, 2),
                            "pnl": None, "origem": origem})
        db.kv_set(conn, "optionPositions", opts, user_id=user_id)
        db.kv_set(conn, "cash", cash, user_id=user_id)
        db.kv_set(conn, "history", history, user_id=user_id)


def abrir_collar(conn, contract_call: dict, contract_put: dict, contratos: int, premio_call: float,
                  premio_put: float, user_id=None, origem: str = "manual") -> None:
    """Execução da trava protetora (collar, Fase 17/Plano 01, FLOW-03) — as
    DUAS pernas (CALL vendida + PUT comprada) abrem juntas ou nenhuma abre. A
    Fase 16 deixou a proposta pronta (`opcoes_lastreadas._propor_collar`) mas
    bloqueou de propósito o caminho de execução (`main.py`, comentário "O
    collar continua sem caminho de EXECUÇÃO até a Fase 17") — esta função
    fecha essa lacuna.

    PROIBIDO compor `abrir_call_coberta`/`comprar_put_protecao` aqui: as duas
    fazem leitura+validação+escrita dentro da PRÓPRIA aquisição de
    `ORDER_LOCK` — como a trava é `RLock`, encadeá-las em sequência não
    deadlockaria, mas a PRIMEIRA já teria persistido caixa/posição/
    qtyTravada antes de a validação da SEGUNDA perna rodar. Se a segunda
    perna for então recusada (lastro que a primeira perna acabou de
    consumir, caixa que a primeira perna acabou de debitar), o usuário fica
    com METADE da trava protetora — exposto a um risco DIFERENTE do
    apresentado na tela. O invariante "tudo-ou-nada" do CLAUDE.md (`store.buy`/
    `store.sell` executam 100% da ordem ou rejeitam inteira — não implementar
    fill parcial) vale aqui a nível de ESTRUTURA (2 pernas), não só de ordem
    única — por isso esta função reimplementa a validação e a escrita das
    duas pernas dentro de UMA única aquisição de `ORDER_LOCK`.

    `contract_call`/`contract_put`: mesmo shape de `contract` em
    `abrir_call_coberta`/`comprar_put_protecao` (id/underlying/optionType/
    strike/expiration/ivEntrada/deltaEntrada/hv21Entrada). `premio_call`/
    `premio_put` são os PRÊMIOS por ação de cada perna (mesma unidade de
    `price` nas funções single-leg). O MESMO lote-lastro
    (`qty_livre(pos) >= contratos*100`) serve as DUAS pernas — a call trava
    `qtyTravada`, a put registra o mesmo lote como lastro sem travar de novo
    (mesma aritmética de `comprar_put_protecao`).

    Mensagens de `ValueError`/`registrar_rejeicao` abaixo usam o termo
    técnico "collar" (não "trava protetora") de propósito: o guardrail CVM
    de `test_opcoes_collar_vocab.py` proíbe QUALQUER string literal de
    CÓDIGO fora de `skill_ref.py` que contenha a frase-âncora da manchete
    ("trava protetora"/"abate o custo") — a manchete do collar vem SÓ do
    motor determinístico via `skill_ref.opcoes_lastreadas_txt`. Estas são
    mensagens de VALIDAÇÃO técnica (erro 400/rejeição), não a manchete
    exibida ao usuário na proposta; "collar" é o mesmo termo já usado como
    `tipo` interno (`opcoes_lastreadas._propor_collar`, ADR-025)."""
    if contratos < 1:
        raise ValueError("Número de contratos precisa ser pelo menos 1.")
    for premio in (premio_call, premio_put):
        if isinstance(premio, bool) or not isinstance(premio, (int, float)) or premio <= 0:
            raise ValueError("Prêmio inválido para o collar.")
    qty = int(contratos) * 100
    cid_call = contract_call.get("id")
    cid_put = contract_put.get("id")
    underlying_call = contract_call.get("underlying")
    underlying_put = contract_put.get("underlying")

    with ORDER_LOCK:
        if contract_call.get("optionType") != "call":
            registrar_rejeicao(conn, "VENDA", cid_call, qty, premio_call,
                                "O collar exige um contrato de CALL na perna vendida.",
                                user_id=user_id, origem=origem)
            raise ValueError("O collar exige um contrato de CALL na perna vendida.")
        if contract_put.get("optionType") != "put":
            registrar_rejeicao(conn, "COMPRA", cid_put, qty, premio_put,
                                "O collar exige um contrato de PUT na perna comprada.",
                                user_id=user_id, origem=origem)
            raise ValueError("O collar exige um contrato de PUT na perna comprada.")
        if underlying_call != underlying_put:
            raise ValueError("As duas pernas do collar precisam ser do mesmo ativo-objeto.")
        if cid_call == cid_put:
            raise ValueError("As duas pernas do collar precisam ser contratos diferentes.")

        underlying = underlying_call
        positions = get(conn, "positions", user_id=user_id)
        pos_acao = next((p for p in positions if p["t"] == underlying), None)
        if not pos_acao:
            registrar_rejeicao(conn, "COMPRA", cid_put, qty, premio_put,
                                f"Sem posição em {underlying} para lastrear o collar.",
                                user_id=user_id, origem=origem)
            raise ValueError(f"Sem posição em {underlying} para lastrear o collar.")
        livre = qty_livre(pos_acao)
        if livre < qty:
            registrar_rejeicao(
                conn, "COMPRA", cid_put, qty, premio_put,
                f"Lastro insuficiente: {livre} ação(ões) livres de {underlying}, "
                f"{qty} necessárias para {contratos} contrato(s) do collar.",
                user_id=user_id, origem=origem)
            raise ValueError(f"Lastro insuficiente em {underlying} para {contratos} contrato(s) do collar.")

        cash = get(conn, "cash", user_id=user_id)
        custo_liquido_total = round(qty * (premio_put - premio_call), 2)
        if custo_liquido_total > cash:
            registrar_rejeicao(
                conn, "COMPRA", cid_put, qty, premio_put,
                f"Caixa insuficiente para o collar: custo líquido R$ {custo_liquido_total} — "
                f"disponível: R$ {cash}.",
                user_id=user_id, origem=origem)
            raise ValueError("Caixa insuficiente para o collar.")

        opts = get(conn, "optionPositions", user_id=user_id)
        history = get(conn, "history", user_id=user_id)

        existing_call = next((p for p in opts if p["id"] == cid_call and p.get("side") == "vendida"), None)
        if existing_call:
            total = existing_call["qty"] + qty
            existing_call["avg"] = round((existing_call["avg"] * existing_call["qty"] + premio_call * qty) / total, 2)
            existing_call["qty"] = total
            existing_call["lastro"]["qty"] = existing_call["lastro"].get("qty", 0) + qty
        else:
            opts.append({
                "id": cid_call, "underlying": underlying, "optionType": "call",
                "strike": contract_call.get("strike"), "expiration": contract_call.get("expiration"),
                "qty": qty, "avg": round(premio_call, 2), "stop": None, "alvo": None,
                "abertaEm": now_str(), "side": "vendida",
                "lastro": {"t": underlying, "qty": qty},
                "ivEntrada": contract_call.get("ivEntrada"), "deltaEntrada": contract_call.get("deltaEntrada"),
                "hv21Entrada": contract_call.get("hv21Entrada"),
            })

        existing_put = next((p for p in opts if p["id"] == cid_put and p.get("side") == "comprada"), None)
        if existing_put:
            total = existing_put["qty"] + qty
            existing_put["avg"] = round((existing_put["avg"] * existing_put["qty"] + premio_put * qty) / total, 2)
            existing_put["qty"] = total
            existing_put["lastro"]["qty"] = existing_put["lastro"].get("qty", 0) + qty
        else:
            opts.append({
                "id": cid_put, "underlying": underlying, "optionType": "put",
                "strike": contract_put.get("strike"), "expiration": contract_put.get("expiration"),
                "qty": qty, "avg": round(premio_put, 2), "stop": None, "alvo": None,
                "abertaEm": now_str(), "side": "comprada",
                "lastro": {"t": underlying, "qty": qty},
                "ivEntrada": contract_put.get("ivEntrada"), "deltaEntrada": contract_put.get("deltaEntrada"),
                "hv21Entrada": contract_put.get("hv21Entrada"),
            })

        cash = round(cash + qty * premio_call - qty * premio_put, 2)
        pos_acao["qtyTravada"] = int(pos_acao.get("qtyTravada") or 0) + qty
        history.insert(0, {"date": now_str(), "type": "VENDA", "kind": "opcao", "acao": "abrir",
                            "t": cid_call, "underlying": underlying, "qty": qty, "price": round(premio_call, 2),
                            "pnl": None, "origem": origem})
        history.insert(0, {"date": now_str(), "type": "COMPRA", "kind": "opcao", "acao": "abrir",
                            "t": cid_put, "underlying": underlying, "qty": qty, "price": round(premio_put, 2),
                            "pnl": None, "origem": origem})

        db.kv_set(conn, "optionPositions", opts, user_id=user_id)
        db.kv_set(conn, "positions", positions, user_id=user_id)
        db.kv_set(conn, "cash", cash, user_id=user_id)
        db.kv_set(conn, "history", history, user_id=user_id)


def liquidar_lastreada_vencida(conn, contract_id: str, spot: float, user_id=None):
    """Vencimento de uma posição LASTREADA (Fase 14, Plano 04) — a regra
    ÚNICA para o que acontece quando a CALL coberta chega ao vencimento sem
    ter sido fechada à mão (D-2 de `.planning/notes/opcoes-mecanica-
    lastreada-decisoes.md`: o produto assume que ela é sempre recomprada
    antes; isto é o que cobre a exceção). NENHUM caminho do sistema simula
    exercício/atribuição — a posição de AÇÕES nunca é tocada aqui, só o
    caixa e a trava de `qtyTravada`.

    Despacho por `pos["side"]`:
      - "vendida" (CALL coberta vendida por `abrir_call_coberta`): RECOMPRA
        sintética ao valor intrínseco. `intrinseco = max(0.0, spot - strike)`
        — a MESMA aritmética de `agent.intrinseco_opcao` para call.
        `store.py` não pode importar `agent.py` (a dependência já corre no
        sentido inverso — `agent` importa `store` — importar de volta criaria
        ciclo), então a fórmula é copiada aqui verbatim em vez de referenciada;
        qualquer mudança em uma exige a mesma mudança na outra, e os testes
        dos dois lados (`test_agent_options.py` + `test_opcoes_lastreadas_
        vencimento.py`) travam se divergirem. Debita `qty*intrinseco` do
        caixa, realiza `pnl=round((avg-intrinseco)*qty, 2)` — MESMO caminho
        de código nos dois desfechos, sem ramo especial: fora do dinheiro
        `intrinseco` é `0.0`, débito zero, `pnl == avg*qty` (prêmio integral
        fica com quem vendeu). Destrava `qtyTravada` da posição de ações do
        lastro (piso 0) e remove a posição de opção; a posição de AÇÕES em
        si nunca é escrita — nenhuma venda pelo strike, nenhuma entrega.
      - "comprada" (PUT de proteção vencida, aberta por
        `comprar_put_protecao`): despacha para `close_option_vencida` já
        existente — credita o intrínseco (`max(0.0, strike-spot)`, MESMA
        aritmética de `agent.intrinseco_opcao` para put), que pode ser zero
        (perda total do prêmio — o resultado comum, não uma exceção). Nada a
        destravar: a put nunca travou lastro nenhum (D-3 só se aplica à
        call).

    Posição SEM `lastro` (modelo antigo, `buy_option`/`sell_option`) não é
    aceita aqui — levanta `ValueError`; o caminho legado continua sendo
    `close_option_vencida` chamado diretamente pelo agente para essas
    posições (`_avaliar_opcoes`, ramo sem `lastro`).

    Histórico grava `motivo="vencimento"` e `origem="sistema"` no ramo
    "vendida" — MESMA regra que já vale para `close_option_vencida` acima
    (ADR-012, Fase 3): expiração é liquidação mecânica obrigatória, roda
    IGUAL com o Operador ligado ou desligado, não é uma decisão do agente.

    Leitura+validação+escrita dentro de UMA aquisição de `ORDER_LOCK`, mesmo
    padrão de `abrir_call_coberta`/`fechar_call_coberta` (T-14-06); `RLock`
    é reentrante, então o despacho para `close_option_vencida` (que chama
    `sell_option`, sem trava própria) não deadlockeia."""
    with ORDER_LOCK:
        opts = get(conn, "optionPositions", user_id=user_id)
        pos = next((p for p in opts if p["id"] == contract_id), None)
        if not pos or not isinstance(pos.get("lastro"), dict):
            raise ValueError(f"Posição {contract_id} não é uma operação lastreada (sem `lastro`).")

        strike = pos.get("strike") or 0.0
        if pos.get("side") == "comprada":
            # PUT de proteção: aritmética idêntica ao caminho legado — nada a
            # destravar, a put nunca prendeu ações.
            intrinseco = max(0.0, float(strike) - float(spot))
            return close_option_vencida(conn, contract_id, intrinseco, user_id=user_id)

        # side == "vendida": CALL coberta.
        intrinseco = max(0.0, float(spot) - float(strike))
        qty = pos["qty"]
        pnl = round((pos["avg"] - intrinseco) * qty, 2)
        cash = get(conn, "cash", user_id=user_id)
        cash = round(cash - qty * intrinseco, 2)
        history = get(conn, "history", user_id=user_id)
        lastro_t = (pos.get("lastro") or {}).get("t")
        positions = get(conn, "positions", user_id=user_id)
        pos_acao = next((p for p in positions if p["t"] == lastro_t), None)
        if pos_acao:
            pos_acao["qtyTravada"] = max(0, int(pos_acao.get("qtyTravada") or 0) - qty)
        opts = [p for p in opts if p["id"] != contract_id]
        history.insert(0, {"date": now_str(), "type": "COMPRA", "kind": "opcao", "acao": "fechar",
                            "t": contract_id, "underlying": pos.get("underlying"), "qty": qty,
                            "price": round(intrinseco, 2), "pnl": pnl, "motivo": "vencimento",
                            "origem": "sistema"})
        db.kv_set(conn, "optionPositions", opts, user_id=user_id)
        db.kv_set(conn, "positions", positions, user_id=user_id)
        db.kv_set(conn, "cash", cash, user_id=user_id)
        db.kv_set(conn, "history", history, user_id=user_id)
        return pnl


def push_events(conn, events: list, cap: int = 50, user_id=None) -> dict:
    ag = get(conn, "agent", user_id=user_id)
    ag["events"] = (events + ag.get("events", []))[:cap]
    db.kv_set(conn, "agent", ag, user_id=user_id)
    return ag


def set_analysis(conn, t: str, payload: dict, cap: int = 40, user_id=None) -> dict:
    analyses = get(conn, "analyses", user_id=user_id)
    if not isinstance(analyses, dict):
        analyses = {}
    analyses[t] = payload
    # limita o numero de analises guardadas (mantem as mais recentes por data)
    if len(analyses) > cap:
        items = sorted(analyses.items(), key=lambda kv: kv[1].get("at", ""), reverse=True)[:cap]
        analyses = dict(items)
    db.kv_set(conn, "analyses", analyses, user_id=user_id)
    return analyses



def _snap_num(v) -> float:
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return 0.0


_TOL_BASE = 0.01


def _base_conhecida(s) -> bool:
    b = s.get("base")
    return isinstance(b, (int, float)) and not isinstance(b, bool) and math.isfinite(b) and b > 0


def resolver_base_serie(snaps) -> dict:
    """Base do retorno acumulado, resolvida na LEITURA pela própria série.

    Puro (sem I/O, não muta a entrada). Gêmeo de `resolverBaseSerie`
    (web/src/finance.js) — paridade travada por
    tests/fixtures/retorno_acumulado_casos.json (pytest + .mjs).

    2026-10-06 (quick 261006-dvf): `initialBudget` NUNCA entra aqui. Retorna
    {origem, base, inicio, desde, serie}; `inicio` indexa `serie` (já filtrada
    e ordenada). origem: carimbada | primeiro_registro | sem_serie | inconsistente.
    """
    def _num(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

    serie = [s for s in (snaps or []) if isinstance(s, dict) and _num(s.get("patrimonio"))
             and isinstance(s.get("data"), str)]
    serie.sort(key=lambda s: s["data"])
    vazio = {"origem": "sem_serie", "base": None, "inicio": None, "desde": None, "serie": serie}
    if not serie:
        return vazio
    vigente = None
    inicio = None
    if _base_conhecida(serie[0]):
        vigente, inicio = serie[0]["base"], 0
    for i in range(1, len(serie)):
        si = serie[i]
        if not _base_conhecida(si):
            continue  # cliente antigo: herda a vigente
        ancora = abs(si["base"] - si["patrimonio"]) <= _TOL_BASE
        if vigente is None:
            # Carimbo isolado sobre série sem base = o caso do bug (initialBudget
            # legado); só vale como âncora o ponto sem operação (base == patrimônio).
            if ancora:
                vigente, inicio = si["base"], i
        elif si["base"] != vigente:
            if ancora:  # aporte/retirada: reinicia a janela
                vigente, inicio = si["base"], i
            else:
                return {**vazio, "origem": "inconsistente"}
    if vigente is not None:
        return {"origem": "carimbada", "base": vigente, "inicio": inicio,
                "desde": serie[inicio]["data"], "serie": serie}
    if serie[0]["patrimonio"] > 0:
        return {"origem": "primeiro_registro", "base": serie[0]["patrimonio"], "inicio": 0,
                "desde": serie[0]["data"], "serie": serie}
    return vazio


def _sem_operacao(conn, user_id=None) -> bool:
    """Sem posições, opções, ordens pendentes nem histórico: patrimônio == caixa
    == capital aportado."""
    for k in ("positions", "optionPositions", "pendingOrders", "history"):
        if get(conn, k, user_id=user_id):
            return False
    return True


def upsert_snapshot(conn, snap: dict, user_id=None, *, origem="app", fonte=None, hora=None) -> list:
    """Grava UM snapshot de patrimonio por dia (chave = `data`, formato YYYY-MM-DD).
    Reabrir no mesmo dia SOBRESCREVE o registro do dia, sem duplicar.

    2026-10-13 (quick 261013-u7w, D3/D4): o registro ganha `origem`
    ("fechamento" = gravado pelo servidor no pregao | "app"), `fonte` (fonte
    efetiva das cotacoes, ou None) e `hora` (HH:MM BRT da GRAVACAO). So os
    kwargs definem esses campos: o corpo `snap` NUNCA os define (o cliente nao
    forja fechamento; a rota POST /api/snapshot chama sem kwargs = "app").
    Regra D4: ponto "app" NAO sobrescreve ponto "fechamento" da mesma `data`
    (o app grava valor intraday ao abrir) — devolve a lista atual sem gravar;
    o inverso vale. Registro legado sem `origem` conta como "app". Espelho:
    `upsertSnapshot` em web/src/persistence.js; casos em
    fixtures/snapshot_convivencia_casos.json."""
    data = str((snap or {}).get("data") or "").strip()
    cur = get(conn, "equitySnapshots", user_id=user_id) or []
    if not data:
        return cur
    origem = "fechamento" if origem == "fechamento" else "app"
    if origem == "app" and any(
            isinstance(s, dict) and s.get("data") == data and s.get("origem") == "fechamento" for s in cur):
        return cur
    # BASE DA SÉRIE: o capital com que ESTA simulação começou, carimbado no
    # snapshot. Histórico: o "retorno acumulado" era medido contra
    # `config.initialBudget` — campo editável a qualquer momento, sem que caixa
    # ou posições mudem; digitar 380 num patrimônio de 37.908 produzia +9876%
    # (reporte de 09/08/2026, +9990%).
    # 2026-10-06 (quick 261006-dvf): +10.193 % — carimbar `initialBudget` sobre
    # série sem base dividia ~1.029.000 por 10.000. Agora a base só se carimba
    # quando provada: sem operação = caixa do kv (nunca o patrimônio do corpo,
    # nunca initialBudget); com operação herda do registro mais recente com
    # data <= nova; sem registro com base = None (desconhecida, nunca 0.0).
    if _sem_operacao(conn, user_id=user_id):
        base = _snap_num(get(conn, "cash", user_id=user_id))
    else:
        base = None
        ant = [s for s in cur if isinstance(s, dict) and isinstance(s.get("data"), str)
               and s["data"] <= data]
        if ant:
            ant.sort(key=lambda s: s["data"])
            b = ant[-1].get("base")
            if isinstance(b, (int, float)) and not isinstance(b, bool) and b > 0:
                base = b
    rec = {
        "data": data,
        "patrimonio": _snap_num((snap or {}).get("patrimonio")),
        "caixa": _snap_num((snap or {}).get("caixa")),
        "posicoesValor": _snap_num((snap or {}).get("posicoesValor")),
        "base": base,
        "origem": origem,
        "fonte": fonte if isinstance(fonte, str) and fonte else None,
        "hora": hora if isinstance(hora, str) and hora else datetime.now(timezone(timedelta(hours=-3))).strftime("%H:%M"),
    }
    snaps = [s for s in cur if isinstance(s, dict) and s.get("data") != data]
    snaps.append(rec)
    snaps.sort(key=lambda s: s.get("data") or "")
    snaps = snaps[-400:]  # cap defensivo (~1 ano)
    db.kv_set(conn, "equitySnapshots", snaps, user_id=user_id)
    return snaps


def public_state(conn, user_id=None) -> dict:
    """Estado para o cliente: nunca expoe a apiKey; indica se ha chave salva."""
    cfg = dict(get(conn, "config", user_id=user_id))
    api_key = cfg.pop("apiKey", "")
    cfg["keyStored"] = bool(api_key)
    catalog = list(CATALOG) + [c for c in custom_list(conn, user_id=user_id) if isinstance(c, dict) and c.get("t") not in CATALOG_TICKERS]
    return {
        "catalog": catalog,
        "config": cfg,
        "skill": get(conn, "skill", user_id=user_id),
        "skillOperador": get(conn, "skillOperador", user_id=user_id),  # FASE 8B (R2)
        "llmPrompts": get(conn, "llmPrompts", user_id=user_id),
        "watchlist": get(conn, "watchlist", user_id=user_id),
        "cash": get(conn, "cash", user_id=user_id),
        "positions": get(conn, "positions", user_id=user_id),
        "optionPositions": get(conn, "optionPositions", user_id=user_id),  # ADR-003
        "pendingOrders": get(conn, "pendingOrders", user_id=user_id),      # Fase 2 (MERC-02..04)
        "caixaReservado": caixa_reservado(conn, user_id=user_id),         # Fase 2: DERIVADO, ver caixa_reservado()
        "history": get(conn, "history", user_id=user_id),
        "agent": get(conn, "agent", user_id=user_id),
        "analyses": get(conn, "analyses", user_id=user_id),
        "profile": get(conn, "profile", user_id=user_id),
        "equitySnapshots": get(conn, "equitySnapshots", user_id=user_id) or [],
        "custom": custom_list(conn, user_id=user_id),
        "analysisLog": db.kv_get(conn, "analysisLog", {}, user_id=user_id) or {},   # FASE 2 (2.5)
        "agentLog": db.kv_get(conn, "agentLog", [], user_id=user_id) or [],         # FASE 3 (3.3a)
    }


# ----------------------- FASE 2: multiusuário (aditivo) ----------------------
# Seções persistidas por usuário (mesmas do KV legado + equitySnapshots).
USER_SECTIONS = SECTIONS + ["equitySnapshots", "analysisLog", "agentLog", "pushTokens"]


def export_sections(conn, user_id=None) -> dict:
    """Lê TODAS as seções de um escopo (cru, INCLUINDO config.apiKey). Usado para
    montar a semente do first-login (web: escopo legado -> escopo do usuário)."""
    return {k: get(conn, k, user_id=user_id) for k in USER_SECTIONS}


def seed_user_from(conn, user_id: str, seed: dict, only_if_empty: bool = True) -> bool:
    """Decisão B: no primeiro login com conta VAZIA, adota o dado local como
    semente. Retorna True se semeou. `seed` é um dict de seções (pode conter
    config.apiKey — BYOK preservado). Por padrão só semeia se o escopo do
    usuário ainda não tem `config` (conta nova)."""
    if only_if_empty and db.kv_get(conn, "config", None, user_id=user_id) is not None:
        ensure_defaults(conn, user_id=user_id)
        return False
    if isinstance(seed, dict):
        for k in USER_SECTIONS:
            if k in seed and seed[k] is not None:
                db.kv_set(conn, k, seed[k], user_id=user_id)
    ensure_defaults(conn, user_id=user_id)  # completa o que faltar
    return True


def delete_user_data(conn, user_id: str) -> int:
    """Item 5 (exclusão de conta): apaga TODAS as seções do usuário + a linha em
    users + sessões. Não toca no escopo global/legado. Retorna nº de seções
    removidas do kv."""
    n = db.kv_delete_user(conn, user_id)
    db.delete_user(conn, user_id)
    return n


# ===========================================================================
# FASE 2 (2.5) + FASE 3 (3.3a) — logs didáticos.
# ===========================================================================
def push_analysis_log(conn, ticker: str, entry: dict, user_id=None) -> dict:
    """Histórico de análises POR ATIVO (telemetria didática: o que a IA disse
    antes vs. o que aconteceu). Cap de 20 entradas por ticker."""
    log = db.kv_get(conn, "analysisLog", {}, user_id=user_id) or {}
    t = (ticker or "").upper()
    cur = log.get(t) or []
    cur = (cur + [entry])[-20:]
    log[t] = cur
    db.kv_set(conn, "analysisLog", log, user_id=user_id)
    return log


def push_agent_log(conn, events: list, user_id=None) -> list:
    """Registro persistente das ações/sinais do agente (cap 200)."""
    log = db.kv_get(conn, "agentLog", [], user_id=user_id) or []
    log = (log + [e for e in (events or []) if isinstance(e, dict)])[-200:]
    db.kv_set(conn, "agentLog", log, user_id=user_id)
    return log
