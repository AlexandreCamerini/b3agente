# Quick 261212-men — Grade horária da B3 por data (SUMMARY)

Branch `claude/grade-b3-inverno`, base 6643dc9e. Só backend. SERVER_BUILD_ID = F10-20261212-01.

## Commits
- 31270f9c fix(pregao): grade da B3 por data, inverno americano até 17:55
- 921ad0cb fix(janelas): pós-fechamento relativo ao fim do call do dia
- 1ced9cd6 fix(brapi): janela do orçamento pela grade do dia
- a7f5ead1 docs: DECISIONS.md e SERVER_BUILD_ID (inclui gate_grade_legada.py)

## O que mudou
- `pregao.grade(d)`: tabela de vigências (verão 09/03–02/11/2026, OC 005/2026-PRE; inverno 03/11/2026–14/03/2027, OC 055/2026-VNC) + envelope seguro `a_confirmar` + env `B3_GRADE_VIGENCIAS`. `apos_fim_call`, `agora_brt`, `CORTE_VENCIMENTO_DIA=(18,0)`. `in_market_hours` pela grade do dia, aware convertido para BRT.
- snapshot_diario, dia_na_bolsa, brapi_budget, status do agente e `/api/market/status` (campo aditivo `regime`) leem a grade do dia. Constantes legado de verão ficam só atribuídas (gate AST imprime ok).
- Projeção mensal da brapi: 28500 s (pior caso); intervalo mínimo seguro 2895 s.

## TDD (RED observado)
- Task 1: `pytest tests/test_pregao_grade_por_data.py` antes de implementar: 22 failed, 7 passed. Depois: 29 passed.
- Task 2: com `app/` revertido, `test_janelas_pos_fechamento_inverno.py`: 15 failed, 8 passed. Depois verde.
- Task 3: brapi: 4 failed, 19 passed antes; depois 47 passed (com test_brapi_budget).

## Testes (saída real)
- Lista do pedido com `-x` (calendario, execucao_fora_pregao, agent_options, lastreadas_vencimento, fuso, vencimento_pos_fechamento, brapi_budget, fase5_rejeicao_rotas, dia_na_bolsa_job, snapshot_diario*, + os 2 novos): 312 passed.
- Varredura de datas fora de vigência (test_options_mcp_api, opcoes_dsl, agent, fase5, signal_ledger_scheduler, ordens_pendentes_scheduler, rotas_fase4, marcos_agente, opcoes_lastreadas_rotas, kill_switch_duracao, push_payload, proveniencia, owner, + health_laco, rota_api_inexistente, ordens_pendentes_rotas, execucao_fora_pregao_rotas, dia_na_bolsa_push/rotas/config): 527 passed em 10m57s; mais 118 passed numa segunda rodada.
- `node web/tests/test_execucao_fora_pregao.mjs` e `test_notif_pregao.mjs`: todos passaram. `web/src` não tocado (sem vite build, sem bump.sh).
- `gate_grade_legada.py`: ok.
- Observação: `test_opcoes_lastreadas_rotas.py` tenta rede (Yahoo/brapi) e fica lento no sandbox; idem na base 6643dc9e (pré-existente, não é da grade).

## Guardiões reconciliados (nota 2026-12-12, nada apagado)
- test_ordens_pendentes_rotas: `_CHAVES_STATUS` 7 -> 8 (`regime`).
- test_snapshot_diario: j16 passam `now` de verão; j25 fixa `sd._agora` em HOJE.
- test_brapi_budget: projeção recalculada (28500 s; 129675/131235/2895); docstring da janela.
- test_pregao_calendario: nota de que as fronteiras são de verão.

## Desvios
- RED e implementação de cada tarefa foram commitados juntos (teste+fix no mesmo commit), não em `test(...)` separado.
- Os testes de brapi da Task 3 foram retirados do commit da Task 2 e entraram no commit da Task 3 para não deixar commit vermelho.
- Adicionado `regime` em `/api/market/status` (previsto no plano) e atualizado o guardião de 7 chaves.

## Limitações conhecidas (riscos do plano)
1. Vencimento às 18:00 no inverno = fim do call, sem a folga de 1h do verão; Yahoo atrasa ~15 min, candle diário pode ser parcial. Opção: fim do call + 60.
2. Textos "17:15" em `skill_ref.py` (`convite_pergunta`, `config_rotulo`) e `web/src/copy.js` prometem horário errado no inverno (resumo ~18:20); exige front + paridade + bump.sh.
3. Comentário em `web/src/persistence.js:2322` ainda diz "16:55" (valor 18:00 está certo).
4. Quarta-feira de Cinzas (abertura 13:00) não modelada; próxima em 10/02/2027.
5. Verão de 2027 não confirmado: de 15/03/2027 vale o envelope até haver ofício (`_VIGENCIAS` ou `B3_GRADE_VIGENCIAS`).
6. Overrides `B3_SNAPSHOT_DIARIO_HHMM`/`B3_DIA_NA_BOLSA_HHMM` são absolutos; override de verão no Railway passa a ser ignorado no inverno. Conferir no Railway.
7. `candles.BARS_PER_SESSION` supõe ~7h; aproximação, não decide execução.

## Validar localmente
`curl localhost:8787/api/market/status` num dia útil de inverno: `fechamento "17:55"`, `regime "inverno_eua"`. Nos testes, relógio fixado via `pregao.agora_brt` / datas fixas.

## Suíte canônica
`bash scripts/executar.sh --testes` fica para o orquestrador, fora do sandbox.

## Revisão pós-execução (2026-12-12)

Achados da revisão corrigidos com TDD, um commit por achado (`fix(261212-men): <id> ...`). Nenhum guardião apagado; os atualizados levam nota datada 2026-12-12. A duplicata TESTES-06 era um teste criado nesta mesma quick (removido, com ponteiro para o original).

| Achado | Correção |
|---|---|
| REGRA-01 | `timing.avaliar(..., agora=)` mede a idade da barra de hoje; >= 60 min vira `sem_dado` + `barraAtrasada`/`idadeBarraMin`, com ressalva de idade real (não o "~15 min") e frase `barra_atrasada` em `skill_ref.TIMING`. Sem mudança em `web/src` (o badge cai no `sem_dado` genérico). Testes de `montar`/`timing_watch` que dependiam do relógio real foram fixados. Premissa (corte do Yahoo às 16:55/17:00) segue sem confirmação ao vivo. |
| REGRA-02 / CONSUMIDORES-01 | Convite e rótulo da Config sem hora fixa ("logo após o fechamento"), em `skill_ref.py` e `web/src/copy.js`. `bump.sh F10-20261212-01` (web), `vite build` ok. Requer `publicar-web.sh` para o front. |
| REGRA-03 | `pregao.avisar_grade_a_confirmar()` (obslog warn, 1x por dia de pregão, chamado no heartbeat do laço) e `gradeAConfirmar` em `/api/health`. Guardião de expiração por data NÃO criado: seria bomba-relógio na suíte. Linha de inverno 2027/28 em `_VIGENCIAS` segue pendente do ofício (próximo ponto: antes de 08/11/2027). |
| REGRA-04 | `pregao.grade(d)` devolve abertura 13:00 na Quarta-feira de Cinzas (Páscoa − 46); teste em 10/02/2027. |
| CONSUMIDORES-02 | `radar_daily.ultimo_fechamento` usa `pregao.apos_fim_call(d, 60)`: 18:00 verão, 19:00 inverno. `FECHAMENTO_H` ficou como legado. |
| TESTES-01..04 | Testes de inverno para `payload_para.atrasado`, `maybe_run` (espera do snapshot), `agent.status_snapshot` (comportamento, não grep) e `agent.in_market_hours`/ciclo com stop às 17:30 e 17:55. Mutações revertidas confirmadas como vermelhas (01, 02, 03, 04). |
| TESTES-05 | `injetar_relogio` fixa também `pregao.agora_brt`; teste do status com `abrir_pregao`. |
| TESTES-06 | Comentário histórico marcado; duplicata de vencimento removida. |

Validação: 439 testes dos arquivos tocados + guardiões da grade passam (pytest, sem rede); `gate_grade_legada.py` ok; `web/tests/test_copy_theme.mjs` e `test_timing_ui.mjs` ok. Suíte canônica completa segue para o orquestrador.
