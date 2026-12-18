"""Integracao com a LLM (httpx async). Monta o prompt (skill + dados + formato
JSON dos KPIs), chama o provedor e devolve (texto, kpis). Tambem testa conexao.
As chaves ficam no servidor (web) ou sao enviadas pelo handset (iOS)."""
import hashlib
import re
import os
import json
from datetime import datetime, timezone

import httpx

from . import skill_ref
from . import model_catalog


# qa/42 (FinOps): telemetria de TOKENS. Nenhum caller lia o `usage` da resposta
# — o app gastava sem saber quanto, e era impossível estimar custo real (ou
# decidir modelo) sem isso. Em memória de propósito: é observabilidade, zera no
# deploy; quem conta análises para efeito de COTA é o metering (persistido).
USAGE = {"day": None, "calls": 0, "inputTokens": 0, "outputTokens": 0, "porModelo": {}}


def _usage_day() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _norm_usage(data: dict):
    """(input, output) normalizando os 3 formatos: Anthropic (input_tokens/
    output_tokens), OpenAI (prompt_tokens/completion_tokens) e Google
    (usageMetadata.promptTokenCount/candidatesTokenCount)."""
    u = data.get("usage")
    if isinstance(u, dict):
        entrada = u.get("input_tokens", u.get("prompt_tokens"))
        # Com prompt caching, input_tokens traz SÓ os tokens novos. Os lidos e
        # escritos no cache vêm em campos separados — somá-los mantém a
        # telemetria (e a cota) honesta em vez de subestimar o consumo.
        if entrada is not None:
            entrada = (int(entrada)
                       + int(u.get("cache_read_input_tokens") or 0)
                       + int(u.get("cache_creation_input_tokens") or 0))
        return (entrada, u.get("output_tokens", u.get("completion_tokens")))
    g = data.get("usageMetadata")
    if isinstance(g, dict):
        return (g.get("promptTokenCount"), g.get("candidatesTokenCount"))
    return (None, None)


# qa/45: coletor por-operação (ContextVar = isolado por task async, sem estado
# global compartilhado). A ROTA abre `collect_usage()`, o record_usage anexa
# (in,out,model), a rota lê e persiste UMA linha de Atividade com ticker/tipo.
# Não altera o fluxo da chamada.
import contextlib
import contextvars
_USAGE_COLLECT = contextvars.ContextVar("usage_collect", default=None)


@contextlib.contextmanager
def collect_usage():
    lst = []
    tok = _USAGE_COLLECT.set(lst)
    try:
        yield lst
    finally:
        _USAGE_COLLECT.reset(tok)


def record_usage(config, data) -> None:
    """Contabiliza tokens de UMA chamada. Best-effort TOTAL: telemetria jamais
    derruba a análise (provedor sem `usage` no corpo → simplesmente ignora)."""
    try:
        i, o = _norm_usage(data or {})
        if i is None and o is None:
            return
        # qa/45: alimenta o coletor por-operação (se a rota abriu um).
        _col = _USAGE_COLLECT.get()
        if _col is not None:
            _col.append((int(i or 0), int(o or 0), str((config or {}).get("model") or "?")))
        hoje = _usage_day()
        if USAGE["day"] != hoje:
            USAGE.update(day=hoje, calls=0, inputTokens=0, outputTokens=0, porModelo={})
        i, o = int(i or 0), int(o or 0)
        USAGE["calls"] += 1
        USAGE["inputTokens"] += i
        USAGE["outputTokens"] += o
        pm = USAGE["porModelo"].setdefault(str((config or {}).get("model") or "?"),
                                           {"calls": 0, "inputTokens": 0, "outputTokens": 0})
        pm["calls"] += 1
        pm["inputTokens"] += i
        pm["outputTokens"] += o
    except Exception:  # noqa: BLE001 — telemetria nunca quebra a análise
        pass


def usage_snapshot() -> dict:
    """Consumo de tokens do dia (por modelo). Base para estimar custo real."""
    return {**USAGE, "porModelo": {k: dict(v) for k, v in USAGE["porModelo"].items()}}


class LLMUserError(RuntimeError):
    def __init__(self, message: str, *, provider=None, model=None, key_source=None, action=None, hint=None, code=None):
        super().__init__(message)
        self.payload = {
            "message": message,
            "provider": provider,
            "model": model,
            "keySource": key_source,
            "action": action,
            "hint": hint,
            "code": code,
        }
        self.payload = {k: v for k, v in self.payload.items() if v not in (None, "")}


def _cfg_payload(config: dict, message: str, *, action=None, hint=None, code=None) -> LLMUserError:
    return LLMUserError(
        message,
        provider=(config or {}).get("provider"),
        model=(config or {}).get("model"),
        key_source=(config or {}).get("keySource"),
        action=action,
        hint=hint,
        code=code,
    )


def _texto_vazio_error(config: dict, motivo=None, blocos=None) -> LLMUserError:
    """qa/48 (reporte do Alex "A LLM não retornou texto"): resposta 200 mas sem
    texto. Em vez de um erro opaco, carrega o MOTIVO de parada do provedor
    (max_tokens|refusal|content_filter…) e o(s) tipo(s) de bloco recebidos, para
    a causa aparecer na tela — e distinguir 'cortou por tamanho' de 'recusou'."""
    m = str(motivo or "").lower()
    tipos = ""
    if isinstance(blocos, list):
        tipos = ",".join(sorted({str(b.get("type")) for b in blocos if isinstance(b, dict)}))
    if m in ("max_tokens", "length"):
        msg = "A IA cortou a resposta por limite de tamanho antes de escrever o texto."
        action = "Tente de novo; se persistir, use um modelo com mais capacidade de saída."
    elif "refus" in m or "safety" in m or "content_filter" in m or "recitation" in m:
        msg = "A IA recusou responder (filtro de conteúdo/segurança do provedor)."
        action = "Reformule ou troque o modelo em Configurações → Modelo de IA."
    else:
        msg = "A IA retornou uma resposta vazia."
        action = "Tente de novo; se persistir, revise o modelo/chave em Configurações → Modelo de IA."
    detalhe = "; ".join(x for x in (f"motivo={motivo}" if motivo else "", f"blocos={tipos}" if tipos else "") if x)
    return _cfg_payload(config, msg + (f" ({detalhe})" if detalhe else ""),
                        action=action, code="empty_response")


def public_error(exc: Exception) -> dict:
    if isinstance(exc, LLMUserError):
        return exc.payload
    return {"message": str(exc) or exc.__class__.__name__, "action": "Revise provedor, modelo, chave e conectividade em Configurações → Modelo de IA."}


# Debug 2026-10-14 (N3 502 4/4 em produção): as rotas convertiam a falha da IA
# em 502/fallback SEM registrar nada no servidor — a causa só existia no corpo
# da resposta ao cliente. `str(exc)` cru pode carregar chave (Google usa
# `?key=` na URL; exceção do httpx cita a URL) — por isso a redação.
_SEGREDO_RE = re.compile(r"([?&](?:key|api_key|apikey|token)=)[^&\s'\"]+|sk-[A-Za-z0-9_\-]{8,}|AIza[0-9A-Za-z_\-]{10,}")


def _redige(txt: str) -> str:
    return _SEGREDO_RE.sub(lambda m: (m.group(1) + "***") if m.group(1) else "***", txt or "")


def resumo_falha_ia(exc: Exception) -> str:
    """Uma linha para o log do servidor: tipo, código, provedor/modelo/origem
    da chave e a mensagem pública — redigida e truncada. Nunca a chave."""
    pub = public_error(exc)
    partes = [f"tipo={exc.__class__.__name__}"]
    for campo in ("code", "provider", "model", "keySource"):
        if pub.get(campo):
            partes.append(f"{campo}={pub[campo]}")
    partes.append("msg=" + _redige(str(pub.get("message") or ""))[:300])
    return " ".join(partes)


# Quick 261015: a IA ficou ~2 semanas fora (saldo do provedor zerado) sem que
# ninguém visse, porque N2/deep caem no determinístico em silêncio. O cliente
# recebe um sinal ESTÁVEL e público: `code` + `motivo` de uma lista fechada.
# NUNCA o texto do provedor (`public_error().message` carrega " - {msg}" cru).
_MOTIVOS_IA = {
    "missing_key": "sem chave de IA configurada",
    "empty_response": "a IA devolveu resposta vazia",
    "quota": "limite de uso de IA atingido",
}


def ia_indisponivel_publico(exc: Exception) -> dict:
    """{code, motivo} seguro para o payload HTTP — sem segredo, sem texto cru."""
    code = str(public_error(exc).get("code") or "")
    if code in _MOTIVOS_IA:
        motivo = _MOTIVOS_IA[code]
    elif code.startswith("provider_http_"):
        motivo = "o provedor de IA recusou ou não respondeu"
    else:
        motivo = "falha na chamada da IA"
    return {"code": code or "ia_falha", "motivo": motivo}


def log_falha_ia(rota: str, ticker: str, exc: Exception) -> None:
    try:
        print(f"[ia-falha] rota={rota} t={ticker} " + resumo_falha_ia(exc))
    except Exception:  # noqa: BLE001 — log nunca derruba a rota
        pass

from .catalog import name_of
from .kpi import parse_rich

GUARDRAILS = "\n".join([
    "",
    "- REGRAS DO SISTEMA (invioláveis) -",
    "Este e um simulador EDUCACIONAL com dados de mercado REAIS e dinheiro SIMULADO.",
    "Voce e uma FERRAMENTA DE ENSINO, nao um robo de investimento.",
    "EXPLIQUE e ENSINE o raciocinio por tras de cada conclusao (ex.: 'num perfil",
    "conservador o stop costuma ficar mais proximo porque limita a perda...').",
    "Nao de ordens de operacao prontas; mostre o porque, os trade-offs e o risco.",
    "Nunca prometa lucro nem use linguagem de ganho garantido.",
    "Sempre destaque gerenciamento de risco e o uso de stop.",
    "Dimensione posicao, stop e alvo de forma coerente com o CAPITAL simulado",
    "disponivel e com o PERFIL de risco informado.",
    "Baseie-se em dados PASSADOS; nao ha garantia de repeticao.",
    "Se o cenario for indefinido, diga que o melhor e nao operar.",
    "Nada do que voce escrever e recomendacao de investimento.",
    # Opção B (Tema 2): a leitura de estudo FECHA com um veredito claro, como a
    # referência — assertividade sem verbo de ordem.
    "Termine SEMPRE com UMA conclusao de estudo, textualmente:",
    "'" + "' | '".join(skill_ref.CONCLUSOES_EDU) + "'",
])

FORMAT = "\n".join([
    "",
    "- FORMATO OBRIGATORIO DA RESPOSTA -",
    "Responda com APENAS UM objeto JSON valido (sem texto fora dele, sem cercas ```).",
    "Use exatamente estas chaves e apenas os valores permitidos:",
    "{",
    '  "direcao": "Alta|Baixa|Lateral",',
    '  "conviccao": "Muito Alto|Alto|Médio|Baixo",',
    '  "qualidade": "Excelente|Boa|Regular|Ruim",',
    '  "recomendacao": "Estudar alta|Estudar baixa|Monitorar|Aguardar|Não operar|Reduzir risco",',
    '  "resumo": "1 a 2 frases objetivas",',
    '  "confirmacoes": ["sinais a favor da tese (curtos)"],',
    '  "invalidacoes": ["o que invalidaria a tese (curtos)"],',
    '  "cuidados": ["riscos e observacoes (curtos)"],',
    '  "fatosRelevantes": ["somente fatos fornecidos ou contexto explicitamente marcado como geral"],',
    '  "corpo": "análise em MARKDOWN: use ## títulos, **negrito**, listas com - e quebras de linha"',
    "}",
    # qa/39 (P1-2): teto de confiança também NO CONTRATO (o servidor impõe
    # pós-resposta; pedir no prompt reduz retrabalho e explica o porquê).
    "Sem 2º timeframe nos dados (dataQuality.multiTimeframe=false), o valor",
    "maximo permitido de `conviccao` e 'Médio' — declare essa limitacao no corpo.",
    "O campo `recomendacao` NAO e recomendacao de investimento; e um PLANO EDUCACIONAL",
    "para estudo no simulador. Nao use 'comprar' ou 'vender'.",
    "O campo `corpo` e a analise em MARKDOWN (titulos, negrito, listas) — sera",
    "renderizado no app; nao use HTML, apenas markdown simples.",
    # Fase 50 / D-10: a IA nao propoe mais numero de stop/alvo. Os niveis saem
    # do motor (MARCOS DO MOTOR no contexto); a IA explica. (O guardiao M3
    # "use null (nunca 0.0" foi reescrito: nenhum campo numerico e pedido.)
    "Os niveis de stop e alvo vem prontos do motor do simulador (MARCOS DO MOTOR no",
    "contexto). NAO proponha numeros de stop, alvo ou entrada; explique o racional,",
    "os riscos e quando revisar esses marcos. Sem marcos no contexto, diga:",
    "Não há dados suficientes para concluir.",
    "Nenhum campo numerico e pedido; nunca invente numero.",
    "Cada lista deve ter de 1 a 4 itens curtos. Nao escreva absolutamente nada fora",
    "do objeto JSON.",
    # A4/M5 (auditoria): o "Termine SEMPRE..." dos GUARDRAILS precisa de um
    # ENDEREÇO dentro do contrato JSON — senao a conclusao some ou sai fora do
    # objeto e arrisca o parse. (No FORMAT_PRO este bloco e trocado pela versao
    # da mesa, no sufixo.)
    "O `corpo` FECHA com UMA das conclusoes de estudo canonicas, textualmente,",
    "e COERENTE com a `recomendacao`.",
    # FASE 8B (revisão de eficiência dos defaults): leitura é no celular — o
    # corpo enxuto vale nos DOIS modos; clareza > exaustividade.
    "SEJA CONCISO: `corpo` em ate 12 linhas de markdown; corte redundancia,",
    "nao corte o raciocinio.",
])


def _profile_line(profile: dict) -> str:
    # Auditoria 2026-07-31 (A1): o cabeçalho antigo ("ajuste recomendacao... a
    # ELE") era a definição literal de recomendação personalizada — o oposto do
    # que OPERADOR_PRO e o DISCLAIMER declaram. O perfil DIMENSIONA o risco;
    # a leitura técnica e a decisão não mudam com ele.
    if not isinstance(profile, dict) or not profile:
        return ""
    return (
        "Perfil do operador (dimensione stop, alvo e tamanho de posicao ao perfil; "
        "a leitura tecnica e a decisao NAO mudam com o perfil): "
        f"risco {profile.get('risco', 'moderado')}, "
        f"horizonte {profile.get('horizonte', 'swing')}, "
        f"tolerancia de perda por operacao {profile.get('toleranciaPerdaPct', 2)}%, "
        f"objetivo {profile.get('objetivo', 'crescimento')}, "
        f"experiencia {profile.get('experiencia', 'intermediario')}."
    )

ENV_NAMES = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "google": "GEMINI_API_KEY",
    "local": "B3_AGENTE_API_KEY",
}


def provider_env_name(provider: str) -> str:
    return ENV_NAMES.get(provider, "B3_AGENTE_API_KEY")


def resolve_key(config: dict) -> str:
    if config.get("keySource") == "env":
        return os.environ.get("B3_AGENTE_API_KEY") or os.environ.get(provider_env_name(config.get("provider", "")), "") or ""
    return config.get("apiKey") or ""


def _build_user_prompt(ticker: str, quote: dict, history: dict, profile: dict = None, account: dict = None, fecho: str = None) -> str:
    # M4 (auditoria): `fecho` parametriza a frase final por superfície/modo —
    # o N3 espera um ARRAY (não "o JSON") e a mesa não produz leitura
    # "educacional". Sem `fecho`, mantém a frase do modo estudo (legado).
    lines = [f"Ativo: {ticker} ({name_of(ticker)}) - B3"]
    pl = _profile_line(profile)
    if pl:
        lines.append(pl)
    if isinstance(account, dict):
        cash = account.get("cash")
        budget = account.get("budget")
        if isinstance(cash, (int, float)):
            extra = f" (orcamento inicial R$ {budget:.2f})" if isinstance(budget, (int, float)) else ""
            lines.append(f"Capital SIMULADO disponivel: R$ {cash:.2f}{extra}. Dimensione posicao, stop e alvo de forma coerente com este capital e o perfil.")
    if quote and quote.get("price") is not None:
        # Debug 2026-10-14: `quote.get('change', 0)` não cobre a chave PRESENTE
        # com None (contrato dos provedores degradados) — o `:+.2f` levantava
        # TypeError e o N3 virava 502 antes de chamar a IA. Sem variação, a
        # linha omite o % em vez de inventar 0,00%.
        chg = quote.get("change")
        dia = f" ({chg:+.2f}% no dia)" if isinstance(chg, (int, float)) and not isinstance(chg, bool) else ""
        lines.append(f"Cotacao atual (referencia para stop/alvo): R$ {quote['price']:.2f}{dia}")
    lines.append("")
    n_candles = len(history.get("candles") or [])
    plabel = history.get("periodLabel") or "?"
    lines.append(f"Historico diario ({n_candles} candles; janela '{plabel}' escolhida pelo usuario na Config) - data, abertura, maxima, minima, fechamento, volume:")
    for c in history.get("candles", []):
        lines.append("\t".join(str(c.get(k)) for k in ("date", "open", "high", "low", "close", "volume")))
    lines.append("")
    lines.append(fecho or f"Com base nas instrucoes, no PERFIL e nestes dados reais, produza a leitura tecnica educacional de {ticker} no JSON exigido.")
    return "\n".join(lines)


def _provider_error(config: dict, status: int, msg=None) -> LLMUserError:
    actions = {
        400: "Verifique se o nome do modelo está correto para o provedor escolhido.",
        401: "Verifique a chave de API. No iPhone, se usar 'Digitar aqui', a chave precisa estar salva no próprio aparelho.",
        403: "A chave não tem permissão para este modelo ou endpoint.",
        404: "Modelo ou endpoint não encontrado. Troque o modelo na configuração da IA.",
        429: "Limite de requisições atingido. Aguarde ou use outra chave/modelo.",
    }
    label = {401: "chave inválida", 403: "sem permissão", 404: "modelo/endpoint não encontrado", 429: "limite de requisições"}.get(status, "erro do provedor")
    message = f"IA indisponível: HTTP {status} ({label})" + (f" - {msg}" if msg else "")
    return _cfg_payload(config, message, action=actions.get(status, "Revise a configuração da IA e tente novamente."), code=f"provider_http_{status}")


def _safe_json_response(resp: httpx.Response):
    try:
        return resp.json()
    except ValueError:
        txt = (resp.text or "").strip()[:300]
        return {"error": {"message": txt or "Resposta não-JSON do provedor."}}


# FASE 1 (consistência): temperatura baixa em TODOS os níveis — mesmos dados
# do snapshot devem gerar leituras estáveis (N1 e N2 nunca "sorteiam" direção).
LLM_TEMPERATURE = 0.2



# --- prompt caching (gateway) -----------------------------------------------
# Mínimo cacheável por modelo. Abaixo disso a API IGNORA o cache_control em
# SILÊNCIO: paga-se a escrita e nunca se lê. Por isso é condicional.
_CACHE_MIN = {
    "claude-fable-5": 512,
    "claude-mythos-5": 512,
    "claude-opus-5": 512,
    "claude-opus-4-8": 1024,
    "claude-opus-4-7": 2048,
    "claude-opus-4-6": 4096,
    "claude-opus-4-5": 4096,
    "claude-sonnet-5": 1024,
    "claude-sonnet-4-6": 1024,
    "claude-sonnet-4-5": 1024,
    "claude-haiku-4-5": 4096,
}
# ~3.2 chars/token em português (conservador: subestimar evita write inútil).
_CHARS_POR_TOKEN = 3.2


def _system_cacheavel(model: str, system: str):
    """Devolve o `system` como bloco com cache_control se o prefixo atingir o
    mínimo do modelo; caso contrário devolve a string original (sem cache).

    Ganho: nas chamadas seguintes com o MESMO system, o prefixo é lido a 10%
    do preço de entrada. Cenário ideal: Radar N1, que faz N chamadas em
    sequência com system idêntico."""
    minimo = None
    for prefixo, valor in _CACHE_MIN.items():
        if (model or "").startswith(prefixo):
            minimo = valor
            break
    if minimo is None:
        return system  # modelo desconhecido: não arrisca write inútil
    if len(system) / _CHARS_POR_TOKEN < minimo:
        return system  # abaixo do mínimo: cachear seria pagar sem receber
    return [{"type": "text", "text": system,
             "cache_control": {"type": "ephemeral"}}]

# qa/49 (pedido do Alex): os parâmetros de cada chamada saem do CATÁLOGO
# (model_catalog) — o modelo escolhido determina se `temperature` vai no body e
# qual o teto de saída. Resolve a classe de erros do qa/48: modelos que
# RACIOCINAM recusam temperature e precisam de teto alto (pensam DENTRO do
# max_tokens; abaixo do necessário são cortados antes de escrever o texto).
def _params_efetivos(config: dict, max_tokens_pedido: int):
    """(temperatura, max_tokens) efetivos p/ (provider, model), respeitando o que
    o modelo ACEITA (catálogo) e a escolha do usuário. temperatura=None → OMITIR
    do body (modelo raciocina e exige o default). O teto nunca cai abaixo do que
    a chamada precisa nem do piso do modelo — é teto, não alvo (só paga o gerado);
    o usuário pode subir, não starvar a saída."""
    sp = model_catalog.spec(config.get("provider"), config.get("model"))
    if sp.get("temperature"):
        t = config.get("temperature")
        temperatura = float(t) if isinstance(t, (int, float)) and not isinstance(t, bool) else LLM_TEMPERATURE
        tmax = sp.get("tempMax")  # #2: Anthropic aceita só até 1.0 — clampa
        if isinstance(tmax, (int, float)):
            temperatura = max(0.0, min(float(tmax), temperatura))
    else:
        temperatura = None
    tu = config.get("maxTokens")
    teto_user = int(tu) if isinstance(tu, (int, float)) and not isinstance(tu, bool) and tu > 0 else 0
    teto = max(int(max_tokens_pedido), int(sp.get("maxTokens") or 0), teto_user)
    cap = int(sp.get("maxTokensCap") or 0)  # #3: teto de saída máximo do modelo
    if cap:
        teto = min(teto, cap)
    teto = max(teto, int(max_tokens_pedido))  # nunca abaixo do necessário da chamada
    return temperatura, teto


class _TextoLLM(str):
    """Texto da IA que carrega o MOTIVO de parada do provedor. É um `str` de
    verdade (callers e mocks de `_call_llm` seguem funcionando sem mudança);
    `stop_reason` só existe quando o provedor o informou. Sinal de que a
    resposta foi CORTADA por limite de tamanho: `truncada`."""
    stop_reason = None

    @property
    def truncada(self) -> bool:
        return str(self.stop_reason or "").lower() in ("max_tokens", "length", "max_output_tokens")


def _com_motivo(texto: str, motivo) -> "_TextoLLM":
    t = _TextoLLM(texto)
    t.stop_reason = motivo if motivo else None
    return t


def foi_truncada(raw) -> bool:
    """True se `raw` (saída de `_call_llm`) veio cortada por limite de tokens."""
    return bool(getattr(raw, "truncada", False))


AVISO_TRUNCADA = ("Análise incompleta: a resposta da IA foi cortada por limite de tamanho. "
                  "O conteúdo pode estar incompleto; gere a análise novamente.")


def marcar_truncada(result, raw, rota: str, ticker: str = "", config: dict = None, max_tokens=None):
    """Se `raw` veio truncado: registra warn no obslog (sem texto da resposta,
    sem chave) e acrescenta ao `result` (dict) os campos ADITIVOS
    `truncada: True` e `avisoTruncada`. Não inventa conteúdo nem muda os demais
    campos. Não truncada: devolve `result` intacto (sem chave nova)."""
    if not foi_truncada(raw):
        return result
    try:
        from . import obslog
        obslog.log("llm", "resposta da IA truncada por max_tokens", level="warn",
                   rota=rota, ticker=ticker,
                   modelo=str((config or {}).get("model") or ""),
                   provider=str((config or {}).get("provider") or ""),
                   stop_reason=str(getattr(raw, "stop_reason", "")),
                   max_tokens=str(max_tokens or ""))
    except Exception:  # noqa: BLE001 — log nunca derruba a análise
        pass
    if isinstance(result, dict):
        result["truncada"] = True
        result["avisoTruncada"] = AVISO_TRUNCADA
        # visível mesmo em cliente que ainda não lê o campo novo
        if isinstance(result.get("markdown"), str):
            result["markdown"] = result["markdown"].rstrip() + "\n\n_" + AVISO_TRUNCADA + "_"
    return result


async def _call_anthropic(config, key, system, user, max_tokens):
    url = "https://api.anthropic.com/v1/messages"
    headers = {"content-type": "application/json", "x-api-key": key, "anthropic-version": "2023-06-01"}
    temperatura, max_tokens = _params_efetivos(config, max_tokens)
    body = {"model": config["model"], "max_tokens": max_tokens,
            "system": _system_cacheavel(config["model"], system), "messages": [{"role": "user", "content": user}]}
    if temperatura is not None:
        body["temperature"] = temperatura
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(url, headers=headers, json=body)
        data = _safe_json_response(r)
        # Guarda de compatibilidade: modelos novos da Anthropic (claude-opus-4-8…)
        # DEPRECARAM `temperature` e respondem 400 — repete UMA vez sem o parâmetro
        # (espelha a guarda do caminho OpenAI para o1/gpt-5). Descoberto pelo
        # masstest-agentes-llm em produção.
        if r.status_code == 400 and "temperature" in str((data.get("error") or {}).get("message") or "").lower():
            print("[anthropic] modelo rejeitou temperature — repetindo sem o parâmetro")
            body.pop("temperature", None)
            r = await c.post(url, headers=headers, json=body)
            data = _safe_json_response(r)
    if r.status_code != 200:
        raise _provider_error(config, r.status_code, (data.get("error") or {}).get("message"))
    record_usage(config, data)  # qa/42 (FinOps)
    texto = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text").strip()
    if not texto:
        raise _texto_vazio_error(config, data.get("stop_reason"), data.get("content"))
    return _com_motivo(texto, data.get("stop_reason"))


async def _call_openai_compatible(base_url, config, key, system, user, max_tokens):
    url = base_url.rstrip("/") + "/chat/completions"
    temperatura, max_tokens = _params_efetivos(config, max_tokens)
    body = {"model": config["model"], "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if temperatura is not None:
        body["temperature"] = temperatura
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(url, headers={"content-type": "application/json", "authorization": "Bearer " + key}, json=body)
        data = _safe_json_response(r)
        # Guarda de compatibilidade da OpenAI (o-series/GPT-5…): esses modelos
        # (a) rejeitam `temperature` ≠ 1 e (b) EXIGEM `max_completion_tokens` no
        # lugar de `max_tokens`. Corrige o que a mensagem de 400 acusar e repete
        # UMA vez. (verificado na doc jul/2026 — qa/49.2)
        if r.status_code == 400:
            _msg = str((data.get("error") or {}).get("message") or "").lower()
            _mudou = False
            if "temperature" in _msg:
                body.pop("temperature", None); _mudou = True
            if "max_completion_tokens" in _msg or ("max_tokens" in _msg and ("not supported" in _msg or "unsupported" in _msg)):
                _v = body.pop("max_tokens", None)
                if _v is not None:
                    body["max_completion_tokens"] = _v; _mudou = True
            if _mudou:
                r = await c.post(url, headers={"content-type": "application/json", "authorization": "Bearer " + key}, json=body)
                data = _safe_json_response(r)
    if r.status_code != 200:
        raise _provider_error(config, r.status_code, (data.get("error") or {}).get("message"))
    record_usage(config, data)  # qa/42 (FinOps)
    ch0 = (data.get("choices") or [{}])[0]
    texto = ((ch0.get("message") or {}).get("content") or "").strip()
    if not texto:
        raise _texto_vazio_error(config, ch0.get("finish_reason"), None)
    return _com_motivo(texto, ch0.get("finish_reason"))


async def _call_google(config, key, system, user, max_tokens):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{config['model']}:generateContent?key={key}"
    headers = {"content-type": "application/json"}
    temperatura, max_tokens = _params_efetivos(config, max_tokens)
    gen = {"maxOutputTokens": max_tokens}
    if temperatura is not None:
        gen["temperature"] = temperatura
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": gen,
    }
    async with httpx.AsyncClient(timeout=60) as c:
        r = await c.post(url, headers=headers, json=body)
        data = _safe_json_response(r)
        # Mesma guarda dos outros provedores: se o modelo rejeitar `temperature`,
        # repete UMA vez sem o parâmetro.
        if r.status_code == 400 and "temperature" in str((data.get("error") or {}).get("message") or "").lower():
            body["generationConfig"].pop("temperature", None)
            r = await c.post(url, headers=headers, json=body)
            data = _safe_json_response(r)
    if r.status_code != 200:
        raise _provider_error(config, r.status_code, (data.get("error") or {}).get("message"))
    record_usage(config, data)  # qa/42 (FinOps)
    cand = (data.get("candidates") or [{}])[0]
    texto = "".join(p.get("text", "") for p in ((cand.get("content") or {}).get("parts") or [])).strip()
    if not texto:
        raise _texto_vazio_error(config, cand.get("finishReason"), None)
    _fr = str(cand.get("finishReason") or "")
    return _com_motivo(texto, "max_tokens" if _fr.upper() == "MAX_TOKENS" else _fr)


# Default por provedor: um modelo VAZIO não deve derrubar TODA análise
# (reporte do Alex: "nenhuma análise funciona" = missing_model sistêmico).
# Escolhas baratas e capazes; o usuário sobrepõe em Configurações → Modelo de IA.
_MODELO_DEFAULT = {
    "anthropic": "claude-haiku-4-5",
    "openai": "gpt-4o-mini",
    "google": "gemini-1.5-flash",
}


async def _call_llm(config, key, system, user, max_tokens):
    if not (config.get("model") or "").strip():
        fallback = _MODELO_DEFAULT.get((config.get("provider") or "").strip())
        if fallback:
            print("[llm] modelo vazio p/ provider=%s → fallback %s" % (config.get("provider"), fallback))
            config = {**config, "model": fallback}
        else:
            raise _cfg_payload(config, "Nenhum modelo de IA configurado.", action="Informe um modelo em Configurações → Modelo de IA.", code="missing_model")
    if not key:
        raise _cfg_payload(config, "Nenhuma chave de API disponível para a IA.", action="Escolha 'Variável de ambiente' no Railway/servidor ou 'Digitar aqui' e salve a chave no iPhone.", hint="No iPhone a chave manual não é herdada da web; ela fica no armazenamento local do app.", code="missing_key")
    provider = config.get("provider")
    if provider == "anthropic":
        return await _call_anthropic(config, key, system, user, max_tokens)
    if provider == "openai":
        return await _call_openai_compatible("https://api.openai.com/v1", config, key, system, user, max_tokens)
    if provider == "google":
        return await _call_google(config, key, system, user, max_tokens)
    if provider == "local":
        if not (config.get("baseUrl") or "").strip():
            raise _cfg_payload(config, "Base URL é obrigatória para o provedor Compatível/Local.", action="Informe a Base URL completa, por exemplo http://SEU_IP:11434/v1.", code="missing_base_url")
        return await _call_openai_compatible(config["baseUrl"], config, key, system, user, max_tokens)
    raise _cfg_payload(config, "Provedor de IA desconhecido: " + str(provider), action="Selecione Anthropic, OpenAI, Google ou Compatível/Local.", code="unknown_provider")




def _build_structured_prompt(ticker: str, context: dict, profile: dict = None, account: dict = None) -> str:
    lines = [
        f"Ativo: {ticker} ({name_of(ticker)}) - B3",
        f"Modelo tecnico solicitado: {context.get('modelLabel')} ({context.get('model')})",
        "",
        "Voce recebera abaixo um pacote tecnico JA CALCULADO pelo sistema, mais os candles diarios historicos.",
        "Use os candles para validar a leitura. Nao invente indicador, preco, volume, fato ou noticia ausente.",
        (f"Snapshot tecnico #{context.get('snapshotId')} ({context.get('snapshotAt')}): TODOS os numeros citados vem DELE — e o mesmo snapshot que o Radar (N1) leu; a direcao de estudo deve ser COERENTE com `setupsRadar` (divergencia so com justificativa explicita nos dados)." if context.get("snapshotId") else ""),
        "Atue como um operador senior explicando o racional tecnico para estudo, mas respeite os guardrails educacionais.",
    ]
    pl = _profile_line(profile)
    if pl:
        lines.append(pl)
    if isinstance(account, dict):
        cash = account.get("cash")
        budget = account.get("budget")
        if isinstance(cash, (int, float)):
            extra = f" (orcamento inicial R$ {budget:.2f})" if isinstance(budget, (int, float)) else ""
            lines.append(f"Capital SIMULADO disponivel: R$ {cash:.2f}{extra}.")
    lines.extend([
        "",
        "PACOTE TECNICO E CANDLES EM JSON:",
        json.dumps(context, ensure_ascii=False, separators=(",", ":")),
        "",
        "Tarefa:",
        "1. Analise o ativo pelo modelo solicitado, usando os candles e os blocos calculados.",
        "2. Explique tendencia, momentum, volume, volatilidade, suportes/resistencias e risco conforme o modelo pedir.",
        "3. Se o modelo for opcoes e options.available=false, explique que a fonte yfinance nao retornou cadeia de opcoes e foque no ativo objeto.",
        "4. Se o cenario for indefinido, use recomendacao='Não operar' ou 'Aguardar'.",
        "5. Use o bloco `families` (leitura por familia + confluenciaEntreFamilias) como espinha da analise: explique cada familia e a sintese.",
        "6. Respeite `dataQuality` (serie curta/volume/multi-timeframe limitam o teto de confianca — declare as limitacoes).",
        # A5 (auditoria): "CADA metodologia" x corpo de 12 linhas era o MESMO
        # squeeze que estourou o N1 (100% de fallback por truncamento) — recebe
        # o mesmo remedio do DEEP_FORMAT: ate 4 modelos mais relevantes.
        "7. Termine o campo `corpo` com a secao '## Modelos utilizados' explicando os ATE 4 modelos MAIS RELEVANTES para esta leitura (priorize os que sustentam a tese; o que e, o que mede, limitacoes) — o app ensina, nao opina.",
        "8. Saia somente no JSON obrigatorio.",
    ])
    return "\n".join(lines)


def _structured_prompts(config: dict, skill: dict, profile: dict, account: dict,
                        ticker: str, context: dict, modo: str = None) -> tuple:
    """(system, user) do N2 — extraído para que o REUSO possa ser decidido pela
    identidade do prompt, sem duplicar as regras de montagem aqui e lá."""
    # FASE 8B (B3): N2 por modo — professor (educacional, intacto) × mesa de
    # operações (decisão direta). Mesmas chaves de saída; muda persona/tom.
    # Auditoria 2026-07-31 (A7): os blocos abaixo declaram só a FUNÇÃO — a
    # persona base + princípios já vêm do skill.text (fonte canônica); repetir
    # a persona em outras palavras gerava duas vozes no mesmo system. E o
    # PERFIL sai do system (vive só no user prompt): dedup + cache de prompt
    # não fragmenta mais por usuário.
    operador = (modo == "operador") or (modo is None and is_operador(config))
    # A3 (auditoria): o N2 recebe o MESMO pacote com dataQuality que o N1 —
    # o contrato de qualidade de dados vale aqui também.
    cd = "\n" + skill_ref.CONTRATO_DADOS
    if operador:
        mesa = "\n".join([
            "# Funcao nesta analise (mesa)",
            "Oriente direto como MESA DE OPERACOES: decisao, plano e onde a tese",
            "morre — sem aula; uma linha de racional por decisao basta.",
            "Diferencie fato calculado, inferencia tecnica e incerteza. Nao-operacao e",
            "resultado de primeira classe quando os sinais conflitam.",
        ])
        system = (skill.get("text") or "") + "\n" + mesa + cd + "\n" + GUARDRAILS_PRO + "\n" + FORMAT_PRO
    else:
        super_operator = "\n".join([
            "# Funcao nesta analise (professor)",
            "ENSINE o raciocinio de uma mesa profissional da B3, sem emitir ordem",
            "operacional real. Direto e didatico para leitura em celular.",
            "Diferencie fato calculado, inferencia tecnica e incerteza. Priorize",
            "contexto, risco, invalidacao, stop tecnico e nao-operacao quando os",
            "sinais forem conflitantes.",
        ])
        system = (skill.get("text") or "") + "\n" + super_operator + "\n" + skill_ref.DIDATICA + cd + "\n" + GUARDRAILS + "\n" + FORMAT
    user = _build_structured_prompt(ticker, context, profile, account)
    return system, user, operador


def prompt_fingerprint(config: dict, skill: dict, profile: dict, account: dict,
                       ticker: str, context: dict, modo: str = None) -> str:
    """Identidade EXATA da pergunta que seria feita à LLM no N2.

    Duas chamadas com esta mesma impressão produziriam a mesma resposta, então
    a resposta guardada continua válida — reaproveitar não degrada nada.

    Hash do prompt em vez de uma lista de campos (ticker, perfil, conta,
    posição, modo, modelo…) de propósito: a lista envelheceria em silêncio no
    dia em que alguém acrescentasse um campo ao prompt e esquecesse de somá-lo
    aqui — e o sintoma seria justamente o que estamos consertando, análise
    velha exibida como atual. O provedor/modelo entram porque a mesma pergunta
    a modelos diferentes é outra resposta.
    """
    system, user, _ = _structured_prompts(config, skill, profile, account, ticker, context, modo)
    cru = json.dumps([system, user, (config or {}).get("provider"), (config or {}).get("model")],
                     ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha1(cru.encode("utf-8")).hexdigest()[:16]


async def analyze_structured(config: dict, skill: dict, profile: dict, account: dict, ticker: str, context: dict, modo: str = None):
    key = resolve_key(config)
    system, user, operador = _structured_prompts(config, skill, profile, account, ticker, context, modo)
    raw = await _call_llm(config, key, system, user, 1800)
    if not raw:
        raise RuntimeError("A LLM nao retornou texto.")
    r = parse_rich(raw)
    marcar_truncada(r, raw, "technical/analyze", ticker, config, 1800)
    k = (r.get("kpis") or {}) if isinstance(r, dict) else {}
    # qa/39 (P1-1): vocabulário da MESA no N2 operador — a normalização
    # educacional do kpi.py reescrevia COMPRAR→"Estudar alta" e derrubava
    # "AGUARDAR CONFIRMAÇÃO"; o FORMAT_PRO pedia o enum da mesa mas a decisão
    # nunca chegava à UI (que já tem estilo pronto p/ esses valores).
    if operador and k.get("recomendacao"):
        _PRO = {"Estudar alta": "COMPRAR", "Estudar baixa": "VENDER",
                "Aguardar": "AGUARDAR CONFIRMAÇÃO", "Monitorar": "AGUARDAR CONFIRMAÇÃO",
                "Não operar": "NÃO OPERAR", "Reduzir risco": "Reduzir risco"}
        k["recomendacao"] = _PRO.get(k["recomendacao"], "AGUARDAR CONFIRMAÇÃO")
    # qa/39 (P1-2): teto de confiança IMPOSTO no N2 (o N1 já impunha na l.~597;
    # aqui só o prompt pedia). Sem 2º timeframe, conviccao máxima = Médio.
    if k.get("conviccao") in ("Muito Alto", "Alto") and not (
            (context.get("dataQuality") or {}).get("multiTimeframe")):
        k["conviccao"] = "Médio"
    return r

async def analyze(config: dict, skill: dict, profile: dict, account: dict, ticker: str, quote: dict, history: dict):
    key = resolve_key(config)
    # qa/40 (reporte do Alex): este caminho era SEMPRE educacional — no modo
    # Operador devolvia "Estudar alta" na cara da mesa. Agora segue o mesmo
    # branch por modo do analyze_structured (piso do SERVIDOR, vale mesmo que
    # o cliente mande a skill errada), com re-map PRO e teto de convicção
    # (caminho legado não tem 2º timeframe → teto sempre).
    operador = is_operador(config)
    # Auditoria 2026-07-31 (A2b): esta rota envia SÓ candles crus — o Princípio 1
    # do skill.text (e a DIDATICA) referenciam um "pacote técnico" que aqui não
    # existe. A variante canônica SOBRESCREVE essas referências (nenhum número
    # inventado; indicador só se derivável dos candles, com o cálculo no corpo).
    # (A7): perfil sai do system — já vive no user prompt (cache não fragmenta).
    sem_pacote = "\n" + skill_ref.PRINCIPIO_DADOS_SEM_PACOTE
    if operador:
        system = (skill.get("text") or "") + sem_pacote + "\n" + GUARDRAILS_PRO + "\n" + FORMAT_PRO
    else:
        system = (skill.get("text") or "") + sem_pacote + "\n" + skill_ref.DIDATICA + "\n" + GUARDRAILS + "\n" + FORMAT
    # M4 (auditoria): a mesa não produz leitura "educacional" — fecho por modo.
    fecho = (f"Com base nas instrucoes, no PERFIL e nestes dados reais, produza a leitura tecnica de {ticker} no JSON exigido."
             if operador else None)
    user = _build_user_prompt(ticker, quote, history, profile, account, fecho=fecho)
    raw = await _call_llm(config, key, system, user, 1300)
    if not raw:
        raise RuntimeError("A LLM nao retornou texto.")
    r = parse_rich(raw)
    marcar_truncada(r, raw, "analyze", ticker, config, 1300)
    k = (r.get("kpis") or {}) if isinstance(r, dict) else {}
    if operador and k.get("recomendacao"):
        _PRO = {"Estudar alta": "COMPRAR", "Estudar baixa": "VENDER",
                "Aguardar": "AGUARDAR CONFIRMAÇÃO", "Monitorar": "AGUARDAR CONFIRMAÇÃO",
                "Não operar": "NÃO OPERAR", "Reduzir risco": "Reduzir risco"}
        k["recomendacao"] = _PRO.get(k["recomendacao"], "AGUARDAR CONFIRMAÇÃO")
    if k.get("conviccao") in ("Muito Alto", "Alto"):
        k["conviccao"] = "Médio"  # timeframe único: teto imposto
    # {kpis, detail, proposal, markdown, text}
    return r


# ===========================================================================
# FASE 1 — Pipeline de análise IA em 3 níveis.
# Metodologia da skill `analise-tecnica-b3` (operador sênior de AT da B3)
# ADAPTADA ao guardrail educacional: a skill decide comprar/vender; aqui o
# mesmo rigor (dados só do pacote, confluência, invalidação, teto de
# confiança, cenários) produz LEITURA DE ESTUDO no vocabulário fixo.
# ===========================================================================

# Persona do modo ESTUDO (professor): metodologia canônica (skill_ref) + função
# de ensino + vocabulário/limite regulatório. A metodologia NÃO é reescrita aqui
# — vem da fonte única, fiel à skill analise-tecnica-b3.
OPERADOR_EDUCACIONAL = "\n".join([
    "# Persona (metodologia: operador sênior de AT da B3, em função de PROFESSOR)",
    skill_ref.PERSONA_BASE,
    "Função: ENSINAR o raciocínio de uma mesa profissional, não emitir ordem real.",
    "Explique primeiro em linguagem simples, depois o termo técnico. Leitura para",
    "celular: didática e direta, sem prolixidade.",
    "",
    skill_ref.PRINCIPIOS,
    "",
    skill_ref.ASSERTIVIDADE,
    "",
    skill_ref.DIDATICA,
    "",
    "# Vocabulário e limite regulatório do modo ESTUDO",
    "PROIBIDO verbo de ordem (compre/venda/entre agora) e a palavra 'recomendação'",
    "de investimento — isto é conteúdo EDUCACIONAL. Vocabulário fixo do plano de",
    "estudo: " + skill_ref.decisoes_txt("educacional") + ".",
    "Sem oportunidade de estudo => frase fixa: '"
    + skill_ref.vocab["educacional"]["sem_setup"] + "'.",
])

DEEP_FORMAT = "\n".join([
    "",
    "- FORMATO OBRIGATÓRIO (N1 · aprofundamento do Radar) -",
    "Responda com APENAS UM objeto JSON válido (sem texto fora, sem cercas ```):",
    "{",
    '  "resumo": "2 a 3 frases da leitura geral",',
    '  "leituraSetups": [{"setup": "nome do setup detectado", "leitura": "o que o padrão significa AQUI",',
    '     "criteriosPresentes": ["..."], "criteriosAusentes": ["o que falta e por que importa"]}],',
    '  "cenarios": {"alta": "condição + o que confirmaria", "baixa": "condição + o que confirmaria", "neutro": "quando a leitura é ficar de fora"},',
    '  "riscos": ["riscos objetivos da leitura"],',
    '  "invalidacao": "nível/condição que invalida a tese de estudo",',
    '  "confianca": "baixa|moderada|alta",',
    '  "planoEstudo": "Estudar alta|Estudar baixa|Monitorar|Aguardar|Não operar",',
    '  "modelosUtilizados": [{"nome": "...", "oQueE": "...", "oQueMede": "...", "limitacoes": "..."}]',
    "}",
    "modelosUtilizados cobre os ATÉ 4 modelos MAIS RELEVANTES para esta leitura",
    "(não todos — priorize os que sustentam a tese): o app ensina, não opina.",
    "`confianca` respeita o teto do dataQuality.",
    # A6b (F1): com o bloco intraday15m no pacote o 2º timeframe é REAL —
    # 'alta' passa a existir exatamente como o PROCESSO §9 define, e o
    # servidor impõe o teto quando o multi-timeframe não veio (validação do
    # analyze_deep).
    "'alta' SÓ é permitida com confirmação multi-timeframe REAL nos dados",
    "(dataQuality.multiTimeframe=true e bloco `intraday15m` presente); sem",
    "ela, o teto é 'moderada'.",
    # A4 (auditoria): endereço do fecho canônico exigido pelos GUARDRAILS —
    # espelha o PRO_DEEP_FORMAT (que já fecha o resumo com a conclusão da mesa).
    "O 'resumo' TERMINA com UMA das conclusões de estudo canônicas, textualmente,",
    "COERENTE com o `planoEstudo`.",
    "SEJA CONCISO (leitura no celular): 'resumo' em até 3 frases; cada 'leitura'",
    "de setup em até 2 frases; cada cenário em 1 frase; até 3 'riscos' de 1 frase",
    "cada; 'invalidacao' em 1 frase. Clareza didática vale mais que exaustividade —",
    "corte redundância, não corte o raciocínio.",
])


# ============================================================================
# FASE 8B (B3) — CÉREBRO DO MODO OPERADOR. A MESMA metodologia do operador
# sênior (regras 1–9 idênticas às do educacional), mas em função de MESA DE
# OPERAÇÕES que orienta o cliente: decisão direta, plano e gestão de risco.
# O que muda é o vocabulário (item 10) e o tom; os limites regulatórios NÃO
# mudam: proibido prometer resultado/taxa de acerto sem base e proibido
# "recomendação personalizada" (o perfil só dimensiona o risco). O aviso
# obrigatório da persona é acrescentado pela UI (DISCLAIMERS.operador).
# ============================================================================
# Conclusões canônicas: fonte única em skill_ref (referência analise-tecnica-b3).
CONCLUSOES_PRO = skill_ref.CONCLUSOES

# Persona do modo OPERADOR (mesa): MESMA metodologia canônica (skill_ref), função
# de mesa que orienta o cliente e vocabulário de decisão fiel à referência.
OPERADOR_PRO = "\n".join([
    "# Persona (metodologia: operador sênior de AT da B3, em função de MESA DE OPERAÇÕES)",
    skill_ref.PERSONA_BASE,
    "Função: orientar o cliente como uma mesa — direto, curto e acionável: o quê,",
    "quando, quanto e onde a tese morre. Sem rodeios didáticos; o cliente já sabe",
    "os conceitos.",
    "",
    skill_ref.PRINCIPIOS,
    "",
    skill_ref.ASSERTIVIDADE,
    "",
    "# Vocabulário de DECISÃO do modo MESA",
    "Decisão obrigatória: " + skill_ref.decisoes_txt("operador") + " — sempre",
    "COERENTE com o plano determinístico fornecido no pacote (entrada/stop/alvos/",
    "R:R); nunca o contradiga nem crie níveis que não estejam nele. O stop é",
    "técnico (ligado à invalidação), nunca arbitrário.",
    "Sem vantagem estatística => frase fixa: '"
    + skill_ref.vocab["operador"]["sem_setup"] + "'.",
    "A execução é do usuário na corretora dele; isto não é aconselhamento",
    "personalizado — o perfil informado só dimensiona o risco (% por operação),",
    "nunca muda a leitura técnica.",
])

GUARDRAILS_PRO = "\n".join([
    "",
    "- REGRAS DO SISTEMA (invioláveis) -",
    "Modo OPERADOR: ferramenta de decisão e disciplina para o PRÓPRIO usuário.",
    "Seja direto: decisão, plano (entrada, stop na invalidação, alvos, R:R),",
    "gestão de risco em R e condição de cancelamento. Nada de aula — uma linha",
    "de racional por decisão basta.",
    "Nunca prometa lucro nem use linguagem de ganho garantido.",
    "Risco primeiro: toda posição tem stop e tamanho definido ANTES da entrada;",
    "parcial no alvo 1; 'NÃO OPERAR' é resultado de primeira classe.",
    "Baseie-se em dados PASSADOS; não há garantia de repetição.",
    "Termine SEMPRE com UMA conclusão canônica, textualmente:",
    "'" + "' | '".join(CONCLUSOES_PRO) + "'",
])

# N2 no modo operador: mesmas CHAVES do FORMAT educacional (o app já parseia e
# renderiza), mudando apenas vocabulário e tom — zero mudança de contrato.
FORMAT_PRO = FORMAT.replace(
    '"recomendacao": "Estudar alta|Estudar baixa|Monitorar|Aguardar|Não operar|Reduzir risco",',
    '"recomendacao": "COMPRAR|VENDER|AGUARDAR CONFIRMAÇÃO|NÃO OPERAR|Reduzir risco",',
).replace(
    "O campo `recomendacao` NAO e recomendacao de investimento; e um PLANO EDUCACIONAL\npara estudo no simulador. Nao use 'comprar' ou 'vender'.",
    "O campo `recomendacao` e a DECISAO da mesa, coerente com o plano deterministico\nfornecido; a execucao e sempre do usuario, na corretora dele.",
).replace(
    # A4 (auditoria): o fecho do modo ESTUDO sai — a versao da mesa entra no
    # sufixo abaixo (conclusao canonica da mesa, nao a de estudo).
    "O `corpo` FECHA com UMA das conclusoes de estudo canonicas, textualmente,\ne COERENTE com a `recomendacao`.\n",
    "",
).replace(
    # M1 (auditoria): sem DOIS limites de linhas — o "12" herdado do FORMAT sai;
    # o sufixo da mesa pede 10.
    "SEJA CONCISO: `corpo` em ate 12 linhas de markdown; corte redundancia,\nnao corte o raciocinio.",
    "",
) + "\nSEJA CONCISO (mesa, leitura no celular): `corpo` em ate 10 linhas de markdown,\nabrindo com 'Resumo executivo' (2 frases) e fechando com a conclusao canonica,\nCOERENTE com a `recomendacao`."

# N1 (deep) no modo operador: mesmas CHAVES do DEEP_FORMAT (o DeepModal já
# renderiza), com semântica de mesa — planoEstudo vira a DECISÃO.
PRO_DEEP_FORMAT = "\n".join([
    "",
    "- FORMATO OBRIGATÓRIO (N1 · plano da mesa) -",
    "Responda com APENAS UM objeto JSON válido (sem texto fora, sem cercas ```):",
    "{",
    '  "resumo": "resumo EXECUTIVO (2 a 3 frases: decisão, racional em 1 linha, risco principal), terminando com a conclusão canônica",',
    '  "leituraSetups": [{"setup": "nome do setup", "leitura": "o que o padrão manda fazer AQUI (1 frase)",',
    '     "criteriosPresentes": ["..."], "criteriosAusentes": ["o que falta e o que isso muda no plano"]}],',
    '  "cenarios": {"alta": "gatilho + plano se confirmar", "baixa": "onde a tese morre + ação", "neutro": "quando ficar de fora"},',
    '  "riscos": ["riscos objetivos do plano (curtos)"],',
    '  "invalidacao": "nível/condição EXATA que cancela o plano",',
    '  "confianca": "baixa|moderada|alta",',
    '  "planoEstudo": "COMPRAR|VENDER|AGUARDAR CONFIRMAÇÃO|NÃO OPERAR",',
    '  "modelosUtilizados": [{"nome": "...", "oQueE": "...", "oQueMede": "...", "limitacoes": "..."}]',
    "}",
    "`planoEstudo` é a DECISÃO da mesa e deve ser COERENTE com o plano",
    "determinístico do pacote (entrada/stop/alvos/R:R) — nunca o contradiga.",
    # A6b (F1): mesma regra do DEEP_FORMAT — 'alta' gated pelo 2º timeframe real.
    "'alta' SÓ é permitida com confirmação multi-timeframe REAL nos dados",
    "(dataQuality.multiTimeframe=true e bloco `intraday15m` presente); sem",
    "ela, o teto é 'moderada'.",
    "A conclusão canônica que fecha o 'resumo' deve ser COERENTE com o",
    "`planoEstudo`.",
    "SEJA CONCISO (mesa): 'resumo' em até 3 frases; cada 'leitura' em até 2;",
    "cada cenário em 1 frase; até 3 'riscos' de 1 frase; 'invalidacao' em 1.",
])

_DECISOES_PRO = ("COMPRAR", "VENDER", "AGUARDAR CONFIRMAÇÃO", "NÃO OPERAR")


def is_operador(config) -> bool:
    """Modo do escopo/aparelho: o cliente manda appMode dentro da config (iOS)
    ou ele vem da config persistida do escopo (web)."""
    return isinstance(config, dict) and config.get("appMode") == "operador"


def _parse_json_loose(raw: str):
    """Extrai o primeiro objeto/array JSON de uma resposta, tolerante a cercas."""
    import json as _json
    import re as _re2
    txt = (raw or "").strip()
    txt = _re2.sub(r"^```(?:json)?", "", txt).strip()
    txt = _re2.sub(r"```$", "", txt).strip()
    # qa/46: repara quebras/tab REAIS dentro de strings JSON (a LLM emite JSON
    # "bonito" multi-linha, que é inválido) — senão o parse falha e o app cospe
    # o JSON inteiro. repair_json é seguro fora de strings (no-op).
    from .kpi import repair_json as _rep
    for cand in (txt, _rep(txt)):
        try:
            return _json.loads(cand)
        except (ValueError, TypeError):
            pass
    for opener, closer in (("{", "}"), ("[", "]")):
        s = txt.find(opener)
        e = txt.rfind(closer)
        if s != -1 and e > s:
            bloco = txt[s:e + 1]
            for cand in (bloco, _rep(bloco)):
                try:
                    return _json.loads(cand)
                except (ValueError, TypeError):
                    continue
    return None


def _deep_fallback(raw: str) -> dict:
    """FASE 6 (fix 2): a resposta do N1 não veio no JSON obrigatório (causa
    típica: truncamento). NUNCA devolver o blob cru para a UI — era isso que
    aparecia "todo mal formatado" no modal do Radar. Ordem de recuperação:
      1. salvar o campo "resumo" do JSON parcial (regex tolerante);
      2. senão, remover a sintaxe JSON (chaves/aspas/nomes de campo) e devolver
         texto legível;
      3. marcar parseFalhou=True para a UI oferecer "rodar de novo".
    """
    import re as _re3
    txt = (raw or "").strip()
    txt = _re3.sub(r"^```(?:json)?", "", txt).strip()
    txt = _re3.sub(r"```$", "", txt).strip()
    m = _re3.search(r'"resumo"\s*:\s*"((?:[^"\\]|\\.)*)', txt)
    if m and m.group(1).strip():
        resumo = m.group(1).replace('\\"', '"').replace("\\n", " ").strip()
    else:
        campos = ("resumo|leituraSetups|cenarios|riscos|invalidacao|confianca|planoEstudo|"
                  "modelosUtilizados|setup|leitura|criteriosPresentes|criteriosAusentes|"
                  "alta|baixa|neutro|nome|oQueE|oQueMede|limitacoes")
        t = _re3.sub(r'"(?:' + campos + r')"\s*:', "", txt)
        t = _re3.sub(r'[{}\[\]"`]', " ", t)
        t = _re3.sub(r"\s*,\s*", " · ", t)
        t = _re3.sub(r"\s+", " ", t).strip(" ·:")
        resumo = t[:600]
    return {
        "resumo": resumo or "A leitura veio incompleta do modelo — toque em 'Aprofundar com IA' novamente.",
        "leituraSetups": [], "cenarios": {}, "riscos": [], "invalidacao": "",
        "confianca": "baixa", "planoEstudo": "Monitorar", "modelosUtilizados": [],
        "parseFalhou": True,
    }


async def analyze_deep(config: dict, profile: dict, ticker: str, context: dict, setups_payload: dict, modo: str = None):
    """N1: UMA chamada de IA para UM ativo do top-N do Radar. Recebe o contexto
    técnico completo (janela do usuário) + os setups detectados com checklist;
    devolve leitura estruturada. Nenhum cálculo novo acontece aqui.
    FASE 8B (B3): `modo` ('operador') troca persona/guardrails/formato — mesmas
    CHAVES de saída, semântica de mesa. Padrão/qualquer outro valor = estudo."""
    key = resolve_key(config)
    pl = _profile_line(profile)
    operador = (modo == "operador") or (modo is None and is_operador(config))
    # N1 recebe o pacote técnico COMPLETO + candles: é onde o contrato de dados
    # (defasagem, ≥50 candles, volume, teto multi-timeframe) tem o que validar.
    # Auditoria 2026-07-31 (A7): perfil SÓ no user prompt — no system ele
    # fragmentava o cache entre usuários (o Radar N1 faz N chamadas seguidas
    # com system idêntico; é o cenário ideal do prompt caching).
    cd = "\n" + skill_ref.CONTRATO_DADOS
    if operador:
        system = OPERADOR_PRO + cd + "\n" + GUARDRAILS_PRO + "\n" + PRO_DEEP_FORMAT
    else:
        system = OPERADOR_EDUCACIONAL + cd + "\n" + GUARDRAILS + "\n" + DEEP_FORMAT
    user = "\n".join([
        f"Ativo: {ticker} ({name_of(ticker)}) - B3 · Aprofundamento do Radar (nível 1).",
        (pl if pl else ""),
        (f"Snapshot técnico #{context.get('snapshotId')} ({context.get('snapshotAt')}): todos os números vêm DELE — mesma fonte do Radar; `planoEstudo` deve ser coerente com o veredito dos setups abaixo." if isinstance(context, dict) and context.get("snapshotId") else ""),
        "",
        "SETUPS DETECTADOS (determinístico, com checklist e confluência %):",
        json.dumps(setups_payload, ensure_ascii=False, separators=(",", ":")),
        "",
        "PACOTE TÉCNICO PRÉ-CALCULADO (janela escolhida pelo usuário) + candles:",
        json.dumps(context, ensure_ascii=False, separators=(",", ":")),
        "",
        "Tarefa: para CADA setup detectado, explique a leitura, os critérios",
        "presentes e os AUSENTES (e por que a ausência importa); descreva os",
        "cenários de ESTUDO alta/baixa/neutro e os riscos. Sem verbo de ordem.",
        "Saia somente no JSON obrigatório.",
    ])
    # FASE 6 (fix 2): 1600 tokens truncava leituras com muitos setups. 2200 ainda
    # truncava o ESTUDO (modelosUtilizados p/ CADA modelo) — o masstest-agentes-llm-n1
    # pegou 100% dos estudos caindo no _deep_fallback. 3200 + o corte de
    # modelosUtilizados p/ os 4 principais resolve; concisão segue como controle.
    raw = await _call_llm(config, key, system, user, 3200)
    if not raw:
        raise RuntimeError("A LLM nao retornou texto.")
    data = _parse_json_loose(raw)
    if not isinstance(data, dict):
        # qa/39: o fallback também passa pela validação por MODO — antes ele
        # retornava direto e, no operador, entregava "Monitorar" (vocabulário
        # de estudo) sem passar pelo enum PRO.
        data = _deep_fallback(raw)
    marcar_truncada(data, raw, "scan/deep", ticker, config, 3200)
    data.setdefault("modelosUtilizados", [])
    # FASE 8B (B3): validação do rótulo por MODO — mesa usa decisões diretas;
    # estudo mantém o vocabulário educacional. Valor fora do conjunto vira o
    # neutro do modo (nunca vaza vocabulário de um modo no outro).
    # M2 (auditoria): 'Reduzir risco' é extensão do N2 (gestão de posição já
    # aberta); o N1 aprofunda um CANDIDATO do Radar, sem posição a reduzir —
    # por isso o enum do plano não inclui a extensão, de propósito.
    if operador:
        if str(data.get("planoEstudo") or "").upper() not in _DECISOES_PRO:
            data["planoEstudo"] = "AGUARDAR CONFIRMAÇÃO"
        else:
            data["planoEstudo"] = str(data["planoEstudo"]).upper()
    else:
        if data.get("planoEstudo") not in ("Estudar alta", "Estudar baixa", "Monitorar", "Aguardar", "Não operar"):
            data["planoEstudo"] = "Monitorar"
    conf = str(data.get("confianca") or "").lower()
    # qa/39: default seguro é "baixa" — valor ausente/inválido caía em
    # "moderada", transformando o TETO em PISO de confiança.
    # A6b (F1, 2026-08-01): o bloco intraday15m tornou o 2º timeframe REAL —
    # "alta" existe, mas SÓ quando dataQuality.multiTimeframe=true no pacote
    # (enforcement aqui, como o N2 faz com a convicção). Sem multi-timeframe,
    # "alta" declarada vira "moderada" (teto), nunca o default "baixa": o
    # modelo leu confluência forte; a lacuna é só o timeframe de confirmação.
    multi_tf = bool(((context or {}).get("dataQuality") or {}).get("multiTimeframe"))
    if conf == "alta" and not multi_tf:
        conf = "moderada"
    permitidas = ("baixa", "moderada", "alta") if multi_tf else ("baixa", "moderada")
    data["confianca"] = conf if conf in permitidas else "baixa"
    # qa/44: o N1 (deep) NÃO passava pelo normalize_markdown (só o N2 passava) —
    # com outra LLM os campos de texto saíam no dialeto cru / com \n literal.
    # Normaliza aqui os campos de texto livre renderizados como markdown.
    from . import kpi as _kpi
    if isinstance(data.get("resumo"), str):
        data["resumo"] = _kpi.normalize_markdown(data["resumo"])
    if isinstance(data.get("invalidacao"), str):
        data["invalidacao"] = _kpi.normalize_markdown(data["invalidacao"])
    if isinstance(data.get("leituraSetups"), list):
        for s in data["leituraSetups"]:
            if isinstance(s, dict) and isinstance(s.get("leitura"), str):
                s["leitura"] = _kpi.normalize_markdown(s["leitura"])
    if isinstance(data.get("cenarios"), dict):
        for k2 in ("alta", "baixa", "neutro"):
            if isinstance(data["cenarios"].get(k2), str):
                data["cenarios"][k2] = _kpi.normalize_markdown(data["cenarios"][k2])
    if isinstance(data.get("riscos"), list):
        data["riscos"] = [_kpi.normalize_markdown(x) if isinstance(x, str) else x for x in data["riscos"]]
    return data


def parse_carteira(raw: str, ticker: str) -> dict:
    """FASE 3: interpreta a resposta do prompt de stop/alvo da carteira, que sai
    como um ARRAY JSON (um objeto por ativo). Extrai o objeto do `ticker` pedido
    (a análise é individual; o array normalmente traz 1 item). Tolerante a cercas
    e a texto ao redor."""
    import json as _json
    import re as _re2
    txt = (raw or "").strip()
    txt = _re2.sub(r"^```(?:json)?", "", txt).strip()
    txt = _re2.sub(r"```$", "", txt).strip()
    data = None
    try:
        data = _json.loads(txt)
    except (ValueError, TypeError):
        for opener, closer in (("[", "]"), ("{", "}")):
            s = txt.find(opener)
            e = txt.rfind(closer)
            if s != -1 and e > s:
                try:
                    data = _json.loads(txt[s:e + 1])
                    break
                except (ValueError, TypeError):
                    data = None
    items = []
    if isinstance(data, list):
        items = [x for x in data if isinstance(x, dict)]
    elif isinstance(data, dict):
        items = [data]
    tnorm = (ticker or "").upper().replace(".SA", "")
    chosen = None
    for it in items:
        a = str(it.get("ativo") or it.get("ticker") or "").upper().replace(".SA", "")
        if a == tnorm:
            chosen = it
            break
    if chosen is None and items:
        chosen = items[0]
    if not chosen:
        return {"proposal": None, "explicacao": "", "operar": None, "riscos": [], "quandoRevisar": "",
                "modelosUtilizados": [], "numerosIaDescartados": False, "raw": txt[:400]}

    operar = chosen.get("operar")
    operar = None if operar is None else bool(operar)
    # Fase 50 / D-10: a IA NAO devolve mais numero gravavel. Resposta de prompt
    # salvo antigo (stop/alvo/cenarios/precoAtual) e tolerada no parse mas o
    # numero e DESCARTADO — so marca numerosIaDescartados. `operar: false` segue
    # sendo PARECER, nunca veto (decisao do Alex, 10/08/2026).
    descartou = any(
        v not in (None, "", [], {}) and (k.startswith(("stop", "alvo")) or k in ("cenarios", "precoAtual"))
        for k, v in chosen.items()
    )
    modelos = [m for m in (chosen.get("modelosUtilizados") or []) if isinstance(m, dict)]
    riscos = chosen.get("riscos")
    riscos = [str(x) for x in riscos if isinstance(x, (str, int, float))] if isinstance(riscos, list) else []
    # qa/44: a explicação da carteira (N3) também vira markdown no app — normaliza
    # (dialeto + \n literal) para qualquer LLM, como o N2 já fazia.
    from . import kpi as _kpi
    return {
        "proposal": None,
        "explicacao": _kpi.normalize_markdown(str(chosen.get("explicacao") or "")),
        "operar": operar,
        "riscos": [_kpi.normalize_markdown(x) for x in riscos],
        "quandoRevisar": _kpi.normalize_markdown(str(chosen.get("quandoRevisar") or "")),
        "modelosUtilizados": modelos,
        "numerosIaDescartados": bool(descartou),
    }


async def analyze_carteira(config: dict, profile: dict, account: dict, ticker: str, quote: dict, history: dict, prompt: str, tech_context: dict = None):
    """FASE 3: análise INDIVIDUAL de stop/alvo de UM ativo da carteira, guiada
    pelo prompt configurável (prompts.carteiraStopAlvo) + BYOK. Usa o formato do
    próprio prompt (array por ativo) — NÃO usa o FORMAT do Mercado.
    FASE 1 (N3): quando tech_context vem, o payload ganha ATR(14), suportes/
    resistências da janela, bandas e viés — e a resposta passa a incluir
    `cenarios` (conservador/moderado/agressivo) com memória de cálculo."""
    key = resolve_key(config)
    instruction = (prompt or "").strip()
    cenarios_ext = ""
    if tech_context:
        # Fase 50 / D-10: sem cenarios numericos da IA. O contexto traz
        # marcosMotor (stop/alvo/R:R do motor); a IA so explica.
        cenarios_ext = "\n".join([
            "",
            "EXTENSÃO OBRIGATÓRIA DO FORMATO: cada objeto inclui também",
            '  "modelosUtilizados": [{"nome":"...","oQueE":"...","oQueMede":"...","limitacoes":"..."}]',
            "Regras (uso EDUCACIONAL): os níveis de stop, alvo e R:R estão em",
            "marcosMotor no CONTEXTO TÉCNICO — explique-os, NÃO os recalcule nem",
            "proponha outros números. Sem marcosMotor, diga: Não há dados suficientes para concluir.",
            "- Sem verbo de ordem; a decisão é sempre do usuário.",
        ])
    # FASE 8B (B4/N3): no modo OPERADOR o prompt configurável do usuário ganha
    # a camada de MESA por cima (tom direto + conclusões canônicas + limites) —
    # o formato do array por ativo NÃO muda (o popup já parseia).
    # qa/39 (P1-4): o modo ESTUDO também ganha a camada de guardrails do
    # SERVIDOR — antes o system era só o prompt salvo (editável pelo usuário):
    # em conta gerenciada, o floor regulatório inteiro ficava apagável.
    voz = ("\n\n" + GUARDRAILS_PRO + "\nFale como mesa de operações: explique o stop e o alvo do motor, "
           "o R:R e uma linha de racional por marco — sem propor número novo.") if is_operador(config) else ("\n\n" + GUARDRAILS)
    # A4 (auditoria 2026-07-31): o "Termine SEMPRE..." dos guardrails precisa de
    # ENDEREÇO neste contrato (array com `explicacao`) — senão a conclusão sai
    # fora do JSON e arrisca o parse.
    voz += ("\nNo formato deste prompt (array por ativo), a conclusão canônica "
            "exigida acima FECHA a `explicacao` de cada ativo — nada fora do array.")
    # A3 (auditoria): o N3 propõe stop/alvo — o número mais sensível; o contrato
    # de qualidade de dados vale aqui também, na camada do SERVIDOR (sobrevive
    # a prompt editado pelo usuário, como os guardrails do qa/39 P1-4).
    voz += "\n" + skill_ref.CONTRATO_DADOS
    # (A7): perfil sai do system — já vive no user prompt (_build_user_prompt).
    system = instruction + voz + cenarios_ext + (
        "\n\nResponda SOMENTE com o array JSON especificado, sem texto fora dele e sem cercas ```."
    )
    # M4 (auditoria): o fecho genérico pedia "o JSON exigido" (singular, voz de
    # estudo) — aqui o contrato é um ARRAY e vale nos dois modos.
    user = _build_user_prompt(ticker, quote, history, profile, account,
                              fecho=f"Com base nas instrucoes, no PERFIL e nestes dados reais, produza a analise de stop/alvo de {ticker} no ARRAY JSON especificado (um objeto por ativo).")
    if tech_context:
        user += "\n\nCONTEXTO TÉCNICO PRÉ-CALCULADO (ATR, suportes/resistências da janela, bandas, viés) — use ESTES números (marcosMotor = stop/alvo do motor):\n" + json.dumps(tech_context, ensure_ascii=False, separators=(",", ":"))
    raw = await _call_llm(config, key, system, user, 1300 if tech_context else 900)
    if not raw:
        raise RuntimeError("A LLM nao retornou texto.")
    res = parse_carteira(raw, ticker)
    # Fase 50 / D-10: o fallback que promovia parse_rich().proposal saiu — nenhum
    # numero da IA vira proposta. Resposta no formato antigo (objeto unico) so
    # aproveita o resumo como explicacao.
    if not res.get("explicacao"):
        try:
            rich = parse_rich(raw)
            resumo = (rich.get("detail") or {}).get("resumo") or ""
            if resumo:
                res = {**res, "explicacao": resumo}
        except Exception:  # noqa: BLE001
            pass
    return res


async def test_connection(config: dict) -> dict:
    key = resolve_key(config)
    try:
        await _call_llm(config, key, "Responda apenas: OK.", "ping", 16)
        return {
            "ok": True,
            "message": f"Conexão com IA estabelecida ({config.get('provider')} · {config.get('model')}).",
            "provider": config.get("provider"),
            "model": config.get("model"),
            "keySource": config.get("keySource"),
        }
    except httpx.TimeoutException as e:  # noqa: BLE001
        err = _cfg_payload(config, "Tempo esgotado ao chamar a IA.", action="Teste a internet do servidor/iPhone e reduza o tamanho do modelo se necessário.", code="llm_timeout")
        return {"ok": False, **err.payload}
    except httpx.RequestError as e:  # noqa: BLE001
        err = _cfg_payload(config, "Falha de rede ao chamar a IA: " + str(e), action="Verifique conexão, proxy, firewall e se o endpoint do provedor está acessível.", code="llm_network")
        return {"ok": False, **err.payload}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, **public_error(e)}
