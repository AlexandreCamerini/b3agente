"""Configuração compartilhada da suíte do backend.

261209-cot (auditoria A1, 2026-12-09): o ciclo do agente ganhou backup Yahoo
(`candle_provider.get_quotes_exclusive`). Rastreamento da suíte inteira
mostrou ~130 testes de rotas chegando ao getter REAL — pelo ciclo imediato e
pelo `scheduler_loop` que o startup do app sobe dentro de `TestClient`. Sem
este default, esses testes iriam à rede do Yahoo e receberiam cotação real
no pregão (não determinística: um preço real poderia disparar stop num banco
de teste). Desligado aqui, o comportamento da suíte é exatamente o de antes
(marcador sem preço, sem rede).

Fase 53 (53-10, warning (f)): o fixture autouse `_despertador_limpo` zera
pedidos e registro do despertador no setup e no teardown, porque o
`scheduler_loop` do startup registra um `asyncio.Event` no despertador e um
evento de loop já fechado vazaria para o teste seguinte.

O backup em si é coberto em `test_candle_provider.py`, que religa o default
de produção (variável ausente = ligado) com fixture própria.
"""
import pytest


@pytest.fixture(autouse=True)
def _backup_yahoo_do_agente_desligado_na_suite(monkeypatch):
    monkeypatch.setenv("B3_AGENT_FALLBACK_YAHOO", "0")


@pytest.fixture(autouse=True)
def _motor_estado_tick_limpo():
    """Fase 53 (53-05): o 1º tick, os observados e o espelho do piso de armação
    são estado de PROCESSO e a suíte roda num processo só; sem isto um teste
    anterior no mesmo pregão fixa o 1º tick e muda o resultado dos seguintes."""
    try:
        from app import executor_estado
    except ImportError:  # tolerante a ordem de ondas
        yield
        return
    executor_estado.reiniciar_estado_tick()
    yield
    executor_estado.reiniciar_estado_tick()


@pytest.fixture(autouse=True)
def _avisos_marca_malformada_limpos():
    """Dedupe 1x/posição/dia do aviso de marca malformada é estado de PROCESSO;
    sem zerar, um teste anterior silenciaria o aviso que o seguinte conta."""
    try:
        from app import store
        store._AVISADOS_MARCA_MALFORMADA.clear()
    except (ImportError, AttributeError):
        pass
    yield


@pytest.fixture(autouse=True)
def _despertador_limpo():
    """Fase 53 (53-10, warning (f)): ver docstring do módulo."""
    try:
        from app import despertador
    except ImportError:  # tolerante a ordem de ondas
        yield
        return
    despertador.limpar()
    despertador.desregistrar()
    yield
    despertador.limpar()
    despertador.desregistrar()
