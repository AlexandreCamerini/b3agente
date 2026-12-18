# Auditoria: read-modify-write de positions/cash/history fora de ORDER_LOCK/transacao (2026-12-18)

Origem: IN-02 de `.planning/phases/53-motor-de-decisao-integracao/53-REVIEW.md`.
Método: leitura estática de `server/app/*.py` (grep de `kv_set` nas chaves `positions`, `cash`, `history`, `optionPositions` e dos chamadores) + teste de caracterização `server/tests/test_marco_igual_e_order_lock.py`.
Premissa de concorrência: handlers `async def` e o scheduler rodam no event loop (um por vez, sem `await` dentro dos mutadores síncronos); rotas `def` e `run_in_threadpool` rodam em threads com conexão SQLite própria (`db._ThreadLocalConnection`). Lost update só existe entre (a) thread do pool x event loop ou (b) thread x thread. `ORDER_LOCK` (RLock único, `store.py:~36`) é a trava da casa; o executor (`executor.py:97-147`) segura ORDER_LOCK e depois `BEGIN IMMEDIATE`, nunca o inverso (único uso de `db.transacao`), então tomar ORDER_LOCK dentro dos mutadores não cria inversão de ordem.

## Já protegidos (sem ação)

| Mutador | Local | Proteção |
|---|---|---|
| `/api/buy` (pregão) / `/api/sell` (pregão) | `main.py` ~3081 / ~3197 | `with store.ORDER_LOCK` envolvendo checagem + `store.buy`/`sell` |
| `pending_orders.criar_compra/criar_venda/cancelar/executar_pendentes` | `pending_orders.py:104,154,244,315,342,430` | `ORDER_LOCK` |
| Compras/vendas de opção lastreada (`abrir_call_coberta`, `fechar_*`, put/collar, vencimento lastreado) | `store.py` ~1423-1900 | `with ORDER_LOCK` no corpo |
| `executor.aplicar` | `executor.py:97-147` | ORDER_LOCK + BEGIN IMMEDIATE |

## Corrigidos neste commit (trivial, baixo risco: trava reentrante dentro do próprio mutador)

Decorador `store._sob_order_lock` (RLock reentrante, corpo síncrono, sem rede/await).

| Mutador | Local (após o commit) | Risco antes | Teste |
|---|---|---|---|
| `store.set_position` (PUT `/api/position` legado e `_position_on`; trailing/alvo dinâmico/stopInicial do agente `agent.py:1629,1655,1683`) | `store.py:~783` | Lê `positions` fora da trava e regrava o blob: uma venda do executor/`/api/sell` entre leitura e escrita é desfeita (posição vendida reaparece). Perda de venda = dinheiro simulado divergente de `cash` | `test_set_position_grava_sob_order_lock` |
| `store.atualizar_marca_nao_validado` (revalidação D-13: `executor_estado.py:548,557`, `agent.py:1477`) | `store.py:~752` | Mesma classe: regrava `positions` inteiro com posição possivelmente vendida | `test_atualizar_marca_registrar_rejeicao_sob_order_lock` |
| `store.set_option_position` (`agent.py:910`) | `store.py:~1337` | RMW de `optionPositions` fora da trava (stop de opção sobrescrevendo venda concorrente) | `test_opcoes_set_e_sell_sob_order_lock` |
| `store.registrar_rejeicao` | `store.py:~1230` | RMW de `history` (insert + poda): perde entrada de COMPRA/VENDA executada gravada em paralelo | idem |
| `store.sell_option` e `close_option_vencida` (que a chama) (`agent.py:890`) | `store.py:~1353` | RMW de `optionPositions`+`cash`+`history` sem trava: venda manual de opção x vencimento do agente podem creditar o caixa duas vezes ou perder histórico | idem |

## Não corrigidos (só relatório)

| # | Mutador | Local | Risco | Correção proposta |
|---|---|---|---|---|
| 1 | `store.buy` (caminho do agente `agent.py:1088`; fora do pregão `/api/buy` não passa por aqui) | `store.py:1056-1139` (`kv_set` positions/cash/history em ~1137) | Alto em tese: o ciclo do agente (event loop) compra sem trava enquanto uma rota de thread (`/api/sell`, pendente, `reset`) escreve cash/positions. Lost update de `cash` = double-spend. O comentário em `agent.py:~1836` decidiu NÃO segurar a trava através de `await` de cotação, o que continua correto; mas `store.buy` em si é síncrono e curto | Aplicar `@_sob_order_lock` em `buy`/`sell` (RLock; `/api/buy` e pendentes já reentram). Fora do escopo "trivial" porque `buy` é caminho de dinheiro, é chamado de dentro de `executor`/`pending_orders` e merece teste de concorrência dedicado e rodada do golden `test_motor_off_equivalencia.py` |
| 2 | `store.sell` (agente `agent.py:1818`, pendentes) | `store.py:1181-1228` | Idem; o agente já tolera `pnl is None` (venda perdida), mas `cash`/`history` podem ser sobrescritos | Mesmo decorador do item 1 |
| 3 | `store.buy_option` | `store.py:1275-1335` | RMW `optionPositions`+`cash`+`history` sem trava. O comentário no corpo (Fase 29) documenta decisão deliberada de não travar por causa do gate booleano, mas isso não cobre o RMW de `cash`/`optionPositions` | Reavaliar a decisão: trava reentrante não muda a semântica do gate. Revisar com test_opcao_descoberto_gate (guardião por source assertion) |
| 4 | `store.reset_portfolio` (`/api/reset`, `main.py:1880`) | `store.py:411-420` | Quatro `kv_set` sequenciais sem trava nem transação: ordem do agente/executor entre eles deixa estado misto (cash zerado com posições antigas) | `with ORDER_LOCK` + transação única |
| 5 | `store.migrar_carteira_demo` (login/boot) | `store.py:175-185` | RMW de positions/history sem trava; só atinge assinatura de carteira demo (conta nova), risco baixo | `with ORDER_LOCK` |
| 6 | `store.put` / `seed_from` (sync, `store.py:207,2074`) | `store.py` | Substituição de seção inteira (incl. `cash`/`positions`/`history`) sem trava; perde qualquer escrita concorrente | Restringir a escopo vazio/primeira carga e travar; ou rejeitar seção de carteira quando já existe |
| 7 | `pending_orders.py:137,253,357,376` | dentro de `with ORDER_LOCK` (linhas 104/244/342) | Protegidos; listado porque a grep inicial os acusa | Nenhuma |

Observação sobre `_position_on` (`main.py:~3325`): é síncrona e chamada do handler `async`, logo roda no event loop; contra threads do pool ela só está segura agora porque `set_position` passou a segurar ORDER_LOCK.

## Verificação

- `pytest tests/test_marco_igual_e_order_lock.py` (novo, 8 casos), `test_marcos_rotas.py`, `test_marcos_gravacao_store.py`, `test_motor_*.py` (incluindo `test_motor_off_equivalencia.py`, golden intocado), `test_store_now_str_brt.py`, `test_opcoes_lastreadas_store.py` e os 13 arquivos que citam os mutadores alterados.
- Teste de caracterização: monkeypatch de `db.kv_set` registra `store.ORDER_LOCK._is_owned()` em cada escrita dos mutadores acima.
