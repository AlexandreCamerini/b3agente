# Checklist do judge-opcoes (D-01)

Regras que o subagente `judge-opcoes` (`.claude/agents/judge-opcoes.md`)
confere em todo diff de mecânica de opções ou de ordens simuladas. Cada regra
tem um ID estável, a fonte que a decidiu, o dono no código e o teste que já a
prova hoje.

Montado em 2026-12-16 sobre a `main` em `cda880e`, a partir do código e dos
ADR-003, 005, 021 a 026 e 028, de `OPTIONS-GUARDRAILS.md`,
`OPTIONS-MODELS.md`, `docs/OPERACAO-motor-executor.md` e
`docs/AUDITORIA-disparo-ordens-2026-12-09.md`. Quando ADR e código divergem,
vale o código que tem decisão do Alex registrada no docstring ou no
DECISIONS.md, e a divergência fica em "Decisões em aberto".

**Formato das referências.** `server/app/<módulo>.py::<nome>` aponta uma
função, classe ou constante de topo; `server/tests/<arquivo>.py::<teste>`
aponta um teste; arquivo sem `::` aponta o arquivo todo. O guardião
`server/tests/test_judge_opcoes.py` falha se qualquer referência deste
arquivo deixar de existir. Mudou o nome no código, atualize aqui no mesmo PR.

## Quando o judge é obrigatório

| Arquivo tocado pelo diff | Modo |
|---|---|
| `server/app/store.py` (funções `*option*`, `*opcao*`, `abrir_*`, `fechar_*`, `liquidar_*`, `qty_livre`) | opções |
| `server/app/opcoes_*.py`, `server/app/estrutura_posicao.py`, `server/app/cartao_posicao.py` | opções |
| `server/app/options_*.py`, `server/app/put_*.py` | opções |
| rotas `/api/options/*` em `server/app/main.py` | opções |
| `web/src/opcoes/**`, ramos de opção de `web/src/persistence.js` e `web/src/finance.js` | opções |
| `server/app/store.py` (`buy`, `sell`, `venda_nucleo`, `set_position`), `server/app/setups.py` (marcos) | ordens |
| `server/app/agent.py` (ciclo, stop/alvo, teto, vencimento) | ordens (e opções se tocar `_avaliar_opcoes`) |
| `server/boris_engine/**`, `server/app/executor*.py`, `server/app/motor_insumos.py`, `server/app/frescor.py`, `server/app/pregao.py` | ordens |
| rotas `/api/position*`, `/api/buy`, `/api/sell`, `/api/cycle`, `/api/agent/*` em `server/app/main.py` | ordens |
| ramos de ordem de `web/src/persistence.js` (`deviceStore`) | ordens |

## Contrato B3 de referência

Fonte: página "Opções sobre Ações" da B3
(https://www.b3.com.br/pt_br/produtos-e-servicos/negociacao/renda-variavel/opcoes-sobre-acoes.htm),
lida em 2026-12-16. O que o simulador precisa respeitar:

- Vencimento mensal na 3ª sexta-feira do mês; sem pregão nesse dia, o pregão
  anterior. Dono no simulador: `server/boris_engine/calendario.py::vencimento_mensal`.
  Existem opções semanais na B3; o simulador não as modela (decisão em aberto).
- Estilo de exercício europeu ou americano, por série. O simulador nunca
  supõe o estilo: ele vem da fonte (regra OPC-EST-01).
- Exercício automático pela B3, no vencimento, de opção dentro do dinheiro
  (call: referência acima do strike; put: abaixo), salvo pedido contrário do
  titular. Liquidação física: titular compra (call) ou vende (put) o
  ativo-objeto pelo strike. O simulador NÃO simula entrega física; troca
  por liquidação financeira pelo intrínseco (regras OPC-VNC-*). Diff que
  introduza entrega de ações pelo strike contraria o ADR-023 D1/D2 e bloqueia
  sem ADR novo.
- Prêmio cotado em reais por unidade do ativo-objeto (fator de cotação 1 nas
  ações do catálogo). No simulador, `avg`, `stop` e `alvo` de opção são
  prêmio por ação e `qty` é em ações-equivalente (OPC-ID-03).
- A página não fixa tamanho de lote. O simulador opera em múltiplos de 100
  ações por contrato (OPC-LOT-01); mudar isso é decisão de produto.
- O simulador não deriva vencimento, strike, tipo ou estilo das letras do
  código de negociação: tudo vem da cadeia do provedor. Diff que passe a
  interpretar o ticker da opção precisa de teste contra o manual de códigos
  da B3.

## Regras

### Identidade e forma da posição

| ID | Regra | Fonte | Dono no código | Prova |
|---|---|---|---|---|
| OPC-ID-01 | Posição de opção mora em `optionPositions`, separada de `positions`; nunca se põe campo de opção em `positions`. | ADR-003 Decisão | `server/app/store.py::buy_option` | `server/tests/test_agent_options.py::test_buy_option_debita_caixa_e_cria_posicao` |
| OPC-ID-02 | Identidade é o `id` (contractSymbol); nas lastreadas, `id` + `side`. Cotação se resolve pela cadeia `(underlying, expiration)`. | ADR-003; ADR-023 D5 | `server/app/store.py::abrir_call_coberta`, `server/app/store.py::comprar_put_protecao` | `server/tests/test_opcoes_lastreadas_store.py::test_sell_option_sobre_put_lastreada_continua_funcionando` |
| OPC-ID-03 | `qty` em ações-equivalente; `avg`, `stop`, `alvo` são prêmio por ação, nunca preço do ativo-objeto. | ADR-003 shape | `server/app/store.py::set_option_position` | `server/tests/test_marcos_rotas.py` |
| OPC-ID-04 | Venda de opção tem função própria e não reusa `store.sell`; regra que vale nos dois stores muda nos dois (`deviceStore` em `web/src/persistence.js`). | ADR-003; CLAUDE.md paridade | `server/app/store.py::sell_option` | `web/tests/test_api_parity.mjs` |

### Estilo de exercício e dado de entrada

| ID | Regra | Fonte | Dono no código | Prova |
|---|---|---|---|---|
| OPC-EST-01 | Estilo de exercício vem só da fonte; contrato sem estilo é pulado, nunca recebe default. `estilo_exercicio` é NOT NULL em `put_suggestions`. | ADR-021 D2/D3 | `server/app/options_provider_mydata.py::_clean_contract`, `server/app/put_bridge.py::triar_put` | `server/tests/test_put_bridge_triagem.py::test_contrato_sem_estilo_de_exercicio_e_pulado`, `server/tests/test_put_suggestions.py::test_sem_estilo_exercicio_nao_grava` |
| DAD-01 | Cadeia degradada (`providerStatus != "ok"`) não liquida, não avalia stop/alvo e não abre posição; rota responde erro, nunca cadeia inventada. | ADR-023 D7; ADR-004; OPTIONS-GUARDRAILS | `server/app/agent.py::_avaliar_opcoes` | `server/tests/test_agent_options.py::test_ciclo_nao_age_sobre_cotacao_degradada`, `server/tests/test_vencimento_pos_fechamento.py::test_provedor_degradado_nao_liquida_mesmo_com_candle` |
| DAD-02 | Cotação de ação velha (acima de `MAX_IDADE_PADRAO_S`) ou de outro pregão não executa stop/alvo: o marco fica armado. | ADR-028 R1; fix do frescor 2026-12-15 | `server/app/frescor.py::avaliar`, `server/app/frescor.py::MAX_IDADE_PADRAO_S` | `server/tests/test_motor_insumos.py::test_cotacao_velha_nao_validado_nunca_recusa` |
| DAD-03 | Liquidez SEM MERCADO recusa (400) sempre; DIFÍCIL só com `aceitaLiquidezDificil is True`. | quick 260908-ldg | `server/app/options_quant.py::faixa_de_liquidez` | `server/tests/test_gate_liquidez_rotas.py::test_abrir_collar_sem_mercado_400_incondicional_mesmo_com_flag` |
| DAD-04 | Nenhum número de opção (prêmio, strike, quantidade, P&L, escolha de contrato) sai de LLM. A IA só narra lista já ranqueada pelo motor. | CLAUDE.md princípios 5 e 6; OPTIONS-GUARDRAILS | `server/app/curadoria_narrativa.py::narrar` | `server/tests/test_opcoes_curadoria_narrativa.py::test_narrar_recusa_lista_fora_de_ordem`, `server/tests/test_opcoes_curadoria_narrativa.py::test_ia_nunca_recebe_pool_nao_rankeado` |

### Vencimento

| ID | Regra | Fonte | Dono no código | Prova |
|---|---|---|---|---|
| OPC-VNC-01 | Intrínseco: call `max(0, S−K)`, put `max(0, K−S)`; ATM e OTM dão zero (perda total do prêmio). | ADR-005 D2 | `server/app/agent.py::intrinseco_opcao` | `server/tests/test_agent_options.py::test_intrinseco_call_otm_e_zero`, `server/tests/test_agent_options.py::test_intrinseco_put_itm_e_a_diferenca` |
| OPC-VNC-02 | Vencimento passado liquida; no próprio dia só a partir de `pregao.corte_vencimento` (fim do call + 60 min, 18:00 no verão americano e 19:00 no inverno); futuro não liquida. | ADR-005 adendo; decisão do Alex 2026-12-12 (docstring) | `server/app/agent.py::vencimento_liquidavel`, `server/app/pregao.py::corte_vencimento` | `server/tests/test_vencimento_pos_fechamento.py::test_vencimento_liquidavel`, `server/tests/test_vencimento_pos_fechamento.py::test_dia_do_vencimento_dentro_do_pregao_nao_liquida_lastreada` |
| OPC-VNC-03 | Referência é o fechamento diário do ativo-objeto na data do vencimento, nunca o `underlyingPrice` da cadeia. Sem esse candle, nada liquida e o Diário avisa uma vez por dia (fail-closed). | ADR-005 adendo | `server/app/agent.py::fechamento_do_dia`, `server/app/agent.py::_fechamento_vencimento` | `server/tests/test_vencimento_pos_fechamento.py::test_17h_usa_o_candle_e_nao_o_spot_da_cadeia`, `server/tests/test_vencimento_pos_fechamento.py::test_sem_candle_do_vencimento_nao_liquida_e_avisa_uma_vez` |
| OPC-VNC-04 | Liquidação grava `motivo="vencimento"` e `origem="sistema"`, roda com o Operador ligado ou desligado, nunca com preço negociado. | ADR-005 D1; ADR-012 | `server/app/store.py::close_option_vencida` | `server/tests/test_agent_options.py::test_close_option_vencida_pode_liquidar_a_zero` |
| OPC-VNC-05 | CALL coberta vencida: nunca entrega nem vende ações pelo strike. Recompra sintética: `cash -= qty×intrínseco`, `pnl = round((avg−intrínseco)×qty, 2)`, mesmo caminho para ITM e OTM, `qtyTravada` cai com piso 0. | ADR-023 D1/D2 | `server/app/store.py::liquidar_lastreada_vencida` | `server/tests/test_opcoes_lastreadas_vencimento.py::test_liquidar_call_coberta_itm_debita_intrinseco_e_nao_toca_acoes`, `server/tests/test_opcoes_lastreadas_vencimento.py::test_liquidar_call_coberta_otm_debita_zero_premio_fica_com_vendedor` |
| OPC-VNC-06 | A fórmula do intrínseco existe em dois lugares (`agent.intrinseco_opcao` e `store.liquidar_lastreada_vencida`, que não pode importar `agent`). Mudar uma sem a outra bloqueia. | docstring de `liquidar_lastreada_vencida` | `server/app/agent.py::intrinseco_opcao`, `server/app/store.py::liquidar_lastreada_vencida` | `server/tests/test_agent_options.py`, `server/tests/test_opcoes_lastreadas_vencimento.py` |
| OPC-VNC-07 | Posição sem `lastro` não entra em `liquidar_lastreada_vencida` (ValueError); vai para `close_option_vencida`. | ADR-023 D2/D5 | `server/app/store.py::liquidar_lastreada_vencida` | `server/tests/test_opcoes_lastreadas_vencimento.py` |

### Prêmio, caixa e lastro

| ID | Regra | Fonte | Dono no código | Prova |
|---|---|---|---|---|
| OPC-CX-01 | Comprar opção debita `qty×prêmio`; vender para abrir CALL coberta credita; recomprar debita com `pnl=(avg−preço)×qty`; vender opção comprada credita com `pnl=(preço−avg)×qty`. | ADR-003; ADR-023 | `server/app/store.py::buy_option`, `server/app/store.py::abrir_call_coberta`, `server/app/store.py::fechar_call_coberta`, `server/app/store.py::sell_option` | `server/tests/test_opcoes_lastreadas_store.py::test_abrir_call_coberta_credita_premio_cria_lastro_trava_acoes`, `server/tests/test_opcoes_lastreadas_store.py::test_fechar_call_coberta_por_preco_maior_devolve_pnl_negativo` |
| OPC-LAS-01 | Só duas operações lastreadas: CALL coberta e PUT de proteção, ambas exigindo posição real do ativo. CALL coberta exige `qty_livre ≥ contratos×100`; PUT de proteção exige caixa e nunca trava ações. Venda de PUT não tem rota de execução. | ADR-023 D1/D3 | `server/app/store.py::abrir_call_coberta`, `server/app/store.py::comprar_put_protecao` | `server/tests/test_opcoes_lastreadas_store.py::test_abrir_call_coberta_sem_lastro_livre_e_recusada`, `server/tests/test_opcoes_lastreadas_store.py::test_comprar_put_protecao_caixa_insuficiente_e_recusada`, `server/tests/test_options_mcp_proposta_execucao.py::test_sell_put_nao_executavel_venda_put` |
| OPC-LAS-02 | `qty − qtyTravada` só se calcula em `store.qty_livre` (no front, só em `web/src/finance.js`); nunca negativo. | ADR-023 D3 | `server/app/store.py::qty_livre` | `server/tests/test_lastro_trava.py::test_qty_livre_nunca_negativo` |
| OPC-DESC-01 | Opção a descoberto só abre com `permitirOpcaoADescoberto` verdadeiro (chave ausente = desligado). `sell_option` nunca recebe esse gate. | Fase 29 SC-4 | `server/app/store.py::MOTIVO_DESCOBERTO_DESLIGADO` | `server/tests/test_opcao_descoberto_gate.py::test_config_sem_a_chave_e_tratado_como_desligado`, `server/tests/test_opcao_descoberto_gate.py::test_corpo_de_sell_option_nao_menciona_o_flag`, `server/tests/test_opcao_descoberto_gate.py::test_sell_option_com_flag_desligado_executa` |
| OPC-LOT-01 | Contrato = 100 ações. Lastreada e collar recusam `contratos < 1`; o Analisar recusa lote que não seja múltiplo de 100. | ADR-023; quick 260923-ndy | `server/app/options_mcp_api.py::MOTIVO_EXEC_LOTE_CENTENA` | `server/tests/test_options_mcp_proposta_execucao.py::test_lote_150_nao_arredonda_nao_executavel_lote_centena`, `server/tests/test_opcoes_collar_execucao.py::test_abrir_collar_contratos_menor_que_1_levanta_value_error` |

### Seleção, payoff e collar

| ID | Regra | Fonte | Dono no código | Prova |
|---|---|---|---|---|
| OPC-SEL-01 | Seleção de contrato passa por `rastrear`; prazo elegível é vencimento futuro com pelo menos 1 dia (hoje, vencido ou `None` ficam fora; `None` nunca vira 0). | ADR-024 D1/D2; ADR-023 nota 2026-10-06 | `server/app/opcoes_motor.py::rastrear`, `server/app/opcoes_lastreadas.py::prazo_elegivel` | `server/tests/test_options_provider_mydata.py::test_vencimento_igual_a_hoje_nao_e_escolhido_futuro_estrito` |
| OPC-FRT-01 | `opcoes_motor` é puro (sem rede, sem relógio) e as assinaturas `rastrear(cadeia, filtros)` e `avaliar(pernas)` estão congeladas. | ADR-024 | `server/app/opcoes_motor.py::avaliar` | `server/tests/test_opcoes_fronteira.py` |
| OPC-PAY-01 | Payoff por ação: compra +1, venda −1; `custo_liquido > 0` é débito, `< 0` é crédito; perna ACAO vale o preço; pernas com vencimentos diferentes não geram curva. | ADR-024; ADR-025 D1 | `server/app/opcoes_payoff.py::custo_liquido`, `server/app/opcoes_payoff.py::perfil_da_estrutura` | `server/tests/test_opcoes_payoff.py::test_custo_liquido_call_vendida_seca_e_credito`, `server/tests/test_opcoes_payoff.py::test_perfil_collar_travado_dos_dois_lados`, `server/tests/test_opcoes_payoff.py::test_perfil_vencimentos_divergentes_degrada_sem_curva` |
| OPC-PAY-02 | Estrutura avaliada inclui a perna de ação ao SPOT (nunca ao preço médio); `estrutura` (risco) e `caixa` (dinheiro) nunca se misturam. Marcação: perna vendida no ask, comprada no bid, fallback no último; side desconhecido não vira compra. | ADR-025 D1 | `server/app/opcoes_motor.py::perna_de_acao`, `server/app/estrutura_posicao.py::_marcar` | `server/tests/test_estrutura_posicao.py::test_collar_ugpa3_pernas_marcacao_e_resultado`, `server/tests/test_estrutura_posicao.py::test_wr04_side_desconhecido_nao_vira_compra` |
| OPC-MP-01 | Collar só abre por `/api/options/lastreada/abrir-collar`; `/abrir` recusa (400) corpo com mais de uma perna, declarado ou não. | ADR-025 D5; ADR-026 D1 | `server/app/main.py::options_lastreada_abrir`, `server/app/main.py::options_lastreada_abrir_collar` | `server/tests/test_opcoes_lastreadas_rotas.py::test_abrir_recusa_pernasContratos_de_duas_entradas_mesmo_sem_declarar_tipo` |
| OPC-MP-02 | O aceite re-deriva a proposta no servidor; prêmio e quantidade executados vêm da proposta re-derivada, nunca do corpo. Divergência ou proposta não mais oferecida: 409; corpo malformado: 400. | ADR-026 D2/D4 | `server/app/main.py::options_lastreada_abrir_collar` | `server/tests/test_opcoes_collar_rota.py` |
| OPC-MP-03 | Tudo-ou-nada do collar: as duas pernas validadas sob um único `ORDER_LOCK` antes de qualquer escrita; nunca compõe `abrir_call_coberta` + `comprar_put_protecao`. Porta de caixa usa o custo líquido `qty×(put−call)`; collar de crédito nunca é barrado por caixa. | ADR-026 D3/D5 | `server/app/store.py::abrir_collar`, `server/app/store.py::ORDER_LOCK` | `server/tests/test_opcoes_collar_execucao.py::test_abrir_collar_valida_tudo_antes_de_qualquer_kv_set`, `server/tests/test_opcoes_collar_execucao.py::test_abrir_collar_nao_compoe_as_funcoes_single_leg`, `server/tests/test_opcoes_collar_execucao.py::test_abrir_collar_rejeicao_de_caixa_nao_move_nada` |

### Sugestão de PUT (ponte e ciclo de vida)

| ID | Regra | Fonte | Dono no código | Prova |
|---|---|---|---|---|
| PUT-01 | Sugestão vai para `put_suggestions` (só `option_type='put'`, sem quantidade, margem nem lado), nunca para o `signal_ledger`. | ADR-021 D1/D2 | `server/app/put_suggestions.py` | `server/tests/test_put_suggestions.py` |
| PUT-02 | A ponte chama só `options_provider.get_options()`, em sequência, com teto `MAX_TICKERS_DIA`. | ADR-021 D3/D4 | `server/app/put_bridge.py::MAX_TICKERS_DIA` | `server/tests/test_put_bridge_diario.py::test_consulta_e_sequencial_nunca_concorrente` |
| PUT-03 | Toda mudança de estado passa por `transicionar()`, que recusa destino fora de `TRANSICOES`. | ADR-022 D2 | `server/app/put_suggestions.py::transicionar`, `server/app/put_suggestions.py::TRANSICOES` | `server/tests/test_put_suggestions.py` |
| PUT-04 | O ciclo de vida nunca chama `buy_option`/`sell_option`/`close_option_vencida`, nunca multiplica por lote, e sem candle grava pendência em vez de inventar valor. | ADR-022 D1/D4 | `server/app/put_lifecycle.py` | `server/tests/test_put_lifecycle_sem_carteira.py` |

### Ordens: stop, alvo, teto e motor executor

| ID | Regra | Fonte | Dono no código | Prova |
|---|---|---|---|---|
| ORD-01 | Stop e alvo nunca são vetados por parecer (R:R, `operar: false`); o alvo da posição aberta vira parecer em texto. | CLAUDE.md guardrail | `server/app/setups.py::marcos_da_posicao` | `server/tests/test_marcos_plano.py::test_posicao_com_teto_proximo_devolve_marcos_com_parecer`, `server/tests/test_pipeline_n2_n3.py::test_ui_do_stop_alvo_nunca_bloqueia_o_aplicar_pelo_parecer` |
| ORD-02 | Geometria impossível de posição comprada (valor ≤ 0, stop ≥ alvo, stop ≥ cotação, alvo ≤ cotação, alvo ≤ preço médio) é recusada no motor com motivo PT-BR (400), no servidor e no `deviceStore`. | Fase 50 D-11/D-12 | `server/app/setups.py::validar_marcos` | `server/tests/test_marcos_plano.py::test_validar_marcos`, `server/tests/test_marcos_rotas.py::test_put_recusa_geometria_do_iphone_com_400` |
| ORD-03 | Com `B3_MOTOR_EXECUTOR=on`, marco alterado do lado errado contra cotação válida em cache dá 422 (`R4-LADO-ERRADO`); sem cotação válida grava como não validado e revalida no 1º ciclo válido. | Fase 53 gate 53-13; ADR-028 R4 | `server/app/motor_insumos.py::validar_ao_salvar`, `server/app/executor_estado.py::revalidar_nao_validado`, `server/boris_engine/regras.py::validar_ordem_ao_salvar` | `server/tests/test_motor_insumos.py::test_stop_lado_errado_422`, `server/tests/test_motor_rotas_on.py::test_put_on_lado_errado_422` |
| ORD-04 | Marcos gravados (stop, alvo, entrada) saem só de `marcos_do_plano` / `marcos_da_posicao`; a IA explica, não escolhe o número. | Fase 50 | `server/app/setups.py::marcos_do_plano`, `server/app/setups.py::marcos_da_posicao` | `server/tests/test_marcos_plano.py::test_marcos_do_plano` |
| ORD-05 | Execução tudo-ou-nada: ordem executa 100% ou é rejeitada inteira; fill parcial não existe no modelo de dados. | CLAUDE.md C-14; ADR-028 §3 | `server/app/store.py::venda_nucleo` | `server/tests/test_motor_off_equivalencia.py` |
| ORD-06 | Na execução, a revalidação confere geometria, perseguição e R:R mínimo (`RR_MIN`). | Fase 50 | `server/app/setups.py::revalidar_na_execucao`, `server/app/skill_ref.py::RR_MIN` | `server/tests/test_marcos_plano.py::test_revalidar_na_execucao` |
| ORD-07 | `boris_engine` é puro (só stdlib, sem I/O, sem relógio global, sem importar `app`); toda mudança de regra sobe `VERSAO_MOTOR`. | ADR-028 §2 | `server/boris_engine/decidir.py::decidir`, `server/boris_engine/tipos.py::VERSAO_MOTOR` | `server/tests/engine/test_engine_pureza.py` |
| ORD-08 | Preço de execução: stop de venda a `min(gatilho, último)`; alvo no limite, nunca melhor que o mercado; uma execução por (ordem, pregão, regra), chave sem timestamp do tick. | ADR-028 §2 D-04, R8 | `server/boris_engine/regras.py::avaliar_continuo`, `server/boris_engine/idempotencia.py::chave_idempotencia` | `server/tests/engine/test_engine_decidir.py` |
| ORD-09 | Em `on`, `executor.aplicar` é a única escrita de venda de stop/alvo; a sombra nunca vende; `off` é equivalente ao legado; executor e sombra não fazem requisição nova à brapi ou ao Yahoo. | ADR-028 §8.2; OPERACAO-motor-executor | `server/app/executor.py::aplicar`, `server/app/executor.py::sombra` | `server/tests/test_motor_off_equivalencia.py` |
| LIM-01 | Teto `maxOpsDia` (padrão 3, faixa 1–20) e `maxValorOp` (0 = sem teto) barram também stop/alvo, com registro e push "marco atingido, não executado"; o vencimento não checa o teto mas o consome. | AUDITORIA-disparo M5; quick 261211-nex | `server/app/agent.py::_ops_today`, `server/app/agent.py::_bump_ops` | `server/tests/test_agent_options.py::test_teto_diario_bloqueia_execucao_de_opcao`, `server/tests/test_vencimento_pos_fechamento.py::test_vencimento_segue_consumindo_o_teto_como_antes` |

## Decisões em aberto (o judge não decide)

Diff que resolve uma destas sem ADR ou registro em DECISIONS.md no próprio
PR leva `[bloqueia]`. Diff que só convive com elas leva `[ressalva]` quando a
toca.

1. ATRIBUIÇÃO na R7 do ADR-028 (entrega pelo strike) contra a recompra
   sintética do ADR-023 D1/D2; aguarda o juiz da Fase 3.
2. Corte do vencimento: ADR-005 adendo fala 18:00 fixo; o código usa
   `pregao.corte_vencimento` (18:00 ou 19:00) por decisão do Alex de
   2026-12-12. O ADR ainda não foi atualizado.
3. Referência sem candle do vencimento: produção é fail-closed; a B3 usaria o
   último fechamento com negócio. Pendente da Fase 3.
4. Teto no vencimento (`_bump_ops`) e teto barrando stop/alvo (A-07 / M5):
   decisão D2 pendente.
5. ADR-028 segue com status "Proposto"; o motor da Fase 53 roda atrás de
   `B3_MOTOR_EXECUTOR` (padrão `off`).
6. Estilo por série, opções semanais e ramo de vencimento no `deviceStore`
   (ADR-005 exige; ADR-028 §8.1 abre exceção de paridade).

## Lacunas conhecidas no código (não são regra, são alvo)

Achadas ao montar este checklist em 2026-12-16; nenhuma foi corrigida aqui.
Diff que piora uma delas leva `[bloqueia]`; diff que encosta nela sem
corrigir leva `[ressalva]`.

- `store.buy_option` não checa caixa nem toma `ORDER_LOCK`; a checagem fica
  na rota, fora da trava. Duas compras concorrentes podem deixar caixa
  negativo.
- `sell_option`, `fechar_call_coberta` e `liquidar_lastreada_vencida` filtram
  por `id` sem `side`: mesmo contrato como legado e como lastreada seria
  removido junto. Sem teste para esse caso.
- `set_option_position` só exige marcos numéricos positivos: stop ≥ alvo de
  opção passa, e aceita escrever em posição lastreada que o agente ignora.
- `abrir_collar` valida antes de escrever, mas faz quatro `kv_set` com commit
  cada, sem transação: falha no meio deixa estado parcial.
- `/api/options/buy` (a descoberto) não tem o gate de liquidez nem o 403 de
  Modo Estudo que a rota lastreada tem.
- `int(contratos)` nas rotas lastreadas trunca fração (1,5 vira 1) sem
  recusar.
