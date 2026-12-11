# Backtest do Operador com custo de 0,2% de ida e volta (rodado pelo coordenador, 2026-12-11)

## O que foi rodado
- **Script:** `scripts/backtest_operador.py`, copiado sem mudar a lógica para `$SCRATCH/custo/backtest_operador_custo.py`.
- **Única alteração:** a flag `--custo`, que tira `custo × entrada / risco` do resultado em R de cada operação.
- **Dados:** os candles e sinais gerados pela pesquisa de evidência empírica, com `backtest_sinal.py` do próprio repo.
  - Universo de 17 tickers líquidos: ABEV3 B3SA3 BBAS3 BBDC4 BOVA11 CSNA3 GGBR4 ITUB4 LREN3 MGLU3 PETR4 PRIO3 RADL3 RENT3 SUZB3 VALE3 WEGE3.
  - Janelas de 3 anos (dados 5y) e 15 anos.
- **Custo:** 0,2% do notional equivale em média a 0,057 R em 15 anos (mediana 0,049) e 0,069 R em 3 anos.
- **Ressalvas:**
  - São 17 tickers, não os 74 do ADR-016.
  - A entrada fica ancorada no gatilho, não no `fechamento15m`, que é mais caro.
  - O gate do `signal_ledger` não é aplicado.
  - Não há comparação com buy-and-hold nesta tabela.

## Todos os sinais (compra + venda): é isso que o ADR-016 agrega
| Janela | Braço | expR sem custo | expR com 0,2% | t com custo | Acerto | PF com custo |
|---|---|---|---|---|---|---|
| 15a (n=19.133) | A fixo 1R | −0,028 | −0,086 | −11,9 | 48,5% | 0,84 |
| 15a | B trailing 2×ATR | −0,055 | −0,112 | −9,7 | 29,5% | 0,82 |
| 15a | **C Operador real** | −0,077 | **−0,134** | −14,4 | 29,7% | 0,78 |
| 15a | D parcial + trailing | −0,047 | −0,104 | −12,5 | 40,1% | 0,80 |
| 3a (n=4.174) | C Operador real | −0,093 | −0,162 | −8,0 | 28,7% | 0,75 |

Os setups de venda (baixa) são os que mais destroem valor em todos os braços: 123 de topo, PFR, 9.1, 9.3 e baixa ficam entre −0,10 e −0,30 R.

## SÓ COMPRA: o que o Operador realmente executa (`setups.py:748`, `agent.py:863`)
| Janela | Braço | expR sem custo | expR com 0,2% | t com custo | Acerto | PF com custo |
|---|---|---|---|---|---|---|
| 15a (n=5.622) | A fixo 1R | +0,074 | +0,024 | +1,8 | 53,6% | 1,05 |
| 15a | **B trailing 2×ATR, sem alvo** | +0,177 | **+0,128** | **+5,7** | 37,0% | 1,25 |
| 15a | **C Operador real (trailing + alvo dinâmico)** | +0,080 | **+0,030** | +1,8 | 37,3% | 1,06 |
| 15a | D 50% em 1R + trailing | +0,110 | +0,060 | +3,8 | 46,6% | 1,13 |
| 3a (n=1.008) | A fixo 1R | +0,058 | −0,004 | −0,1 | 52,9% | 0,99 |
| 3a | B trailing sem alvo | +0,209 | +0,147 | +2,4 | 32,0% | 1,27 |
| 3a | **C Operador real** | +0,032 | **−0,030** | −0,8 | 32,4% | 0,94 |
| 3a | D parcial + trailing | +0,119 | +0,058 | +1,4 | 44,6% | 1,12 |

## Leitura
1. **Com custo, a config real do Operador (C) fica em torno de zero.** São +0,03 R em 15 anos (t=1,8, não significativo) e −0,03 R em 3 anos. Os custos comem de 0,05 a 0,06 R por operação, o que equivale a 60–100% do edge bruto de C.
2. **O alvo dinâmico é o componente que mais destrói valor no lado comprado.** C fica cerca de 0,10 R abaixo de B em 15 anos e cerca de 0,18 R abaixo em 3 anos, com o mesmo acerto. Ao realizar no alvo estendido (no máximo 2 extensões de 1,5×ATR), ele corta a cauda direita: o ganho médio cai de +1,72 R para +1,44 R.
3. **Trailing de 2×ATR sem alvo (B) é o único braço robusto depois de custos**, com +0,13 R e t=5,7 em 15 anos e +0,15 R em 3 anos. É compatível com a literatura de "deixar o vencedor correr".
4. **O agregado negativo do ADR-016 mistura o lado vendido.** O Operador não opera esse lado, mas o Estudo e o Radar o mostram ao usuário.
5. **Alerta:** os 17 tickers são grandes e sobreviventes, e 2010–2025 inclui alta forte em alguns deles (PRIO3, WEGE3). O resultado positivo do lado comprado pode ser em parte beta ou viés de sobrevivência. Falta comparar com buy-and-hold e rodar nos 74 tickers.

Arquivos de saída: `$SCRATCH/custo/*.txt` (SCRATCH=/private/tmp/claude-501/s/727213551781/scratchpad).
