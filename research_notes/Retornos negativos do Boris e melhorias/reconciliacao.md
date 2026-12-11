# Reconciliação dos harnesses (2026-12-11, coordenador)

Harness: `reconciliacao_unificado.py`. Grade: `reconciliacao_grade74.txt`. Detalhe: `reconciliacao_detalhe74.txt`.
- **Atenção:** a grade e o detalhe foram gerados ANTES da correção do PM no braço D-14.
- **D-14 corrigido** (fill real, custo de 0,2%):

| Trailing | 15 anos | 3 anos |
|---|---|---|
| seguinte | −0,063 (t −6,45) | −0,106 |
| máxima | −0,068 (t −7,16) | −0,107 |

- **F2:** −0,029 em 15 anos e −0,112 em 3 anos.
- **17 tickers, mesma configuração:** D-14 +0,048 e F2 +0,092.
- Os sinais vêm do `backtest_sinal.py` do repo, `--anos 15 --rng 15y`, com 65 dos 74 tickers.
