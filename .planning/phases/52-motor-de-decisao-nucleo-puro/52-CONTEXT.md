# Fase 52 — Motor de Decisão de Ordens, núcleo puro (Fase 1 do prompt)

Aberta em 2026-12-12 pelo Alex ("pode começar a fase 1"), depois da Fase 0
(recon + plano aprovado, `52-PLANO-FASE0.md`) e da quick 0.5 (261211-psj,
PR #77, produção F10-20261211-06).

Fonte de verdade do pedido: `52-PROMPT-ORIGEM.md` (prompt colado pelo Alex,
verbatim). Este CONTEXT só registra o recorte da Fase 1 e as decisões que o
travam. O prompt cita "ADR-021"; o número livre é **028** (021 já existe).

## Objetivo da fase

Um pacote Python puro e determinístico, `boris_engine`, com
`decidir(estado, cotacoes, relogio, calendario) -> list[Decisao]`, regras
R1–R8 explícitas e versionadas (`regra_id`, `VERSAO_MOTOR`), avaliador de
watchdog (R9) puro, calendário com sessões, e os casos de referência T1–T8
com os preços reais do incidente. **Sem integração**: nada em `server/app/`
muda e nenhum comportamento de produção muda.

## Fronteira de arquivos (D-01, travada)

A fase só toca:

- `server/boris_engine/` (pacote novo, simples, importável como `app`);
- `server/tests/engine/` (testes e fixtures; as fixtures já existem);
- `docs/adr/028-semantica-de-ordens.md`;
- um arquivo de requisitos de dev (`server/requirements-dev.txt`, novo) só
  para o oráculo/calendário — NÃO entra no `requirements.txt` nem no
  `requirements-prod.txt`;
- `.planning/phases/52-*`, `ROADMAP.md`, `STATE.md`, `DECISIONS.md`.

Proibido nesta fase: editar `server/app/**` (inclusive `frescor.py`,
`pregao.py`, `agent.py`, `store.py`), `web/**`, bump de build, publicar.
`pyproject.toml` na raiz de `server/` é proibido (o Railway/Nixpacks detecta
o build a partir de `server/`; um pyproject ali pode mudar o build de
produção). Empacotamento instalável para o MCP fica para a Fase 5.

## Decisões

- **D-02 Pureza verificada por teste.** Guardião AST sobre `boris_engine`
  falha com: import de `app`, `httpx`, `requests`, `socket`, `sqlite3`,
  `asyncio`, `urllib`; uso de `os.environ`/`os.getenv`; `datetime.now`,
  `date.today`, `time.time`, `time.monotonic`. Limiares (900 s de frescor,
  10 min do watchdog) entram como parâmetro com default, nunca por env.
- **D-03 Contrato de dados** = o do prompt, com estes acréscimos explícitos:
  - `Cotacao.abertura: float | None` — preço de abertura real do dia (R2).
    Fonte em runtime (Fase 2): brapi `regularMarketOpen`; Yahoo v8 não tem,
    usar o 1º candle 5m. Ausente → R2 não executa no gatilho nem no
    fechamento anterior: ENFILEIRA.
  - `Cotacao.sessao` e `Cotacao.houve_negocio_no_dia` são ENTRADAS do motor.
    Nenhuma fonte atual os produz; derivá-los é Fase 2 (registrar no ADR).
  - `Cotacao.minima`/`maxima` do dia opcionais (para o checador de faixa).
- **D-04 R3 depende de lado e tipo** (o ADR explicita):
  stop de venda executa a `min(gatilho, último)`; stop de compra a
  `max(gatilho, último)`; ALVO (limite) executa no limite, nunca melhor que
  o limite; nunca acima do último negócio na venda nem abaixo na compra.
- **D-05 R4** é uma função pura de validação (`validar_ordem_ao_salvar`)
  que devolve rejeição com código 422 e sugestão "vender a mercado" —
  o motor não executa nada ali. A rota HTTP é Fase 2.
- **D-06 R5/T3**: execução no 1º tick válido após a lacuna com
  `atrasada=True`; `hora_gatilho` reconstruída a partir de candles 5m
  quando fornecidos (entrada opcional do `estado`), senão `None` com motivo.
- **D-07 R6/T5 nesta fase é só decisão**: stop da ação com CALL vendida
  aberta gera decisão composta "duas pernas ou bloqueia" (as duas decisões
  com a mesma chave de grupo). Atomicidade transacional é do store: Fase 3.
- **D-08 R7/T4 nesta fase é só decisão pura**: processado só a partir do
  fim do pregão do dia de vencimento (default do motor: 18:00 BRT, decisão
  do Alex de 2026-12-12, alinhado a `pregao.AFTER_FIM`), comparando o
  fechamento do dia com o strike. Sem assumir estilo de exercício
  (americano/europeu); exercício antecipado fora de escopo.
  `ATRIBUICAO` contradiz o ADR-023 D1/D2 (recompra sintética pelo
  intrínseco): no ADR-028 fica **"proposto, aguarda o juiz de opções (Fase
  3)"**; o ADR-023 NÃO é editado nesta fase. O motor expõe as duas saídas
  (`VENCIMENTO_SEM_EXERCICIO`, `ATRIBUICAO`) como decisões, sem efeito.
- **D-09 R8 idempotência**: chave = hash estável de
  (`ordem_id`, data do pregão BRT, `regra_id`), nunca do timestamp do tick.
  T6 = mesma entrada → mesma chave, e o motor não emite EXECUTAR para chave
  já presente em `estado.chaves_executadas`.
- **D-10 R9 watchdog puro** (`avaliar_watchdog`): pregão aberto e mais de
  10 min sem tick → degradado. Reconciliar com a definição de 0.5
  (`agent.saude_laco`: vivo se `haS < intervalo × 2,5`; com intervalo de
  300 s dá 750 s = 12,5 min). O ADR registra a divergência e propõe a única
  definição para a Fase 4; nesta fase o motor usa 600 s como default
  parametrizável.
- **D-11 Calendário (Q3)**: tabela de sessões no próprio `boris_engine`
  (pré-abertura, leilão, contínuo, call de fechamento, after, fechado;
  meio-pregão e abertura tardia), com guardião que confere os feriados
  contra `app.pregao.feriados(ano)` (o guardião pode importar `app`; o
  pacote não). `exchange_calendars` só no `requirements-dev.txt` e numa
  venv lateral, como oráculo de T8, com `pytest.importorskip`. O código do
  calendário B3 no `exchange_calendars` é descoberto listando os nomes após
  instalar, não presumido. Horários sem fonte oficial da B3 lida = `[a
  confirmar]` + regra conservadora.
- **D-12 Venv**: a venv compartilhada (`/Users/acamerini/dev/borisv2/server/.venv`,
  Python 3.12.5, sem `coverage`/`pytest-cov`) NÃO recebe pacote novo.
  NautilusTrader, exchange_calendars, pandas, coverage e pytest-cov ficam
  numa venv lateral no scratchpad. Testes que dependem deles usam
  `pytest.importorskip`; a suíte canônica fica verde sem eles. A cobertura
  ≥ 90% do pacote é medida na venv lateral.
- **D-13 T7 (oráculo Nautilus), timebox**: uma tentativa de integração
  dentro do workflow da fase. Se ela não produzir execuções comparáveis,
  para, reporta e cai para casos escritos à mão a partir dos candles 5m
  (permitido pelo prompt sem escalar). Fixtures 5m cobrem 11/11–11/12.
- **D-14 Citações do ADR-028**: LEAN e NautilusTrader via clone esparso num
  commit fixo no scratchpad; cada linha da matriz cita
  `caminho::função@SHA` que um agente de fato abriu — o que não foi aberto
  não é citado. Regras B3 (horário de fechamento, exercício automático,
  meio-pregão) só com documento oficial lido; sem isso, `[a confirmar]`.
- **D-15 Checador de faixa**: função de teste que, sobre os candles 5m das
  fixtures, prova que toda execução de T1/T2 (e da variante T3) cai dentro
  da mínima–máxima do candle da hora de execução.
- **D-16 Fora da Fase 1**: grep do executor único (Fase 2), rotas HTTP,
  tabela `execucoes`, transação no store, push/health (Fase 4), MCP (Fase 5).

## Casos de referência (do prompt, recortados para a Fase 1)

- T1 RENT3 11/12 — ENFILEIRAR com `as_of` 10/12 17:00 e 27,16; EXECUTAR a
  27,89 na abertura real. Nunca 27,16.
- T2 MGLU3 04/12 — validação 422 para stop de venda 9,85 com mercado 9,75;
  variante stop 9,70 e preço 9,68 → execução ≤ 9,70 e ≤ último negócio.
- T3 VIVT3/WEGE3 10/12 — lacuna 10:00–12:42; retomada com `atrasada=True` e
  preço do 1º tick válido; watchdog degradado às 10:10.
- T4 VIVTL364W1 04/12 — strike 36,40; decisões puras de vencimento.
- T5 — decisão de duas pernas ou bloqueio (sem transação).
- T6 — mesmo tick 2× → 1 EXECUTAR.
- T7 — oráculo Nautilus (timeboxed, D-13).
- T8 — feriado e meio-pregão.

## Critérios de aceite da fase

1. `pytest server/tests/engine -q` verde na venv compartilhada (oráculos
   pulados) e na lateral (oráculos rodando).
2. Cobertura de linhas de `boris_engine` ≥ 90% (venv lateral).
3. Guardião de pureza verde; `grep -rn "from app\|import app" server/boris_engine` vazio.
4. `git diff --stat origin/main` não mostra nada em `server/app/` nem `web/`.
5. ADR-028 com a matriz situação × LEAN × Nautilus × B3 × regra adotada,
   cada célula citada ou `[a confirmar]`.
6. Suíte canônica `bash scripts/executar.sh --testes` verde.
