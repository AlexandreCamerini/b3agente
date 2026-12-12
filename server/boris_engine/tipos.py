"""Contrato de dados do Motor de Decisão de Ordens (Fase 52, D-01/D-02/D-03).

Pacote PURO: só stdlib, sem relógio global, sem I/O, sem importar `app`
(guardião AST em tests/engine/test_engine_pureza.py). O contrato é o do prompt
de origem (52-PROMPT-ORIGEM.md) mais os acréscimos de D-03: `abertura`,
`sessao`, `houve_negocio_no_dia`, `minima`/`maxima` em `Cotacao`.

`sessao`, `houve_negocio_no_dia` e `abertura` são ENTRADAS do motor que nenhuma
fonte de dados produz hoje; derivá-los é trabalho da Fase 2 (integração).
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from enum import Enum
from typing import Protocol

# Sobe a cada mudança de regra; todo Decisao/Execucao carrega o valor.
VERSAO_MOTOR: str = "1.1.0"

# Offset fixo, igual a app.pregao.BRT: o Brasil não tem horário de verão desde
# 2019 e o Railway pode não ter tzdata — evita zoneinfo.
BRT = timezone(timedelta(hours=-3))

R1_FRESCOR = "R1-FRESCOR"
R2_GAP = "R2-GAP-ABERTURA"
R3_CONTINUO = "R3-PREGAO-CONTINUO"
R4_LADO = "R4-LADO-ERRADO"
R5_ATRASO = "R5-ATRASO"
R6_PERNA = "R6-PERNA-VINCULADA"
R7_VENCIMENTO = "R7-VENCIMENTO"
R8_IDEMPOTENCIA = "R8-IDEMPOTENCIA"
R9_WATCHDOG = "R9-WATCHDOG"

REGRAS: dict[str, str] = {
    R1_FRESCOR: "Cotação sem carimbo, futura ou mais velha que o limiar não dispara execução.",
    R2_GAP: "Gatilho cruzado entre pregões executa na abertura real, nunca no preço velho.",
    R3_CONTINUO: "Stop/alvo executa no pior caso permitido pelo último negócio, dentro do pregão contínuo.",
    R4_LADO: "Stop de venda acima do mercado (ou de compra abaixo) é recusado ao salvar.",
    R5_ATRASO: "Após lacuna de ticks, executa no 1º tick válido e marca a execução como atrasada.",
    R6_PERNA: "Stop da ação com CALL vendida aberta exige duas pernas na mesma decisão ou bloqueia.",
    R7_VENCIMENTO: "Vencimento só é processado após o fim do pregão do dia, comparando fechamento e strike.",
    R8_IDEMPOTENCIA: "A mesma ordem no mesmo pregão e regra gera uma única execução.",
    R9_WATCHDOG: "Pregão aberto sem tick além do limiar marca o laço como degradado.",
}


class Sessao(str, Enum):
    PRE = "pre"
    LEILAO = "leilao"
    CONTINUO = "continuo"
    CALL = "call"
    AFTER = "after"
    FECHADO = "fechado"


class TipoOrdem(str, Enum):
    STOP_LOSS = "STOP_LOSS"
    STOP_GAIN = "STOP_GAIN"
    TRAILING = "TRAILING"
    ALVO = "ALVO"
    VENCIMENTO = "VENCIMENTO"


class Lado(str, Enum):
    COMPRA = "compra"
    VENDA = "venda"


class Acao(str, Enum):
    EXECUTAR = "EXECUTAR"
    ENFILEIRAR = "ENFILEIRAR"
    REJEITAR = "REJEITAR"
    NADA = "NADA"


class Evento(str, Enum):
    VENCIMENTO_SEM_EXERCICIO = "VENCIMENTO_SEM_EXERCICIO"
    ATRIBUICAO = "ATRIBUICAO"


@dataclass(frozen=True)
class Cotacao:
    # Sem validação aqui: é dado de fonte externa; quem rejeita é a R1
    # (fail-closed), não o construtor.
    ticker: str
    preco: float
    as_of: datetime
    fonte: str
    sessao: Sessao
    houve_negocio_no_dia: bool
    abertura: float | None = None
    minima: float | None = None
    maxima: float | None = None


@dataclass(frozen=True)
class Ordem:
    id: str
    tipo: TipoOrdem
    lado: Lado
    ticker: str
    qtd: int
    gatilho: float
    ancora_trailing: float | None = None
    perna_vinculada_id: str | None = None
    # Vigência do GATILHO atual (regravar a cada edição de gatilho). None =
    # sem prova de armação prévia: conta como criada agora (R3), nunca R2.
    criada_em: datetime | None = None

    def __post_init__(self):
        # Dado interno: violação é bug de contrato, não de mercado.
        if not self.id:
            raise ValueError("Ordem.id vazio")
        if isinstance(self.qtd, bool) or not isinstance(self.qtd, int) or self.qtd <= 0:
            raise ValueError("Ordem.qtd deve ser int > 0")
        if (isinstance(self.gatilho, bool) or not isinstance(self.gatilho, (int, float))
                or not math.isfinite(self.gatilho) or self.gatilho <= 0):
            raise ValueError("Ordem.gatilho deve ser finito e > 0")


@dataclass(frozen=True)
class PosicaoOpcao:
    id: str
    ticker: str
    subjacente: str
    tipo_opcao: str  # "CALL" | "PUT"
    posicao: str  # "VENDIDA" | "COMPRADA"
    qtd: int
    strike: float
    vencimento: date

    def __post_init__(self):
        if self.tipo_opcao not in ("CALL", "PUT"):
            raise ValueError("tipo_opcao deve ser CALL ou PUT")
        if self.posicao not in ("VENDIDA", "COMPRADA"):
            raise ValueError("posicao deve ser VENDIDA ou COMPRADA")
        if self.qtd <= 0:
            raise ValueError("qtd deve ser > 0")
        if not (self.strike > 0):
            raise ValueError("strike deve ser > 0")


@dataclass(frozen=True)
class Candle5m:
    inicio: datetime  # convenção Yahoo: INÍCIO da barra, aware
    abertura: float
    maxima: float
    minima: float
    fechamento: float


@dataclass(frozen=True)
class EstadoMotor:
    ordens: tuple[Ordem, ...] = ()
    posicoes_opcao: tuple[PosicaoOpcao, ...] = ()
    chaves_executadas: frozenset[str] = frozenset()
    ultimo_tick_em: datetime | None = None
    candles5m: Mapping[str, tuple[Candle5m, ...]] = field(default_factory=dict)
    # A12: fechamento oficial do SUBJACENTE no dia do vencimento, com data
    # própria, chave (subjacente, data do vencimento). Sem ele, a R7 só vê a
    # cotação corrente e, se o laço ficou parado na noite do vencimento, nunca
    # processaria. Quem alimenta (Fase 2) lê do candle/cotação diária oficial.
    fechamentos: Mapping[tuple[str, date], Cotacao] = field(default_factory=dict)


@dataclass(frozen=True)
class Execucao:
    ordem_id: str
    preco_gatilho: float
    hora_gatilho: datetime | None
    preco_execucao: float
    hora_execucao: datetime
    cotacao_as_of: datetime
    fonte: str
    regra_id: str
    versao_motor: str
    atrasada: bool
    chave_idempotencia: str
    motivo_hora_gatilho: str | None = None  # D-06: por que hora_gatilho é None


@dataclass(frozen=True)
class Decisao:
    ordem_id: str
    acao: Acao
    regra_id: str
    motivo: str
    chave_idempotencia: str | None = None
    execucao: Execucao | None = None
    grupo: str | None = None  # R6, D-07
    evento: Evento | None = None  # R7, D-08
    # Perna de recompra (R6) e ATRIBUICAO (R7) não têm Ordem própria: o que
    # executar, em que lado e quanto viaja na decisão (aditivo ao prompt).
    ticker: str | None = None
    lado: Lado | None = None
    qtd: int | None = None
    versao_motor: str = VERSAO_MOTOR


@dataclass(frozen=True)
class ResultadoValidacao:
    ok: bool
    codigo: int | None
    regra_id: str
    motivo: str | None
    sugestao: str | None
    cotacao_as_of: datetime | None


@dataclass(frozen=True)
class SaudeLaco:
    estado: str  # "ok" | "degradado" | "fora_do_pregao"
    segundos_sem_tick: int | None
    limiar_s: int
    regra_id: str
    motivo: str


class Calendario(Protocol):
    """Contrato do calendário; a implementação (CalendarioB3) é do plano 02."""

    def eh_pregao(self, d: date) -> bool: ...
    def sessao_em(self, dt: datetime) -> Sessao: ...
    def inicio_continuo(self, d: date) -> datetime | None: ...
    def fim_continuo(self, d: date) -> datetime | None: ...
    def fim_call(self, d: date) -> datetime | None: ...
