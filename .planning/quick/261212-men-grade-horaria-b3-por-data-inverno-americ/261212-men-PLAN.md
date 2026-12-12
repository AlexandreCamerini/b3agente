---
phase: quick-261212-men
plan: 01
type: execute
wave: 1
depends_on: []
autonomous: true
requirements: [QUICK-261212-MEN]
files_modified:
  - server/app/pregao.py
  - server/app/agent.py
  - server/app/main.py
  - server/app/snapshot_diario.py
  - server/app/dia_na_bolsa.py
  - server/app/brapi_budget.py
  - server/tests/test_pregao_grade_por_data.py
  - server/tests/test_janelas_pos_fechamento_inverno.py
  - server/tests/test_pregao_calendario.py
  - server/tests/test_snapshot_diario.py
  - server/tests/test_brapi_budget.py
  - DECISIONS.md
  - .planning/quick/261212-men-grade-horaria-b3-por-data-inverno-americ/gate_grade_legada.py

must_haves:
  truths:
    - "Num dia útil de dezembro/2026, o agente vigia stop e alvo até 17:54 (in_market_hours True às 17:30 e 17:54, False às 17:55)"
    - "Em julho/2026 a janela segue 10:00–16:55 (True às 16:54, False às 17:00); 09/03/2026 17:30 é False e 03/11/2026 17:30 é True"
    - "Data fora de vigência confirmada por ofício nunca executa depois das 16:55 e não roda janela pós-fechamento padrão antes das 18:05; override por env não desce abaixo de 17:55 (envelope seguro)"
    - "O snapshot de fechamento de dezembro não grava às 17:05; grava em [18:05, 18:15)"
    - "'Seu dia na bolsa' em dezembro roda a partir de 18:20 (INICIO_MIN 18:10, espera do snapshot até 18:40, barra final só após 18:10, atrasado a partir de 18:30); o corte do push às 20h não muda"
    - "Orçamento da brapi em dezembro autoriza consumo até 18:15; a projeção mensal usa a janela mais longa (pior caso)"
    - "/api/market/status num dia de dezembro devolve fechamento 17:55"
    - "Vencimento no próprio dia segue liquidando só a partir de 18:00 nos dois regimes (decisão do Alex, DECISIONS.md 2026-12-12)"
  artifacts:
    - path: "server/app/pregao.py"
      provides: "grade(d) por data (tabela de vigências por ofício + envelope seguro + env B3_GRADE_VIGENCIAS), in_market_hours pela grade do dia, CORTE_VENCIMENTO_DIA"
      contains: "def grade("
    - path: "server/tests/test_pregao_grade_por_data.py"
      provides: "guardião novo da grade por data (tabela do BRIEF, transições, envelope, env, feriado 02/11)"
    - path: "server/tests/test_janelas_pos_fechamento_inverno.py"
      provides: "guardião novo das janelas pós-fechamento no inverno (snapshot, dia na bolsa, brapi, status, vencimento 18:00)"
    - path: "DECISIONS.md"
      provides: "entrada 2026-12-12 — grade por data: tabela datada + envelope seguro (escolha conservadora) e premissa dos deslocamentos"
      contains: "Grade horária da B3 por data"
  key_links:
    - from: "server/app/agent.py"
      to: "pregao.in_market_hours"
      via: "agent.in_market_hours delega (intraday, timing, timing_watch herdam)"
      pattern: "pregao.in_market_hours\\(now\\)"
    - from: "server/app/snapshot_diario.py"
      to: "pregao.grade"
      via: "janela [fim_call+5, fim_call+15) calculada por dia"
      pattern: "pregao\\.(grade|apos_fim_call)\\("
    - from: "server/app/dia_na_bolsa.py"
      to: "pregao.grade"
      via: "INICIO_MIN, default, ESPERA_SNAPSHOT, EOD_FINAL e atrasado relativos ao fim do call do dia"
      pattern: "pregao\\.(grade|apos_fim_call)\\("
    - from: "server/app/brapi_budget.py"
      to: "pregao.grade"
      via: "em_pregao até fim_call+15 do dia; JANELA_PREGAO_S = maior janela entre as grades"
      pattern: "pregao\\.(grade|apos_fim_call|GRADE_)"
    - from: "server/app/main.py"
      to: "pregao.grade"
      via: "/api/market/status devolve abertura/fechamento da grade do dia"
      pattern: "pregao\\.grade\\("
---

<objective>
Corrigir a grade horária fixa da B3 (`pregao.FECHAMENTO=(16,55)`), que desde 03/11/2026 (OC 055/2026-VNC, inverno americano: contínuo 10:00–17:55, call 17:55–18:00, sem after-market diário) deixa o agente uma hora sem vigiar stop/alvo, grava o "fechamento" do patrimônio com o mercado aberto, solta o card/push "Seu dia na bolsa" antes do fechamento, trata barra intraday como final e erra a janela do orçamento da brapi.

Purpose: prazo é o pregão de segunda-feira, 14/12/2026. Só backend. Fonte oficial e escopo: `261212-men-BRIEF.md` (mesmo diretório).
Output: `pregao.grade(d)` como fonte única por data; todos os consumidores lendo a grade do dia; dois guardiões novos; guardiões antigos reconciliados com nota datada 2026-12-12; entrada em `DECISIONS.md`; `SERVER_BUILD_ID = "F10-20261212-01"`.
</objective>

<decisao_grade>
## Decisão: tabela datada de vigências + envelope seguro (NÃO a regra DST pura)

Critério do BRIEF: "a mais conservadora". Conservador aqui se mede pelo MODO DE FALHA, com o princípio 4 do CLAUDE.md (não operar com dado inválido) como desempate:

| Erro de classificação | Efeito | Gravidade |
|---|---|---|
| Sistema acha "inverno" (17:55) e a B3 está no verão | Agente executa stop/alvo 16:55–17:55 contra mercado em call/fechado, com cotação parada | Grave (fere princípio 4; liquidação/execução irreversível) |
| Sistema acha "verão" (16:55) e a B3 está no inverno | Agente fica 1h sem vigiar (o bug de hoje); snapshot e card saem com o mercado aberto (dado errado gravado) | Médio, mas o snapshot/EOD errado TAMBÉM é dado inválido |

Nenhuma das duas grades é segura para todos os consumidores: para EXECUÇÃO o lado seguro é a janela curta (16:55); para as janelas PÓS-FECHAMENTO o lado seguro é o fim de call mais tardio (18:00). Por isso:

1. **Tabela datada de vigências confirmadas por ofício** (`_VIGENCIAS` em `pregao.py`), cada uma com `[inicio, fim]` inclusivos, a grade e o ofício-fonte:
   - verão americano 2026: 2026-03-09 a 2026-11-02, `GRADE_VERAO_EUA` (abertura 10:00, contínuo até 16:55, fim do call 17:00, after 17:30–18:00), fonte "OC 005/2026-PRE";
   - inverno americano 2026/27: 2026-11-03 a 2027-03-14, `GRADE_INVERNO_EUA` (abertura 10:00, contínuo até 17:55, fim do call 18:00, after None), fonte "OC 055/2026-VNC". O OC 055 não tem data de fim; o fim 14/03/2027 é o domingo de início do DST americano de 2027 (2º domingo de março), porque o próprio ofício diz que a grade acompanha o DST dos EUA e a troca vale do dia útil seguinte. A regra DST entra só aqui, para fechar a vigência aberta, nunca para estender a grade longa a um período não confirmado.
2. **Fora de qualquer vigência → `GRADE_A_CONFIRMAR` (envelope seguro)**: abertura 10:00, contínuo até 16:55 (interseção das duas grades: nunca executa com a B3 em call), fim do call 18:00 (o mais tardio: nenhuma janela pós-fechamento roda com o mercado aberto), after None (`B3_AFTER_MARKET` não liga after-market em período não confirmado). Regime `"a_confirmar"`. Degradação: no inverno não confirmado o agente perde 1h de vigia, mas nunca opera com dado parado nem grava fechamento falso.
3. **Válvula sem deploy**: env `B3_GRADE_VIGENCIAS`, no padrão de `B3_FERIADOS_EXTRA`. Formato: itens separados por vírgula, cada um `AAAA-MM-DD:AAAA-MM-DD=verao|inverno` (início e fim inclusivos). Item malformado é ignorado sem derrubar nada. Vigência da env tem precedência sobre a tabela (permite corrigir uma entrada errada sem deploy).

Por que não a regra DST pura: ela sempre responde, mas o erro dela cai no lado grave (assume 17:55 num período que a B3 não confirmou; a grade de verão de 2027 está "[a confirmar]" na pesquisa de referência `52-RESEARCH-B3.md` §1.3). Por que não a tabela sem envelope: uma tabela que acaba sem fallback seguro repete o bug atual (constante que envelhece calada). Custo assumido: a cada ofício novo (próximo esperado em março/2027) alguém adiciona a vigência na tabela ou na env; até lá vale o envelope. `/api/market/status` passa a expor `regime` (campo aditivo) para isso ficar visível.

Dia sem pregão (fim de semana, feriado): `grade(d)` devolve a grade da vigência que contém a data (ou o envelope). Quem precisa de "tem pregão?" continua perguntando `is_trading_day`; `market_status` de sábado exibe os horários da vigência corrente.
</decisao_grade>

<premissa_deslocamentos>
## Premissa declarada: deslocamento das janelas pós-fechamento

Cada janela mantém, em relação ao FIM DO CALL do dia, o mesmo deslocamento que tem hoje no verão (fim do call 17:00). O Alex pode trocar os deslocamentos depois; a premissa fica registrada em `DECISIONS.md`.

| Janela | Regra | Verão (fim call 17:00) | Inverno (fim call 18:00) | Envelope (fim call 18:00) |
|---|---|---|---|---|
| snapshot_diario: início padrão | fim_call + 5 | 17:05 | 18:05 | 18:05 |
| snapshot_diario: FIM (= orçamento brapi) | fim_call + 15 | 17:15 | 18:15 | 18:15 |
| snapshot_diario: piso do override por env | fim_call − 5 | 16:55 | 17:55 | 17:55 (fecha o furo: override de verão como 17:10 não vale em período não confirmado) |
| dia_na_bolsa: horário padrão | fim_call + 20 | 17:20 | 18:20 | 18:20 |
| dia_na_bolsa: INICIO_MIN | fim_call + 10 | 17:10 | 18:10 | 18:10 |
| dia_na_bolsa: ESPERA_SNAPSHOT (não estava no BRIEF) | fim_call + 40 | 17:40 | 18:40 | 18:40 |
| dia_na_bolsa: EOD_FINAL (não estava no BRIEF) | fim_call + 10 | 17:10 | 18:10 | 18:10 |
| dia_na_bolsa: `atrasado` | fim_call + 30 | 17:30 | 18:30 | 18:30 |
| brapi_budget: `_ORCAMENTO_FIM` (inclusivo, como hoje) | fim_call + 15 | 17:15 | 18:15 | 18:15 |

Não mudam: `dia_na_bolsa.FIM=(20,0)` e `PUSH_ATE_HORA=20`; `frescor.py` (só usa ABERTURA, 10:00 nos dois regimes); o corte do vencimento no próprio dia, 18:00 fixo nos dois regimes (decisão do Alex, `DECISIONS.md` 2026-12-12), que NÃO deriva da grade.

`ESPERA_SNAPSHOT` e `EOD_FINAL` entram no escopo apesar de fora da tabela do BRIEF: com 17:10 fixo, no inverno uma barra diária buscada às 17:15 (mercado aberto até 17:55) seria tratada como final, o que é dado errado no card (princípio 4); com 17:40 fixo, a espera expira antes de o snapshot de inverno (18:05) existir.

Projeção mensal da brapi (`JANELA_PREGAO_S`): passa a ser a MAIOR janela de execução entre `GRADE_VERAO_EUA` e `GRADE_INVERNO_EUA` (contando o after de verão só se `B3_AFTER_MARKET` estiver ligado). Com o after desligado: 10:00–17:55 = 28500 s (era 24900). Pior caso declarado pela própria docstring de `projecao`; subestimar a janela no inverno arrisca estourar a cota de 15 mil/mês.

Overrides por env (`B3_SNAPSHOT_DIARIO_HHMM`, `B3_DIA_NA_BOLSA_HHMM`) continuam valores ABSOLUTOS, validados contra a faixa da grade do dia; fora da faixa caem no padrão do dia. Consequência: um override de verão (ex.: 17:10) passa a ser ignorado no inverno.
</premissa_deslocamentos>

<execution_context>
@$HOME/.claude/get-shit-done/workflows/execute-plan.md
@$HOME/.claude/get-shit-done/templates/summary.md
</execution_context>

<context>
@.planning/quick/261212-men-grade-horaria-b3-por-data-inverno-americ/261212-men-BRIEF.md
@CLAUDE.md
@server/app/pregao.py
@server/app/snapshot_diario.py
@server/app/brapi_budget.py

Regras de execução (CLAUDE.md + BRIEF):
- Trabalhar só em /Users/acamerini/dev/borisv2/.claude/worktrees/great-bhabha-8c8a06, branch claude/grade-b3-inverno. Sem trocar de branch, sem worktree, sem push/merge/deploy.
- Python: /Users/acamerini/dev/borisv2/server/.venv/bin/python, pytest rodado de dentro de server/.
- Não tocar `web/src` (a UI lê `/api/market/status` via `store.marketStatus()`; o `deviceStore` não tem portão de horário próprio, conferido em `web/src/persistence.js:442/2112/2239`). Logo, sem `scripts/bump.sh`; só bump manual de `SERVER_BUILD_ID`.
- Guardião nunca se apaga: teste que muda recebe nota datada `2026-12-12 (quick 261212-men)` explicando o porquê.
- Commits terminam com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Sem mutadores `gsd-sdk state.*`; `STATE.md` é do orquestrador.
- Ler `dia_na_bolsa.py`, `agent.py` e `main.py` só por Grep + offset/limit (arquivos grandes).

<interfaces>
Hoje em server/app/pregao.py (fonte única de "a bolsa está aberta?"):
  BRT = timezone(timedelta(hours=-3))
  ABERTURA = (10, 0); FECHAMENTO = (16, 55); AFTER_INICIO = (17, 30); AFTER_FIM = (18, 0)   # tuplas (h, m)
  feriados(ano) -> set; is_holiday(d) -> bool; is_trading_day(d=None) -> bool
  _dentro(agora, ini, fim) -> bool   # ini <= (h, m) < fim
  after_market_ligado() -> bool      # env B3_AFTER_MARKET
  dev_mercado_aberto_forcado() -> bool
  in_market_hours(now=None) -> bool  # dev flag → True; não pregão → False; [ABERTURA, FECHAMENTO); after se ligado
  _extra_da_env() -> set             # padrão de parsing tolerante a usar na env B3_GRADE_VIGENCIAS

Consumidores (linhas no base 6643dc9e):
  agent.py:496-506   in_market_hours(now) → pregao.in_market_hours(now)   (intraday/timing/timing_watch herdam)
  agent.py:715-732   vencimento_liquidavel(expiration, agora): exp == hoje → (h, m) >= _pregao.AFTER_FIM
  agent.py:796-808   comentário "depois do FECHAMENTO (16:55)"
  agent.py:2028, 2127, 2133   docstring/comentários "17:05-17:15", "fechou às 16:55", "até 17:40"
  agent.py:2486      status: "snapshotDiario": {"hhmm": snapshot_diario.janela_hhmm(), "ate": "17:15", ...}
  main.py:1824-1836  /api/market/status: "abertura": pregao.ABERTURA, "fechamento": pregao.FECHAMENTO
  main.py:3372, 5735 abertura = "%02d:%02d" % pregao.ABERTURA (texto de mercado fechado)
  main.py:1680       SERVER_BUILD_ID = "F10-20261211-06"
  snapshot_diario.py:45-48  HHMM_DEFAULT="17:05"; INICIO_MIN=pregao.FECHAMENTO; FIM=(17,15)
  snapshot_diario.py:69-120 _hhmm(), janela_hhmm(), _alvo(now), _fim(now), should_run(now,last), deve_fechar(now,last)
  dia_na_bolsa.py:182-198   HHMM_DEFAULT="17:20"; INICIO_MIN=(17,10); FIM=(20,0); PUSH_ATE_HORA=20; ESPERA_SNAPSHOT=(17,40); EOD_FINAL=(17,10)
  dia_na_bolsa.py:212-253   _hhmm(), _alvo(now), _fim(now), should_run, deve_fechar
  dia_na_bolsa.py:299-301   _eod_epoch(hoje: str) usa EOD_FINAL
  dia_na_bolsa.py:843       espera snapshot: (now.hour, now.minute) < ESPERA_SNAPSHOT
  dia_na_bolsa.py:907       atrasado = is_trading_day(hoje) and (agora.hour, agora.minute) >= (17, 30) and card velho
  brapi_budget.py:96-122    _ORCAMENTO_FIM = 17*60+15; em_pregao(now): ABERTURA <= minutos <= _ORCAMENTO_FIM
  brapi_budget.py:262-274   _janela_pregao_s() usa ABERTURA/FECHAMENTO/AFTER_FIM; JANELA_PREGAO_S no import

Teste: server/tests/relogio_pregao.py (`injetar_relogio` troca só pregao.in_market_hours; `fixar_instante` fixa também agent._agora_brt e frescor.agora_brt). Os guardiões de snapshot/dia na bolsa usam HOJE = "2026-10-13" (verão confirmado), então seguem válidos sem mudar a data.
</interfaces>
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: pregao.grade(d) por data + in_market_hours + market_status + corte do vencimento nomeado</name>
  <files>server/tests/test_pregao_grade_por_data.py, server/app/pregao.py, server/app/agent.py, server/app/main.py, server/tests/test_pregao_calendario.py</files>
  <behavior>
    RED primeiro (arquivo novo `server/tests/test_pregao_grade_por_data.py`, rodar e ver falhar antes de implementar):
    - in_market_hours, sem B3_AFTER_MARKET e sem B3_DEV_MERCADO_ABERTO: 2026-12-14 (seg) 17:30 True; 17:54 True; 17:55 False; 2026-07-15 (qua) 16:54 True; 17:00 False; 2026-11-03 (ter) 17:30 True; 2026-03-09 (seg) 17:30 False; 2026-03-09 16:54 True.
    - is_trading_day(date(2026, 11, 2)) False (Finados) e in_market_hours(2026-11-02 11:00) False.
    - grade(date(2026,12,14)): abertura (10,0), fechamento (17,55), fim_call (18,0), after None, regime "inverno_eua", fonte contém "055/2026"; grade(date(2026,7,15)): fechamento (16,55), fim_call (17,0), after ((17,30),(18,0)), regime "verao_eua".
    - Fronteiras das vigências: 2026-11-02 verao_eua, 2026-11-03 inverno_eua; 2026-03-08 a_confirmar, 2026-03-09 verao_eua; 2027-03-14 inverno_eua, 2027-03-15 a_confirmar.
    - Envelope: grade(date(2027,7,14)) e grade(date(2025,12,10)) → fechamento (16,55), fim_call (18,0), after None, regime "a_confirmar"; in_market_hours(2027-07-14 16:54) True, (16:55) False.
    - B3_AFTER_MARKET=1: 2026-07-15 17:45 True (verão confirmado); 2026-12-14 17:56 e 18:10 False (inverno sem after); 2027-07-14 17:45 False (envelope sem after).
    - B3_GRADE_VIGENCIAS="2027-03-15:2027-11-07=verao" → grade(date(2027,7,14)).regime "verao_eua"; valor malformado ("lixo", "2027-13-01:2027-12-01=verao", "2027-03-15:2027-11-07=outono") é ignorado e cai no envelope sem exceção; vigência da env tem precedência sobre a tabela (ex.: "2026-12-01:2026-12-31=verao" faz 2026-12-14 virar verao_eua).
    - datetime com tzinfo em UTC é convertido para BRT antes de escolher data e hora: datetime(2026,12,14,20,30,tzinfo=timezone.utc) (17:30 BRT) True; naive é tratado como BRT (comportamento de hoje).
    - CORTE_VENCIMENTO_DIA == (18, 0) e agent.vencimento_liquidavel("2026-12-18", 2026-12-18 17:59 BRT) False, 18:00 True (sexta de vencimento em dezembro); idem 2026-10-16 17:59 False, 18:00 True.
    - GET /api/market/status (TestClient, relógio fixado em 2026-12-14 15:00 BRT por monkeypatch do relógio que a rota usa) devolve "fechamento" "17:55", "abertura" "10:00" e "regime" "inverno_eua". Se a rota ler datetime.now direto, extraia um ponto de relógio patchável em pregao (ex.: pregao.agora_brt()) e use-o na rota.
  </behavior>
  <action>
    Depois do RED, implementar em `server/app/pregao.py` conforme a seção decisao_grade:
    - NamedTuple `Grade` com campos abertura, fechamento (fim do contínuo, mesmo significado do FECHAMENTO legado), fim_call, after ((ini, fim) ou None), regime, fonte. Constantes `GRADE_VERAO_EUA`, `GRADE_INVERNO_EUA`, `GRADE_A_CONFIRMAR` com os valores da tabela de decisao_grade.
    - Tupla `_VIGENCIAS` com as duas vigências confirmadas (início e fim inclusivos, grade, ofício). Comentário no topo da tabela com a fonte de cada linha (OC 005/2026-PRE; OC 055/2026-VNC, publicado 29/10/2026, vigente desde 03/11/2026) e a instrução "ofício novo → nova linha aqui ou `B3_GRADE_VIGENCIAS`".
    - `_vigencias_da_env()` no padrão tolerante de `_extra_da_env` (malformado ignorado, nunca levanta). `grade(d=None)`: env primeiro, depois tabela, depois `GRADE_A_CONFIRMAR`; a grade devolvida carrega a fonte da vigência (via `_replace`). `apos_fim_call(d, minutos) -> (h, m)`: helper puro usado pelas janelas da Task 2.
    - `in_market_hours(now)`: mantém a dev flag primeiro e o `is_trading_day`; converte datetime com tzinfo para BRT (naive segue como BRT); contínuo `[g.abertura, g.fechamento)`; after só se `g.after is not None and after_market_ligado()`. Docstring atualizado (fora: pré-abertura, call, zona morta; after só onde a grade do dia tem after).
    - `CORTE_VENCIMENTO_DIA = (18, 0)` com comentário: decisão do Alex 2026-12-12 (DECISIONS.md), fixo nos dois regimes, não deriva da grade; no inverno coincide com o fim do call.
    - Manter exportados `ABERTURA`, `FECHAMENTO`, `AFTER_INICIO`, `AFTER_FIM` por compatibilidade, com comentário "LEGADO: grade de VERÃO americano (OC 005/2026-PRE); não usar em código novo, ler `grade(d)`". Atualizar a docstring do módulo (a grade muda com o DST dos EUA; tabela + envelope; vale desde 03/11/2026).
    - Ponto de relógio patchável `agora_brt()` em pregao (se ainda não existir). Os DEFAULTS de `in_market_hours(now=None)`, `is_trading_day(d=None)` e `grade(d=None)` passam a usar `agora_brt()`, e a rota de status também. Sem isso, o teste da rota com relógio fixado em 14/12 15:00 lê o relógio real, porque a rota chama `in_market_hours()` e `is_trading_day()` sem argumento. `relogio_pregao.injetar_relogio` continua funcionando (troca `pregao.in_market_hours` inteiro).
    `server/app/agent.py` (só Grep + offset/limit): `vencimento_liquidavel` passa a comparar com `_pregao.CORTE_VENCIMENTO_DIA` (valor 18:00 inalterado, per decisão do Alex); docstring (~715-725) e comentário (~800-805) trocam "FECHAMENTO (16:55)" por "fim do pregão do dia; corte fixo 18:00 (CORTE_VENCIMENTO_DIA), que no inverno coincide com o fim do call"; docstring de `in_market_hours` (~496-506) cita a grade por data. Não mexer na lógica de `_fechamento_vencimento`.
    `server/app/main.py` (Grep + offset/limit): `/api/market/status` lê `g = pregao.grade(agora.date())` e devolve abertura/fechamento de `g`, mais o campo ADITIVO `"regime": g.regime` (deixa visível em produção quando o sistema está no envelope). Em ~3372 e ~5735 a abertura vem de `pregao.grade().abertura` (valor igual, 10:00; fonte única).
    `server/tests/test_pregao_calendario.py`: não apagar nada; acrescentar nota datada 2026-12-12 (quick 261212-men) no docstring dizendo que as fronteiras de 2026-08-17 são da grade de VERÃO (OC 005/2026-PRE) e que a grade de inverno é coberta por test_pregao_grade_por_data.py.
  </action>
  <verify>
    <automated>cd /Users/acamerini/dev/borisv2/.claude/worktrees/great-bhabha-8c8a06/server && /Users/acamerini/dev/borisv2/server/.venv/bin/python -m pytest -q tests/test_pregao_grade_por_data.py tests/test_pregao_calendario.py tests/test_vencimento_pos_fechamento.py tests/test_execucao_fora_pregao.py tests/test_execucao_fora_pregao_rotas.py tests/test_agent_options.py tests/test_opcoes_lastreadas_vencimento.py tests/test_fuso_dias_ate_vencimento.py tests/test_fase5_rejeicao_rotas.py tests/test_agent.py</automated>
  </verify>
  <done>O RED foi observado antes da implementação (registrar no SUMMARY o comando e a contagem de falhas). Todos os casos do behavior passam. Os guardiões listados passam; qualquer um ajustado tem nota datada 2026-12-12. O vencimento continua em 18:00 nos dois regimes.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: janelas pós-fechamento por grade do dia (snapshot, Seu dia na bolsa, status do agente)</name>
  <files>server/tests/test_janelas_pos_fechamento_inverno.py, server/app/snapshot_diario.py, server/app/dia_na_bolsa.py, server/app/agent.py, server/tests/test_snapshot_diario.py</files>
  <behavior>
    RED primeiro (arquivo novo `server/tests/test_janelas_pos_fechamento_inverno.py`; datas fixas, nunca o relógio real, porque hoje, 12/12, já é inverno):
    - snapshot_diario, 2026-12-14: should_run(17:05) False; should_run(17:55) False; should_run(18:05) True; should_run(18:14) True; should_run(18:15) False e deve_fechar(18:15) True; janela_hhmm(now=2026-12-14 12:00) == "18:05". Em 2026-10-13 (verão) segue 17:05/17:15. Envelope 2027-07-14: janela 18:05–18:15.
    - snapshot_diario com B3_SNAPSHOT_DIARIO_HHMM="18:10": no inverno vale ("18:10"); em 2026-10-13 cai no "17:05" (fora de [16:55, 17:15)). Com "17:10": vale no verão e cai em "18:05" no inverno E no envelope (2027-07-14), porque o piso é fim_call − 5 (17:55 no envelope).
    - dia_na_bolsa, 2026-12-14: should_run(18:19) False, should_run(18:20) True; padrão "18:20"; B3_DIA_NA_BOLSA_HHMM="18:05" inválido no inverno (< 18:10) → "18:20"; `_eod_epoch("2026-12-14")` == epoch de 18:10 BRT; ESPERA_SNAPSHOT de inverno 18:40; FIM (20,0) e PUSH_ATE_HORA 20 inalterados. Em 2026-10-13 os valores de verão (17:20, 17:10, 17:40, 17:10) continuam.
    - dia_na_bolsa `atrasado` no payload: card de ontem, hoje 2026-12-15 (ter) às 18:29 → False; às 18:30 → True. Em 2026-10-14 segue o corte de 17:30 (o guardião test_payload_ordem_por_modo_atrasado_e_rotulo continua passando).
    - Status do agente (mesma função que monta "janelas" em agent.py ~2486): no inverno, "snapshotDiario" traz "hhmm" "18:05" e "ate" "18:15". Se o status não aceitar instante, testar o helper puro que gera o par (ex.: snapshot_diario.janela(now) → (hhmm, ate)) e garantir que o status usa esse helper.
    - Vencimento no próprio dia em dezembro segue com corte às 18:00 (já coberto na Task 1; reafirmar um caso aqui: agent.vencimento_liquidavel("2026-12-18", 18:00 BRT) True e 17:59 False).
  </behavior>
  <action>
    Implementar conforme a tabela de premissa_deslocamentos, usando `pregao.grade(d)` e `pregao.apos_fim_call(d, minutos)` da Task 1. O gate `gate_grade_legada.py` (no diretório da quick; hoje falha listando cada consumidor) define o alvo: nenhum código de `app/` lê `pregao.FECHAMENTO/AFTER_INICIO/AFTER_FIM` fora de `pregao.py`, e as constantes LEGADO de verão de snapshot_diario/dia_na_bolsa/brapi_budget só são atribuídas, nunca lidas. Ao fim desta tarefa o gate ainda acusa `brapi_budget.py` (é da Task 3); todo o resto tem de sumir da saída.
    - `snapshot_diario.py`: constantes de deslocamento nomeadas (início +5, fim +15, piso −5 do fim do call). Funções por dia: `inicio_min(d)` (= `apos_fim_call(d, -5)`: 16:55 verão, 17:55 inverno e envelope), `fim(d)`, `hhmm_default(d)`. `_hhmm(now=None)` e `janela_hhmm(now=None)` passam a receber o instante (default `_agora()`) e validam o override de env contra a faixa do dia. `_alvo`, `_fim`, `should_run`, `deve_fechar` usam o dia de `now`. Manter `HHMM_DEFAULT`, `INICIO_MIN` e `FIM` exportados como valores LEGADO de verão ("17:05", (16,55), (17,15)) com comentário, como literais, sem ler `pregao.FECHAMENTO`. Atualizar a docstring do módulo (janela relativa ao fim do call do dia; verão [17:05,17:15), inverno [18:05,18:15); "carteira de 16:55" vira "carteira do fim do contínuo do dia").
    - `dia_na_bolsa.py` (Grep + offset/limit; não ler inteiro): o mesmo padrão para INICIO_MIN (+10), padrão (+20), ESPERA_SNAPSHOT (+40), EOD_FINAL (+10) e `atrasado` (+30). `_eod_epoch(hoje)` usa a data `hoje`. O teste da linha ~843 compara com a espera do dia de `now`; o `atrasado` da ~907 usa `hoje`. FIM (20,0) e PUSH_ATE_HORA intocados. Constantes antigas mantidas como legado de verão, com comentário. O comentário das linhas ~178-181 ("17:20, não 17:15…") ganha nota datada 2026-12-12 explicando o deslocamento por grade.
    - `agent.py` (~2486): `"ate"` vem do helper do snapshot (fim do dia), não do literal "17:15"; comentários ~2028, ~2127 e ~2133 passam a falar em "janela relativa ao fim do call do dia (verão 17:05–17:15, inverno 18:05–18:15)" e "espera o snapshot até fim do call + 40".
    - Guardiões existentes, sem apagar nada e com nota datada 2026-12-12 (quick 261212-men): `test_snapshot_diario.py` `test_j16_*` passam a chamar `janela_hhmm(now=dt(...))` com data de verão (HOJE), porque sem instante o resultado depende da estação do relógio real. Qualquer outro guardião que quebrar: corrigir a DATA para o verão ou o HORÁRIO, sempre com nota; nunca relaxar a asserção.
  </action>
  <verify>
    <automated>cd /Users/acamerini/dev/borisv2/.claude/worktrees/great-bhabha-8c8a06/server && /Users/acamerini/dev/borisv2/server/.venv/bin/python -m pytest -q tests/test_janelas_pos_fechamento_inverno.py tests/test_snapshot_diario.py tests/test_dia_na_bolsa_job.py tests/test_dia_na_bolsa_push.py tests/test_dia_na_bolsa_rotas.py tests/test_dia_na_bolsa_config.py tests/test_health_laco.py tests/test_pregao_grade_por_data.py && (/Users/acamerini/dev/borisv2/server/.venv/bin/python ../.planning/quick/261212-men-grade-horaria-b3-por-data-inverno-americ/gate_grade_legada.py | grep -v "brapi_budget.py" | grep -cE "^  app/" | grep -qx 0)</automated>
  </verify>
  <done>RED observado antes da implementação (registrar no SUMMARY). Casos do behavior passam; guardiões de snapshot, dia na bolsa e health passam; o gate só acusa linhas de `brapi_budget.py` (que fecham na Task 3). Por ser AST, comentário e docstring não contam. Guardiões alterados carregam nota datada 2026-12-12.</done>
</task>

<task type="auto">
  <name>Task 3: orçamento da brapi por grade, DECISIONS.md, SERVER_BUILD_ID e varredura de guardiões sensíveis à estação</name>
  <files>server/app/brapi_budget.py, server/tests/test_brapi_budget.py, server/tests/test_janelas_pos_fechamento_inverno.py, DECISIONS.md, server/app/main.py</files>
  <behavior>
    RED primeiro (acrescentar a test_janelas_pos_fechamento_inverno.py):
    - brapi_budget.em_pregao: 2026-12-14 18:15 True (inclusivo, como hoje), 18:16 False, 17:30 True; 2026-08-11 17:15 True e 17:16 False (verão inalterado); 2027-07-14 (envelope) 18:15 True e 18:16 False.
    - `brapi_budget._janela_pregao_s()` == 28500 com B3_AFTER_MARKET desligado; == 28800 com B3_AFTER_MARKET=1 (after de verão até 18:00).
  </behavior>
  <action>
    - `brapi_budget.py`: `em_pregao(now)` usa a abertura e `apos_fim_call(d, 15)` do dia, mantendo o `<=` inclusivo. `_ORCAMENTO_FIM` fica exportado como legado de verão (17:15) com comentário e não é mais lido. `_janela_pregao_s()` vira o MAIOR valor entre `GRADE_VERAO_EUA` e `GRADE_INVERNO_EUA`: o fim é after[1] quando a grade tem after e `after_market_ligado()`, senão `fechamento`. O comentário das linhas ~255-264 ganha nota datada explicando o pior caso (28500 s no inverno; era 24900). Docstrings de `em_pregao` e do topo (linhas ~13-15, ~96-99) passam a falar em "fim do call do dia + 15 min (verão 17:15, inverno 18:15)".
    - `test_brapi_budget.py` (~160-180), sem apagar e com nota datada 2026-12-12 (quick 261212-men): recalcular a projeção com JANELA_PREGAO_S = 28500. Spot = 65 × (28500//300 = 95) × 21 = 129675; delta = 1365; fundamentos = 195; total = 131235; intervaloMinimoSeguro = int(28500 / (13440/1365)) + 1 = 2895. Conferir os números rodando o teste, sem confiar nesta conta. O docstring de ~80 ("até 17:15") ganha a nota.
    - `DECISIONS.md` (raiz): nova seção "## 2026-12-12 — Grade horária da B3 por data (quick 261212-men)", depois da entrada do corte do vencimento. Conteúdo, em bullets curtos: (1) fato e fontes (OC 055/2026-VNC: contínuo até 17:55, call até 18:00, sem after diário, vigente desde 03/11/2026; OC 005/2026-PRE: verão 09/03–02/11/2026, contínuo até 16:55, after 17:30–18:00); (2) escolha "tabela datada + envelope seguro" e por que é a mais conservadora (resumo da tabela de modos de falha de decisao_grade, princípio 4); (3) envelope fora de vigência (executa até 16:55, pós-fechamento a partir de 18:00+, sem after) e a válvula `B3_GRADE_VIGENCIAS` com formato e exemplo; (4) premissa dos deslocamentos (tabela de premissa_deslocamentos, incluindo ESPERA_SNAPSHOT e EOD_FINAL) com "o Alex pode trocar"; (5) projeção mensal da brapi no pior caso (28500 s); (6) corte do vencimento segue 18:00 fixo (remete à entrada anterior); (7) pendências para o Alex (lista abaixo, em riscos_para_o_summary).
    - `server/app/main.py` (~1680): `SERVER_BUILD_ID = "F10-20261212-01"` com comentário de uma linha: "2026-12-12: deploy só backend. Grade da B3 por data (quick 261212-men): contínuo até 17:55 no inverno americano." Sem `scripts/bump.sh`, porque `web/src` não foi tocado.
    - Varredura de testes sensíveis à estação, em duas frentes:
      (a) testes que dependem do relógio real (hoje é inverno, então quebram agora e não quebravam em outubro): `grep -rnE "janela_hhmm\(\)|em_pregao\(\)|in_market_hours\(\)|market/status|_hhmm\(\)" server/tests`;
      (b) testes com data fora das vigências confirmadas (antes de 2026-03-09 ou depois de 2027-03-14 caem no envelope, e as janelas pós-fechamento vão para 18:xx). Conferido no planejamento: `grep -rlnE "datetime\(2025|datetime\(2026, *[12],|datetime\(2027|\"2025-|\"2026-0[12]-|\"2027-" server/tests | xargs grep -lE "snapshot_diario|dia_na_bolsa|brapi_budget|in_market_hours|market/status"` lista test_options_mcp_api, test_opcoes_dsl, test_agent, test_fase5_rejeicao_rotas, test_signal_ledger_scheduler, test_ordens_pendentes_scheduler, test_rotas_fase4, test_marcos_agente, test_opcoes_lastreadas_rotas, test_fase3_kill_switch_duracao, test_push_payload, test_fase3_proveniencia_technicals e test_owner. Rode o grep de novo e todos os arquivos que ele listar.
      Os que falharem por causa da estação: fixar a data (verão para asserção de verão, inverno para asserção de inverno), com nota datada 2026-12-12. Sem relaxar asserção.
    - Rodar os guardiões web do BRIEF como sanidade (não houve mudança em web/src): `node web/tests/test_execucao_fora_pregao.mjs` e `node web/tests/test_notif_pregao.mjs`.
    - Commits atômicos: Task 1 (`fix(pregao): grade da B3 por data, inverno americano até 17:55 (quick 261212-men)`), Task 2 (`fix(janelas): pós-fechamento relativo ao fim do call do dia (quick 261212-men)`), Task 3 (`fix(brapi): janela do orçamento pela grade do dia (quick 261212-men)` e `docs(quick-261212-men): DECISIONS e SERVER_BUILD_ID F10-20261212-01`). O gate `gate_grade_legada.py` entra no commit de docs. O RED de cada tarefa pode ir num commit `test(...)` próprio antes do `fix`. Todo commit termina com a linha Co-Authored-By do contexto.
  </action>
  <verify>
    <automated>cd /Users/acamerini/dev/borisv2/.claude/worktrees/great-bhabha-8c8a06/server && /Users/acamerini/dev/borisv2/server/.venv/bin/python ../.planning/quick/261212-men-grade-horaria-b3-por-data-inverno-americ/gate_grade_legada.py && cd .. && grep -c "Grade horária da B3 por data" DECISIONS.md && grep -c 'SERVER_BUILD_ID = "F10-20261212-01"' server/app/main.py && node web/tests/test_execucao_fora_pregao.mjs && node web/tests/test_notif_pregao.mjs && cd server && /Users/acamerini/dev/borisv2/server/.venv/bin/python -m pytest -q tests/test_pregao_grade_por_data.py tests/test_janelas_pos_fechamento_inverno.py tests/test_pregao_calendario.py tests/test_execucao_fora_pregao.py tests/test_agent_options.py tests/test_opcoes_lastreadas_vencimento.py tests/test_fuso_dias_ate_vencimento.py tests/test_vencimento_pos_fechamento.py tests/test_brapi_budget.py tests/test_fase5_rejeicao_rotas.py tests/test_snapshot_diario.py tests/test_dia_na_bolsa_job.py tests/test_health_laco.py tests/test_rota_api_inexistente.py tests/test_agent.py</automated>
  </verify>
  <done>RED da brapi observado antes da implementação. O gate imprime "ok". DECISIONS.md tem a entrada; SERVER_BUILD_ID = F10-20261212-01; os arquivos da varredura passam; os dois .mjs passam; toda a lista de guardiões do BRIEF passa no sandbox (falhas pré-existentes de certifi *.pem, se aparecerem, são citadas no SUMMARY como já conhecidas, com o nome do teste). A suíte canônica (`bash scripts/executar.sh --testes`) fica para o orquestrador, fora do sandbox.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| env do servidor → pregao.grade | `B3_GRADE_VIGENCIAS`, `B3_AFTER_MARKET`, `B3_SNAPSHOT_DIARIO_HHMM`, `B3_DIA_NA_BOLSA_HHMM` mudam janelas de execução sem deploy |
| relógio do container (UTC no Railway) → janelas BRT | datetime com tzinfo diferente de BRT decide data e hora erradas |

## STRIDE Threat Register

| Threat ID | Category | Component | Disposition | Mitigation Plan |
|-----------|----------|-----------|-------------|-----------------|
| T-men-01 | Tampering | `_vigencias_da_env` | mitigate | Parsing tolerante: item malformado ou regime desconhecido é ignorado e cai na tabela ou no envelope; nunca levanta (teste da Task 1) |
| T-men-02 | Tampering/Integrity | `in_market_hours` em período não confirmado | mitigate | Envelope `GRADE_A_CONFIRMAR`: execução só até 16:55 e sem after; nunca executa com a B3 em call |
| T-men-03 | Integrity | `in_market_hours` com datetime aware em UTC | mitigate | Converte aware para BRT antes de escolher data e hora (teste da Task 1) |
| T-men-04 | Information disclosure | `/api/market/status` (rota pública) | accept | O campo novo `regime` é calendário público, sem dado de usuário (mesma justificativa da rota, T-02-08) |
| T-men-05 | Integrity | snapshot / EOD do card no inverno | mitigate | Janelas relativas ao fim do call do dia; envelope usa o fim de call mais tardio (18:00) |
</threat_model>

<verification>
- Os dois guardiões novos passam e foram vistos vermelhos antes da implementação.
- `gate_grade_legada.py` imprime "ok". Por AST, verifica duas coisas: nenhum consumidor de `pregao.FECHAMENTO/AFTER_INICIO/AFTER_FIM` fora de `pregao.py`, e nenhuma leitura das constantes legado de snapshot_diario/dia_na_bolsa/brapi_budget.
- Lista de guardiões do BRIEF verde no sandbox; `.mjs` do BRIEF verdes.
- `git diff --stat 6643dc9e` sem nada em `web/`, `server/web_dist`, `server/admin_dist` nem `.planning/STATE.md`.
- Suíte canônica pelo orquestrador, fora do sandbox, no fechamento.
</verification>

<success_criteria>
- Segunda-feira, 14/12/2026: `in_market_hours` True até 17:54 e False a partir de 17:55; snapshot grava em [18:05, 18:15); "Seu dia na bolsa" a partir de 18:20; brapi consome até 18:15; `/api/market/status` mostra fechamento 17:55 e regime inverno_eua.
- Datas de verão de 2026 se comportam exatamente como antes (guardiões de outubro intactos).
- Período sem vigência confirmada degrada para o envelope seguro, sem exceção.
- Vencimento no dia: 18:00 nos dois regimes.
</success_criteria>

<riscos_para_o_summary>
O executor copia estes itens para a seção "Limitações conhecidas" do SUMMARY. Nenhum deles é implementado nesta quick.
1. Corte do vencimento às 18:00 no inverno sem margem. A decisão do Alex está honrada. No inverno, 18:00 é exatamente o fim do call. O Yahoo tem cerca de 15 min de atraso, então o candle diário lido entre 18:00 e 18:15 pode ainda ser parcial, e a liquidação é irreversível. A defesa `cacheStatus == "stale"` cobre só parte do caso. No verão havia 1h de folga depois do call. Opção para o Alex: corte = fim do call + 60 (19:00 no inverno). Ver também o after-market do dia de vencimento no inverno (19:25–19:40, OC 055).
2. Textos "17:15" fixos em `skill_ref.py` (`convite_pergunta`, `config_rotulo`) e no espelho `web/src/copy.js`. No inverno o resumo chega por volta das 18:20, então o texto promete um horário errado. Corrigir exige mexer no front, manter a paridade byte a byte e rodar `bump.sh`, o que fica fora do escopo "só backend". Decisão do Alex.
3. `web/src/persistence.js:2322`: o comentário ainda diz "16:55". O valor `FECHAMENTO_PREGAO = "18:00"` está certo. Corrigir junto com o item 2.
4. Quarta-feira de Cinzas, com abertura às 13:00, não é modelada. O problema já existia antes desta quick. A próxima ocorrência é 10/02/2027: entre 10:00 e 13:00 o sistema trata o mercado como aberto, com cotação da segunda-feira.
5. Grade de verão de 2027 ainda não confirmada pela B3. A partir de 15/03/2027 vale o envelope. Quando o ofício sair, adicionar a vigência em `_VIGENCIAS` ou em `B3_GRADE_VIGENCIAS`.
6. Os overrides `B3_SNAPSHOT_DIARIO_HHMM` e `B3_DIA_NA_BOLSA_HHMM` são valores absolutos. Se o Railway tiver um override de verão configurado, ele passa a ser ignorado no inverno. O Alex precisa conferir no Railway, porque este ambiente não acessa os envs.
7. `candles.BARS_PER_SESSION` supõe uma sessão de cerca de 7h. É só uma aproximação de tamanho de janela e não decide execução.
</riscos_para_o_summary>

<output>
Criar `.planning/quick/261212-men-grade-horaria-b3-por-data-inverno-americ/261212-men-SUMMARY.md` ao final: o que mudou, arquivos, comandos de teste com o resultado (incluindo o RED de cada tarefa), os guardiões reconciliados com a nota, os riscos de riscos_para_o_summary e como validar localmente com `curl /api/market/status` e com o relógio fixado nos testes.
</output>
