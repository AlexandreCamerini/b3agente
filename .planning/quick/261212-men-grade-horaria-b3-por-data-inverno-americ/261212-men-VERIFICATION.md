---
phase: quick-261212-men
verified: 2026-12-12T00:00:00Z
status: human_needed
score: 8/8 must-haves verified
human_verification:
  - test: "Confirmar escopo web: a quick tocou web/src/copy.js (convite/rotulo sem 17:15) e web/src/version.js (BUILD_ID F10-20261212-01), contra o PLAN (so backend)"
    expected: "Alex aceita e roda scripts/bump.sh + publicar-web.sh (server/web_dist NAO foi rebuildado; o texto novo so chega ao usuario apos publicar)"
    why_human: "Decisao de publicacao/escopo; web_dist nao contem o texto novo"
  - test: "Conferir no Railway overrides B3_SNAPSHOT_DIARIO_HHMM / B3_DIA_NA_BOLSA_HHMM de verao e adicionar vigencia 2027 (B3_GRADE_VIGENCIAS) quando sair o oficio"
    expected: "Sem override de verao ignorado no inverno; envelope seguro a partir de 15/03/2027"
    why_human: "Ambiente sem acesso aos envs"
---

# Quick 261212-men: Verification

Goal: grade B3 por data (inverno ate 17:55), consumidores pela grade do dia, janelas pos-fechamento deslocadas, corte vencimento 18:00 e push 20h intactos, SERVER_BUILD_ID F10-20261212-01.

## Truths

| # | Truth | Status | Evidencia |
|---|---|---|---|
| 1 | Dez/2026: in_market_hours True 17:30/17:54, False 17:55 | VERIFIED | script direto em pregao.in_market_hours: OK |
| 2 | Jul/2026 16:54 True, 17:00 False; 09/03 17:30 False; 03/11 17:30 True | VERIFIED | idem, todos OK |
| 3 | Fora de vigencia: envelope (ate 16:55, sem after) | VERIFIED | 2027-07-14 16:54 True, 16:55 False; GRADE_A_CONFIRMAR e teste test_pregao_grade_por_data.py |
| 4 | Snapshot dez nao grava 17:05; grava [18:05,18:15) | VERIFIED | should_run: 17:05 F, 17:55 F, 18:05 T, 18:14 T, 18:15 F |
| 5 | Dia na bolsa a partir de 18:20; push 20h inalterado | VERIFIED | should_run 18:19 F / 18:20 T; testes dia_na_bolsa passam |
| 6 | Brapi ate 18:15; projecao pior caso | VERIFIED | em_pregao 18:15 T, 18:16 F; _janela_pregao_s()=28500 |
| 7 | /api/market/status devolve fechamento 17:55 (+regime) | VERIFIED | grade(2026-12-14)=fechamento (17,55), regime inverno_eua; rota usa pregao.grade; testes passam |
| 8 | Vencimento no dia segue 18:00 | VERIFIED | CORTE_VENCIMENTO_DIA=(18,0); test_vencimento_pos_fechamento passa |

Extras: 02/11/2026 e feriado (is_holiday True); SERVER_BUILD_ID = "F10-20261212-01" (main.py:1680); gate_grade_legada.py imprime "ok: nenhum consumidor da grade legada".

## Testes executados
- pytest (server/): test_pregao_grade_por_data, test_janelas_pos_fechamento_inverno, test_pregao_calendario, test_execucao_fora_pregao, test_agent_options, test_opcoes_lastreadas_vencimento, test_fuso_dias_ate_vencimento, test_vencimento_pos_fechamento, test_brapi_budget, test_fase5_rejeicao_rotas, test_snapshot_diario, test_dia_na_bolsa_job, test_health_laco, test_agent, test_timing, test_timing_watch: 419 passed.
- pytest -k "skill_ref or paridade or copy or catalog": 146 passed, 1 skipped.
- web/tests/test_execucao_fora_pregao.mjs e test_notif_pregao.mjs: passam.
- Suite canonica e vite build: nao rodados (orquestrador).

## Achados
- WARNING (escopo): PLAN dizia "nao tocar web/src"; o diff altera web/src/copy.js e web/src/version.js (paridade skill_ref/copy mantida; testes de paridade passam). server/web_dist nao rebuildado, entao o front publicado ainda mostra o texto antigo ate bump.sh/publicar-web.sh. Nao e falha de objetivo.
- Escopo extra alem do PLAN (commits REGRA-01..04, CONSUMIDORES-01/02, TESTES-01..06: timing, radar_daily, Quarta-feira de Cinzas 13:00, aviso a_confirmar): nao verificado a fundo alem de a suite tocada passar.
- Riscos conhecidos do PLAN (corte 18:00 sem margem no inverno; verao 2027 nao confirmado) permanecem como decisao do Alex.
- Arquivos nao rastreados: BRIEF/PLAN/SUMMARY/VERIFICATION e server/.coverage (nao commitar .coverage).
