"""Boris+ - backend FastAPI.
Persistencia em SQLite (web). Cotacoes via Yahoo, analise via LLM.
O cliente iOS persiste no proprio aparelho e envia config/skill no corpo do
/api/analyze; o cliente web usa a config persistida aqui.
"""
import asyncio
import hmac
import os
from typing import Any, Optional
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import db, defaults, indicators, llm, pending_orders, plan, setups, store, technical_models, tickers, yahoo
from . import cartao_posicao  # Fase 46: card v6 (motor puro)
from . import anatomia_perna  # Fase 49: anatomia da perna (motor puro)
from . import estrutura_posicao  # Fase 44: leitura de estrutura por ativo (motor puro)
from . import candles as candles_mod  # Objetivo 4: período de candles configurável
from . import brapi_budget  # ADR-008: orçamento de requisições da brapi (Fase 2)
from . import candle_cache  # Objetivo 5: cache de candles (delta + revalida último)
from . import regime  # qa/44 (B, ADR-009): classifica regime p/ gravar no outcome
from . import scanner  # BLOCO 3: radar de mercado (varredura do universo)
from . import radar_daily  # FASE 4 (1.3): varredura automática 1x/dia + sob demanda
from . import analysis_outcomes  # qa/30 (Fase A): autoavaliação da IA (N1/N2 vs. comportamento real)
from . import automacao  # ADR-012 (Fase 3): eficiência das operações automáticas do Operador
from . import ai_activity  # qa/45: custo (R$) + histórico de comportamento da IA
from . import fundamentals  # qa/36 (F10.2): fundamento × técnica (score, cache, rebaixamento)
from . import scan_deep  # FASE 1 (N1): aprofundamento IA do top-N do Radar
from . import candle_provider  # ADR-001: ponto único de entrada de candles
from . import mydata_budget  # quick 261006-oav: classe de prioridade (usuario) nas rotas de execução de opções
from . import options_provider  # v2: cotação de contratos (ADR-003/004/005), provedor selecionável
from . import technical_snapshot  # FASE 1 (STU): fonte única de N1/N2/N3
from . import model_catalog  # qa/49: catálogo de modelos por provedor + parâmetros aceitos
from . import agent as agent_mod  # FASE 3: agente autônomo server-side
from . import timing_watch  # FASE 3 (C-35): 2º kill-switch — push do gatilho
from . import siwa  # FASE 4 (Bloco 2): Sign in with Apple — exchange + revoke
from . import push  # FASE 3.3b: APNs (no-op sem configuração)
from . import obslog  # FASE 5: observabilidade (log estruturado + ring buffer)
from . import conceitos  # camada de entendimento: catálogo determinístico (custo zero)
from . import explicacao_det  # FIX-C01: fallback determinístico do Passo 7 sem IA
from . import benchmark  # FIX-C03: série diária do Ibovespa (comparação no Passo 8)
from . import analytics  # qa/47: eventos de comportamento (ingest + rollup + purga)
from . import signal_ledger  # ADR-017 (Bloco 1): histórico medido por setup (ledger de sinais)
from .catalog import is_catalog_ticker
from .options_api import router as options_router, _spot_from_chain_or_quote
from .options_provider import get_options as _get_options_for_status
from . import options_mcp_api  # aba-opcoes F1 (ADR-027): router do serviço MCP autenticado
from .options_mcp_api import router as options_mcp_router
from . import opcoes_vigias  # Fase 27: índice de "meus vigias" (custo ZERO de MCP)
from . import opcoes_tecnico  # Fase 27 (D1): leitura técnica interna da aba (custo ZERO de MCP)
from . import opcoes_lastreadas  # Fase 14 (Plano 03): motor de proposta lastreada (venda coberta/put)
from . import opcoes_curadoria  # Fase 30 (Plano 01/02): motor puro + varredura cross-posição das 4 melhores
from . import opcoes_escada  # Fase 48 (Plano 06): motor puro da escada de Opções (caminho B)
from . import curadoria_narrativa  # Fase 30 (Plano 03): camada fina de LLM sobre o top já rankeado
from .options_quant import FAIXA_DIFICIL, FAIXA_SEM_MERCADO, faixa_de_liquidez, historical_volatility, liquidity_score  # quick 260908-ldg: gate de liquidez em três faixas; historical_volatility (Fase 39/D-08): fallback lazy de vol para o piso da curadoria
from . import marcos_servico  # Fase 50: I/O fino em volta do motor puro de marcos
from . import skill_ref  # Fase 14 (Plano 03): frase canônica da proposta lastreada por modo
from . import cao_de_guarda  # incidente 2026-12-22: laço travado imprime a pilha e sai (Railway religa)
from . import despertador, frescor, motor_insumos  # Fase 53 (D-06/D-07): gatilhos HTTP só acordam o laço em on
from .calendario_pregao import CalendarioPregao  # Fase 53 (H-03/H-04): calendário de runtime p/ validar ao salvar

app = FastAPI(title="Boris+ API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_methods=["*"], allow_headers=["*"], allow_credentials=False,
)

_conn = db.shared()  # FIX: conexão POR THREAD (pool do FastAPI) — ver db.py
store.ensure_defaults(_conn)
_analytics_conn = analytics.shared()  # qa/47: banco SEPARADO (ver analytics.default_db_path)
# FASE 5 (performance): liga o L2 persistente do cache de candles (SQLite no
# volume /data) — redeploy do Railway reidrata e busca só o delta recente.
candle_cache.configure_db(_conn)
# ADR-008 (Fase 2): o contador de orçamento da brapi persiste no mesmo SQLite —
# sem isto o teto diário zeraria a cada deploy (degrada a proteção da cota).
brapi_budget.configure_db(_conn)
# ADR-013: kill-switch do agente ganha override em runtime (admin), mesmo
# padrão memória→DB→env da brapi acima — sem isto o toggle admin nunca
# checaria o SQLite.
agent_mod.configure_db(_conn)
# C-35 (REPORT-01): o 2º kill-switch (push do gatilho) ganha o MESMO override
# em runtime — sem isto o toggle admin nunca checaria o SQLite, igual ao caso
# do agente acima.
timing_watch.configure_db(_conn)
# 25-03 (Fase 2 do 25-CONTEXT): o catálogo de planos ganha a camada de kv,
# mesmo padrão memória→DB→env das linhas acima. Sem esta linha a camada de kv
# fica inerte e o painel comercial (25-05) escreveria num lugar que ninguém lê.
# NÃO muda comportamento hoje: os três gates de plano seguem lendo o dict
# estático — quem passa a ler o catálogo é o 25-04.
plan.configure_db(_conn)
# ADR-017 (Bloco 1): liga o provedor de histórico medido a detect_setups —
# sem esta linha, detect_setups nunca anexa `historico` e regime.ranquear
# nunca vê `elegivel`: todo o ledger existiria sem consequência nenhuma na
# tela. Lambda (não import direto dentro de setups.py) de propósito: mantém
# setups.py puro — sem I/O, sem banco —, o que permite a suíte inteira rodar
# sem banco e evita I/O no caminho síncrono quente do STU (detect_setups
# roda por request, em 8+ rotas).
setups.set_historico_provider(lambda: signal_ledger.historico_snapshot(_conn))
app.include_router(options_router)


# FIX (diagnóstico): erro não tratado vira JSON {"detail": ...} em vez de
# "Internal Server Error" opaco — o api.js já sabe exibir `detail`, então o
# app mostra a causa real (ex.: no Radar). O traceback completo SEGUE nos logs
# do Railway (o Starlette re-lança a exceção após enviar a resposta).
@app.exception_handler(Exception)
async def _unhandled_exception(request: Request, exc: Exception):
    # FASE 5: todo erro não tratado entra no log estruturado (categoria err) —
    # visível no Railway E na tela Perfil → Observabilidade (/api/obs/logs).
    obslog.log("err", f"{request.method} {request.url.path}: {type(exc).__name__}: {exc}", level="error")
    return JSONResponse(
        status_code=500,
        content={"detail": type(exc).__name__ + ": " + (str(exc) or "erro interno")},
    )


# ===========================================================================
# FASE 2 — autenticação multiusuário (aditivo).
# Decisão A: app abre SEM login. Sem Bearer token => scope=None => escopo
# anônimo/legado (comportamento atual preservado). Com token válido => escopo
# por user_id. Decisão D: BYOK intacto (a chave segue em config, por escopo).
# ===========================================================================
from fastapi import Depends, Header  # noqa: E402
from . import auth  # noqa: E402
from . import managed, metering  # noqa: E402 — FASE 3: IA gerenciada (cota/rate)
from . import rbac, audit  # noqa: E402 — ADR-013: RBAC por macro função + auditoria de escrita admin
from . import semente_id  # noqa: E402 — Fase 4 (ADR-23): relying party do portal semente.id

managed.configure_db(_conn)  # ADR-013: override de provider/model/cota via admin, antes do env


def current_scope(authorization: Optional[str] = Header(default=None)) -> Optional[str]:
    """Resolve o user_id pelo Bearer token. Token ausente/ inválido/expirado =>
    None (escopo anônimo). NUNCA levanta — rotas de dados funcionam sem login."""
    if not authorization:
        return None
    parts = authorization.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    user = auth.resolve_session(_conn, parts[1].strip())
    return user["id"] if user else None


def _plano_do_escopo(scope: Optional[str]) -> dict:
    """C-31: resolve o plano REAL da conta logada (`plan.current_plan`, código
    órfão desde o ADR-013 — nenhum call site de gate passava `plan=`/`user=`,
    então TODOS caíam no fallback global `ACTIVE_PLAN`, inclusive contas
    'pro'). O eixo comercial NUNCA pode derrubar uma rota de dado/análise:
    qualquer falha ao ler o usuário (ou escopo anônimo) degrada para
    `plan.ACTIVE_PLAN` — o plano MENOS privilegiado, nunca um superior
    (fail-closed, ver T-03-13/T-03-14 do threat model da fase 3)."""
    try:
        user = db.get_user_by_id(_conn, scope) if scope else None
        return plan.current_plan(user)
    except Exception:
        return plan.ACTIVE_PLAN


# ---------------------------------------------------------------------------
# 25-04 (Fase 3 do 25-CONTEXT) — A CONCILIAÇÃO.
#
# O 25-03 criou o catálogo (`plan.LIMITES_DE_PLANO`) e deixou uma lacuna
# NOMEADA: `plan.py` não pode importar `managed` nem `options_mcp_api` (ciclo),
# então os overrides GLOBAIS que aqueles módulos já aplicam hoje — o
# `llmDailyQuota` que o portal escreve em `admin_config`, o `mcpCotaUsuarioDia`
# no kv — ficaram FORA da cadeia do catálogo. Enquanto ninguém lia o catálogo
# isso era só uma inconsistência de relatório; a partir daqui decidiria dinheiro.
#
# A regra, e é a que menos quebra:
#
#     limite do PLANO (kv por plano → env por plano)
#       → override GLOBAL de hoje (admin_config / kv, que o portal já escreve)
#         → env global
#           → default
#
# Quem nunca configurar plano nenhum cai no override global e continua
# EXATAMENTE onde estava — é o critério mais importante desta fase, e há
# guardião dedicado (`tests/test_gates_por_plano.py`, bloco 1). Configurar o
# plano é que passa a ter precedência.
#
# Ela mora AQUI, no chamador, e não em `plan.py`: é o que evita o ciclo de
# import e mantém o catálogo como DECLARAÇÃO. `options_mcp_api` recebe esta
# função por injeção (`configure(..., limite_do_plano=...)`), pelo mesmo motivo
# que já recebe `require_user` e `gate_analise`.
# ---------------------------------------------------------------------------
def _e_limite_por_plano(chave: str, origem: str) -> bool:
    """O valor resolvido pelo catálogo é POR PLANO (e portanto vence o
    override global), ou é o mesmo número global de sempre?

    · `kv` — sempre por plano: a chave de kv carrega o id (`planoFree.…`);
    · `env` — só quando o molde tem `{PLANO}`. Nos três pontos cujo valor de
      HOJE já é global, o catálogo reusa a MESMA env que aqueles módulos leem
      (`B3_MANAGED_DAILY_QUOTA` etc.) — tratá-la como "configuração do plano"
      faria a env global saltar na frente do painel admin, invertendo a
      precedência que vale hoje;
    · `default` — nunca: o default do catálogo é o número de sempre, e ele é a
      ÚLTIMA camada, não a primeira.
    """
    if origem == "kv":
        return True
    if origem == "env":
        try:
            return plan.env_key("free", chave) != plan.env_key("pro", chave)
        except Exception:
            return False
    return False


def _limite_do_plano(scope: Optional[str], chave: str, global_fn=None,
                     plano: Optional[dict] = None):
    """O limite VIGENTE de um ponto de controle, conciliado com o resolvedor
    GLOBAL que já existe. `global_fn` é a função de hoje (`managed.daily_quota`,
    `options_mcp_api.cota_usuario_dia`, `assistente.teto_dia_brl`); passá-la é
    o que mantém "sem configuração, nada muda".

    `plano` evita uma segunda leitura do usuário quando o chamador já o
    resolveu (`_gate_analise` → `_ai_apply_managed`).

    Degradação: qualquer falha (chave fora do catálogo, banco indisponível,
    plano desconhecido) cai no resolvedor global. O eixo comercial nunca pode
    derrubar uma rota de análise — mesma disciplina de `_plano_do_escopo`."""
    try:
        plano = plano or _plano_do_escopo(scope)
        info = plan.limites_do_plano(plano["id"])[chave]
    except Exception:  # noqa: BLE001 — ver docstring: degrada, não derruba
        info = None
    if info is not None and _e_limite_por_plano(chave, info["origem"]):
        return info["valor"]
    if global_fn is not None:
        return global_fn()
    return info["valor"] if info is not None else None


def _escopo_e_owner(scope: Optional[str]) -> bool:
    """A conta deste escopo é o dono do produto (`rbac.OWNER`, 25-02)?

    25-04, decisão **D3** do Alex (2026-09-12): o owner não é barrado pelo cap
    COMERCIAL — e **nunca** pelo físico (ver `_gate_analise`).

    Consulta o banco a cada chamada, de propósito: o ADR-013 escolheu
    revogação imediata acima de latência e `rbac` não tem cache. Não se
    introduz um aqui — um papel cacheado é um papel que continua valendo
    depois de revogado. O custo fica contido porque o chamador só pergunta
    QUANDO o gate já decidiu negar (ver o call site).

    Fail-closed: qualquer falha de leitura devolve `False`, ou seja, a conta
    CONTINUA barrada. Errar para o lado de barrar o dono é um aborrecimento;
    errar para o outro é liberar o cap comercial da base inteira num banco
    intermitente."""
    if not scope:
        return False
    try:
        return rbac.OWNER in rbac.roles_for_user(_conn, scope)
    except Exception:  # noqa: BLE001 — ver docstring: sem leitura, segue barrado
        return False


def _plano_efetivo(scope: Optional[str], plano: Optional[dict] = None) -> dict:
    """O dict de plano que os gates da Fase 12 leem, com os dois limites do
    CATÁLOGO aplicados. Os dois não têm override global (a env deles já é por
    plano), então a cadeia é a do catálogo inteira.

    Devolve o MESMO objeto quando nada foi configurado — não é micro-otimização:
    `test_fase3_gate_plano` compara por IDENTIDADE com `plan.ACTIVE_PLAN`, e
    "sem configuração nada muda" vale até aí."""
    plano = plano or _plano_do_escopo(scope)
    novos = {chave: _limite_do_plano(scope, chave, plano=plano)
             for chave in ("max_watchlist", "max_analyses_per_month")}
    if all(plano.get(chave) == valor for chave, valor in novos.items()):
        return plano
    return {**plano, **novos}


def require_user(authorization: Optional[str] = Header(default=None)) -> dict:
    """Exige sessão válida (rotas de conta: /me, /logout, DELETE /account)."""
    if not authorization:
        raise HTTPException(401, "Faça login para continuar.")
    parts = authorization.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(401, "Token de sessão ausente ou malformado.")
    user = auth.resolve_session(_conn, parts[1].strip())
    if not user:
        raise HTTPException(401, "Sessão expirada. Faça login novamente.")
    return user


# ADR-013 — RBAC por macro função: SEMPRE no backend, via Depends() — nunca só
# escondendo botão na UI (restrição do ADR). Composição: require_permission()
# exige sessão válida (require_user) E a permissão nomeada; substitui o antigo
# `_is_obs_admin` binário nas 9 rotas admin que já existiam.
def require_permission(perm: str):
    def _dep(user: dict = Depends(require_user)) -> dict:
        # Achado de revisão: só login/`/me` disparavam o bootstrap do
        # `role_admin` — uma sessão/token anterior ao deploy desta feature
        # (ou qualquer chamador que bata direto numa rota admin sem passar
        # por `/me` antes) tomava 403 mesmo sendo admin legítimo. O antigo
        # `_is_obs_admin` reavaliava a regra em TODA request; isto restaura
        # esse comportamento no caminho que realmente importa (rota admin).
        rbac.ensure_bootstrap_role(_conn, user)
        if not rbac.user_has_permission(_conn, user["id"], perm):
            raise HTTPException(403, f"Requer a permissão '{perm}'.")
        return user
    return _dep


# aba-opcoes F1 (ADR-027): o router precisa da conexão e do `require_user`
# que nascem AQUI — por isso a fiação vem depois da definição deles, e não
# junto do `include_router(options_router)` lá em cima. Injeção pelo mesmo
# padrão de `configure_db`/`set_historico_provider`: main importa o módulo,
# nunca o contrário (evita import circular).
#
# F5 (D-24.5): junto com a sessão vão a factory de permissão, o gate de
# análise e a leitura da config do usuário — as três nascem AQUI (a primeira
# depende de `rbac` + `_conn`, a segunda de `plan`/`managed`/`metering`, a
# terceira de `store`), e importá-las de lá seria o mesmo import circular.
# Sem elas as rotas de ESCRITA de setup respondem 503, nunca 200.
#
# `_gate_analise` é definido mais ABAIXO neste arquivo (ele depende de
# `plan`/`managed`), por isso vai como lambda: o nome se resolve na hora da
# CHAMADA, que é sempre depois do import terminar. A alternativa — descer
# esta fiação para perto dele — mudaria a ordem de registro das rotas do
# router, que é o que a nota da F1 acima fixa aqui.
options_mcp_api.configure(
    _conn, require_user,
    require_permission_dep=require_permission,
    gate_analise=lambda scope, config: _gate_analise(scope, config),
    config_do_usuario=lambda uid: store.get(_conn, "config", user_id=uid),
    # 25-04: a conciliação plano × override global. Vai por injeção pela MESMA
    # razão das três acima — ela depende de `plan` + `db` + `_plano_do_escopo`,
    # que nascem aqui, e o import ao contrário seria circular.
    limite_do_plano=_limite_do_plano,
)
app.include_router(options_mcp_router)


def require_any_admin_permission():
    """Para telas transversais (ex.: Auditoria) — qualquer papel administrativo
    serve, não uma permissão específica."""
    def _dep(user: dict = Depends(require_user)) -> dict:
        rbac.ensure_bootstrap_role(_conn, user)
        if not rbac.permissions_for_user(_conn, user["id"]):
            raise HTTPException(403, "Requer algum papel administrativo.")
        return user
    return _dep


def _public_user(u: dict) -> dict:
    """Nunca devolve pass_hash nem provider_sub ao cliente. ADR-013: inclui
    `permissions` (cosmético — a UI esconde botão pela lista, mas toda rota
    de escrita valida de novo no backend) e `plan` (eixo de monetização)."""
    if not u:
        return None
    return {
        "id": u.get("id"), "email": u.get("email"), "name": u.get("name"), "provider": u.get("provider"),
        "plan": u.get("plan") or "free",
        "permissions": sorted(rbac.permissions_for_user(_conn, u["id"])) if u.get("id") else [],
    }


def _apply_seed(user_id: str, body: dict) -> None:
    """Conta nova SEMPRE nasce limpa (2026-10-06, decisão do Alex).

    A "Decisão B" (1º login adota o dado local como semente) foi REVOGADA:
    invariante "conta nova nasce limpa" + achado 3 do 46.1-05-SUMMARY (a conta
    nova no iOS herdava caixa/posições/histórico do aparelho e gerou o
    acumulado com base errada). `body["seed"]`, enviado por qualquer cliente
    (inclusive binário iOS antigo já instalado), é IGNORADO — o servidor é a
    garantia. O nome e a assinatura ficam para não mexer nos 3 call sites.

    Histórico (09/08/2026, web): conta nova já começava limpa. Antes o web
    caía em `export_sections(user_id=None)`, cópia do escopo ANÔNIMO/global —
    balde único do servidor, em que toda conta nova herdava a sobra de quem
    passou por ali (foi assim que a carteira-demo apareceu numa conta nova).
    Idempotente: `ensure_defaults` não reescreve conta existente."""
    store.ensure_defaults(_conn, user_id=user_id)


def _auth_payload(user: dict) -> dict:
    # ADR-013: bootstrap aditivo do papel administrativo — quem bate na MESMA
    # lógica que `_is_obs_admin` usava (B3_ADMIN_EMAILS ou 1ª conta) recebe
    # `role_admin` aqui, a cada login, sem precisar de script de migração.
    rbac.ensure_bootstrap_role(_conn, user)
    token = auth.create_session(_conn, user["id"])
    return {"token": token, "user": _public_user(user), "state": store.public_state(_conn, user_id=user["id"])}


def _client_ip(request: Request) -> str:
    """IP real atrás do proxy do Railway (X-Forwarded-For), com fallback."""
    fwd = request.headers.get("x-forwarded-for") or ""
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "?"


@app.post("/api/auth/register")
async def auth_register(request: Request, body: dict = Body(default={})):
    # FASE 5 (lançamento): freio de força bruta/enumeração também no registro.
    # F10-20260819: chave (ip,email) sozinha é contornável trocando o IP a
    # cada tentativa (X-Forwarded-For é auto-declarado) — chave email-only em
    # PARALELO faz o e-mail-alvo acumular tentativas mesmo variando o IP.
    rl_key = auth.throttle_key(_client_ip(request), str(body.get("email", "")))
    rl_key_email = auth.throttle_key_email_only(str(body.get("email", "")))
    try:
        auth.throttle_check(rl_key)
        auth.throttle_check(rl_key_email)
        user = auth.register_email(_conn, body.get("email", ""), body.get("password", ""), body.get("name", ""))
    except auth.AuthError as e:
        auth.throttle_fail(rl_key)
        auth.throttle_fail(rl_key_email)
        raise HTTPException(400, str(e))
    auth.throttle_clear(rl_key)
    auth.throttle_clear(rl_key_email)
    _apply_seed(user["id"], body)
    return _auth_payload(user)


@app.post("/api/auth/login")
async def auth_login(request: Request, body: dict = Body(default={})):
    # FASE 5 (lançamento): rate limit por (ip, e-mail) — sucesso zera o contador.
    # F10-20260819: chave email-only em PARALELO — ver comentário em /api/auth/register.
    rl_key = auth.throttle_key(_client_ip(request), str(body.get("email", "")))
    rl_key_email = auth.throttle_key_email_only(str(body.get("email", "")))
    try:
        auth.throttle_check(rl_key)
        auth.throttle_check(rl_key_email)
        user = auth.login_email(_conn, body.get("email", ""), body.get("password", ""))
    except auth.AuthError as e:
        auth.throttle_fail(rl_key)
        auth.throttle_fail(rl_key_email)
        obslog.log("auth", "login falhou (ip=" + _client_ip(request) + ")", level="warn")
        raise HTTPException(401, str(e))
    auth.throttle_clear(rl_key)
    auth.throttle_clear(rl_key_email)
    _apply_seed(user["id"], body)   # idempotente: só garante defaults
    return _auth_payload(user)


@app.post("/api/auth/oauth")
async def auth_oauth(request: Request, body: dict = Body(default={})):
    provider = str(body.get("provider", "")).lower()
    id_token = body.get("idToken") or body.get("id_token") or ""
    # FASE 5 (lançamento): mesmo freio das demais rotas de auth (por ip+provedor).
    # F10-20260819: chave email-only em PARALELO — ver comentário em /api/auth/register.
    rl_key = auth.throttle_key(_client_ip(request), "oauth:" + provider)
    rl_key_email = auth.throttle_key_email_only("oauth:" + provider)
    try:
        auth.throttle_check(rl_key)
        auth.throttle_check(rl_key_email)
        claims = auth.verify_oauth_token(provider, id_token)
        if not claims.get("sub"):
            raise auth.AuthError("Token sem identificador de usuário.")
        # FASE 4 (Bloco 2): a Apple só envia o nome no PRIMEIRO consentimento e
        # fora do id_token — a ponte nativa o repassa como hint; usado apenas
        # na criação (upsert ignora em contas existentes).
        name = claims.get("name") or (str(body.get("name") or "").strip() or None)
        user = auth.upsert_oauth_user(_conn, provider, claims["sub"], claims.get("email"), name,
                                       email_verified=bool(claims.get("email_verified")))
    except auth.AuthError as e:
        auth.throttle_fail(rl_key)
        auth.throttle_fail(rl_key_email)
        raise HTTPException(401, str(e))
    auth.throttle_clear(rl_key)
    auth.throttle_clear(rl_key_email)
    # FASE 4 (Bloco 2): SIWA — guarda o refresh_token para o revoke exigido na
    # exclusão de conta (5.1.1(v)). Best-effort: nunca bloqueia o login; o
    # resultado vai para o Diário (motivo exato, sem nunca logar o token).
    if provider == "apple" and body.get("authorizationCode"):
        r = await siwa.exchange_and_store(_conn, user["id"], str(body.get("authorizationCode")))
        store.push_agent_log(_conn, [{"time": agent_mod._now_str(), "kind": "auth",
                                      "text": "SIWA: " + ("token de revogação armazenado." if r.get("ok") else "troca do code falhou — " + str(r.get("motivo")))}],
                             user_id=user["id"])
    _apply_seed(user["id"], body)
    return _auth_payload(user)


@app.get("/api/auth/me")
async def auth_me(user: dict = Depends(require_user)):
    # ADR-013: idempotente — cobre sessões que já existiam antes do deploy
    # desta feature (senão o bootstrap só rodaria no PRÓXIMO login de verdade).
    rbac.ensure_bootstrap_role(_conn, user)
    return {"user": _public_user(user), "state": store.public_state(_conn, user_id=user["id"])}


@app.post("/api/auth/logout")
async def auth_logout(authorization: Optional[str] = Header(default=None)):
    if authorization:
        parts = authorization.split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            auth.revoke_session(_conn, parts[1].strip())
    return {"ok": True}


# ADR-23 (Fase 4) — Boris+ como relying party do portal semente.id. Segundo
# caminho de entrada do painel admin, ao lado do login por e-mail+senha
# (que continua idêntico). Prefixo /api/auth/ já está em
# _GATE_ALLOWLIST_PREFIXES (abaixo) — funciona antes de haver sessão, que é
# o ponto. Deságua no MESMO handoff do ADR-014 (POST /api/admin/mobile-
# handoff/exchange) que o app nativo já usa — nenhum caminho de troca novo
# no front.
@app.get("/api/auth/semente-id/inicio")
async def auth_semente_id_inicio():
    if not semente_id.configurado():
        raise HTTPException(
            503,
            "Login pelo portal semente.id não configurado no servidor "
            "(defina SEMENTE_ID_CLIENT_ID e SEMENTE_ID_CLIENT_SECRET no Railway).",
        )
    url = semente_id.iniciar_login(_conn, "/admin/")
    return RedirectResponse(url, status_code=302)


@app.get("/api/auth/semente-id/callback")
async def auth_semente_id_callback(request: Request, code: Optional[str] = None, state: Optional[str] = None, error: Optional[str] = None):
    # Mesmo freio das demais rotas de auth — martelar o callback não pode
    # virar força bruta de state/code.
    rl_key = auth.throttle_key(_client_ip(request), "semente-id")
    try:
        auth.throttle_check(rl_key)
        sub, email, destino = await semente_id.concluir_login(_conn, state, code, error)
        # Unificação por e-mail VERIFICADO pelo portal — mesmo caminho que
        # Apple/Google já usam (auth.upsert_oauth_user); anexa a identidade
        # nova à conta que o Alex já tem, preservando o role_admin dela.
        user = auth.upsert_oauth_user(_conn, "semente-id", sub, email, email_verified=True)
    except (auth.AuthError, semente_id.ErroSementeId) as e:
        auth.throttle_fail(rl_key)
        # Falha do portal vira redirect — NUNCA stack trace na cara do
        # navegador, e o log nunca inclui token/code/segredo (a própria
        # ErroSementeId já garante isso na mensagem).
        obslog.log("auth", "semente-id: callback falhou — " + str(e), level="warn")
        return RedirectResponse("/admin/", status_code=302)
    # PRIMEIRA trava: RBAC do ADR-013. Conta do portal sem NENHUM papel
    # administrativo não recebe handoff — redireciona sem sessão plena.
    rbac.ensure_bootstrap_role(_conn, user)
    if not rbac.permissions_for_user(_conn, user["id"]):
        auth.throttle_fail(rl_key)
        obslog.log("auth", "semente-id: login ok, sem papel administrativo", level="warn")
        return RedirectResponse(destino or "/admin/", status_code=302)
    auth.throttle_clear(rl_key)
    # Mesmo mint do ADR-014 (main.py, admin_mobile_handoff): código de ~90s,
    # uso único, trocado por sessão plena em /api/admin/mobile-handoff/exchange.
    # Fragmento (#), não query — não vai a log de servidor nem a Referer.
    codigo = auth.create_session(_conn, user["id"], ttl_days=90 / 86400)
    obslog.log("auth", "semente-id: login concluído", level="info")
    return RedirectResponse(f"{destino or '/admin/'}#handoff={codigo}", status_code=302)


# ===========================================================================
# F4 completo (2026-08-02) — cadastro obrigatório, SÓ nos domínios listados.
#
# Decisão do Alex: boris.semente.dev fecha (sem modo convidado); a URL do Railway
# e o app iOS continuam exatamente como estão (Decisão A permanece intacta
# para eles). B3_GATED_HOSTS vazio = ninguém é afetado — dormente até o
# Railway apontar de verdade para boris.semente.dev (mesmo padrão do
# web_dist/ios_dist: existe no código, só liga quando configurado).
#
# Allowlist por PREFIXO (não por rota individual, então uma rota de auth nova
# amanhã já nasce acessível): /api/auth/* (senão ninguém consegue logar),
# /api/health (monitoramento não é dado de usuário) e /api/market (Fase 2,
# MERC-01/D-08): status de pregão é dado PÚBLICO de calendário da B3 — sem
# isto a tela de LOGIN no domínio gated não conseguiria mostrar o badge de
# mercado aberto/fechado, e o gate devolveria 401 justamente na tela que ele
# existe para empurrar o usuário a usar.
# ===========================================================================
_GATED_HOSTS = {h.strip().lower() for h in (os.environ.get("B3_GATED_HOSTS") or "").split(",") if h.strip()}
_GATE_ALLOWLIST_PREFIXES = ("/api/auth/", "/api/health", "/api/market")


def _has_valid_session(request: Request) -> bool:
    header = request.headers.get("authorization") or ""
    parts = header.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return False
    return auth.resolve_session(_conn, parts[1].strip()) is not None


@app.middleware("http")
async def gate_cadastro_obrigatorio(request: Request, call_next):
    path = request.url.path
    if _GATED_HOSTS and path.startswith("/api/") and not path.startswith(_GATE_ALLOWLIST_PREFIXES):
        host = (request.headers.get("host") or "").split(":")[0].lower()
        if host in _GATED_HOSTS and not _has_valid_session(request):
            return JSONResponse(status_code=401, content={
                "detail": "Cadastro obrigatório neste domínio. Faça login ou crie sua conta.",
                "code": "cadastro_obrigatorio",
            })
    return await call_next(request)


# Cabeçalhos de segurança — universais, de baixo risco (não dependem do
# B3_GATED_HOSTS): nenhum deles muda comportamento visível do app, só reduz
# superfície de ataque. CSP fica de fora aqui de propósito: o app é um SPA
# React com estilo INLINE em toda parte (style={{...}}) — uma CSP errada
# quebraria a renderização inteira sem aviso; entra como tarefa própria,
# testada visualmente antes de ir para produção (ver PENDÊNCIAS-F4.md).
@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return resp


@app.delete("/api/account")
async def delete_account(user: dict = Depends(require_user)):
    """Item 5 — exclusão de conta in-app: apaga todos os dados do usuário,
    a linha em users e as sessões. Irreversível.
    FASE 4 (Bloco 2): contas Sign in with Apple têm o token REVOGADO na Apple
    antes da limpeza (exigência da 5.1.1(v)); best-effort — a exclusão dos
    dados acontece independentemente do resultado do revoke."""
    revoke = await siwa.revoke_for_user(_conn, user["id"])
    store.delete_user_data(_conn, user["id"])
    return {"ok": True, "deleted": user["id"], "siwaRevoke": revoke}


# ===========================================================================
# FASE 3 (item 2) — IA gerenciada: caminho PARALELO ao BYOK.
# BYOK (chave no config) tem prioridade e NÃO consome cota. Sem BYOK, usuário
# LOGADO cai na IA gerenciada (modelo barato do servidor) sob cota diária +
# rate limit por usuário. Anônimo e sem BYOK seguem o comportamento atual.
# ===========================================================================
def _ai_apply_managed(scope, config, custo: int = 1, plano: Optional[dict] = None):
    """Retorna (config_efetiva, consume). Levanta 402 se a cota/rate bloquear.
    Chame consume() APÓS o LLM responder com sucesso (falha não gasta cota).

    qa/42 (FinOps): `custo` = quantas análises este request pode disparar
    (o /api/scan/deep faz até MAX_TOP_N). Sem isso, o check media 1 e o
    consume contava N — a cota era furada em até +9 por request.

    25-04: `plano` é opcional e existe só para o chamador que JÁ resolveu o
    plano (`_gate_analise`) não pagar uma segunda leitura do usuário."""
    if llm.resolve_key(config):                      # BYOK utilizável → sem cota
        return config, (lambda: None)
    mcfg = managed.managed_config()
    if scope and mcfg:                               # logado + gerenciada habilitada
        # 25-04: a cota DIÁRIA por usuário passa a ser a do plano da conta —
        # `managed.daily_quota` (override admin → env → default) vira a camada
        # de BAIXO, e é ela que atende quem nunca configurou plano nenhum. Os
        # dois vizinhos na mesma chamada NÃO mudam e não podem mudar:
        # `rate_per_min` é freio contra flood (vender "mais requisições por
        # minuto" é vender o direito de derrubar o serviço) e
        # `global_daily_cap` é o teto FÍSICO da chave do servidor — ADR-010,
        # decisão 2: "um usuário pago consome da MESMA cota física".
        ok, reason = metering.check(_conn, scope,
                                    quota=_limite_do_plano(scope, "ia_gerenciada_dia",
                                                           managed.daily_quota, plano=plano),
                                    rate_per_min=managed.rate_per_min(), custo=custo,
                                    cap_global=managed.global_daily_cap())
        if not ok:
            # 25-04: o carimbo diz QUAL teto barrou. Quem traduz este 402 para
            # o vocabulário da aba Opções lia a resposta na FRASE da mensagem
            # até aqui — e a frase é justamente o que muda sem aviso.
            raise options_mcp_api.marcar_o_limite(HTTPException(402, reason),
                                                  options_mcp_api.COD_IA_GERENCIADA)
        # FASE 8B (B4): a config gerenciada é só a CHAVE/modelo — o modo de
        # trabalho do usuário viaja junto (senão a mesa falava como professor).
        # qa/42 (FinOps): `candlePeriod` TAMBÉM viaja. A config gerenciada
        # substituía a do usuário e o candlePeriod se perdia → normalize_period
        # (None) caía no default "1y" = 252 candles, mesmo com "1mo" escolhido:
        # ~7x mais tokens de input, JUSTO no caminho que gasta a chave do
        # servidor. Quem paga era quem mandava o prompt mais caro.
        # 25-01: `month_section` EXPLÍCITA mesmo sendo o default do módulo.
        # Aqui o ledger do gate comercial é o balde certo — esta é a análise
        # de IA que `plan.can_analyze` cobra —, mas o default implícito foi
        # exatamente por onde o defeito entrou na rota de analytics. Escrever
        # o balde obriga quem adicionar um `consume` novo a escolher um, e é
        # o que o guardião de `test_mcp_guardioes.py` passa a exigir de todo
        # `metering.consume` do repositório. A constante vem de `metering`,
        # nunca um literal repetido: duas cópias do nome divergem na primeira
        # manutenção, e uma delas decidiria dinheiro.
        return ({**mcfg, "appMode": (config or {}).get("appMode"),
                 "candlePeriod": (config or {}).get("candlePeriod")},
                (lambda: metering.consume(_conn, scope,
                                          month_section=metering.MONTH_SECTION)))
    return config, (lambda: None)                    # sem BYOK e sem gerenciada: llm dará erro acionável


def _gate_analise(scope, config, custo: int = 1):
    """C-32: ponto ÚNICO de decisão de gate de análise por requisição. Antes,
    dois gates coexistiam na MESMA requisição (`plan.can_analyze` e
    `metering.check`), cada um com sua própria noção de janela — plano é
    MENSAL, metering é DIÁRIO. Aqui eles passam a ser um único ponto de
    decisão, com precedência EXPLÍCITA: o gate de PLANO decide se a conta tem
    direito ao recurso; o de METERING (dentro de `_ai_apply_managed`) decide
    se ainda há cota da chave do servidor hoje. O CONTADOR é sempre o de
    `metering` — `plan.can_analyze` nunca mantém contagem própria (ver
    contrato em plan.py). Retorna (config_efetiva, consume), igual
    `_ai_apply_managed`.

    2026-09-12: a precedência ganhou um degrau ACIMA dos dois — a CHAVE
    PRÓPRIA (BYOK). Continua sendo um único ponto de decisão; o que mudou é
    QUANDO o gate mensal é consultado, nunca O QUE ele mede (nenhum contador
    novo, `plan.py` intacto). Ver o porquê literal no corpo."""
    # BYOK vem ANTES do gate mensal, e a razão é literal: `month_used` conta
    # SÓ o consumo da chave do SERVIDOR (`metering.consume` é o único ponto de
    # escrita do ledger mensal e só roda no ramo gerenciado de
    # `_ai_apply_managed`), enquanto `plan.can_analyze` não sabe que existe
    # chave própria. Na ordem antiga, quem gastava as 30 análises gerenciadas
    # do mês e depois trazia a própria chave continuava barrado — por um
    # contador de um recurso que ele não ia usar, pagando do bolso pelo que
    # não conseguia rodar. O código já prometia o contrário em dois lugares
    # ("BYOK utilizável → sem cota" em `_ai_apply_managed`, e o texto do 402
    # falando de "análises do seu plano" para quem não usa a chave do plano);
    # isto faz a promessa valer (achado 2026-09-12, bloqueio real em conta).
    #
    # Mesma definição de "tem chave" que `_ai_apply_managed` usa — duas
    # definições de BYOK divergem na primeira manutenção. E `_ai_apply_managed`
    # com BYOK não tem efeito colateral nenhum: devolve `(config, lambda:
    # None)` na PRIMEIRA linha, sem tocar em `metering`.
    #
    # Sem BYOK nada muda: o gate mensal continua na frente do caminho
    # gerenciado, que é o que protege a chave do servidor (guardião em
    # tests/test_plan_gate_byok.py, caso 2).
    if llm.resolve_key(config):
        return _ai_apply_managed(scope, config, custo=custo)
    plano = _plano_do_escopo(scope)
    # C-33 (fase 5): a contagem passada ao gate de plano é a REAL do mês
    # corrente, lida do ledger único de `metering` (contrato escrito em
    # plan.py) — nunca um segundo contador paralelo. Escopo anônimo (None)
    # também resolve: `metering.month_used` devolve 0 para o balde sem user_id.
    #
    # 25-04: o LIMITE deixou de ser o literal do dict estático e passa a vir do
    # catálogo (`_plano_efetivo`). A função de gate, a contagem e a frase de
    # recusa são exatamente as mesmas — muda a FONTE do número, não a regra.
    allowed, reason = plan.can_analyze(metering.month_used(_conn, scope),
                                       plan=_plano_efetivo(scope, plano=plano))
    # D3 (decisão do Alex, 2026-09-12): o `owner` não é barrado pelo cap
    # COMERCIAL — mesma posição lógica do BYOK logo acima, que também pula o
    # gate mensal. E é SÓ o comercial: `_ai_apply_managed` continua rodando
    # normalmente para ele, com a cota diária, o rate e o teto global da chave
    # do servidor intactos. Aqueles tetos existem porque o serviço externo
    # corta para a base INTEIRA; ignorá-los não criaria capacidade nenhuma —
    # transferiria a recusa para outro usuário, com uma mensagem que não
    # explica isso.
    #
    # A pergunta só é feita DEPOIS de o gate ter decidido negar: o resultado
    # é o mesmo de perguntar antes, e o caminho feliz (a esmagadora maioria
    # das requisições) não paga a consulta de papel. Ver `_escopo_e_owner`
    # sobre por que não há cache.
    if not allowed and not _escopo_e_owner(scope):
        raise options_mcp_api.marcar_o_limite(HTTPException(402, reason),
                                              options_mcp_api.COD_PLANO_ANALISES)
    config, consume = _ai_apply_managed(scope, config, custo=custo, plano=plano)
    return config, consume


@app.get("/api/ai/quota")
async def ai_quota(scope: Optional[str] = Depends(current_scope)):
    """Estado da IA do app para a UI: se a gerenciada existe, se o usuário tem
    BYOK e quanta cota resta hoje.
    C-33 (fase 5): `monthUsed`/`monthLimit` em nível RAIZ (não dentro de
    `quota`, que só existe com IA gerenciada sem BYOK) — o front consome
    esse contrato no Plano 05-07. `monthUsed` vem do ledger de `metering`,
    `monthLimit` do plano real da conta — limite mensal do FREE ativo (30)
    desde a v1.3/Fase 12 (ADR-010); `None` agora só acontece para conta pro
    (ilimitada) e para o escopo anônimo (early return acima)."""
    avail = managed.is_available()
    if not scope:
        return {"managed": avail, "loggedIn": False, "byok": False, "quota": None,
                "monthUsed": None, "monthLimit": None}
    cfg = store.get(_conn, "config", user_id=scope)
    byok = bool(llm.resolve_key(cfg))
    # 25-04: os dois números que esta rota publica são os que de fato barram —
    # mostrar `managed.daily_quota()` enquanto o gate aplica o limite do plano
    # faria a tela "Atividade da IA" dizer um teto e o 402 dizer outro.
    cota_dia = _limite_do_plano(scope, "ia_gerenciada_dia", managed.daily_quota)
    snap = metering.snapshot(_conn, scope, cota_dia) if (avail and not byok) else None
    return {"managed": avail, "loggedIn": True, "byok": byok, "quota": snap,
            "monthUsed": metering.month_used(_conn, scope),
            "monthLimit": _plano_efetivo(scope).get("max_analyses_per_month")}


@app.get("/api/ai/models")
async def ai_models():
    """qa/49: catálogo de modelos por provedor + parâmetros aceitos (fonte única
    p/ a listbox do app). `temperatureDefault` = valor sugerido quando o modelo
    aceita temperatura."""
    return {"catalog": model_catalog.catalog_publico(), "temperatureDefault": llm.LLM_TEMPERATURE}


def now_str() -> str:
    # Fonte única do fuso (BRT): a regra mora em store.now_str(), não aqui.
    return store.now_str()


# DECISÃO (260911-dtx, achado D-2 parte 2): o container do Railway roda em UTC,
# então `dt.date.today()` naive vira o dia às 21:00 BRT. Este "hoje" viaja como
# argumento `hoje` para `opcoes_lastreadas.propor`/`proposta_fechar` — que são
# módulos PUROS por guardião (`test_opcoes_fronteira.py`: sem rede, sem relógio
# interno) e por isso recebem o dia de fora. Um dia a mais aqui muda DECISÃO, não
# texto: `prazo_elegivel` (dias >= 1; sem janela 15..60 desde 2026-10-06) aceita ou recusa o
# candidato pelo prazo, então das 21:00 às 23:59 BRT um contrato com 1 dia
# sumia da tela sem nada ter mudado no mercado. A correção é NO CHAMADOR —
# os módulos puros continuam sem relógio.
BRT = timezone(timedelta(hours=-3))


def _hoje_brt():
    """O dia corrente em Brasília — o único "hoje" que pode virar prazo."""
    return datetime.now(BRT).date()


@app.middleware("http")
async def log_requests(request: Request, call_next):
    # FASE 3 (Operador) + FASE 5 (observabilidade): loga TODA request de API com
    # método, rota, origem, status e DURAÇÃO — no stdout (Railway) e no ring
    # buffer (/api/obs/logs). Requests lentos (>2s) sobem para categoria "slow"
    # nível warn; erros 5xx para nível error. A rota /api/obs não se auto-loga
    # (evita ruído em quem está olhando os logs pela tela).
    path = request.url.path
    is_api = path.startswith("/api") and not path.startswith("/api/obs")
    import time as _t
    t0 = _t.monotonic()
    resp = await call_next(request)
    if is_api:
        dur = _t.monotonic() - t0
        client = _client_ip(request)
        status = getattr(resp, "status_code", 0)
        if dur > 2.0:
            obslog.log("slow", f"{request.method} {path} levou {dur:.1f}s (status {status})", level="warn", ip=client)
        elif status >= 500:
            obslog.log("req", f"{request.method} {path} -> {status} em {dur * 1000:.0f}ms", level="error", ip=client)
        else:
            obslog.log("req", f"{request.method} {path} -> {status} em {dur * 1000:.0f}ms", ip=client)
    return resp


# ---- FASE 5: observabilidade consultável (Perfil → Observabilidade) --------
# ADR-013: o gate binário `_is_obs_admin` foi substituído por
# `require_permission(...)` nomeada por grupo (macro função) — ver rbac.py.
# O bootstrap (`B3_ADMIN_EMAILS` ou 1ª conta) preserva EXATAMENTE quem tinha
# acesso antes, via `rbac.ensure_bootstrap_role`.
@app.get("/api/obs/logs")
async def obs_logs(n: int = 200, level: Optional[str] = None, cat: Optional[str] = None,
                   user: dict = Depends(require_permission("observabilidade.ver"))):
    return {"logs": obslog.recent(n, level=level, cat=cat), "stats": obslog.stats()}


# qa/42 (FinOps) — quanto a IA custou HOJE. Antes não havia como responder:
# nenhum caller lia o `usage` e não existia contador agregado (só cota por
# usuário). Restrito ao admin: é dado do servidor, não do usuário.
def _usage_snapshot() -> dict:
    cap = managed.global_daily_cap()
    analises_hoje = metering.global_snapshot(_conn, cap)  # persistido, todos os usuários
    # FIX-C38 (fase 5): alerta PREVENTIVO — mesma grandeza que o hard stop
    # acima já limita (análises gerenciadas do dia), não tokens. A leitura da
    # série (banco de analytics SEPARADO, ver `_analytics_conn`) é degradada
    # honestamente: o painel de observabilidade nunca pode cair inteiro
    # porque esse banco está indisponível (mesmo princípio do try/except do
    # rollup em `analytics.maybe_run`).
    limiar = db.admin_config_get(_conn, "llmAlertaGastoPct")
    janela = db.admin_config_get(_conn, "llmAlertaJanelaDias") or metering.ALERTA_JANELA_PADRAO
    try:
        serie = analytics.serie_metrica(_analytics_conn, "ia_analises_gerenciadas_dia", dias=janela + 3)
        alerta_gasto_ia = metering.alerta_gasto(analises_hoje["used"], serie, limiar, janela)
    except Exception:  # noqa: BLE001 — série indisponível não pode derrubar /api/obs/usage
        alerta_gasto_ia = {
            "configurado": bool(limiar), "avaliavel": False, "motivo": "série indisponível",
            "hoje": analises_hoje["used"], "media": None, "desvioPct": None,
            "limiarPct": limiar, "janelaDias": janela, "acima": False,
        }
    return {
        "tokens": llm.usage_snapshot(),              # por modelo, do dia (memória: zera no deploy)
        "analisesGerenciadas": analises_hoje,
        "iaGerenciadaAtiva": bool(managed.managed_config()),
        "tetoGlobalDia": cap,                        # None = ilimitado (B3_MANAGED_GLOBAL_DAILY_CAP)
        "cotaPorUsuarioDia": managed.daily_quota(),
        # ADR-001 (Decisão 5): o fetch de candles é instrumentado como a IA já
        # era. `candles.alerta=true` é o gatilho declarado do plano B — taxa de
        # não-200 acima de 2% em 3 pregões reabre a decisão de provedor.
        "candles": candle_provider.snapshot(),
        # A2a (auditoria): uso da rota legada /api/analyze desde o deploy —
        # zero sustentado = builds antigos morreram, a rota pode aposentar.
        "legacyAnalyze": dict(LEGACY_ANALYZE),
        # qa/46 (Fase 2): candle_cache.stats() já existia, sem endpoint — só
        # liga o fio (L2/SQLite: nº de candles + idade por symbol@interval).
        "cacheCandles": candle_cache.stats(),
        "alertaGastoIA": alerta_gasto_ia,
    }


@app.get("/api/obs/usage")
async def obs_usage(user: dict = Depends(require_permission("observabilidade.ver"))):
    return _usage_snapshot()


# ADR-008 (controle de utilização): o INTERVALO entre atualizações de spot é o
# parâmetro; a projeção responde NA HORA quantas chamadas/mês ele custa. GET
# simula sem aplicar; POST só aplica com {"aplicar": true} explícito.
@app.get("/api/obs/brapi/projecao")
async def obs_brapi_projecao(intervaloS: Optional[int] = None,
                             user: dict = Depends(require_permission("fontes_dados.configurar"))):
    alvo = intervaloS if intervaloS is not None else brapi_budget.spot_intervalo_s()
    return {
        "vigenteS": brapi_budget.spot_intervalo_s(),
        "projecao": brapi_budget.projecao(alvo, brapi_budget._universo_n()),
        "aplicado": False,
    }


@app.post("/api/obs/brapi/projecao")
async def obs_brapi_projecao_aplicar(body: dict = Body(default={}),
                                     user: dict = Depends(require_permission("fontes_dados.configurar"))):
    try:
        alvo = int(body.get("intervaloS"))
    except (TypeError, ValueError):
        raise HTTPException(400, "Informe intervaloS (segundos, inteiro >= 30).")
    proj = brapi_budget.projecao(alvo, brapi_budget._universo_n())
    if not body.get("aplicar"):
        return {"vigenteS": brapi_budget.spot_intervalo_s(), "projecao": proj, "aplicado": False}
    anterior = brapi_budget.spot_intervalo_s()
    vigente = brapi_budget.set_spot_intervalo(alvo)
    # ADR-013: primeira rota migrada para o audit log — já era admin-gated e
    # já escrevia estado em runtime, sem nenhum registro de quem mudou o quê.
    audit.record(_conn, user["id"], "brapi_spot_intervalo", None, "intervaloS", anterior, vigente)
    return {"vigenteS": vigente, "projecao": proj, "aplicado": True}


# 24-15 (pedido do Alex, 2026-09-11) — os três tetos da aba Opções, no MESMO
# desenho do intervalo de spot logo acima: GET mostra, POST sem
# `{"aplicar": true}` é PRÉVIA, e toda escrita vira `audit.record`.
#
# A permissão é `fontes_dados.configurar`, a mesma do orçamento brapi: isto é
# teto de consumo de FONTE DE DADOS, não governança de IA. Criar uma permissão
# nova obrigaria a mexer nos grupos do ADR-013 e nos testes de bootstrap sem
# nenhum ganho de granularidade real.
#
# A rota mora aqui e não em `options_mcp_api.py` de propósito: ela CONFIGURA o
# cap, não consome o serviço. Sob o prefixo `/api/options/mcp` ela precisaria
# passar por `_cap_check` (guardião IV), o que é o contrário do que ela é —
# ajustar um teto não pode gastar o teto.
_CAMPOS_COTA_OPCOES = {
    "cotaUsuarioDia": options_mcp_api.set_cota_usuario_dia,
    "rateMin": options_mcp_api.set_rate_min,
    "cotaGlobalDia": options_mcp_api.set_cota_global_dia,
}

# O teto real é do SERVIÇO e é compartilhado por toda a base. Aceitar sem
# avisar deixaria o admin achar que subiu um teto que não subiu; recusar
# fingiria que o Boris manda no que não manda.
_AVISO_ACIMA_DO_TETO_DO_SERVICO = (
    "Acima do teto do serviço: o contrato do MCP é de 2.000 chamadas/dia para "
    "TODA a base do Boris somada, e quem o controla é o serviço, não o Boris. "
    "Um limite acima disso não aumenta o que o serviço entrega — só faz o "
    "freio do Boris parar de agir antes dele, e a recusa passa a vir do "
    "próprio serviço."
)


def _cota_opcoes_pedidos(body: dict) -> dict:
    """Valida ANTES de aplicar qualquer coisa — tudo-ou-nada. Validar campo a
    campo enquanto aplica deixaria metade da mudança de pé, e o admin não
    teria como saber qual metade."""
    pedidos = {}
    for nome in _CAMPOS_COTA_OPCOES:
        if body.get(nome) is None:
            continue
        bruto = body[nome]
        if isinstance(bruto, bool):
            raise HTTPException(400, f"{nome}: informe um inteiro >= 1.")
        try:
            v = int(bruto)
        except (TypeError, ValueError):
            raise HTTPException(400, f"{nome}: informe um inteiro >= 1.")
        if v < 1:
            # Zero aqui não é "limite baixo", é o freio desligado.
            raise HTTPException(400, f"{nome}: o mínimo é 1 (zero desligaria o limite).")
        pedidos[nome] = v
    if not pedidos:
        raise HTTPException(400, "Informe ao menos um limite: cotaUsuarioDia, rateMin ou cotaGlobalDia.")
    return pedidos


@app.get("/api/obs/opcoes/cota")
async def obs_opcoes_cota(user: dict = Depends(require_permission("fontes_dados.configurar"))):
    return {
        "limites": options_mcp_api.limites(),
        # O consumo REAL de hoje, no mesmo balde que o cap conta. Sem ele o
        # admin decide no escuro — que é o estado que este plano encerra.
        "consumoGlobalHoje": options_mcp_api.consumo_global_hoje(),
    }


@app.post("/api/obs/opcoes/cota")
async def obs_opcoes_cota_aplicar(body: dict = Body(default={}),
                                  user: dict = Depends(require_permission("fontes_dados.configurar"))):
    pedidos = _cota_opcoes_pedidos(body)
    antes = options_mcp_api.limites()
    mudancas = [{"campo": nome, "de": antes[nome]["valor"], "para": v}
                for nome, v in pedidos.items() if antes[nome]["valor"] != v]
    aviso = _AVISO_ACIMA_DO_TETO_DO_SERVICO if any(
        v > options_mcp_api.TETO_SERVICO_DIA
        for nome, v in pedidos.items() if nome in options_mcp_api.LIMITES_POR_DIA
    ) else None

    if not body.get("aplicar"):
        return {"limites": antes, "mudancas": mudancas, "aplicado": False, "aviso": aviso}

    for nome, v in pedidos.items():
        anterior = antes[nome]["valor"]
        vigente = _CAMPOS_COTA_OPCOES[nome](v)
        if vigente != anterior:
            # UM registro por campo: a auditoria responde "quem mudou o quê",
            # e um agregado não responde.
            audit.record(_conn, user["id"], options_mcp_api.ENTIDADE_COTA, None,
                         nome, anterior, vigente)
    return {"limites": options_mcp_api.limites(), "mudancas": mudancas,
            "aplicado": True, "aviso": aviso}


# qa/47 (Fase 1 — infra só, sem client SDK/dashboard): ingest genérico de
# eventos de comportamento. Rate limit reusa metering.py com uma SEÇÃO
# própria (não mistura com a cota de IA gerenciada). 429 (não 402: não é
# "cota paga", é proteção contra flood) — a mensagem de metering.check é
# específica de IA, por isso não é repassada ao chamador aqui.
#
# 25-01: as três seções viram CONSTANTES em vez de literais repetidos em duas
# chamadas. Os dois nomes antigos NÃO podem mudar de valor — já há contador
# gravado no kv sob eles, e renomear perderia o histórico de quem usa o app.
ANALYTICS_SECTION = "analyticsEvents"              # diário, por conta (rate limit)
ANALYTICS_GLOBAL_SECTION = "analyticsEventsGlobal"  # diário, global (qa/42)
# 25-01 — o achado: até aqui a rota chamava `metering.consume` SEM
# `month_section`, e o default do módulo é `MONTH_SECTION = "aiUsageMonth"`,
# que é EXATAMENTE o ledger que `plan.can_analyze` lê pelo `month_used` (o cap
# comercial de 30 análises/mês do PLAN_FREE, ADR-010). Como o `custo` aqui é
# `result["accepted"]` — o tamanho do LOTE, e o cliente envia em lotes de até
# 50 (`web/src/analytics.js`) — cada sessão de uso do app descontava dezenas
# de "análises" de quem não tinha pedido nenhuma. Medido no banco local antes
# da correção: as três contas com ledger no mês tinham `count` exatamente
# igual ao número de eventos de telemetria ingeridos. Telemetria tem ledger
# mensal PRÓPRIO — contar continua, misturar não.
ANALYTICS_MONTH_SECTION = "analyticsEventsMonth"


def _analytics_quota_dia() -> int:
    return int(os.environ.get("B3_ANALYTICS_QUOTA_DIA") or 5000)


def _analytics_rate_min() -> int:
    return int(os.environ.get("B3_ANALYTICS_RATE_MIN") or 30)


@app.post("/api/analytics/events")
async def analytics_events(body: dict = Body(default={}), user: dict = Depends(require_user)):
    events = body.get("events")
    ok, _reason = metering.check(
        _conn, user["id"], quota=_analytics_quota_dia(), rate_per_min=_analytics_rate_min(),
        custo=len(events) if isinstance(events, list) else 1,
        section=ANALYTICS_SECTION, global_section=ANALYTICS_GLOBAL_SECTION,
    )
    if not ok:
        raise HTTPException(429, "Limite de envio de eventos de analytics excedido. Tente novamente mais tarde.")
    try:
        result = analytics.ingest(_analytics_conn, user["id"], events)
    except ValueError as e:
        obslog.log("analytics", f"ingest rejeitado (uid={user['id'][:8]}…): {e}", level="warn")
        raise HTTPException(400, str(e))
    metering.consume(_conn, user["id"], custo=result["accepted"],
                     section=ANALYTICS_SECTION, global_section=ANALYTICS_GLOBAL_SECTION,
                     month_section=ANALYTICS_MONTH_SECTION)
    return result


@app.get("/api/analytics/summary")
async def analytics_summary(dias: int = 30, passos: Optional[str] = None,
                            user: dict = Depends(require_permission("observabilidade.ver"))):
    lista_passos = [p.strip() for p in passos.split(",") if p.strip()] if passos else None
    return {
        "adocaoPorFeature": analytics.adocao_por_feature(_analytics_conn, dias=dias),
        "funil": analytics.funil(_analytics_conn, lista_passos, dias=dias),
        "shownVsDismissed": analytics.shown_vs_dismissed(_analytics_conn, dias=dias),
        # ADR-012 (Fase 2): série diária por evento — habilita o gráfico de
        # tendência no portal. Direto de analytics_daily (persistido).
        "serieDiariaPorEvento": analytics.serie_diaria_por_evento(_analytics_conn, dias=dias),
    }


# ADR-012 (Fase 1): agregado cross-usuário de "Eficiência da IA" (mesmo motor
# de analysis_outcomes.compute_stats que já roda por-usuário em
# /api/analysis-outcomes/stats) pro portal admin. Recomputado 1x/dia pelo
# hook do scheduler (analysis_outcomes.maybe_run, cache_conn=_analytics_conn)
# — o GET só lê o cache. Cold-start (cache ainda não rodou 1x, ex. logo após
# o deploy desta feature): calcula uma vez na hora em vez de deixar o admin
# com tela vazia até a próxima passada diária.
@app.get("/api/analytics/ia-eficiencia")
async def analytics_ia_eficiencia(user: dict = Depends(require_permission("operador_ia.ver"))):
    cached = analytics.get_cache(_analytics_conn, "ia_eficiencia")
    if cached is None:
        analytics.set_cache(_analytics_conn, "ia_eficiencia", analysis_outcomes.compute_stats_all_users(_conn))
        cached = analytics.get_cache(_analytics_conn, "ia_eficiencia")
    return {**cached["value"], "computedAt": cached["computedAt"]}


# ADR-012 (Fase 3): eficiência das operações automáticas (origem manual ×
# automatico × sistema) + correlação com as análises que a IA registrou (via
# snapshotId). Mesmo padrão de cache diário de ia-eficiencia — o hook do
# scheduler (automacao.maybe_refresh_cache) recomputa 1x/dia; cold-start
# calcula uma vez na hora.
@app.get("/api/analytics/automacao")
async def analytics_automacao(user: dict = Depends(require_permission("execucao_automatica.ver"))):
    resumo = analytics.get_cache(_analytics_conn, "automacao_resumo")
    correlacao = analytics.get_cache(_analytics_conn, "automacao_correlacao")
    if resumo is None or correlacao is None:
        analytics.set_cache(_analytics_conn, "automacao_resumo", automacao.resumo_por_origem(_conn))
        analytics.set_cache(_analytics_conn, "automacao_correlacao", automacao.correlacao_analise_operacao(_conn))
        resumo = analytics.get_cache(_analytics_conn, "automacao_resumo")
        correlacao = analytics.get_cache(_analytics_conn, "automacao_correlacao")
    return {**resumo["value"], "correlacaoAnaliseOperacao": correlacao["value"], "computedAt": resumo["computedAt"]}


# ADR-012 (Fase 4): série diária dos campos hoje só em memória (custo de IA,
# orçamento brapi, cache de candles, falhas de push, duração do radar) — o
# que habilita gráfico de tendência em Visão Geral/Custos. Leitura direta
# (sem cache: índice PRIMARY KEY(day,metric) já torna o SELECT barato) —
# quem grava é o hook diário do scheduler (agent._maybe_registrar_metricas_diarias).
@app.get("/api/analytics/tendencias")
async def analytics_tendencias(dias: int = 30, user: dict = Depends(require_permission("observabilidade.ver"))):
    return analytics.series_metricas(_analytics_conn, dias=dias)


# Fase 51 (ENG-12, D-19/D-20): engajamento do card "Seu dia na bolsa" — só
# agregados, sem meta/alerta. Cache curto no admin_cache (padrão vizinho).
@app.get("/api/analytics/engajamento")
async def analytics_engajamento(dias: int = 28, user: dict = Depends(require_permission("observabilidade.ver"))):
    dias = max(7, min(90, dias))
    key = f"engajamento_fechamento_{dias}"
    cached = analytics.get_cache(_analytics_conn, key)
    if cached is not None:
        try:
            idade = (datetime.now(timezone.utc) - datetime.fromisoformat(cached["computedAt"])).total_seconds()
        except Exception:
            idade = None
        if idade is not None and idade < 600:
            return {**cached["value"], "computedAt": cached["computedAt"]}
    analytics.set_cache(_analytics_conn, key, analytics.engajamento_fechamento(_analytics_conn, dias=dias))
    cached = analytics.get_cache(_analytics_conn, key)
    return {**cached["value"], "computedAt": cached["computedAt"]}


# F5 (2026-08-02, decisão do Alex: v1 SÓ VER — sem ação nenhuma). Painel que
# junta o que já existia espalhado (uso de IA, usuários cadastrados, saúde
# do agente) num lugar só.
@app.get("/api/admin/summary")
async def admin_summary(user: dict = Depends(require_permission("observabilidade.ver"))):
    usuarios = db.list_users(_conn)
    return {
        "usuarios": usuarios,
        "totalUsuarios": len(usuarios),
        "usoIA": _usage_snapshot(),
        "agente": agent_mod.status_snapshot(_conn),
        "gate": {
            "hostsFechados": sorted(_GATED_HOSTS),
            "ativo": bool(_GATED_HOSTS),
        },
    }


# ===========================================================================
# ADR-013 — central de administração (web-admin/ deixa de ser SÓ VER). Cada
# rota de ESCRITA grava uma linha em admin_audit_log, sem exceção "por
# enquanto" (restrição do ADR). `apiKey`/`baseUrl` da IA gerenciada NUNCA
# entram aqui — seguem só em env (segredo).
# ===========================================================================
_CONFIG_IA_CAMPOS = ("llmProvider", "llmModel", "llmDailyQuota", "llmRatePerMin", "llmGlobalDailyCap",
                     "llmAlertaGastoPct", "llmAlertaJanelaDias")  # FIX-C38 (fase 5): alerta preventivo
_LLM_PROVIDERS_VALIDOS = ("openai", "anthropic", "google", "local")
# FIX-C38 (fase 5): os 2 campos novos do alerta preventivo de gasto exigem
# número > 0 quando presentes (vazio continua limpando o override, igual aos
# demais campos) — rótulo por campo pra mensagem 400 nomear o que falhou.
_CONFIG_IA_CAMPOS_NUMERICOS_POSITIVOS = {
    "llmAlertaGastoPct": "Limiar de alerta de gasto",
    "llmAlertaJanelaDias": "Janela do alerta de gasto",
}


@app.get("/api/admin/config/ia")
async def admin_config_ia_get(user: dict = Depends(require_permission("llm.configurar"))):
    return {campo: db.admin_config_get(_conn, campo) for campo in _CONFIG_IA_CAMPOS}


@app.put("/api/admin/config/ia")
async def admin_config_ia_put(body: dict = Body(default={}), user: dict = Depends(require_permission("llm.configurar"))):
    """Achados de revisão corrigidos aqui:
    - `llmProvider` só era validado contra a whitelist quando havia `baseUrl`
      (managed.py) — um provider inválido digitado aqui quebrava a IA
      gerenciada pra todo mundo, em silêncio. Valida ANTES de gravar.
    - Não havia como limpar um override (campo vazio era omitido do body,
      nunca chegava a apagar nada). `null`/`""` agora significa "reverter
      pro env" — `db.admin_config_delete`."""
    body = body or {}
    provider = body.get("llmProvider")
    if provider not in (None, "") and provider not in _LLM_PROVIDERS_VALIDOS:
        raise HTTPException(400, "Provider inválido — use um de: " + ", ".join(_LLM_PROVIDERS_VALIDOS) + " (ou vazio para limpar o override).")
    # FIX-C38 (fase 5): valida ANTES de gravar — vazio segue limpando o
    # override (mesma semântica dos demais campos); valor presente tem de
    # converter para número > 0, senão o alerta fica configurado com um
    # limiar/janela inválido e nunca dispara em silêncio.
    for campo, rotulo in _CONFIG_IA_CAMPOS_NUMERICOS_POSITIVOS.items():
        bruto = body.get(campo)
        if campo not in body or bruto in (None, ""):
            continue
        try:
            numero = float(bruto)
        except (TypeError, ValueError):
            numero = None
        if numero is None or numero <= 0:
            raise HTTPException(400, f"{rotulo}: use um número maior que zero (ou vazio para desligar o alerta).")
    alterado = {}
    for campo in _CONFIG_IA_CAMPOS:
        if campo not in body:
            continue
        anterior = db.admin_config_get(_conn, campo)
        bruto = body[campo]
        if campo in _CONFIG_IA_CAMPOS_NUMERICOS_POSITIVOS and bruto not in (None, ""):
            numero = float(bruto)
            # janela em dias fica inteira no payload (7, não 7.0); o limiar
            # de gasto (%) preserva casas decimais quando o admin digitar
            bruto = int(numero) if campo == "llmAlertaJanelaDias" else numero
        novo = None if bruto in (None, "") else bruto
        if anterior == novo:
            continue
        if novo is None:
            db.admin_config_delete(_conn, campo)
        else:
            db.admin_config_set(_conn, campo, novo, updated_by=user["id"])
        audit.record(_conn, user["id"], "config_ia", None, campo, anterior, novo)
        alterado[campo] = novo
    if alterado:
        managed.reset_cache()
    return {"ok": True, "alterado": alterado, "vigente": {c: db.admin_config_get(_conn, c) for c in _CONFIG_IA_CAMPOS}}


@app.get("/api/admin/agent/kill-switch")
async def admin_kill_switch_get(user: dict = Depends(require_permission("execucao_automatica.ver"))):
    # C-37 (REPORT-01) / D-04 (03-CONTEXT.md): a duração é best-effort a
    # partir do audit log — `desde` vem `None` quando não rastreável
    # (ativação por env var `B3_AGENT_KILL`, sem registro de auditoria).
    # `rastreavel` só é True quando `on` E `desde` existem — nunca afirmamos
    # uma duração que não conseguimos provar.
    on = agent_mod.kill_switch_on()
    desde = agent_mod.kill_switch_ligado_desde(_conn) if on else None
    horas = None
    if desde is not None:
        try:
            from datetime import timezone as _tz
            momento = datetime.fromisoformat(desde)
            if momento.tzinfo is None:
                momento = momento.replace(tzinfo=_tz.utc)
            horas = int((datetime.now(_tz.utc) - momento).total_seconds() // 3600)
        except Exception:  # noqa: BLE001 — parse ruim nunca derruba a rota
            horas = None
    return {"on": on, "desde": desde, "horas": horas, "rastreavel": bool(on and desde)}


@app.put("/api/admin/agent/kill-switch")
async def admin_kill_switch_put(body: dict = Body(default={}), user: dict = Depends(require_permission("execucao_automatica.controlar"))):
    anterior = agent_mod.kill_switch_on()
    novo = bool((body or {}).get("on"))
    agent_mod.set_kill_switch(novo, actor=user["id"])
    if anterior != novo:
        audit.record(_conn, user["id"], "agent_kill_switch", None, "on", anterior, novo)
    return {"on": novo}


# C-35 (REPORT-01): par de rotas irmão do kill-switch do agente acima —
# adjacência deliberada (os dois interruptores lidos juntos). MESMAS
# permissões (`execucao_automatica.ver`/`.controlar`) — nenhuma permissão
# nova é criada; o 2º interruptor entra no grupo que já existia.
@app.get("/api/admin/timing-watch/kill-switch")
async def admin_timing_watch_kill_switch_get(user: dict = Depends(require_permission("execucao_automatica.ver"))):
    return {"on": timing_watch.kill_switch_on()}


@app.put("/api/admin/timing-watch/kill-switch")
async def admin_timing_watch_kill_switch_put(body: dict = Body(default={}), user: dict = Depends(require_permission("execucao_automatica.controlar"))):
    anterior = timing_watch.kill_switch_on()
    novo = bool((body or {}).get("on"))
    timing_watch.set_kill_switch(novo, actor=user["id"])
    if anterior != novo:
        audit.record(_conn, user["id"], "timing_watch_kill_switch", None, "on", anterior, novo)
    return {"on": novo}


@app.get("/api/admin/prompts")
async def admin_prompts_get(user: dict = Depends(require_permission("prompts.editar"))):
    """Para cada chave: o texto ATIVO (override do admin, se houver — senão o
    default de código), se há override, e o default de código puro (para a
    UI mostrar "diff contra o padrão")."""
    codigo = defaults.default_llm_prompts()
    overrides = db.prompt_override_get_all(_conn)
    return {
        chave: {
            "ativo": overrides.get(chave, texto_codigo),
            "temOverride": chave in overrides,
            "codigoDefault": texto_codigo,
        }
        for chave, texto_codigo in codigo.items()
    }


@app.put("/api/admin/prompts/{chave}")
async def admin_prompts_put(chave: str, body: dict = Body(default={}), user: dict = Depends(require_permission("prompts.editar"))):
    """Publica um novo default GLOBAL para `chave`. NUNCA sobrescreve a edição
    PESSOAL de um usuário (`PUT /api/llm-prompts`) — essa sempre tem
    prioridade; ver `defaults.publicar_override_admin`/`store._eh_default_antigo`."""
    novo_texto = (body or {}).get("texto")
    if not isinstance(novo_texto, str) or not novo_texto.strip():
        raise HTTPException(400, "Informe o campo 'texto' (não vazio).")
    anterior = db.prompt_override_get(_conn, chave) or defaults.default_llm_prompts().get(chave)
    try:
        defaults.publicar_override_admin(_conn, chave, novo_texto, user["id"])
    except ValueError as e:
        raise HTTPException(400, str(e))
    audit.record(_conn, user["id"], "prompt_default", chave, "texto", anterior, novo_texto)
    return {"ok": True, "chave": chave}


def _planos_disponiveis() -> list:
    """Ids de plano na ordem comercial, direto de `plan.py` — fonte ÚNICA.

    Uma lista literal aqui (ou na UI) seria a segunda cópia, e ela não
    acompanharia o dia em que existir um terceiro plano. O `+ [...]` no fim
    cobre o caso de alguém acrescentar um plano a `PLANOS_POR_ID` e esquecer
    `_ORDEM_PLANO`: some da ordenação, não do painel."""
    ordenados = [p for p in plan._ORDEM_PLANO if p in plan.PLANOS_POR_ID]
    return ordenados + [p for p in plan.PLANOS_POR_ID if p not in ordenados]


@app.get("/api/admin/users")
async def admin_users_get(user: dict = Depends(require_permission("usuarios.gerenciar"))):
    # `plan` já vem de `db.list_users` (está em `_USER_COLS`, com default
    # 'free' em `_user_row`) — não se acrescenta aqui. `planosDisponiveis` é
    # o par comercial de `gruposDisponiveis`: a UI recebe os ids do backend
    # em vez de escrevê-los (2026-09-12).
    usuarios = db.list_users(_conn)
    for u in usuarios:
        u["roles"] = rbac.roles_for_user(_conn, u["id"])
    return {
        "usuarios": usuarios,
        # `gruposDisponiveis` é a lista do que o portal renderiza como TOGGLE
        # (um botão por papel, conceder/revogar). `owner` NÃO entra nela, por
        # desenho (25-02, D1): ali ele viraria um botão que sempre toma 403.
        "gruposDisponiveis": sorted(rbac.GRUPOS) + [rbac.ROLE_ADMIN],
        # ...e entra AQUI, para a UI mostrar o papel como ESTADO. Sumir com
        # ele da tela seria pior que o botão inútil: o admin olharia a conta do
        # dono e concluiria que ela não tem o papel. A lista é do backend
        # porque a regra é do backend — um literal "owner" no portal seria a
        # segunda cópia dela (25-02, 2026-09-12).
        "papeisIrrevogaveis": [rbac.OWNER],
        "planosDisponiveis": _planos_disponiveis(),
    }


@app.post("/api/admin/users/{user_id}/roles")
async def admin_users_roles_post(user_id: str, body: dict = Body(default={}), user: dict = Depends(require_permission("usuarios.gerenciar"))):
    """`acao`: 'conceder' | 'revogar'. Só papel de GOVERNANÇA.

    Esta docstring dizia "Sem override de plano nesta rodada (decisão do Alex,
    ADR-013)". **A decisão mudou em 2026-09-12**, a pedido do Alex: o override
    existe agora na rota irmã `POST /api/admin/users/{user_id}/plan`. O motivo
    original de separar continua valendo, e é justamente por isso que são DUAS
    rotas — papel de governança (aqui) e plano comercial (ADR-010, lá) são
    eixos independentes: um admin pode nunca ser `pro`, e um `pro` não ganha
    permissão administrativa nenhuma por pagar."""
    role = str((body or {}).get("role") or "")
    acao = str((body or {}).get("acao") or "conceder")
    if not db.get_user_by_id(_conn, user_id):
        raise HTTPException(404, "Usuário não encontrado.")
    anterior = rbac.roles_for_user(_conn, user_id)
    if acao == "revogar":
        # 25-02 (D1, 2026-09-12): este ramo não tinha verificação NENHUMA —
        # era `DELETE` direto. Agora a recusa do `owner` vem da função de
        # domínio e vira 403 com a razão (403 e não 400: o papel existe e o
        # pedido está bem formado; o que falta é autorização para o efeito).
        # Esta é a 1ª camada da defesa em profundidade; a 2ª é a reconciliação
        # em `rbac.ensure_bootstrap_role`.
        try:
            rbac.revoke_role(_conn, user_id, role)
        except rbac.PapelIrrevogavel as e:
            raise HTTPException(403, str(e))
    else:
        # Escalação de privilégio: "usuarios.gerenciar" concede QUALQUER papel
        # (inclusive role_admin, o bootstrap com todas as permissões) — sem
        # este freio, um titular só do grupo "usuarios" vira admin total de
        # si mesmo ou de terceiros. Só quem já É role_admin pode conceder
        # role_admin.
        papeis_do_ator = rbac.roles_for_user(_conn, user["id"])
        if role == rbac.ROLE_ADMIN and rbac.ROLE_ADMIN not in papeis_do_ator:
            raise HTTPException(403, "Só um administrador (role_admin) pode conceder o papel role_admin.")
        # 25-02 (D1): o MESMO freio, um degrau acima. `role_admin` distribui
        # qualquer grupo, mas não a âncora do dono do produto — senão `owner`
        # viraria mais um papel que todo admin reparte, e a permanência dele
        # (irrevogável) o tornaria pior que o role_admin: entra e não sai.
        if role == rbac.OWNER and rbac.OWNER not in papeis_do_ator:
            raise HTTPException(403, "Só o owner pode conceder o papel owner.")
        try:
            rbac.grant_role(_conn, user_id, role, granted_by=user["id"])
        except ValueError as e:
            raise HTTPException(400, str(e))
    novo = rbac.roles_for_user(_conn, user_id)
    audit.record(_conn, user["id"], "user_role", user_id, "roles", anterior, novo)
    return {"ok": True, "userId": user_id, "roles": novo}


@app.post("/api/admin/users/{user_id}/plan")
async def admin_users_plan_post(user_id: str, body: dict = Body(default={}), user: dict = Depends(require_permission("usuarios.gerenciar"))):
    """Eixo COMERCIAL da conta (ADR-010), separado do eixo de governança que a
    rota de papéis controla. `pro` era, até 2026-09-12, alcançável só por
    edição direta no SQLite do container (`scripts/plano-da-conta.sh`) — porta
    que serve para a conta do dono e não escala para além dela.

    Mudar o PRÓPRIO plano é permitido e fica auditado: quem tem
    `usuarios.gerenciar` já pode conceder a si mesmo qualquer papel de
    governança pela rota acima, e o registro com o nome de quem clicou é a
    mitigação que o ADR-013 escolheu para essa classe. Um freio só aqui seria
    assimétrico com o que existe ao lado.

    Nada disto passa por `plan.requires_subscription` — esse gate é hook do
    futuro (validar recibo de loja server-side) e continua intocado."""
    alvo = db.get_user_by_id(_conn, user_id)
    if not alvo:
        raise HTTPException(404, "Usuário não encontrado.")
    novo = (body or {}).get("plano")
    # O backend recusa, não só a UI: a tela não é o único cliente possível
    # desta rota, e `users.plan` decide cota de análises e de watchlist.
    if not isinstance(novo, str) or novo not in plan.PLANOS_POR_ID:
        raise HTTPException(400, "Plano inválido. Aceitos: " + ", ".join(_planos_disponiveis()) + ".")
    anterior = alvo.get("plan") or "free"
    db.set_user_plan(_conn, user_id, novo)
    audit.record(_conn, user["id"], "user_plan", user_id, "plan", anterior, novo)
    return {"ok": True, "userId": user_id, "plano": novo}


# ---------------------------------------------------------------------------
# 25-05 (Fase 4 do `.planning/phases/25-planos-comerciais/25-CONTEXT.md`) — o
# módulo de PLANOS do portal. Até aqui os cinco limites do catálogo (25-03) já
# decidiam de verdade (25-04) e só eram configuráveis editando o kv à mão.
#
# A UI não escreve NENHUMA lista: planos, limites, rótulos e funções saem
# daqui. O que este bloco acrescenta ao que `plan.py` declara é a metade que
# só existe no CHAMADOR — quem decide o número quando o plano não decide.
# Essa é a leitura que o 25-04 registrou como pendente: `origem: "default"`
# num limite de PLANO não é "ninguém configurou nada", é "quem manda aqui é o
# resolvedor GLOBAL" (o card vizinho do portal, ou a env dele).
#
# `_META_LIMITES`: (chave, rótulo, ajuda, rótulo do CARD que decide o global).
# O 4º campo é o nome do card do portal quando existe um; `None` ali NÃO quer
# dizer "sem resolvedor global" (ver `_resolvedor_global`) — quer dizer "não há
# card; quem manda é a env, ou o próprio default do catálogo".
# ---------------------------------------------------------------------------
_META_LIMITES = (
    ("max_watchlist", "Ativos na watchlist",
     "quantos ativos a conta pode acompanhar ao mesmo tempo", None),
    ("max_analyses_per_month", "Análises de IA por mês",
     "o cap COMERCIAL do mês — é ele que produz o 402 do plano", None),
    ("ia_gerenciada_dia", "IA gerenciada por dia",
     "chamadas à chave do servidor que UMA conta pode fazer por dia",
     "Mudança de LLM"),
    ("opcoes_chamadas_dia", "Chamadas da aba Opções por dia",
     "chamadas ao serviço MCP que UMA conta pode fazer por dia",
     "Cota da aba Opções (aba Fontes de dados)"),
    ("assistente_brl_dia", "Teto do assistente (R$/dia)",
     "quanto o assistente pode custar por dia para UMA conta", None),
)
_META_POR_CHAVE = {chave: (rotulo, ajuda, card)
                   for chave, rotulo, ajuda, card in _META_LIMITES}

ENTIDADE_PLANO_CONFIG = "plano_config"

# D2 NÃO migrou (decisão do Alex no 25-04): `funcoes_do_plano` declara a função
# e NINGUÉM a lê — quem controla o acesso continua sendo o RBAC. A tela mostra
# a função; esta nota impede a leitura errada de que o plano já a libera.
_NOTAS_DE_FUNCAO = {
    "opcoes.criar_setup": (
        "Governança ainda controla este acesso — RBAC (permissão "
        "`opcoes.criar_setup`), não o plano. A migração (D2) segue pendente "
        "por decisão do Alex no 25-04: liberar por plano AMPLIARIA o acesso ao "
        "armazém compartilhado do serviço MCP, que tem teto de 2.000 "
        "chamadas/dia para a base inteira."
    ),
}


def _resolvedor_global(chave: str):
    """A função de HOJE que decide o limite quando o plano não decide — a
    mesma que `_limite_do_plano` recebe como `global_fn` nos call sites reais.
    Uma segunda lista de bindings divergiria da primeira; esta existe porque o
    painel precisa mostrar o número EFETIVO, e ele é o conciliado, não o do
    catálogo."""
    if chave == "ia_gerenciada_dia":
        return managed.daily_quota
    if chave == "opcoes_chamadas_dia":
        return options_mcp_api.cota_usuario_dia
    if chave == "assistente_brl_dia":
        from . import assistente as assist
        return assist.teto_dia_brl
    return None


def _plano_config_payload() -> dict:
    """Tudo que o card precisa: os ids de plano, os metadados de cada limite,
    o valor vigente por plano (com origem, quem decide e o EFETIVO) e as
    funções de produto."""
    planos = _planos_disponiveis()
    config = {}
    for pid in planos:
        atual = {}
        for chave, info in plan.limites_do_plano(pid).items():
            atual[chave] = {
                **info,
                # A resposta a "este número é do plano ou do global?" — a mesma
                # pergunta que `_e_limite_por_plano` responde para o gate.
                "decide": "plano" if _e_limite_por_plano(chave, info["origem"]) else "global",
                # ...e o número que de fato barra. Quando `decide == "global"`,
                # ele pode divergir do `valor` do catálogo: é o que o admin
                # precisa ver para não decidir no escuro.
                "efetivo": _limite_do_plano(None, chave, _resolvedor_global(chave),
                                            plano=plan.PLANOS_POR_ID[pid]),
            }
        config[pid] = atual
    limites = []
    for chave, _sufixo, _molde, _tipo, _padroes in plan.LIMITES_DE_PLANO:
        # Itera o CATÁLOGO, não os metadados: um ponto de controle novo aparece
        # no painel com o nome interno em vez de sumir dele. Há guardião
        # exigindo rótulo próprio, para a decisão ser consciente.
        rotulo, ajuda, card = _META_POR_CHAVE.get(chave, (chave, "", None))
        limites.append({
            "chave": chave,
            "rotulo": rotulo,
            "ajuda": ajuda,
            "tipo": config[planos[0]][chave]["tipo"],
            "global": ({"rotulo": card, "env": plan.env_key(planos[0], chave)}
                       if _resolvedor_global(chave) is not None else None),
        })
    return {
        "planos": planos,
        "limites": limites,
        "config": config,
        "funcoes": {pid: sorted(plan.funcoes_do_plano(pid)) for pid in planos},
        "notasDeFuncao": _NOTAS_DE_FUNCAO,
        # A palavra que representa "sem limite" fora do Python — a UI a recebe
        # em vez de escrever "ilimitado" por conta própria.
        "textoSemLimite": plan.TXT_SEM_LIMITE,
    }


def _plano_config_pedidos(body: dict) -> tuple:
    """Valida TUDO antes de aplicar qualquer coisa — tudo-ou-nada, mesma
    disciplina de `_cota_opcoes_pedidos`: metade da mudança de pé deixa o admin
    sem saber qual metade.

    Devolve `(plano, {chave: (valor, restaurar)})`. As três entradas possíveis
    são diferentes de propósito:

      · chave OMITIDA      → não mexer (mesmo contrato do card de cota);
      · `null` EXPLÍCITO   → voltar ao padrão (grava o sentinela);
      · `"ilimitado"`      → sem limite, que é CONFIGURAÇÃO do plano e vence o
                             resolvedor global. O oposto de voltar ao padrão.
    """
    body = body or {}
    plano = body.get("plano")
    if not isinstance(plano, str) or plano not in plan.PLANOS_POR_ID:
        raise HTTPException(400, "Plano inválido. Aceitos: " + ", ".join(_planos_disponiveis()) + ".")
    limites = body.get("limites")
    if limites is None:
        limites = {}
    if not isinstance(limites, dict):
        raise HTTPException(400, "`limites` deve ser um objeto {chave: valor}.")
    catalogo = {chave: ("inteiro" if tipo is int else "número decimal")
                for chave, _s, _m, tipo, _p in plan.LIMITES_DE_PLANO}
    pedidos = {}
    for chave, bruto in limites.items():
        if chave not in catalogo:
            raise HTTPException(400, f"Limite desconhecido: {chave}. Aceitos: "
                                     + ", ".join(catalogo) + ".")
        if bruto is None:
            pedidos[chave] = (None, True)
            continue
        try:
            pedidos[chave] = (plan.coerce_limite(chave, bruto), False)
        except ValueError:
            raise HTTPException(400, f"{chave}: informe um {catalogo[chave]} >= 0, "
                                     f"`{plan.TXT_SEM_LIMITE}` para sem limite, ou "
                                     f"null para voltar ao padrão.")
    if not pedidos:
        raise HTTPException(400, "Informe ao menos um limite em `limites`.")
    return plano, pedidos


@app.get("/api/admin/planos")
async def admin_planos_get(user: dict = Depends(require_permission("usuarios.gerenciar"))):
    return _plano_config_payload()


@app.post("/api/admin/planos")
async def admin_planos_post(body: dict = Body(default={}),
                            user: dict = Depends(require_permission("usuarios.gerenciar"))):
    """Sem `aplicar: true`, é PRÉVIA: valida e devolve o que mudaria, sem
    gravar nada. O par simular/aplicar é a confirmação da casa (nada de
    `window.confirm` no portal para esta classe de decisão).

    A auditoria é por CAMPO alterado — um agregado não responde "quem mudou o
    quê" —, e o que conta como alteração é o par `(valor, origem)`, não só o
    número: restaurar um limite gravado em 10 quando o padrão também é 10
    devolve o mesmo 10, mas QUEM DECIDE mudou, e essa escrita não pode ficar
    sem registro."""
    plano, pedidos = _plano_config_pedidos(body)
    antes = plan.limites_do_plano(plano)

    mudancas = []
    for chave, (valor, restaurar) in pedidos.items():
        de = (antes[chave]["valor"], antes[chave]["origem"])
        para = plan.valor_sem_painel(plano, chave) if restaurar else (valor, "kv")
        if de != para:
            mudancas.append({"plano": plano, "campo": chave,
                             "de": de[0], "para": para[0],
                             "origemDe": de[1], "origemPara": para[1],
                             "restaurar": restaurar})

    if not body.get("aplicar"):
        return {"plano": plano, **_plano_config_payload(),
                "mudancas": mudancas, "aplicado": False}

    for chave, (valor, restaurar) in pedidos.items():
        anterior = {"valor": antes[chave]["valor"], "origem": antes[chave]["origem"]}
        if restaurar:
            plan.restaurar_padrao_do_plano(plano, chave)
        else:
            plan.set_limite_do_plano(plano, chave, valor)
        vigente = plan.limites_do_plano(plano)[chave]
        novo = {"valor": vigente["valor"], "origem": vigente["origem"]}
        if novo != anterior:
            audit.record(_conn, user["id"], ENTIDADE_PLANO_CONFIG, plano, chave, anterior, novo)
    return {"plano": plano, **_plano_config_payload(),
            "mudancas": mudancas, "aplicado": True}


@app.get("/api/admin/audit")
async def admin_audit_get(n: int = 200, user: dict = Depends(require_any_admin_permission())):
    # ADR-013: "filtrado ao que a pessoa administra" — ver mapeamento e
    # critério em rbac.ENTIDADES_POR_PERMISSAO. role_admin vê tudo porque a
    # união das próprias permissões já cobre todas as entidades mapeadas.
    eventos = audit.recent(_conn, limit=max(1, min(1000, n)))
    entidades = rbac.entidades_visiveis(_conn, user["id"])
    eventos = [e for e in eventos if e.get("entity") in entidades]
    return {"eventos": eventos}


# ADR-014: handoff de sessão pro web-admin/ dentro do browser in-app do app
# nativo. O bundle do web-admin/ é separado do app consumidor e não conhece
# o token de sessão nativo — em vez de levar o token de sessão de verdade
# (longa duração) pela URL do browser, mint um código de ~90s, uso único, e
# só depois de trocado (endpoint seguinte) uma sessão plena nasce — nunca
# na URL.
@app.post("/api/admin/mobile-handoff")
async def admin_mobile_handoff(user: dict = Depends(require_any_admin_permission())):
    codigo = auth.create_session(_conn, user["id"], ttl_days=90 / 86400)
    return {"codigo": codigo}


@app.post("/api/admin/mobile-handoff/exchange")
async def admin_mobile_handoff_exchange(body: dict = Body(default={})):
    codigo = str(body.get("codigo", "")).strip()
    user = auth.resolve_session(_conn, codigo)
    if not user:
        raise HTTPException(401, "Código de handoff inválido ou expirado.")
    rbac.ensure_bootstrap_role(_conn, user)
    if not rbac.permissions_for_user(_conn, user["id"]):
        # NÃO revoga aqui: um token de sessão comum passado por engano/curiosidade
        # não pode derrubar a sessão de quem não tinha nada a ver com handoff.
        raise HTTPException(403, "Requer algum papel administrativo.")
    auth.revoke_session(_conn, codigo)  # uso único — nunca reaproveitável
    token = auth.create_session(_conn, user["id"])
    return {"token": token, "user": _public_user(user)}


# FASE 8B (diagnóstico): carimbo de build do BACKEND — confirma qual código o
# Railway está rodando (o front tem o dele em web/src/version.js).
SERVER_BUILD_ID = "F10-20261221-04"  # 2026-12-21: deploy backend + web. Histórico mostra o vencimento de opção como VENCIMENTO, com frase explicativa (só front; sem campo novo). HISTORICO (entrega anterior, F10-20261221-03) — 2026-12-21: deploy só backend. Opção vencida liquida pelo fechamento diário sem exigir cadeia de opções ok (antes o gate providerStatus descartava a vencida em silêncio; stop/alvo seguem exigindo cadeia ok). HISTORICO (entrega anterior, F10-20261221-02) — 2026-12-21: deploy só backend. Medição D-08 segue depois dos 20 min, até 11:30 BRT, uma linha por ticker só quando open/openIntraday/barraIntraday mudam (minDesdeAbertura); só medição. HISTORICO (entrega anterior, F10-20261221-01) — Medição D-08 ganha openIntraday/barraIntraday (open da 1ª barra de 15 min do dia, lido do cache sem rede; só medição, nada no motor lê). HISTORICO (entrega anterior, F10-20261217-01) — 2026-12-17: deploy só backend. TTL do cache brapi do agente limitado a 300 s, sem o x3 do modo degradado (auditoria de cotações, achado 2). HISTORICO (entrega anterior, F10-20261216-01) — 2026-12-16: deploy só backend. Cotação da brapi com asOf velho e sem erro agora desce ao Yahoo em lote único com os tickers que a brapi não serviu; o Yahoo só substitui se o asOf for estritamente mais novo (empate ou sem asOf = brapi, ADR-008); Yahoo falho mantém a brapi barrada. HISTORICO (entrega anterior, F10-20261215-01) — 2026-12-15: deploy só backend. JSON truncado da IA não vaza cru (kpi.parse_rich aproveita o parcial ou avisa); limite de frescor da cotação = 15 min nominais da fonte + 300 s de tolerância (1200 s; stop/alvo executam com Yahoo atrasado nominal, brapi congelado segue barrado). HISTORICO (entrega anterior, F10-20261214-01) — 2026-12-14: Fase 53 motor executor atrás de B3_MOTOR_EXECUTOR (padrão off); health ganha processoIniciadoEm e motorModo; pending_orders mantém posicaoId. HISTORICO (entrega anterior, F10-20261212-01) — 2026-12-12: deploy só backend. Grade da B3 por data (quick 261212-men): contínuo até 17:55 no inverno americano. HISTORICO (entrega anterior, F10-20261211-06): 2026-12-11: deploy backend + front pendente de publicar-web.sh (Alex). Motor 0.5 (quick 261211-psj): R1 stop/alvo e ordem pendente não executam com cotação sem carimbo, de pregão anterior ou atrasada (>900 s, env B3_MOTOR_MAX_IDADE_COTACAO_S); R7 vencimento de opção só após 16:55, pelo fechamento diário do ativo-objeto, fail-closed sem o candle; /api/health ganha lacoVivo/heartbeatHaS/degradado; espelho no deviceStore. HISTORICO (entrega anterior, F10-20261211-05): 2026-12-11: deploy SÓ backend (front segue em F10-20261211-04): push "marco atingido, não executado" (quick 261211-nex) — stop/alvo barrado por teto diário, teto por operação ou lastro de CALL coberta, com o agente no servidor ligado, gera push na classe Proteção, 1x por ticker/marco/motivo por dia BRT; antes só o Diário registrava e o iPhone, calado pelo 261210-sil, não avisava. HISTORICO (entrega anterior, F10-20261211-04): 2026-11-28: deploy SÓ backend (front segue em F10-20261126-01): eventos do agente e das ordens pendentes com vírgula decimal pt-BR (B4) e linha "Ontem" do Radar cabendo em 110 caracteres no push. HISTORICO (entrega anterior, F10-20261128-01): 2026-11-28: deploy SÓ backend (front segue em F10-20261126-01): push legível no iPhone — corpo ≤110 chars com dado essencial primeiro (ordens, timing, Radar), thread-id=ticker, subtitle só com nome do catálogo, interruption-level por kind (passive no timing/radar/fechamento) e apns-expiration de 30 min no timing. HISTORICO (entrega anterior, F10-20261126-01): 2026-11-18: deploy SÓ backend (front segue em F10-20261118-01): push com fallback de ambiente por token — BadDeviceToken no host principal tenta o outro (sandbox×produção) antes de descartar; build do Xcode recebe push com o servidor em produção. HISTORICO (entrega anterior, F10-20261118-01): 2026-10-27: publicar web + backend (quicks 261023-msp e 261026-epr): marcos da posição sem recusa por R:R (alvo busca 1,5R, parecer), fonte única gravado > plano do card > suporte, prévia da proteção na compra com recalcular e carimbo, entrada sem stop/alvo por autorização explícita, 409 previa_mudou com tolerância de 1%, soma de lote mantém marcos do usuário, Recalcular da posição no preço atual, pendências da Fase 50 (IN-01 parcial, IN-05, toggle de gestão, stopInicial ao somar lote, set_option_position valida). HISTORICO (entrega anterior, F10-20261022-01): 2026-10-22: publicar web + backend (Fase 50): marcos do plano pelo motor — stop/alvo/entrada de setups.marcos_do_plano, geometria impossível recusada (PUT 400, store, deviceStore), legado inválido não dispara venda pelo alvo (stop segue protegendo), entrada automática com marcos e sizing por risco, breakeven 1R + trailing 2×ATR padrão, IA só explica (N2/N3 sem número), opções lastreadas ancoradas em alvo/stop. HISTORICO (entrega anterior, F10-20261021-02): 2026-10-21: publicar web + backend (quick 261021-spd): Operador — iPhone com conta delega o ciclo ao servidor (/api/cycle; sem laço local paralelo), servidor pré-checa lastro (qty_livre) antes de vender e avisa 1x/dia sem rejeição nem teto, /api/cycle sinaliza cicloEmAndamento. HISTORICO (entrega anterior, F10-20261021-01): 2026-10-21: publicar web + backend (quick 261015-iaf): IA indisponível visível ao usuário — `iaIndisponivel {code, motivo, mensagem}` em /api/analyze, /api/technical/analyze e no scan_deep; aviso `IaIndisponivelAviso` com COPY.iaIndisponivel nos 2 modos (Radar deep/lote). HISTORICO (entrega anterior, F10-20261015-03): 2026-10-15: deploy SÓ backend (front segue em F10-20261015-02): log [ia-falha] também no scan_deep (o except engolia a falha da IA; debug n3-carteira-stopalvo-502). HISTORICO (entrega anterior, F10-20261015-02): 2026-10-15: publicar web (quick 261014-upj): aviso de rebaixamento do Operador na tela Operador IA com atalho Religar Executar e modo exibido vindo do servidor com conta (o backend já tinha subido em F10-20261014-02). HISTORICO (entrega anterior, F10-20261014-02): 2026-10-14: deploy SÓ backend (front segue em F10-20261014-01): debug n3-carteira-stopalvo-502, log [ia-falha] sem segredo nas rotas carteira-stopalvo/analyze/technical-analyze para expor a causa da IA fora do ar, e change=None não quebra mais o prompt do N3. Leva junto o BACKEND da quick 261014-upj (rebaixamento do Operador em store.set_config + campos meuModo/minhaEntradaAuto/meuRebaixamento no status), cujo front ainda não foi publicado. HISTORICO (entrega anterior, F10-20261014-01): 2026-10-14: publicar web + backend (quicks 261013-u7w e 261013-vai): snapshot diário do patrimônio gravado pelo servidor (job snapshot_diario 17:05–17:15 BRT em dia de pregão, exige B3_AGENT_INTERVAL_S <= 300; patrimonio_conta espelho do front; fechamento não é sobrescrito pelo ponto do app; iPhone mescla os pontos do servidor; data BRT) e trava de execução fora do pregão (portão no ciclo do agente, vencimento de opção fora do portão, aviso no Diário, run-now/cycle com mercadoFechado, 409 nas 6 rotas de execução de opções, mesmo portão no iPhone). HISTORICO (entrega anterior, F10-20261013-04): 2026-10-13: publicar web (quick 261013-svo): painel da aba Posições (contadores de atenção que filtram a lista, bloco Hoje só ações com fonte/horário do lote, link para a evolução do patrimônio no Acompanhar) e gráfico do resultado em aberto da posição na folha (evolucaoPosicao.js, determinístico, não desenha quando não fecha); copy nova em skill_ref.py (espelho de copy.js). Motor intocado. HISTORICO (entrega anterior, F10-20261013-03): 2026-10-13: publicar web + backend (quick 261013-cqk): aba Posições como lista compacta + folha de detalhe (camada "posicao"), ordenação Atenção/Resultado/Vencimento; regra nova de proximidade em cartao_posicao.py (perto do stop/alvo, LIMIAR_PROXIMIDADE 0,75) lida por estadoPrincipalV6; fix do guia de 1º uso que abria por cima do login (regressão da 261012-09v). Motor de ordens intocado. HISTORICO (entrega anterior, F10-20261013-02): 2026-10-13: publicar web (quick 261013-29f): card de posição aberto enxuto — bloco Evolução primeiro (PM → atual, régua com Ajustar, chips), sem Stop/Alvo duplicados, Plano enxuto, Compras e Análises do Bóris recolhidas, Fechar no fim, cabeçalho sticky; copy nova em skill_ref.py (espelho de copy.js). Site sem mudança. Motor intocado. HISTORICO (entrega anterior, F10-20261013-01): 2026-10-13: publicar web + site (quick 261012-09v): Guia de treinamento como material único — substitui "Como funciona" e o tour; 1º uso abre o guia (tourSeen reaproveitado); botão "Me mostra esta tela" no Bóris abre o guia na tela corrente com Visão geral; guia com 22 telas (Os dois modos, Operador IA); verbete app-eficiencia-ia no kb; server/site_dist republicado. Motor intocado. HISTORICO (entrega anterior, F10-20261011-01): 2026-10-11: publicar web + site (quick 261011-l5x): guia das telas DENTRO do app (GuiaTelas.jsx, Perfil → Ajuda), guia reescrito 95→57 pontos (fórmulas conferidas no motor; texto do anel corrigido para confluência), abrirTreinamento força update do SW antigo + ?v=BUILD_ID, capturas de Opções 10-12 em JPG; server/site_dist republicado (telas-data ?v=10). Motor intocado. HISTORICO (entrega anterior, F10-20261010-03): 2026-10-10: deploy só-backend (front intocado, BUILD_ID segue F10-20261010-01): 02-acompanhar mobile do guia das telas refeita com o cartão do Operador IA (completa a entrega anterior); telas-data ?v=8, server/site_dist republicado. Motor intocado. HISTORICO (entrega anterior, F10-20261010-02): 2026-10-10: deploy só-backend (front intocado, BUILD_ID segue F10-20261010-01): capturas do guia das telas refeitas com o cartão do Operador IA da Onda K (08-portfolio, web-portfolio, web-acompanhar), guia.js lê a altura da captura por tela (nh), server/site_dist republicado. Motor intocado. HISTORICO (entrega anterior, F10-20261010-01): 2026-10-09: site estático (server/site_dist) servido em /site/ no mesmo serviço — home, O app (tour), treinamento no app (/site/app/: guia das telas e conceitos), suporte e termos; mount antes do catch-all, autoria semente.dev, Privacy URL segue em /privacidade. Backend/motor intocados (só o mount e site_dist). Publicação só-backend: o front (tile Perfil → Ajuda e denylist /site do PWA) só entra com publicar-web.sh. HISTORICO (entrega anterior, F10-20261008-03): 2026-09-27: Fase 43 (Refinamento - copy por modo, KpiBlock e ritmo, milestone v1.9 Jornada de Decisao) publicada via entregar.sh do Alex (bump -02 nunca foi ao ar; -03 e o carimbo desta entrega). Motor intocado (setups.py/kpi.py/signal_ledger.py/regime.py e seus testes sem diff). HIER-03: microtexto de reconciliacao 'o padrao bateu os criterios x o historico medido mostra X' na linha de elegibilidade do AtivoCard (Watchlist e Radar), substituindo os numeros crus; texto de RECONCILIACAO_ELEGIBILIDADE/reconciliacao_elegibilidade_txt (skill_ref.py) espelhado em copy.js reconciliacaoTxt; Estudo = fato + clausula tocavel 'sinal tecnico e historico medido sao coisas diferentes' (abre confluencia); Operador = 'Criterios ok . ... (n, janela, expR)'; listas por setup e modo compacto seguem com chip + numeros (D-09). DP-3 (Alex): dado exigido ausente cai para a frase 'sem historico medido', nunca '?' nem 0 (gap 43-06); n=0 real continua 0. CHIP-03 (premissa corrigida): KpiBlock/KpiCell eram codigo morto desde qa/49 - apagados com DIR_STYLE/SCALE_STYLE/REC_PRO_MAP/recDoModo; direcao/conviccao/qualidade da IA voltam como 3 SinalChip contexto neutros na linha 'LEITURA DA IA' da AnalysisView (Watchlist), sem a recomendacao da IA (manchete so do motor), omitida sem kpis; Radar 'Aprofundar com IA' sem a linha (scan_deep nao traz kpis, DP-2 aprovada). RITMO-01: constante SP {4,8,12,16,20,24,32} + 2 excecoes opticas nomeadas no card inteiro (entre e dentro dos blocos), guardiao test_ritmo_sp; caixa 'Sem leitura do motor' tambem na escala (DP-1 aprovada). Fold-ins da Fase 42: 'FUNDAMENTO' unico na FundamentoTabela; area de toque do chip de fundamento 48px via padding+margem negativa. Guardioes: 4 novos (test_reconciliacao_elegibilidade, test_ritmo_sp, test_leitura_ia_chips + pytest de skill_ref) e reconciliados com nota datada, nenhum apagado. Suite canonica fora do sandbox: 3062 pytest passed/5 skipped/3 xfailed + 171/171 .mjs. Merge de origin/main no mesmo push (infra: server/railway.json removido, .railway/railway.ts e a fonte - decisao do Alex). Pendencias: iOS so recebe no build novo de TestFlight (bundle ja sincronizado pelo entregar.sh); KB sem verbete de vantagem estatistica/expectativa matematica (clausula reusa confluencia). HISTORICO (entrega anterior, F10-20260927-01): 2026-09-27: Fase 42 (Critico - cor, chip unico e ordem de leitura, milestone v1.9 Jornada de Decisao) publicada. Front-only, motor intocado (git diff -- server/ vazio; setups.py/kpi.py/signal_ledger.py/regime.py e server/tests sem mudanca). COR-01: ressalva estatistica sai do canal de cor da direcao/P&L - inelegivel ('sem vantagem medida') em T.warn sobre token novo T.warnTint10 (dark rgba(251,191,36,0.10), light rgba(161,98,7,0.04)), elegivel neutro com glifo de check; arco do ConfluenceRing em TIER_FILL; contraste AA medido nas 4 combinacoes tema x modo (7,98/8,64/4,68/4,68:1, guardiao test_cor_confiabilidade.mjs). HIER-01: tier aparece uma vez - anel de 36px dentro da manchete, com rotulo '% . tier - padrao de {compra|venda}: {setup}' vindo pronto de web/src/sinal.js; pill 'confianca X' e rodape 54px+TierDot do Radar removidos. HIER-02: AtivoCard (Watchlist e Radar, os 2 contextos em que e renderizado) na ordem manchete+anel -> TimingBadge -> plano por modo (Operador caixa sem regua duplicada; Estudo motivo+regua) -> linha de contexto neutra (regime + a favor/contra a tendencia + fundamento + ressalva 'fundamento indica qualidade da empresa, nao direcao') -> elegibilidade em linha propria; radarVm.sc ampliado campo a campo (sem API nova). CHIP-01/02: SinalChip unico (peso primario/contexto, sem prop de cor livre, cor resolvida da decisao do motor) com aria-label descritivo; FundamentoChip/SCORE_COLOR/RegimeChip/REGIME_STYLE/TierDot apagados, HistoricoPill/LinhaContexto/FundamentoTabela migrados. D-02: chips de direcao/conviccao/qualidade da IA fora do card (guardrail CVM: manchete so do motor). Marca de alinhamento deterministica: lado so de setup.lado/plano.lado, nunca inferido do nome do setup. Checkpoint humano ao vivo aprovado pelo Alex em 2026-09-27 ('aprovado, DP-1 mantem 4%, DP-2 a DP-4 aprovadas'): DP-1 mantem alpha 4% no tema claro (4,68:1, passa AA, 0,02 abaixo da meta interna 4,7); DP-2 marca a favor/contra so em regime de tendencia; DP-3 contagem x/y criterios sai do cabecalho do Radar; DP-4 Watchlist ganha regime+plano e selo de elegibilidade vira chip de cantos 7px em todas as telas. Guardioes: 3 novos (test_sinal_helpers, test_cor_confiabilidade, test_sinal_chip_ui) + 13 reconciliados com nota datada 'REVERSAO DELIBERADA (Fase 42)', nenhum apagado, +410 assercoes liquidas; verificacao independente (gsd-verifier) passed sem gap. Suite canonica fora do sandbox: 3050 pytest passed/5 skipped/3 xfailed + 168/168 .mjs, exit 0 (baseline Fase 41: 3050 + 165). npx vite build limpo. Pendencias registradas, nao resolvidas aqui: 'FUNDAMENTO' aparece duas vezes na FundamentoTabela (cabecalho + rotulo do SinalChip, sem decisao do Alex); carrossel de alertas da home mantem pill propria e anel de 52px (fora do AtivoCard); alvo de toque do chip de fundamento < 44px (herdado); app iOS carrega bundle local - o card novo so chega ao iPhone num build novo de TestFlight, nenhum backend/contrato mudou. HISTORICO (entrega anterior, F10-20260925-02): 2026-09-25: Fase 41 (Consolidacao de registros de tela, TELAS-01, milestone v1.8 Didatica ampliada + continuidade da aba Opcoes) publicada. Front: registro unico `web/src/telas.js` com as 8 telas do assistente centraliza a LISTA de onde cada tela aparece (barra, tour, ajuda, snapshot do assistente) - D-01; `BottomNav.defs` vira `defsDaBarra(cp)`, `petTela` vira `telaDoAssistente(tab, carteiraView)`, `tourPassos`/`ajudaSecoes` iteram `telasDoTour()`/`telasDaAjuda()` - zero lista paralela de tela restante em App.jsx (SC#1). Textos do tour/ajuda continuam num objeto local `porTela` dentro de cada funcao consumidora, nao no registro - D-02 (a LISTA centraliza, o CONTEUDO nao muda de lugar). Switch de `petSnapshot` intocado, amarrado ao registro por sha256 de bloco de codigo (mesma tecnica do fixture) - D-03. Refactor puro: equivalencia provada por fixture pre-refactor congelada (`web/tests/fixtures/telas_baseline_41.json`, verdade congelada que NAO se regenera) e confirmada ao vivo pelo Alex no checkpoint desta fase - D-04/D-05, zero mudanca visivel (rotulos, ordem, passos do tour, secoes da ajuda, resposta do assistente). Paridade com `conceitos.PET_TELAS` testada em dois pontos independentes (`test_telas_registro.mjs` + `server/tests/test_telas_paridade.py`), mesmo padrao de `defaults.py` x `catalog.js` - sem cruzar JS/Python num teste so. 6 guardioes antigos reconciliados com nota datada "REVERSAO DELIBERADA (2026-09-25, Fase 41, TELAS-01)" (5 previstos + `test_fase22_componentes_compartilhados.mjs`, achado na suite canonica), zero cobertura perdida. SC#4 demonstrado por walkthrough real (tela hipotetica "estudos": 16 assercoes JS + 1 pytest reprovando nomeando a causa, revertido, `git status --porcelain` limpo) - leitura aceita pelo Alex por nome no checkpoint: a LISTA de telas mora num ponto so e os testes passam a exigir/apontar cada peca que falta, mas o conteudo (textos, icone, snapshot) continua nos seus proprios lugares (D-02); nao virou "1 arquivo por tela nova" - isso nunca foi realista. Achados de inconsistencia registrados e NAO corrigidos nesta fase (`ajudaSecoes` com 11 secoes, so 6 mapeando 1:1 com uma tela, `historico`/`perfil` sem secao propria de ajuda; `tourPassos` cobre so 4 das 8 telas; rotulo do Radar diverge entre a barra - "Radar"/"Mesa", curto - e tour/ajuda - "Radar de mercado"/"Mesa de oportunidades", longo; "Operador IA" literal na Ajuda em vez de ler `cp.tituloOperadorIA`; "Acompanhar" literal nos tres lugares sem chave de `copy.js`; `NavIcon.paths` sem teste estrutural generico) - ciencia confirmada pelo Alex por nome no checkpoint desta fase ("aprovado, ciente dos achados, SC#4 ok", 2026-09-25), decisao de deixar para depois, sem plano de gap. Suite canonica fora do sandbox (`bash scripts/executar.sh --testes`): 3050 pytest passed/5 skipped/3 xfailed/0 failed (identico ao baseline 41-01/41-02, zero regressao) + 165/165 `.mjs` OK. `npx vite build` limpo (mesmo aviso pre-existente de chunk >500kB, nao introduzido por esta fase). Pendencia registrada, nao resolvida aqui: app iOS carrega bundle local - o registro so chega ao iPhone num build novo de TestFlight; como nada visivel nem de contrato mudou, o bundle antigo segue identico para o usuario. HISTORICO (entrega anterior, F10-20260925-01): 2026-09-25: Fase 40 (Continuidade da aba Opcoes, milestone v1.8 Didatica ampliada + continuidade da aba Opcoes) publicada. Front: ticker + aba ativa da tela Opcoes lembrados em memoria de sessao via `opcoesMemoria`/`escopoOpcoes` em App.jsx (nunca nos stores - D-01, evita acionar a paridade obrigatoria deviceStore/serverStore por um requirement que nao pediu persistencia entre reloads); so ticker+aba sao lembrados, o resto (Comparar expandido, tese/vencimento/alvo/stop, sheet de Vigias) volta ao default a cada visita - D-02; deep-link de Posicoes ("N estruturas destacadas...") vence so na ABA (abre em Destacadas) e MANTEM o ticker lembrado - D-03/DP-1, aprovado pelo Alex ao vivo em 2026-09-25 respondendo por nome a pergunta "Quando voce toca a linha de estruturas em Posicoes, Opcoes abre em Destacadas mas mantem o ativo que voce tinha escolhido em Montar. Aprova, ou prefere que esse toque tambem limpe o ativo?" com "aprovado" (sem plano de gap); `_resetScopeState()` limpa a memoria e incrementa `escopoOpcoes` (key de remount de OpcoesScreen), isolando 100% entre contas - D-04/cenario C2; restauracao silenciosa via inicializador lazy, sem flash de "Oportunidades"/"Escolha um ativo" antes do estado lembrado - D-05. Logica pura extraida para `web/src/opcoes/memoriaOpcoes.js` (abaInicialOpcoes/tickerInicialOpcoes/memoriaOpcoes), testada sem DOM. Guardiao novo `test_opcoes_continuidade_ui.mjs` com prova negativa real (removendo cada mitigacao isoladamente, o guardiao reprova nomeadamente); 4 guardioes antigos reconciliados com nota datada (allowlist de rede, inicializador de ticker, key de escopo no render, excecao nomeada na regra NAV-05 para o write-back sem I/O). Checkpoint humano ao vivo do Alex em 2026-09-25: roteiro de 10 cenarios (A, A2, B, B2, C, D, E, F, G + Modo Estudo) do 40-UI-SPEC aprovado, incluindo o cenario C (troca de conta sem vazamento) e o de rede (voltar com ativo lembrado nao dispara /api/options/mcp/* nem leitura paga). Suite canonica fora do sandbox (bash scripts/executar.sh --testes): 3048 pytest passed/5 skipped/3 xfailed/0 failed, identico ao baseline do 40-01; 1 falha .mjs (test_ios_assets.mjs, ambiental e conhecida - web/ios/ gitignored), zero regressao nos guardioes do produto. Pendencia registrada, nao resolvida aqui: app iOS carrega bundle local - a continuidade da aba Opcoes so chega ao iPhone num build novo de TestFlight; nenhum backend mudou nesta fase, o bundle antigo continua funcionando sem a memoria de sessao. HISTORICO (entrega anterior, F10-20260924-01): 2026-09-24: Fase 39 (Reestruturacao de navegacao da aba Opcoes, milestone v1.8 Didatica ampliada + continuidade da aba Opcoes) publicada, junto com o deviation de rename Recomendadas->Destacadas. Front: navegacao da aba Opcoes vira 3 abas fixas (Oportunidades / Destacadas / Montar), estado unico `abaOpcoes` substitui `subaba`/`abaWorkspace` (D-01); `VigiasBadge`+`VigiasSheet` no cabecalho, sheet visivel nas 3 abas (D-07); a execucao da proposta do motor COM gate (ex-SubAbaOperar) dissolvida em `PropostaDoAtivo`, painel inline dentro do card de Oportunidades - Leitura B' (DR-1, aprovada pelo Alex ao vivo, divergente do texto literal de D-05: `opcoes_lastreadas` e `opcoes_curadoria` sao motores diferentes, D-12 proibe mexer em opcoes_lastreadas.py nesta fase); 3a aba renomeada ao vivo pelo Alex de "Recomendadas" para "Destacadas" (override de D-03, ambiguidade regulatoria CVM com o disclaimer "nada aqui e recomendacao") mostra so a execucao da curadoria (motor sem gate), com piso de 60% de chance estimada OTM (Black-Scholes), ordenacao por premio anualizado, rotulo "1a de N" no lugar do score bruto (D-14), 5 estados vazios em cascata (D-11); aba Montar recebe `SecaoSetups` (fork 2) e link inline "Ver outros vencimentos" para Comparar; ⓘ "saiba mais" por aba (D-13) substitui o link fixo do topo; aviso de custo do frescor movido para o ⓘ do rodape GLOBAL da tela (DR-2, aprovada pelo Alex, divergente do UI-SPEC que pedia o ⓘ de Montar - `mcpStatus` dispara no mount da tela inteira, aviso so em Montar deixaria quem fica em Oportunidades/Destacadas pagar sem ver o aviso, regressao da Fase 27-05); linha de chamada em Posicoes ("N estruturas destacadas...") abre Opcoes direto em Destacadas. Backend: `PISO_PROB_OTM=0.60`, `vol_do_contrato`/`prob_otm`/`premio_anualizado`/`aplicar_piso` em opcoes_curadoria.py, ordenacao por `premioAnualizado`, `_hv21_do_ativo` lazy 1x por ticker em main.py, meta com `pisoProbOtm`/`admitidosNoPiso`/`reprovadosNoPiso`/`semProbabilidade` (D-11); campo `razao` mantido no dict por compatibilidade (bundle iOS antigo continua funcionando). 10 guardioes de teste reconciliados com nota datada (39-05), zero cobertura liquida perdida. Checkpoint humano ao vivo aprovado pelo Alex: roteiro de 10 itens + DR-1 e DR-2 nomeadas e aprovadas explicitamente + 3 riscos respondidos (a: nome trocado para Destacadas; b: ciente, sem mudanca agora - put de protecao/collar perto do dinheiro quase nao entram na lista com o piso 60%; c: "mostrar 3 e deixar escolher mais" fica pra depois, nao vira requisito agora). Suite canonica fora do sandbox (bash scripts/executar.sh --testes): 3048 pytest passed/5 skipped/3 xfailed/0 failed + 163/163 .mjs, exit 0, identico a baseline do 39-05/deviation Destacadas. Pendencia registrada, nao resolvida aqui: app iOS carrega bundle local, a navegacao nova so chega ao iPhone num build novo de TestFlight - o backend (piso) ja vale para ele, o bundle antigo continua funcionando e ainda mostra "Pontuacao de curadoria" porque `razao` continua no dict, mas a lista que ele recebe ja e a filtrada/ordenada pela regra nova. HISTORICO (entrega anterior, F10-20260923-02): 2026-09-23: quick 260923-ndy (achado ao vivo do Alex: em Opcoes -> Analisar, montar uma estrutura manual nao tinha caminho de execucao - so a lista de curadoria "as 4 melhores" executava). Backend: `_execucao_da_proposta(estruturas, lote)` em options_mcp_api.py deriva tipo/contrato/contratos/qtyAcoes SEMPRE no servidor (principio 5 do CLAUDE.md, zero aritmetica financeira no front); campo `execucao` novo em POST /api/options/mcp/proposta. Mapa perna->tipo: sell+CALL->call_coberta, buy+PUT->put_protecao (exige lastro), buy+CALL->opcao_a_descoberto, sell+PUT->nao executavel (sem rota no simulador); 2+ pernas (trava/collar) -> MOTIVO_EXEC_MULTIPERNA, sem botao; lote precisa ser multiplo de 100 (1 contrato = 100 acoes) senao MOTIVO_EXEC_LOTE_CENTENA. Front: ExecutarProposta.jsx (novo) ligado em SecaoAnalisar.jsx, despacha pelo MESMO caminho ja em producao (ctx.A.executarCandidatoCurado -> executarCandidato.js -> store) - nenhuma rota nova, nenhuma logica de execucao duplicada. Gate de Modo Estudo (sem botao), motivo/erro do servidor verbatim, consentimento de liquidez DIFICIL por checkbox (so aparece apos a recusa "Liquidez DIFICIL (score..." do servidor). Risco de produto declarado, nao resolvido: a fixture real do servico MCP tende a propor travas de 2 pernas - se esse padrao se confirmar em producao, a MAIORIA das estruturas montadas em Analisar cai em "nao executavel aqui"; executar trava/collar do Analisar exigiria rota multi-perna nova (store.py so executa 1 perna por chamada), fora do escopo desta quick. Pre-existente nao corrigido aqui: /api/options/buy (usado por opcao_a_descoberto) nao tem o 403 de Modo Estudo que lastreada/abrir tem (mitigado no front pelo gate de UI). 16 testes novos (14 backend + 2 rota) + guardiao frontend com 35 assercoes + prova negativa real (gate removido -> 3 falhas nomeadas -> revertido -> verde). Suite reconciliada em 3 medicoes: baseline pre-mudanca 2964 passed/27 falhas conhecidas de TLS-sandbox -> pos-mudanca 2980 passed (mesmo sandbox) -> 3007 passed fora do sandbox, 0 regressao. Pendencia: app iOS carrega bundle local, botao so chega num build novo de TestFlight. HISTORICO (entrega anterior, F10-20260923-01): 2026-09-23: Fase 38 (KB Didatica ampliada, milestone v1.8 Didatica ampliada + continuidade da aba Opcoes) publicada. Backend: titulo autorado/derivado nos 83 verbetes da KB (65+18), FAMILIAS rotuladas, rota GET /api/kb/catalogo (38-01). Front: SetorAlvo/ConceitoSheet/AssistenteBox/AiNote extraidos verbatim para web/src/entendimento.jsx (38-02); ConceitoSheet ganha discriminador fonte='conceito'|'kb' (default conceito, sem fallback silencioso por 404), kbCatalogo nos dois stores/ctx (paridade), acao A.abrirVerbeteKb separada de A.abrirVerbete para nao tocar a assinatura que test_concentracao_carteira.mjs trava (38-03); tela Glossario em Perfil->Ajuda com busca live client-side por SUBSTRING (nao palavra inteira - D-02 trava so kb.buscar() do backend, esta tela nao o chama) + 9 familias em acordeao recolhido, tile com contagem dinamica de verbetes, estados vazio/erro honestos (KB-01, 38-04); link "saiba mais" fixo em Acompanhar/Radar/Watchlist (overlay global, ANCORAS_KB congelado em glossario.js) e em Opcoes (ConceitoSheet LOCAL com estado proprio, importada so de entendimento.jsx/glossario.js - preserva isolamento ADR-027, OpcoesScreen.jsx com ZERO import de App.jsx) - D-08 aprovado pelo Alex via AskUserQuestion sem alteracao da proposta original do 38-UI-SPEC.md (Acompanhar->mkt-carteira-simulada, Radar->confluencia, Watchlist->ind-rsi, Opcoes->mkt-opcao) (KB-02, 38-05). Verificacao humana ao vivo (38-06, roteiro de 9 itens) aprovada pelo Alex - achado positivo nao previsto pelo risco declarado no 38-05: o FAB do Boris fica escondido sob a folha local de Opcoes por z-index puro (overlay=86 > FAB=60, elementFromPoint confirma), a tensao de duas vias de folha na mesma tela nao se materializou como defeito visual/funcional; achado cosmetico menor, nao-bloqueante, registrado como pendencia de polish: dois icones "×" sobrepostos no campo de busca do Glossario em 375px (input type="search" nativo do WebKit/Chromium + "×" customizado do app). Suite fora do sandbox: 2964 pytest passed/5 skipped/3 xfailed (as 27 falhas vistas DENTRO do sandbox sao o artefato de rede/TLS pre-existente e documentado do projeto, nenhuma toca kb.py/App.jsx/OpcoesScreen.jsx/glossario.js/entendimento.jsx) + 159/160 .mjs (unica falha, test_ios_assets.mjs, e ambiental e conhecida - web/ios/ gitignored). npx vite build limpo. Pendencia registrada, nao resolvida aqui: build iOS/TestFlight ainda nao reflete esta entrega (app nativo carrega bundle local, sem server.url) - Glossario e os 4 "saiba mais" so chegam ao iPhone num build novo de TestFlight; a rota de backend ja vale para ele. HISTORICO (entrega anterior, F10-20260922-01): 2026-09-22: Fase 37 (Grafico de Payoff e Explicacao Confiaveis, milestone v1.7 Confiabilidade explicativa da aba Opcoes) publicada. SecaoAnalisar.jsx e SecaoComparar.jsx passam a passar dominio/segmentos/valorHoje ao PayoffChart corrigido (eixo Y com escala real e zero rotulado "R$ 0", strikes e spot marcados, seta de risco ilimitado rotulada "sem teto"/"sem piso", dominio sem cortar plato) e a renderizar ExplicacaoPayoff (explicacao por segmento 100% deterministica, reusando literalmente a mesma variavel de RazaoGanhoPerda, nunca recalculada - D-05/D-06). Bloco "Hoje - valor de mercado" aparece separado de "No vencimento" e, em Comparar, so no 1o candidato da lista - D-02 (sem gate por indice reimplementado no front, a fonte unica do gate e o backend). Rotulo "Razao" da curadoria renomeado para "Pontuacao de curadoria" - D-04. CuradoriaEstruturas.jsx NAO foi tocado nesta fase (D-09) - recebe a correcao de geometria de graca via fallback local em PayoffChart.jsx, sem os blocos novos. Checkpoint humano da Task 2 aprovado pelo Alex com ressalva registrada: a verificacao visual ao vivo com dado real de mercado NAO pode ser concluida porque o backend local usado na tentativa nao tinha BRAPI_TOKEN/BOLSAI_API_KEY configurados (aba Opcoes nao respondia nada em opcoes); aprovacao se apoiou na suite canonica verde (3x ao longo das ondas), no vite build verde e na verificacao de codigo linha a linha repetida pelo orquestrador - nao numa confirmacao visual do grafico/explicacao corrigidos com numeros reais em producao. Verificacao visual em producao apos esta publicacao fica registrada como pendencia recomendada, sem bloquear nada. Suite 2973 pytest passed + 156/156 .mjs, exit 0, identico a baseline. HISTORICO (entrega anterior, F10-20260921-01): 2026-09-21: Fase 35 (Jornada Guiada do Workspace, milestone v1.7 Confiabilidade explicativa da aba Opcoes) publicada. Workspace ganha dois estagios nomeados sem numeracao falsa: bloco de leitura paga anuncia "Passo 1 de 2", carril de pills anuncia "Passo 2 de 2" (Analisar/Comparar nunca numeradas entre si, principio 5 do CLAUDE.md — nao inventar sequencia que o produto nao tem). Bug corrigido: a pill "Setups salvos" nao depende da leitura paga mas era bloqueada pelo convite dela mesmo assim — convite some quando essa pill esta ativa. Apos a leitura, convite vira "leitura ja feita" e aparece linha de transicao acima do carril. Os 3 CTAs da jornada (Ler no servico de opcoes, Montar estrutura, Ver possibilidades) preenchidos com T.accent solido + texto T.onAccent — nunca #fff literal nem color-mix, que reprovavam contraste AA em ate 4 das 4 combinacoes tema x modo medidas; extensao aprovada pelo Alex do reserved-for de accent travado no UI-SPEC da Fase 34. Marca de resultado (check neutro, T.textMuted) aparece nos dois CTAs re-clicaveis quando ha resultado com conteudo, sem nunca desabilitar o botao — trocar tese/parametros e montar de novo continua funcionando. Fold-in real achado pela propria varredura de tokens desta fase: SecaoVigias.jsx referenciava T.bgPanel fora do array TOKENS desde a Fase 33 — chip de vigia nao selecionado renderizava sem fundo, em silencio, corrigido. Checkpoint humano do Alex aprovado AO VIVO (nao so por leitura de codigo), incluindo as 8 leituras de contraste nas 4 combinacoes tema x modo — fecha o risco aberto de D-07 com evidencia visual alem da tabela computada. Suite 2923 passed + 153/154 .mjs (so a falha ambiental pre-existente de test_ios_assets.mjs, web/ios/ gitignored), exit 0, identico a baseline. Pendencia registrada, nao resolvida aqui: build iOS/TestFlight ainda nao reflete esta entrega (app nativo carrega bundle local, sem server.url). HISTORICO (entrega anterior, F10-20260920-01): 2026-09-20: publicacao conjunta das Fases 33+34 (milestone v1.6, Simplificacao da aba Opcoes) — a Fase 33 fechou verificada (7/7) em 2026-09-16 e nunca tinha ido ao ar. Fase 33: os 5 jobs da sub-aba Setups (descobrir oportunidades, vigias, analisar ticker, comparar vencimentos, gerenciar setups) saem da rolagem unica e viram componentes proprios em web/src/opcoes/ (SecaoDescobrir/SecaoVigias/SecaoSetups/SecaoComparar/SecaoAnalisar), zero mudanca de comportamento/dado/ordem visivel. Fase 34: a sub-aba Setups troca a rolagem unica por dois modos sobre o estado `ticker` ja existente — hub (sem ticker: descoberta + vigias + seletor) e workspace (ticker selecionado: header fixo com nome+Voltar, leitura tecnica, pill row de 3 abas Analisar/Comparar/Setups salvos). Achado real do planejamento, verificado e confirmado pelo Alex: a leitura original da decisao D-01 pedia uma listagem de "setups salvos" cross-ticker no hub, mas isso e impossivel com o modelo de dado atual (`setups` deriva so de `leitura.dados`, a leitura PAGA ticker-scoped, sempre vazia com `ticker=""`) — resolvido com o hub usando a listagem de vigias (que ja e cross-ticker, custo zero) e `SecaoSetups` inteira (lista+criacao) migrando pro workspace como 3a aba. NAV-05 (trocar de aba nao dispara nova leitura paga) verificado ao vivo por contagem de rede antes/depois de cada troca de pill, nao so por leitura de codigo. Checkpoint humano do Alex aprovado antes desta publicacao. Suite 2923 passed + 152/153 .mjs (so a falha ambiental pre-existente de test_ios_assets.mjs, web/ios/ gitignored), exit 0, identico a baseline das duas fases. Pendencia registrada, nao resolvida aqui: build iOS/TestFlight ainda nao reflete esta entrega (app nativo carrega bundle local, sem server.url). HISTORICO (entrega anterior, F10-20260916-03): 2026-09-16: quick 260916-g6p — fecha a unica ressalva aberta da Fase 32 (deferred-items.md). Guard null-safe explicito substitui `|| 0` nas tres copias do helper `porLote`/CTA de collar (CuradoriaEstruturas.jsx, CandidatoOpcao.jsx, PropostaLastreada.jsx) — campo ausente agora renderiza "-" via price(null), nunca "R$ 0,00" (principio 4). Duas armadilhas medidas antes de editar: Math.abs(null) === 0 exige o guard ENVOLVENDO Math.abs, nao dentro dele; o CTA de collar alcanca o ramo debito tambem com p.caixa falsy, entao o `p.caixa &&` na frente ficou. `ARQUIVOS_EXCECAO_OU_ZERO` removida do guardiao OU_ZERO em test_opcoes_analisar_ui.mjs; PropostaLastreada.jsx (copia original, Fase 28, nunca esteve na allowlist) entra na regra pela primeira vez, com prova negativa real (defeito reintroduzido a mao, guardiao falhou nomeando o arquivo, revertido, guardiao voltou a passar). Suite 2923 passed + 152 .mjs, exit 0, identico a baseline da Fase 32. HISTORICO (entrega anterior, F10-20260916-02): 2026-09-16: quick 260916-cod — fecha os achados do code review da Fase 32. WR-01: a linha de chamada em Posicoes (e o bloco B da aba Opcoes) exibia "nenhuma oportunidade"/"nenhuma estrutura elegivel" no render ANTERIOR ao ligamento da flag monotonica `curadoriaAtiva` — afirmava resultado antes de a varredura comecar, a mesma classe de erro que a propria Fase 32 corrigiu no estado de ERRO (principio 4). `useCuradoria` passa a expor `concluido` (nasce false, vira true no finally da primeira busca, cobrindo sucesso e falha) e os DOIS call sites tratam `!concluido` como "ainda nao medi", antes do ramo de vazio. NAO foi reusado `carregando` para isso de proposito: ele significa "requisicao em voo", e sobrecarrega-lo reintroduziria o "Verificando..." eterno quando a flag nunca liga. Provado ao vivo no caminho frio: a sequencia agora e "Verificando oportunidades de opcoes..." -> "4 oportunidades...", nunca vazio precoce. Junto, higiene da extracao: imports orfaos PayoffChart/estruturaParaPayoff removidos de App.jsx e sombreamento de `item` desfeito em CuradoriaEstruturas.jsx. Fechada tambem a divida de verificacao do item 8 da Fase 32 (ramo multi-candidato visto renderizando com ABEV3: put de protecao + trava protetora lado a lado, mesma largura) — sem alterar codigo para produzir o cenario: a coexistencia exige plano de VENDER/baixa (opcoes_lastreadas.py:247), entao a fixture foi escolher a posicao certa. Suite 2923 passed + 152 .mjs, exit 0. HISTORICO (entrega anterior, F10-20260916-01): Fase 32 — consolidacao das operacoes de opcoes na aba Opcoes. Os dois blocos cross-carteira (proposta confirmada pela leitura tecnica + as 4 melhores da varredura) saem de Posicoes e passam a viver lado a lado na aba Opcoes, sob uma frase-ponte que nega hierarquia entre os dois motores (D-05, mitigacao regulatoria); Posicoes fica com UMA linha de chamada cuja contagem le a fonte unica `ctx.curadoria` (D-03) e que NUNCA mostra numero no estado de erro. Correcao de principio 4 junto: a curadoria exibia "nenhuma estrutura elegivel" tambem quando a BUSCA FALHAVA — erro agora tem precedencia sobre vazio, com texto e CTA proprios. `OportunidadesOpcoes`/`CuradoriaEstruturas`/`CandidatoOpcao`/`useOpcoesPropostas` extraidos de App.jsx para web/src/opcoes/; `PropostaDaPosicao` morreu e a sub-aba Operar ganhou o ramo multi-candidato (D-04). Cadeia de execucao do collar curado INTOCADA (auditoria 32-05 + verificacao ao vivo: venda coberta por clique real, collar pelo mesmo `executarCandidato`+store). Suite 2923 passed + 152 .mjs, exit 0. HISTORICO (entrega anterior, F10-20260915-02): quick 260915-ndt fez o collar da lista curada executar via rota nova `POST /api/options/curadoria/abrir-collar`, que re-deriva pelo motor da curadoria em vez de `opcoes_lastreadas.propor()`. Causa do 409: `lastreada/abrir-collar` re-derivava por `opcoes_lastreadas.propor()` (que EXIGE endosso da leitura tecnica) enquanto o card vinha de `opcoes_curadoria` (que deliberadamente NAO tem esse gate, ver opcoes_curadoria.py:211-212) — todo collar curado era rejeitado sempre que a leitura tecnica nao endossava. Rota NOVA `POST /api/options/curadoria/abrir-collar` re-deriva pelo motor da curadoria via `_curadoria_scan_posicao` (mesmo helper do `_curadoria_top`, uma varredura so). Defesa anti-adulteracao INTACTA: strike/expiration/ivEntrada/premios saem do candidato re-derivado e da cadeia, nunca do corpo; `idCandidato` e so chave de busca; `permitir_a_descoberto=False` hardcoded. Rota antiga, `lastreada/abrir` e `options/buy` intocadas. Junto: rotulo `curadoriaPremioRotulo` proprio para o premio no painel inline (antes usava o rotulo da RAZAO exibindo valor em reais). Suite 2923 passed (+13), 150 .mjs, exit 0. Front nesta mesma entrega.
# Normalmente sincronizado pelo entregar.sh a partir de web/src/version.js; num deploy
# SÓ de backend (sem rebuild do front) bumpamos aqui para /api/health rastrear o servidor.


# Só muda quando o processo reinicia; serve à medição de latência do restart do
# UAT 4 (docs/OPERACAO-motor-executor.md, scripts/medir-restart-railway.sh).
_PROCESSO_INICIADO_EM = datetime.now(timezone.utc).isoformat(timespec="seconds")


@app.get("/api/health")
async def health(scope: Optional[str] = Depends(current_scope)):
    """Healthcheck do Railway: HTTP 200 SEMPRE (um 5xx aqui derruba o deploy).

    ADITIVO (quick 261211-psj, 2026-12-11): `lacoVivo`/`heartbeatHaS` vêm do
    heartbeat persistido do laço (só kv, sem rede) e `degradado` fica true quando
    o pregão está aberto e o laço não está comprovadamente vivo — inclusive se a
    leitura falhar dentro do pregão (falha alto, nunca "ok" por omissão). O
    monitor externo lê `degradado`; o status HTTP não muda. Chama o helper PELO
    MÓDULO (`agent_mod.saude_laco`) para o monkeypatch dos testes valer."""
    laco_vivo, hb_ha_s, pregao_aberto = None, None, False
    try:
        pregao_aberto = bool(agent_mod.in_market_hours())
    except Exception:  # noqa: BLE001 — health nunca derruba
        pregao_aberto = False
    try:
        hb = agent_mod.saude_laco(_conn)
        laco_vivo, hb_ha_s = bool(hb.get("lacoVivo")), hb.get("haS")
    except Exception:  # noqa: BLE001
        laco_vivo, hb_ha_s = None, None
    # 2026-12-12 (REGRA-03): aditivo — true quando a grade do dia caiu no
    # envelope seguro por falta de vigência cadastrada (pregao._VIGENCIAS).
    from . import pregao as _pregao  # import local: mesmo padrão de market_status
    try:
        motor_modo = motor_insumos.modo()
    except Exception:  # noqa: BLE001 — health nunca derruba
        motor_modo = None
    return {"ok": True, "build": SERVER_BUILD_ID, "lacoVivo": laco_vivo,
            "heartbeatHaS": hb_ha_s, "degradado": bool(pregao_aberto and laco_vivo is not True),
            "gradeAConfirmar": _pregao.grade_a_confirmar_hoje(),
            "processoIniciadoEm": _PROCESSO_INICIADO_EM, "motorModo": motor_modo}


# ADR-23 (Fase 4) — contrato mínimo de observabilidade publicado para o
# console admin.semente.dev agregar. Na RAIZ (não sob /api/): o contrato é
# literalmente "GET <sistema>/observabilidade" — precisa vir ANTES do mount
# catch-all da raiz no fim do arquivo, senão ele engole o caminho (mesma
# classe de defeito que /admin já tinha que evitar; ver
# test_observabilidade_registrada_antes_do_mount_raiz).
#
# Autenticação — dois caminhos, NUNCA público (T-eqm-06): chave de máquina
# (X-Observabilidade-Chave, comparação constant-time) OU sessão com
# observabilidade.ver. B3_OBSERVABILIDADE_CHAVE ausente/vazia desliga o
# caminho de máquina (fail-closed) — não vira "qualquer um passa". Não usa
# Depends(require_permission(...)) porque aquele exige sessão e não conhece
# a chave de máquina; os dois caminhos são resolvidos aqui no corpo.
@app.get("/observabilidade")
async def observabilidade_raiz(request: Request):
    chave_recebida = request.headers.get("x-observabilidade-chave") or ""
    chave_esperada = os.environ.get("B3_OBSERVABILIDADE_CHAVE") or ""
    via_chave_maquina = bool(chave_esperada) and hmac.compare_digest(chave_recebida, chave_esperada)
    if not via_chave_maquina:
        cabecalho_auth = request.headers.get("authorization") or ""
        partes = cabecalho_auth.split(None, 1)
        user = None
        if len(partes) == 2 and partes[0].lower() == "bearer":
            user = auth.resolve_session(_conn, partes[1].strip())
        if not user:
            raise HTTPException(401, "Autenticação necessária: chave de máquina (X-Observabilidade-Chave) ou sessão administrativa.")
        rbac.ensure_bootstrap_role(_conn, user)
        if "observabilidade.ver" not in rbac.permissions_for_user(_conn, user["id"]):
            raise HTTPException(403, "Requer a permissão 'observabilidade.ver'.")

    # Nenhuma coleta nova, nenhuma chamada a fonte externa aqui dentro — é
    # uma rota de STATUS e não pode gastar orçamento da brapi nem cota de
    # LLM. Tudo abaixo já existe (agent.status_snapshot, brapi_budget,
    # obslog, timing_watch) — só rearranjado no formato do contrato.
    snap = agent_mod.status_snapshot(_conn)
    orcamento = brapi_budget.snapshot()
    logs = obslog.stats()

    alertas = []
    if snap["killSwitch"]:
        alertas.append({
            "severidade": "critico", "titulo": "Execução automática desligada (kill-switch)",
            "detalhe": "O Operador não executa ordens automáticas enquanto o kill-switch estiver ligado.",
            "acao": "Desligar em Execução automática",
        })
    if not snap["heartbeat"]["lacoVivo"]:
        alertas.append({
            "severidade": "critico", "titulo": "Laço do agente sem heartbeat recente",
            "detalhe": "O ciclo do Operador não bateu dentro da janela esperada.",
            "acao": "Ver Perfil → Observabilidade",
        })
    if snap["killSwitch"] and snap["ordensPendentes"]["total"] > 0:
        # C-35/incidente v1.0: kill-switch ligado + ordem pendente presa é
        # exatamente o mascaramento que já derrubou a base por 2,5 dias.
        alertas.append({
            "severidade": "critico", "titulo": "Ordens pendentes com kill-switch ligado",
            "detalhe": f"{snap['ordensPendentes']['total']} ordem(ns) pendente(s) presa(s) enquanto o Operador está desligado.",
            "acao": "Revisar ordens pendentes",
        })
    if timing_watch.kill_switch_on():
        alertas.append({
            "severidade": "atencao", "titulo": "Push do gatilho desligado (2º kill-switch)",
            "detalhe": "Avisos automáticos de gatilho de timing não estão sendo enviados.",
            "acao": "Ver Perfil → Observabilidade",
        })
    for fatia, info in (orcamento.get("fatias") or {}).items():
        if info.get("degradado"):
            alertas.append({
                "severidade": "atencao", "titulo": f"Orçamento da brapi degradado (fatia '{fatia}')",
                "detalhe": "A fatia passou de 80% do limite diário de requisições.",
                "acao": "Ver Perfil → Observabilidade",
            })
    erros_desde_boot = sum((v or {}).get("error", 0) for v in (logs.get("porCategoria") or {}).values())
    if erros_desde_boot > 0:
        alertas.append({
            "severidade": "atencao", "titulo": f"{erros_desde_boot} erro(s) registrado(s) desde o boot",
            "detalhe": "Erros no log estruturado desde a última subida do processo.",
            "acao": "Perfil → Observabilidade",
        })

    # Semáforo derivado da PRÓPRIA lista — nunca uma segunda regra paralela
    # que possa discordar dela (o defeito clássico deste tipo de endpoint).
    situacao = "critico" if any(a["severidade"] == "critico" for a in alertas) else ("atencao" if alertas else "ok")

    proximas = []
    if snap.get("proximaPassadaEmS") is not None:
        proximas.append({"tipo": "passada_agente", "emS": snap["proximaPassadaEmS"]})
    radar = snap.get("radarDiario") or {}
    if radar.get("date"):
        proximas.append({"tipo": "radar_diario", "data": radar.get("date"), "atLabel": radar.get("atLabel")})

    return {
        "situacao": situacao,
        "alertas": alertas,
        # já vem da mais recente para a mais antiga (agent.RUN_HISTORY).
        # Contagens, nunca identidade — mesma regra de ordensPendentes/
        # protecaoSemOperador em status_snapshot.
        "ultimas_execucoes": [
            {"quando": p.get("at"), "duracaoS": p.get("duracaoS"), "usuarios": p.get("usuarios"),
             "executadas": p.get("executadas"), "erros": p.get("erros") or []}
            for p in (snap.get("passadas") or [])[:10]
        ],
        "proximas": proximas,
    }


# Fase 2 (MERC-01/D-08): status real do pregão, consumido pela tela de LOGIN
# ANTES de autenticar — por isso é PÚBLICA de propósito, sem
# `Depends(current_scope)`/`require_user` e sem NENHUM parâmetro de sessão
# (essa ausência é a própria mitigação de T-02-08: a rota não pode nem
# acidentalmente ler estado de usuário). É segura porque devolve só um
# booleano de calendário público — nenhum `user_id`, nada de carteira —
# calculado inteiramente por `pregao.py` (fonte única), nunca recalculado
# aqui.
@app.get("/api/market/status")
async def market_status():
    from . import pregao  # import local: sem ciclo (mesmo padrão de agent.py:216)
    agora = pregao.agora_brt()
    g = pregao.grade(agora.date())  # 2026-12-12: grade POR DATA (quick 261212-men)
    return {
        "aberto": pregao.in_market_hours(),
        "diaDePregao": pregao.is_trading_day(agora.date()),
        "abertura": "%02d:%02d" % g.abertura,
        "fechamento": "%02d:%02d" % g.fechamento,
        "regime": g.regime,  # aditivo: deixa visível quando está no envelope seguro
        "agoraBRT": agora.strftime("%d/%m %H:%M"),
        "afterMarket": pregao.after_market_ligado(),
        "devForcado": pregao.dev_mercado_aberto_forcado(),
    }


@app.get("/api/state")
async def get_state(scope: Optional[str] = Depends(current_scope)):
    return store.public_state(_conn, user_id=scope)


# ---- Config (persistente no servidor / web) ----
@app.put("/api/config")
async def put_config(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    store.set_config(_conn, body or {}, user_id=scope)
    return store.public_state(_conn, user_id=scope)


@app.post("/api/config/test")
async def test_config(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    cfg = dict(store.get(_conn, "config", user_id=scope))
    cfg.update({k: v for k, v in (body or {}).items() if v is not None})
    if isinstance(body, dict) and body.get("apiKey") == "":
        cfg.pop("apiKey", None)
    return await llm.test_connection(cfg)


@app.post("/api/reset")
async def reset(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    """Recomeca a carteira simulada do zero, com o orcamento inicial."""
    return store.reset_portfolio(_conn, user_id=scope)


# ---- Skill ----
@app.put("/api/skill")
async def put_skill(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    # FASE 8B (R2): body.modo escolhe a seção (skill × skillOperador)
    store.set_skill(_conn, body.get("name"), body.get("text"), user_id=scope, modo=body.get("modo"))
    return store.public_state(_conn, user_id=scope)


@app.post("/api/skill/restore")
async def restore_skill(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    store.restore_skill(_conn, user_id=scope, modo=(body or {}).get("modo"))
    return store.public_state(_conn, user_id=scope)


# ---- Config de LLMs e Prompts (FASE 2) ----
@app.put("/api/llm-prompts")
async def put_llm_prompts(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    store.set_llm_prompts(_conn, body or {}, user_id=scope)
    return store.public_state(_conn, user_id=scope)


# ---- Watchlist ----
# 25-06: código da recusa por limite de watchlist, publicado no `detail` das
# DUAS rotas abaixo. Por que existe: `api.js` já extrai `detail.code`/`detail`
# do corpo de erro desde a aba Opções (2026-09-10) e o comentário de lá diz,
# por escrito, que NENHUM consumidor lia isso — infraestrutura pronta e ociosa.
# Estas são as duas ÚNICAS rotas que hoje devolvem 402 CRU ao cliente (o gate
# de análise tem o 402 capturado e convertido em 200 com fallback
# determinístico antes de chegar ao front, FIX-C01), e sem o par
# (código, número) o app só teria a frase para adivinhar qual recusa é esta —
# o mesmo acoplamento por substring que o 25-04 removeu da aba Opções.
#
# Diferença deliberada para o 402 de `_gate_analise`: LÁ o `detail` continua
# STRING (25-04, decisão registrada — o app lê aquele texto direto e um dict
# viraria `[object Object]`). Aqui o `detail` vira dict porque `message`
# carrega a MESMA frase de antes e `enrichErrorMessage` (`web/src/api.js`) já
# usa `d.message` como base quando o detail é objeto: o texto que chega ao
# usuário não muda, o número passa a chegar junto.
COD_WATCHLIST = "watchlist_limite"


def _recusa_de_watchlist(reason: str, plano: dict, usado: int) -> HTTPException:
    """402 estruturado das duas rotas de watchlist.

    `message` é a frase de `plan.can_grow_watchlist_to`/`can_add_ticker`
    VERBATIM — é o que preserva o conteúdo dos testes de Fase 12 com uma
    mudança de caminho de acesso, não de texto. `usado` tem o MESMO
    significado nas duas rotas (quantos ativos a conta tem HOJE, antes da
    tentativa); um campo que mudasse de sentido entre as rotas produziria
    número errado na tela compartilhada que o consome.
    """
    return HTTPException(402, {
        "code": COD_WATCHLIST,
        "message": reason,
        "limite": plano.get("max_watchlist"),
        "usado": usado,
    })


@app.post("/api/snapshot")
async def post_snapshot(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    """Fase B1: grava o snapshot de patrimonio do dia (um por dia; sobrescreve)."""
    store.upsert_snapshot(_conn, body or {}, user_id=scope)
    return store.public_state(_conn, user_id=scope)


@app.put("/api/watchlist")
async def put_watchlist(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    # Fase 12 (CAP-01/D-02): este endpoint era o bypass do cap (front usa
    # ele no quick-add do push e na selecao em massa do catalogo). Compara o
    # tamanho NORMALIZADO (nao o cru do body, senao ticker desconhecido/
    # repetido gera recusa falsa — CAP-05). So barra CRESCIMENTO (D-03);
    # quem ja tinha mais de 10 nao perde nada (D-04, grandfather clause).
    novos = body.get("tickers")
    if novos is not None and not isinstance(novos, list):
        # WR-03 (12-REVIEW.md): sem isto, um `tickers` truthy nao-lista (string,
        # bool, dict) cai direto em normalize_watchlist — uma string itera por
        # CARACTERE (zera a watchlist em silencio, 200) e um bool nao-iteravel
        # estoura TypeError sem tratamento (vira 500 opaco pro cliente).
        raise HTTPException(400, "tickers deve ser uma lista de codigos.")
    novos = novos or []
    # WR-01 (12-REVIEW.md): leitura+checagem+escrita precisam da MESMA trava —
    # sem ela, dois PUT concorrentes leem o mesmo `atual` e o gate compara
    # contra um estado que já ficou stale quando a escrita acontece.
    with store.WATCHLIST_LOCK:
        final = store.normalize_watchlist(_conn, novos, user_id=scope)
        atual = store.get(_conn, "watchlist", user_id=scope)
        if len(final) > len(atual):
            # WR-02 (12-REVIEW.md): hook honesto pro caso BULK — can_add_ticker
            # espera "tamanho ANTES de uma adição"; aqui é uma troca da lista
            # inteira, então comparamos o tamanho FINAL direto, sem valor sintético.
            # 25-04: o teto vem do catálogo (`_plano_efetivo`), não mais do
            # literal do dict — mesma função de gate, mesma frase de recusa.
            plano = _plano_efetivo(scope)
            allowed, reason = plan.can_grow_watchlist_to(len(final), plan=plano)
            if not allowed:
                # 25-06: `usado` é `len(atual)` (o tamanho de HOJE), não
                # `len(final)` (o tamanho PEDIDO) — ver `_recusa_de_watchlist`.
                raise _recusa_de_watchlist(reason, plano, len(atual))
        store.set_watchlist(_conn, novos, user_id=scope)
    return store.public_state(_conn, user_id=scope)




@app.post("/api/watchlist/add")
async def watchlist_add(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    """Adiciona um ticker digitado pelo usuario. A EXISTENCIA e confirmada pelo
    Yahoo Finance (sufixo .SA) — a IA nao decide isso."""
    t = _normalize_ticker(str(body.get("ticker", "")))
    if not t or len(t) < 4:
        raise HTTPException(400, "Informe um ticker valido da B3 (ex.: PETR4).")
    try:
        q = await candle_provider.get_quote(t)
        transient = False
    except yahoo.QuoteUnavailable:
        q, transient = None, True
    except Exception:
        q, transient = None, False
    res = tickers.validation_outcome(q, transient)
    if res["status"] == "unavailable":
        raise HTTPException(503, "Cotacoes indisponiveis no momento (Yahoo). Tente novamente em instantes.")
    if res["status"] != "ok":
        raise HTTPException(404, f"Ticker {t} nao encontrado na B3 (Yahoo Finance). Verifique o codigo.")
    name = res["n"]
    # WR-01 (12-REVIEW.md): leitura+checagem+escrita precisam da MESMA trava —
    # sem ela, dois ADD concorrentes de tickers DIFERENTES leem o mesmo `wl`
    # e o último a escrever `wl + [t]` sobrescreve a adição do outro.
    with store.WATCHLIST_LOCK:
        # GANCHO FREEMIUM (hoje sempre permite): limite de ativos do tier gratuito.
        # 25-04: idem ao PUT — o limite passa a vir do catálogo de planos.
        plano = _plano_efetivo(scope)
        atual = store.get(_conn, "watchlist", user_id=scope)
        allowed, reason = plan.can_add_ticker(len(atual), plan=plano)
        if not allowed:
            # 402 Payment Required (fase futura). 25-06: estruturado — o
            # tamanho pré-adição é o que esta rota já calculava.
            raise _recusa_de_watchlist(reason, plano, len(atual))
        store.add_custom(_conn, t, name, user_id=scope)
        wl = store.get(_conn, "watchlist", user_id=scope)
        if t not in wl:
            store.set_watchlist(_conn, wl + [t], user_id=scope)
    out = store.public_state(_conn, user_id=scope)
    out["added"] = {"t": t, "n": name, "price": res["price"], "change": res["change"]}
    return out


@app.get("/api/watchlist/quota")
async def watchlist_quota(scope: Optional[str] = Depends(current_scope)):
    """Fase 13 (CAP-06/CAP-12): fonte unica de `count`/`limit`/`planId` da
    watchlist para o cliente — o `deviceStore` do iOS grava direto no
    localStorage e NAO pode hardcodar `10`; este endpoint e a UNICA fonte
    de `max_watchlist` fora de `plan.py`. Contrato travado (consumido pelos
    planos 02/03): {"count": int, "limit": int|null, "planId": "free"|"pro"}.
    `limit` null == plano sem teto (pro) — o front OMITE o contador (D-03).
    Read-only: nao muta estado, so le.

    DIFERENCA deliberada em relacao a `/api/ai/quota`: NAO ha early-return
    especial para escopo anonimo. `_plano_do_escopo(None)` ja degrada para
    `plan.ACTIVE_PLAN` (= PLAN_FREE, fail-closed), e a watchlist anonima
    existe de verdade no balde `user_id=None` — anonimo recebe `limit: 10`
    real, coerente com o gate que `POST /api/watchlist/add` ja aplica ao
    mesmo escopo desde a Fase 12."""
    # 25-04: `limit` é o que o gate vai aplicar, resolvido pelo catálogo — esta
    # rota é a UNICA fonte de `max_watchlist` fora de `plan.py` (o `deviceStore`
    # do iOS não pode hardcodar 10), e publicar aqui um número diferente do que
    # barra no `POST /add` seria mentir para o contador da tela.
    plano = _plano_efetivo(scope)
    count = len(store.get(_conn, "watchlist", user_id=scope) or [])
    return {"count": count, "limit": plano.get("max_watchlist"), "planId": plano.get("id")}


@app.put("/api/profile")
async def put_profile(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    store.set_profile(_conn, body or {}, user_id=scope)
    return store.public_state(_conn, user_id=scope)


@app.get("/api/validate/{ticker}")
async def validate(ticker: str, scope: Optional[str] = Depends(current_scope)):
    """Confirma no Yahoo (sufixo .SA) se o ticker existe. Nao altera estado —
    usado pelo app nativo, que guarda o custom no proprio aparelho."""
    t = _normalize_ticker(ticker)
    if not t or len(t) < 4:
        raise HTTPException(400, "Informe um ticker valido da B3 (ex.: PETR4).")
    try:
        q = await candle_provider.get_quote(t)
        transient = False
    except yahoo.QuoteUnavailable:
        q, transient = None, True
    except Exception:
        q, transient = None, False
    res = tickers.validation_outcome(q, transient)
    if res["status"] == "unavailable":
        raise HTTPException(503, "Cotacoes indisponiveis no momento (Yahoo). Tente novamente em instantes.")
    if res["status"] != "ok":
        raise HTTPException(404, f"Ticker {t} nao encontrado na B3 (Yahoo Finance). Verifique o codigo.")
    return {"ok": True, "t": res["t"], "n": res["n"], "price": res["price"], "change": res["change"]}


# ---- Cotacoes ----
@app.get("/api/quotes")
async def quotes(symbols: Optional[str] = None, scope: Optional[str] = Depends(current_scope)):
    if symbols:
        wanted = [_normalize_ticker(s) for s in symbols.split(",")]
        wanted = [w for w in wanted if len(w) >= 4]
    else:
        wl = store.get(_conn, "watchlist", user_id=scope)
        pos = [p["t"] for p in store.get(_conn, "positions", user_id=scope)]
        wanted = list(dict.fromkeys(wl + pos))
    data = await candle_provider.get_quotes(wanted)
    return {"quotes": data, "at": now_str()}


@app.get("/api/history/{ticker}")
async def history(ticker: str, period: Optional[str] = None, scope: Optional[str] = Depends(current_scope)):
    t = _normalize_ticker(ticker)
    if len(t) < 4:
        raise HTTPException(400, "Ticker invalido.")
    h = await candle_provider.get_history(t, rng=candles_mod.period_to_range(period))  # Objetivo 4
    h["candles"] = indicators.sanitize_candles(h.get("candles"))
    return h


# FIX-C03: série diária do Ibovespa para o Passo 8 comparar com a carteira
# simulada. Sem parâmetro de símbolo — `benchmark.SIMBOLO` é constante,
# nunca vem do cliente (T-04-04: senão a rota vira proxy aberto pro Yahoo).
# `scope` fica só por consistência com as demais rotas de dado de mercado;
# a curva é pública, não decide nada por conta.
@app.get("/api/benchmark/ibov")
async def benchmark_ibov(period: Optional[str] = None, scope: Optional[str] = Depends(current_scope)):
    try:
        return await benchmark.serie_ibov(period)
    except benchmark.BenchmarkIndisponivel:
        raise HTTPException(502, "Comparação com o Ibovespa indisponível agora.")


# ---- Analise tecnica: candles + indicadores (serie continua ~1 ano) ----
_TECH_KEEP = 252         # ~1 ano util exibido (calculo usa warmup maior)
import re as _re
def _normalize_ticker(s: str) -> str:
    return tickers.normalize_ticker(s)





@app.get("/api/technical/models")
async def technical_model_list(scope: Optional[str] = Depends(current_scope)):
    return {"models": [{"id": k, **v} for k, v in technical_models.MODELS.items()]}


async def _options_status_for_llm(t: str) -> dict:
    try:
        chain = await _get_options_for_status(t)
        calls = chain.get("calls") or []
        puts = chain.get("puts") or []
        return {
            "available": bool((chain.get("expirations") or []) or calls or puts),
            "source": chain.get("source") or options_provider.provider_name(),
            "expiration": chain.get("expiration"),
            "expirationsCount": len(chain.get("expirations") or []),
            "callsCount": len(calls),
            "putsCount": len(puts),
            "warning": chain.get("warning"),
        }
    except Exception as e:  # noqa: BLE001
        return {
            "available": False,
            "source": options_provider.provider_name(),
            "reason": str(e) or "O provedor de opções não retornou cadeia para este ativo.",
        }

def _degradado_spot() -> bool:
    """C-30 (REPORT-01): indicador de orçamento nunca pode derrubar o painel
    técnico. Devolve False quando o provedor vigente não é brapi (não existe
    orçamento brapi para degradar) ou quando o cálculo falha por qualquer
    motivo — principio 4 do CLAUDE.md exige mostrar o estado correto, e
    "não sei" aqui é False, nunca uma invenção."""
    try:
        if candle_provider.provider_name() != "brapi":
            return False
        return bool(brapi_budget.degradado("spot"))
    except Exception:  # noqa: BLE001
        return False


@app.get("/api/technicals/{ticker}")
async def technicals(ticker: str, period: Optional[str] = None, scope: Optional[str] = Depends(current_scope)):
    t = _normalize_ticker(ticker)
    if len(t) < 4:
        raise HTTPException(400, "Ticker invalido.")
    # FASE 1 (STU): o gráfico mostra EXATAMENTE os números que N1/N2/N3 leem —
    # candle_cache + compute + slice agora vivem no snapshot, fonte única.
    # O cache de payload de 10 min foi removido: ele mascarava snapshots mais
    # novos (gráfico com snapshotId diferente do Radar); o STU já é fingerprint-
    # cached e o candle_cache já protege a rede (fresh < 45s).
    try:
        snap = await technical_snapshot.get(t, period, lambda rng: candle_provider.get_history(t, rng=rng))
    except ValueError:
        raise HTTPException(502, "Sem historico para " + t)
    payload = {
        "t": t,
        "currency": snap.get("currency", "BRL"),
        "candles": snap["candles"],
        "indicators": snap["indicators"],
        "summary": snap["summary"],
        "periodChangePct": snap["variacaoPeriodoPct"],
        "snapshotId": snap["snapshotId"],
        "snapshotAt": snap["asOf"],
        "at": now_str(),
        # C-11/C-30 (REPORT-01): proveniência real do dado + estado do
        # orçamento brapi (TTL 3x quando degradado), para o painel técnico
        # nunca mais afirmar uma fonte fixa incorreta nem esconder dado mais
        # velho que o habitual.
        "source": snap.get("source"),
        "degradado": _degradado_spot(),
    }
    return payload


# ---- BLOCO D: AutoFill nativo do iOS (Chaveiro) ----
# O iOS só oferece usuário+senha salvos dentro do app se o domínio declarar o
# vínculo via este arquivo + capability "Associated Domains" no Xcode com
# `webcredentials:boris.semente.dev`. O appID vem da env
# B3_APPLE_APP_ID no formato TEAMID.bundleid (ex.: ABCDE12345.com.b3.agente).
@app.get("/.well-known/apple-app-site-association")
async def apple_app_site_association():
    app_id = os.environ.get("B3_APPLE_APP_ID", "").strip()
    apps = [app_id] if app_id else []
    return JSONResponse({"webcredentials": {"apps": apps}}, media_type="application/json")


# ---- BLOCO 3: Radar de mercado ----
# Varre o universo (default: aproximação do IBOV; sobreponível por env
# B3_SCAN_UNIVERSE ou ?tickers=) com o período do usuário e devolve a lista
# rankeada de condições técnicas detectadas + disclaimer no payload. A 1ª
# varredura aquece o candle_cache (pode levar dezenas de segundos); as
# seguintes são rápidas (cache fresh/delta + cache do resultado por 60s).
# qa/36 (F10.2): anexa o fundamento (score A/B/C + métricas) a cada ativo do
# scan — SÓ do cache (get_cached nunca vai à rede; o job semanal aquece). Fora
# do scanner de propósito: mantém o scanner sem dependência de db e o
# fundamento atualiza independente do resultado do dia. Ticker não aquecido →
# sem campo (a UI mostra "sem dado"), nunca inferência.
def _enrich_fundamentos_sync(payload: dict) -> dict:
    # Best-effort TOTAL: o fundamento é um overlay — NADA aqui pode derrubar o
    # scan (o Radar/Mesa é core). Qualquer falha → devolve o payload intacto.
    try:
        results = (payload or {}).get("results")
        if not isinstance(results, list):
            return payload
        for r in results:
            f = fundamentals.get_cached(_conn, r.get("ticker") or "")
            if f and f.get("score"):
                r["fundamento"] = {k: f.get(k) for k in
                                   ("score", "pl", "roe", "dy", "margemLiquida",
                                    "dividaEbitda", "crescReceita", "crescLucro",
                                    "setor", "referencia", "fonte")}
    except Exception as e:  # noqa: BLE001 — overlay nunca quebra o scan
        print(f"[fundamentals] enrich falhou (scan segue): {e}")
    return payload


async def _enrich_fundamentos(payload: dict) -> dict:
    """qa/42 (FinOps): o overlay faz UMA leitura SQLite por resultado — 74 no
    universo default. Rodava SÍNCRONO dentro do `async def scan`, travando o
    event loop inteiro (1 worker: ninguém mais é atendido). `db.py` é
    thread-local, então a thread tem conexão própria — seguro."""
    return await asyncio.to_thread(_enrich_fundamentos_sync, payload)


# qa/37 (F10.2): diagnóstico de fundamento por ticker — confirma a fonte real
# (bolsai/brapi) e o parse assim que a BOLSAI_API_KEY entra no Railway (o
# cliente da bolsai foi construído contra o formato documentado, sem validação
# ao vivo). Cache-first (TTL 7d); ?force=1 refaz o fetch. I/O bloqueante via
# thread (não congela o event loop). Dado público, sem escopo.
@app.get("/api/fundamentals/{ticker}")
async def fundamentals_one(ticker: str, force: Optional[int] = None):
    f = await asyncio.to_thread(fundamentals.get_fundamentals, _conn, ticker, force=bool(force))
    return {
        "ticker": ticker.upper(),
        "temChaveBolsai": bool(fundamentals._bolsai_key()),
        "fundamento": f,
    }


# Serializa a revalidação do Radar (varredura do universo inteiro): sem ele,
# o primeiro acesso após um fechamento de pregão dispara uma varredura por
# usuário simultâneo.
_revalida_radar = asyncio.Lock()


@app.get("/api/scan")
async def scan(period: Optional[str] = None, tickers: Optional[str] = None,
               force: Optional[int] = None, scope: Optional[str] = Depends(current_scope)):
    # FASE 4 (1.3) — Radar 1x/dia: subconjunto explícito (watchlist) segue
    # computando na hora (barato); universo completo serve o RESULTADO DO DIA
    # armazenado, e só recomputa no primeiro acesso do dia ou com ?force=1
    # (botão "Varrer novamente"). A varredura manual substitui a do dia.
    # qa/42 (FinOps): todo o I/O SQLite deste caminho vai para thread — o
    # overlay lê 74 linhas e o store_result grava ~150 KB de JSON; síncronos
    # aqui, congelavam o event loop a cada Radar.
    p = candles_mod.normalize_period(period)
    if tickers:
        payload = await scanner.run_scan(period=p, universe=tickers, fetch=candle_provider.get_history)
        # UM ATIVO, UMA LEITURA: o que a Watchlist acabou de calcular passa a
        # valer para o Radar também. Sem isto, as duas telas exibiam vereditos
        # contraditórios do mesmo papel durante o pregão.
        await asyncio.to_thread(radar_daily.merge_leituras, _conn, p, payload.get("results"))
        return await _enrich_fundamentos(payload)
    if not force:
        stored = await asyncio.to_thread(radar_daily.get_stored, _conn, p)
        if stored:
            return await _enrich_fundamentos(stored)
        # Vencida (um pregão fechou depois dela) e sem varredura do dia ainda.
        # O lock evita que N usuários abrindo o Radar no mesmo minuto disparem
        # N varreduras do universo inteiro — a 1ª grava, as demais servem.
        async with _revalida_radar:
            stored = await asyncio.to_thread(radar_daily.get_stored, _conn, p)
            if stored:
                return await _enrich_fundamentos(stored)
            payload = await scanner.run_scan(period=p, fetch=candle_provider.get_history)
            salvo = await asyncio.to_thread(radar_daily.store_result, _conn, p, payload,
                                            origem="revalidação")
            return await _enrich_fundamentos(salvo)
    payload = await scanner.run_scan(period=p, fetch=candle_provider.get_history)
    salvo = await asyncio.to_thread(radar_daily.store_result, _conn, p, payload, origem="manual")
    return await _enrich_fundamentos(salvo)


# FASE 1 (N1) — aprofundamento IA do Radar: híbrido por custo (scanner grátis
# varre tudo; IA só no top-N por confluência). Cache por (ticker, período, dia).
@app.get("/api/scan/progress")
async def scan_progress():
    """BLOCO B1 — progresso da varredura para o gauge da UI (sem auth: é
    telemetria de processo, sem dado de usuário)."""
    return dict(scanner.SCAN_PROGRESS)


@app.get("/api/scan/deep/estimate")
async def scan_deep_estimate(period: Optional[str] = None, topN: Optional[int] = None,
                             tickers: Optional[str] = None, appMode: Optional[str] = None,
                             scope: Optional[str] = Depends(current_scope)):
    """Custo ANTES de rodar: quantas chamadas novas de IA o deep fará agora."""
    p = candles_mod.normalize_period(period)
    cfg = store.get(_conn, "config", user_id=scope) or {}
    n = scan_deep.resolve_top_n(topN, cfg)
    # FASE 8B (B3): cache do deep é por MODO — iOS manda ?appMode; web usa a config
    modo = appMode or (cfg or {}).get("appMode")
    payload = await scanner.run_scan(period=p, universe=tickers, fetch=candle_provider.get_history)
    # Mesma identidade de leitor da rota que gasta — senão a estimativa promete
    # "já está em cache" e o deep cobra a chamada assim mesmo.
    leitor = scan_deep.leitor_fp(store.get(_conn, "profile", user_id=scope), cfg)
    return scan_deep.estimate(payload, n, p, modo=modo, leitor=leitor)


@app.post("/api/scan/deep")
async def scan_deep_run(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    p = candles_mod.normalize_period((body or {}).get("period"))
    config = (body or {}).get("config") or store.get(_conn, "config", user_id=scope) or {}
    # FASE 8B (B3): modo do cliente — o iOS manda appMode no corpo (local-first);
    # o web cai na config do escopo. Capturado ANTES do managed recriar a config.
    modo = (body or {}).get("appMode") or (config or {}).get("appMode")
    profile = (body or {}).get("profile") or store.get(_conn, "profile", user_id=scope)
    n = scan_deep.resolve_top_n((body or {}).get("topN"), config)
    # qa/42 (FinOps): `custo=n` — este request dispara ATÉ n chamadas de LLM
    # (1 por ticker do top-N). Reservar na cota impede o overrun de +9.
    ai_config, _consume_ai = _ai_apply_managed(scope, config, custo=n)  # cota/rate ANTES de gastar
    payload = await scanner.run_scan(period=p, universe=(body or {}).get("tickers"), fetch=candle_provider.get_history)
    # F1/A6b: a passada intraday GLOBAL (se fresca) vira o 2º timeframe REAL do
    # N1 — lida UMA vez por request (kv, sem fetch); por ticker só o resumo.
    from . import intraday as intraday_mod
    from . import timing as timing_mod
    intra_stored = await asyncio.to_thread(intraday_mod.get_stored, _conn)
    intra_fresca = intraday_mod.passada_fresca(intra_stored)

    async def deep_call(item):
        t = item["ticker"]
        # FASE 1 (STU): contexto E setups saem do MESMO snapshot do scan —
        # antes o deep refazia build_context com outro corte e podia divergir.
        snap = await technical_snapshot.get(t, p, lambda rng: candle_provider.get_history(t, rng=rng))
        sres = snap["setups"]
        plano = setups.plano_do_resultado(sres, close=snap.get("close"))
        setups_payload = {
            "snapshotId": snap["snapshotId"],
            "confluencia": sres.get("confluencia"), "veredito": sres.get("veredito"),
            "melhorSetup": sres.get("melhor"), "setups": sres.get("setups"),
            "condicoesDetectadas": snap["conditions"],
            # FASE 8B (B3): o plano determinístico entra no pacote — a mesa é
            # OBRIGADA a ser coerente com ele (regra 10 do OPERADOR_PRO).
            "planoOperacional": plano,
        }
        # F1/A6b: bloco intraday15m no pacote => dataQuality.multiTimeframe
        # vira true e o teto de `confianca` do N1 sobe para 'alta' (PROCESSO
        # §9). enriquecer_contexto é pura e copia — o snap é cacheado e
        # compartilhado; mutar o dict do cache vazaria o bloco.
        contexto = timing_mod.enriquecer_contexto(
            snap["context"], intraday_mod.resumo_do_ticker(intra_stored, t), intra_fresca)
        with llm.collect_usage() as _uso:  # qa/45: custo desta leitura do Radar
            res = await llm.analyze_deep(ai_config, profile, t, contexto, setups_payload, modo=modo)
        _consume_ai()  # cota gasta POR CHAMADA bem-sucedida (cache não gasta)
        try:
            ai_activity.registrar_uso(_conn, scope=scope, ticker=t, tipo="Radar", usos=_uso)
        except Exception as e:  # noqa: BLE001
            print(f"[ai-activity] registro N1 falhou p/ {t}: {e}")
        # qa/30 (Fase A): registra a análise pra autoavaliação futura (10
        # pregões — job em analysis_outcomes.py). Só quando há plano acionável
        # (COMPRAR/VENDER com stop/alvo1 definidos); AGUARDAR/NÃO OPERAR não
        # tem risco definido pra virar estatística. Best-effort: nunca derruba
        # a resposta ao usuário.
        try:
            if plano.get("decisao") in (setups.DECISAO_COMPRAR, setups.DECISAO_VENDER):
                analysis_outcomes.registrar(
                    _conn, ticker=t, modo=modo, tipo="n1",
                    modelo=f"{ai_config.get('provider')}:{ai_config.get('model')}",
                    setup=sres.get("melhor"), recomendacao=res.get("planoEstudo"),
                    stop=plano.get("stop"), alvo=plano.get("alvo1"),
                    preco=snap.get("close"), snapshot_id=snap.get("snapshotId"),
                    confianca=res.get("confianca"),  # qa/35 P2c: calibração declarada×real
                    # qa/44 (B, ADR-009): regime NO MOMENTO da análise — classificado
                    # aqui, não lido de snap (o A anexa regime ao resultado do SCAN,
                    # não ao snapshot técnico que o N1 recebe).
                    regime=regime.classificar(snap).get("regime"),
                    user_id=scope,
                    # ADR-015 / ADR15-01: `entrada`/`alvo2`/`rr2` reusam o `plano`
                    # já em escopo (não recalcular o plano do resultado nem
                    # refazer o snapshot). `alvo=plano.get("alvo1")` acima
                    # PERMANECE —
                    # trocar a barreira de resolução de alvo1 para alvo2 seria
                    # uma segunda mudança de comportamento fora do escopo deste
                    # plano (06-CONTEXT.md, ADR15-02, último bullet).
                    entrada=plano.get("entrada"), alvo2=plano.get("alvo2"), rr2=plano.get("rr2"),
                    confluencia=sres.get("confluencia"),
                    # setups.py:602-612 põe entrada=close (não o gatilho) quando o
                    # gatilho já rompeu dentro da zona de perseguição; nesse caso
                    # plano["tipo"] vale "a mercado (gatilho já rompido, dentro da
                    # zona)". Sem esse marcador o Plano 02 exigiria "toque no
                    # gatilho" num plano cuja entrada é IMEDIATA — um gap contra a
                    # posição no candle seguinte (o caso ADVERSO) viraria
                    # sem_gatilho e sairia do denominador: o mesmo viés otimista
                    # que o ADR-015 existe para matar. startswith("a mercado") e
                    # não igualdade com a frase inteira: o prefixo é o contrato,
                    # o resto da frase é explicação para humano.
                    entrada_a_mercado=str(plano.get("tipo") or "").startswith("a mercado"),
                )
        except Exception as e:  # noqa: BLE001 — registro é best-effort
            print(f"[analysis-outcomes] registro N1 falhou p/ {t}: {e}")
        return res

    try:
        # O cache do N1 é GLOBAL: sem a identidade do leitor, a leitura escrita
        # para um perfil era servida a outro, e a resposta paga com a chave de
        # um usuário ia para outro.
        return await scan_deep.run_deep(payload, n, p, deep_call, modo=modo,
                                        leitor=scan_deep.leitor_fp(profile, ai_config))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, llm.public_error(e))


def _preco_ref_marcos(quote, snap):
    """Preço de referência dos marcos que a IA explica: cotação ao vivo; sem ela,
    o último fechamento do snapshot. Sem nenhum dos dois -> None (o motor recusa
    com motivo; princípio 4: nunca inventar preço)."""
    p = (quote or {}).get("price")
    if p in (None, 0):
        p = (snap or {}).get("close")
    return p


def _posicao_aberta(scope, t):
    """Posição ABERTA do escopo (servidor, nunca o corpo) ou None — insumo da
    fonte única de marcos (debug 2026-10-23: plano gravado tem precedência)."""
    return next((p for p in store.get(_conn, "positions", user_id=scope) or [] if p.get("t") == t), None)


def _avg_da_posicao(scope, t):
    """Preço médio da posição ABERTA do escopo (fonte: servidor, nunca o corpo da
    requisição) ou None. Insumo de `marcos_da_posicao` (review WR-01)."""
    for p in store.get(_conn, "positions", user_id=scope) or []:
        if p.get("t") == t:
            a = p.get("avg")
            return a if isinstance(a, (int, float)) and not isinstance(a, bool) and a > 0 else None
    return None


def _proposal_do_motor(marcos):
    """Fase 50 / D-10: a ÚNICA proposta aplicável que uma rota de IA devolve —
    stop/alvo do motor quando válidos; nunca número vindo da LLM."""
    if marcos and marcos.get("valido"):
        return {"stop": marcos.get("stop"), "alvo": marcos.get("alvo")}
    return None


# ---- Analise pela LLM (config opcional no corpo, para o handset) ----
@app.post("/api/technical/analyze/{ticker}")
async def analyze_technical_model(ticker: str, body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    t = _normalize_ticker(ticker)
    if len(t) < 4:
        raise HTTPException(400, "Ticker invalido.")
    body = body or {}
    model = technical_models.normalize_model(body.get("model") or body.get("technicalModel"))
    config = body.get("config") or store.get(_conn, "config", user_id=scope)
    # FASE 8B (B3): captura o modo ANTES do managed (que pode recriar a config)
    modo = (config or {}).get("appMode")
    # FIX-C01: o gate de plano/cota pode negar (402, ex.: cota gerenciada
    # esgotada) — em vez de estourar pro cliente, marca a IA como indisponível
    # e segue com o fallback determinístico (nunca 502 por falta de crédito).
    ia_indisponivel = None
    _consume_ai = lambda: None
    try:
        config, _consume_ai = _gate_analise(scope, config)
    except HTTPException as e:
        if e.status_code == 402:
            ia_indisponivel = {"code": "quota", "mensagem": str(e.detail)}
        else:
            raise
    # FASE 8B (R2): a instrução do agente é POR MODO — a mesa usa a skill do
    # operador (iOS manda a certa no corpo; web escolhe pela config do escopo).
    skill = body.get("skill") or store.get(_conn, "skillOperador" if modo == "operador" else "skill", user_id=scope)
    profile = body.get("profile") or store.get(_conn, "profile", user_id=scope)
    account = body.get("account") or {
        "cash": store.get(_conn, "cash", user_id=scope),
        "budget": (store.get(_conn, "config", user_id=scope) or {}).get("initialBudget"),
    }
    try:
        quote = await candle_provider.get_quote(t)
    except Exception:
        quote = None
    # FASE 1 (STU): N2 lê o MESMO snapshot que o Radar (N1) — nunca refetch,
    # nunca recálculo. O contexto sai pronto do snapshot (com snapshotId e
    # setupsRadar); cotação ao vivo e posição do usuário entram POR FORA do
    # snapshot determinístico (não afetam o id).
    try:
        snap = await technical_snapshot.get(t, (config or {}).get("candlePeriod"),
                                            lambda rng: candle_provider.get_history(t, rng=rng))
    except ValueError:
        raise HTTPException(502, "Sem historico para " + t)
    opt_status = await _options_status_for_llm(t) if model in ("opcoes", "completo") else {"available": None, "reason": "Não consultado para este modelo."}
    context = dict(snap["context"])
    context["quote"] = quote or {}
    context["options"] = opt_status
    technical_models.refocus(context, model)
    # Fase 50 / D-10: os números de stop/alvo/R:R saem SÓ do motor; a IA os lê
    # em marcosMotor e explica. Sem marcos válidos a rota devolve proposal None.
    marcos = marcos_servico.marcos_para_posicao(snap, _preco_ref_marcos(quote, snap), avg=_avg_da_posicao(scope, t),
                                                  pos=_posicao_aberta(scope, t))
    context["marcosMotor"] = marcos
    # FASE 2 (2.4): reanálise SITUADA — a posição do usuário entra no pacote.
    if isinstance(body.get("position"), dict):
        context["userPosition"] = {k: body["position"].get(k) for k in ("qty", "avg", "stop", "alvo", "resultadoAtual")}
    # UM ATIVO, UMA LEITURA (camada de IA): a análise guardada continua válida
    # enquanto a PERGUNTA for a mesma. `promptFp` é o hash do prompt final —
    # muda o snapshot, o perfil, a conta, a posição, o modo ou o modelo, e ela
    # vence sozinha. Vale para os dois stores: o cliente manda a impressão do
    # que está exibindo e o servidor diz se ainda serve, sem gastar IA nem cota.
    #
    # Não é só economia: sem isto a análise NUNCA vencia — o `snapshotId` era
    # gravado e nunca comparado, então uma leitura de outro pregão ficava no
    # card ao lado do veredito fresco, sem nada dizendo a idade dela.
    prompt_fp = llm.prompt_fingerprint(config, skill, profile, account, t, context, modo=modo)
    # Na web o servidor guarda a análise, então ele consulta a PRÓPRIA cópia em
    # vez de confiar no que o cliente mandou — o `A.analyze` do front é
    # memoizado sem `analysis` nas dependências e enviaria uma impressão velha.
    # No aparelho (iOS manda `config`) nada é persistido aqui: aí vale a
    # impressão que o device envia, e ele fica com a cópia dele.
    guardada = None if body.get("config") else (store.get(_conn, "analyses", user_id=scope) or {}).get(t)
    fp_conhecida = body.get("promptFp") or (guardada or {}).get("promptFp")
    if fp_conhecida and fp_conhecida == prompt_fp:
        if guardada:
            return {"t": t, "quote": quote, "reaproveitada": True, **guardada}
        return {"t": t, "quote": quote, "reaproveitada": True, "promptFp": prompt_fp,
                "snapshotId": snap["snapshotId"], "snapshotAt": snap["asOf"], "at": now_str()}
    if ia_indisponivel is None:
        try:
            with llm.collect_usage() as _uso:  # qa/45: captura tokens desta chamada
                result = await llm.analyze_structured(config, skill, profile, account, t, context, modo=modo)
        except Exception as e:  # noqa: BLE001
            llm.log_falha_ia("technical/analyze", t, e)  # o fallback FIX-C01 mascarava a causa
            # T-04-01: SÓ o payload público sanitizado vira `mensagem` — nunca
            # str(e)/repr(e)/traceback (poderiam carregar chave/URL/host do provedor).
            pub = llm.ia_indisponivel_publico(e)  # quick 261015: sem texto cru do provedor
            ia_indisponivel = {**pub, "mensagem": pub["motivo"]}

    if ia_indisponivel is not None:
        # FIX-C01: sem IA disponível (gate ou chamada) — explicação mínima
        # determinística a partir do que o motor já calculou, no lugar de um
        # card vazio ou 502. Efêmera por desenho: NÃO consome cota, NÃO
        # persiste (o reuso por promptFp serviria o fallback pra sempre depois
        # que a chave voltasse) e NÃO alimenta ai_activity/analysis_outcomes.
        det = explicacao_det.montar(
            t, snap, modo=("operador" if modo == "operador" else "educacional"), quote=quote)
        payload = {
            "kpis": None,
            "detail": None,
            "proposal": None,
            "markdown": det["markdown"],
            "text": None,
            "model": model,
            "modelLabel": context.get("modelLabel"),
            "technicalContext": technical_models.compact_for_response(context),
            "candles": snap["periodBars"],
            "candlesSentToLLM": (context.get("historyStats") or {}).get("candlesSentToLLM"),
            "snapshotId": snap["snapshotId"],
            "snapshotAt": snap["asOf"],
            "promptFp": prompt_fp,
            "setupsRadar": context.get("setupsRadar"),
            "fundamento": None,
            "confiancaFinal": None,
            "rebaixadoPorFundamento": None,
            "at": now_str(),
            "fonte": "deterministico",
            "iaIndisponivel": ia_indisponivel,
            "verbetes": det["verbetes"],
            "semDados": det["semDados"],
        }
        return {"t": t, "quote": quote, **payload}

    try:
        ai_activity.registrar_uso(_conn, scope=scope, ticker=t, tipo="Análise", usos=_uso)
    except Exception as e:  # noqa: BLE001 — atividade é overlay, nunca quebra a análise
        print(f"[ai-activity] registro N2 falhou p/ {t}: {e}")
    _consume_ai()  # conta a cota só no sucesso
    # qa/30 (Fase A): registra a análise pra autoavaliação futura (N2, texto
    # livre — só entra na estatística quando o modelo devolveu proposal com
    # stop E alvo definidos; registrar() já descarta o resto). Best-effort.
    try:
        # Fase 50 D-10: o N2 não tem mais número próprio da IA (stop/alvo = None;
        # registrar() descarta); a série N1 (motor) segue medindo (ADR-015,
        # Adendo Fase 50).
        analysis_outcomes.registrar(
            _conn, ticker=t, modo=modo, tipo="n2",
            modelo=f"{config.get('provider')}:{config.get('model')}",
            setup=None, recomendacao=(result.get("kpis") or {}).get("recomendacao"),
            stop=None, alvo=None,
            preco=(quote or {}).get("price"), snapshot_id=snap.get("snapshotId"),
            # qa/35 P2c: no N2 a confiança declarada é a `conviccao` dos kpis
            # (Muito Alto|Alto|Médio|Baixo) — normalizar_confianca traduz.
            confianca=(result.get("kpis") or {}).get("conviccao"),
            # qa/44 (B, ADR-009): mesma classificação do N1, no momento da análise.
            regime=regime.classificar(snap).get("regime"),
            user_id=scope,
            # ADR-015 / ADR15-01: só `confluencia` — descritiva do snapshot,
            # sem o problema abaixo. `entrada`/`alvo2`/`rr2`/`entrada_a_mercado`
            # ficam de fora (None por default) DELIBERADAMENTE: no N2 o
            # stop/alvo (hoje None desde a Fase 50 D-10; antes vinham da
            # `proposal` da LLM, ancorada no preço de mercado do momento) não
            # pertencem a um plano determinístico — enxertar o `entrada` do
            # plano (que não está em escopo aqui, e não deve passar a estar)
            # produziria geometria incoerente (gatilho de um plano com
            # stop/alvo de outro), a mesma classe de erro que o ADR-015
            # corrige. Consequência que o Plano 02 honra explicitamente: um
            # registro N2 é metodologiaVersao=2 mas resolve pela âncora de
            # PREÇO, não pela de gatilho — a âncora efetiva é carimbada na
            # resolução (campo `ancora`), nunca inferida da versão.
            confluencia=(snap.get("setups") or {}).get("confluencia"),
        )
    except Exception as e:  # noqa: BLE001 — registro é best-effort
        print(f"[analysis-outcomes] registro N2 falhou p/ {t}: {e}")
    # qa/36 (F10.2): fundamento no N2 — busca INLINE (1 ticker, latência ok) +
    # rebaixamento de confiança quando técnica operável diverge de fundamento
    # fraco (score C). O fundamento NÃO muda o plano (stop/alvo/gatilho); só
    # filtra a confiança pra baixo. Best-effort: falha não derruba a análise.
    fundamento = None
    conf_final = analysis_outcomes.normalizar_confianca((result.get("kpis") or {}).get("conviccao"))
    rebaixado = False
    try:
        # get_fundamentals faz I/O de rede BLOQUEANTE (httpx síncrono) — roda
        # em thread para não congelar o event loop durante a resposta do N2.
        fundamento = await asyncio.to_thread(fundamentals.get_fundamentals, _conn, t)
        operavel = bool(marcos and marcos.get("valido"))  # Fase 50: operável = marcos do motor válidos
        conf_final, rebaixado = fundamentals.rebaixa_confianca(
            conf_final, (fundamento or {}).get("score"), operavel)
    except Exception as e:  # noqa: BLE001 — fundamento é overlay, nunca bloqueia
        print(f"[fundamentals] N2 falhou p/ {t}: {e}")
    payload = {
        "kpis": result.get("kpis"),
        "detail": result.get("detail"),
        # Fase 50 D-10: proposta aplicável = marcos do motor, nunca da LLM.
        "proposal": _proposal_do_motor(marcos),
        "marcos": marcos,
        "proposalOrigem": "motor",
        "markdown": result.get("markdown"),
        "text": result.get("text"),
        "model": model,
        "modelLabel": context.get("modelLabel"),
        "technicalContext": technical_models.compact_for_response(context),
        "candles": snap["periodBars"],
        "candlesSentToLLM": (context.get("historyStats") or {}).get("candlesSentToLLM"),
        "snapshotId": snap["snapshotId"],
        "snapshotAt": snap["asOf"],
        "promptFp": prompt_fp,   # identidade da pergunta — governa o reuso
        "setupsRadar": context.get("setupsRadar"),
        # qa/36: fundamento (score + métricas) + resultado do rebaixamento.
        "fundamento": fundamento,
        "confiancaFinal": conf_final,
        "rebaixadoPorFundamento": rebaixado,
        "at": now_str(),
        "fonte": "ia",
        "iaIndisponivel": None,
    }
    if not body.get("config"):
        store.set_analysis(_conn, t, payload, user_id=scope)
    return {"t": t, "quote": quote, **payload}


# A2a (auditoria de prompts): nenhum cliente ATUAL chama esta rota (o store
# usa o N2). Ela vive para builds antigos; este contador diz QUANDO ela morreu
# de verdade — zerado por deploy, visível em /api/obs/usage. Quando ficar em
# zero por algumas semanas de builds novos, aposentar a rota.
LEGACY_ANALYZE = {"count": 0, "last": None}


@app.post("/api/analyze/{ticker}")
async def analyze(ticker: str, body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    LEGACY_ANALYZE["count"] += 1
    LEGACY_ANALYZE["last"] = now_str()
    t = _normalize_ticker(ticker)
    if len(t) < 4:
        raise HTTPException(400, "Ticker invalido.")
    config = (body or {}).get("config") or store.get(_conn, "config", user_id=scope)
    # FASE 8B (B3)/FIX-C01: modo capturado ANTES do gate (que pode recriar a config).
    modo = (config or {}).get("appMode")
    # FIX-C01: mesmo padrão da rota nova — 402 vira fallback determinístico, nunca 502.
    ia_indisponivel = None
    _consume_ai = lambda: None
    try:
        # GANCHO FREEMIUM (hoje sempre permite) + C-33 (fase 5): contagem real do mes do usuario
        config, _consume_ai = _gate_analise(scope, config)
    except HTTPException as e:
        if e.status_code == 402:
            ia_indisponivel = {"code": "quota", "mensagem": str(e.detail)}
        else:
            raise
    skill = (body or {}).get("skill") or store.get(_conn, "skill", user_id=scope)
    profile = (body or {}).get("profile") or store.get(_conn, "profile", user_id=scope)
    # capital simulado disponivel: handset envia no corpo; web usa o estado
    account = (body or {}).get("account") or {
        "cash": store.get(_conn, "cash", user_id=scope),
        "budget": (store.get(_conn, "config", user_id=scope) or {}).get("initialBudget"),
    }
    try:
        quote = await candle_provider.get_quote(t)
    except Exception:
        quote = None
    # FASE 1 (STU): a mesma janela/candles do snapshot que N1/N2/N3 leem —
    # nada de fetch/slice paralelo (era o BLOCO C; a disciplina agora vive no
    # technical_snapshot, com o mesmo candle_cache por baixo).
    try:
        snap = await technical_snapshot.get(t, (config or {}).get("candlePeriod"),
                                            lambda rng: candle_provider.get_history(t, rng=rng))
    except ValueError:
        raise HTTPException(502, "Sem historico para " + t)
    history_data = {
        "candles": snap["candles"],
        "currency": snap.get("currency"),
        "periodLabel": snap["period"],
        "snapshotId": snap["snapshotId"],
        "snapshotAt": snap["asOf"],
    }
    if ia_indisponivel is None:
        try:
            with llm.collect_usage() as _uso:  # qa/45
                result = await llm.analyze(config, skill, profile, account, t, quote, history_data)
        except Exception as e:  # noqa: BLE001
            llm.log_falha_ia("analyze", t, e)  # o fallback FIX-C01 mascarava a causa
            pub = llm.ia_indisponivel_publico(e)  # quick 261015: sem texto cru do provedor
            ia_indisponivel = {**pub, "mensagem": pub["motivo"]}

    if ia_indisponivel is not None:
        # FIX-C01: mesmo fallback da rota nova (ver comentário lá) — efêmero,
        # sem custo, sem persistência.
        det = explicacao_det.montar(
            t, snap, modo=("operador" if modo == "operador" else "educacional"), quote=quote)
        payload = {
            "kpis": None,
            "detail": None,
            "proposal": None,
            "markdown": det["markdown"],
            "text": None,
            "snapshotId": snap["snapshotId"],
            "snapshotAt": snap["asOf"],
            "at": now_str(),
            "fonte": "deterministico",
            "iaIndisponivel": ia_indisponivel,
            "verbetes": det["verbetes"],
            "semDados": det["semDados"],
        }
        return {"t": t, "quote": quote, "candles": len(history_data["candles"]), **payload}

    try:
        ai_activity.registrar_uso(_conn, scope=scope, ticker=t, tipo="Análise", usos=_uso)
    except Exception as e:  # noqa: BLE001
        print(f"[ai-activity] registro (analyze) falhou p/ {t}: {e}")
    _consume_ai()  # conta a cota só no sucesso
    at = now_str()
    # Fase 50 D-10: proposta = marcos do motor (a rota legada não injeta o
    # pacote técnico na IA; só devolve o número do motor, nunca o da LLM).
    marcos = marcos_servico.marcos_para_posicao(snap, _preco_ref_marcos(quote, snap), avg=_avg_da_posicao(scope, t),
                                                  pos=_posicao_aberta(scope, t))
    payload = {
        "kpis": result.get("kpis"),
        "detail": result.get("detail"),
        "proposal": _proposal_do_motor(marcos),
        "marcos": marcos,
        "proposalOrigem": "motor",
        "markdown": result.get("markdown"),
        "text": result.get("text"),
        "snapshotId": snap["snapshotId"],
        "snapshotAt": snap["asOf"],
        "at": at,
        "fonte": "ia",
        "iaIndisponivel": None,
    }
    # persiste a ultima analise do ativo (versao web); o handset persiste no aparelho
    if not (body or {}).get("config"):
        store.set_analysis(_conn, t, payload, user_id=scope)
    return {"t": t, "quote": quote, "candles": len(history_data["candles"]), **payload}


# ---- Stop/alvo individual da carteira (FASE 3): prompt configurável + BYOK ----
@app.post("/api/carteira-stopalvo/{ticker}")
async def carteira_stopalvo(ticker: str, body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    t = _normalize_ticker(ticker)
    if len(t) < 4:
        raise HTTPException(400, "Ticker invalido.")
    config = (body or {}).get("config") or store.get(_conn, "config", user_id=scope)
    modo = (config or {}).get("appMode")  # FASE 8B (N4): antes do managed recriar a config
    config, _consume_ai = _ai_apply_managed(scope, config)
    profile = (body or {}).get("profile") or store.get(_conn, "profile", user_id=scope)
    account = (body or {}).get("account") or {
        "cash": store.get(_conn, "cash", user_id=scope),
        "budget": (store.get(_conn, "config", user_id=scope) or {}).get("initialBudget"),
    }
    # FASE 8B (N4): a coleção de prompts tem UMA versão por modo — professor
    # (carteiraStopAlvo) × mesa (carteiraStopAlvoOperador). O cliente pode
    # mandar o prompt explícito; sem ele, escolhemos pelo modo do escopo, com
    # fallback no educacional (contas antigas sem backfill).
    _lp = store.get(_conn, "llmPrompts", user_id=scope) or {}
    _key_prompt = "carteiraStopAlvoOperador" if modo == "operador" else "carteiraStopAlvo"
    prompt = (body or {}).get("prompt") or _lp.get(_key_prompt) or _lp.get("carteiraStopAlvo") or ""
    try:
        quote = await candle_provider.get_quote(t)
    except Exception:
        quote = None
    # FASE 1 (STU): o N3 responde OUTRA pergunta (gestão de risco) mas lê os
    # MESMOS números do snapshot que N1/N2 — ATR(14), suportes/resistências,
    # bandas, viés e os setups detectados — nunca um cálculo paralelo.
    snap = None
    try:
        snap = await technical_snapshot.get(t, (config or {}).get("candlePeriod"),
                                            lambda rng: candle_provider.get_history(t, rng=rng))
    except Exception:  # noqa: BLE001 — histórico indisponível não bloqueia (IA declara)
        snap = None
    history_data = {
        "candles": (snap or {}).get("candles") or [],
        "currency": (snap or {}).get("currency"),
        "periodLabel": (snap or {}).get("period") or candles_mod.normalize_period((config or {}).get("candlePeriod")),
    }
    tech_context = None
    if snap:
        _ctx = snap["context"]
        tech_context = {
            "snapshotId": snap["snapshotId"],
            "snapshotAt": snap["asOf"],
            "atr14": (_ctx.get("volatility") or {}).get("atr14"),
            "atr14Pct": (_ctx.get("volatility") or {}).get("atr14Pct"),
            "suportes": (_ctx.get("levels") or {}).get("supports"),
            "resistencias": (_ctx.get("levels") or {}).get("resistances"),
            "bandaSuperior": (_ctx.get("volatility") or {}).get("bollingerUpper"),
            "bandaInferior": (_ctx.get("volatility") or {}).get("bollingerLower"),
            "viesTendencia": (_ctx.get("trend") or {}).get("bias"),
            "minimaLocal": (_ctx.get("historyStats") or {}).get("low63"),
            "maximaLocal": (_ctx.get("historyStats") or {}).get("high63"),
            # Fase 50 D-10/D-18: marcosMotor (abaixo) substitui o antigo plano de
            # risco de referência — a IA não lê número concorrente.
            "setupsRadar": _ctx.get("setupsRadar"),
            "dataQuality": _ctx.get("dataQuality"),
        }
    # Fase 50 / D-10: marcos do MOTOR para a posição ao preço atual; a IA os
    # explica. Sem snapshot -> None (princípio 4: a IA declara insuficiência).
    marcos = marcos_servico.marcos_para_posicao(snap, _preco_ref_marcos(quote, snap), avg=_avg_da_posicao(scope, t),
                                                  pos=_posicao_aberta(scope, t)) if snap else None
    if tech_context is not None:
        tech_context["marcosMotor"] = marcos
    try:
        with llm.collect_usage() as _uso:  # qa/45
            res = await llm.analyze_carteira(config, profile, account, t, quote, history_data, prompt, tech_context=tech_context)
    except Exception as e:  # noqa: BLE001
        llm.log_falha_ia("carteira-stopalvo", t, e)  # debug 2026-10-14: a causa era invisível no servidor
        raise HTTPException(502, llm.public_error(e))
    try:
        ai_activity.registrar_uso(_conn, scope=scope, ticker=t, tipo="Carteira", usos=_uso)
    except Exception as e:  # noqa: BLE001
        print(f"[ai-activity] registro N3 falhou p/ {t}: {e}")
    _consume_ai()  # conta a cota só no sucesso
    # O proposal do motor SEMPRE sobrescreve o de `res` (a IA só explica).
    return {"t": t, "quote": quote, "at": now_str(),
            "snapshotId": (snap or {}).get("snapshotId"), "snapshotAt": (snap or {}).get("asOf"), **res,
            "proposal": _proposal_do_motor(marcos), "marcos": marcos, "proposalOrigem": "motor",
            "iaExplica": skill_ref.marcos_plano_txt("operador" if modo == "operador" else "educacional", "modal_ia_explica")}


# ---- Carteira (preco do servidor = cotacao atual) ----
# Fase 2 (MERC-02/03, D-01): fora do horário de pregão a ordem não executa ao
# preço do momento — vira PENDENTE, com caixa/posição reservados na hora do
# pedido (D-02/D-05/D-06), e só executa de verdade na abertura seguinte
# (scheduler, plano 02-03). O booleano "mercado fechado" NUNCA vem do corpo
# da requisição (T-02-10) — é sempre `pregao.in_market_hours()`, a autoridade
# do servidor, porque é ela que decide se a ordem escapa do preço do momento.
def _previa_confere(pc, previa):
    """R1 (quick 261026-epr): a `previa` do corpo é só para COMPARAR com o que o
    servidor calculou no preço executado (T-50-13: nunca gravada)."""
    if not pc.get("valido") or not isinstance(previa, dict):
        return False
    try:
        return all(abs(float(previa.get(k)) - float(pc[k])) <= _tolerancia_previa(float(pc[k]))
                   for k in ("stop", "alvo"))
    except (TypeError, ValueError):
        return False


def _tolerancia_previa(v):
    """Igualdade exata disparava 409 a cada centavo: o alvo projetado (1,5R) anda
    com o preço entre a cotação da tela e a do servidor. Até 1% (mín. R$ 0,01)
    a compra segue e grava o número DO SERVIDOR, que o toast mostra; acima disso
    o usuário revê. Espelho: `toleranciaPrevia` em web/src/persistence.js."""
    return max(0.01, abs(v) * PREVIA_TOLERANCIA_PCT)


PREVIA_TOLERANCIA_PCT = 0.01


def _exigir_reconfirmacao(pc, modo, price):
    """409 `previa_mudou`: devolve os marcos NOVOS (válidos ou não, com motivo)
    para o usuário rever. Não é ordem recusada: não entra no histórico."""
    marcos = {**pc, "precoRef": round(price, 2), "calculadoEm": store.now_str()}
    raise HTTPException(409, detail={"code": "previa_mudou", "marcos": marcos,
                                     "mensagem": skill_ref.marcos_plano_txt(modo, "compra_previa_mudou")})


@app.post("/api/buy")
async def buy(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    from . import pregao  # import local: sem ciclo (mesmo padrão de agent.py:216)
    t = str(body.get("t", "")).upper()
    # A-00/A-00b (auditoria de 2026-09-10): o antigo `int(body.get("qty") or 0)`
    # não filtrava NADA. `qty=-500` passava direto e `max(100, round(qty/100)*100)`,
    # adiante, coagia o negativo para o lote mínimo — a rota devolvia 200 e
    # EXECUTAVA a ordem (100 ações, caixa debitado); `qty=0` é falsy e escapava
    # pelo `or 0` no mesmo caminho; `qty="abc"` levantava `ValueError` sem
    # tratamento e virava 500 com o texto cru da exceção no corpo. A guarda já
    # existia nos dois irmãos (`/api/sell`, regressão F10-20260819, e
    # `/api/options/buy`) — a compra de ação ficou de fora porque aquela
    # regressão era específica de venda total silenciosa.
    # Distingue AUSENTE (None) de ZERO/NEGATIVO explícito, exatamente como a
    # venda: `qty` ausente continua caindo no lote mínimo de 100 (contrato da
    # rota, preservado); só valor explícito inválido é rejeitado.
    qty_cru = body.get("qty")
    qty = 0
    motivo_qty = None
    if qty_cru is not None:
        try:
            qty = int(qty_cru)
        except (TypeError, ValueError):
            # histórico grava o valor CRU quando não converte — mesmo que a
            # venda faz (`registrar_rejeicao(..., _qty, ...)`).
            qty = qty_cru
            motivo_qty = f"Quantidade inválida: {qty_cru}. A compra usa lotes de 100."
        else:
            if qty <= 0:
                motivo_qty = f"Quantidade inválida: {qty}. A compra usa lotes de 100."
    t = _normalize_ticker(t)
    if len(t) < 4:
        # FIX-C02: toda tentativa REJEITADA de conta logada fica no histórico
        # — o balde anônimo é compartilhado (T-04-12/T-02-07), então não registra.
        if scope is not None:
            store.registrar_rejeicao(_conn, "COMPRA", t, qty, None,
                                      f"{t} não é um ativo reconhecido pelo simulador.",
                                      user_id=scope, origem="manual")
        raise HTTPException(400, "Ticker invalido.")
    if motivo_qty is not None:
        # Posição da guarda: DEPOIS do ticker (o histórico grava o ticker já
        # normalizado, T-04-03) e ANTES de `get_quote` — pedido inválido não
        # pode queimar requisição do orçamento da brapi (ADR-008, 15k/mês para
        # o app inteiro). Por isso `price=None`, como na rejeição de ticker
        # acima e nunca 0.0 (CLAUDE.md item 4); a venda grava `price` só porque
        # lá a cotação já tinha sido buscada por outro motivo. Fica antes da
        # bifurcação de pregão de propósito: o caminho de ordem PENDENTE tem a
        # mesma normalização de lote (`pending_orders.criar_compra`) e engolia
        # o negativo do mesmo jeito.
        if scope is not None:
            store.registrar_rejeicao(_conn, "COMPRA", t, qty, None, motivo_qty,
                                      user_id=scope, origem="manual")
        raise HTTPException(400, "Quantidade inválida.")
    # cotação continua sendo buscada mesmo com o mercado fechado: é ela que dá
    # o precoReferencia da reserva (D-02) — sem preço não dá para reservar.
    quote = await candle_provider.get_quote(t)
    if not quote or quote.get("price") is None:
        if scope is not None:
            store.registrar_rejeicao(_conn, "COMPRA", t, qty, None,
                                      f"Sem cotação disponível para {t} no momento do pedido.",
                                      user_id=scope, origem="manual")
        raise HTTPException(502, "Sem cotacao para " + t)
    price = quote["price"]

    # Fase 50 D-09/D-03: compra a partir de setup nasce com os marcos do MOTOR,
    # calculados AQUI no servidor a partir do snapshot — gatilho/invalidação do
    # `meta` do cliente são ignorados (T-50-13; só `meta["setup"]` é lido, como
    # nome). Snapshot e revalidação ficam ANTES do ORDER_LOCK: nunca segurar
    # lock atravessando await (T-50-16). Julgado no PREÇO EXECUTADO (perseguição
    # além de 0,5R, R:R < 1,5, geometria).
    # Esclarecimento da D-06 (Alex, 2026-10-21, 50-CONTEXT): compra MANUAL,
    # imediata ou pendente, nunca é recusada por qualidade do plano — com R:R
    # < 1,5 ou entrada além de 0,5R do gatilho executa SEM marcos e a resposta
    # diz por quê; a recusa vale só para a entrada automática.
    marcos = None
    marcos_motivo = None
    marcos_texto = None
    meta_cli = body.get("meta")
    setup_nome = meta_cli.get("setup") if isinstance(meta_cli, dict) else None
    # quick 261026-epr: `protecao` explícita do cliente. "sem" = autorização do
    # usuário para entrar sem stop/alvo (nada é calculado); "motor" = marcos da
    # fonte única `marcos_para_compra` (a MESMA da prévia); ausente/outro valor =
    # comportamento antigo (só caminho de setup), por compatibilidade com builds
    # antigos do app. O cliente nunca manda número (T-50-13).
    protecao = body.get("protecao")
    if protecao == "sem":
        modo_marcos = (store.get(_conn, "config", user_id=scope) or {}).get("appMode")
        marcos_texto = skill_ref.marcos_plano_txt(modo_marcos, "compra_sem_marcos_autorizada", ticker=t)
    elif protecao == "motor":
        modo_marcos = (store.get(_conn, "config", user_id=scope) or {}).get("appMode")
        lado_baixa = isinstance(meta_cli, dict) and meta_cli.get("lado") == "baixa"
        # R3: soma de lote em posição que já tem stop/alvo válidos — o motor não
        # troca os marcos do usuário (store.buy já protege), então não há o que
        # prometer nem comparar com a prévia: pula o cálculo e a reconfirmação.
        pos_atual = _posicao_aberta(scope, t)
        mantem_marcos = False
        if pos_atual and isinstance(qty, int) and qty > 0:
            q_n = max(100, round(qty / 100) * 100)
            avg_proj = round((pos_atual["avg"] * pos_atual["qty"] + price * q_n) / (pos_atual["qty"] + q_n), 2)
            mantem_marcos = bool((pos_atual.get("stop") or pos_atual.get("alvo")) and not setups.validar_marcos(
                pos_atual.get("stop"), pos_atual.get("alvo"), preco=price, avg=avg_proj))
        snap_m = None if mantem_marcos else await marcos_servico.snapshot_canonico(t)
        if mantem_marcos:
            marcos_texto = skill_ref.marcos_plano_txt(modo_marcos, "compra_marcos_mantidos", ticker=t)
        elif not snap_m:
            marcos_motivo = "Sem dados técnicos para calcular os marcos agora."
            # R1: sem snapshot não há número para o usuário rever — pede reconfirmação
            _exigir_reconfirmacao({"valido": False, "motivo": marcos_motivo, "stop": None, "alvo": None},
                                  modo_marcos, price)
        else:
            pc = marcos_servico.marcos_para_compra(
                snap_m, None if lado_baixa else (setup_nome if isinstance(setup_nome, str) else None), price)
            # R1: `previa` do corpo serve SÓ PARA COMPARAR com o que o servidor
            # calculou no preço executado; nunca é gravada (T-50-13). Divergência
            # ou motor inválido -> 409 `previa_mudou`, nada é comprado nem entra
            # no histórico (não é ordem recusada, é pedido de reconfirmação).
            if not _previa_confere(pc, body.get("previa")):
                _exigir_reconfirmacao(pc, modo_marcos, price)
            if pc.get("valido"):
                marcos = {"stop": pc["stop"], "alvo": pc["alvo"],
                          "gatilho": pc.get("gatilho"), "invalidacao": pc.get("invalidacao")}
                marcos_texto = skill_ref.marcos_plano_txt(
                    modo_marcos, "compra_com_marcos", ticker=t, stop=skill_ref.num_br(pc["stop"]),
                    alvo=skill_ref.num_br(pc["alvo"]), rr=skill_ref.num_br(pc["rr"]))
            else:
                marcos_motivo = pc.get("motivo") or "O motor não traçou proteção agora."
        if marcos is None and not mantem_marcos:
            marcos_texto = skill_ref.marcos_plano_txt(modo_marcos, "compra_sem_marcos", ticker=t, motivo=marcos_motivo)
    elif isinstance(setup_nome, str) and setup_nome.strip() and (meta_cli or {}).get("lado") != "baixa":
        modo_marcos = (store.get(_conn, "config", user_id=scope) or {}).get("appMode")
        snap_m = await marcos_servico.snapshot_canonico(t)
        if not snap_m:
            marcos_motivo = "Sem dados técnicos para calcular os marcos agora."
        else:
            plano_m = marcos_servico.marcos_de_setup(snap_m, setup_nome.strip(), price)
            if plano_m["valido"]:
                rv = setups.revalidar_na_execucao(plano_m["stop"], plano_m["alvo"], price,
                                                  gatilho=plano_m["gatilho"], invalidacao=plano_m["invalidacao"])
                if rv["ok"]:
                    marcos = {"stop": plano_m["stop"], "alvo": plano_m["alvo"],
                              "gatilho": plano_m["gatilho"], "invalidacao": plano_m["invalidacao"]}
                    marcos_texto = skill_ref.marcos_plano_txt(
                        modo_marcos, "compra_com_marcos", ticker=t, stop=skill_ref.num_br(plano_m["stop"]),
                        alvo=skill_ref.num_br(plano_m["alvo"]), rr=skill_ref.num_br(rv["rr"]))
                else:
                    marcos_motivo = rv["motivo"]
            else:
                marcos_motivo = plano_m["motivo"]
        if marcos is None:
            marcos_texto = skill_ref.marcos_plano_txt(modo_marcos, "compra_sem_marcos", ticker=t, motivo=marcos_motivo)

    if pregao.in_market_hours():
        # T-02-35: caminho IMEDIATO e execução de PENDENTES (scheduler) escrevem
        # o mesmo cash/positions da mesma conta na janela da abertura — a
        # checagem de caixa e o débito precisam estar DENTRO da MESMA trava que
        # pending_orders usa, senão duas escritas concorrentes reservam/gastam
        # o mesmo caixa (lost update). A cotação (I/O de rede) já foi obtida
        # ACIMA, fora da trava — nunca segurar um lock atravessando um await.
        with store.ORDER_LOCK:
            # F10-20260819: `store.buy` normaliza qty pro lote de 100 mais
            # próximo ANTES de debitar — checar caixa com a qty bruta do
            # corpo permitia estourar o caixa (ex.: qty=150 passa na checagem
            # bruta mas store.buy debita 200). Normaliza AQUI, na mesma forma,
            # antes de comparar — espelha pending_orders.criar_compra.
            qty = max(100, round(qty / 100) * 100)
            cash_disp = store.get(_conn, "cash", user_id=scope)
            if qty * price > cash_disp:
                if scope is not None:
                    store.registrar_rejeicao(
                        _conn, "COMPRA", t, qty, price,
                        f"Caixa insuficiente para {qty} {t} a R$ {price} — disponível: R$ {cash_disp}.",
                        user_id=scope, origem="manual")
                raise HTTPException(400, "Caixa insuficiente.")
            marcos_aplicados = store.buy(_conn, t, qty, price, user_id=scope, meta=body.get("meta"),  # FASE 2 (2.4)
                                         marcos=({"stop": marcos["stop"], "alvo": marcos["alvo"]} if marcos else None))
        _disparar_ciclo_imediato(scope)  # 2026-08-07: reavalia na hora, não espera o próximo tick
        out = store.public_state(_conn, user_id=scope)
        out["priceUsed"] = round(price, 2)
        if marcos and not marcos_aplicados:
            # R3: lote somado a posição com marcos próprios — não prometer números novos
            marcos = None
            marcos_texto = skill_ref.marcos_plano_txt(
                (store.get(_conn, "config", user_id=scope) or {}).get("appMode"), "compra_marcos_mantidos", ticker=t)
        out["marcos"] = {"stop": marcos["stop"], "alvo": marcos["alvo"]} if marcos else None
        out["marcosMotivo"] = marcos_motivo
        out["marcosTexto"] = marcos_texto
        return out

    # Mercado fechado: vira ordem pendente (D-01).
    if scope is None:
        # T-02-07: o escopo anônimo é um balde kv COMPARTILHADO entre todos os
        # anônimos (App.jsx:669-674) — reservar caixa lá seria dinheiro de um
        # aparecendo para outro. Mesma razão o histórico de rejeição não grava.
        raise HTTPException(401, "Ordens fora do horário de pregão exigem conta conectada — "
                                  "entre para que a ordem fique guardada na sua carteira.")
    try:
        order = pending_orders.criar_compra(_conn, scope, t, qty, price, meta=body.get("meta"), marcos=marcos)
    except pending_orders.CaixaInsuficiente as e:
        # mesma normalização de lote que `criar_compra` já aplicou internamente
        # antes de recusar — o motivo grava a quantidade que de fato foi avaliada.
        qty_norm = max(100, round(qty / 100) * 100)
        cash_disp = store.get(_conn, "cash", user_id=scope)
        store.registrar_rejeicao(
            _conn, "COMPRA", t, qty_norm, price,
            f"Caixa insuficiente para {qty_norm} {t} a R$ {price} — disponível: R$ {cash_disp}.",
            user_id=scope, origem="manual")
        raise HTTPException(400, str(e))
    # sem _disparar_ciclo_imediato: não há posição nova para o agente avaliar ainda.
    out = store.public_state(_conn, user_id=scope)
    out["pendente"] = True
    out["order"] = order
    out["priceUsed"] = None
    out["precoReferencia"] = round(price, 2)
    out["marcos"] = marcos
    out["marcosMotivo"] = marcos_motivo
    if protecao == "sem":
        # R7: ordem PENDENTE ainda não comprou nada — o texto fala de ordem registrada
        marcos_texto = skill_ref.marcos_plano_txt(
            (store.get(_conn, "config", user_id=scope) or {}).get("appMode"), "ordem_sem_marcos_autorizada", ticker=t)
    elif protecao == "motor" and marcos is None and marcos_motivo is None:
        marcos_texto = None  # posição com marcos próprios: nada a prometer numa ordem futura
    out["marcosTexto"] = marcos_texto
    return out


@app.post("/api/sell")
async def sell(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    from . import pregao  # import local: sem ciclo (mesmo padrão de agent.py:216)
    # T-04-03: `t` gravado no histórico é sempre o normalizado — nunca a
    # string crua do corpo (o antigo `.upper()` isolado deixava passar
    # espaço/sufixo .SA/caractere fora de A-Z0-9 sem normalizar).
    t = _normalize_ticker(str(body.get("t", "")))
    pos = next((p for p in store.get(_conn, "positions", user_id=scope) if p["t"] == t), None)
    if not pos:
        if scope is not None:
            store.registrar_rejeicao(_conn, "VENDA", t, body.get("qty"), None,
                                      f"Você não tem posição em {t} para vender.",
                                      user_id=scope, origem="manual")
        raise HTTPException(400, "Sem posicao em " + t)
    quote = await candle_provider.get_quote(t)
    if not quote or quote.get("price") is None:
        if scope is not None:
            store.registrar_rejeicao(_conn, "VENDA", t, body.get("qty"), None,
                                      f"Sem cotação disponível para {t} no momento do pedido.",
                                      user_id=scope, origem="manual")
        raise HTTPException(502, "Sem cotacao para " + t)
    price = quote["price"]
    _qty = body.get("qty")  # FASE 2 (2.4): venda parcial opcional (lotes de 100)
    # F10-20260819: `int(_qty) if _qty else None` tratava 0 (falsy em Python)
    # como "campo ausente" e vendia a posição INTEIRA — pedir qty=0 de
    # propósito virava venda total silenciosa. Distingue AUSENTE (None) de
    # ZERO/NEGATIVO explícito (`is not None`) e rejeita o segundo caso.
    _qty_val = None
    if _qty is not None:
        try:
            _qty_val = int(_qty)
        except (TypeError, ValueError):
            if scope is not None:
                store.registrar_rejeicao(_conn, "VENDA", t, _qty, price,
                                          f"Quantidade inválida: {_qty}. A venda usa lotes de 100.",
                                          user_id=scope, origem="manual")
            raise HTTPException(400, "Quantidade inválida.")
        if _qty_val <= 0:
            if scope is not None:
                store.registrar_rejeicao(_conn, "VENDA", t, _qty_val, price,
                                          f"Quantidade inválida: {_qty_val}. A venda usa lotes de 100.",
                                          user_id=scope, origem="manual")
            raise HTTPException(400, "Quantidade inválida.")

    if pregao.in_market_hours():
        # Mesma trava do caminho imediato de compra (T-02-35). A leitura de
        # `pos` acima pode ficar fora, como estava, mas DENTRO da trava é
        # obrigatório reler `positions` e revalidar: uma venda pendente
        # executada no intervalo (scheduler) pode ter zerado a posição.
        with store.ORDER_LOCK:
            positions_atual = store.get(_conn, "positions", user_id=scope)
            pos_atual = next((p for p in positions_atual if p["t"] == t), None)
            if not pos_atual:
                if scope is not None:
                    store.registrar_rejeicao(_conn, "VENDA", t, _qty_val, price,
                                              f"Você não tem posição em {t} para vender.",
                                              user_id=scope, origem="manual")
                raise HTTPException(400, "Sem posicao em " + t)
            resultado_venda = store.sell(_conn, t, price, user_id=scope, qty=_qty_val)
            if resultado_venda is None:
                # Fase 14 (D-3): `store.sell` devolve `None` e já grava a
                # rejeição no histórico (`registrar_rejeicao`, dentro dela
                # mesma) quando a posição existe mas está 100% travada como
                # lastro de uma CALL coberta aberta (`qty_livre(pos) <= 0`).
                # Sem este check a rota devolvia 200 silencioso — a venda não
                # executava, mas o cliente não tinha como saber sem reler o
                # histórico. `/api/buy`/`/api/sell` levantam 400 explícito
                # para toda outra rejeição (caixa insuficiente, sem posição,
                # quantidade inválida); esta era a única exceção silenciosa.
                raise HTTPException(
                    400,
                    f"{pos_atual.get('qtyTravada') or 0} ação(ões) de {t} estão travadas "
                    "como lastro de uma CALL coberta aberta — recompre a call para liberar.")
        _disparar_ciclo_imediato(scope)  # 2026-08-07: reavalia na hora, não espera o próximo tick
        out = store.public_state(_conn, user_id=scope)
        out["priceUsed"] = round(price, 2)
        return out

    # Mercado fechado: vira ordem pendente (D-01), reservando a quantidade
    # (D-06 — impede vender a mesma ação duas vezes em duas pendentes).
    if scope is None:
        # T-02-07/T-04-12: balde anônimo compartilhado — não registra rejeição.
        raise HTTPException(401, "Ordens fora do horário de pregão exigem conta conectada — "
                                  "entre para que a ordem fique guardada na sua carteira.")
    try:
        order = pending_orders.criar_venda(_conn, scope, t, _qty_val if _qty_val is not None else pos["qty"])
    except pending_orders.PosicaoInsuficiente as e:
        # texto da própria exceção — já é específico (disponível × pedido).
        store.registrar_rejeicao(_conn, "VENDA", t, _qty_val if _qty_val is not None else pos["qty"],
                                  price, str(e), user_id=scope, origem="manual")
        raise HTTPException(400, str(e))
    out = store.public_state(_conn, user_id=scope)
    out["pendente"] = True
    out["order"] = order
    out["priceUsed"] = None
    out["precoReferencia"] = round(price, 2)
    return out


# Fase 2 (MERC-04, D-03): cancela uma ordem pendente a qualquer momento antes
# da execução, devolvendo caixa/posição imediatamente (sem esperar o próximo
# tick do scheduler). T-02-09 (IDOR): `pending_orders.cancelar` só enxerga a
# lista do `user_id` recebido — não há busca cross-escopo. Um id de outra
# conta simplesmente não aparece na lista do chamador, então vira o mesmo 404
# de "não encontrada" — sem vazar se o id existe em outra conta.
@app.delete("/api/orders/pending/{order_id}")
async def cancel_pending_order(order_id: str, scope: Optional[str] = Depends(current_scope)):
    if scope is None:
        raise HTTPException(401, "Faça login para continuar.")
    try:
        pending_orders.cancelar(_conn, scope, order_id)
    except pending_orders.OrdemNaoPendente as e:
        raise HTTPException(404, str(e))
    return store.public_state(_conn, user_id=scope)


@app.put("/api/position/{ticker}")
async def position(ticker: str, body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    # Review WR-05: ticker normalizado e posição conferida ANTES de qualquer I/O
    # externo — o PUT não pode queimar cota de cotação/histórico (brapi 15k/mês)
    # para ticker arbitrário.
    t = _normalize_ticker(ticker)
    if len(t) < 4:
        raise HTTPException(400, "Ticker invalido.")
    if not any(p.get("t") == t for p in store.get(_conn, "positions", user_id=scope) or []):
        raise HTTPException(404, f"Você não tem posição aberta em {t}.")
    # Fase 50 D-11: preço de referência = cotação, senão último close do
    # snapshot, senão recusa — marco nunca gravado sem checagem contra preço.
    # Limpar marcos (None/"") e PUT só de gestaoAuto não precisam de preço.
    # Review IN-03: valor não numérico -> 400 PT-BR antes de qualquer I/O.
    try:
        stop_in = store._marco_num(body.get("stop")) if "stop" in body else None
        alvo_in = store._marco_num(body.get("alvo")) if "alvo" in body else None
    except ValueError as e:
        raise HTTPException(400, str(e))
    if motor_insumos.modo() == "on":
        return _position_on(t, body, stop_in, alvo_in, scope)
    grava_marco = stop_in is not None or alvo_in is not None
    if grava_marco:
        preco_ref, fechamento_em = None, None
        try:
            q = await candle_provider.get_quote(t)
        except Exception:
            q = None
        p = (q or {}).get("price")
        if isinstance(p, (int, float)) and not isinstance(p, bool) and p > 0:
            preco_ref = float(p)
        else:
            snap = await marcos_servico.snapshot_canonico(t)
            c = (snap or {}).get("close")
            if isinstance(c, (int, float)) and not isinstance(c, bool) and c > 0:
                preco_ref = float(c)
                dia = str((snap or {}).get("asOf") or (snap or {}).get("generatedAt") or "")[:10]
                fechamento_em = "/".join(reversed(dia.split("-"))) if len(dia) == 10 else "data desconhecida"
        if preco_ref is None:
            raise HTTPException(400, setups.MOTIVO_SEM_PRECO_VALIDAR)
        # Review WR-06: só o(s) marco(s) EDITADO(S) é(são) conferido(s) contra o
        # preço — o stop intocado não pode recusar a edição do alvo por causa de
        # uma cotação defasada. A estrutura (stop<alvo, alvo>PM) segue no store.
        motivo_preco = setups.validar_marcos(stop_in, alvo_in, preco=preco_ref)
        if motivo_preco:
            if fechamento_em:  # princípio 4: fechamento não é "cotação atual"
                motivo_preco = motivo_preco.replace(
                    "da cotação atual (R$", f"do último fechamento (em {fechamento_em}, R$")
            raise HTTPException(400, motivo_preco)
    gestao_auto = body["gestaoAuto"] if isinstance(body.get("gestaoAuto"), bool) else None
    try:
        store.set_position(_conn, t, stop=body.get("stop"), alvo=body.get("alvo"), has_stop=("stop" in body), has_alvo=("alvo" in body), user_id=scope, preco_ref=None, gestao_auto=gestao_auto, manual=True)
    except ValueError as e:
        raise HTTPException(400, str(e))
    # 2026-08-07: stop/alvo recém-armado é avaliado na hora. quick 261013-vai:
    # registrar é SEMPRE permitido; fora do pregão o ciclo (portão em
    # agent._run_cycle_inner) só avisa no Diário — nada é vendido.
    _disparar_ciclo_imediato(scope)
    return store.public_state(_conn, user_id=scope)


def _position_on(t: str, body: dict, stop_in, alvo_in, scope: Optional[str]) -> dict:
    """Fase 53 (D-07/H-03/H-04/D-13/R-06/R-08): PUT /api/position em `on`.

    Valida, persiste e acorda o laço — NADA de rede (só cache: peek_*), nada de
    ciclo em nenhum horário (o ciclo legado busca cotação na rede antes do portão
    de pregão; o loop decide, e a passada rápida descarta pedido fora do pregão).
    Síncrona de propósito: sem await, o PUT responde em milissegundos.
    - geometria impossível -> 400 sem preço (só estrutura e PM), só dos marcos editados;
    - marco de valor ALTERADO do lado errado contra cotação válida em cache -> 422
      (R4-LADO-ERRADO); marco reenviado com o valor já gravado nunca é conferido
      (o modal manda stop e alvo juntos; mesma regra do WR-01 do store);
    - sem cotação válida -> 200, grava com a marca "não validado" e a referência
      lida AQUI no servidor (peek_referencia): o corpo nunca alimenta a marca."""
    pos = next((p for p in store.get(_conn, "positions", user_id=scope) or [] if p.get("t") == t), None) or {}
    motivo = setups.validar_marcos(stop_in, alvo_in, avg=pos.get("avg"))
    if motivo:
        raise HTTPException(400, motivo)
    agora = frescor.agora_brt()
    cal = CalendarioPregao()
    q = None
    q_lido = False
    nao_validado: dict = {}
    validacao: dict = {}
    for marco, valor in (("stop", stop_in), ("alvo", alvo_in)):
        if valor is None or valor == pos.get(marco):
            continue
        if not q_lido:
            q, q_lido = candle_provider.peek_quote(t), True
        r = motor_insumos.validar_ao_salvar(t, marco, valor, pos.get("qty") or 1, q, agora, cal)
        if r["status"] == "lado_errado":
            raise HTTPException(422, {"message": r.get("mensagem") or r.get("motivo"),
                                      "regra": "R4-LADO-ERRADO",
                                      "sugestao": r.get("sugestao"), "marco": marco})
        if r["status"] == "nao_validado":
            ref = candle_provider.peek_referencia(t) or {}
            nao_validado[marco] = {"precoRefSalvar": ref.get("preco"),
                                   "fonteRef": ref.get("fonte"), "refEm": ref.get("em")}
            validacao[marco] = "nao_validado"
        else:
            validacao[marco] = "ok"
    gestao_auto = body["gestaoAuto"] if isinstance(body.get("gestaoAuto"), bool) else None
    try:
        store.set_position(_conn, t, stop=body.get("stop"), alvo=body.get("alvo"), has_stop=("stop" in body),
                           has_alvo=("alvo" in body), user_id=scope, preco_ref=None, gestao_auto=gestao_auto,
                           manual=True, nao_validado=nao_validado or None)
    except ValueError as e:
        raise HTTPException(400, str(e))
    # D-07 (revisão 4): sem _disparar_ciclo_imediato aqui, em nenhum horário.
    if scope and not agent_mod.kill_switch_on():
        despertador.acordar(scope, "imediato")
    out = store.public_state(_conn, user_id=scope)
    if validacao:
        out["validacao"] = validacao
    if nao_validado:
        out["aviso"] = ("Marco salvo sem conferir com a cotação atual: não há cotação válida agora. "
                        "O servidor confere assim que houver uma cotação válida do pregão.")
    return out


@app.post("/api/marcos/{ticker}")
async def marcos_da_rota(ticker: str, body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    """Fase 50: marcos do motor (stop/alvo/R:R) — sem IA e sem custo de cota.
    Escopo anônimo permitido (iPhone sem conta). Snapshot via
    technical_snapshot.get (cache L2 + orçamento brapi), ticker validado antes
    do I/O (T-50-14)."""
    t = _normalize_ticker(ticker)
    if len(t) < 4:
        raise HTTPException(400, "Ticker invalido.")
    preco = body.get("preco")
    if preco is not None and not (isinstance(preco, (int, float)) and not isinstance(preco, bool) and preco > 0):
        raise HTTPException(400, "Preço inválido.")
    snap = await marcos_servico.snapshot_canonico(t)
    if not snap:
        raise HTTPException(502, f"Sem dados técnicos para calcular os marcos de {t} agora.")
    if preco is None:
        preco = snap.get("close")
    setup = body.get("setup")
    if body.get("compra") is True:
        # quick 261026-epr: prévia do BuyModal = mesma fonte da gravação em /api/buy
        m = marcos_servico.marcos_para_compra(snap, setup if isinstance(setup, str) else None, preco)
    elif body.get("recalcular") is True:
        # R4: "rever no preço atual" calcula DIRETO por suporte no preço de hoje —
        # não passa pelo plano do card nem pelo gravado; mantém o avg do servidor.
        m = {**setups.marcos_da_posicao(preco, marcos_servico._niveis(snap), avg=_avg_da_posicao(scope, t)),
             **marcos_servico._carimbo(snap, "recalculo")}
    elif isinstance(setup, str) and setup.strip():
        m = marcos_servico.marcos_de_setup(snap, setup.strip(), preco)
    else:
        m = marcos_servico.marcos_para_posicao(snap, preco, avg=_avg_da_posicao(scope, t),
                                                  pos=_posicao_aberta(scope, t))
    # R1: preço usado no cálculo e hora (princípio 3: dado exibe quando foi calculado)
    return {**m, "t": t, "precoRef": round(preco, 2) if isinstance(preco, (int, float)) else None,
            "calculadoEm": store.now_str()}


# ---- Carteira: opções (v2 — ADR-003/004/005) ----
def _idade_cotacao(chain: dict):
    """(lidoEm ISO, idade em segundos) do último prêmio real lido; ausente ou
    inválido -> (None, None) — nunca 0 (quick 261006-oav)."""
    raw = (chain or {}).get("lidoEm")
    try:
        lido = datetime.fromisoformat(raw)
        if lido.tzinfo is None:
            raise ValueError("sem fuso")
        agora = datetime.now(lido.tzinfo)
        return raw, max(0, int((agora - lido).total_seconds()))
    except (TypeError, ValueError):
        return None, None


def _recusar_execucao_fora_do_pregao(scope, tipo=None, t=None, qty=None) -> None:
    """quick 261013-vai (D4, 2026-10-13): ordem de OPÇÃO só executa no pregão.

    Autoridade é o SERVIDOR (T-02-10, mesmo princípio do /api/buy): o estado do
    pregão vem só de `pregao.in_market_hours()`, nunca do corpo nem do front.
    Chamado ANTES de qualquer consulta ao provedor de opções — recusa não gasta
    cota do mydata. 409 (e não ordem pendente) porque ordem pendente de opção
    está fora de escopo desta entrega. Com `tipo` e conta logada, grava a
    rejeição no history (princípio 9, ordem rejeitada com motivo); estrutura
    multi-perna/proposta (sem `tipo`) só recebe o 409. Registrar stop/alvo
    NUNCA passa por aqui (guardrail "stop/alvo nunca são vetados")."""
    from . import pregao  # import local: sem ciclo (padrão do arquivo)
    if pregao.in_market_hours():
        return
    cfg = store.get(_conn, "config", user_id=scope) or {}
    modo = "operador" if cfg.get("appMode") == "operador" else "educacional"
    abertura = "%02d:%02d" % pregao.grade().abertura
    mensagem = skill_ref.execucao_fora_pregao_txt(modo, "opcao_bloqueada", abertura=abertura)
    if scope is not None and tipo:
        store.registrar_rejeicao(_conn, tipo, t, qty, None, mensagem, user_id=scope, origem="manual")
    raise HTTPException(409, {"code": "mercado_fechado", "message": mensagem,
                              "action": skill_ref.execucao_fora_pregao_txt(modo, "opcao_bloqueada_acao"),
                              "abertura": abertura})


@app.post("/api/options/buy")
async def buy_option(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    """Compra simulada de UM contrato de opção. ADR-004: bloqueia a execução
    quando o provedor está degradado — nunca preenche `avg` com um preço que
    o próprio sistema classificou como não confiável."""
    underlying = _normalize_ticker(str(body.get("underlying") or ""))
    contract_symbol = str(body.get("contractSymbol") or "")
    # A-00b (auditoria de 2026-09-10), resto de escopo: o antigo
    # `int(body.get("qty") or 0)` barrava negativo e zero pelo `qty <= 0` logo
    # abaixo, mas `qty="abc"` levantava `ValueError` sem tratamento e virava
    # 500 com o texto cru da exceção no corpo — o mesmo vazamento que a quick
    # 260910-mqs fechou em `/api/buy` e que `/api/sell` já tratava desde
    # F10-20260819. Aqui NÃO existe o caso "ausente = lote mínimo" de
    # `/api/buy`: nesta rota `qty` ausente sempre foi rejeição (cai no `or 0`
    # e morre no `qty <= 0`), então o não numérico cai na MESMA mensagem de
    # 400 que já existia, sem caminho novo nem string nova.
    try:
        qty = int(body.get("qty") or 0)
    except (TypeError, ValueError):
        qty = 0
    if len(underlying) < 4 or not contract_symbol or qty <= 0:
        raise HTTPException(400, "Contrato de opção inválido.")
    _recusar_execucao_fora_do_pregao(scope, "COMPRA", contract_symbol, qty)  # quick 261013-vai (D4)
    # 2026-10-06 (quick 261006-oav): acao do usuario gasta a reserva de cota do mydata (o gate da Mesa esgotara o minuto e o buy levou 502). Envolve SO o await: create_task copia o contexto.
    with mydata_budget.contexto(prioridade="usuario", origem="POST /api/options/buy"):
        chain = await options_provider.get_options(underlying, body.get("expiration"))
    if chain.get("providerStatus") != "ok":
        raise HTTPException(502, "Cotação de opções indisponível no momento — tente novamente.")
    contrato = next((c for c in [*chain.get("calls", []), *chain.get("puts", [])]
                      if c.get("contractSymbol") == contract_symbol), None)
    if not contrato:
        raise HTTPException(404, "Contrato não encontrado na cadeia atual.")
    price = contrato.get("lastPrice")
    if not isinstance(price, (int, float)) or price <= 0:
        raise HTTPException(502, "Sem prêmio disponível para este contrato.")
    # F10-20260819: mesma correção de /api/buy — `store.buy_option` normaliza
    # qty pro lote de 100 mais próximo ANTES de debitar; normaliza AQUI antes
    # de checar caixa, senão a checagem valida a qty bruta e o débito real sai
    # maior.
    qty = max(100, round(qty / 100) * 100)
    if qty * price > store.get(_conn, "cash", user_id=scope):
        raise HTTPException(400, "Caixa insuficiente.")
    contract = {
        "id": contract_symbol, "underlying": underlying,
        "optionType": contrato.get("optionType"), "strike": contrato.get("strike"),
        "expiration": chain.get("expiration"),
        "ivEntrada": contrato.get("impliedVolatility"),
    }
    # FASE 29 (T-29-05): sem esta tradução, o ValueError do gate de opção a
    # descoberto vaza como 500 com texto cru (handler global, main.py:99) —
    # mesma classe de vazamento que a auditoria A-00b já fechou em /api/buy.
    try:
        store.buy_option(_conn, contract, qty, price, user_id=scope, meta=body.get("meta"))
    except ValueError as e:
        raise HTTPException(400, str(e))
    out = store.public_state(_conn, user_id=scope)
    out["priceUsed"] = round(price, 2)
    out["cotacaoLidaEm"], out["cotacaoIdadeS"] = _idade_cotacao(chain)
    out["pregao"] = chain.get("pregao")
    return out


@app.post("/api/options/sell")
async def sell_option(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    contract_symbol = str(body.get("contractSymbol") or "")
    pos = next((p for p in store.get(_conn, "optionPositions", user_id=scope) if p["id"] == contract_symbol), None)
    if not pos:
        raise HTTPException(400, "Sem posição em " + contract_symbol)
    try:
        _qty_rej = int(body.get("qty")) if body.get("qty") is not None else pos.get("qty")
    except (TypeError, ValueError):
        _qty_rej = None
    _recusar_execucao_fora_do_pregao(scope, "VENDA", contract_symbol, _qty_rej)  # quick 261013-vai (D4)
    # prioridade usuario: ver /api/options/buy (quick 261006-oav).
    with mydata_budget.contexto(prioridade="usuario", origem="POST /api/options/sell"):
        chain = await options_provider.get_options(pos["underlying"], pos.get("expiration"))
    if chain.get("providerStatus") != "ok":
        raise HTTPException(502, "Cotação de opções indisponível no momento — tente novamente.")
    contrato = next((c for c in [*chain.get("calls", []), *chain.get("puts", [])]
                      if c.get("contractSymbol") == contract_symbol), None)
    price = contrato.get("lastPrice") if contrato else None
    if not isinstance(price, (int, float)):
        raise HTTPException(502, "Sem prêmio disponível para este contrato.")
    _qty = body.get("qty")
    # D-1 (auditoria de 2026-09-11, achado do executor da quick 260911-15a ao
    # corrigir o A-09 na linha de baixo): `int(_qty) if _qty else None` é a
    # MESMA armadilha do falsy que F10-20260819 fechou em `/api/sell`. `qty=0`
    # é falsy em Python e virava `None`; `store.sell_option` (store.py, o
    # `isinstance(qty, (int, float)) and qty > 0`) lê `None` como "campo
    # ausente" e vende a posição INTEIRA — pedir zero de propósito liquidava
    # tudo em silêncio. E `qty="abc"` levantava `ValueError` sem tratamento,
    # virando 500 com o texto cru da exceção no corpo.
    #
    # Esta é a QUARTA e última rota da família a ganhar a guarda: `/api/sell`
    # (F10-20260819), `/api/buy` (quick 260910-mqs, A-00/A-00b) e
    # `/api/options/buy` (quick 260911-15a) já estavam fechadas.
    #
    # Contrato PRESERVADO: `qty` AUSENTE continua significando venda TOTAL —
    # é o que a tela usa hoje (`optionsSell` não manda `qty`). A guarda rejeita
    # só o valor EXPLÍCITO zero/negativo/não numérico (`is not None`), com a
    # mesma string "Quantidade inválida." das outras três rotas, para a UI não
    # ganhar variante nova. A rejeição de conta logada grava no histórico com
    # `store.registrar_rejeicao` usando o contractSymbol como `t` e tipo
    # "VENDA" — mesmo formato que `abrir_call_coberta`/`fechar_call_coberta`
    # já usam para rejeição de contrato de opção. Escopo anônimo NÃO grava
    # (T-02-07: balde kv compartilhado entre todos os anônimos).
    _qty_val = None
    if _qty is not None:
        try:
            _qty_val = int(_qty)
        except (TypeError, ValueError):
            if scope is not None:
                store.registrar_rejeicao(_conn, "VENDA", contract_symbol, _qty, price,
                                          f"Quantidade inválida: {_qty}. A venda usa lotes de 100.",
                                          user_id=scope, origem="manual")
            raise HTTPException(400, "Quantidade inválida.")
        if _qty_val <= 0:
            if scope is not None:
                store.registrar_rejeicao(_conn, "VENDA", contract_symbol, _qty_val, price,
                                          f"Quantidade inválida: {_qty_val}. A venda usa lotes de 100.",
                                          user_id=scope, origem="manual")
            raise HTTPException(400, "Quantidade inválida.")
    pnl = store.sell_option(_conn, contract_symbol, price, user_id=scope, qty=_qty_val, motivo="manual")
    if pnl is None:
        # A-09 (auditoria de 2026-09-10): `store.sell_option` devolve `None`
        # quando não acha a posição, e a leitura de `pos` lá em cima acontece
        # ANTES do `await` da cadeia de opções — um vencimento liquidado pelo
        # scheduler ou uma venda por outro caminho no intervalo zera a posição
        # e esta rota devolvia **200 com `priceUsed`** para uma venda que não
        # aconteceu. Espelha o 400 que `/api/sell` levanta quando `store.sell`
        # devolve `None` (a rota de ação chama esse caso de "única exceção
        # silenciosa" — opções tinha ficado de fora). Mensagem reusada da
        # pré-checagem desta mesma rota: o motivo é idêntico (sem posição), só
        # muda o instante em que se descobre.
        raise HTTPException(400, "Sem posição em " + contract_symbol)
    out = store.public_state(_conn, user_id=scope)
    out["priceUsed"] = round(price, 2)
    out["cotacaoLidaEm"], out["cotacaoIdadeS"] = _idade_cotacao(chain)
    out["pregao"] = chain.get("pregao")
    return out


@app.put("/api/options/position/{contract_id}")
async def option_position(contract_id: str, body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    try:
        store.set_option_position(_conn, contract_id, stop=body.get("stop"), alvo=body.get("alvo"),
                                   has_stop=("stop" in body), has_alvo=("alvo" in body), user_id=scope)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return store.public_state(_conn, user_id=scope)


# ---- Carteira: opções lastreadas (Fase 14, Plano 03 — D-1 redesenho, rotas
# próprias; NÃO tocam /api/options/buy|sell, que continuam servindo o modelo
# antigo long-only) ----
async def _estrutura_do_ativo(t, option_positions, posicao, modo,
                              motivo_sem_proposta=None, origem="options_proposta"):
    """Fase 49 (2026-10-06): extraído de options_proposta sem mudança de
    comportamento; também usado por options_anatomia. Custo MCP zero; cadeia
    por vencimento com cache do provider. Devolve (estrutura, spot, source);
    sem pernas no ativo ou em falha: (None, None, None)."""
    try:
        pernas_ativo = [p for p in option_positions
                        if isinstance(p, dict) and p.get("underlying") == t]
        if not pernas_ativo:
            return None, None, None
        vencimentos = []
        for p in pernas_ativo:
            v = p.get("expiration")
            if v and v not in vencimentos:
                vencimentos.append(v)
        contratos_por_id, spot_est, source = {}, None, None
        status_cadeias = {}  # 46.1 (G-08): causa da falta de prêmio por vencimento
        for venc in vencimentos:
            try:
                ch = await options_provider.get_options(t, venc)
            except Exception:
                status_cadeias[venc] = "falha"
                continue  # só as pernas deste vencimento ficam sem cotação
            if not isinstance(ch, dict) or ch.get("providerStatus") != "ok":
                status_cadeias[venc] = "falha"
                continue
            status_cadeias[venc] = "ok"
            if source is None:
                source = ch.get("source")
            for c in (ch.get("calls") or []) + (ch.get("puts") or []):
                if isinstance(c, dict) and c.get("contractSymbol"):
                    contratos_por_id[c["contractSymbol"]] = c
            if spot_est is None:
                spot_est = _spot_from_chain_or_quote(ch, None)
        if spot_est is None:
            try:
                spot_est = _spot_from_chain_or_quote({}, await candle_provider.get_quote(t))
            except Exception:
                spot_est = None
        estrutura = estrutura_posicao.ler_estrutura(
            option_positions, t, posicao, spot_est, contratos_por_id,
            _hoje_brt(), modo, motivo_sem_proposta=motivo_sem_proposta,
            status_cadeias=status_cadeias)
        return estrutura, spot_est, source
    except Exception as e:
        obslog.log("err", f"{origem} estrutura {t}: {type(e).__name__}: {e}", level="warn")
        return None, None, None


@app.get("/api/options/proposta/{ticker}")
async def options_proposta(ticker: str, multiperna: bool = False, scope: Optional[str] = Depends(current_scope)):
    """Proposta determinística de venda coberta, put de proteção ou collar
    sobre a posição real do escopo em `ticker`. ADR-004 (postura
    best-effort): toda exceção do provedor de cadeia ou do pipeline técnico
    vira `providerStatus: "degraded"` + `motivo: "degradado"` — a rota NUNCA
    cai em 500 por indisponibilidade de dado de mercado (T-14-13: reusa o
    cache de 300s do provider e o mesmo pipeline técnico já existente).

    `multiperna` (Fase 16, Plano 04, LIB-03) é negociação de capacidade do
    CLIENTE, tipada nativamente pelo FastAPI — um valor não-booleano (ex.
    `?multiperna=banana`) vira 422 antes de tocar o motor, nenhum parse
    manual. Default `False` preserva byte a byte a resposta de hoje: o
    cliente publicado (`PropostaLastreada`, web/src/App.jsx:3012-3068) casa
    proposta com posição por `contractSymbol` ÚNICO e executa por chamada
    UMA perna — devolver-lhe um collar (duas pernas, `contractSymbol=None`)
    produziria um CTA capaz de abrir METADE da trava protetora: meia
    estrutura é um risco DIFERENTE do apresentado na tela, não uma versão
    reduzida dele. Quem declara `multiperna=True` recebe o collar inteiro
    (ADR-025, Decisão 5); a Fase 17 é quem passa a declará-lo no cliente."""
    t = _normalize_ticker(ticker)
    if len(t) < 4:
        raise HTTPException(400, "Ticker inválido.")
    cfg = store.get(_conn, "config", user_id=scope) or {}
    modo = cfg.get("appMode") or "estudo"
    positions = store.get(_conn, "positions", user_id=scope)
    posicao = next((p for p in positions if p["t"] == t), None)
    cash = store.get(_conn, "cash", user_id=scope)
    # Fetch adiantado (era feito só depois do bloco try/except abaixo):
    # necessário AQUI porque a proposta de FECHAMENTO de uma posição já
    # aberta é decidida antes de qualquer chamada a `propor()` — ver bloco
    # `pos_op_aberta` logo abaixo (bugfix checkpoint humano, Plano 08).
    option_positions = store.get(_conn, "optionPositions", user_id=scope)
    pos_op_aberta = next(
        (p for p in option_positions if p.get("underlying") == t and p.get("lastro")), None)
    # FLOW-04 (Plano 17-02, princípio 3 do CLAUDE.md): a resposta declara de
    # onde veio o dado que sustentou a proposta. Mesma convenção de
    # `/api/quotes` (`at`, main.py:1339) e dos technicals (`source`,
    # main.py:1443) — `source` vem da cadeia REALMENTE usada (nunca um
    # literal na rota) e nunca é resetado na exceção: se a cadeia já foi
    # lida, a fonte é conhecida e apagá-la seria menos honesto que declará-la.
    source = None
    try:
        if pos_op_aberta:
            # Posição lastreada JÁ ABERTA neste `underlying`: a proposta é de
            # FECHAMENTO do MESMO contrato, nunca uma nova escolha de
            # `propor()` — cadeia técnica nem é buscada aqui (otimização real,
            # não só atalho: nenhum uso é feito do plano técnico neste ramo).
            chain_pos = await options_provider.get_options(t, pos_op_aberta.get("expiration"))
            provider_status = chain_pos.get("providerStatus")
            source = chain_pos.get("source")
            resultado = opcoes_lastreadas.proposta_fechar(pos_op_aberta, chain_pos, modo, _hoje_brt())
        else:
            chain = await options_provider.get_options(t)
            provider_status = chain.get("providerStatus")
            source = chain.get("source")
            # Mesmas duas primeiras portas de `opcoes_lastreadas.propor`
            # checadas AQUI antes do fetch técnico — sem isto, um usuário sem
            # posição (ou cadeia degradada) ainda pagaria o custo de
            # candles+indicators+setups para receber a MESMA ausência que já
            # dava para saber sem tocar rede de novo (T-14-13: nenhuma
            # chamada nova por card além da que o gate já faz).
            if provider_status != "ok":
                resultado = {"proposta": None, "motivo": "degradado"}
            elif not isinstance(posicao, dict) or store.qty_livre(posicao) < 100:
                resultado = {"proposta": None, "motivo": "sem_lastro"}
            else:
                try:
                    quote = await candle_provider.get_quote(t)
                except Exception:
                    quote = None
                spot = _spot_from_chain_or_quote(chain, quote)
                p = candles_mod.normalize_period(None)   # período CANÔNICO, mesmo da análise técnica
                snap = await technical_snapshot.get(t, p, lambda rng: candle_provider.get_history(t, rng=rng))
                plano = setups.plano_do_resultado(snap["setups"], close=snap.get("close"))
                resultado = opcoes_lastreadas.propor(
                    t, chain, spot, plano, posicao, cash, modo, _hoje_brt(), multiperna=multiperna)
    except Exception:
        resultado = {"proposta": None, "motivo": "degradado"}
        provider_status = "degraded"
    motivo = resultado["motivo"]
    motivo_texto = skill_ref.opcoes_lastreadas_txt(modo, motivo, ticker=t)
    put_sem_lastro_ids = opcoes_lastreadas.put_sem_lastro(option_positions, positions)
    # Fase 44 (D-01/D-03/D-07/D-08): a ESTRUTURA sai de TODAS as pernas do
    # underlying (helper compartilhado, Fase 49). Falha aqui nunca degrada a
    # proposta nem vira 500.
    motivo_sp = (resultado["motivo"]
                 if (pos_op_aberta and resultado.get("proposta") is None) else None)
    estrutura, _spot_est, _src_est = await _estrutura_do_ativo(
        t, option_positions, posicao, modo, motivo_sem_proposta=motivo_sp)
    return {
        "ticker": t, "providerStatus": provider_status, "modo": modo,
        "proposta": resultado["proposta"], "motivo": motivo, "motivoTexto": motivo_texto,
        "putSemLastro": put_sem_lastro_ids,
        # FLOW-04: `at` é o instante em que ESTA RESPOSTA foi montada — mesma
        # semântica de `/api/quotes`/technicals, que também servem dado de um
        # cache de provider (300s); não é o horário do pregão do dado.
        "source": source, "at": now_str(),
        # Fase 19, MULTI-01: chave ADITIVA. `.get()` com default `[]` é
        # OBRIGATÓRIO — o ramo `pos_op_aberta` chama `proposta_fechar()`, que
        # nunca devolve `candidatos`, e o `except Exception` acima monta um
        # `resultado` de só dois campos; indexação direta estouraria
        # `KeyError` e transformaria uma leitura degradada em 500. O default
        # cobre os ramos de fechamento e de degradação — não mascara falha de
        # dado de mercado (essa já vira `motivo="degradado"` antes daqui).
        "candidatos": resultado.get("candidatos", []),
        # Fase 44, D-01: chave ADITIVA (cliente antigo ignora). O iOS logado
        # lê pela mesma rota (D-02); None = sem opção aberta no ativo.
        "estrutura": estrutura,
    }


# ---- Fase 27: "Seus vigias" — a lista que existe FORA de qualquer ticker ----
@app.get("/api/options/vigias")
async def options_vigias(scope: Optional[str] = Depends(current_scope)):
    """Os vigias do usuário logado, direto do índice local. **Custo ZERO.**

    **O que esta rota NÃO faz, e por que ela mora aqui e não em
    `options_mcp_api.py`:** ela não toca `mcp.semente.dev`. O guardião (iv)
    (`test_mcp_guardioes.py`) obriga TODA rota `/api/options/mcp/*` a passar
    pelo `_cap_check` — e passar uma leitura puramente local pelo cap cobraria
    cota de uma chamada ao serviço que não existe. Rota de custo zero e prefixo
    `/mcp` são coisas incompatíveis por desenho, não por acaso.

    É esta rota que a aba usa ao ABRIR (ADR-027 §3.3: custo de MCP só em clique
    explícito). Ela devolve o que o índice sabe — o nome que a pessoa escreveu,
    o ticker e a data — e **nenhum estado** (`armed`/`streak`): estado é
    medição do serviço, e um "armado" carimbado de ontem seria afirmação sem
    medição (princípio 4 do CLAUDE.md). Quem quer o estado do dia chama
    `GET /api/options/mcp/setups`, que declara o custo 2.

    Escopo anônimo devolve `[]`: as rotas que gravam exigem sessão, então quem
    não tem conta não tem vigia — e não há índice de ninguém a vazar aqui.
    """
    return {
        "vigias": opcoes_vigias.listar(_conn, scope),
        "fonte": "local",
        "at": now_str(),
    }


# ---- Fase 30 (Plano 02) / Fase 31 (Plano 02): curadoria das 4 melhores estruturas ----
async def _hv21_do_ativo(t: str) -> Optional[float]:
    """Fallback de volatilidade histórica de 21 pregões (Fase 39/D-08),
    usado por `opcoes_curadoria.vol_do_contrato` quando a IV do contrato não
    é utilizável. Custo: 1 chamada de candles por TICKER, só quando algum
    candidato da varredura ficou sem probabilidade — `candle_provider.
    get_history` (candle_provider.py:405) debita orçamento e NÃO tem cache,
    por isso esta função só é chamada de forma lazy e memoizada por
    varredura (ver `_curadoria_scan_posicao` abaixo), nunca incondicional.

    Qualquer exceção (rede fora do ar, provedor sem dado) devolve `None` —
    nunca 500, nunca vol inventada (princípio 4 do CLAUDE.md): sem hv21
    utilizável, o candidato fica sem probabilidade (`semProbabilidade` no
    D-11), nunca com número fabricado.
    """
    try:
        hist = await candle_provider.get_history(t, rng="3mo", interval="1d")
        candles = indicators.sanitize_candles(hist.get("candles"))
        closes = [c.get("close") for c in candles if isinstance(c.get("close"), (int, float))]
        return historical_volatility(closes, 21)
    except Exception:
        return None


async def _curadoria_scan_posicao(t: str, posicao: dict, modo: str, hoje, *,
                                   permitir_a_descoberto: bool = False):
    """Varre UMA posição por até `opcoes_curadoria.VENCIMENTOS_POR_POSICAO`
    cadeias — o corpo que `_curadoria_top` fazia inline, extraído (quick
    260915-ndt) para reuso por `options_curadoria_abrir_collar` abaixo: a
    execução de um candidato curado precisa re-derivar pela MESMA varredura
    que gerou o card, senão card e execução voltam a divergir (era
    exatamente esse o defeito que gerou esta quick — `/lastreada/abrir-
    collar` re-deriva por `opcoes_lastreadas.propor()`, um motor DIFERENTE
    do que gerou a lista curada).

    Devolve `(candidatos, chains_por_expiration, vencs_varridos, degradado)`.
    `chains_por_expiration` mapeia a expiração EFETIVA de cada cadeia
    buscada (a chave é sempre `chain.get("expiration")`, nunca o
    `expiration` PEDIDO) para a própria cadeia — é dela que a rota de
    execução tira `impliedVolatility`/`strike` do contrato final, porque o
    candidato de curadoria não carrega IV (só `pernasContratos[*].
    premioUnitario`, herdado de `lastPrice`). Falha ou
    `providerStatus != "ok"` na PRIMEIRA cadeia (a única obrigatória)
    devolve `([], {}, [], True)` — sem ela não há `expirations` para
    descobrir extras nem candidatos a gerar.

    Mudança de comportamento observável em relação ao código que isto
    substitui: NENHUMA — `_curadoria_top` (abaixo) chama esta função dentro
    do MESMO laço, com a MESMA lógica de agregação; a prova é
    `test_opcoes_curadoria_rota.py` continuar passando sem edição.
    """
    try:
        # Primeira busca, SEM `expiration` — vencimento futuro mais próximo
        # (corrigido pela quick 260914-b6p).
        chain = await options_provider.get_options(t)
    except Exception:
        return [], {}, [], True

    if chain.get("providerStatus") != "ok":
        return [], {}, [], True

    # Cotação UMA vez por TICKER, antes do laço de vencimentos — mover isto
    # para dentro do laço dobraria o custo de candles sem ganho nenhum (o
    # spot não muda entre vencimentos do mesmo ticker no mesmo instante).
    try:
        quote = await candle_provider.get_quote(t)
    except Exception:
        quote = None
    spot = _spot_from_chain_or_quote(chain, quote)

    exp_primaria = chain.get("expiration")
    chains_por_expiration: dict[str, dict] = {}
    if exp_primaria:
        chains_por_expiration[exp_primaria] = chain

    vencs_varridos = [exp_primaria] if exp_primaria else []

    # Fase 39/D-08: hv21 é buscada no MÁXIMO uma vez por TICKER (memo local
    # a esta varredura), só quando algum candidato ficou sem `probOtm` por
    # falta de IV utilizável. `candidatos_da_posicao` é pura e a cadeia já
    # está em memória — recalcular com `hv21` é aritmética, zero rede nova.
    hv21_cache: dict[str, Any] = {"buscada": False, "valor": None}

    async def _candidatos_com_hv21_lazy(chain_arg):
        candidatos_local = opcoes_curadoria.candidatos_da_posicao(
            t, chain_arg, spot, posicao, modo, hoje,
            permitir_a_descoberto=permitir_a_descoberto, hv21=hv21_cache["valor"])
        if not hv21_cache["buscada"] and any(c.get("probOtm") is None for c in candidatos_local):
            hv21_cache["buscada"] = True
            hv21_cache["valor"] = await _hv21_do_ativo(t)
            if hv21_cache["valor"] is not None:
                candidatos_local = opcoes_curadoria.candidatos_da_posicao(
                    t, chain_arg, spot, posicao, modo, hoje,
                    permitir_a_descoberto=permitir_a_descoberto, hv21=hv21_cache["valor"])
        return candidatos_local

    candidatos = list(await _candidatos_com_hv21_lazy(chain))

    # Vencimentos extras (Fase 31/D-01): até `VENCIMENTOS_POR_POSICAO - 1`
    # datas futuras além da já buscada acima. Cada extra é tratada
    # independentemente — uma falha aqui NUNCA derruba o vencimento que já
    # deu certo.
    vencs = opcoes_curadoria.proximos_vencimentos(chain.get("expirations"), hoje)
    extras = [v for v in vencs if v != exp_primaria][:opcoes_curadoria.VENCIMENTOS_POR_POSICAO - 1]
    degradado_extra = False
    for venc_extra in extras:
        try:
            chain_extra = await options_provider.get_options(t, expiration=venc_extra)
        except Exception:
            degradado_extra = True
            continue
        if chain_extra.get("providerStatus") != "ok":
            degradado_extra = True
            continue
        vencs_varridos.append(venc_extra)
        exp_extra = chain_extra.get("expiration")
        if exp_extra:
            chains_por_expiration[exp_extra] = chain_extra
        candidatos.extend(await _candidatos_com_hv21_lazy(chain_extra))

    return candidatos, chains_por_expiration, vencs_varridos, degradado_extra


async def _curadoria_top(scope: Optional[str], modo: str,
                          permitir_a_descoberto: bool = False) -> tuple[list[dict], dict]:
    """Varredura cross-posição: até `opcoes_curadoria.VENCIMENTOS_POR_POSICAO`
    (2) cadeias por posição ELEGÍVEL (comprada, lote livre >= 100) — Fase 31/
    D-01 substitui a regra da Fase 30 ("uma busca por posição elegível",
    nunca mais). Até 2 buscas de cadeia por posição elegível = até 1
    `get_vencimentos` + 2 `get_options_chain` no mydata (cache de vencimentos
    do Plano 31-02/Task 3), contra o orçamento medido 60/min · 2.000/dia
    (`docs/MEDICAO-Mydata-2026-08-27.md`) — declarado em 31-02-PLAN.md e no
    docstring de `VENCIMENTOS_POR_POSICAO`. Nunca uma chamada extra por
    strike candidato dentro de UMA cadeia (D3 da Fase 30, ainda válido) —
    `opcoes_curadoria.candidatos_da_posicao` enumera vários strikes da MESMA
    cadeia já buscada. Reusado pelo Plano 03 (rota de narração) para que a
    lista narrada seja SEMPRE a mesma lista mostrada aqui — duas varreduras
    divergentes narraria uma coisa e mostraria outra.

    `permitir_a_descoberto` (Fase 31/D-05): default `False` fail-closed pelo
    MESMO motivo do gate em `opcoes_curadoria.candidatos_da_posicao` — um
    chamador que esqueça de passar o flag nunca vaza oportunidade a
    descoberto. A leitura de `cfg.get("permitirOpcaoADescoberto")` é
    responsabilidade EXCLUSIVA de quem chama esta função (as duas rotas
    abaixo), sempre da config do SERVIDOR — nunca deste corpo.

    Não busca `technical_snapshot`/`setups`/candles: D1 define elegibilidade
    só por lastro (comprado + lote livre), a curadoria não consulta plano
    técnico — isso também evita pagar candles por posição, coisa que a
    proposta única de hoje paga.

    NOTA (Fase 39/D-08, 2026-09-24): a frase acima sobre "não busca candles"
    ganha uma ressalva parcial — busca candles SÓ como fallback de
    volatilidade (`_hv21_do_ativo`, via `_curadoria_scan_posicao`), 1x por
    ticker, só quando falta IV utilizável em algum candidato. Reversão
    PARCIAL deliberada: continua não buscando `technical_snapshot`/`setups`.
    """
    positions = store.get(_conn, "positions", user_id=scope) or []
    # Partição ANTES de qualquer rede: é ela que faz a promessa "até 2
    # buscas por posição ELEGÍVEL" ser verificável por contagem (SC-2), em
    # vez de "uma chamada por posição, descartada depois".
    elegiveis = [p for p in positions if isinstance(p, dict) and store.qty_livre(p) >= 100]
    ignoradas = [p.get("t") if isinstance(p, dict) else p for p in positions
                 if not (isinstance(p, dict) and store.qty_livre(p) >= 100)]
    avaliadas = [p.get("t") for p in elegiveis]

    pool: list[dict] = []
    degradados: list[str] = []
    vencimentos_por_ticker: dict[str, list[str]] = {}
    source = None
    hoje = _hoje_brt()

    for posicao in elegiveis:
        t = posicao.get("t")
        if not t:
            continue
        candidatos, chains_por_expiration, vencs_varridos, degradado = await _curadoria_scan_posicao(
            t, posicao, modo, hoje, permitir_a_descoberto=permitir_a_descoberto)
        if not chains_por_expiration and degradado:
            # Falha (ou `providerStatus != "ok"`) na PRIMEIRA cadeia derruba
            # a posição inteira — mesmo comportamento de antes da extração.
            degradados.append(t)
            continue

        if source is None and chains_por_expiration:
            source = next(iter(chains_por_expiration.values())).get("source")

        pool.extend(candidatos)
        if degradado and t not in degradados:
            degradados.append(t)
        vencimentos_por_ticker[t] = vencs_varridos

    # `candidatosPorTipo` sobre o pool ANTES do corte de `rankear` — é essa
    # contagem que torna SC-2/SC-3 verificáveis quando o top-4 fica todo de
    # venda coberta (consequência conhecida e aceita de D-06: put/collar/
    # descoberto rankeiam estruturalmente mal na fórmula única). As 4 chaves
    # de `opcoes_curadoria.TIPOS` sempre presentes, zero inclusive.
    candidatos_por_tipo = {tipo: 0 for tipo in opcoes_curadoria.TIPOS}
    for c in pool:
        tipo = c.get("tipo")
        if tipo in candidatos_por_tipo:
            candidatos_por_tipo[tipo] += 1

    # Fase 39/D-08: piso de ADMISSÃO aplicado sobre o pool INTEIRO, ANTES de
    # `rankear` — `candidatosAvaliados` continua sendo `len(pool)` (pré-piso,
    # a evidência de que a varredura rodou); `contagem_piso` distingue "nada
    # varrido" (`candidatosAvaliados == 0`) de "varreu e ninguém passou no
    # piso" (`candidatosAvaliados > 0` e `admitidosNoPiso == 0`) — contrato
    # de dado do D-11.
    admitidos, contagem_piso = opcoes_curadoria.aplicar_piso(pool)

    meta = {
        "avaliadas": avaliadas,
        "ignoradas": ignoradas,
        "degradados": degradados,
        "candidatosAvaliados": len(pool),
        "candidatosPorTipo": candidatos_por_tipo,
        "vencimentosPorTicker": vencimentos_por_ticker,
        "tetoVencimentos": opcoes_curadoria.VENCIMENTOS_POR_POSICAO,
        "source": source,
        "pisoProbOtm": opcoes_curadoria.PISO_PROB_OTM,
        **contagem_piso,
    }
    return opcoes_curadoria.rankear(admitidos), meta


@app.get("/api/options/curadoria")
async def options_curadoria(scope: Optional[str] = Depends(current_scope)):
    """As 4 melhores vendas cobertas da carteira inteira (Fase 30). Custo
    ZERO de IA e ZERO de serviço MCP — esta rota não fala com nenhum modelo
    de linguagem, então não passa pelo gate de análise (D6: só a ETAPA de
    narração, que é um plano separado, entra nesse gate). A ordem da lista é
    100% do motor determinístico (`opcoes_curadoria.rankear`), nunca de IA
    (princípio 5 do CLAUDE.md, 30-CONTEXT).

    Best-effort ADR-004: `_curadoria_top` já engole exceção por posição; o
    `except` de última instância aqui é só para o inesperado (ex.: `store`
    fora do ar) — a rota NUNCA cai em 500 por indisponibilidade de dado de
    mercado.
    """
    cfg = store.get(_conn, "config", user_id=scope) or {}
    modo = cfg.get("appMode") or "estudo"
    # Fase 31/D-05/T-31-01: o flag de descoberta vem SÓ da config do
    # SERVIDOR — esta rota não aceita corpo nenhum, então não há superfície
    # de adulteração aqui; a leitura espelha a mesma `cfg` já usada pro modo.
    permitir = bool(cfg.get("permitirOpcaoADescoberto"))
    try:
        top, meta = await _curadoria_top(scope, modo, permitir_a_descoberto=permitir)
    except Exception:
        top, meta = [], {"avaliadas": [], "ignoradas": [], "degradados": [],
                          "candidatosAvaliados": 0,
                          "candidatosPorTipo": {t: 0 for t in opcoes_curadoria.TIPOS},
                          "vencimentosPorTicker": {},
                          "tetoVencimentos": opcoes_curadoria.VENCIMENTOS_POR_POSICAO,
                          "source": None,
                          # Fase 39/D-11: as 3 contagens do piso precisam
                          # existir SEMPRE, inclusive no fallback de última
                          # instância — o front não pode receber uma forma
                          # de resposta diferente só porque algo inesperado
                          # quebrou.
                          "pisoProbOtm": opcoes_curadoria.PISO_PROB_OTM,
                          "admitidosNoPiso": 0, "reprovadosNoPiso": 0, "semProbabilidade": 0}
    return {
        "top": top, "modo": modo, "fonte": "deterministico", "at": now_str(),
        **meta,
    }


@app.post("/api/options/curadoria/narrativa")
async def options_curadoria_narrativa(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    """Narra em texto as estruturas que `/api/options/curadoria` já elegeu
    (Fase 30, Plano 03). Três decisões, cada uma com o porquê:

    1. O corpo aceita SOMENTE `config` (mesmo padrão de
       `/api/technical/analyze`). A rota NÃO aceita estruturas por
       parâmetro: ela RECOMPUTA o ranking (mesma varredura cross-posição da
       rota irmã) e narra o que o servidor ordenou, nunca o que o cliente
       mandar. Um cliente adulterado (ou só desatualizado) não pode fazer o
       modelo descrever uma ordem que o motor nunca produziu — senão a
       promessa "a escolha é determinística" viraria uma promessa sobre o
       CLIENTE, não sobre o sistema.
    2. A cota é a MESMA de `/api/analyze`, pelo MESMO gate de análise
       (D6) — sem orçamento paralelo, sem gate novo.
    3. Custo de rede: a recomputação reusa o cache de 300s do provedor de
       cadeias, então narrar logo após ver o bloco não dobra o consumo na
       prática. Uma chamada por posição elegível segue sendo o teto (D3).
    """
    body = body or {}
    config = body.get("config") or store.get(_conn, "config", user_id=scope)
    # Captura o modo ANTES do gate, que pode recriar a config — mesma
    # armadilha documentada em analyze_technical_model (linha ~2394).
    modo = (config or {}).get("appMode") or "estudo"
    # Fase 31/D-05/T-31-01: NÃO derive o flag de descoberta de
    # `body["config"]` — o corpo desta rota é entrada do CLIENTE. Aceitar
    # `permitirOpcaoADescoberto` dali deixaria um cliente adulterado (ou só
    # desatualizado) exibir, e o LLM narrar, oportunidade a descoberto para
    # uma conta que nunca aceitou o termo da Fase 29. Lê-se a config do
    # SERVIDOR explicitamente, ignorando o que veio no corpo para este
    # campo específico — `modo`, ao contrário, continua saindo de
    # `body["config"]` como hoje (é preferência de exibição, não gate).
    cfg_servidor = store.get(_conn, "config", user_id=scope) or {}
    permitir = bool(cfg_servidor.get("permitirOpcaoADescoberto"))
    # Ao contrário de /api/technical/analyze (que converte 402 em
    # indisponibilidade e cai num fallback determinístico), aqui o 402
    # PROPAGA: o fallback determinístico desta tela já é a própria rota
    # irmã, que não gasta cota. Mascarar o 402 num 200 sem texto esconderia
    # do usuário que a cota acabou.
    config, _consume_ai = _gate_analise(scope, config)
    top, meta = await _curadoria_top(scope, modo, permitir_a_descoberto=permitir)
    if not top:
        # top vazio não chama o modelo nem gasta cota: não há o que narrar.
        return {"texto": None, "motivo": "sem_estrutura", "top": [], "modo": modo,
                "at": now_str(), **meta}
    try:
        resultado = await curadoria_narrativa.narrar(_conn, config, scope, modo, top)
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001 — mesmo tratamento do precedente de análise técnica
        raise HTTPException(502, llm.public_error(e))
    _consume_ai()  # conta a cota só no sucesso
    return {
        "texto": resultado["texto"], "estruturas": resultado["estruturas"],
        "top": top, "motivo": "narrado", "modo": modo,
        "fonte": "ia-sobre-ranking-deterministico", "at": now_str(), **meta,
    }


@app.post("/api/options/curadoria/abrir-collar")
async def options_curadoria_abrir_collar(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    """Executa um collar da lista curada (quick 260915-ndt) — o caminho que
    fecha o defeito em que TODO collar de "AS 4 MELHORES OPORTUNIDADES DE
    OPÇÕES" devolvia 409.

    (a) Rota NOVA, não uma flag na rota irmã: o mesmo precedente do próprio
    repositório (ADR-026, Decisão 1, citado no docstring de
    `options_lastreada_abrir_collar` acima) — um campo tipo
    `origem: "curadoria"` no corpo escolhendo QUAL motor valida seria o
    MESMO anti-padrão agravado: o cliente escolheria qual gate atravessar.
    Namespace `curadoria` porque o namespace nomeia o motor que valida.
    `/api/options/lastreada/abrir-collar` continua existindo, byte a byte,
    com o gate do `propor()` intacto — ela serve o card da tira "OPORTUNI-
    DADES DE OPÇÕES", que nasceu do `propor()`.
    (b) A re-derivação é por `opcoes_curadoria` (`_curadoria_scan_posicao`,
    a MESMA varredura que gera o card de curadoria), nunca por
    `opcoes_lastreadas.propor()`: o card curado nasce SEM porta de setup/
    plano técnico (Fase 30/D1, `opcoes_curadoria.candidatos_da_posicao`) —
    exigir esse gate só na execução era a incoerência que esta quick fecha
    (decisão do Alex, 2026-09-15, alinhada ao guardrail do CLAUDE.md:
    "Stop/alvo nunca são vetados: `operar: false` é parecer, não veto").
    (c) A defesa anti-adulteração continua INTEIRA (ADR-026, Decisão 2): o
    corpo é lido só para CROSS-CHECK (contratos, `{contractSymbol: lado}`)
    — nunca como fonte de `premioUnitario`/`strike`/`expiration`, que saem
    sempre do candidato RE-DERIVADO. `idCandidato` é a CHAVE da
    re-derivação, não a fonte dos dados: o servidor recalcula os candidatos
    daquela posição e procura o que bate; um `idCandidato` que não bate (ou
    aponta pra posição errada) cai em 409, nunca vira brecha.
    """
    cfg = store.get(_conn, "config", user_id=scope) or {}
    if cfg.get("appMode") != "operador":
        raise HTTPException(403, "Modo Estudo não executa ordens — troque para o Modo Operador para operar.")

    underlying = _normalize_ticker(str(body.get("underlying") or ""))
    if len(underlying) < 4:
        raise HTTPException(400, "Operação lastreada inválida.")

    id_candidato = body.get("idCandidato")
    if not isinstance(id_candidato, str) or not id_candidato:
        raise HTTPException(400, "Estrutura curada inválida — falta a identificação do candidato.")

    pernas = body.get("pernasContratos")
    pernas_validas = (
        isinstance(pernas, list) and len(pernas) == 2
        and all(isinstance(perna, dict) and isinstance(perna.get("contractSymbol"), str)
                and perna.get("contractSymbol") and perna.get("lado") in ("venda", "compra")
                for perna in pernas)
    )
    if not pernas_validas:
        raise HTTPException(400, "Collar exige exatamente duas pernas.")

    contratos_body = body.get("contratos")
    if not isinstance(contratos_body, (int, float)) or contratos_body < 1:
        raise HTTPException(400, "Operação lastreada inválida.")
    _recusar_execucao_fora_do_pregao(scope)  # quick 261013-vai (D4): 409 sem linha de history (estrutura)

    # Precondição de ESTADO (mesma ordem/motivo da rota irmã): ANTES da
    # re-derivação, para evitar um fetch de cadeia inútil.
    option_positions = store.get(_conn, "optionPositions", user_id=scope)
    pos_op_aberta = next(
        (pp for pp in option_positions if pp.get("underlying") == underlying and pp.get("lastro")), None)
    if pos_op_aberta:
        raise HTTPException(
            409, f"Já existe uma operação lastreada aberta em {underlying} — "
                 "feche-a antes de montar outra estrutura.")

    positions = store.get(_conn, "positions", user_id=scope) or []
    posicao = next((pp for pp in positions if pp.get("t") == underlying), None)
    if not posicao or store.qty_livre(posicao) < 100:
        raise HTTPException(409, "Esta estrutura não está mais disponível — o servidor refez a "
                                  "varredura e o resultado mudou.")

    # RE-DERIVAÇÃO server-side: a MESMA varredura de `_curadoria_top`, pela
    # MESMA função que serve `GET /api/options/curadoria` (é dessa lista que
    # o card exibido nasceu). `permitir_a_descoberto=False` é FIXO — nunca
    # lido do corpo nem da config: esta rota só executa collar, e um `True`
    # aqui só serviria para transformá-la num caminho paralelo ao gate de
    # execução da Fase 29 (`store.buy_option`).
    modo = cfg.get("appMode") or "estudo"
    try:
        # prioridade usuario: ver /api/options/buy (quick 261006-oav).
        with mydata_budget.contexto(prioridade="usuario", origem="POST /api/options/curadoria/abrir-collar"):
            candidatos, chains, _vencs, degradado = await _curadoria_scan_posicao(
                underlying, posicao, modo, _hoje_brt(), permitir_a_descoberto=False)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, "Não foi possível recalcular a varredura — tente novamente.")
    if degradado and not candidatos:
        raise HTTPException(502, "Cotação de opções indisponível no momento — tente novamente.")

    p = next((c for c in candidatos if c.get("idCandidato") == id_candidato and c.get("tipo") == "collar"), None)
    if not p:
        raise HTTPException(409, "Esta estrutura não está mais disponível — o servidor refez a "
                                  "varredura e o resultado mudou.")

    # CROSS-CHECK contra o candidato RE-DERIVADO — cobre de uma vez contrato
    # trocado, contrato faltando, contrato duplicado e lado invertido.
    if int(contratos_body) != p["contratos"]:
        raise HTTPException(409, "Os contratos enviados não conferem com a estrutura recalculada pelo servidor.")
    esperado = {perna["contractSymbol"]: perna["lado"] for perna in p["pernasContratos"]}
    enviado = {perna["contractSymbol"]: perna["lado"] for perna in pernas}
    if enviado != esperado:
        raise HTTPException(409, "Os contratos enviados não conferem com a estrutura recalculada pelo servidor.")

    # Gate de liquidez em três faixas — as MESMAS duas mensagens da rota
    # irmã, lendo a faixa do candidato RE-DERIVADO (`p["liquidez"]["faixa"]`),
    # nunca do corpo.
    liq_faixa = p["liquidez"]["faixa"]
    liq_score = p["liquidez"]["score"]
    if liq_faixa == FAIXA_SEM_MERCADO:
        raise HTTPException(
            400, f"Liquidez SEM MERCADO (score {int(round(liq_score))}/100) — sem "
                 "negócio registrado hoje não dá um prêmio real para simular. Este collar não "
                 "pode ser aberto.")
    if liq_faixa == FAIXA_DIFICIL and body.get("aceitaLiquidezDificil") is not True:
        raise HTTPException(
            400, f"Liquidez DIFÍCIL (score {int(round(liq_score))}/100) — esta operação "
                 "exige confirmação explícita de liquidez. Reenvie com aceitaLiquidezDificil: "
                 "true depois de o usuário confirmar o aviso.")

    # Pernas por `optionType` (nunca por índice).
    perna_call = next((perna for perna in p["pernasContratos"] if perna.get("optionType") == "call"), None)
    perna_put = next((perna for perna in p["pernasContratos"] if perna.get("optionType") == "put"), None)
    if not perna_call or not perna_put:
        raise HTTPException(409, "Os contratos enviados não conferem com a estrutura recalculada pelo servidor.")

    chain = chains.get(p["expiration"])
    if not chain:
        raise HTTPException(502, "Não foi possível recalcular a varredura — tente novamente.")

    todos_contratos = [*chain.get("calls", []), *chain.get("puts", [])]
    contrato_call = next((c for c in todos_contratos if c.get("contractSymbol") == perna_call["contractSymbol"]), None)
    contrato_put = next((c for c in todos_contratos if c.get("contractSymbol") == perna_put["contractSymbol"]), None)
    if not contrato_call or not contrato_put:
        raise HTTPException(404, "Contrato não encontrado na cadeia atual.")

    contract_call = {
        "id": contrato_call.get("contractSymbol"), "underlying": underlying,
        "optionType": contrato_call.get("optionType"), "strike": contrato_call.get("strike"),
        "expiration": chain.get("expiration"), "ivEntrada": contrato_call.get("impliedVolatility"),
    }
    contract_put = {
        "id": contrato_put.get("contractSymbol"), "underlying": underlying,
        "optionType": contrato_put.get("optionType"), "strike": contrato_put.get("strike"),
        "expiration": chain.get("expiration"), "ivEntrada": contrato_put.get("impliedVolatility"),
    }
    # Prêmios do candidato RE-DERIVADO — nunca do corpo (guardião
    # `test_guardiao_estrutural_rota_nao_le_premio_strike_expiration_do_corpo`).
    premio_call = float(perna_call["premioUnitario"])
    premio_put = float(perna_put["premioUnitario"])

    try:
        store.abrir_collar(_conn, contract_call, contract_put, int(p["contratos"]),
                            premio_call, premio_put, user_id=scope)
    except ValueError as e:
        raise HTTPException(400, str(e))
    _disparar_ciclo_imediato(scope)
    out = store.public_state(_conn, user_id=scope)
    out["premiosUsados"] = [
        {"contractSymbol": perna_call["contractSymbol"], "lado": "venda", "premioUnitario": round(premio_call, 2)},
        {"contractSymbol": perna_put["contractSymbol"], "lado": "compra", "premioUnitario": round(premio_put, 2)},
    ]
    return out


# ---- Fase 48 (Plano 06): escada de Opções por objetivo (caminho B) ----
def _modo_escada(scope: Optional[str]) -> str:
    """Mesma regra de /api/carteira/leitura: só "operador" fala a língua da
    mesa; qualquer outro valor (inclui "estudo") é educacional."""
    cfg = store.get(_conn, "config", user_id=scope) or {}
    return "operador" if cfg.get("appMode") == "operador" else "educacional"


def _iso_ou_none(v: Any) -> Optional[str]:
    if not isinstance(v, str) or len(v) != 10:
        return None
    try:
        datetime.strptime(v, "%Y-%m-%d")
    except ValueError:
        return None
    return v


@app.get("/api/options/escada/{ticker}")
async def options_escada(ticker: str, objetivo: Optional[str] = None,
                         vencimento: Optional[str] = None,
                         scope: Optional[str] = Depends(current_scope)):
    """Escada de degraus (até 3) por ativo/objetivo/vencimento — Fase 48
    (caminho B), ADR-027: custo MCP ZERO. Telas 2 e 3 montam sem consulta
    paga; a matriz de vencimentos (2N+1 consultas) é outra rota, só por
    clique, e o custo dela é declarado aqui em `comparar`.

    Reusa `_curadoria_scan_posicao` de propósito: a execução do collar
    re-deriva pela MESMA varredura (defeito da quick 260915-ndt: card e
    execução divergiam quando eram motores diferentes), então o `id` e o
    bloco `execucao` de cada degrau são re-deriváveis lá. Cadeia fora do ar
    devolve 200 `estado: "degradado"` sem número algum (princípio 4,
    ADR-004) — nunca 500, nunca estimativa. Posição lida só do escopo do
    token (T-48-20); `objetivo` é allowlist e `vencimento` só vale se foi
    varrido (T-48-21)."""
    t = _normalize_ticker(ticker)
    if len(t) < 4:
        raise HTTPException(400, "Ticker inválido.")
    if objetivo is not None and objetivo not in opcoes_escada.OBJETIVOS:
        raise HTTPException(400, "Objetivo inválido.")
    if vencimento is not None and _iso_ou_none(vencimento) is None:
        raise HTTPException(400, "Vencimento inválido.")
    modo = _modo_escada(scope)
    positions = store.get(_conn, "positions", user_id=scope) or []
    posicao = next((p for p in positions if isinstance(p, dict) and p.get("t") == t), None)
    objetivos = opcoes_escada.objetivos(posicao, modo)
    try:
        from . import pregao as _pregao
        mercado_aberto = bool(_pregao.in_market_hours())
    except Exception:
        mercado_aberto = None

    out: dict = {
        "ticker": t, "modo": modo, "providerStatus": None, "estado": "ok",
        "motivoTexto": None, "source": None, "at": now_str(), "pregao": None,
        "mercadoAberto": mercado_aberto, "precoObjeto": None, "posicao": None,
        "objetivos": objetivos, "vencimentos": [], "vencimento": None,
        "degraus": [], "degrausAusentes": [], "comparar": None,
        "objetivosMotivo": None,
    }
    if not isinstance(posicao, dict) or not posicao.get("qty"):
        out["estado"] = "sem_posicao"
        out["motivoTexto"] = opcoes_escada.objetivos(None, modo)[0]["motivo"]
        return out
    out["posicao"] = {"qty": posicao.get("qty"), "qtyLivre": store.qty_livre(posicao),
                      "precoMedio": posicao.get("avg")}

    def _degradar():
        out["estado"] = "degradado"
        out["providerStatus"] = "degraded"
        out["motivoTexto"] = skill_ref.opcoes_escada_txt(modo, "erro_fonte")
        return out

    hoje = _hoje_brt()
    try:
        candidatos, chains, vencs, degradado = await _curadoria_scan_posicao(t, posicao, modo, hoje)
    except Exception as e:
        obslog.log("err", f"options_escada scan {t}: {type(e).__name__}: {e}", level="warn")
        return _degradar()
    if not chains:
        return _degradar()

    primeira = next(iter(chains.values()))
    out["providerStatus"] = "ok"
    out["source"] = primeira.get("source")
    out["pregao"] = primeira.get("pregao") or None
    spot = _spot_from_chain_or_quote(primeira, None)
    if spot is None:
        try:
            spot = _spot_from_chain_or_quote({}, await candle_provider.get_quote(t))
        except Exception:
            spot = None
    out["precoObjeto"] = spot

    # Objetivo sem NENHUM candidato varrido fica indisponível com motivo
    # (ex.: cadeia sem puts não monta proteção) — nada de tela vazia muda.
    # Fase 48 gap G-01 (2026-10-05): a causa real distingue "nenhum vencimento
    # futuro lido" (sem_vencimento_elegivel) de "há vencimento
    # futuro mas nenhuma estrutura montável" (sem_estrutura). Sem janela de 15 a 60 dias
    # desde 2026-10-06 (quick 261006-b1z); VENCIMENTOS_POR_POSICAO NÃO muda aqui; é só o motivo que deixa de mentir.
    motivo_scan = opcoes_escada.motivo_sem_candidato(vencs, hoje, modo, t)
    tipos_com_cand = {c.get("tipo") for c in candidatos if isinstance(c, dict)}
    for o in objetivos:
        if o["disponivel"] and opcoes_escada.TIPO_DO_OBJETIVO[o["id"]] not in tipos_com_cand:
            o["disponivel"] = False
            o["motivoChave"] = motivo_scan["chave"]
            o["motivo"] = motivo_scan["texto"]
            o["dica"] = motivo_scan["dica"]
    # Os 3 indisponíveis pela MESMA causa da varredura: frase única para a tela.
    if objetivos and all(o["disponivel"] is False and o["motivoChave"] == motivo_scan["chave"]
                         for o in objetivos):
        out["objetivosMotivo"] = motivo_scan

    def _vencs_montaveis(tipo_alvo=None):
        com = {c.get("expiration") for c in candidatos if isinstance(c, dict)
               and c.get("expiration") and (tipo_alvo is None or c.get("tipo") == tipo_alvo)}
        out_v = []
        for v in sorted(x for x in vencs if x in com):
            try:
                dias = (datetime.strptime(v, "%Y-%m-%d").date() - hoje).days
            except (TypeError, ValueError):
                continue
            out_v.append({"iso": v, "texto": f"{v[8:10]}/{v[5:7]}", "dias": dias})
        return out_v

    tipo_obj = opcoes_escada.TIPO_DO_OBJETIVO.get(objetivo) if objetivo else None
    out["vencimentos"] = _vencs_montaveis(tipo_obj)

    expirations = opcoes_curadoria.proximos_vencimentos(
        primeira.get("expirations"), hoje, teto=options_mcp_api.N_MAX_VENCIMENTOS)
    n = len(expirations)
    restam = None
    try:
        if scope:
            cap = options_mcp_api._cap_bloco(scope)
            if cap.get("limite") is not None:
                restam = max(0, int(cap["limite"]) - int(cap.get("usado") or 0))
    except Exception:
        restam = None
    prev = 2 * n + 1 if n > 0 else 1
    out["comparar"] = {
        "vencimentos": expirations, "chamadasPrevistas": prev,
        "rotulo": skill_ref.opcoes_escada_txt(
            modo, "comparar_custo", n=prev, k=n, x=restam if restam is not None else "—"),
        "restamHoje": restam,
    }

    if objetivo is None:
        return out

    varridos = {v["iso"] for v in out["vencimentos"]}
    if vencimento is not None:
        escolhido = vencimento
    else:
        escolhido = out["vencimentos"][0]["iso"] if out["vencimentos"] else None
    out["vencimento"] = escolhido
    if escolhido is None or escolhido not in varridos:
        # Sem vencimento montável nenhum: mesma causa real da varredura (G-01);
        # vencimento pedido fora dos varridos segue sem_estrutura.
        if not out["vencimentos"]:
            out["motivoTexto"] = motivo_scan["texto"]
        else:
            out["motivoTexto"] = skill_ref.opcoes_escada_txt(modo, "sem_estrutura", ticker=t)
        return out

    cands = opcoes_escada.escolher_degraus(candidatos, objetivo, escolhido)
    degraus = []
    for i, c in enumerate(cands):
        try:
            degraus.append(opcoes_escada.degrau_do_candidato(c, i, objetivo, posicao, spot, t, modo))
        except Exception as e:
            obslog.log("err", f"options_escada degrau {t}/{objetivo}/{i}: {type(e).__name__}: {e}",
                       level="warn")
            out["degrausAusentes"].append({
                "indice": i, "motivo": skill_ref.opcoes_escada_txt(modo, "sem_estrutura", ticker=t)})
    out["degraus"] = opcoes_escada.normalizar_barras(degraus)
    for i in range(len(cands), opcoes_escada.DEGRAUS):
        out["degrausAusentes"].append({
            "indice": i, "motivo": skill_ref.opcoes_escada_txt(modo, "sem_estrutura", ticker=t)})
    if not degraus:
        out["motivoTexto"] = skill_ref.opcoes_escada_txt(modo, "sem_estrutura", ticker=t)
    return out


_ID_PERNA_RE = _re.compile(r"^[A-Za-z0-9._:\-]{1,64}$")


@app.get("/api/options/anatomia/{ticker}")
async def options_anatomia(ticker: str, excluir: Optional[str] = None,
                           scope: Optional[str] = Depends(current_scope)):
    """Fase 49 (2026-10-06), ANAT-03/04/06. Custo MCP ZERO (sem cap de cota; nenhuma
    ferramenta MCP paga é chamada). A cadeia vem de `options_provider.get_options`,
    que cacheia por (ticker, vencimento) por 300 s em cada provedor (yahoo e mydata
    consultam o cache ANTES do gate de orçamento): toggle de chip dentro do TTL não
    toca a fonte. Com `mydata`, só a 1ª leitura após o TTL passa pelo gate do
    adaptador (49-REVIEW WR-01, verificado — sem mudança de código). Não
    depende do gate de liquidez (invariante 48-16). Posições só do escopo do
    token; `excluir` é allowlist de ids do ativo + ACOES. Ações entram só com o
    preço médio do store (nunca do cliente)."""
    t = _normalize_ticker(ticker)
    if len(t) < 4:
        raise HTTPException(400, "Ticker inválido.")
    modo = _modo_escada(scope)
    modo_app = (store.get(_conn, "config", user_id=scope) or {}).get("appMode") or "estudo"
    positions = store.get(_conn, "positions", user_id=scope) or []
    posicao = next((p for p in positions if isinstance(p, dict) and p.get("t") == t), None)
    option_positions = store.get(_conn, "optionPositions", user_id=scope) or []
    ids = {p.get("id") for p in option_positions
           if isinstance(p, dict) and p.get("underlying") == t}
    lista = [x.strip() for x in (excluir or "").split(",") if x.strip()]
    if len(lista) > 20:
        raise HTTPException(400, "Lista excluir grande demais.")
    # WR-03 (49-REVIEW): 400 só para formato inválido; id de formato válido mas
    # desconhecido neste escopo (perna encerrada em outro aparelho) é descartado
    # em silêncio — um chip defasado não pode derrubar a anatomia inteira.
    if any(not _ID_PERNA_RE.match(x) for x in lista):
        raise HTTPException(400, "Perna inválida.")
    permitidos = ids | {anatomia_perna.ACOES_ID}
    lista = [x for x in lista if x in permitidos]
    out: dict = {"ticker": t, "modo": modo, "estado": "ok", "motivoTexto": None,
                 "custoMcp": 0, "at": now_str(), "source": None,
                 "estrutura": None, "anatomia": None}
    if not ids:
        out["estado"] = "sem_pernas"
        out["motivoTexto"] = skill_ref.opcoes_escada_txt(modo, "anat_sem_pernas", ticker=t)
        return out
    estrutura, spot, source = await _estrutura_do_ativo(
        t, option_positions, posicao, modo_app, origem="options_anatomia")
    out["estrutura"], out["source"] = estrutura, source
    try:
        out["anatomia"] = anatomia_perna.ler_anatomia(
            option_positions, t, posicao, spot, estrutura, _hoje_brt(), modo,
            excluir=tuple(lista))
    except Exception as e:
        out["estado"] = "erro"
        out["motivoTexto"] = skill_ref.opcoes_escada_txt(modo, "anat_erro")
        obslog.log("err", f"options_anatomia {t}: {type(e).__name__}: {e}", level="warn")
    return out


def _perna_escada_valida(p: Any) -> Optional[dict]:
    """Perna do corpo de /escada/leitura -> dict limpo, ou None se inválida
    (T-48-18): tipo/lado em allowlist, strike e prêmio numéricos > 0, bool
    rejeitado (subclasse de int)."""
    if not isinstance(p, dict):
        return None
    tipo = p.get("tipo")
    lado = p.get("lado")
    if tipo not in ("PUT", "CALL") or lado not in ("compra", "venda"):
        return None
    num = {}
    for k in ("strike", "premio"):
        v = p.get(k)
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not (v > 0) or v != v:
            return None
        num[k] = float(v)
    contrato = p.get("contrato")
    return {"tipo": tipo, "lado": lado, "strike": num["strike"], "premio": num["premio"],
            "contrato": contrato if isinstance(contrato, str) and len(contrato) <= 40 else None}


@app.post("/api/options/escada/leitura")
async def options_escada_leitura(body: dict = Body(default={}),
                                 scope: Optional[str] = Depends(current_scope)):
    """Leitura completa de UMA célula da matriz (Fase 48): rota PURA, sem
    provedor de mercado e sem efeito — nada é persistido, nenhuma ordem; o
    resultado é só exibição do próprio usuário (mesma postura de
    /api/carteira/leitura). As pernas vêm da resposta paga da matriz
    (48-07); o preço de referência é o `precoObjeto` que essa resposta já
    trouxe (ou None — nunca buscado aqui). `execucao.executavel` é SEMPRE
    False: a execução real re-deriva preço no servidor pelas rotas
    existentes (T-48-18)."""
    b = body if isinstance(body, dict) else {}
    t = _normalize_ticker(str(b.get("ticker") or ""))
    if len(t) < 4:
        raise HTTPException(400, "Ticker inválido.")
    objetivo = b.get("objetivo")
    if objetivo not in opcoes_escada.OBJETIVOS:
        raise HTTPException(400, "Objetivo inválido.")
    pernas_in = b.get("pernas")
    if not isinstance(pernas_in, list) or not (1 <= len(pernas_in) <= 2):
        raise HTTPException(400, "Informe de 1 a 2 pernas.")
    pernas = [_perna_escada_valida(p) for p in pernas_in]
    if any(p is None for p in pernas):
        raise HTTPException(400, "Perna inválida: tipo, lado, strike e prêmio são obrigatórios.")
    venc = b.get("vencimento")
    if venc is not None and _iso_ou_none(venc) is None:
        raise HTTPException(400, "Vencimento inválido.")
    indice = b.get("indice")
    if not isinstance(indice, int) or isinstance(indice, bool) or not (0 <= indice < opcoes_escada.DEGRAUS):
        indice = 0
    preco = b.get("precoObjeto")
    spot = float(preco) if (isinstance(preco, (int, float)) and not isinstance(preco, bool)
                            and preco > 0 and preco == preco) else None

    modo = _modo_escada(scope)
    positions = store.get(_conn, "positions", user_id=scope) or []
    posicao = next((p for p in positions if isinstance(p, dict) and p.get("t") == t), None)
    if not isinstance(posicao, dict) or not posicao.get("qty"):
        return {"ticker": t, "modo": modo, "estado": "sem_posicao",
                "motivoTexto": opcoes_escada.objetivos(None, modo)[0]["motivo"], "degrau": None}
    qtd = (store.qty_livre(posicao) // 100) * 100
    degrau = opcoes_escada.leitura(pernas, qtd, posicao.get("avg"), spot, t, objetivo, venc, indice, modo)
    execs = b.get("vencimentosExecutaveis")
    if isinstance(execs, list) and execs and all(_iso_ou_none(x) for x in execs):
        lista = ", ".join(f"{x[8:10]}/{x[5:7]}" for x in execs[:6])
    else:
        lista = "—"
    degrau["execucao"] = {
        "executavel": False,
        "motivo": skill_ref.opcoes_escada_txt(modo, "matriz_so_comparacao", lista=lista),
    }
    return {"ticker": t, "modo": modo, "estado": "ok", "motivoTexto": None, "degrau": degrau}


@app.get("/api/options/tecnico/{ticker}")
async def options_tecnico(ticker: str, period: Optional[str] = None,
                          scope: Optional[str] = Depends(current_scope)):
    """Leitura técnica do ATIVO para a aba Opções — tendência, volatilidade,
    suporte/resistência e a régua de sete pregões. **Custo ZERO de MCP.**

    Decisão D1 da Fase 27 (Alex, 2026-09-13), registrada como Emenda 2 do
    ADR-027: esta leitura sai do motor determinístico do próprio app —
    `technical_snapshot.get`, o MESMO Snapshot Técnico Único que serve
    `/api/technicals/{ticker}`, o Radar e a Watchlist. Nenhuma linha de
    matemática nova: o número já existia, só não chegava à aba.

    **Por que a rota mora aqui e não em `options_mcp_api.py`.** O guardião (iv)
    (`test_mcp_guardioes.py`) obriga TODA rota `/api/options/mcp/*` a passar
    pelo `_cap_check`. Passar esta leitura pelo cap cobraria cota do serviço
    por uma chamada ao serviço que **não acontece** — cobrar pelo que não
    aconteceu. Rota de custo zero e prefixo `/mcp/` são incompatíveis por
    desenho, e é a mesma razão pela qual `/api/options/vigias` mora aqui em
    cima.

    **Por que `current_scope` e não `require_user`.** É o MESMO motor e o
    MESMO dado de `/api/technicals/{ticker}`, que já é `current_scope` (dado
    de mercado público, nenhum dado de conta viaja na resposta — o `scope` não
    entra no payload). Exigir sessão só aqui criaria duas réguas de acesso
    para a mesma informação, e a divergência entre elas seria o defeito.

    **Nada nesta rota toca `mcp.semente.dev`** — provado por bomba no
    `mcp_client.call_tool` em `test_opcoes_tecnico_rota.py`. O ADR-027 §3.3
    (custo de MCP só em clique explícito) sai FORTALECIDO: é justamente esta
    leitura que permite a aba abrir com conteúdo sem gastar cota de ninguém.

    `custoMcp: 0` é campo de CONTRATO, não enfeite: é dele que a tela tira o
    rótulo "grátis" do controle (SC-4). Com o custo na resposta, o front não
    precisa (nem pode) inventar o rótulo por conta própria — e o dia em que
    uma rota passar a custar, o rótulo muda sozinho.
    """
    t = _normalize_ticker(ticker)
    if len(t) < 4:
        raise HTTPException(400, "Ticker invalido.")
    try:
        snap = await technical_snapshot.get(t, period, lambda rng: candle_provider.get_history(t, rng=rng))
    except ValueError:
        raise HTTPException(502, "Sem historico para " + t)
    return {
        "t": t,
        **opcoes_tecnico.leitura(snap),
        "fonte": "motor interno",
        "custoMcp": 0,
        "at": now_str(),
        # C-11/C-30 (REPORT-01), mesmo par de `/api/technicals`: o estado do
        # orçamento da brapi entra na resposta para a tela nunca esconder que
        # o dado pode estar mais velho que o habitual.
        "degradado": _degradado_spot(),
    }


@app.post("/api/options/lastreada/abrir")
async def options_lastreada_abrir(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    """Abre a operação lastreada (venda coberta OU put de proteção) a partir
    da proposta que o motor já ofereceu. Trava de ESCRITA (D-5, T-14-09):
    Modo Estudo nunca executa — a mesma trava do `set_agent`, agravada aqui
    porque é a única deste par que faltava um 403 explícito de servidor."""
    cfg = store.get(_conn, "config", user_id=scope) or {}
    if cfg.get("appMode") != "operador":
        raise HTTPException(403, "Modo Estudo não executa ordens — troque para o Modo Operador para operar.")
    # Trava de servidor contra execução de meia estrutura (Fase 16, Plano 04,
    # T-16-13): `store.abrir_call_coberta`/`store.comprar_put_protecao`
    # executam UMA perna por chamada. Sem esta trava, um cliente que recebesse
    # um collar (Plano 16-03) e postasse o corpo como se fosse proposta de
    # uma perna abriria só a perna que coubesse no `contractSymbol` — o
    # usuário ficaria com METADE da trava protetora, exposto a um risco
    # DIFERENTE do apresentado na tela. A defesa é do SERVIDOR e não da UI,
    # mesma disciplina do 403 de Modo Estudo acima (T-14-23): a UI pode ter
    # bug, o servidor recusa igual. Checa tanto o rótulo `tipo` quanto a
    # presença de mais de uma perna em `pernasContratos`/`pernas` — a trava
    # não depende do cliente ser honesto sobre o rótulo.
    #
    # O collar continua sem caminho de EXECUÇÃO até a Fase 17 (FLOW-03)
    # desenhar a abertura de estrutura de N pernas sobre `store.py`; esta
    # trava é o que impede o vácuo de virar execução parcial silenciosa.
    pernas_declaradas = body.get("pernasContratos") or body.get("pernas")
    if body.get("tipo") == "collar" or (isinstance(pernas_declaradas, list) and len(pernas_declaradas) > 1):
        raise HTTPException(400, "Estrutura de mais de uma perna não é executada por esta rota.")
    underlying = _normalize_ticker(str(body.get("underlying") or ""))
    contract_symbol = str(body.get("contractSymbol") or "")
    contratos = body.get("contratos")
    if len(underlying) < 4 or not contract_symbol or not isinstance(contratos, (int, float)) or contratos < 1:
        raise HTTPException(400, "Operação lastreada inválida.")
    _recusar_execucao_fora_do_pregao(scope)  # quick 261013-vai (D4)
    # prioridade usuario: ver /api/options/buy (quick 261006-oav).
    with mydata_budget.contexto(prioridade="usuario", origem="POST /api/options/lastreada/abrir"):
        chain = await options_provider.get_options(underlying, body.get("expiration"))
    if chain.get("providerStatus") != "ok":
        raise HTTPException(502, "Cotação de opções indisponível no momento — tente novamente.")
    contrato = next((c for c in [*chain.get("calls", []), *chain.get("puts", [])]
                      if c.get("contractSymbol") == contract_symbol), None)
    if not contrato:
        raise HTTPException(404, "Contrato não encontrado na cadeia atual.")
    price = contrato.get("lastPrice")
    if not isinstance(price, (int, float)) or price <= 0:
        raise HTTPException(502, "Sem prêmio disponível para este contrato.")
    # Gate de liquidez em três faixas (quick 260908-ldg): a mesma disciplina
    # do 403 de Modo Estudo e da trava de multiperna acima — a UI pode ter
    # bug (ou nem exibir o confirm de liquidez), o SERVIDOR recusa igual.
    # Ordem: SEM MERCADO primeiro (é a incondicional — nenhuma flag destrava,
    # sem negócio no dia não há prêmio real para simular, CLAUDE.md princípio
    # 4); DIFÍCIL depois, com override explícito por identidade (`is not
    # True`, não truthiness — `"false"`/`1`/`"sim"` não destravam).
    liq_score = liquidity_score(contrato.get("volume"), contrato.get("openInterest"),
                                 contrato.get("bid"), contrato.get("ask"))["score"]
    liq_faixa = faixa_de_liquidez(liq_score)
    if liq_faixa == FAIXA_SEM_MERCADO:
        raise HTTPException(
            400, f"Liquidez SEM MERCADO (score {int(round(liq_score))}/100) — sem negócio "
                 "registrado hoje não dá um prêmio real para simular. Esta operação não pode "
                 "ser aberta neste contrato.")
    if liq_faixa == FAIXA_DIFICIL and body.get("aceitaLiquidezDificil") is not True:
        raise HTTPException(
            400, f"Liquidez DIFÍCIL (score {int(round(liq_score))}/100) — esta operação exige "
                 "confirmação explícita de liquidez. Reenvie com aceitaLiquidezDificil: true "
                 "depois de o usuário confirmar o aviso.")
    contract = {
        "id": contract_symbol, "underlying": underlying,
        "optionType": contrato.get("optionType"), "strike": contrato.get("strike"),
        "expiration": chain.get("expiration"),
        "ivEntrada": contrato.get("impliedVolatility"),
    }
    try:
        if contrato.get("optionType") == "call":
            store.abrir_call_coberta(_conn, contract, int(contratos), price, user_id=scope)
        elif contrato.get("optionType") == "put":
            store.comprar_put_protecao(_conn, contract, int(contratos), price, user_id=scope)
        else:
            raise HTTPException(400, "Tipo de contrato inválido para operação lastreada.")
    except ValueError as e:
        raise HTTPException(400, str(e))
    _disparar_ciclo_imediato(scope)
    out = store.public_state(_conn, user_id=scope)
    out["priceUsed"] = round(price, 2)
    return out


@app.post("/api/options/lastreada/abrir-collar")
async def options_lastreada_abrir_collar(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    """Abre a trava protetora (collar, 2 pernas) — o caminho de ACEITE que a
    Fase 17 (FLOW-03) constrói para fechar a lacuna que a Fase 16 deixou
    explicitamente pendente (`options_lastreada_abrir` acima, comentário "O
    collar continua sem caminho de EXECUÇÃO até a Fase 17").

    (a) Rota NOVA, não uma flag na `/abrir`: a trava de 400 do Plano 16-04
    continua sendo a defesa daquela rota contra execução de meia estrutura;
    um parâmetro tipo `permitirMultiperna` no corpo transformaria essa
    defesa de servidor num opt-out do próprio cliente — exatamente o que ela
    existe para impedir (ADR-026, Decisão 1).
    (b) Re-deriva a proposta no servidor a cada chamada
    (`opcoes_lastreadas.propor(..., multiperna=True)`) porque o ADR-025
    documentou como limitação conhecida que a trava de 16-04 confiava no
    `tipo`/`pernasContratos` que o PRÓPRIO CLIENTE declarava, sem
    re-derivação — aceitável enquanto nenhum cliente montava corpo
    multiperna. Esta rota é exatamente esse cliente, então ela NUNCA confia
    no corpo: contratos, quantidade e prêmios executados vêm sempre da
    proposta fresca (ADR-026, Decisão 2).
    (c) 409 (não 400) quando a proposta re-derivada não bate: o corpo pode
    estar perfeitamente bem formado — o que mudou foi o ESTADO do
    mercado/carteira entre a proposta exibida e o aceite, informação que a
    UI precisa para decidir entre corrigir o corpo e recarregar a proposta
    (ADR-026, Decisão 4)."""
    cfg = store.get(_conn, "config", user_id=scope) or {}
    if cfg.get("appMode") != "operador":
        raise HTTPException(403, "Modo Estudo não executa ordens — troque para o Modo Operador para operar.")

    underlying = _normalize_ticker(str(body.get("underlying") or ""))
    if len(underlying) < 4:
        raise HTTPException(400, "Operação lastreada inválida.")
    pernas = body.get("pernasContratos")
    pernas_validas = (
        isinstance(pernas, list) and len(pernas) == 2
        and all(isinstance(perna, dict) and isinstance(perna.get("contractSymbol"), str)
                and perna.get("contractSymbol") and perna.get("lado") in ("venda", "compra")
                for perna in pernas)
    )
    if not pernas_validas:
        raise HTTPException(400, "Collar exige exatamente duas pernas.")
    contratos_body = body.get("contratos")
    if not isinstance(contratos_body, (int, float)) or contratos_body < 1:
        raise HTTPException(400, "Operação lastreada inválida.")
    _recusar_execucao_fora_do_pregao(scope)  # quick 261013-vai (D4)

    # Fase 19, MULTI-02, critério 3: precondição de ESTADO, não desconfiança
    # do corpo — por isso vem ANTES da re-derivação (evita um fetch de cadeia
    # inútil). A rota de LEITURA (`options_proposta`, `pos_op_aberta` acima)
    # já decide que uma posição com lastreada aberta no `underlying` recebe
    # só proposta de FECHAMENTO, nunca uma nova escolha de `propor()`. Esta
    # rota de ESCRITA replicava só o "ramo B" desse pipeline; sem esta
    # checagem, a ordem put_protecao→collar executaria as DUAS estruturas
    # concorrentes sobre a mesma posição: `comprar_put_protecao`
    # (store.py:1023-1026) NUNCA escreve `qtyTravada`, então o lastro
    # continua livre e `abrir_collar` não encontraria trava nenhuma pela
    # frente. Não é uma trava nova no motor de carteira — é a rota de escrita
    # parando de contradizer a regra que a rota de leitura já aplica desde a
    # Fase 14.
    option_positions = store.get(_conn, "optionPositions", user_id=scope)
    pos_op_aberta = next(
        (pp for pp in option_positions if pp.get("underlying") == underlying and pp.get("lastro")), None)
    if pos_op_aberta:
        raise HTTPException(
            409, f"Já existe uma operação lastreada aberta em {underlying} — "
                 "feche-a antes de montar outra estrutura.")

    # RE-DERIVAÇÃO server-side (ADR-026, Decisão 2) — repete o pipeline do
    # ramo B de `options_proposta` verbatim, com `multiperna=True` FIXO
    # (nunca lido do corpo — ver guardião `test_rota_de_collar_nao_le_
    # multiperna_do_corpo`). Diferente de `options_proposta`, esta rota NÃO
    # engole exceção do pipeline em `degradado`: numa rota de LEITURA,
    # degradar é a resposta certa; numa rota de ESCRITA, degradar seria
    # executar sem a re-derivação que é a própria defesa — por isso qualquer
    # falha inesperada aqui vira 502 explícito, não um estado silencioso.
    try:
        # prioridade usuario: ver /api/options/buy (quick 261006-oav).
        with mydata_budget.contexto(prioridade="usuario", origem="POST /api/options/lastreada/abrir-collar"):
            chain = await options_provider.get_options(underlying)
        if chain.get("providerStatus") != "ok":
            raise HTTPException(502, "Cotação de opções indisponível no momento — tente novamente.")
        positions = store.get(_conn, "positions", user_id=scope)
        posicao = next((pp for pp in positions if pp["t"] == underlying), None)
        cash = store.get(_conn, "cash", user_id=scope)
        modo = cfg.get("appMode") or "estudo"
        try:
            quote = await candle_provider.get_quote(underlying)
        except Exception:
            quote = None
        spot = _spot_from_chain_or_quote(chain, quote)
        periodo = candles_mod.normalize_period(None)   # período CANÔNICO, mesmo da análise técnica
        snap = await technical_snapshot.get(underlying, periodo, lambda rng: candle_provider.get_history(underlying, rng=rng))
        plano = setups.plano_do_resultado(snap["setups"], close=snap.get("close"))
        resultado = opcoes_lastreadas.propor(
            underlying, chain, spot, plano, posicao, cash, modo, _hoje_brt(), multiperna=True)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, "Não foi possível recalcular a proposta — tente novamente.")

    # Fase 19, MULTI-01/MULTI-02: busca por TIPO dentro da lista de
    # candidatos, não mais a suposição de que o collar é sempre o resultado
    # PRIMÁRIO — com put_protecao e collar coexistindo, `motivo` passa a ser
    # `"put_protecao"` mesmo quando o collar está disponível como segundo
    # candidato. Achar o candidato aqui é condição NECESSÁRIA, nunca
    # suficiente: todo o cross-check abaixo continua rodando contra o `p`
    # ENCONTRADO — nenhum corpo passa só por declarar tipo collar.
    p = next((c for c in (resultado.get("candidatos") or []) if c.get("tipo") == "collar"), None)
    if not p:
        raise HTTPException(409, "O collar não está mais disponível — o servidor recalculou a "
                                  "proposta e o resultado mudou.")

    # CROSS-CHECK contra a proposta fresca — cobre de uma vez contrato
    # trocado, contrato faltando, contrato duplicado e lado invertido.
    if int(contratos_body) != p["contratos"]:
        raise HTTPException(409, "Os contratos enviados não conferem com a proposta recalculada pelo servidor.")
    esperado = {perna["contractSymbol"]: perna["lado"] for perna in p["pernasContratos"]}
    enviado = {perna["contractSymbol"]: perna["lado"] for perna in pernas}
    if enviado != esperado:
        raise HTTPException(409, "Os contratos enviados não conferem com a proposta recalculada pelo servidor.")

    # Gate de liquidez em três faixas (quick 260908-ldg) — as MESMAS três
    # regras da rota irmã (`options_lastreada_abrir`), lendo a faixa da
    # PROPOSTA RE-DERIVADA (`p["liquidez"]["faixa"]`), nunca recalculando um
    # score próprio nem lendo faixa do corpo (T-LDG-02: mesma defesa do
    # ADR-026 Decisão 2 contra spoofing). Posicionada DEPOIS do cross-check
    # de contratos (409) e ANTES da execução: um corpo que não confere com a
    # proposta é um erro mais básico e continua respondendo 409.
    liq_faixa_collar = p["liquidez"]["faixa"]
    liq_score_collar = p["liquidez"]["score"]
    if liq_faixa_collar == FAIXA_SEM_MERCADO:
        raise HTTPException(
            400, f"Liquidez SEM MERCADO (score {int(round(liq_score_collar))}/100) — sem "
                 "negócio registrado hoje não dá um prêmio real para simular. Este collar não "
                 "pode ser aberto.")
    if liq_faixa_collar == FAIXA_DIFICIL and body.get("aceitaLiquidezDificil") is not True:
        raise HTTPException(
            400, f"Liquidez DIFÍCIL (score {int(round(liq_score_collar))}/100) — esta operação "
                 "exige confirmação explícita de liquidez. Reenvie com aceitaLiquidezDificil: "
                 "true depois de o usuário confirmar o aviso.")

    # EXECUÇÃO com os dados do SERVIDOR, nunca do corpo. O motor sempre põe a
    # call em pernasContratos[0] e a put em [1] (`_propor_collar`) — localizar
    # por `optionType`, não por índice, é a versão defensiva dessa garantia.
    perna_call = next((perna for perna in p["pernasContratos"] if perna.get("optionType") == "call"), None)
    perna_put = next((perna for perna in p["pernasContratos"] if perna.get("optionType") == "put"), None)
    if not perna_call or not perna_put:
        raise HTTPException(409, "Os contratos enviados não conferem com a proposta recalculada pelo servidor.")

    todos_contratos = [*chain.get("calls", []), *chain.get("puts", [])]
    contrato_call = next((c for c in todos_contratos if c.get("contractSymbol") == perna_call["contractSymbol"]), None)
    contrato_put = next((c for c in todos_contratos if c.get("contractSymbol") == perna_put["contractSymbol"]), None)
    if not contrato_call or not contrato_put:
        raise HTTPException(404, "Contrato não encontrado na cadeia atual.")

    contract_call = {
        "id": contrato_call.get("contractSymbol"), "underlying": underlying,
        "optionType": contrato_call.get("optionType"), "strike": contrato_call.get("strike"),
        "expiration": chain.get("expiration"), "ivEntrada": contrato_call.get("impliedVolatility"),
    }
    contract_put = {
        "id": contrato_put.get("contractSymbol"), "underlying": underlying,
        "optionType": contrato_put.get("optionType"), "strike": contrato_put.get("strike"),
        "expiration": chain.get("expiration"), "ivEntrada": contrato_put.get("impliedVolatility"),
    }
    # Prêmios da proposta RE-DERIVADA — nunca de `body` (ver guardião
    # `test_rota_de_collar_nao_usa_premio_do_corpo`).
    premio_call = float(perna_call["premioUnitario"])
    premio_put = float(perna_put["premioUnitario"])

    try:
        store.abrir_collar(_conn, contract_call, contract_put, int(p["contratos"]),
                            premio_call, premio_put, user_id=scope)
    except ValueError as e:
        raise HTTPException(400, str(e))
    _disparar_ciclo_imediato(scope)
    out = store.public_state(_conn, user_id=scope)
    # Espelho de `pernasContratos`: `priceUsed` (singular, da rota irmã) não
    # descreve duas pernas.
    out["premiosUsados"] = [
        {"contractSymbol": perna_call["contractSymbol"], "lado": "venda", "premioUnitario": round(premio_call, 2)},
        {"contractSymbol": perna_put["contractSymbol"], "lado": "compra", "premioUnitario": round(premio_put, 2)},
    ]
    return out


@app.post("/api/options/lastreada/fechar")
async def options_lastreada_fechar(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    """Fecha a operação lastreada aberta pela rota irmã de abertura acima.
    Mesma trava de Modo Operador (D-5) e mesmo bloqueio por `providerStatus`
    da abertura — fechar também é execução, não só abrir."""
    cfg = store.get(_conn, "config", user_id=scope) or {}
    if cfg.get("appMode") != "operador":
        raise HTTPException(403, "Modo Estudo não executa ordens — troque para o Modo Operador para operar.")
    contract_symbol = str(body.get("contractSymbol") or "")
    pos = next((p for p in store.get(_conn, "optionPositions", user_id=scope) if p["id"] == contract_symbol), None)
    if not pos:
        raise HTTPException(400, "Sem posição em " + contract_symbol)
    _recusar_execucao_fora_do_pregao(scope)  # quick 261013-vai (D4): fechar também é execução
    # prioridade usuario: ver /api/options/buy (quick 261006-oav).
    with mydata_budget.contexto(prioridade="usuario", origem="POST /api/options/lastreada/fechar"):
        chain = await options_provider.get_options(pos["underlying"], pos.get("expiration"))
    if chain.get("providerStatus") != "ok":
        raise HTTPException(502, "Cotação de opções indisponível no momento — tente novamente.")
    contrato = next((c for c in [*chain.get("calls", []), *chain.get("puts", [])]
                      if c.get("contractSymbol") == contract_symbol), None)
    price = contrato.get("lastPrice") if contrato else None
    if not isinstance(price, (int, float)):
        raise HTTPException(502, "Sem prêmio disponível para este contrato.")
    contratos_body = body.get("contratos")
    # QUINTA e ÚLTIMA ocorrência da família do falsy aberta por F10-20260819 em
    # `/api/sell` (as outras: `/api/buy` e `/api/options/buy` na quick
    # 260910-mqs/260911-15a, `/api/options/sell` na quick 260911-cf1, que é a
    # irmã mais próxima em forma). O antigo
    #   `int(c) if isinstance(c, (int, float)) and c > 0 else None`
    # mandava `0`, `-3` E `"abc"` todos para `None` — e `None` AQUI significa
    # FECHAR A OPERAÇÃO INTEIRA. Reproduzido contra o endpoint real: os seis
    # casos (3 valores × 2 ramos) devolviam 200 e zeravam a posição de 300.
    #
    # Agravante que faz esta ser a pior das cinco: o `isinstance` engolia o não
    # numérico EM SILÊNCIO (nas outras rotas `"abc"` ao menos explodia num 500
    # visível), e a TELA manda este campo — `App.jsx:3529`,
    # `A.fecharLastreada({ contractSymbol, contratos: p.contratos })`. As
    # quatro anteriores só eram alcançáveis por chamada direta à API; esta é
    # alcançável por um `p.contratos` indefinido na proposta.
    #
    # Contrato PRESERVADO: `contratos` AUSENTE continua significando fechar
    # TUDO, nos DOIS ramos — é o que a tela depende (guardião de contrato
    # próprio em test_fase5_rejeicao_rotas.py, caminho 21). A guarda rejeita só
    # o valor EXPLÍCITO inválido (`is not None`), com a mesma string
    # "Quantidade inválida." das outras quatro rotas, para a UI não ganhar
    # variante nova.
    #
    # `tipo` da rejeição segue o que o FECHAMENTO gravaria no sucesso, por
    # ramo: `vendida` é RECOMPRA da call coberta (`fechar_call_coberta` grava
    # "COMPRA"), `comprada` é venda da put (`sell_option` grava "VENDA") — a
    # rota não registrava rejeição nenhuma antes desta correção, então o
    # formato vem do motor, não é invenção nova. Escopo anônimo NÃO grava
    # (T-02-07: balde kv compartilhado entre todos os anônimos). A guarda fica
    # DEPOIS da cadeia, e não antes, pela mesma razão de `/api/sell` e
    # `/api/options/sell`: o histórico da rejeição grava o `price` real do
    # contrato, e ele só existe depois da cotação.
    tipo_rejeicao = "COMPRA" if pos.get("side") == "vendida" else "VENDA"
    contratos_n = None
    if contratos_body is not None:
        try:
            contratos_n = int(contratos_body)
        except (TypeError, ValueError):
            # histórico grava o valor CRU quando não converte — mesmo que
            # `/api/sell` e `/api/options/sell` fazem.
            if scope is not None:
                store.registrar_rejeicao(_conn, tipo_rejeicao, contract_symbol, contratos_body, price,
                                          f"Quantidade inválida: {contratos_body}. O fechamento usa contratos inteiros.",
                                          user_id=scope, origem="manual")
            raise HTTPException(400, "Quantidade inválida.")
        if contratos_n <= 0:
            if scope is not None:
                store.registrar_rejeicao(_conn, tipo_rejeicao, contract_symbol, contratos_n, price,
                                          f"Quantidade inválida: {contratos_n}. O fechamento usa contratos inteiros.",
                                          user_id=scope, origem="manual")
            raise HTTPException(400, "Quantidade inválida.")
    if pos.get("side") == "vendida":
        store.fechar_call_coberta(_conn, contract_symbol, price, user_id=scope, contratos=contratos_n)
    elif pos.get("side") == "comprada":
        # `is not None`, não truthiness: depois da guarda acima `contratos_n` só
        # pode ser `None` (ausente = fechar tudo) ou inteiro positivo, mas o
        # `if contratos_n` original era o MESMO padrão falsy de novo, um andar
        # abaixo — deixá-lo aqui manteria a guarda pela metade no dia em que
        # alguém afrouxasse a de cima.
        qty = contratos_n * 100 if contratos_n is not None else None
        store.sell_option(_conn, contract_symbol, price, user_id=scope, qty=qty, motivo="manual")
    else:
        raise HTTPException(400, "Sem posição em " + contract_symbol)
    _disparar_ciclo_imediato(scope)
    out = store.public_state(_conn, user_id=scope)
    out["priceUsed"] = round(price, 2)
    return out


@app.put("/api/agent")
async def agent(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    store.set_agent(_conn, body or {}, user_id=scope)
    return store.public_state(_conn, user_id=scope)


async def _intraday_fetch(ticker: str, rng: str, interval: str):
    """ADR-001 (item 7): fetch da passada intraday. Passa pelo provedor único,
    então a instrumentação e o gatilho do plano B valem aqui também — é
    justamente o caminho onde o feed de B3 sumiu em 31/07."""
    return await candle_provider.get_history(ticker, rng=rng, interval=interval)


@app.get("/api/intraday")
async def intraday_pass(scope: Optional[str] = Depends(current_scope)):
    """Última passada intraday (GLOBAL — o universo é o mesmo para todos).

    Serve o ARMAZENADO, nunca dispara varredura: a passada é do laço, e um
    endpoint que varre sob demanda transformaria custo O(1) em O(requisições).
    """
    from . import intraday as intraday_mod
    stored = intraday_mod.get_stored(_conn)
    if not stored:
        return {"disponivel": False, "interval": intraday_mod.INTERVALO,
                "motivo": "nenhuma passada ainda (roda dentro do pregão)",
                "ultima": intraday_mod.LAST_PASS}
    return {"disponivel": True, **stored}


@app.get("/api/timing/{ticker}")
async def timing_de_entrada(ticker: str, appMode: Optional[str] = None,
                            scope: Optional[str] = Depends(current_scope)):
    """F1 — timing de entrada de UM ativo: plano diário × barra 15m FECHADA.

    Determinístico e O(1): lê os DOIS armazenados globais (Radar diário +
    passada intraday), nunca dispara fetch nem LLM. O vocabulário segue o modo
    (iOS manda ?appMode; web cai na config do escopo) — enquadramento
    regulatório: condição objetiva do plano, nunca "sinal em tempo real".
    """
    from . import intraday as intraday_mod
    from . import timing as timing_mod
    t = _normalize_ticker(ticker)
    if len(t) < 4:
        raise HTTPException(400, "Ticker invalido.")
    cfg = store.get(_conn, "config", user_id=scope) or {}
    modo = appMode or cfg.get("appMode") or "estudo"
    p = candles_mod.normalize_period(None)   # período CANÔNICO do Radar diário
    radar_stored = await asyncio.to_thread(radar_daily.get_stored, _conn, p)
    intra_stored = await asyncio.to_thread(intraday_mod.get_stored, _conn)
    return timing_mod.montar(radar_stored, intra_stored, t, modo)


# --------------------- Camada de entendimento (didática) ---------------------
# ISOLAMENTO POR CONSTRUÇÃO: estes endpoints são NOVOS e o `/api/timing` acima
# fica intocado. É deliberado — a spec sugeria embutir o conceito na resposta
# que já existe, mas aí "o payload do Operador é idêntico ao de hoje" viraria
# promessa a ser testada em vez de fato estrutural. Rota nova não muda rota
# velha, e o guardião de isolamento não tem como ser burlado.
# Custo: zero LLM em qualquer caminho — texto determinístico servido do
# backend, como `skill_ref.TIMING` já faz com as frases de estado.
@app.get("/api/conceitos")
async def get_conceitos(modo: Optional[str] = None, resumido: bool = False,
                        scope: Optional[str] = Depends(current_scope)):
    """Catálogo genérico (sem os números de nenhum card) + estado das chaves de
    desligamento. O front busca uma vez e usa para saber o que existe."""
    cfg = store.get(_conn, "config", user_id=scope) or {}
    voc = "operador" if (modo or cfg.get("appMode")) == "operador" else "educacional"
    return {"ligada": conceitos.didatica_ligada(),
            "assistente": conceitos.assistente_ligado(),
            "modo": voc,
            # Toque longo: setorId → conceito primário. O front declara as
            # regiões; o QUE cada uma explica decide-se aqui — repontear um
            # setor é deploy do Railway, não build de iOS.
            "setores": conceitos.setores(),
            "conceitos": conceitos.catalogo(voc, resumido)}


@app.post("/api/conceito/{cid}")
async def post_conceito(cid: str, body: dict = Body(default={}),
                        scope: Optional[str] = Depends(current_scope)):
    """Conceito ANCORADO nos números que o card está exibindo agora.

    Os números vêm do chamador (o front já os tem de `/api/timing`) e passam
    pelo formatador; campo ausente derruba o parágrafo que dependia dele —
    nenhuma estimativa entra no lugar (Princípio 1). É POST por causa do corpo,
    não por ter efeito: a rota não escreve nada."""
    b = body or {}
    # Camada desligada NÃO é 404: o front precisa distinguir "some a afordância"
    # de "id errado", e 404 nos dois casos deixava a UI sem como decidir.
    if not conceitos.didatica_ligada():
        return {"ligada": False, "id": str(cid)[:40]}
    cfg = store.get(_conn, "config", user_id=scope) or {}
    voc = "operador" if (b.get("modo") or cfg.get("appMode")) == "operador" else "educacional"
    c = conceitos.montar(str(cid)[:40], voc,
                         b.get("dados") if isinstance(b.get("dados"), dict) else None,
                         bool(b.get("resumido")))
    if c is None:
        raise HTTPException(404, "Conceito não existe no catálogo.")
    return {"ligada": True, **c}


_LEITURA_MAX_POSICOES = 60
_LEITURA_MAX_COMPRAS = 200


@app.post("/api/carteira/leitura")
async def post_carteira_leitura(body: dict = Body(default={}),
                                scope: Optional[str] = Depends(current_scope)):
    """Leitura do plano de cada posição de ação (Fase 46, D-03/D-11/D-14).

    Rota PURA, sem efeito e sem provedor de mercado: o preço vem da cotação
    que a tela já mostra (`/api/quotes`); o resultado é só exibição do próprio
    usuário (nada é persistido, nenhuma ordem). Toda aritmética e frase saem
    do motor `cartao_posicao`; o cliente não calcula nada."""
    b = body if isinstance(body, dict) else {}
    posicoes = b.get("posicoes")
    if posicoes is None:
        posicoes = []
    if not isinstance(posicoes, list):
        raise HTTPException(400, "Formato de posições inválido.")
    if len(posicoes) > _LEITURA_MAX_POSICOES:
        raise HTTPException(400, "Carteira grande demais para uma leitura só.")
    cfg = store.get(_conn, "config", user_id=scope) or {}
    pedido = b.get("modo") or cfg.get("appMode")
    modo = "operador" if pedido == "operador" else "educacional"
    leituras: dict = {}
    for item in posicoes:
        if not isinstance(item, dict):
            continue
        t = _normalize_ticker(str(item.get("t") or ""))
        if len(t) < 4:
            continue
        try:
            pos = {"t": t, "qty": item.get("qty"), "avg": item.get("avg"),
                   "stop": item.get("stop"), "alvo": item.get("alvo")}
            se = item.get("setupEntrada")
            if isinstance(se, dict) and ("invalidacao" in se or "lado" in se):
                pos["setupEntrada"] = {"invalidacao": se.get("invalidacao"),
                                       "lado": se.get("lado")}
            compras_brutas = item.get("compras")
            # 46.1 (MD-03b): filtra os dict e só então corta, mantendo as MAIS
            # RECENTES (o front envia antiga→recente).
            compras = [{"qty": c.get("qty"), "price": c.get("price")}
                       for c in (compras_brutas if isinstance(compras_brutas, list) else [])
                       if isinstance(c, dict)][-_LEITURA_MAX_COMPRAS:]
            leituras[t] = cartao_posicao.leitura_plano(pos, item.get("preco"), compras, modo)
        except Exception as e:
            obslog.log("err", f"carteira_leitura {t}: {type(e).__name__}: {e}", level="warn")
    return {"modo": modo, "leituras": leituras}


# O PET — resumo determinístico da tela, para o mascote falar/exibir.
# Custo zero: nenhuma LLM aqui, nenhum fetch ao vivo (Yahoo) — só o que já
# está armazenado (posições/config/agentLog no KV, radar/intraday nas
# passadas periódicas). Toda frase sai pronta do servidor (lei do
# vocabulário): as de estado vêm de timing.montar (skill_ref.TIMING) quando
# aplicável, e as conectivas moram NESTAS funções — o front nunca compõe
# texto. "O que o app NÃO faz" vem SEMPRE primeiro (regra de conceitos.py).
_PET_NAO_FAZ = ("O app não compra nem vende nada: a carteira é simulada e a "
                "decisão é sempre sua.")


def _pet_resumo_mercado(scope: Optional[str], radar_stored: Optional[dict],
                        intra_stored: Optional[dict], operador: bool) -> dict:
    """`pet:mercado` — formato ORIGINAL, intocado (F1). Itens da watchlist com
    o timing de entrada de cada um."""
    from . import timing as timing_mod
    wl = [t for t in (store.get(_conn, "watchlist", user_id=scope) or []) if isinstance(t, str)][:12]
    itens = []
    for t in wl:
        r = timing_mod.montar(radar_stored, intra_stored, t, "operador" if operador else "estudo")
        if r and r.get("estado") not in (None, "sem_plano") and r.get("frase"):
            itens.append({"ticker": t, "estado": r["estado"], "frase": r["frase"]})
    fala = [_PET_NAO_FAZ]
    if itens:
        fala.append("Na sua lista de hoje:")
        fala += [f"{i['ticker']}: {i['frase']}" for i in itens]
        fala.append("As leituras têm a idade da barra de 15 minutos — "
                    "nunca são o agora.")
    else:
        fala.append("O Radar ainda não tem planos armazenados para os ativos "
                    "que você acompanha. Assim que houver, eu explico cada um.")
    if operador:
        perguntas = ["Qual ativo da lista está mais perto do gatilho?",
                     "Por que a leitura tem até 15 minutos de atraso?"]
        if itens:
            perguntas.insert(0, f"O que fazer com {itens[0]['ticker']} nesse estado?")
    else:
        perguntas = ["O que esse estado de timing quer dizer?",
                     "Por que a leitura muda a cada 15 minutos?"]
        if itens:
            perguntas.insert(0, f"Por que {itens[0]['ticker']} está em \"{itens[0]['estado']}\"?")
    return {"itens": itens, "fala": fala, "perguntas": perguntas[:3]}


def _pet_resumo_carteira(scope: Optional[str], intra_stored: Optional[dict], operador: bool) -> dict:
    """`pet:carteira` — posições, preço médio, caixa e resultado aberto. O
    preço de marcação é o ÚLTIMO FECHAMENTO DE 15 MIN armazenado (mesma fonte
    do intraday do pet:mercado) — nunca um fetch ao vivo nesta rota."""
    from . import intraday as intraday_mod
    positions = [p for p in (store.get(_conn, "positions", user_id=scope) or []) if isinstance(p, dict)]
    cash = float(store.get(_conn, "cash", user_id=scope) or 0)
    perguntas = (["Qual posição está mais perto do stop?", "Por que 'aberto' não é o mesmo que realizado?"]
                 if operador else
                 ["O que é preço médio?", "Por que meu resultado aberto muda sem eu vender?"])
    fala = [_PET_NAO_FAZ]
    if not positions:
        fala.append(f"Sua carteira simulada ainda não tem posições. Caixa disponível: R$ {cash:.2f}.")
        return {"fala": fala, "posicoes": 0, "caixa": cash, "perguntas": perguntas}
    linhas, pnl_total, com_preco = [], 0.0, 0
    for p in positions[:12]:
        t = p.get("t"); qty = float(p.get("qty") or 0); avg = float(p.get("avg") or 0)
        r = intraday_mod.resumo_do_ticker(intra_stored, t) if t else None
        close = r.get("close") if (r and isinstance(r.get("close"), (int, float))) else None
        if close is not None:
            pnl = (close - avg) * qty
            pnl_total += pnl; com_preco += 1
            sinal = "+" if pnl >= 0 else "-"
            linhas.append(f"{t}: {qty:.0f} cotas, PM R$ {avg:.2f}, resultado aberto {sinal}R$ {abs(pnl):.2f}.")
        else:
            linhas.append(f"{t}: {qty:.0f} cotas, PM R$ {avg:.2f} — sem cotação intraday armazenada agora.")
    fala.append(f"Você tem {len(positions)} posição(ões) na carteira simulada, caixa de R$ {cash:.2f}.")
    fala += linhas
    if com_preco:
        sinal = "+" if pnl_total >= 0 else "-"
        fala.append(f"Resultado aberto das posições com cotação disponível: {sinal}R$ {abs(pnl_total):.2f}.")
    fala.append("Os preços usam o fechamento da barra de 15 minutos — nunca são o agora.")
    return {"fala": fala, "posicoes": len(positions), "caixa": cash, "perguntas": perguntas}


def _pet_resumo_evolucao(scope: Optional[str], intra_stored: Optional[dict], operador: bool) -> dict:
    """`pet:evolucao` — patrimônio agora e retorno acumulado desde o orçamento
    inicial. Mesma fórmula de `finance.js: equityCurve` (base = orçamento
    inicial; sem ele, o 1º snapshot). Sem quotes ao vivo, "resultado do dia"
    (que depende da variação % do pregão) fica fora — simplificação
    deliberada desta rota custo-zero.

    Fase 2 (02-02): soma `caixaReservado` (ordens pendentes de compra) ao
    patrimônio — sem isto o Boris anunciaria um patrimônio MENOR que o da
    tela no instante em que o usuário cria uma ordem pendente (o valor sai de
    `cash` e entra em `caixaReservado`, mas continua sendo patrimônio do
    usuário: volta ao caixa se a ordem for cancelada). Essa é exatamente a
    classe de defeito "a tela está certa, só o Boris erra" da auditoria de
    v1.0 — o `public_state` da tela já soma os dois (`store.py`), este
    resumo tinha ficado para trás.

    2026-10-06 (quick 261006-bwv): soma também `store.valor_opcoes` — antes a
    rota ignorava TODAS as opções (lastreadas ou não) e divergia da tela; a
    perna avulsa (`buy_option`) debitava o caixa e sumia do patrimônio. Sem
    cotação de contrato nesta rota custo-zero: marca pelo prêmio de abertura
    e diz isso na fala.

    2026-10-06 (quick 261006-dvf): o retorno acumulado deixou de usar
    `config.initialBudget` (campo de formulário; divergia de `finance.js` e
    gerou +10.193 % para ~+2,9 % real). Base = `store.resolver_base_serie`
    sobre `equitySnapshots`; sem base determinável, `retornoAcumuladoPct` é
    None e a fala diz "Não há dados suficientes para concluir." Rota só-leitura."""
    from . import intraday as intraday_mod
    positions = [p for p in (store.get(_conn, "positions", user_id=scope) or []) if isinstance(p, dict)]
    cash = float(store.get(_conn, "cash", user_id=scope) or 0)
    reservado = store.caixa_reservado(_conn, user_id=scope)
    snaps = [s for s in (store.get(_conn, "equitySnapshots", user_id=scope) or [])
             if isinstance(s, dict) and isinstance(s.get("patrimonio"), (int, float))]
    pos_val = 0.0
    for p in positions:
        t = p.get("t"); qty = float(p.get("qty") or 0); avg = float(p.get("avg") or 0)
        r = intraday_mod.resumo_do_ticker(intra_stored, t) if t else None
        close = r.get("close") if (r and isinstance(r.get("close"), (int, float))) else None
        pos_val += qty * (close if close is not None else avg)
    opts = [o for o in (store.get(_conn, "optionPositions", user_id=scope) or []) if isinstance(o, dict)]
    opcoes_val = store.valor_opcoes(opts, None)["valor"] if opts else 0.0
    patrimonio = cash + reservado + pos_val + opcoes_val
    # 2026-10-06 (quick 261006-dvf): base resolvida pela SÉRIE (gêmeo de
    # finance.js `resolverBaseSerie`); `initialBudget` nunca é divisor.
    res = store.resolver_base_serie(snaps)
    base = res["base"]
    ret_acum = ((patrimonio - base) / base * 100) if base else None
    origem = res["origem"]
    if origem == "carimbada" and (res["inicio"] or 0) > 0:
        origem = "carimbada_reinicio"
    desde_br = ""
    if res["desde"]:
        a, m, d = res["desde"].split("-")
        desde_br = f"{d}/{m}/{a}"
    if opts:
        detalhe = f"caixa R$ {cash:.2f} + posições R$ {pos_val:.2f} + opções R$ {opcoes_val:.2f}"
    else:
        detalhe = f"caixa R$ {cash:.2f} + posições R$ {pos_val:.2f}"
    fala = [_PET_NAO_FAZ,
           f"Seu patrimônio simulado agora é R$ {patrimonio:.2f} ({detalhe})."]
    if opts:
        fala.append("O valor das opções usa o prêmio de abertura de cada contrato — sem cotação ao vivo.")
    if reservado > 0:
        fala.append(f"Desse total, R$ {reservado:.2f} está reservado para ordem(ns) pendente(s) — "
                     "volta ao caixa se você cancelar antes da execução.")
    pct_txt = f"{ret_acum:+.1f}%".replace(".", ",") if ret_acum is not None else ""
    fala.append(skill_ref.retorno_acumulado_txt(
        "operador" if operador else "educacional", origem, pct=pct_txt, desde=desde_br))
    fala.append("O valor das posições usa o fechamento da barra de 15 minutos — nunca é o agora.")
    perguntas = (["O que está puxando o resultado desde o início?", "Como leio esse drawdown?"]
                 if operador else
                 ["O que é retorno acumulado?", "Por que meu patrimônio pode cair sem eu operar?"])
    return {"fala": fala, "patrimonio": patrimonio, "retornoAcumuladoPct": ret_acum,
            "retornoAcumuladoOrigem": origem, "retornoAcumuladoDesde": res["desde"],
            "perguntas": perguntas}


def _pet_resumo_radar(p: str, operador: bool) -> dict:
    """`pet:radar` — os candidatos da varredura DO DIA já armazenada
    (`radar_daily.get_stored`), a MESMA fonte que a aba usa quando não força
    uma varredura nova. Nenhum scan é disparado aqui."""
    radar_stored = radar_daily.get_stored(_conn, p)
    results = [r for r in ((radar_stored or {}).get("results") or []) if isinstance(r, dict)]
    perguntas = (["Qual setup tem mais confluência agora?", "O que essa varredura NÃO garante?"]
                 if operador else
                 ["O que é confluência?", "Por que um ativo aparece no topo da varredura?"])
    fala = [_PET_NAO_FAZ]
    if not results:
        fala.append("O Radar ainda não tem uma varredura do dia armazenada. Assim que houver, eu explico os destaques.")
        return {"fala": fala, "candidatos": 0, "perguntas": perguntas}
    top = sorted(results, key=lambda r: -(r.get("confluencia") or 0))[:8]
    fala.append(f"A varredura do dia encontrou {len(results)} ativo(s); os de maior confluência:")
    for r in top:
        conf = r.get("confluencia")
        conf_txt = f"{conf:.0f}%" if isinstance(conf, (int, float)) else "—"
        setup = r.get("melhorSetup") or "sem setup nomeado"
        fala.append(f"{r.get('ticker')}: confluência {conf_txt} · {setup}")
    fala.append("Confluência é quantas famílias de indicadores concordam — não é garantia de resultado.")
    return {"fala": fala, "candidatos": len(top), "perguntas": perguntas}


def _pet_resumo_agente(scope: Optional[str], operador: bool) -> dict:
    """`pet:agente` — estado do Operador, regras ativas e as últimas decisões
    do Diário (`agentLog`, o mesmo que alimenta /api/agent/log)."""
    ag = store.get(_conn, "agent", user_id=scope) or {}
    ativo = bool(ag.get("serverEnabled"))
    modo_ag = ag.get("mode") or ("executar" if ag.get("autonomous") else "sinalizar")
    rules = ag.get("rules") if isinstance(ag.get("rules"), dict) else {}
    regras_on = [k for k in ("stop", "alvo") if rules.get(k) is not False]
    if rules.get("trailing"):
        regras_on.append("trailing")
    fala = [_PET_NAO_FAZ]
    if ativo:
        fala.append(f"O Operador está ATIVO no servidor, modo \"{'executar' if modo_ag == 'executar' else 'apenas sinalizar'}\".")
    else:
        fala.append("O Operador está INATIVO no servidor — ele só age enquanto o app estiver aberto, no modo atual.")
    fala.append("Regras ligadas: " + ", ".join(regras_on) + "." if regras_on else "Nenhuma regra de proteção está ligada agora.")
    log = [e for e in (store.get(_conn, "agentLog", user_id=scope) or []) if isinstance(e, dict)]
    ultimas = log[-3:]
    if ultimas:
        fala.append("Últimas decisões registradas:")
        fala += [f"· {e.get('text') or e.get('kind') or 'evento'}" for e in reversed(ultimas)]
    else:
        fala.append("Ainda não há decisões registradas no Diário do agente.")
    perguntas = (["Por que essa regra está desligada?", "O que motivou a última decisão do Diário?"]
                 if operador else
                 ["O que muda entre 'sinalizar' e 'executar'?", "Por que o Operador só age com o app aberto às vezes?"])
    return {"fala": fala, "ativo": ativo, "modo": modo_ag, "perguntas": perguntas}


def _pet_resumo_historico(scope: Optional[str], operador: bool) -> dict:
    """`pet:historico` — operações fechadas e o agregado de resultado."""
    hist = [h for h in (store.get(_conn, "history", user_id=scope) or []) if isinstance(h, dict)]
    perguntas = (["Qual foi minha operação mais recente?", "Como está minha taxa de acerto?"]
                 if operador else
                 ["O que esse resultado agregado me ensina?", "Uma operação fechada positiva sempre foi uma decisão boa?"])
    fala = [_PET_NAO_FAZ]
    if not hist:
        fala.append("Ainda não há operações no seu histórico simulado.")
        return {"fala": fala, "operacoes": 0, "perguntas": perguntas}
    fechadas = [h for h in hist if isinstance(h.get("pnl"), (int, float))]
    fala.append(f"Seu histórico simulado tem {len(hist)} operação(ões) registradas.")
    if fechadas:
        pnl_total = sum(h["pnl"] for h in fechadas)
        ganhas = sum(1 for h in fechadas if h["pnl"] > 0)
        sinal = "+" if pnl_total >= 0 else "-"
        fala.append(f"Das {len(fechadas)} com resultado calculado, {ganhas} fecharam positivas; agregado {sinal}R$ {abs(pnl_total):.2f}.")
    ultimo = hist[-1]
    fala.append(f"Mais recente: {ultimo.get('type')} de {ultimo.get('t')} em {ultimo.get('date')}.")
    return {"fala": fala, "operacoes": len(hist), "perguntas": perguntas}


def _pet_resumo_perfil(scope: Optional[str], cfg: dict, operador: bool) -> dict:
    """`pet:perfil` — modo, orçamento, risco e notificações. A tela com menos
    "o que explicar"; resumo deliberadamente mais simples que as demais.

    `operador` (não `cfg.get("appMode")` sozinho) decide o texto E as
    perguntas — mesma regra das demais telas: o app nativo manda seu
    `appMode` LOCAL via query `modo` (persistence.js), que pode estar à
    frente do que o servidor tem gravado; usar só `cfg` aqui mostraria um
    modo desatualizado justamente na tela que fala sobre o modo."""
    prof = store.get(_conn, "profile", user_id=scope) or {}
    modo_app = "operador" if operador else "estudo"
    budget = cfg.get("initialBudget")
    risco = prof.get("risco")
    notif_on = bool((cfg.get("notif") or {}).get("enabled"))
    fala = [_PET_NAO_FAZ, f"Você está no modo {'Operador' if modo_app == 'operador' else 'Estudo'}."]
    if isinstance(budget, (int, float)) and budget > 0:
        fala.append(f"Orçamento inicial simulado: R$ {float(budget):.2f}.")
    if risco:
        fala.append(f"Seu perfil de risco cadastrado é \"{risco}\".")
    fala.append("Notificações estão " + ("ativas" if notif_on else "desativadas") + ".")
    perguntas = (["O que trava se eu ligar entrada automática?", "Onde ajusto o % de risco por trade?"]
                 if operador else
                 ["O que muda entre Modo Estudo e Modo Operador?", "Por que meu perfil de risco importa?"])
    return {"fala": fala, "modo": modo_app, "notificacoesAtivas": notif_on, "perguntas": perguntas}


def _pet_resumo_opcoes(scope: Optional[str], operador: bool) -> dict:
    """`pet:opcoes` — Fase 26, achado A1. A aba Opções existia no front desde a
    Fase 24 e nunca foi registrada em `conceitos.PET_TELAS`: o resumo caía no
    fallback de "mercado" (devolvia a Watchlist) e o /api/assistente recusava
    `pet:opcoes` com 400.

    O que esta rota NÃO faz, de propósito (princípio 4 do CLAUDE.md, "não
    invente valores"):

    · não consulta `mcp.semente.dev`. A cadeia, a proposta e a avaliação de
      setup da aba custam chamadas ao serviço e só saem de um clique explícito
      da pessoa (ADR-027 §3.3); disparar aqui gastaria orçamento sem ninguém
      pedir e esta família de rotas é custo-zero por contrato;
    · **também não busca candle nem monta snapshot técnico.** A Fase 27 (D1)
      criou `GET /api/options/tecnico/{ticker}`, que é custo ZERO de MCP — mas
      não é custo zero de REQUISIÇÃO de mercado: ela pode acionar o provedor de
      candles e o orçamento da brapi é finito (ADR-008). Dizer DE ONDE a
      leitura técnica vem é diferente de buscá-la, e este resumo só diz;
    · não afirma qual ativo/tese/vencimento está selecionado. Essa escolha é
      estado LOCAL de `OpcoesScreen.jsx` (isolado por desenho — não importa
      nada de `App.jsx`) e não existe no servidor. Ela chega ao assistente pelo
      `snapshot` que o front manda no POST /api/assistente, não por aqui.

    Sobra o que é determinístico do lado do servidor: o universo da aba (as
    POSIÇÕES da carteira, mesma fonte que `OpcoesScreen` passou a usar) e as
    posições de opção já abertas na carteira simulada (`optionPositions`,
    ADR-003). E o resumo DIZ o que não sabe, em vez de calar.

    2026-09-13 (Fase 27, D3): até esta data o universo era a `watchlist`, e a
    troca não é cosmética — a aba monta estrutura LASTREADA em ação que a
    pessoa tem, e lista de interesse não é lastro. O texto abaixo acompanhou a
    troca em TODOS os pontos, não só no que lê o kv: descrever um produto que
    já não existe é o defeito A1/A5/A6 que a Fase 26 acabou de corrigir."""
    posicoes = [p for p in (store.get(_conn, "positions", user_id=scope) or []) if isinstance(p, dict)]
    universo = []
    for p in posicoes:
        t = p.get("t")
        if isinstance(t, str) and t and t not in universo:
            universo.append(t)
    opts = [p for p in (store.get(_conn, "optionPositions", user_id=scope) or []) if isinstance(p, dict)]
    com_lastro = [p for p in opts if p.get("lastro")]
    fala = [_PET_NAO_FAZ]
    if universo:
        fala.append(f"A aba Opções trabalha sobre os ativos que você TEM: os {len(universo)} "
                    f"da sua carteira, um por vez — {', '.join(universo[:6])}"
                    + ("…" if len(universo) > 6 else "") + ".")
    else:
        # Mesma substância do estado vazio da TELA (D2, `copy.opcoesCarteiraVazia`):
        # o motivo e o caminho. Se o assistente dissesse outra coisa, ele
        # contradiria a tela que a pessoa está olhando enquanto pergunta.
        fala.append("A aba Opções trabalha sobre os ativos que você TEM: toda estrutura "
                    "montada lá é lastreada em ação da sua carteira, e a sua carteira "
                    "simulada ainda está vazia. Lista de interesse não entra no lugar — "
                    "interesse não é lastro. Comece escolhendo um ativo na Carteira.")
    if opts:
        subjacentes = sorted({str(p.get("underlying")) for p in opts if p.get("underlying")})
        fala.append(f"Na carteira simulada você tem {len(opts)} posição(ões) de opção"
                    + (f" sobre {', '.join(subjacentes)}" if subjacentes else "") + ".")
        if com_lastro:
            fala.append(f"{len(com_lastro)} dela(s) está(ão) com lastro registrado em ações da carteira.")
    else:
        fala.append("Você ainda não tem nenhuma posição de opção na carteira simulada.")
    # 2026-09-13 (Fase 27, D1 — correção C8). Até esta data a função afirmava,
    # numa frase só: "A leitura da aba é de FIM DE PREGÃO e vem do serviço de
    # opções". Com o motor híbrido no ar isso virou meia verdade dita como
    # verdade inteira — tendência, volatilidade e suporte/resistência passaram
    # a sair do motor interno, sobre a série diária, com OUTRO carimbo. As duas
    # fontes ficam separadas e NOMEADAS; o que continua verdadeiro das duas
    # (nada é recalculado aqui, nenhuma delas é "o agora") continua dito.
    fala.append("Tendência, volatilidade e suporte/resistência do ativo — e a evolução "
                "dos últimos sete pregões — saem do motor determinístico do próprio "
                "app, sobre a série diária: é leitura de pregão FECHADO e não custa "
                "consulta nenhuma.")
    fala.append("Cadeia, vencimentos, estruturas e a avaliação dos seus vigias vêm do "
                "serviço de opções, e essa parte é de FIM DE PREGÃO.")
    fala.append("Nenhuma das duas é o agora, e nada é recalculado aqui.")
    fala.append("Os vigias que você gravou aparecem no topo da aba e não dependem do "
                "ativo aberto: eles continuam lá mesmo com nenhum ativo selecionado.")
    fala.append("Eu não sei qual ativo você abriu na aba agora — essa escolha "
                "vive na tela, não no servidor. Pergunte com a tela aberta e eu "
                "leio o que ela me manda.")
    perguntas = (["Que estruturas fazem sentido com o ativo neste comportamento?",
                  "Por que abrir a cadeia custa chamadas ao serviço?",
                  "O que muda no risco quando eu vendo uma opção em vez de comprar?"]
                 if operador else
                 ["O que é uma opção?",
                  "Qual a diferença entre call e put?",
                  "Por que a leitura de opções é de fim de pregão?"])
    # A CHAVE `universo` fica (é contrato do front); o que mudou é o que ela
    # carrega — os tickers das POSIÇÕES, não os da lista de interesse.
    return {"fala": fala, "universo": universo[:12], "posicoesOpcoes": len(opts),
            "posicoesComLastro": len(com_lastro), "perguntas": perguntas}


@app.get("/api/pet/resumo")
async def get_pet_resumo(modo: Optional[str] = None, tela: Optional[str] = None,
                         scope: Optional[str] = Depends(current_scope)):
    """F4: `tela` escolhe QUAL aba resumir — mesma allowlist do /api/assistente
    (`conceitos.PET_TELAS`); tela ausente ou desconhecida cai em "mercado"
    (comportamento de antes da F4, quando só essa tela existia)."""
    from . import intraday as intraday_mod
    if not conceitos.didatica_ligada():
        return {"ligada": False}
    aba = tela if tela in conceitos.PET_TELAS else "mercado"
    cfg = store.get(_conn, "config", user_id=scope) or {}
    operador = (modo or cfg.get("appMode")) == "operador"
    voc = "operador" if operador else "educacional"
    if aba == "mercado":
        p = candles_mod.normalize_period(None)
        radar_stored = await asyncio.to_thread(radar_daily.get_stored, _conn, p)
        intra_stored = await asyncio.to_thread(intraday_mod.get_stored, _conn)
        extra = _pet_resumo_mercado(scope, radar_stored, intra_stored, operador)
    elif aba == "carteira":
        intra_stored = await asyncio.to_thread(intraday_mod.get_stored, _conn)
        extra = _pet_resumo_carteira(scope, intra_stored, operador)
    elif aba == "evolucao":
        intra_stored = await asyncio.to_thread(intraday_mod.get_stored, _conn)
        extra = _pet_resumo_evolucao(scope, intra_stored, operador)
    elif aba == "radar":
        p = candles_mod.normalize_period(None)
        extra = _pet_resumo_radar(p, operador)
    elif aba == "agente":
        extra = _pet_resumo_agente(scope, operador)
    elif aba == "historico":
        extra = _pet_resumo_historico(scope, operador)
    elif aba == "opcoes":
        # Fase 26 / A1 — sem `await`: a rota de opções é custo-zero, não toca
        # o serviço de opções (ver docstring de `_pet_resumo_opcoes`).
        extra = _pet_resumo_opcoes(scope, operador)
    else:  # "perfil"
        extra = _pet_resumo_perfil(scope, cfg, operador)
    return {"ligada": True, "modo": voc, "tela": aba, **extra}


# Fase F3 — a KB (grátis, pública) tenta responder ANTES da LLM (paga, exige
# conta). `GET /api/kb/buscar` expõe a mesma busca por conta própria: útil
# para quem quer consultar o glossário sem passar pelo fluxo do assistente
# (uso futuro/opcional do front), e serve de prova em separado de que a busca
# funciona sem autenticação nenhuma.
@app.get("/api/kb/buscar")
async def get_kb_buscar(q: str = "", modo: Optional[str] = None,
                        scope: Optional[str] = Depends(current_scope)):
    """Busca pública na base de conhecimento — sem custo, sem conta.

    Sem corte de confiança (isso é `kb.resolver()`, usado só dentro de
    `/api/assistente`): aqui é busca de verdade, devolve os verbetes mais
    relevantes mesmo quando a pontuação é baixa — quem decide o que fazer com
    isso é quem chamou."""
    from . import kb
    cfg = store.get(_conn, "config", user_id=scope) or {}
    voc = "operador" if (modo or cfg.get("appMode")) == "operador" else "educacional"
    achados = kb.buscar(q, limite=5)
    return {"query": q, "resultados": [kb.formatar(v, voc) for v in achados]}


# Fase 38 (KB Didática ampliada) — D-04: o front busca o catálogo INTEIRO uma
# única vez por modo e filtra localmente (busca live client-side), em vez de
# bater na rota de busca a cada tecla. Pública, sem custo, sem conta — mesmo
# perfil de `GET /api/kb/buscar`. Sem cache de servidor: o catálogo já é
# "custo desprezível" (ver docstring de `kb.catalogo()`).
@app.get("/api/kb/catalogo")
async def get_kb_catalogo(modo: Optional[str] = None,
                          scope: Optional[str] = Depends(current_scope)):
    """Catálogo completo da base de conhecimento — sem custo, sem conta.

    Devolve o catálogo formatado no modo resolvido: `familias` (9, rotuladas)
    + todos os `verbetes` (com `titulo`/`texto`/`termos`/`veja`). Só
    `appMode` da config sai daqui para escolher o vocabulário — nada mais da
    config é ecoado na resposta."""
    from . import kb
    cfg = store.get(_conn, "config", user_id=scope) or {}
    voc = "operador" if (modo or cfg.get("appMode")) == "operador" else "educacional"
    return kb.catalogo_formatado(voc)


# Fase 4/F3 — ASSISTENTE de entendimento. A KB (grátis) responde primeiro; só
# quando ela não cobre a pergunta com confiança é que a rota cai para a LLM
# (paga, sob conta).
@app.post("/api/assistente")
async def post_assistente(body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    """Pergunta livre sobre a tela atual, respondida no vocabulário do modo.

    Roteamento KB → LLM (Fase F3): `kb.resolver(...)` tenta a base determinís-
    tica primeiro — grátis, sem conta, sem tocar `ai_activity` nem o teto de
    custo. Só quando ela devolve `None` (não cobre com confiança) é que a rota
    exige conta e cai para a LLM. EXIGIR CONTA no caminho LLM é motivo
    técnico, não comercial: `ai_activity` grava com `user_id=scope`, e
    `scope=None` é UM balde compartilhado por TODOS os anônimos — um teto por
    escopo ali deixaria um usuário esgotar a cota de todo mundo. Quem não tem
    conta e faz uma pergunta que a KB não cobre continua com a camada
    determinística completa (o "?" de cada card) — só não tem a LLM.
    """
    from . import assistente as assist, kb
    b = body or {}
    pergunta = str(b.get("pergunta") or "").strip()
    if not pergunta:
        raise HTTPException(400, "Escreva a sua pergunta sobre esta tela.")
    tela = str(b.get("tela") or "")
    # `config` no CORPO é o caminho do iPhone: lá o modelo e a chave vivem no
    # aparelho, e o servidor não os tem. Omitir isto foi o que produziu
    # "Nenhum modelo de IA configurado" em produção no scanDeep (qa/29).
    config = b.get("config") or store.get(_conn, "config", user_id=scope)
    modo = b.get("modo") or (config or {}).get("appMode") or "estudo"
    voc = "operador" if modo == "operador" else "educacional"
    # 2026-09-12 (Fase 26, achado A2) — A KB VEM ANTES DA CHECAGEM DE TELA.
    # Ordem anterior: validar `tela` contra as allowlists e só depois tentar a
    # KB. Efeito: uma pergunta de glossário que os 83 verbetes respondem de
    # graça ("o que é RSI?") era recusada com 400 por causa da TELA de onde
    # ela partiu — e foi exatamente isso que aconteceu com a aba Opções entre
    # a Fase 24 e hoje (achado A1). A dependência estava invertida: a KB não
    # lê a tela para responder, então a tela não pode ser condição para ela.
    #
    # Isto NÃO afrouxa a allowlist, e a razão dela continua intacta: `tela`
    # nunca entra em `kb.resolver` (que recebe só `pergunta` e `voc`), logo um
    # id desconhecido segue sem virar contexto de prompt. Quando a KB não
    # resolve, as duas checagens rodam abaixo, antes de exigir conta e antes
    # de qualquer gasto — id que o backend não conhece continua 400.
    resolvido_pela_kb = kb.resolver(pergunta, voc)
    if resolvido_pela_kb is not None:
        return resolvido_pela_kb
    # `tela: "setor:<id>"` e `tela: "pet:<id>"` validam contra os REGISTROS,
    # antes de gastar qualquer coisa: id que o backend não conhece é 400,
    # nunca contexto de prompt. As allowlists são SETORES e PET_TELAS — as
    # mesmas fontes que o catálogo e o pet servem.
    if tela.startswith("setor:") and tela[len("setor:"):] not in conceitos.SETORES:
        raise HTTPException(400, "Setor desconhecido.")
    if tela.startswith("pet:") and tela[len("pet:"):] not in conceitos.PET_TELAS:
        raise HTTPException(400, "Tela desconhecida.")
    if not scope:
        raise HTTPException(401, "Faça login para continuar.")
    # Chave PRÓPRIA dispensa o teto: ele protege o bolso do Alex, e barrar
    # alguém de gastar o próprio dinheiro é atrito que faz o app parecer
    # quebrado. Quem usa a chave gerenciada segue sob cota e sob teto.
    byok = bool(llm.resolve_key(config))
    config, _consume_ai = _ai_apply_managed(scope, config)
    # F5: `historico` (últimos turnos da MESMA conversa) é opcional — sem ele
    # o comportamento é o de antes, pergunta isolada. Vem do CORPO porque é
    # estado da conversa que o front já tem (mensagens trocadas), não algo
    # que o servidor guarda entre chamadas.
    historico = b.get("historico")
    # 25-04: o teto em R$/dia passa a ser o do plano da conta, resolvido AQUI
    # (no chamador) e entregue pronto — `assistente.teto_dia_brl` continua
    # sendo a camada de baixo, para quem não configurou plano nenhum. Resolver
    # lá dentro obrigaria `assistente.py` a conhecer o catálogo e o escopo.
    teto = _limite_do_plano(scope, "assistente_brl_dia", assist.teto_dia_brl)
    try:
        r = await assist.responder(_conn, config, scope, modo,
                                   b.get("tela"), b.get("snapshot"), pergunta,
                                   byok=byok, historico=historico, teto=teto)
    except assist.TetoAtingido as e:
        raise HTTPException(429, str(e))
    except Exception as e:  # noqa: BLE001 — erro do provedor vira texto público
        raise HTTPException(502, llm.public_error(e))
    _consume_ai()
    r["fonte"] = "llm"
    return r


_KINDS_DIARIO_PUSH = ("operador", "ordem")


async def _notify_push(uid, title, body, extra=None) -> dict:
    """Funil de envio de TODO push automático (laço, ciclos fora do laço,
    Radar, ordens pendentes). Quick 261209-psh (A5): era uma closure do
    startup que descartava `{sent,total,detalhes}` — sem aparelho ou com o
    APNs recusando, o aviso de um stop executado morria calado. Agora devolve
    o diagnóstico e, quando nada foi entregue, grava um warn no Diário, conta
    a falha (`agent.PUSH_FAIL_TODAY`) e loga uma linha no servidor.

    `extra` (260824-i45, item 1): sem isto o payload chega sem `data.t`,
    `web/src/notify.js:382` descarta em silêncio e o toque no push abre o
    app sem destino. Prévia do Radar chama `notify_push(uid, titulo, corpo)` SEM
    extra (os guardiões de test_radar_daily fixam essa assinatura de 3
    argumentos); o kind entra aqui, pelo título canônico, para o push ganhar
    `interruption-level: passive` sem tocar a assinatura nem inventar `t`.

    Divisão de trabalho com `agent._avisar` (sem contagem dupla): ESTE funil
    grava o rastro (Diário + log) de qualquer push automático; o CONTADOR
    `PUSH_FAIL_TODAY` é de execução do agente (qa/46) e mora em `_avisar`, que
    recebe este mesmo dict de volta."""
    if extra is None and title == skill_ref.PUSH_RADAR["titulo"]:
        extra = {"kind": "radar"}
    r = await push.send_to_user(_conn, uid, title, body, extra=extra)
    if isinstance(r, dict) and not r.get("sent"):
        motivo = "; ".join(r.get("detalhes") or []) or "nenhum aparelho registrado"
        print(f"[push] NÃO entregue a {str(uid)[:8]}… ({title}): {motivo[:200]}")
        # O warn no DIÁRIO é só para execução do Operador e ordem pendente: a
        # prévia do Radar vai para quase todo mundo (prefs.radar default True),
        # e conta só-web/sem aparelho ganharia um warn por dia de ruído. O
        # `pushHistorico` (send_to_user) e o log acima seguem para todos.
        if (extra or {}).get("kind") not in _KINDS_DIARIO_PUSH:
            return r
        try:
            store.push_agent_log(_conn, [{"time": now_str(), "kind": "warn",
                                          "text": f"Push NÃO entregue — {title}: {motivo[:240]}. "
                                                  "O evento segue registrado aqui no Diário."}],
                                 user_id=uid)
        except Exception as e:  # noqa: BLE001 — rastro nunca derruba o envio
            print(f"[push] registro no Diário falhou: {e}")
    return r


async def _ciclo_com_push(scope: Optional[str], origem: str, push_em_background: bool = False) -> dict:
    """Quick 261209-psh (A6): UM caminho para `/api/cycle`, o ciclo imediato e
    o run-now — o mesmo funil de push do `scheduler_loop`. Antes os três
    chamavam `run_cycle_for` sem push: o stop executado com o app aberto no
    iPhone nunca notificava, e o laço não repete o aviso porque a posição já
    foi vendida."""
    # Fase 53 D-06 (2026-12-14): em `on` e DENTRO do pregão a rota não executa —
    # só acorda o laço (passada rápida do escopo). Fora do pregão o corpo de hoje
    # roda: o ramo de mercado fechado de `_run_cycle_inner` é o caminho do
    # vencimento A3/A4 e nunca vende ação. Kill-switch ligado: nem acorda.
    from . import pregao as _pregao_ciclo
    if motor_insumos.modo() == "on" and _pregao_ciclo.in_market_hours():
        if agent_mod.kill_switch_on():
            return {"events": [], "executed": 0, "acordado": False, "killSwitch": True}
        if not despertador.acordar(scope, origem):
            # WR-04: sem laço consumidor o pedido só ficou na fila; não prometer "em instantes".
            return {"events": [], "executed": 0, "acordado": False, "semLaco": True}
        return {"events": [], "executed": 0, "acordado": True}
    res = await agent_mod.run_cycle_for(_conn, scope, candle_provider.get_quotes_exclusive, origem=origem,
                                        snapshot_getter=_snapshot_para_trailing,  # F2
                                        option_quotes_getter=options_provider.get_options) or {}  # v2
    # 261211-nex (decisão do Alex, 2026-12-11): marco atingido e barrado por guarda
    # (`naoExecutado`) também passa pelo funil, mesmo com executed == 0.
    if scope and (res.get("executed") or agent_mod.tem_marco_nao_executado(res)):
        async def _funil():
            try:
                await agent_mod.push_eventos_executados(_conn, scope, res, _notify_push)
            except Exception as e:  # noqa: BLE001 — push é best-effort; a execução já ocorreu
                print(f"[push] funil do ciclo ({origem}) de {scope[:8]}… falhou: {e}")
        if push_em_background:
            # `/api/cycle` (foreground): o APNs pode levar até ~10 s por POST (2 com o
            # fallback de ambiente) e estouraria o TIMEOUT_MS=15000 do cliente — a UI
            # diria "erro no ciclo" com a venda já feita (princípio 9). Responde já.
            asyncio.get_event_loop().create_task(_funil())
        else:
            await _funil()
    return res


def _disparar_ciclo_imediato(scope: Optional[str]) -> None:
    """2026-08-07: quando o usuário MEXE numa posição (compra, venda, define
    stop/alvo), o gatilho recém-armado só era avaliado no próximo tick do
    scheduler — até `intervalMin` (60min hoje na conta que motivou isto).
    Dispara o MESMO ciclo em background (mesma técnica de /api/agent/run-now:
    task solta, nunca bloqueia a resposta da compra/venda/stop) pra reavaliar
    na hora. Só pra quem tem conta — anônimo não tem Operador no servidor."""
    if not scope or agent_mod.kill_switch_on():
        return

    async def _bg():
        try:
            await _ciclo_com_push(scope, "imediato")
        except Exception as e:  # noqa: BLE001 — o erro já foi para o agentLog
            print(f"[agent] ciclo imediato de {scope} falhou: {e}")

    asyncio.get_event_loop().create_task(_bg())


async def _snapshot_para_trailing(ticker: str):
    """F2: insumo técnico do trailing dinâmico (ATR e velas), pelo MESMO STU que
    N1/N2/N3 leem — nada de um segundo caminho de candles com outro número.

    Custo: usa o `candle_cache` (`_MIN_DELTA_INTERVAL` de 45 s), então dentro de
    um ciclo de 5 min é no máximo 1 requisição por ticker EM POSIÇÃO — não pelo
    universo. Candles DIÁRIOS: a F2 não depende do ADR do intraday.
    Falha vira None: o agente cai para o percentual e registra a troca.
    """
    try:
        return await technical_snapshot.get(ticker, None,
                                            lambda rng: candle_provider.get_history(ticker, rng=rng))
    except Exception:  # noqa: BLE001 — insumo do trailing nunca derruba o ciclo
        return None


def _frase_ciclo_fechado(scope) -> str:
    """Frase canônica "Mercado fechado — nada foi executado…" (quick 261013-vai,
    D2) no modo da conta; usada por /api/cycle e /api/agent/run-now."""
    from . import pregao
    cfg = store.get(_conn, "config", user_id=scope) or {}
    modo = "operador" if cfg.get("appMode") == "operador" else "educacional"
    return skill_ref.execucao_fora_pregao_txt(modo, "ciclo_fechado", abertura="%02d:%02d" % pregao.grade().abertura)


@app.post("/api/cycle")
async def cycle(scope: Optional[str] = Depends(current_scope)):
    # FASE 3.1: o motor de regras foi PORTADO para agent.py (roda também no
    # scheduler do servidor) — este endpoint (ciclo foreground) o reusa.
    positions = store.get(_conn, "positions", user_id=scope)
    res = await _ciclo_com_push(scope, "agendado", push_em_background=True)  # 261209-psh: origem de sempre do foreground
    out = store.public_state(_conn, user_id=scope)
    out["quotes"] = await candle_provider.get_quotes_exclusive([p["t"] for p in positions]) if positions else {}
    if res.get("killSwitch"):  # Fase 53 D-10: em on o kill-switch não acorda nada; diz a verdade
        out["acordado"] = False
        out["mensagem"] = "Kill-switch global ligado: o servidor não está conferindo proteções agora."
    elif res.get("semLaco"):  # WR-04: pedido na fila, mas o laço do servidor não está de pé
        out["acordado"] = False
        out["mensagem"] = ("O laço do servidor não está ativo agora: seu pedido ficou na fila e será "
                           "atendido quando ele voltar. Nada foi conferido ainda.")
    elif res.get("acordado"):  # Fase 53 D-10: o pedido foi aceito, a execução é do laço
        out["acordado"] = True
        out["cicloEmAndamento"] = True
        out["mensagem"] = "Proteções conferidas pelo servidor em instantes — o resultado aparece no Diário."
    elif res.get("mercadoFechado"):  # quick 261013-vai (D2): o portão do motor já avisou no Diário
        out["mercadoFechado"] = True
        out["mensagem"] = _frase_ciclo_fechado(scope)
    elif res.get("skipped"):
        # quick 261021-spd (W2 da revisão): `run_cycle_for` não rodou porque outro
        # ciclo da mesma conta (scheduler, outro aparelho) estava em andamento.
        # Antes o `skipped` morria aqui e a UI dizia "Ciclo executado." sem ciclo
        # nenhum (princípio 9: estado correto, nunca inventado).
        out["cicloEmAndamento"] = True
        out["mensagem"] = ("Já havia um ciclo do Operador em andamento nesta conta — "
                           "nada novo foi executado agora. O resultado aparece no Diário.")
    return out


# FASE 2 (2.5) — telemetria didática: histórico de análises por ativo.
@app.post("/api/analysis-log/{ticker}")
async def analysis_log(ticker: str, body: dict = Body(default={}), scope: Optional[str] = Depends(current_scope)):
    t = _normalize_ticker(ticker)
    entry = dict(body or {})
    entry.setdefault("at", now_str())
    store.push_analysis_log(_conn, t, entry, user_id=scope)
    return store.public_state(_conn, user_id=scope)


# qa/30 (Fase A) — autoavaliação da IA: lista crua (debug/detalhe) e
# estatísticas agregadas (painel "Eficiência da IA" em Observabilidade).
# Fora do public_state DE PROPÓSITO — pode crescer até 500 registros e não
# precisa ir em toda resposta de ação da carteira, só quando a tela é aberta.
@app.get("/api/analysis-outcomes")
async def get_analysis_outcomes(scope: Optional[str] = Depends(current_scope)):
    return {"outcomes": db.kv_get(_conn, "analysisOutcomes", [], user_id=scope) or []}


@app.get("/api/analysis-outcomes/stats")
async def get_analysis_outcomes_stats(modo: Optional[str] = None, tipo: Optional[str] = None,
                                       scope: Optional[str] = Depends(current_scope)):
    outcomes = db.kv_get(_conn, "analysisOutcomes", [], user_id=scope) or []
    return analysis_outcomes.compute_stats(outcomes, modo=modo, tipo=tipo)


# qa/45: Atividade da IA — custo estimado (R$) acumulado + histórico por chamada.
@app.get("/api/ai-activity")
async def get_ai_activity(scope: Optional[str] = Depends(current_scope)):
    return ai_activity.snapshot(_conn, scope)


# qa/35 (P2): export CSV do registro bruto — o usuário leva a estatística pra
# planilha. Texto simples (o app compartilha/copia); célula vazia = sem dado.
@app.get("/api/analysis-outcomes/export.csv")
async def get_analysis_outcomes_csv(scope: Optional[str] = Depends(current_scope)):
    outcomes = db.kv_get(_conn, "analysisOutcomes", [], user_id=scope) or []
    csv = analysis_outcomes.to_csv(outcomes)
    return PlainTextResponse(csv, media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": "attachment; filename=boris-eficiencia-ia.csv"})


# FASE 3.3b — registro do token de push do aparelho (exige conta).
# 2026-08-05: a chamada passa a carregar TAMBÉM o consentimento, o modo e o
# universo de ativos. Motivo: no aparelho a `config` é local (deviceStore grava
# em localStorage e nunca chama a API), então o servidor não tem outro jeito de
# saber se a pessoa quer o aviso de gatilho, em que vocabulário, e sobre quais
# ativos. Este é o único caminho que SEMPRE chega ao servidor nos dois stores.
@app.post("/api/push/register-token")
async def push_register(body: dict = Body(default={}), user: dict = Depends(require_user)):
    uid = user["id"]
    b = body or {}
    antes = len(push.tokens_for(_conn, uid))
    toks = push.register_token(_conn, uid, b.get("token") or "")
    if any(k in b for k in ("prefs", "modo", "universo")):
        prefs = dict(b.get("prefs") or {})
        if b.get("modo"):
            prefs["modo"] = b["modo"]
        if isinstance(b.get("universo"), list):
            prefs["universo"] = b["universo"]
        push.set_prefs(_conn, uid, prefs)
    # FASE 3 (observabilidade do push): a ativação também entra no Diário —
    # antes, uma falha no registro (ou sucesso silencioso) não deixava rastro.
    # 2026-08-05: só quando um aparelho NOVO entra. A mesma rota passou a ser o
    # canal de sincronismo das preferências (`syncPushPrefs` chama com token
    # vazio a cada troca de watchlist) — logar sempre encheria o Diário do
    # usuário de "aparelho registrado (0 token(s))", que é falso.
    configurado = push.is_configured()
    if len(toks) > antes:
        store.push_agent_log(_conn, [{
            "time": now_str(), "kind": "info" if configurado else "warn",
            "text": f"Push: aparelho registrado ({len(toks)} token(s) no total). APNs no servidor: "
                    + ("configurado ✓" if configurado else "AINDA NÃO configurado — rode scripts/configurar-apns.sh"),
        }], user_id=uid)
    return {"ok": True, "tokens": len(toks), "apnsConfigured": configurado}


# Fase 51 (ENG-06/ENG-09) — "Seu dia na bolsa": card do fechamento, registro de
# vistos e convite do push. Todas exigem login; o uid vem do token, nunca do
# corpo (T-51-19). Nenhuma chama LLM nem brapi.
@app.get("/api/dia-na-bolsa")
async def dia_na_bolsa_get(modo: str = "estudo", user: dict = Depends(require_user)):
    from . import dia_na_bolsa
    m = "operador" if modo == "operador" else "estudo"  # modo inválido = estudo
    return dia_na_bolsa.payload_para(_conn, user["id"], m)


@app.post("/api/dia-na-bolsa/vistos")
async def dia_na_bolsa_vistos(body: dict = Body(default={}), user: dict = Depends(require_user)):
    from . import dia_na_bolsa
    b = body or {}
    tickers = b.get("tickers")
    if not isinstance(tickers, list):
        raise HTTPException(400, "Informe a lista de ativos.")
    if len(tickers) > dia_na_bolsa.TICKERS_MAX:
        raise HTTPException(400, "Lista de ativos grande demais.")
    # Preço do corpo é ignorado: registrar_vistos nem o recebe (T-50-13).
    try:
        return dia_na_bolsa.registrar_vistos(_conn, user["id"], tickers, b.get("origem"))
    except ValueError:
        raise HTTPException(400, "Origem ou lista de ativos inválida.")


# Único caminho do consentimento do push de fechamento (D-13): register-token
# NÃO grava `fechamento` (set_prefs descarta a chave; guardião em
# test_dia_na_bolsa_rotas.py).
@app.post("/api/dia-na-bolsa/convite")
async def dia_na_bolsa_convite(body: dict = Body(default={}), user: dict = Depends(require_user)):
    aceite = (body or {}).get("aceite")
    if not isinstance(aceite, bool):
        raise HTTPException(400, "Informe se aceita receber o aviso de fechamento.")
    uid = user["id"]
    push.decidir_fechamento(_conn, uid, aceite)
    return {"fechamento": push.estado_fechamento(_conn, uid)}


# BLOCO D3/D4/E2 — Operador IA: visibilidade e demonstração.
@app.get("/api/agent/status")
async def agent_status(scope: Optional[str] = Depends(current_scope)):
    st = agent_mod.status_snapshot(_conn)
    ag = store.get(_conn, "agent", user_id=scope) or {}
    st["meuServerEnabled"] = bool(ag.get("serverEnabled"))
    # Quick 261014-upj: o aviso de rebaixamento da tela do Operador lê a
    # VERDADE do servidor daqui (o `doc.agent` do iPhone não vê a migração
    # feita em store.set_config). `meuRebaixamento` só existe enquanto algo
    # desligado na saída do Operador segue sem nova escolha do usuário.
    st["meuModo"] = "executar" if ag.get("mode") == "executar" else "sinalizar"
    st["minhaEntradaAuto"] = bool(ag.get("entradaAuto"))
    reb = ag.get("rebaixadoOperador")
    st["meuRebaixamento"] = ({"em": reb.get("em"), "execucao": bool(reb.get("execucao")),
                              "entradaAuto": bool(reb.get("entradaAuto"))}
                             if isinstance(reb, dict) and (reb.get("execucao") or reb.get("entradaAuto")) else None)
    # qa/41 (H6): EU tenho stop/alvo armado com o Operador desligado? Se True,
    # minha proteção só é avaliada com o app aberto — e isso não é bug do laço.
    st["minhaProtecaoSemOperador"] = bool(scope) and scope in agent_mod.list_protecao_sem_operador(_conn)
    st["push"] = {"configurado": push.is_configured(),
                  "topic": os.environ.get("APNS_TOPIC") or None,
                  "sandbox": os.environ.get("APNS_SANDBOX") == "1",
                  "meusAparelhos": len(push.tokens_for(_conn, scope)) if scope else 0}
    # C-35 (REPORT-01): estado do 2º kill-switch (push do gatilho) exposto AQUI
    # (não dentro de agent.status_snapshot() — o snapshot é do agente; o push
    # do gatilho é outro subsistema, misturar os dois criaria acoplamento que
    # a rota não precisa).
    st["timingWatchKillSwitch"] = timing_watch.kill_switch_on()
    return st


@app.post("/api/agent/run-now")
async def agent_run_now(user: dict = Depends(require_user)):
    """BLOCO D4 + FASE 3 (Operador): ciclo imediato em BACKGROUND.

    Antes o ciclo rodava DENTRO da request — com o Yahoo rate-limitado no
    Railway (fallback 1-a-1 + retries), estourava os 15s do cliente e o
    usuário via 'timeout'. Agora: dispara a task, responde na hora; o
    resultado aparece no Diário (/api/agent/log) e no status."""
    if agent_mod.kill_switch_on():
        raise HTTPException(409, "Kill-switch global ligado (B3_AGENT_KILL=1) — desligue para rodar.")
    uid = user["id"]
    # quick 261013-vai (D2): fora do pregão não há o que executar — responde
    # com estado completo (princípio 9) e NÃO cria task; o Diário recebe a frase.
    from . import pregao
    if not pregao.in_market_hours():
        frase = _frase_ciclo_fechado(uid)
        store.push_agent_log(_conn, [{"time": now_str(), "kind": "info", "text": frase}], user_id=uid)
        return {"ok": True, "iniciado": False, "mercadoFechado": True, "mensagem": frase}

    async def _bg():
        try:
            await _ciclo_com_push(uid, "manual")
        except Exception as e:  # noqa: BLE001 — o erro já foi para o agentLog
            print(f"[agent] run-now de {uid} falhou: {e}")

    asyncio.get_event_loop().create_task(_bg())
    store.push_agent_log(_conn, [{"time": now_str(), "kind": "info",
                                  "text": "Ciclo manual solicitado — rodando em segundo plano; o resultado entra aqui no Diário."}], user_id=uid)
    out = {"ok": True, "iniciado": True,
           "mensagem": "Ciclo iniciado em segundo plano — acompanhe no Diário do operador."}
    if motor_insumos.modo() == "on":  # Fase 53 D-10: campos aditivos (o ciclo só acordou o laço)
        if despertador.ativo():
            out["acordado"] = True
            out["cicloEmAndamento"] = True
        else:  # WR-04: sem consumidor, não dizer que está em andamento
            out["acordado"] = False
            out["mensagem"] = ("O laço do servidor não está ativo agora: seu pedido ficou na fila e "
                               "será atendido quando ele voltar. Nada foi conferido ainda.")
    return out


@app.get("/api/agent/log")
async def agent_log(n: int = 50, user: dict = Depends(require_user)):
    """FASE 3 (Operador): Diário — cauda do log persistente do agente."""
    log = db.kv_get(_conn, "agentLog", [], user_id=user["id"]) or []
    n = max(1, min(200, int(n or 50)))
    return {"log": list(reversed(log[-n:])), "total": len(log)}


@app.get("/api/push/info")
async def push_info(user: dict = Depends(require_user)):
    """Widget de informações do push: servidor configurado, ambiente, aparelhos,
    preferências e últimos envios desta conta."""
    return push.info_for(_conn, user["id"])


@app.post("/api/push/test")
async def push_test(user: dict = Depends(require_user)):
    """BLOCO E2 + FASE 3 (observabilidade): smoke test do APNs, com o MOTIVO
    exato de qualquer falha gravado no Diário — antes as 3 causas possíveis
    (não configurado / sem token / token rejeitado) caíam na mesma mensagem
    genérica e não deixavam rastro nenhum no servidor."""
    uid = user["id"]
    if not push.is_configured():
        store.push_agent_log(_conn, [{"time": now_str(), "kind": "error",
                                      "text": "Push: teste pedido, mas APNs NÃO está configurado no servidor (faltam variáveis no Railway — rode scripts/configurar-apns.sh)."}], user_id=uid)
        raise HTTPException(409, "APNs não configurado no servidor — rode scripts/configurar-apns.sh e confira as 4 variáveis no Railway.")
    r = await push.send_to_user(_conn, uid, "Boris+ — teste de push", "Push do Operador IA funcionando. ✓")
    if r["total"] == 0:
        store.push_agent_log(_conn, [{"time": now_str(), "kind": "warn",
                                      "text": "Push: teste pedido, mas NENHUM aparelho está registrado — toque em 'Ativar push das ações' no iPhone primeiro."}], user_id=uid)
        raise HTTPException(409, "Nenhum aparelho registrado — toque em 'Ativar push das ações' no iPhone e tente de novo.")
    if r["sent"] == 0:
        detalhes = "; ".join(r.get("detalhes") or [])[:280]
        store.push_agent_log(_conn, [{"time": now_str(), "kind": "error",
                                      "text": f"Push: teste pedido — {r['total']} token(s) registrado(s), TODOS rejeitados pela Apple. {detalhes} — provável mismatch de bundle id (APNS_TOPIC) ou ambiente (sandbox×produção)."}], user_id=uid)
        raise HTTPException(409, f"Todos os {r['total']} token(s) foram rejeitados pela Apple — provável mismatch de bundle id/ambiente (sandbox×produção). Veja o Diário (Observabilidade) para os detalhes.")
    store.push_agent_log(_conn, [{"time": now_str(), "kind": "buy",
                                  "text": f"Push: teste enviado com sucesso a {r['sent']}/{r['total']} aparelho(s)."}], user_id=uid)
    return {"ok": True, "enviados": r["sent"], "total": r["total"]}


# FASE 3.1 — scheduler do agente server-side (kill-switch: B3_AGENT_KILL=1).
@app.on_event("startup")
async def _start_agent_scheduler():
    # Higiene de env (2026-08-01): achamos em produção uma variável chamada
    # "B3_MANAGED_LLM_KEY " (espaço no fim) — os.environ.get do nome exato
    # nunca a lê e a feature fica DESLIGADA em silêncio. Um aviso no boot
    # transforma esse silêncio em diagnóstico de 1 linha.
    suspeitas = [k for k in os.environ
                 if k != k.strip() and k.strip().startswith(("B3_", "APNS_", "APPLE_", "BOLSAI", "MCP_"))]
    if suspeitas:
        obslog.log("env", "variáveis com espaço no NOME (nunca são lidas): "
                   + ", ".join(repr(k) for k in suspeitas), level="error")

    asyncio.get_event_loop().create_task(
        agent_mod.scheduler_loop(_conn, candle_provider.get_quotes_exclusive, notify_push=_notify_push,
                                 radar_fetch=candle_provider.get_history,  # FASE 4 (1.3)
                                 snapshot_getter=_snapshot_para_trailing,  # F2
                                 intraday_fetch=_intraday_fetch,  # ADR-001 item 7
                                 option_quotes_getter=options_provider.get_options,  # v2
                                 analytics_conn=_analytics_conn)  # qa/47
    )
    # FASE 5 (lançamento): higiene de sessões — purga as expiradas no boot e a
    # cada 24h (o resolve_session já apaga lazy a sessão consultada; isto cobre
    # tokens abandonados que nunca mais são usados).
    async def _session_gc():
        while True:
            try:
                n = auth.purge_expired_sessions(_conn)
                if n:
                    obslog.log("auth", f"purga de sessões expiradas: {n} removida(s)")
            except Exception as e:  # noqa: BLE001 — GC nunca derruba o servidor
                obslog.log("auth", "purga de sessões falhou: " + str(e), level="error")
            await asyncio.sleep(24 * 3600)
    asyncio.get_event_loop().create_task(_session_gc())
    # Cão de guarda (incidente 2026-12-22): por último, com o app já de pé. Só liga
    # no Railway; a referência fica em app.state para a tarefa não ser coletada.
    _limite_cao = cao_de_guarda.limite_s()
    if _limite_cao > 0:
        app.state.cao_de_guarda = asyncio.get_event_loop().create_task(cao_de_guarda.vigiar(_limite_cao))
        obslog.log("agent", f"cao-de-guarda: ligado, limite={_limite_cao:.0f}s")


# ---- Instalar o iOS Ad Hoc via link (fora do TestFlight) — 2026-08-01 ------
# NÃO é distribuição pública: só funciona em aparelhos cujo UDID foi
# registrado no Apple Developer portal ANTES do build (pegue o UDID plugando
# o iPhone no Mac — Xcode > Window > Devices and Simulators — nunca por um
# "coletor" web: aquele protocolo depende de um payload assinado que não dá
# ---- qa/20 (B3): política de privacidade em URL PÚBLICA ----
# O App Store Connect exige uma Privacy Policy URL; até aqui o texto existia
# só como POLITICA-PRIVACIDADE.md no repo, sem rota nenhuma. Fonte ÚNICA: o
# próprio .md (o que se versiona é o que se publica). Render mínimo de
# markdown — títulos, negrito e listas, o dialeto que o documento usa — para
# leitura confortável no navegador; nada de dependência nova.
#
# 2026-08-17: vivia na RAIZ do repo (um nível acima de server/). Achado
# investigando os dados pro OAuth consent screen do Google (que EXIGE essa
# URL): /privacidade estava 404 em produção — mesma classe de bug que
# server/web_dist e server/admin_dist existem para evitar. rootDirectory do
# Railway é /server (ver server/railway.json via publicar-web.sh/publicar-
# admin.sh); qualquer coisa fora dessa árvore não vai no deploy, mesmo
# versionada e mesmo passando nos testes locais (que rodam do checkout
# completo, não do container). O .md morou "fora" desde o dia em que a rota
# foi criada; só a IDA A PRODUÇÃO revelou.
_POLITICA_MD = Path(__file__).resolve().parent.parent / "POLITICA-PRIVACIDADE.md"


def _politica_html(md: str) -> str:
    import html as _html
    import re as _re

    def inline(t: str) -> str:
        t = _html.escape(t)
        return _re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)

    corpo, lista, para = [], [], []

    def fecha_lista():
        nonlocal lista
        if lista:
            corpo.append("<ul>" + "".join(f"<li>{x}</li>" for x in lista) + "</ul>")
            lista = []

    def fecha_para():
        nonlocal para
        if para:
            # O .md é prosa com quebra "dura" a ~76 colunas; em markdown a
            # quebra simples é espaço. Juntar ANTES do inline também deixa o
            # **negrito** que atravessa linhas ser convertido.
            corpo.append("<p>" + inline(" ".join(para)) + "</p>")
            para = []

    for raw in md.split("\n"):
        linha = raw.rstrip()
        if not linha.strip():
            fecha_para(); fecha_lista(); continue
        m = _re.match(r"^(#{1,3})\s+(.*)$", linha)
        if m:
            fecha_para(); fecha_lista()
            corpo.append(f"<h{len(m.group(1))}>{inline(m.group(2))}</h{len(m.group(1))}>")
            continue
        b = _re.match(r"^\s*-\s+(.*)$", linha)
        if b:
            fecha_para(); lista.append(inline(b.group(1))); continue
        # Continuação de item: no .md a prosa do bullet segue nas linhas
        # seguintes com indentação — pertence ao MESMO <li>, não a um <p>.
        if lista and raw.startswith("  "):
            lista[-1] += " " + inline(linha.strip()); continue
        i = _re.match(r"^\*([^*].*)\*$", linha.strip())
        if i:
            fecha_para(); fecha_lista()
            corpo.append(f"<p><em>{_html.escape(i.group(1))}</em></p>")
            continue
        fecha_lista(); para.append(linha)
    fecha_para(); fecha_lista()
    return (
        "<!doctype html><html lang=\"pt-BR\"><head><meta charset=\"utf-8\"/>"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"/>"
        "<title>Política de Privacidade — Boris+</title>"
        "<style>body{margin:0;background:#10121a;color:#eef1f8;font:16px/1.6 system-ui,-apple-system,'Segoe UI',Roboto,sans-serif}"
        "main{max-width:720px;margin:0 auto;padding:40px 22px}h1{font-size:26px}h2{font-size:19px;margin-top:28px}"
        "p,li{color:#c6cede}em{color:#9aa6b6}strong{color:#eef1f8}ul{padding-left:22px}</style></head>"
        "<body><main>" + "".join(corpo) + "</main></body></html>"
    )


@app.get("/privacidade")
@app.get("/privacy")
async def politica_privacidade():
    try:
        md = _POLITICA_MD.read_text(encoding="utf-8")
    except OSError:
        raise HTTPException(404, "Política indisponível.")
    from fastapi.responses import HTMLResponse
    return HTMLResponse(_politica_html(md))


# pra verificar sem um iPhone físico, risco alto para uma ferramenta de teste
# só usada por pouca gente). server/ios_dist é publicado por
# scripts/publicar-ipa.sh a partir do .ipa exportado no Xcode como Ad Hoc
# (nunca "App Store Connect"). Dormente até esse diretório existir — mesmo
# padrão do web_dist. Precisa ser ABERTO NO SAFARI do iPhone (itms-services
# não funciona em outro navegador nem em preview de app de mensagem).
_IOS_DIST = Path(__file__).resolve().parent.parent / "ios_dist"
if _IOS_DIST.exists():
    @app.get("/ios/manifest.plist")
    async def _ios_manifest():
        # Content-Type text/xml é a convenção da Apple p/ OTA distribution;
        # StaticFiles não reconhece a extensão .plist e serviria octet-stream.
        return FileResponse(str(_IOS_DIST / "manifest.plist"), media_type="text/xml")
    app.mount("/ios", StaticFiles(directory=str(_IOS_DIST), html=True), name="ios")

# ---- ADR-011/qa/47: portal de observabilidade em /admin/* (mesmo container,
# sem infra nova — decisão do Alex, 2026-08-14). Bundle PÚBLICO (como o do
# app consumidor abaixo) — o gate de verdade é `require_permission(...)`
# (ADR-013) nas rotas /api/obs/*, /api/admin/*, /api/analytics/*, não no
# arquivo estático. Precisa vir ANTES do mount "/" (catch-all), senão nunca
# seria alcançado. Publicado com scripts/publicar-admin.sh.
_ADMIN_DIST = Path(__file__).resolve().parent.parent / "admin_dist"
if _ADMIN_DIST.exists():
    app.mount("/admin", StaticFiles(directory=str(_ADMIN_DIST), html=True), name="admin")

# ---- Site de marketing estático em /site/* (quick 261009-mvb, mesmo container
# do Boris — decisão do Alex, 2026-10-09). Home, tour do produto, treinamento
# interativo, suporte e termos: HTML/CSS/JS puro, sem build, publicado com
# scripts/publicar-site.sh a partir de site/ para server/site_dist (tracked no
# git pelo mesmo motivo do web_dist: rootDirectory=/server). Marketing URL e
# Support URL do App Store Connect apontam para cá; a Privacy URL segue sendo
# a rota /privacidade acima (fonte única: POLITICA-PRIVACIDADE.md). Precisa
# vir ANTES do mount "/" (catch-all) e, no front, entrar no
# navigateFallbackDenylist do PWA (web/vite.config.js).
_SITE_DIST = Path(__file__).resolve().parent.parent / "site_dist"
if _SITE_DIST.exists():
    app.mount("/site", StaticFiles(directory=str(_SITE_DIST), html=True), name="site")

# ---- Servir o app web em producao (mesma origem) — F4 mínimo (2026-08-01) ---
# O serviço do Railway tem rootDirectory=/server (ver server/railway.json): o
# builder NUNCA enxerga a árvore ../web fora dessa raiz. Por isso o bundle vive
# em server/web_dist — TRACKED no git (não é `web/dist`, que segue efêmero e
# gitignored) — publicado com `scripts/publicar-web.sh`, que builda, copia e
# sincroniza o carimbo (mesmo padrão do entregar.sh, sem o passo de iOS).
# Same-origin: web/src/api.js já resolve caminho relativo fora do modo nativo,
# então nenhuma mudança de CORS foi necessária.
_DIST = Path(__file__).resolve().parent.parent / "web_dist"


# ANTES do mount catch-all, e é a ordem inteira do ponto: uma vez montado o
# `/`, todo path não reconhecido cai no StaticFiles — que aceita só GET/HEAD e
# responde **405 Method Not Allowed** a qualquer POST. O sintoma que isso
# produz é o pior possível para diagnóstico: front à frente do backend (o
# estado NORMAL entre um merge e a publicação) faz a tela dizer "method not
# allowed", que manda quem investiga procurar verbo HTTP errado no cliente em
# vez da rota que o servidor ainda não tem.
#
# Medido em produção em 2026-09-11: `POST /api/rota/que/nao/existe` → 405. Foi
# exatamente o que escondeu, por uma sessão inteira, que a aba Opções estava
# chamando rotas da Fase 24 contra um servidor no carimbo anterior a ela.
#
# Só `/api/*`: o resto do catch-all continua servindo o front (o SPA depende
# do `html=True` para as rotas de navegação). E `SERVER_BUILD_ID` vai no
# corpo porque a pergunta seguinte é sempre "qual build está no ar?".
@app.api_route("/api/{resto:path}",
               methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
               include_in_schema=False)
async def _api_inexistente(resto: str, request: Request):
    obslog.log("err", f"rota de API inexistente: {request.method} /api/{resto}",
               level="warn")
    return JSONResponse(status_code=404, content={"detail": {
        "code": "rota_inexistente",
        "message": f"Este servidor não tem a rota /api/{resto}.",
        "action": ("Confira se o app e o servidor estão no mesmo build. "
                   "Se o app for mais novo, a rota ainda não foi publicada."),
        "metodo": request.method,
        "build": SERVER_BUILD_ID,
    }})


if _DIST.exists():
    app.mount("/", StaticFiles(directory=str(_DIST), html=True), name="web")
