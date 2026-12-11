---
quick_id: 261211-rcb
status: complete
date: 2026-12-11
commits: [0e18cd3e]
---

# 261211-rcb — SUMMARY

## Entregue
- `server/app/signal_replay.py`: só funções NOVAS e puras (`simular_execucao`, `nivel_gestao_d14`,
  `r_da_execucao`, `metricas_execucao`, constantes). `avaliar`/`replay` byte-idênticos.
  Nenhum consumidor de produção chama as funções novas → comportamento do Operador inalterado.
- `scripts/backtest_reconciliado.py` (CLI) + fixture `scripts/fixtures/reconciliacao-15y/` (2,4 MB, fora do deploy).
- `scripts/backtest_operador.py`: trailing do close da barra k vale a partir de k+1; `--antecipar-trailing` reproduz o antigo.
- `server/tests/test_execucao_reconciliada.py`: guardião D-14, viés do trailing (signal_replay + backtest_operador),
  paridade com `agent.nivel_gestao` (grade de 192 casos), constantes, equivalência A10 × `avaliar`.
- ADR-016 Adendo 8 (novo; Adendo 5 intocado), com proposta sem código para o `signal_ledger`.

## Números (fixture, 15 anos, 64 tickers, 23.316 sinais alta)
- D-14 real/real/máxima/0,2%: −0,069R (t −7,25), n 18.957 — aceite −0,068 ± 0,005.
- D-14 real/real/seguinte/0,2%: −0,047R (pesquisa: −0,063; diferença = ativação do breakeven pelo close, alinhada a `nivel_gestao`).
- 3 anos: D-14 máxima −0,109R; seguinte −0,102R.
- `backtest_operador.py` (mesmos sinais, 3 anos): C −0,130 → −0,066; B −0,132 → −0,091.
- Pareado: D-14 perde 1,2 p.p./operação para segurar desde o mesmo fill (t −9,6).

## Limitações
- `fechamento15m` não medido: sem intraday histórico viável (ADR-001).
- Survivorship do `DEFAULT_UNIVERSE` atual; 9 tickers sem 15 anos no Yahoo; RAIZ4 sem sinal.
