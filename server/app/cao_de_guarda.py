"""Cão de guarda do laço de eventos (incidente de 2026-12-22).

O que aconteceu: às 06:52 BRT o processo parou de responder sem erro, sem log e
sem gasto de CPU. O kernel ainda aceitava conexão TCP, mas nenhuma requisição
era respondida. A checagem contínua do Railway falhou três vezes, a réplica saiu
da rede e não voltou; o painel seguiu "Online" por quase 25 h.

O que este módulo faz: arma `faulthandler.dump_traceback_later(..., exit=True)` e
o rearma de dentro do próprio laço. Se o laço para de girar por `limite` segundos,
ninguém rearma e a thread em C do faulthandler (não depende do GIL):
  1. imprime a pilha de TODAS as threads no stderr, isto é, a causa no log;
  2. encerra o processo com código 1, e o Railway religa pela política ON_FAILURE.

O limite padrão (45 s) fica abaixo da janela em que a checagem do Railway derruba
a réplica (70 a 95 s no incidente), para o processo sair sozinho, com a pilha no
log, antes de ser derrubado sem deixar rastro.

O que ele NÃO cobre: thread presa em E/S de disco no kernel (estado D) não morre
nem com SIGKILL, e host congelado congela o faulthandler junto. Para esses casos
existe o vigia externo (.github/workflows/vigia-boris.yml).

Sair com `_exit(1)` não corrompe o banco: para o SQLite em WAL equivale a queda
de processo, e a transação aberta é descartada na próxima abertura.
"""
import asyncio
import faulthandler
import os

LIMITE_PADRAO_S = 45.0
LIMITE_MINIMO_S = 15.0
ENV_LIMITE = "B3_CAO_DE_GUARDA_S"


def limite_s(env=None) -> float:
    """Segundos sem o laço girar até encerrar o processo; 0 = desligado.

    Só liga sozinho no Railway (RAILWAY_ENVIRONMENT_NAME): em teste e em
    desenvolvimento, breakpoint e suíte longa não podem matar o processo.
    `B3_CAO_DE_GUARDA_S=0` desliga; valor inválido cai no padrão; valor positivo
    abaixo do mínimo sobe para o mínimo, para um erro de digitação não virar
    reinício em série."""
    env = os.environ if env is None else env
    padrao = LIMITE_PADRAO_S if (env.get("RAILWAY_ENVIRONMENT_NAME") or "").strip() else 0.0
    bruto = (env.get(ENV_LIMITE) or "").strip()
    if not bruto:
        return padrao
    try:
        valor = float(bruto)
    except ValueError:
        return padrao
    if valor != valor or valor == float("inf"):  # nan/inf: sem sentido como prazo
        return padrao
    return 0.0 if valor <= 0 else max(valor, LIMITE_MINIMO_S)


async def vigiar(limite: float) -> None:
    """Rearma o prazo enquanto o laço gira. Cancelar a tarefa desarma."""
    passo = min(5.0, limite / 3)
    try:
        while True:
            faulthandler.dump_traceback_later(limite, exit=True)
            await asyncio.sleep(passo)
    finally:
        faulthandler.cancel_dump_traceback_later()
