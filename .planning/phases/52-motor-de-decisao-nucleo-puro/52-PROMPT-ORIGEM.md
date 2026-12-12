Prompt — Motor de Decisão de Ordens do Boris (Claude Code)
Colar no Claude Code com o repositório `b3-agente` aberto. Rodar em plan mode. Orquestrador em Opus; subagentes conforme indicado.
<context> Você está no repositório `b3-agente` (produto exibido como **Boris+**, paper trading da B3; backend Python/FastAPI em `server/app/`, SQLite em volume no Railway, cliente iOS). Leia `CLAUDE.md` e os ADRs em `docs/` antes de propor qualquer coisa. Respeite ADR-004 (contrato de provedor de opções), ADR-016 (+ Adendo 8, viés de antecipação do trailing), ADR-020 (mydata) e o harness de backtest reconciliado do PR #71. Não contradiga ADR vigente sem propor adendo.
Incidente que motiva este trabalho (evidência real, conta do Alex)
Os logs de produção e os candles de 5 min mostram:

1. Loop do agente parado. Não há nenhum `[b3][agent] tick` nos logs até o deploy do PR #64 em 10/12 às 12:41 BRT ("fix(operador): ordens disparam…"). No primeiro tick depois do deploy, dois stops acumulados (VIVT3 e WEGE3) foram executados juntos. De 30/11 a 09/12, `snapshot-diario` gravou 0 de 15 todos os dias. Os stops de RENT3, VIVT3 e WEGE3 ficaram dias sem proteção.
2. Execução com preço inexistente. Em 11/12, o tick das 10:05:47 vendeu 500 RENT3 a 27,16, que é o fechamento de 10/12. Em 11/12 o papel abriu a 27,89 e a mínima foi 27,68; o primeiro candle do Yahoo é o das 10:10. A fonte era o Yahoo, que tem atraso de ~15 min.
3. Stop salvo acima do preço executado pelo valor do stop. Em 04/12 às 12:31, ao salvar um stop em `POST /api/carteira-stopalvo/MGLU3`, a venda de 3.000 MGLU3 saiu a 9,85, mas o mercado estava entre 9,70 e 9,84 (9,85 não negociou nesse período). Na sequência, o iOS fez 12× `PUT /api/position/MGLU3` → 404.
4. Vencimento de opção registrado como "COMPRA a R$ 0,00" às 10:00 do próprio dia do vencimento, antes do fim do pregão (RENTL359W2 em 11/12, VIVTL364W1 em 04/12). No VIVT, a call estava praticamente no preço de exercício.
5. Venda coberta sem atomicidade. Se o stop da ação dispara com a call vendida ainda aberta, a posição vira call descoberta.
6. `POST /api/carteira-stopalvo/*` leva de 8 a 13 s, o que indica busca de cotação síncrona no caminho de salvar.

Hoje existem pelo menos dois caminhos que decidem execução: o tick do agente e o endpoint de stop/alvo (provavelmente há um terceiro, para vencimento de opções). Isso é a causa-raiz estrutural. </context>
<decisions_locked>
Decisões já tomadas (não reabrir sem evidência)

* Onde o motor vive: um núcleo de decisão puro e determinístico (sem I/O, sem relógio global, sem rede), como pacote Python dentro deste repo (ex.: `server/app/engine/`, ou um pacote `boris_engine` no monorepo; proponha o melhor encaixe depois do recon).
* Executor único: só o loop do agente no servidor aplica decisões e grava no SQLite, numa única transação por decisão. O endpoint de stop/alvo passa a apenas validar e persistir a ordem; ele NUNCA executa.
* iOS: só exibe dados e alerta. NUNCA decide nem executa.
* MCP (`b-mcp`): fase final, somente leitura. Importa o mesmo núcleo e expõe ferramentas de simulação e explicação. NUNCA executa ordens nem escreve na carteira.
* Código reconhecido: reaproveitar ao máximo, sem acoplar o runtime:
   * Calendário de pregão B3 (feriados, sessões, leilões): `exchange_calendars` (calendário B3, verifique o código: provavelmente `BVMF`) ou `pandas_market_calendars`. Escolha um, verifique licença e versão no momento da instalação e não fixe versão de memória.
   * Semântica de execução: portar regras de modelos consagrados, lendo o código-fonte e citando arquivo e função no ADR: QuantConnect LEAN (modelo de execução de ações: stop com gap, mercado fechado, dado velho) e NautilusTrader (motor de casamento de ordens e simulador de ordens no próprio sistema, inclusive trailing).
   * NautilusTrader como oráculo de teste (dependência apenas do grupo dev/test): replay dos mesmos candles no motor de backtest dele para comparar as execuções com as nossas. Se a integração custar mais de ~1 dia, reporte e caia para casos de referência escritos à mão; não insista.
* Opções: a mecânica (vencimento, exercício, atribuição) passa por um subagente juiz com poder de veto antes de ser publicada (decisão anterior do projeto). O estilo de exercício (americano/europeu) fica pendente de confirmação na especificação de contrato da B3; não assuma nenhum dos dois. </decisions_locked>

<task> ## Objetivo Construir o **Motor de Decisão de Ordens**: uma função pura `decidir(estado, cotacoes, relogio, calendario) -> list[Decisao]` com regras explícitas, versionadas e testadas. Integrá-lo como executor único no loop do agente, com vigia de saúde (watchdog) e registro de decisão auditável.
Contrato mínimo de dados

* `Cotacao{ticker, preco, as_of (tz America/Sao_Paulo), fonte, sessao: pre|leilao|continuo|call|fechado, houve_negocio_no_dia: bool}`
* `Ordem{id, tipo: STOP_LOSS|STOP_GAIN|TRAILING|ALVO|VENCIMENTO, lado, ticker, qtd, gatilho, ancora_trailing?, perna_vinculada_id?}`
* `Decisao{ordem_id, acao: EXECUTAR|ENFILEIRAR|REJEITAR|NADA, regra_id, motivo}`
* `Execucao{ordem_id, preco_gatilho, hora_gatilho, preco_execucao, hora_execucao, cotacao_as_of, fonte, regra_id, versao_motor, atrasada: bool, chave_idempotencia}`. Persistir todos os campos; mudança de schema só aditiva.

Regras-base (confirmar ou ajustar no ADR, citando a fonte de cada uma)

* R1 Frescor: só executa com `sessao=continuo`, `houve_negocio_no_dia=true` e `agora - as_of ≤ 15 min`. Fora disso → `ENFILEIRAR`.
* R2 Gap: se o stop de venda for atravessado na abertura, executa pelo preço de abertura real, nunca pelo gatilho e nunca pelo fechamento anterior.
* R3 Pregão contínuo: execução pelo pior entre o gatilho e o preço atual (sem execução "melhor que o mercado").
* R4 Stop do lado errado na hora de salvar: a API rejeita (422) com sugestão de "vender a mercado". Isso nunca vira execução implícita.
* R5 Atraso: se o gatilho ocorreu num tick perdido, a execução sai no próximo tick válido, com `atrasada=true` e `hora_gatilho` reconstruída a partir dos candles quando possível.
* R6 Perna vinculada: stop da ação com call vendida aberta → recompra a call e vende a ação na mesma transação, ou bloqueia. Nunca deixar call descoberta.
* R7 Vencimento: processado só depois do fim do pregão do dia de vencimento (confirmar horário e regra de exercício automático no regulamento da B3). Gera `VENCIMENTO_SEM_EXERCICIO` ou `ATRIBUICAO` (entrega da ação ao preço de exercício), nunca `COMPRA a 0,00`.
* R8 Idempotência: cada decisão tem chave única; reprocessar um tick nunca duplica execução.
* R9 Watchdog: durante o pregão, mais de 10 min sem tick → `health` degradado + log `ERROR` + push para o admin. Snapshot diário com `gravadas < total` → `ERROR`, não `INFO`. </task>

<phases> ## Fases (pare ao fim de cada uma e mostre o diff e o resultado dos testes) 0. **Recon (subagente Explore, read-only).** Mapear todo caminho que hoje decide ou grava execução (tick do agente, `carteira-stopalvo`, vencimento de opções, trailing do ADR-016), a origem do `executadas=` no log, o provedor de cotação usado no tick e o harness do PR #71. Entregar: mapa arquivo→função, lista de divergências com as regras R1–R9 e um **plano**. **Aguardar minha aprovação.** 1. **Núcleo puro + casos de referência.** Implementar o motor e os testes abaixo. Ainda sem integração. 2. **Integração.** Tick usa o motor como executor único; `carteira-stopalvo` vira validar+persistir (e deve responder em menos de 1 s, sem buscar cotação de forma síncrona). Remover os caminhos de execução duplicados. 3. **Opções.** R6 e R7, com o juiz de opções (subagente Opus) revisando e com poder de veto. Registrar o veredito no ADR. 4. **Observabilidade.** R9, novos campos na resposta de histórico da API e rótulos de evento (`STOP`, `STOP_MÓVEL`, `ALVO`, `VENCIMENTO`, `ATRIBUIÇÃO`, `ZERAGEM`) para o iOS consumir. A mudança de UI no iOS fica em prompt separado. 5. **MCP somente leitura.** No `b-mcp`: `simular_ordem`, `explicar_execucao(execucao_id)` e `checar_frescor(ticker)`, importando o mesmo núcleo. Sem nenhuma ferramenta de escrita. </phases>
<acceptance_tests>
Casos de referência obrigatórios (valores reais de mercado)

* T1 RENT3 11/12: posição comprada de 500 a 32,53, stop em 28,00. Cotação às 10:05 com `as_of`=10/12 17:00 e preço 27,16 → `ENFILEIRAR` (R1). Primeiro negócio de 11/12 com abertura 27,89 → `EXECUTAR` a 27,89 (R2). Nunca 27,16.
* T2 MGLU3 04/12: mercado a 9,75 e usuário salva stop de venda em 9,85 → API 422 (R4). Variante: stop salvo em 9,70 e o preço cai para 9,68 → execução ≤ 9,70 e nunca acima do último negócio (R3).
* T3 Loop parado (VIVT3/WEGE3 10/12): simular uma lacuna de ticks das 10:00 às 12:42. Na retomada, executar com `atrasada=true` e preço do primeiro tick válido. Watchdog disparado às 10:10.
* T4 Vencimento VIVTL364W1 04/12: call vendida, strike 36,40. Ação fecha abaixo do strike → `VENCIMENTO_SEM_EXERCICIO`, processado depois do fechamento. Variante com fechamento ≥ strike → `ATRIBUICAO`.
* T5 Perna vinculada: stop da ação dispara com call vendida aberta → as duas pernas saem na mesma transação. Se a transação falhar, nada é gravado.
* T6 Idempotência: o mesmo tick processado 2× produz 1 execução.
* T7 Oráculo: replay de RENT3, VIVT3, WEGE3 e MGLU3 de 01/12 a 11/12 (candles de 5 min) no motor e no NautilusTrader. Execuções iguais dentro de 1 tick de preço; divergências listadas e justificadas no ADR.
* T8 Calendário: feriado da B3 e meio-pregão retornam `sessao=fechado` ou o horário correto.

Verificação executável

* `pytest server/tests/engine -q` verde; cobertura do módulo do motor ≥ 90% de linhas.
* Harness do PR #71 roda os cenários T1–T4 e reporta zero execuções fora da faixa máxima–mínima do candle.
* `grep` prova que não resta nenhum caminho de execução fora do executor único (incluir o comando no relatório). </acceptance_tests>

<constraints> ## Restrições - **NUNCA** fazer deploy em produção, tocar no SQLite de produção ou rodar migração destrutiva. Schema só aditivo, com migração reversível. - **NUNCA** adicionar NautilusTrader ou LEAN como dependência de runtime. NautilusTrader só no grupo dev/test; LEAN só como leitura de código. - **NUNCA** mudar `B3_OPTIONS_PROVIDER` nem fazer a virada do mydata; isso está fora do escopo. - **NUNCA** inventar regra da B3. Sem fonte oficial, marcar `[a confirmar]` no ADR e seguir com a regra mais conservadora. - Escrever **ADR-021 "Semântica de ordens"** com a matriz situação × fonte (LEAN / Nautilus / B3 / regra adotada), citando arquivo e função dos repositórios lidos. - **Parar e me chamar** se: houver mais de 3 caminhos de execução; a integração com o Nautilus passar de ~1 dia; o juiz de opções vetar; ou uma regra exigir mudar ADR vigente. - Contexto: investigação pesada em subagente (Explore ou Haiku/Sonnet); implementação em Sonnet; orquestração e juiz de opções em Opus. Usar `/compact` por volta de 50% de contexto. </constraints>
<output_format>
Ao fim de cada fase, entregar

1. Resumo de 5 linhas do que mudou.
2. Diff ou lista de arquivos alterados.
3. Saída dos testes.
4. Riscos e dívidas abertas.
5. O que precisa da minha decisão. </output_format>

🎯 Target: Claude Code (plan mode, Opus como orquestrador) · 💡 Unifica os 3 caminhos de execução num núcleo puro com regras citadas na fonte, usa LEAN/Nautilus como referência e oráculo sem acoplar runtime, e trava a aceitação em testes com os preços reais do incidente.
Setup: confirme que os ADR-004/016/020 e o harness do PR #71 estão em `docs/` e no `main` antes de colar.
This prompt is for an agentic tool with real system access. Review the scope locks, forbidden actions, and stop conditions before pasting. Confirm file paths, directories, and permissions match the actual project.
