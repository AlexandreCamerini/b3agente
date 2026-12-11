"""FASE 5 — Observabilidade: log estruturado + ring buffer consultável.

Objetivo: todos os eventos relevantes do servidor (requests, lentidão, auth,
scan, LLM, push, cache, erros) num formato ÚNICO, com dois destinos:

  1. stdout (logging) — aparece nos logs do Railway. No Railway sai como JSON
     de uma linha com `message` e `level` (debug/info/warn/error), o formato
     de log estruturado que o painel reconhece; local sai em texto. A
     mensagem mantém o padrão  [b3][cat] mensagem  nos dois formatos.
  2. ring buffer em memória (cap 1000) — consultável em GET /api/obs/logs,
     alimenta a tela Perfil → Observabilidade sem depender do painel do Railway.

Stdlib-only, thread-safe, nunca levanta: log é observabilidade, não pode
derrubar o fluxo que está observando. Testável offline (mini-runner no fim).
"""
from collections import Counter, deque
from datetime import datetime, timedelta, timezone
import json
import logging
import os
import sys
import threading
import time

_MAX = 1000
_buffer: deque = deque(maxlen=_MAX)
_lock = threading.Lock()
_counters: Counter = Counter()          # "cat:level" -> quantos (desde o boot)
_boot_at = time.time()

# DECISÃO (260909-oyu): mesmo defeito de store.py — container Railway em UTC
# fazia o `ts` sair 3h à frente. BRT local ao módulo (não importa `store`:
# store importa `db`, e o log é a camada mais baixa, nunca deve poder
# derrubar quem observa).
BRT = timezone(timedelta(hours=-3))

# A-01 (backlog 2026-12-10): o StreamHandler() sem argumento escrevia em
# STDERR, e o Railway marca toda linha de stderr como `error` — o painel
# mostrava 100% dos logs como erro e o filtro/alerta por severidade era
# inútil. O uvicorn tem o mesmo defeito: o logger `uvicorn.error` (que, apesar
# do nome, emite o INFO de startup) vai para stderr pela config padrão.
# Agora tudo sai em STDOUT e, no Railway, como JSON de uma linha com `level`
# (doc: docs.railway.com/observability/logs#structured-logs). O nível vem do
# registro, não do stream.
_RAILWAY_LEVEL = {
    logging.DEBUG: "debug",
    logging.INFO: "info",
    logging.WARNING: "warn",
    logging.ERROR: "error",
    logging.CRITICAL: "error",
}
_RESERVADOS = {"message", "level", "logger", "cat", "exc"}


def railway_level(levelno: int) -> str:
    """Nível do registro -> nível que o Railway reconhece."""
    if levelno >= logging.ERROR:
        return "error"
    if levelno >= logging.WARNING:
        return "warn"
    if levelno >= logging.INFO:
        return "info"
    return "debug"


class JsonLinhaFormatter(logging.Formatter):
    """Uma linha JSON por registro: `message` + `level` (+ logger, cat, extras
    k=v do `log()` como atributos consultáveis com @chave=valor no Railway)."""

    def format(self, record: logging.LogRecord) -> str:
        try:
            out = {
                "message": record.getMessage(),
                "level": railway_level(record.levelno),
                "logger": record.name,
            }
            cat = getattr(record, "b3_cat", None)
            if cat:
                out["cat"] = cat
            for k, v in (getattr(record, "b3_extra", None) or {}).items():
                out[k if k not in _RESERVADOS else "x_" + k] = v
            if record.exc_info:
                out["exc"] = self.formatException(record.exc_info)
            return json.dumps(out, ensure_ascii=False, default=str)
        except Exception:  # noqa: BLE001 — formatter não pode derrubar o log
            return json.dumps({"message": str(getattr(record, "msg", "")), "level": "error",
                               "logger": "b3.obslog", "x_formatter": "falhou"})


_FMT_TEXTO = logging.Formatter("%(asctime)s %(levelname)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S")


def formato_log(env=None) -> str:
    """'json' ou 'texto'. B3_LOG_FORMAT manda; sem ele, JSON quando roda no
    Railway (variável RAILWAY_ENVIRONMENT* presente), texto no Mac/CI."""
    env = os.environ if env is None else env
    escolha = (env.get("B3_LOG_FORMAT") or "").strip().lower()
    if escolha in ("json", "texto"):
        return escolha
    if env.get("RAILWAY_ENVIRONMENT_NAME") or env.get("RAILWAY_ENVIRONMENT"):
        return "json"
    return "texto"


class _StdoutHandler(logging.StreamHandler):
    """StreamHandler que resolve `sys.stdout` a cada emissão (pytest e o
    reloader trocam o sys.stdout depois do import; um stream preso no import
    viraria 'I/O operation on closed file')."""

    def __init__(self):
        super().__init__(sys.stdout)

    @property
    def stream(self):
        return sys.stdout

    @stream.setter
    def stream(self, _valor):
        pass


def novo_handler(stream=None, formato: str = None) -> logging.Handler:
    """Handler de STDOUT com o formatter certo. Marcado para não duplicar."""
    h = _StdoutHandler() if stream is None else logging.StreamHandler(stream)
    h.setFormatter(JsonLinhaFormatter() if (formato or formato_log()) == "json" else _FMT_TEXTO)
    h._b3_obslog = True  # type: ignore[attr-defined]
    return h


def configurar_logging(stream=None, formato: str = None) -> None:
    """Instala o handler de stdout em `b3`, nos loggers do uvicorn e no root
    (WARNING+ de bibliotecas, que sem handler caíam no lastResort em stderr).
    Idempotente. Roda no import: o uvicorn aplica a config dele ANTES de
    importar o app, então este passo substitui os handlers de stderr dele."""
    try:
        b3 = logging.getLogger("b3")
        b3.handlers = [novo_handler(stream, formato)]
        b3.setLevel(logging.INFO)
        b3.propagate = False
        # `uvicorn.error` propaga para `uvicorn`; `uvicorn.access` não propaga.
        for nome in ("uvicorn", "uvicorn.access"):
            lg = logging.getLogger(nome)
            if lg.handlers:
                lg.handlers = [novo_handler(stream, formato)]
        root = logging.getLogger()
        root.handlers = [h for h in root.handlers if not getattr(h, "_b3_obslog", False)]
        rh = novo_handler(stream, formato)
        rh.setLevel(logging.WARNING)
        root.addHandler(rh)
    except Exception:  # noqa: BLE001 — log nunca quebra o import do app
        pass


_logger = logging.getLogger("b3")
configurar_logging()

_LEVELS = {"debug": logging.DEBUG, "info": logging.INFO, "warn": logging.WARNING, "error": logging.ERROR}


def log(cat: str, msg: str, level: str = "info", **extra) -> None:
    """Registra um evento. cat curto e estável (req, slow, auth, scan, llm,
    push, cache, agent, err); extra vira sufixo k=v na linha e campos no buffer."""
    try:
        lv = level if level in _LEVELS else "info"
        entry = {
            "ts": datetime.now(BRT).strftime("%d/%m %H:%M:%S"),
            "at": time.time(),
            "level": lv,
            "cat": str(cat or "app")[:16],
            "msg": str(msg)[:500],
        }
        if extra:
            entry["extra"] = {k: (str(v)[:200]) for k, v in extra.items()}
        with _lock:
            _buffer.append(entry)
            _counters[entry["cat"] + ":" + lv] += 1
        suffix = (" " + " ".join(f"{k}={v}" for k, v in (entry.get("extra") or {}).items())) if extra else ""
        _logger.log(_LEVELS[lv], "[b3][%s] %s%s", entry["cat"], entry["msg"], suffix,
                    extra={"b3_cat": entry["cat"], "b3_extra": entry.get("extra") or {}})
    except Exception:  # noqa: BLE001 — log nunca quebra o chamador
        pass


def recent(n: int = 200, level: str = None, cat: str = None) -> list:
    """Últimos eventos (mais novos primeiro), com filtro opcional por nível
    mínimo ('warn' => warn+error) e categoria."""
    order = ["debug", "info", "warn", "error"]
    min_i = order.index(level) if level in order else 0
    with _lock:
        items = list(_buffer)
    out = []
    for e in reversed(items):
        if order.index(e["level"]) < min_i:
            continue
        if cat and e["cat"] != cat:
            continue
        out.append(e)
        if len(out) >= max(1, min(int(n or 200), _MAX)):
            break
    return out


def stats() -> dict:
    """Resumo desde o boot: uptime, total por categoria/nível, tamanho do buffer."""
    with _lock:
        counts = dict(_counters)
        size = len(_buffer)
    cats: dict = {}
    for key, v in counts.items():
        c, lv = key.rsplit(":", 1)
        cats.setdefault(c, {})[lv] = v
    return {
        "uptimeS": int(time.time() - _boot_at),
        "bufferSize": size,
        "bufferMax": _MAX,
        "porCategoria": cats,
    }


def reset() -> None:
    """Para testes."""
    with _lock:
        _buffer.clear()
        _counters.clear()


if __name__ == "__main__":
    # mini-runner (padrão do projeto): valida o contrato sem pytest/rede.
    fails = 0

    def ok(name, cond):
        global fails
        print(("ok " if cond else "FALHOU ") + name)
        if not cond:
            fails += 1

    reset()
    log("req", "GET /api/state", ip="1.2.3.4")
    log("slow", "GET /api/scan levou 3.2s", level="warn", dur="3.2")
    log("err", "explodiu", level="error")
    r = recent(10)
    ok("3 eventos no buffer", len(r) == 3)
    ok("mais novo primeiro", r[0]["cat"] == "err")
    ok("extra preservado", r[2].get("extra", {}).get("ip") == "1.2.3.4")
    ok("filtro por nível warn+", len(recent(10, level="warn")) == 2)
    ok("filtro por categoria", len(recent(10, cat="slow")) == 1)
    s = stats()
    ok("stats por categoria", s["porCategoria"].get("err", {}).get("error") == 1)
    ok("nível inválido não quebra", (log("x", "y", level="banana"), True)[1])
    ok("msg não-string não quebra", (log("x", {"a": 1}), True)[1])
    # cap do buffer
    reset()
    for i in range(1100):
        log("cap", str(i))
    ok("buffer respeita o cap", len(recent(2000)) == _MAX)
    print("\n%d falha(s)" % fails if fails else "\ntodos os testes passaram")
    raise SystemExit(1 if fails else 0)
