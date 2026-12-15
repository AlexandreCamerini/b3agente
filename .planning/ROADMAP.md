# Roadmap: Boris+ (b3-agente)

## Milestones

- ✅ **v1.0 Revisão Geral** — Phase 1 (shipped 2026-08-18) — [detalhes](milestones/v1.0-ROADMAP.md)
- ✅ **v1.1 Realismo de Mercado + Correções** — Phases 2-8 (shipped 2026-08-23) — [detalhes](milestones/v1.1-ROADMAP.md)
- ✅ **v1.2 Camada de opções ancorada na carteira** — Phases 0, 10, 11 (shipped 2026-08-28) — [detalhes](milestones/v1.2-ROADMAP.md)
- ✅ **v1.3 Cap comercial (plano gratuito)** — Phases 12-13 (shipped 2026-08-31) — [detalhes](milestones/v1.3-ROADMAP.md)
- ✅ **v1.5 Redesenho de UI — simplificação e acessibilidade** — Phases 20-23 (shipped 2026-09-06) — [detalhes](milestones/v1.5-ROADMAP.md)
- ✅ **v1.4 Opções v2** — Phases 15-19, 24-32 (shipped 2026-09-19) — [detalhes](milestones/v1.4-ROADMAP.md)
- ✅ **v1.6 Simplificação da aba Opções** — Phases 33-34 (shipped 2026-09-20) — [detalhes](milestones/v1.6-ROADMAP.md)
- ✅ **v1.7 Confiabilidade explicativa da aba Opções** — Phases 35-37 (shipped 2026-09-22) — [detalhes](milestones/v1.7-ROADMAP.md)
- ✅ **v1.8 Didática ampliada + continuidade da aba Opções** — Phases 38-41 (shipped 2026-09-25) — [detalhes](milestones/v1.8-ROADMAP.md)
- ✅ **v1.9 Jornada de Decisão** — Phases 42-43 (shipped 2026-09-27) — [detalhes](milestones/v1.9-ROADMAP.md)
- 🚧 **v2.0 Estruturas de opções na carteira** — Phases 44-47 (iniciada 2026-09-29)

## Phases

<details>
<summary>✅ v1.0 Revisão Geral (Phase 1) — SHIPPED 2026-08-18</summary>

- [x] Phase 1: Auditoria Diagnóstica Consolidada (6/6 plans) — completed 2026-08-18

</details>

<details>
<summary>✅ v1.1 Realismo de Mercado + Correções (Phases 2-8) — SHIPPED 2026-08-23</summary>

- [x] Phase 2: Realismo de Mercado (7/7 plans) — completed 2026-08-19
- [x] Phase 3: Correção Crítico + Alto (6/6 plans) — completed 2026-08-19
- [x] Phase 4: Correção Médio — Storyline & UX (7/7 plans) — completed 2026-08-22
- [x] Phase 5: Correção Médio — Código, Gate & Admin (8/8 plans) — completed 2026-08-23
- [x] Phase 6: Instrumentação de Assertividade (ADR-015) (5/5 plans) — completed 2026-08-21
- [x] Phase 7: Seleção Dinâmica por Desempenho Histórico (ADR-017 Bloco 1) (6/6 plans) — completed 2026-08-21
- [x] Phase 8: Interface e IA da Seleção Dinâmica (ADR-017 Bloco 3/4) (5/5 plans) — completed 2026-08-21

Full phase details: [milestones/v1.1-ROADMAP.md](milestones/v1.1-ROADMAP.md)

</details>

<details>
<summary>✅ v1.2 Camada de opções ancorada na carteira (Phases 0, 10, 11) — SHIPPED 2026-08-28</summary>

- [x] Phase 0: Precondições (2/2 plans) — completed 2026-08-28
- [x] Phase 10: Ponte gatilho→put (3/3 plans) — completed 2026-08-28
- [x] Phase 11: Ciclo de vida e monitoramento (3/3 plans) — completed 2026-08-28

Numeração de fase não-sequencial deliberada (Fase 0 = precondição midstream;
Fase 10 = continuação lógica da Fase 9, standalone; sem renumeração
contígua). Execução autônoma noturna sob contrato de autonomia — ver
`.planning/notes/RELATORIO-NOTURNO-v1.2.md` e
`.planning/notes/decisoes-autonomas-v1.2.md`.

Full phase details: [milestones/v1.2-ROADMAP.md](milestones/v1.2-ROADMAP.md)

</details>

<details>
<summary>✅ v1.3 Cap comercial (plano gratuito) (Phases 12-13) — SHIPPED 2026-08-31</summary>

- [x] Phase 12: Limites do plano gratuito ativos (3/3 plans) — completed 2026-08-29
- [x] Phase 13: Uso real visível na interface + enforcement no iOS (5/5 plans) — completed 2026-08-31

Achado próprio do code review pós-Fase 13: gate fail-closed do iOS (CAP-12)
comparava a contagem do servidor em vez da do aparelho — corrigido e
mutation-tested antes de fechar a fase (`101335e`). CAP-12 vale para builds
novos; instalações já ativas no TestFlight só recebem o fix num build novo
distribuído pelo Alex (pendência nomeada em `13-05-SUMMARY.md`).

Full phase details: [milestones/v1.3-ROADMAP.md](milestones/v1.3-ROADMAP.md)

</details>

<details>
<summary>✅ v1.5 Redesenho de UI — simplificação e acessibilidade (Phases 20-23) — SHIPPED 2026-09-06</summary>

- [x] Phase 20: Fundação estrutural e tipográfica (4/4 plans) — completed 2026-09-05
- [x] Phase 21: Duplicação removida e Portfólio consolidado (4/4 plans) — completed 2026-09-06
- [x] Phase 22: Componentes compartilhados (trilho, ícones, mascote) (4/4 plans) — completed 2026-09-06
- [x] Phase 23: Motion com propósito e ilustração unificada (4/4 plans) — completed 2026-09-06

Nenhum requirement do v1.4 foi tocado por este milestone (invariante técnico
declarado no kickoff: só `web/src/`, sem alteração de motor/API/backend).
Débito técnico não-bloqueante e itens de verificação humana pendentes:
ver `.planning/milestones/v1.5-MILESTONE-AUDIT.md` e `20-HUMAN-UAT.md`.

Full phase details: [milestones/v1.5-ROADMAP.md](milestones/v1.5-ROADMAP.md)

</details>

<details>
<summary>✅ v1.4 Opções v2 (Phases 15-19, 24-32) — SHIPPED 2026-09-19</summary>

- [x] Phase 15: Motor de proposta (arquitetura interna) (4/4 plans) — completed 2026-09-02
- [x] Phase 16: Biblioteca de estruturas (4/4 plans) — completed 2026-09-03
- [x] Phase 17: Fluxo de aceite (6/6 plans, código) — completed 2026-09-03 (checkpoint humano adiado, não reprovado)
- [x] Phase 18: Seção de Opções em Posições (5/5 plans, código) — completed 2026-09-03 (checkpoint humano parcial)
- [x] Phase 19: Motor multi-candidato (4/4 plans, código) — completed 2026-09-04 (checkpoint humano pendente, ver ressalva)
- [x] Phase 24: Aba Opções sobre MCP — análise e criação de setups (12/13 plans) — completed 2026-09-12
- [x] Phase 25: Planos comerciais (6/6 plans) — completed 2026-09-12
- [~] Phase 26: Otimização de UX e da camada de IA (1/6 plans — só Fase A; B2/B3/C1/C2/C3 backlog) — completed (parcial) 2026-09-12
- [x] Phase 27: Aba Opções sobre a carteira (5/5 plans) — completed 2026-09-13
- [x] Phase 28: Sub-aba "Operar" e extração de `PropostaLastreada` (3/3 plans) — completed 2026-09-13
- [x] Phase 29: Opção a descoberto com flag opt-in (3/3 plans) — completed 2026-09-13
- [x] Phase 30: Curadoria de IA das 4 melhores estruturas (4/4 plans) — completed 2026-09-14
- [x] Phase 31: Varredura de oportunidades de opções (4/4 plans) — completed 2026-09-14
- [x] Phase 32: Consolidação das operações de opções na aba Opções (5/5 plans) — completed 2026-09-16

Numeração de fase não-contígua e deliberada: Fases 15-19 continuam a partir
da última fase standalone (14); Fases 24-32 nascem standalone cada uma,
pulando as Fases 20-23 (v1.5, executado em paralelo no mesmo branch sem
tocar o v1.4). Fase 26 está PARCIALMENTE completa (só "Fase A", 26-01) —
B2/B3/C1/C2/C3 nunca executados, carregados como backlog geral do produto
em `26-CONTEXT.md`, não como escopo shippado desta milestone. Checkpoints
humanos das Fases 17/18/19 (roteiro de `checkpoints-pendentes-fase-17-18-19.md`)
nunca fecharam individualmente ao vivo; o item de multi-candidato lado a
lado (Fase 19) segue sem confirmação em navegador real mesmo na verificação
da última fase da milestone (`32-VERIFICATION.md`, 2026-09-16). Detalhe
completo, decisões e tech debt: [milestones/v1.4-ROADMAP.md](milestones/v1.4-ROADMAP.md).

</details>

<details>
<summary>✅ v1.6 Simplificação da aba Opções (Phases 33-34) — SHIPPED 2026-09-20</summary>

- [x] Phase 33: Extração dos 5 jobs em componentes próprios (5/5 plans, verified 7/7) — completed 2026-09-20
- [x] Phase 34: Navegação hub + workspace (4/4 plans) — completed 2026-09-20

Full phase details: [milestones/v1.6-ROADMAP.md](milestones/v1.6-ROADMAP.md)

</details>

<details>
<summary>✅ v1.7 Confiabilidade explicativa da aba Opções (Phases 35-37) — SHIPPED 2026-09-22</summary>

- [x] Phase 35: Jornada Guiada do Workspace (3/3 plans) — completed 2026-09-21
- [x] Phase 36: Motor de Payoff Genérico (2/2 plans) — completed 2026-09-21
- [x] Phase 37: Gráfico de Payoff e Explicação Confiáveis (5/5 plans) — completed 2026-09-22

Publicado em dois carimbos: `F10-20260921-01` (Fase 35) e `F10-20260922-01`
(Fase 37). Pendência não-bloqueante registrada: verificação visual em
produção com dado real do gráfico corrigido (checkpoint da Fase 37 fechou
com evidência automática, não visual — ver `STATE.md`).

Full phase details: [milestones/v1.7-ROADMAP.md](milestones/v1.7-ROADMAP.md)

</details>

<details>
<summary>✅ v1.8 Didática ampliada + continuidade da aba Opções (Phases 38-41) — SHIPPED 2026-09-25</summary>

- [x] Phase 38: KB Didática ampliada (6/6 plans) — completed 2026-09-23
- [x] Phase 39: Reestruturação de navegação da aba Opções (6/6 plans) — completed 2026-09-24
- [x] Phase 40: Continuidade da aba Opções (2/2 plans) — completed 2026-09-25
- [x] Phase 41: Consolidação de registros de tela (3/3 plans) — completed 2026-09-25

Publicado em quatro carimbos (`F10-20260923-01`, `F10-20260924-01`,
`F10-20260925-01`, `F10-20260925-02`), todas as fases com checkpoint humano
aprovado ao vivo. Achados de inconsistência da Fase 41 (D-04) registrados e
deliberadamente não corrigidos — ver `41-02-SUMMARY.md`.

Full phase details: [milestones/v1.8-ROADMAP.md](milestones/v1.8-ROADMAP.md)

</details>

<details>
<summary>✅ v1.9 Jornada de Decisão (Phases 42-43) — SHIPPED 2026-09-27</summary>

- [x] Phase 42: Crítico — cor, chip único e ordem de leitura (6/6 plans) — completed 2026-09-27
- [x] Phase 43: Refinamento — copy por modo, KpiBlock e ritmo (6/6 plans, incl. gap 43-06) — completed 2026-09-27

Publicado em dois carimbos: `F10-20260927-01` (Fase 42) e `F10-20260927-03`
(Fase 43 — o bump `-02` nunca foi ao ar). Ambas as fases fecharam com
checkpoint humano aprovado ao vivo pelo Alex. CHIP-03 teve premissa factual
corrigida durante a execução (KpiBlock/KpiCell eram código morto desde a
qa/49) — ver `v1.9-REQUIREMENTS.md`.

Full phase details: [milestones/v1.9-ROADMAP.md](milestones/v1.9-ROADMAP.md)

</details>

## Progress

| Phase | Milestone | Status | Completed |
|-------|-----------|--------|-----------|
| 1. Auditoria Diagnóstica Consolidada | v1.0 | Complete | 2026-08-18 |
| 2. Realismo de Mercado | v1.1 | Complete | 2026-08-19 |
| 3. Correção Crítico + Alto | v1.1 | Complete | 2026-08-19 |
| 4. Correção Médio — Storyline & UX | v1.1 | Complete | 2026-08-22 |
| 5. Correção Médio — Código, Gate & Admin | v1.1 | Complete | 2026-08-23 |
| 6. Instrumentação de Assertividade (ADR-015) | v1.1 | Complete | 2026-08-21 |
| 7. Seleção Dinâmica por Desempenho Histórico (ADR-017 Bloco 1) | v1.1 | Complete | 2026-08-21 |
| 8. Interface e IA da Seleção Dinâmica (ADR-017 Bloco 3/4) | v1.1 | Complete | 2026-08-21 |
| 9. Centralização de dados de mercado (mydata_client.py) | standalone | Complete | 2026-08-27 |
| 0. Precondições | v1.2 | Complete | 2026-08-28 |
| 10. Ponte gatilho→put | v1.2 | Complete | 2026-08-28 |
| 11. Ciclo de vida e monitoramento | v1.2 | Complete | 2026-08-28 |
| 12. Limites do plano gratuito ativos | v1.3 | Complete | 2026-08-29 |
| 13. Uso real visível na interface + enforcement no iOS | v1.3 | Complete | 2026-08-31 |
| 14. Opções lastreadas — venda coberta e put de proteção | standalone | Complete (em produção) | 2026-08-31 |
| 15. Motor de proposta (arquitetura interna) | 4/4 | Complete   | 2026-09-02 |
| 16. Biblioteca de estruturas | 4/4 | Complete   | 2026-09-03 |
| 17. Fluxo de aceite | 6/6 | Complete (código; checkpoint humano adiado) | 2026-09-03 |
| 18. Aba Opções | 5/5 | Complete (código; checkpoint humano parcial) | 2026-09-03 |
| 19. Motor multi-candidato | 4/4 | Complete (código; checkpoint humano pendente) | 2026-09-04 |
| 20. Fundação estrutural e tipográfica | 4/4 | Complete    | 2026-09-05 |
| 21. Duplicação removida e Portfólio consolidado | 4/4 | Complete    | 2026-09-06 |
| 22. Componentes compartilhados (trilho, ícones, mascote) | 4/4 | Complete    | 2026-09-06 |
| 23. Motion com propósito e ilustração unificada | 4/4 | Complete    | 2026-09-06 |
| 24. Aba Opções sobre MCP — análise e criação de setups | 12/13 | Complete (24-05 nunca rodou como plano; publicado empacotado) | 2026-09-12 |
| 25. Planos comerciais — acesso por função e limites por plano | 6/6 | Complete | 2026-09-12 |
| 26. Otimização de UX e da camada de IA | 1/6 | Partial (só Fase A; B2/B3/C1/C2/C3 backlog) | 2026-09-12 |
| 27. Aba Opções sobre a carteira | 5/5 | Complete | 2026-09-13 |
| 28. Sub-aba "Operar" e extração de `PropostaLastreada` | 3/3 | Complete | 2026-09-13 |
| 29. Opção a descoberto com flag opt-in | 3/3 | Complete | 2026-09-13 |
| 30. Curadoria de IA das 4 melhores estruturas | 4/4 | Complete (30-04 sem SUMMARY — bookkeeping) | 2026-09-14 |
| 31. Varredura de oportunidades de opções | 4/4 | Complete | 2026-09-14 |
| 32. Consolidação das operações de opções na aba Opções | 5/5 | Complete | 2026-09-16 |
| 33. Extração dos 5 jobs em componentes próprios | 5/5 | Complete (verified, 7/7) | 2026-09-20 |
| 34. Navegação hub + workspace | 4/4 | Complete (verified, checkpoint humano aprovado ao vivo) | 2026-09-20 |
| 35. Jornada Guiada do Workspace | 3/3 | Complete (checkpoint humano aprovado ao vivo) | 2026-09-21 |
| 36. Motor de Payoff Genérico | 2/2 | Complete | 2026-09-21 |
| 37. Gráfico de Payoff e Explicação Confiáveis | 5/5 | Complete (checkpoint com ressalva — ver STATE.md) | 2026-09-22 |
| 38. KB Didática ampliada | 6/6 | Complete (publicado, checkpoint humano aprovado ao vivo) | 2026-09-23 |
| 39. Reestruturação de navegação da aba Opções | 6/6 | Complete (publicado `F10-20260924-01`, checkpoint humano aprovado ao vivo, override D-03 → "Destacadas") | 2026-09-24 |
| 40. Continuidade da aba Opções | 2/2 | Complete (publicado `F10-20260925-01`, checkpoint humano aprovado ao vivo, DP-1) | 2026-09-25 |
| 41. Consolidação de registros de tela | 3/3 | Complete (publicado `F10-20260925-02`, checkpoint humano aprovado ao vivo, achados D-04 não corrigidos) | 2026-09-25 |
| 42. Crítico — cor, chip único e ordem de leitura | 6/6 | Complete (publicado `F10-20260927-01`, checkpoint humano aprovado ao vivo, DP-1..DP-4) | 2026-09-27 |
| 43. Refinamento — copy por modo, KpiBlock e ritmo | 6/6 | Complete (publicado `F10-20260927-03`, checkpoint humano aprovado ao vivo, DP-1..DP-3, gap 43-06) | 2026-09-27 |

## Phase Details

### Phase 9: Centralização de dados de mercado (mydata_client.py) — standalone, fora de v1.0/v1.1/v1.2/v1.3

**Goal:** Implementar `mydata_client.py` consumindo `GET /v1/cotacoes/{ticker}` e `GET /v1/opcoes/{ticker}` do cvm-financas (`mydata.acamerini.app`). Migrar COTAHIST diário (aposenta `b3_historical.py`/ADR-019) e Opções/IV (substitui `options_provider_yahoo.py`, mantém ADR-004 sem reabrir via `providerStatus`). Redefinir brapi como fonte exclusiva de cotação spot ao vivo (ADR-008 com escopo reduzido). Yahoo intraday 15min fica intocado (ADR-001 sem mudança). Critério de aceite obrigatório: medir rate-limit real (60/min·2.000/dia) contra padrão de uso antes de desligar Yahoo/brapi nas fatias migradas — ver [.planning/todos/pending/medir-rate-limit-mydata.md](todos/pending/medir-rate-limit-mydata.md) e [.planning/notes/boris-pp-centralizacao-dados-mydata.md](notes/boris-pp-centralizacao-dados-mydata.md) para a decisão completa com evidência.
**Requirements**: TBD
**Depends on:** Phase 8
**Plans:** 6/6 plans complete

Plans:
**Wave 1**

- [x] 09-01-PLAN.md — mydata_client.py (auth X-API-Key, paginação por cursor, mapeamento COTAHIST→candle) + mydata_budget.py (60/min · 2.000/dia)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 09-02-PLAN.md — MydataProvider na fatia diária + fallback vira cadeia mydata→brapi→Yahoo com gate de fatia/cota por elo
- [x] 09-03-PLAN.md — options_provider_mydata (IV e gregas do hub) + seletor options_provider + troca dos 8 call sites

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 09-04-PLAN.md — medição obrigatória do rate-limit real contra 60/min · 2.000/dia, com veredito publicado

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 09-05-PLAN.md — aposentadoria da ingestão paralela de COTAHIST (checkpoint de decisão) + ADR-020

**Wave 5** *(blocked on Wave 4 completion)*

- [x] 09-06-PLAN.md — rótulos de fonte no front + bump/publicar-web + checkpoint da virada de produção

**Status pós-checkpoint:** virada de produção `adiada` — `B3_CANDLE_PROVIDER`/`B3_OPTIONS_PROVIDER` seguem em `brapi`/`yahoo`. Perna ao vivo da medição rodou em 2026-08-28 (chave confirmada autenticando), mas o pico/min (148 projetado vs. 60/min) segue sem mitigação. Ver `docs/MEDICAO-Mydata-2026-08-27.md` e `.planning/todos/pending/medir-rate-limit-mydata.md`.

### Phase 14: Opções lastreadas — venda coberta e put de proteção sobre posições da carteira — standalone, CONCLUÍDA e em produção (2026-08-31)

**Goal:** Redesenhar a mecânica de opções do zero para só permitir operações lastreadas por posição real da carteira: venda de CALL coberta (com lote-lastro travado enquanto a call estiver aberta, nunca simula atribuição/exercício — call sempre fecha antes do vencimento) e compra de PUT de proteção, ambas guiadas pela análise técnica do próprio ativo-lastro. UI vira proposta pronta (estilo card de decisão) + cadeia expansível. Estudo explica sem executar, Operador executa. Entra no Patrimônio Total/P&L da Carteira. Não reaproveita put_bridge/put_lifecycle (ADR-021, decisão de sombra) nem setOptionStop/setOptionAlvo (código morto hoje). **Atualização 2026-08-31:** WR-01 resolvido (lock, PR #28) e `B3_OPTIONS_PROVIDER=mydata` virou produção de verdade — verificado ao vivo (`providerStatus: "ok"`, cadeia real com Greeks). `B3_CANDLE_PROVIDER` continua `brapi` (ADR-008 intacto, decisão explícita do Alex). Decisões completas: [.planning/notes/opcoes-mecanica-lastreada-decisoes.md](notes/opcoes-mecanica-lastreada-decisoes.md). Fechamento: [docs/adr/023-opcoes-lastreadas.md](../docs/adr/023-opcoes-lastreadas.md) (Nota aditiva 2026-08-31).
**Requirements**: TBD
**Depends on:** Phase 13
**Plans:** 8/8 plans complete + fix WR-01 pós-fase (PR #28)

Plans:
**Wave 1**

- [x] 14-01-PLAN.md — Provedor de opções mock + trava de lastro no motor (`qtyTravada`, `qty_livre`, guardas de venda)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 14-02-PLAN.md — Operações lastreadas no motor: abrir/fechar CALL coberta e comprar PUT de proteção

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 14-03-PLAN.md — Motor de proposta determinística, vocabulário por modo e as três rotas HTTP
- [x] 14-04-PLAN.md — Liquidação forçada no vencimento (sem atribuição) e ramo lastreado no ciclo do agente

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 14-05-PLAN.md — Paridade dos dois stores do front + Patrimônio Total com as pernas lastreadas

**Wave 5** *(blocked on Wave 4 completion)*

- [x] 14-06-PLAN.md — Card de proposta no AtivoCard, cadeia expansível e split Estudo × Operador

**Wave 6** *(blocked on Wave 5 completion)*

- [x] 14-07-PLAN.md — Carteira: badge de trava, venda limitada ao livre, aviso de liquidação, patrimônio

**Wave 7** *(blocked on Wave 6 completion)*

- [x] 14-08-PLAN.md — ADR-023, verificação ponta a ponta com o mock, publicação e checkpoint humano

---

v1.5 Redesenho de UI (Phases 20-23) shipped em 2026-09-06 — ver
[milestones/v1.5-ROADMAP.md](milestones/v1.5-ROADMAP.md). v1.4 Opções v2
(Phases 15-19, 24-32) shipped em 2026-09-19, com ressalvas documentadas —
ver [milestones/v1.4-ROADMAP.md](milestones/v1.4-ROADMAP.md). v1.6
Simplificação da aba Opções (Phases 33-34) shipped em 2026-09-20 — ver
[milestones/v1.6-ROADMAP.md](milestones/v1.6-ROADMAP.md). v1.7
Confiabilidade explicativa da aba Opções (Phases 35-37) shipped em
2026-09-22 — ver [milestones/v1.7-ROADMAP.md](milestones/v1.7-ROADMAP.md).

v1.8 Didática ampliada + continuidade da aba Opções (Phases 38-41) shipped
em 2026-09-25 — ver [milestones/v1.8-ROADMAP.md](milestones/v1.8-ROADMAP.md).

v1.9 Jornada de Decisão (Phases 42-43) shipped em 2026-09-27 — ver
[milestones/v1.9-ROADMAP.md](milestones/v1.9-ROADMAP.md).

## v2.0 Estruturas de opções na carteira (Phases 44-47) — EM ANDAMENTO

Requirements: `.planning/REQUIREMENTS.md`. Mock: https://claude.ai/artifact/JEpy5VmkoddNTHyVYnYWZc

- [x] Phase 44: Motor — estrutura por ativo (ESTR-01..06)
- [x] Phase 45: Card de posição estruturada (CARD-01..06) — concluída em código 2026-09-30; validação em aparelho pendente (backend da Fase 44 ainda não em produção)
- [x] Phase 46: Carteira v6 — card de posição com modos Estudo e Operador (CART6-01..07) (completed 2026-10-02)
- [x] Phase 46.1: Fechamento das ressalvas da 46 (G-07, G-08, AL-01, AL-02) (completed 2026-10-06)
- [x] Phase 47: Didática — expectativa matemática × taxa de acerto (DIDA-01..02) (completed 2026-10-07)
- [x] Phase 48: Opções, caminho B — redesenho da aba Opções (hub → ativo + escada por objetivo) — numerada 48 por ordem de abertura; execução recomendada ANTES da 47 (completed 2026-10-06)
- [x] Phase 49: Anatomia da perna — card que explica cada perna (frase, pior caso, equilíbrio, prazo, curva de payoff) e gráfico total com "sem esta perna" antes de decidir/encerrar; depende da aprovação do checkpoint 48-17 (completed 2026-10-06)

### Phase 44: Motor — estrutura por ativo

**Goal:** o backend entrega, por ativo, todas as pernas e a leitura determinística da estrutura (resultado, faixa, estado, motivos), sem estimar nada.
**Requirements:** ESTR-01, ESTR-02, ESTR-03, ESTR-04, ESTR-05, ESTR-06
**Success criteria:**

1. Ativo com put + call abertas retorna as 2 pernas e classifica como collar (hoje só a primeira).
2. Resultado = P&L das ações + prêmio marcado a mercado; prêmio sem cotação devolve `null` e "incompleto", nunca 0.
3. Faixa no vencimento (piso/teto, perda/ganho máx.) bate com a conta pelos strikes em teste unitário; `null` quando indeterminável.
4. Estrutura aberta com gate de liquidez reprovado vira `aberta_sem_proposta` e não some; motivos distintos, frases só de `skill_ref.py` com paridade em `copy.js`.

**Modelo:** Sonnet executa/verifica; Opus só orquestra e planeja.

### Phase 45: Card de posição estruturada

**Goal:** o card de Posições mostra a estrutura inteira, com estados claros, sem aviso falso.
**Requirements:** CARD-01, CARD-02, CARD-03, CARD-04, CARD-05, CARD-06
**Depends on:** Phase 44
**Success criteria:**

1. UGPA3 (ações + put + call) mostra "collar", resultado total, régua de faixa e as 2 pernas visíveis.
2. Nenhum "sem stop" nem `R:R —` para estrutura protegida; piso/teto em texto do motor.
3. Os 5 estados renderizam; "Encerrar" bloqueado com motivo quando o prêmio está indisponível.
4. Estudo e Operador × claro/escuro passam contraste AA; `vite build` e guardiões verdes.

**UI hint:** yes (UI-SPEC a partir do mock)
**Plans:** 5 plans (4 ondas; App.jsx serializa as ondas 2-3)

Plans:

- [x] 45-01-PLAN.md — vocabulário ESTRUTURA_CARD (skill_ref.py↔copy.js), "collar" no lugar de "trava protetora", nota D-11 em CARD-06 (onda 1)
- [x] 45-02-PLAN.md — lógica pura do card (estruturaCard.js) + one-shot goOpcoes("oportunidades", {abrirTicker}) + verificação do destino do Encerrar (onda 1)
- [x] 45-03-PLAN.md — busca da estrutura, estados carregando/falha e CardPosicaoEstruturada (chips, resultado, estado, pernas, fonte, Encerrar) (onda 2)
- [x] 45-04-PLAN.md — régua de faixa, limites/contexto sem aviso falso, TravaPill em contorno, guardiões AA/SP (onda 3)
- [x] 45-05-PLAN.md — verificação final + checkpoint humano (4 combinações, M1, P4) (onda 4)

### Phase 46: Carteira v6 — card de posição com modos Estudo e Operador

**Goal:** o card de posição da Carteira segue o protótipo aprovado v6 — um visual e um estado no card fechado, flip Ação/Opções no aberto, e camada didática por modo (Estudo: simulador "e se?" e termos tocáveis; Operador: payoff e grade com a conta) — com todo cálculo no backend.
**Requirements:** CART6-01, CART6-02, CART6-03, CART6-04, CART6-05, CART6-06, CART6-07
**Depends on:** Phase 45
**Prototype:** `~/Downloads/Carteira Boris+ v6 (standalone).html`
**Decisão (Alex, 2026-09-30):** todo cálculo é do backend; o front só lê e posiciona (sem `optionsCalc` no cliente). Simulador usa grade de preços devolvida pelo backend.
**Plans:** 12/12 plans complete

Plans:

- [x] 46-01-PLAN.md — vocabulário v6 (CARTAO_POSICAO/CARTAO_DIDATICA skill_ref↔copy.js) + 6 verbetes KB (onda 1)
- [x] 46-02-PLAN.md — helpers puros do card (prioridade de estado, âncora/anti-colisão, flip reduzido, grade por índice) (onda 1)
- [x] 46-03-PLAN.md — motor puro cartao_posicao.py: leitura do plano, cenários/simulador/grade com conta, didática (onda 2)
- [x] 46-04-PLAN.md — fiação: estrutura.cenarios/didatica aditivos + POST /api/carteira/leitura + stores; pytest UGPA3/CXSE3/ITSA4 (onda 3)
- [x] 46-05-PLAN.md — card fechado v6 para toda posição (régua/faixa, um estado, Bóris explica, rodapé) (onda 4)
- [x] 46-06-PLAN.md — card aberto: seletor Ação|Opções, flip, faces, bloco BÓRIS IA e saída (onda 5)
- [x] 46-07-PLAN.md — camadas: Estudo (simulador + termos) e Operador (payoff SVG + grade com conta) (onda 6)
- [x] 46-08-PLAN.md — guardiões transversais (contraste/SP/higiene) + checkpoint do Alex (onda 7)
- [x] 46-09-PLAN.md — gap G-01..G-06: chaves novas do card fechado (skill_ref↔copy.js) + texto do cadeado (gap onda 1)
- [x] 46-10-PLAN.md — gap G-01..G-05: helpers puros (um estado, linhas rótulo/valor, chips, NBSP, fonte do valor) + CSS vars pendente/info e contraste (gap onda 1)
- [x] 46-11-PLAN.md — gap G-01..G-05: cabeçalho, linhas Ações/Opções/Estrutura, chips e um estado em CartaoPosicao + guardiões reancorados (gap onda 2)
- [x] 46-12-PLAN.md — gap G-06: faixa com rótulos ancorados e "● hoje" + checkpoint do Alex no iPhone (gap onda 3)

### Phase 46.1: Fechamento das ressalvas da Fase 46

**Goal:** corrigir o que o checkpoint do iPhone e o code review da 46 deixaram aberto, sem reabrir o desenho do card v6.
**Origem:** `46-UAT.md` (G-07, G-08), `46-REVIEW.md` (AL-01, AL-02; MD-01..06 candidatos), checkpoint do 46-12 (aprovado com ressalvas, 2026-10-02).
**Depends on:** Phase 46
**Escopo:**

1. G-07 — nome da empresa com fallback (catálogo/último conhecido); sem nome, só o ticker.
2. G-08 — "total suspenso" explica a causa por modo (skill_ref.py ↔ copy.js); default de `B3_OPTIONS_PROVIDER` não muda.
3. AL-01 — conta do Estudo para collar ignora o prêmio da put (número errado; cálculo é do backend, `cartao_posicao.py`).
4. AL-02 — `plano.status` ignorado: falha de `/api/carteira/leitura` mantém leitura antiga como atual (princípio 4 do produto).
5. Triagem de MD-01..06 (estado "Sem stop e alvo" com put; "sem teto" com cobertura parcial; preço sem fonte/horário; cabeçalho só com ações; idx do simulador) — incluir só o que o planner justificar.

**Fora de escopo:** aba Opções não executa a estrutura (não reproduzida); BX-01..07 (backlog).
**Plans:** 5/5 plans complete

- [x] 46.1-01-PLAN.md — vocabulário 46.1 (skill_ref ↔ copy) + AL-01 equilíbrio do collar + MD-02 aria teto parcial + MD-03a nota de PM (onda 1)
- [x] 46.1-02-PLAN.md — G-08 backend: causa da falta de prêmio por perna (`motivoSemCotacao`) + MD-03b corte das compras recentes (onda 1)
- [x] 46.1-03-PLAN.md — helpers puros: G-07 nome com fallback, AL-02 situação da leitura, G-08 notas, MD-01, MD-05 (onda 1)
- [x] 46.1-04-PLAN.md — fiação no App.jsx (hook com retry, CarteiraScreen, CartaoPosicao, LinhasResultadoV6) + guardiões (onda 2)
- [x] 46.1-05-PLAN.md — checkpoint do Alex no iPhone (servidor local mydata): G-07, G-08, AL-02 (onda 3)

### Phase 47: Didática — expectativa matemática × taxa de acerto

**Goal:** o tema obrigatório do CLAUDE.md ganha verbete e o microtexto passa a abri-lo.
**Requirements:** DIDA-01, DIDA-02
**Success criteria:**

1. Verbete determinístico na KB, sem promessa de rentabilidade.
2. A cláusula tocável do microtexto abre o verbete (não `confluencia`); paridade `skill_ref.py`↔`copy.js` verde.

**Modelo:** Sonnet.
**Plans:** 2/2 plans complete

Plans:
**Wave 1**

- [x] 47-01-PLAN.md — DIDA-01: TEXTO_EXPECTATIVA + conceito `expectativa-matematica` (números do histórico: n/janela/expR/estado; ilustração por constantes) + verbete KB com o mesmo texto, 2 modos + setor `expectativa` (onda 1)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 47-02-PLAN.md — DIDA-02: rótulo em skill_ref ↔ copy.js + HistoricoPill abre `expectativa` (não `analise`→`confluencia`) + guardiões reconciliados e cadeia App.jsx→SETORES→conceito travada (onda 2)

### Phase 48: Opções, caminho B — redesenho da aba Opções

**Goal:** a aba Opções passa a ter o hub → ativo (A) como estrutura e a escada por objetivo (B) como entrada em "Estruturas"; C (payoff com alças) fica como experimento futuro.
**Depends on:** Phase 46 (execução recomendada antes da 47; sem dependência de código da 47)
**Requirements:** OPC-01, OPC-02, OPC-03, OPC-04, OPC-05, OPC-06, OPC-07, OPC-08, OPC-09, OPC-10, OPC-11, OPC-12, OPC-13
**Insumos:** memória `opcoes-caminho-b-aprovado.md`; análise https://claude.ai/artifact/6zxcBstLMsM2JVBPV7EfKn; protótipo do B https://claude.ai/artifact/5vqtxot1Ma29uAxCe9uWSo (ler com Artifact `read`).
**Decisões fechadas:** matriz de vencimentos atrás de botão com custo `2N+1` (ADR-027); gráfico em R$ total nas 300 ações com alternância por ação; termos novos (prêmio, put protetora, collar, perda máxima) como conceito com números do caso + verbete KB, mesmo texto, 2 modos, em duas ondas.
**A confirmar no código antes de planejar:** `cenarios_da_estrutura` (`cartao_posicao.py:326`), `/mcp/possibilidades` por vencimento, `opcoes_payoff` (pior/melhor caso/equilíbrio por degrau).
**Guardiões a reancorar com nota datada:** `test_opcoes_nav_tres_abas_ui`, `test_opcoes_subabas_ui`, `test_opcoes_jornada_ui`, `test_opcoes_continuidade_ui`, `test_opcoes_hub_workspace_ui`, `test_telas_registro`, `test_tour_opcoes`; corrigir "Watchlist" na ajuda/tour (`App.jsx:2703`, `2769`).
**Pré-condições verificadas no código (2026-10-05):** (1) `cenarios_da_estrutura` serve com ressalvas (1 breakeven; faixa derivada da estrutura; 1 chamada por degrau); (2) `/mcp/possibilidades` NÃO serve para degraus (1 estrutura por vencimento por tese) → rota nova `/api/options/mcp/escada-matriz` com o mesmo custo 2N+1 (1 + cadeia PUT + cadeia CALL por vencimento); (3) `opcoes_payoff` serve por estrutura. Escada grátis sai de `opcoes_curadoria` via `_curadoria_scan_posicao` (o motor que a execução re-deriva).
**Plans:** 17/17 plans complete

Plans:
**Wave 1**

- [x] 48-01-PLAN.md — vocabulário OPCOES_ESCADA (skill_ref.py ↔ copy.js) + chaves de Ajuda/tour + guardião de paridade (onda 1)
- [x] 48-02-PLAN.md — termos onda 1: prêmio e perda máxima (conceito com números + verbete KB, mesmo texto, 2 modos; setores) (onda 1)
- [x] 48-03-PLAN.md — navOpcoes.js (estado único em profundidade) + useEscada.js + 3 métodos nos dois stores + guardião de custo estendido (onda 1)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 48-04-PLAN.md — motor puro opcoes_escada.py (degraus por objetivo, perfil total/por ação, gráfico, frase de risco, células da matriz) — TDD (onda 2)
- [x] 48-05-PLAN.md — termos onda 2: put protetora e collar (onda 2)
- [x] 48-08-PLAN.md — componentes Hub, Objetivo, Confirmar, TermoOpcoes, fluxoEstilo (onda 2)
- [x] 48-11-PLAN.md — Ajuda/tour sem "Watchlist" (App.jsx ~2704/~2769 + docs/AJUDA.md), toast do caminho B, test_tour_opcoes/test_telas_registro (onda 2)

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 48-06-PLAN.md — rotas grátis GET /api/options/escada/{ticker} e POST /api/options/escada/leitura (onda 3)
- [x] 48-07-PLAN.md — rota paga POST /api/options/mcp/escada-matriz (2N+1, cap) + guardiões MCP (onda 3)
- [x] 48-09-PLAN.md — componentes Escada, Gráfico (total/por ação), Matriz (onda 3)

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 48-10-PLAN.md — fiação no OpcoesScreen.jsx + reancoragem dos 5 guardiões de navegação (onda 4)

**Wave 5** *(blocked on Wave 4 completion)*

- [x] 48-12-PLAN.md — reancoragem dos demais guardiões de Opções (nota datada, sem apagar) (onda 5)

**Wave 6** *(blocked on Wave 5 completion)*

- [x] 48-13-PLAN.md — ConceitoSheet acessível + guardião transversal test_opcoes_caminho_b_ui (onda 6)

**Wave 7** *(blocked on Wave 6 completion)*

- [x] 48-14-PLAN.md — checkpoint do Alex no iPhone e no web (onda 7)

**Wave 8** *(gap closure G-01/G-02 do checkpoint 48-14)*

- [x] 48-15-PLAN.md — G-01 backend: motivo real `sem_vencimento_elegivel` × `sem_estrutura` na rota /escada (+dica, objetivosMotivo) e vocabulário G-01/G-02 em skill_ref ↔ copy.js (onda 8)

**Wave 9** *(blocked on Wave 8 completion)*

- [x] 48-16-PLAN.md — G-01 tela (frase única com motivo+dica em ObjetivoAtivo) e G-02 "Suas pernas abertas" com Encerrar por perna via A.sellOption no objetivo e no Montar (onda 9)

**Wave 10** *(blocked on Wave 9 completion)*

- [x] 48-17-PLAN.md — checkpoint humano de reverificação ITUB4/PETR4 venc 09/10 (MyData, B3_DEV_MERCADO_ABERTO=1) (onda 10)

### Phase 49: Anatomia da perna

**Goal:** o usuário entende o que cada perna aberta faz — o direito comprado, o pior caso, o equilíbrio, o prazo — e o que muda no conjunto se ela sair, ANTES de decidir ou encerrar. Tudo calculado pelo motor determinístico; a tela só mostra.
**Depends on:** Phase 48 (checkpoint 48-17 aprovado; hoje `PernasAbertas.jsx` lista as pernas e encerra, mas sem anatomia)
**Requirements:** ANAT-01, ANAT-02, ANAT-03, ANAT-04, ANAT-05, ANAT-06, ANAT-07, ANAT-08
**Insumos:** protótipo `.planning/phases/49-anatomia-da-perna/prototipo-anatomia-perna.html`; crítica do screenshot do 48-17 (2026-10-06).
**Decisões fechadas (Alex, 2026-10-06):** (1) ordem da tela: posição/gráfico total → pernas → objetivos; (2) "Encerrar" permanece no card, com confirmação que declara o que se sabe e o que não se sabe; (3) ações entram no gráfico total só com preço médio vindo do motor (nunca estimado).
**Success criteria:**

1. Cada perna mostra, por frase de template determinístico (`skill_ref` ↔ `copy.js`), o que foi pago, o direito (comprar/vender, quantidade, strike) e o prazo em dias; sem número no motor, travessão + motivo, nunca 0.
2. Pior caso, equilíbrio e resultado no vencimento por perna vêm do motor e batem com a conta por strike/prêmio em teste unitário; independem de cotação (só "Hoje" depende).
3. Curva de payoff por perna e total por ativo calculadas no backend (pontos), com paridade deviceStore ↔ serverStore; a tela não refaz a conta.
4. "Ver o que muda sem esta perna": resultado com e sem, e contribuição, no preço escolhido pelo usuário (hipótese, nunca previsão).
5. Encerrar com confirmação informada; nunca desabilitado por frescor/liquidez (invariante do 48-16); sem cotação, diz que não dá para calcular o que entra no caixa.
6. A11y: curva com alternativa textual + tabela, perda por hachura (não só cor), alvos 44 pt, contraste AA nos 4 temas, `prefers-reduced-motion`.
7. Estudo e Operador com vocabulário próprio; nenhuma promessa de ganho; "Não há dados suficientes para concluir." quando faltar dado.

**A confirmar no código antes de planejar:** se `opcoes_payoff`/`cenarios_da_estrutura` (`cartao_posicao.py:326`) já expõem pontos por perna ou só por estrutura; shape de `estrutura.pernas[]` em `PernasAbertas.jsx`; onde mora o preço médio das ações; como o termo "equilíbrio" (`opc-equilibrio`) já abre o `ConceitoSheet`.
**Guardiões a tocar:** `test_opcoes_fluxo_render.mjs`, `test_opcoes_escada_espelho.mjs`, `test_opcoes_custo_declarado.mjs` (curva grátis, sem MCP), paridade de prompts não afetada.
**Modelo:** Sonnet executa/verifica; Opus só orquestra e planeja.
**Plans:** 8/8 plans complete

Plans:

- [x] 49-01-PLAN.md — vocabulário anat_* (skill_ref.OPCOES_ESCADA ↔ copy.js, 64 chaves × 2 modos) + guardião de paridade (onda 1)
- [x] 49-02-PLAN.md — api.opcoesAnatomia + paridade deviceStore/serverStore + hook useAnatomia (onda 1)
- [x] 49-03-PLAN.md — motor puro anatomia_perna.py (TDD; ITUB4 −277,00 em 48,00; sem esta perna) (onda 2)
- [x] 49-04-PLAN.md — GraficoAnatomia (SVG, hachura) + AnatomiaPerna (card, Encerrar informado) + guardião SSR (onda 2)
- [x] 49-05-PLAN.md — rota grátis GET /api/options/anatomia/{ticker} + helper _estrutura_do_ativo extraído da proposta (onda 3)
- [x] 49-06-PLAN.md — PosicaoTotal (chips, slider, com/sem) + PernasAbertas contêiner com fallback 48-16 (onda 3)
- [x] 49-07-PLAN.md — fiação OpcoesScreen (store, proposta.estrutura) + ObjetivoAtivo posição → pernas → objetivos (onda 4)
- [x] 49-08-PLAN.md — pré-voo + checkpoint do Alex iPhone/web ITUB4/PETR4 (onda 5)


### Phase 50: Marcos do plano — stop, alvo e entrada pelo motor

**Goal:** stop, alvo e ponto de entrada de toda posição (manual ou automática) — e as variáveis que as opções reutilizam — saem de UMA função determinística do motor, com geometria validada; a IA explica os marcos, não escolhe o número gravado; entrada automática já nasce com stop e alvo.
**Requirements**: MARC-01, MARC-02, MARC-03, MARC-04, MARC-05, MARC-06, MARC-07, MARC-08, MARC-09, MARC-10, MARC-11, MARC-12, MARC-13, MARC-14, MARC-15, MARC-16, MARC-17, MARC-18, MARC-19
**Depends on:** Phase 49
**Plans:** 10/10 plans complete — FECHADA em 2026-10-22 (verifier passed, checkpoint 50-10 aprovado pelo Alex; NÃO publicada)

Requisitos (IDs da fase, derivados de D-01..D-16 do 50-CONTEXT.md):

- MARC-01 Stop = invalidação − 0,1×ATR; < 0,5×ATR vira entrada − 1×ATR; > 3×ATR recusa (D-01)
- MARC-02 Alvo = primeira resistência relevante com R:R ≥ 1,5; antes de 1,5R não opera; sem resistência, 2R (D-02)
- MARC-03 Regra de entrada/perseguição vale em todo caminho que grava marcos (D-03)
- MARC-04 Uma função só (`setups.marcos_*`); riskPlanReference/localProposal/número da IA deixam de ser fonte (D-04)
- MARC-05 R:R canônico da entrada + R:R do preço atual com rótulo distinto (D-05)
- MARC-06 R:R recalculado do preço executado; < 1,5 não compra na entrada automática (D-06)
- MARC-07 Sizing por risco, lote de 100 para baixo, limitado por allocPct (D-07)
- MARC-08 Entrada automática nasce com stop e alvo (D-08)
- MARC-09 Compra manual de plano e ordem pendente nascem com marcos do motor (D-09)
- MARC-10 IA (N2/N3) só explica; não devolve número gravável (D-10)
- MARC-11 Geometria impossível recusada no motor, PUT e deviceStore (D-11)
- MARC-12 Invariante do CLAUDE.md anotada; guardiões atualizados com nota (D-12)
- MARC-13 Marco inválido não dispara venda; card/Diário "plano inválido" (D-13)
- MARC-14 Breakeven em 1R + trailing 2×ATR por padrão, desligável (D-14)
- MARC-15 Alvo dinâmico opt-in medido com o stop gerido (D-15)
- MARC-16 Opções lastreadas ancoradas em alvo/stop, fallback declarado (D-16)
- MARC-17 Nota de quebra de série no ADR-015 (signal_ledger/analysis_outcomes; N2 deixa de gravar outcomes)
- MARC-18 Aplicar sempre habilitado; recusa do motor exibida no modal (D-17)
- MARC-19 Exibição e contexto da IA só com os marcos do motor; sai "ALVO 2:1"/alvoSugerido e riskPlanReference (D-18)
- Diferido (D-19): ancorar put_bridge e a curadoria top-4 de opções nos marcos

**Success Criteria** (what must be TRUE):

1. `PUT /api/position/{ticker}` com PM 23,01 / cotação 23,51 / stop 23,36 / alvo 21,58 devolve 400 com motivo em PT-BR, e o `deviceStore` sem conta recusa com a mesma frase
2. Posição legada com marcos inválidos não é vendida pelo ciclo (servidor e laço local do iPhone); card e Diário mostram "plano inválido — redefina"
3. Toda posição aberta por entrada automática, compra manual a partir de setup ou ordem pendente nasce com stop/alvo calculados por `setups.marcos_do_plano` (ou sem marcos, com motivo, quando inválidos ao preço executado)
4. Entrada automática dimensiona por risco (pctPorTrade ÷ (entrada − stop)), em lotes de 100 para baixo, limitada por allocPct, e não compra com R:R < 1,5 ao preço executado
5. Nenhuma rota de IA devolve número de stop/alvo da LLM como proposta; o modal mostra os marcos do motor e a IA só explica
6. Posição com gestão automática sobe o stop para a entrada ao andar 1R e depois acompanha 2×ATR, só para cima
7. Call coberta/put de proteção lastreadas usam strike ancorado em alvo/stop válidos e declaram quando caíram no spot
8. Paridade backend↔front travada pela fixture `server/tests/fixtures/marcos_casos.json`; `defaults.py` ↔ `catalog.js` byte a byte; suíte canônica verde

Plans:

- [x] 50-01-PLAN.md — Wave 1 · motor puro de marcos (geometria/R:R; revalidação na execução com perseguição; sizing) e plano do Radar sobre ele (TDD)
- [x] 50-02-PLAN.md — Wave 1 · vocabulário da fase (skill_ref ↔ copy.js), nota D-12 no CLAUDE.md, adendo de quebra de série no ADR-015 (inclui N2)
- [x] 50-03-PLAN.md — Wave 2 · store: set_position validado, buy com marcos (lote somado), ordem pendente com marcos revalidados
- [x] 50-06-PLAN.md — Wave 2 · card (plano inválido, rrPlano) e opções ancoradas nos marcos (put_bridge/curadoria diferidos, D-19)
- [x] 50-04-PLAN.md — Wave 3 · rotas: PUT 400 com preço obrigatório + gestaoAuto, /api/buy com marcos no preço executado, POST /api/marcos/{ticker}
- [x] 50-05-PLAN.md — Wave 3 · Operador: gate de plano inválido + gestão padrão (T1); entrada automática com marcos, perseguição e sizing (T2)
- [x] 50-07-PLAN.md — Wave 4 · IA só explica: FORMAT/parsers (T1), contexto sem riskPlanReference/alvoSugerido (T2), prompts N3 + paridade (T3), rotas N2/N3 (T4)
- [x] 50-08-PLAN.md — Wave 4 · front dados: validarMarcos/sizing espelhados, stores com marcos(), putPosition local com preço obrigatório, gate do laço local
- [x] 50-09-PLAN.md — Wave 5 · UI: modal sobre marcos (Aplicar habilitado, recusa no modal), toggle, card "plano inválido", R:R, bloco do plano/régua (D-18), guardiões D-12
- [x] 50-10-PLAN.md — Wave 6 · checkpoint do Alex no web e iPhone (regressão 23,01/23,51/23,36/21,58)

### Phase 51: Seu dia na bolsa — card de curiosidade no fechamento

**Goal:** no fim de cada pregão o usuário recebe um card determinístico ("Seu dia na bolsa") com o que aconteceu com os setups que ele viu e não operou, o que o motor fez na carteira dele e um fato raro do mercado ligado a um conceito. O card desperta a curiosidade sem induzir operação; o streak passa a medir dias de decisão; o portal mede exploração e vigia overtrading.
**Requirements**: ENG-01, ENG-02, ENG-03, ENG-04, ENG-05, ENG-06, ENG-07, ENG-08, ENG-09, ENG-10, ENG-11, ENG-12
**Depends on:** Phase 50
**Plans:** 12 plans em 7 ondas (decisões em `.planning/phases/51-seu-dia-na-bolsa/51-CONTEXT.md`, origem `.planning/engajamento/DECISIONS.md`)

Requisitos:

- ENG-01 Registro por usuário e por dia dos setups vistos (carteira, watchlist ou card do Radar aberto), com ticker, setup, gatilho/stop/alvo do motor e data; o Radar diário passa a ser arquivado por dia
- ENG-02 Desfecho do "e se" calculado pelo motor (alvo, stop, expirou ou sem gatilho), os dois desfechos com o mesmo peso; nunca a palavra "perdeu"; placar semanal honesto
- ENG-03 Família 2: o que o motor fez na carteira no dia (stop subiu, breakeven, alvo, carteira × IBOV)
- ENG-04 Família 3: regras determinísticas de fato raro — mercado no percentil 95 de 12 meses; ativos da carteira/watchlist com critério mais solto (> 2×ATR); cada regra ligada a um conceito
- ENG-05 Conceitos novos ou verbetes para amplitude/capitulação e máxima/mínima de 52 semanas; gap e volatilidade reaproveitam a KB
- ENG-06 Card no topo do Acompanhar até o próximo pregão, mesmo card nos dois modos, ordem das famílias por modo (Estudo 1→3→2, Operador 2→1→3)
- ENG-07 Textos só por template determinístico, por regra e modo, com 3 a 4 variantes, em `skill_ref` ↔ `copy.js`; sem IA
- ENG-08 Job de fechamento por volta das 17:15 BRT (depois do snapshot), sem orçamento brapi, idempotente por dia; sem nada relevante, sem card nem push
- ENG-09 Push "Seu dia na bolsa" com preferência nova `fechamento` (ligada para conta nova; conta existente via convite único no card); sem push em dia sem pregão; teto de 2 pushes de engajamento por dia; web só com o card
- ENG-10 O push do Radar das 08:45 ganha uma linha com o "e se" de ontem
- ENG-11 Streak passa a contar "dia de decisão" (explorar o card, revisar plano, ajustar stop, decidir não entrar); fim de semana e feriado não quebram; "X dias de decisão nas últimas 4 semanas", nada zera Emenda D-16 (2026-11-17, decisão do Alex): 'decidir não entrar' fica fora da v1; decision_day cobre card, plano e stop.
- ENG-12 Eventos `daily_card_shown/opened/explored` e `decision_day`; portal com taxa de exploração por família e modo, WAU e dias de decisão; contrapeso de `trade_simulated` por usuário ativo

**Success Criteria** (what must be TRUE):

1. Num dia de pregão, uma conta com setup visto e não operado recebe às ~17:15 um card cujos números (desfecho, R, preços) vêm só do motor, sem chamada de IA nem requisição brapi
2. O desfecho de stop e o de alvo aparecem com o mesmo destaque; nenhum texto do card contém "perdeu", "oportunidade" ou urgência; guardião trava o vocabulário
3. Em feriado da B3 (`pregao.is_holiday`) e em dia sem nada relevante, nenhum push nem card novo é gerado
4. Conta existente não recebe o push novo antes de aceitar o convite; conta nova recebe; nunca mais de 2 pushes de engajamento no dia
5. O streak não conta abrir o app sem decidir, não zera e não quebra em fim de semana/feriado; a data é a de Brasília
6. O portal mostra exploração do card, WAU e operações por usuário ativo lado a lado
7. Paridade `skill_ref` ↔ `copy.js` e `deviceStore` ↔ `serverStore`; suíte canônica verde

Plans:

- [ ] 51-00-PLAN.md — Wave 1 · bootstrap do worktree: server/.venv 3.12 + pip, npm ci em web/ e web-admin/ (checkpoint se o sandbox bloquear a rede)
- [ ] 51-01-PLAN.md — Wave 2 · núcleo puro: desfecho do visto sobre `_avaliar_entry` (resolve no dia do toque), placar, família 2, regras de raridade (p95, 2×ATR, amplitude, gap, 52 sem), ordem por modo, variante sha256
- [ ] 51-02-PLAN.md — Wave 2 · templates `DIA_NA_BOLSA` + `PUSH_RADAR.corpo_ontem_*` em skill_ref ↔ copy.js, guardião de espelho e de vocabulário proibido
- [ ] 51-03-PLAN.md — Wave 2 · pref `fechamento` opt-in (default False, conta nova True, fail-closed), teto de 2 pushes de engajamento, arquivo diário do Radar com retenção
- [ ] 51-04-PLAN.md — Wave 3 · conceitos amplitude e extremo-52-semanas; script de calibração de frequência em 12 meses
- [ ] 51-05-PLAN.md — Wave 4 · `dia_na_bolsa.py`: vistos com preços do motor, job 17:20 BRT cache-first + Yahoo limitado, sem brapi/LLM, com retentativa até 20:00, card por conta, push com consentimento; hook no scheduler e `marcoMotor`
- [ ] 51-06-PLAN.md — Wave 3 · front dados: api.js + métodos novos nos dois stores, `config.diasDecisao` (união) no servidor e no aparelho
- [ ] 51-07-PLAN.md — Wave 5 · rotas `/api/dia-na-bolsa` (GET, vistos, convite) e linha do "e se" de ontem no Radar 08:45
- [ ] 51-08-PLAN.md — Wave 5 · componente `DiaNaBolsaCard` + `FaixaDecisao` (UI-SPEC) e lógica pura
- [ ] 51-09-PLAN.md — Wave 6 · analytics (WAU exato + série, exploração por família/modo, operações por usuário ativo) e painel do portal
- [ ] 51-10-PLAN.md — Wave 6 · integração em App.jsx: slot no Acompanhar, streak de decisão BRT, decision_day, vistos, toggle de config, toque no push
- [ ] 51-11-PLAN.md — Wave 7 · suíte canônica, emenda D-16 no texto de ENG-11 e checkpoint do Alex (com premissas P-A..P-D) no web e no iPhone


### Phase 52: Motor de Decisão de Ordens — núcleo puro e casos de referência

**Goal:** pacote `server/boris_engine/` puro e determinístico com `decidir(estado, cotacoes, relogio, calendario) -> list[Decisao]`, regras R1–R8 versionadas, watchdog R9 puro, calendário de sessões B3 e os casos de referência T1–T8 com os preços reais do incidente de 30/11–11/12. Sem integração: `server/app/` e `web/` não mudam. Fase 1 de 5 do prompt do Motor de Decisão (`52-PROMPT-ORIGEM.md`); as Fases 2–5 (integração/executor único, opções com juiz, observabilidade, MCP read-only) viram fases próprias.
**Depends on:** quick 261211-psj (Motor 0.5, PR #77)
**Decisões:** `.planning/phases/52-motor-de-decisao-nucleo-puro/52-CONTEXT.md` (D-01..D-16); plano da Fase 0 em `52-PLANO-FASE0.md`; ADR novo `docs/adr/028-semantica-de-ordens.md`

**Success Criteria** (what must be TRUE):

1. `pytest server/tests/engine -q` verde na venv compartilhada (oráculos pulados) e na venv lateral (oráculos rodando)
2. Cobertura de linhas de `boris_engine` ≥ 90%
3. Guardião AST de pureza verde: nenhum import de `app`/rede/SQLite/asyncio, nenhum relógio global, nenhum env
4. T1: RENT3 enfileira com a cotação de 10/12 e executa a 27,89 na abertura real, nunca a 27,16; T2: stop 9,85 com mercado 9,75 → 422; execuções dentro da faixa mín–máx do candle 5m
5. ADR-028 com a matriz situação × LEAN × Nautilus × B3 × regra adotada, cada célula citada (`caminho::função@SHA`) ou `[a confirmar]`
6. Nenhuma linha alterada em `server/app/` nem `web/`; suíte canônica verde

**Plans:** 5 plans

Plans:
- [x] 52-01-PLAN.md — Wave 1 · contrato de dados (D-03), VERSAO_MOTOR/regra_id, guardião AST de pureza (D-02), requirements-dev.txt
- [x] 52-02-PLAN.md — Wave 2 · calendário B3 por data (grade DST EUA, Cinzas, vencimento), guardião de feriados × app.pregao, T8 + oráculo exchange_calendars
- [x] 52-03-PLAN.md — Wave 3 · R1–R4 e R8 puras, decidir() (R1→R2→R3→R8), checador de faixa 5m, T1/T2/T6 com preços reais
- [x] 52-04-PLAN.md — Wave 4 · R5 atrasada + watchdog R9, R6 perna vinculada, R7 vencimento (corte 18:00), T3/T4/T5
- [x] 52-05-PLAN.md — Wave 5 · T7 oráculo NautilusTrader (timebox D-13), ADR-028 com matriz citada, cobertura ≥ 90% e portões de fronteira

### Phase 53: Motor de Decisão — Fase 2: integração

**Goal:** o loop do agente no servidor passa a ser o executor único: chama `boris_engine.decidir` com cotação carimbada (`as_of`, fonte, sessão, abertura, faixa do dia) e aplica cada `Decisao` numa transação SQLite própria, com chave de idempotência persistida; os gatilhos HTTP (`/api/cycle`, `run-now`, ciclo imediato de buy/sell/PUT) deixam de executar e só acordam o loop; `PUT /api/position/{t}` vira validar (R4 → 422) e persistir, sem ciclo e em menos de 1 s; em `on`, a venda de stop/alvo de ação sai só por `executor.aplicar` (provado por teste espião + grep com lista nominal de exceções); o código legado fica atrás de `modo != on` até a limpeza pós-virada (D-03). Fase 2 de 5 do prompt do Motor de Decisão (`52-PROMPT-ORIGEM.md`).
**Depends on:** Phase 52 (PR #79, `boris_engine` 1.1.0 em main 2205f008); quick 261212-men (PR #78, grade B3 por data)
**Decisões herdadas:** `DECISIONS.md` (2026-12-12, "Motor de Decisão: decisões do dono antes da Fase 2"); `docs/adr/028-semantica-de-ordens.md` §4.1, §4.5, §4.6, §6, §7, §7.1; recon em `.planning/phases/52-motor-de-decisao-nucleo-puro/52-PLANO-FASE0.md` §2–§5
**Decisões da fase:** `.planning/phases/53-motor-de-decisao-integracao/53-CONTEXT.md`
**Requirements:** H-01, H-02, H-03, H-04, H-05, H-06, H-07, H-08, D-01, D-02, D-03, D-04, D-05, D-06, D-07, D-08, D-09, D-10, D-11, D-12, D-13 (H-* = decisões do dono em `DECISIONS.md` 2026-12-12; D-* = `53-CONTEXT.md`, D-13 na variante estreita do Gate 53-13 item 4)
**Plans:** 13 plans (6 ondas; 53-13 é o gate de decisões do Alex antes de qualquer código)
**Status:** COMPLETA em 2026-12-14 (13/13 planos; 53-VERIFICATION human_needed 21/21 sem gap de código; 53-REVIEW WR-01..WR-04 corrigidos, WR-05 por desenho; suíte canônica fora do sandbox 5474 pytest + .mjs verdes). Fechada pelo Alex; itens humanos para o `on` em `53-HUMAN-UAT.md`. Não publicada.

Plans:

- [x] 53-13-PLAN.md — GATE: Alex confirma D-10..D-13, H-01 × D-08 (cotação só de cache no tick, resposta explícita), delta inerte do off, abertura da véspera, paridade dos campos só do servidor (resposta explícita) e comportamentos novos de push/aviso, antes da onda 2 (onda 1, checkpoint)
- [x] 53-01-PLAN.md — persistência: kv_set(commit=), db.transacao, tabelas execucoes/execucoes_sombra (onda 2)
- [x] 53-02-PLAN.md — open/high/low nos mapeadores, peek_quote/peek_referencia sem rede, guardião D-08 (onda 2)
- [x] 53-03-PLAN.md — CalendarioPregao (H-05) e motor_insumos: modo(), Cotacao, corte, validar_ao_salvar (onda 2)
- [x] 53-04-PLAN.md — golden do off; store: carimbo de vigência, posicaoId, marca não validado, venda_nucleo (onda 2)
- [x] 53-05-PLAN.md — executor_estado: ordens, opções (D-09), revalidação D-13, decidir_escopo (onda 3)
- [x] 53-06-PLAN.md — executor.aplicar transacional e idempotente, eventos e motivos de push (onda 3)
- [x] 53-07-PLAN.md — despertador + rotas em on: acordar (D-06/D-10) e PUT sem rede 400/422/não validado (onda 3)
- [x] 53-08-PLAN.md — motor_sombra: comparador rotulado, trilha isolada, medição D-08 (onda 3)
- [x] 53-09-PLAN.md — ciclo: ramos off/sombra/on em _run_cycle_inner, ciclo_a1, somente_protecao (onda 4)
- [x] 53-10-PLAN.md — scheduler acordável (≤ 5 s, R-09), contas H-01, motorUltimoTick (D-12) (onda 5)
- [x] 53-11-PLAN.md — provas: replay T1/T2/T3, escritor único (D-03), R-05, D-09, negativas (onda 6)
- [x] 53-12-PLAN.md — docs: DECISIONS D-10..D-13, ADR-028 §8, runbook, nota CLAUDE.md + revisão do Alex (onda 6)
