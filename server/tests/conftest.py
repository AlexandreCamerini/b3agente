"""Configuração compartilhada da suíte do backend.

261209-cot (auditoria A1, 2026-12-09): o ciclo do agente ganhou backup Yahoo
(`candle_provider.get_quotes_exclusive`). Rastreamento da suíte inteira
mostrou ~130 testes de rotas chegando ao getter REAL — pelo ciclo imediato e
pelo `scheduler_loop` que o startup do app sobe dentro de `TestClient`. Sem
este default, esses testes iriam à rede do Yahoo e receberiam cotação real
no pregão (não determinística: um preço real poderia disparar stop num banco
de teste). Desligado aqui, o comportamento da suíte é exatamente o de antes
(marcador sem preço, sem rede).

O backup em si é coberto em `test_candle_provider.py`, que religa o default
de produção (variável ausente = ligado) com fixture própria.
"""
import pytest


@pytest.fixture(autouse=True)
def _backup_yahoo_do_agente_desligado_na_suite(monkeypatch):
    monkeypatch.setenv("B3_AGENT_FALLBACK_YAHOO", "0")
