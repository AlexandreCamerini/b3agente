---
quick_id: 261211-rcb
slug: harness-reconciliado-e-vies-do-trailing
date: 2026-12-11
autonomous: true
---

# Quick 261211-rcb — harness de backtest reconciliado + viés de antecipação do trailing

Origem: pesquisa de 2026-12-11 ("Retornos negativos do Boris e melhorias",
seção Reconciliação, linha P0 do plano). Harness de referência fora do repo
(`reconciliacao_unificado.py`, versão com PM = fill executado no D-14).

## Premissas declaradas

- Fonte única (ADR-017): a simulação de execução entra em `server/app/signal_replay.py`
  como funções NOVAS e puras. `avaliar`/`replay` (consumidos pelo `signal_ledger`)
  ficam byte-idênticos; um teste prova que o braço A10 com fill no gatilho e sem
  custo devolve o mesmo R de `avaliar` (mesma barreira, um caminho só de semântica).
- `signal_replay` não importa `agent` (pureza + direção de dependência). O nível
  D-14 é espelhado numa função pura com teste de paridade contra `agent.nivel_gestao`.
- Fixture do guardião congela os SINAIS (saída de `backtest_sinal.py --anos 15 --rng 15y`,
  lado alta, 65 tickers do `DEFAULT_UNIVERSE`) e as séries sanitizadas completas
  (ATR de Wilder é recursivo: série inteira). Mede a mecânica de execução, não o motor.
  Fica em `scripts/fixtures/` — fora de `server/`, que é o que o Railway publica.
- Braço `fechamento15m`: inviável (Yahoo 15m só 1 mês, ADR-001). Lacuna documentada.
- `signal_ledger`: só proposta no ADR, sem código.

## Tarefas

1. `signal_replay.py`: `nivel_gestao_d14`, `simular_execucao`, `r_da_execucao`,
   `metricas_execucao`, constantes de braço/fill/trail. Script `scripts/backtest_reconciliado.py`
   (grade, recorte por data, detalhe por motivo, pareado vs buy-and-hold, gerar fixture).
2. `scripts/backtest_operador.py`: nível do trailing calculado no close da barra k só
   vale a partir da barra k+1.
3. Testes: guardião D-14 (real/real, 0,2%, máxima, 15 anos) = −0,068R ± 0,005;
   trailing de uma barra não age na mínima dela (signal_replay e backtest_operador);
   paridade D-14 × agent; equivalência A10 × avaliar.
4. ADR-016 Adendo 8 (novo; Adendo 5 intocado) com números corrigidos, pareado vs
   buy-and-hold, lacuna do 15m e proposta para o `signal_ledger`.

## Critérios de aceite

- Guardião reproduz −0,068R ± 0,005.
- Teste unitário prova que o nível de trailing de uma barra não age na mínima dela.
- `bash scripts/executar.sh --testes` verde.
- Nenhum arquivo de `server/app` muda comportamento do Operador em produção
  (só funções novas em `signal_replay.py`; `agent.py`, `store.py`, `signal_ledger.py` intocados).
