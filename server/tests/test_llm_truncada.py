"""stop_reason=max_tokens → flag `truncada` + aviso honesto (aditivo), sem rede.

Guardrails: não inventa conteúdo; resposta não truncada sai idêntica à de antes;
JSON parcial continua sendo salvo por kpi.parse_rich."""
import asyncio

from app import llm, obslog, scan_deep


class _Resp:
    def __init__(self, data):
        self.status_code = 200
        self._d = data
        self.text = ""

    def json(self):
        return self._d


def _fake_client(data):
    class FakeClient:
        def __init__(self, *a, **k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, headers=None, json=None):
            return _Resp(data)
    return FakeClient


def _anthropic(monkeypatch, texto, stop):
    data = {"content": [{"type": "text", "text": texto}], "stop_reason": stop,
            "usage": {"input_tokens": 1, "output_tokens": 1}}
    monkeypatch.setattr(llm.httpx, "AsyncClient", _fake_client(data))
    return asyncio.run(llm._call_anthropic({"model": "claude-haiku-4-5", "provider": "anthropic"}, "k", "s", "u", 100))


def test_call_anthropic_propaga_stop_reason(monkeypatch):
    raw = _anthropic(monkeypatch, "abc", "max_tokens")
    assert raw == "abc" and isinstance(raw, str)
    assert raw.stop_reason == "max_tokens" and llm.foi_truncada(raw) is True


def test_call_anthropic_end_turn_nao_e_truncada(monkeypatch):
    raw = _anthropic(monkeypatch, "abc", "end_turn")
    assert raw == "abc" and llm.foi_truncada(raw) is False


def test_str_puro_de_mock_nao_e_truncada():
    assert llm.foi_truncada("texto qualquer") is False


_JSON_OK = '{"kpis": {}, "resumo": "Leitura completa.", "corpo": "Corpo da análise."}'
_JSON_CORTADO = '{"resumo": "Leitura parcial do ativo", "corpo": "Texto que foi cor'


def _rodar_structured(monkeypatch, raw):
    async def fake(config, key, system, user, max_tokens):
        return raw
    monkeypatch.setattr(llm, "_call_llm", fake)
    monkeypatch.setattr(llm, "resolve_key", lambda c: "k")
    cfg = {"provider": "anthropic", "model": "claude-haiku-4-5"}
    return asyncio.run(llm.analyze_structured(cfg, {"text": "skill"}, {}, {}, "PETR4", {}))


def test_truncada_marca_campos_aditivos_e_loga_warn(monkeypatch):
    obslog.reset()
    r = _rodar_structured(monkeypatch, llm._com_motivo(_JSON_CORTADO, "max_tokens"))
    assert r["truncada"] is True
    assert r["avisoTruncada"].startswith("Análise incompleta: a resposta da IA foi cortada")
    assert r["markdown"].rstrip().endswith("_" + llm.AVISO_TRUNCADA + "_")
    # JSON parcial salvo continua funcionando: o resumo recuperado aparece, sem JSON cru
    assert "Texto que foi cor" in r["markdown"] and '{"resumo"' not in r["markdown"]
    ev = [e for e in obslog.recent(50) if e["cat"] == "llm" and e["level"] == "warn"]
    assert ev and "max_tokens" in ev[-1]["msg"]
    assert "Texto que foi cor" not in str(ev[-1])  # não loga conteúdo da resposta


def test_nao_truncada_fica_inalterada(monkeypatch):
    base = _rodar_structured(monkeypatch, _JSON_OK)  # str puro
    fim = _rodar_structured(monkeypatch, llm._com_motivo(_JSON_OK, "end_turn"))
    assert "truncada" not in base and "avisoTruncada" not in base
    assert fim == base
    assert "Análise incompleta" not in fim["markdown"]


def test_deep_truncada_marca_flag(monkeypatch):
    async def fake(config, key, system, user, max_tokens):
        return llm._com_motivo('{"resumo": "parcial", "planoEstudo": "Aguardar"', "max_tokens")
    monkeypatch.setattr(llm, "_call_llm", fake)
    monkeypatch.setattr(llm, "resolve_key", lambda c: "k")
    cfg = {"provider": "anthropic", "model": "claude-haiku-4-5"}
    res = asyncio.run(llm.analyze_deep(cfg, {}, "VALE3", {}, {}))
    assert res["truncada"] is True and "avisoTruncada" in res


def test_scan_deep_nao_cacheia_leitura_truncada():
    scan_deep._DEEP_CACHE.clear()
    item = {"ticker": "VALE3", "snapshotId": "s1", "snapshotAt": "x", "confluencia": 1, "melhorSetup": None}

    async def deep_call(it):
        return {"truncada": True, "resumo": "parcial"}
    payload = {"results": [item]}
    try:
        asyncio.run(scan_deep.run_deep(payload, 1, "6mo", deep_call))
    finally:
        vazio = len(scan_deep._DEEP_CACHE) == 0
        scan_deep._DEEP_CACHE.clear()
    assert vazio
