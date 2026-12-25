---
title: deviceStore.sell aceita preço inválido que o servidor recusa (paridade ORD-05)
date: 2026-12-16
priority: medium
---

# Paridade de preço inválido na venda: deviceStore × servidor

Achado pelo judge de opções (D-01, PR #80) ao validar o diff real f6aa16b
(WR-03, "venda_nucleo recusa preço inválido"). Conferido na `main` cda880e
em 2026-12-16.

## O que é

- Servidor: `store.venda_nucleo` (`server/app/store.py`) recusa preço que não
  seja número finito maior que zero, com `ValueError`, sem tocar estado. Teste:
  `server/tests/test_motor_executor_aplicar.py::test_venda_nucleo_recusa_preco_invalido_sem_tocar_estado`.
- Aparelho: `deviceStore.sell` (`web/src/persistence.js`) pega o preço por
  `priceOf`, que só recusa `null`/`undefined`. Preço 0, negativo, `NaN` ou
  `Infinity` passa: cash, pnl e histórico ficam errados ou viram `NaN`.
- Quebra a regra de paridade obrigatória `deviceStore` ↔ `serverStore`
  (ORD-05 em `docs/judge/checklist-opcoes.md`, depois do PR #80).

## O que fazer

1. Em `deviceStore.sell`, recusar preço não finito ou ≤ 0 com a mesma frase do
   servidor, registrando a rejeição por `_registrarRejeicaoLocal` antes do
   `throw` (mesmo padrão das rejeições "Sem posicao" e "travadas").
2. Verificar se `deviceStore.buy` e os outros usos de `priceOf` têm a mesma
   lacuna (compra, e o `executor`/`pending_orders` do lado do servidor, que o
   judge marcou como ressalva: NaN/inf pode fazer a ordem sumir sem registro).
3. Teste no web cobrindo 0, negativo, NaN e Infinity, e conferir que nada muda
   em cash, posições e histórico além da rejeição registrada.
4. Rodar o judge `judge-opcoes` no diff da correção.

Fora do escopo do D-01: só registro, sem correção neste item.
