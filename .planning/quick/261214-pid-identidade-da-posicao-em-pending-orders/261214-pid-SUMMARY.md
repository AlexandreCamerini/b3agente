---
quick_id: 261214-pid
status: complete
commits: [66d8cbb8]
---
# 261214-pid — identidade da posição em pending_orders

- Premissa corrigida: compra pendente executada já passava por `store.buy` (posicaoId + carimbos). O furo era `_restaurar_posicao` (venda pendente TOTAL, cancelada ou executada): posição voltava anônima (`legado`/`sem-carimbo` na chave R8) e, no cancelamento, sem stop/alvo.
- `store.novo_posicao_id()` (fonte única do nonce); `criar_venda` guarda `posicaoReservada` na venda total; cancelamento restaura a posição inteira (marcos, carimbos originais, mesma chave R8 — decisão do Alex 2026-12-14); execução restaura só a identidade; registro antigo sem snapshot ganha nonce novo.
- Mudança deliberada no off: cancelar venda pendente total não apaga mais stop/alvo. Golden `test_motor_off_equivalencia.py` intocado e verde (não cobre pending_orders).
- Testes: `server/tests/test_pendentes_identidade_posicao.py` (9). Vermelho confirmado no código antigo (2 falhas de identidade; compra/R8 já passavam = guarda de regressão).
- Suíte canônica fora do sandbox (2026-12-14): 5483 passed, 8 skipped, 3 xfailed; 245/245 `.mjs` OK.
- Limitações: restaurar no cancelamento um stop já cruzado durante a reserva deixa o motor agir no próximo ciclo pela regra normal (piso de armação no on). `abertaEm` original só volta no cancelamento. Não pushado nem deployado.
