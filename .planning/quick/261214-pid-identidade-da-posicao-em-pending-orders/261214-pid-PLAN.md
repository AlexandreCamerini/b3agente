---
quick_id: 261214-pid
status: planned
---
# Identidade da posição em pending_orders (posicaoId, R8)

Origem: pendência do 53-05/53-09-SUMMARY e do runbook `docs/OPERACAO-motor-executor.md` (Limitações).

## Achado ao inspecionar (premissa do pedido corrigida)
- Compra pendente executada JÁ passa por `store.buy` (pending_orders ~l.363): nasce com `posicaoId` e carimbo dos marcos. Sem furo aí — vira guarda de regressão.
- O `positions.append` sem identidade (l.198-207) é `_restaurar_posicao`, usado pela VENDA pendente: no cancelamento e na execução (restaura → `store.sell`). Na venda TOTAL, `criar_venda` remove a posição inteira; a restaurada nascia anônima (`legado`/`sem-carimbo` em `executor_estado.ordem_id`).

## Mudança
- `store.novo_posicao_id()`: fonte única do nonce (usada por `store.buy` e pela restauração).
- `criar_venda` (venda total) grava `posicaoReservada` (cópia da posição) no registro.
- `_restaurar_posicao(..., reservada=)`: sem posição no ticker, volta com o `posicaoId` da reservada; registro antigo sem snapshot ganha nonce novo. Mescla (recompra no meio) inalterada.
- CANCELAMENTO (decisão do Alex, 2026-12-14): restaura a posição reservada inteira — marcos, carimbos originais (mesma chave R8), marca D-13, abertaEm. Muda o off de propósito: antes o cancelamento apagava stop/alvo calado. O golden não cobre pending_orders.
- EXECUÇÃO (restaura → store.sell): só a identidade, histórico da venda no off inalterado.

## Aceite
- `server/tests/test_pendentes_identidade_posicao.py` (9 testes): compra pendente com posicaoId 12-hex + carimbos; cancelamento total devolve o mesmo posicaoId e a posição idêntica (marcos+carimbos, mesma chave R8); execução não ressuscita marcos; registro antigo → nonce; recompra no mesmo dia → chave R8 distinta; mescla preserva id da recompra.
- Golden `test_motor_off_equivalencia.py` intocado e verde.
- `bash scripts/executar.sh --testes` verde fora do sandbox.
