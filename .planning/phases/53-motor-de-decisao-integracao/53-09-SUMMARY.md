---
phase: 53-motor-de-decisao-integracao
plan: 09
subsystem: ciclo-do-agente
tags: [motor, executor, ciclo_a1, sombra, guarda-rollback, d-01, d-03, d-05, d-13, h-01]
requires: [53-04, 53-05, 53-06, 53-08]
provides: [executor.ciclo_a1, executor.sombra, executor.sombra_somente, executor.politica_a1, executor.contar_falha_interna, agent.run_cycle_for(somente_protecao, tick_em), agent._guarda_marca_nao_validado]
affects: [server/app/executor.py, server/app/agent.py]
key-files:
  created:
    - server/tests/test_motor_ciclo_on.py
    - server/tests/test_motor_ciclo_avisos.py
    - server/tests/test_motor_ciclo_sombra.py
    - server/tests/test_motor_rollback_guarda.py
  modified:
    - server/app/executor.py
    - server/app/agent.py
requirements: [H-01, D-01, D-03, D-04, D-05, D-08, D-09, D-11, D-13]
completed: 2026-12-14
---

# Phase 53 Plan 09: motor ligado ao ciclo real (on, sombra, guarda de rollback) Summary

`agent._run_cycle_inner` lê `motor_insumos.modo()` uma vez por ciclo: em `off` o caminho é o de hoje (golden verde, sem regerar), em `sombra` o legado executa igual e `executor.sombra` grava só em `execucoes_sombra`, em `on` a venda de stop/alvo sai só por `executor.ciclo_a1 -> executor.aplicar` depois do loop, com a posição catracada relida do kv.

## Pré-condições (todas passaram; nenhuma troca de regra)

- `Confirmação da regra provisória da D-13 (2026-12-13)` (53-CONTEXT.md:409): resposta literal do Alex "A" à pergunta "Confirma a regra provisória da D-13 (itens 1-6) com a leitura A ou B para o piso de armação?"; contém "itens 1 a 6, item 4 revisado com a leitura (A) literal".
- `Confirmação da regra fora do laço da D-13 (2026-12-13)` (CONTEXT:428): "P, c1 aceito, c3 ciente" (opção P; c1 aceito; c3 ciente).
- `Confirmação de proveniência da D-13 (2026-12-13)` (CONTEXT:463): "Siga c as recomendações" (c2 sim; marcador global gravado em sombra sim; item 5 sim; item 10 (a) sim).

## Commits

| Commit | Conteúdo |
|--------|----------|
| ce318d34 | `executor.py`: `politica_a1`, `ciclo_a1`, `sombra`, `sombra_somente`, `_marcas_do_snapshot`, `contar_falha_interna`; `test_motor_ciclo_on.py` (parte unitária) |
| 66817fd8 | `test_motor_ciclo_avisos.py` (W-c dedupe do Sinal do agente, W-f falha interna repetida) |
| febf0634 | `agent.py`: ramos por modo, `somente_protecao`, `tick_em`, `_guarda_marca_nao_validado`, `_legado[...]`, resumo silencioso |
| a9bca788 | testes de integração: on em `test_motor_ciclo_on.py`, `test_motor_ciclo_sombra.py`, `test_motor_rollback_guarda.py` |

Tarefas que tocam os mesmos arquivos: Task 1 e Task 3 escrevem em `test_motor_ciclo_on.py` (a Task 3 acrescenta a seção de integração no fim do arquivo da Task 1). Commit por bloco, como pediu a revisão pós-gate rodada 1.

## Verificação (saída real)

- `pytest -q tests/test_motor_ciclo_on.py tests/test_motor_ciclo_avisos.py tests/test_motor_ciclo_sombra.py tests/test_motor_rollback_guarda.py tests/test_motor_off_equivalencia.py` -> 116 passed, 1 skipped (o skip é a captura do golden, só com `MOTOR_GOLDEN_REGERAR`; golden NÃO regerado).
- `tests/test_motor_*.py` + `test_ciclo_imediato_apos_carteira` + `test_api_cycle_em_andamento` + `test_marcos_agente` + `test_agent_lastro_ciclo` + `test_agent_modo_estudo` -> 554 passed, 1 skipped.
- Guardiões do plano rodados arquivo a arquivo: `test_frescor_ciclo` 16 passed, `test_execucao_fora_pregao` 35 passed, `test_qa46_fase2_wiring` 4 passed, `test_agent_lastro_ciclo` 4, `test_agent_modo_estudo` 12, `test_marcos_agente` 29, `test_opcoes_lastreadas_vencimento` 8, `test_vencimento_pos_fechamento` 19, `test_motor_executor_aplicar` verde.
- SLOW (sandbox): `test_fase3_operador`, `test_push_payload`, `test_agent`, `test_agente_sem_cotacao` batem em Yahoo (rede negada no sandbox) e passam de 60 s; o mesmo `test_fase3_operador` trava do mesmo jeito na árvore base `9585236d` (extraída com `git archive`, 4 testes em 90 s), logo não é regressão. Rodados em background com timeout longo: resultado abaixo.
- Resultado dos testes lentos: `timeout 580 pytest tests/test_fase3_operador.py tests/test_push_payload.py tests/test_agent.py tests/test_agente_sem_cotacao.py` avançou 58 testes sem nenhum F/E antes de o timeout cortar (sem linha de resumo). Evidência parcial: a suíte canônica fora do sandbox é quem fecha esses quatro arquivos.
- Acceptance greps: `pnl = store.sell(` 1; `skill_ref.push_titulo(` 2; `executor.ciclo_a1(` 1; `executor.sombra(` 1; `registrar_tick(` 0 em agent.py e em executor.py; `_legado[` 7 linhas (pontos b a h); `estado desconhecido` fora de comentário 0; `precoRefSalvar|_composicao_gap` em agent.py 0; `CriadaEm|criada_em` dentro da guarda 0; `_silencioso` presente.
- `git diff --stat 9585236d -- web web-admin server/boris_engine server/app/store.py server/app/pending_orders.py` vazio.
- Suíte canônica, `vite build` e `cap copy` não rodados (orquestrador; `web/src` intocado).

## Decisões de implementação

- O motor é chamado sempre pelo atributo do módulo: o alvo de monkeypatch é `executor_estado.decidir_escopo` (não `executor.decidir_escopo`); `aplicar` é chamado pelo nome global do módulo `executor`.
- `politica_a1` só devolve chave para decisões EXECUTAR; ordem: sinalizar, lastro (`qty_livre`), teto diário (contador simulado de `opsToday` do dia BRT de `agora`), teto por operação. `ciclo_a1` e `sombra` usam a mesma função.
- Barrado por política/`aplicar` (tetos) sai por `evento_nao_executado` (limite preenchido); lastro sai por `agent._avisar_lastro_travado` com o texto do legado + `naoExecutado(lastro)`. D-11: `naoExecutado` só com `par["mode"] == "executar"`, com ou sem `serverEnabled`.
- Bloqueios de `decidir_escopo` tratados no `ciclo_a1`: `lado_errado_ao_salvar` (aviso diário `avisoMarcoNaoValidado` + `naoExecutado` só com mode executar), `nao_validado_aguardando` (só aviso), `dado_corrompido` (aviso diário `avisoDadoCorrompido`), `lastro` (só se o último preço cruzou o marco; em sinalizar vira "Sinal do agente"). A guarda legada e o motor dividem a chave `avisoMarcoNaoValidado`: ida e volta de modo não duplica o aviso no mesmo dia.
- `ENFILEIRAR` R2 usa a chave de dedupe `avisoSemAberturaConfiavel` (o plano não nomeava; R1 usa `avisoCotacaoAtrasada`, igual ao legado).
- `executor.contar_falha_interna(escopo)` (novo, 1 função) é o que o `except` do ramo on em agent.py chama; o dict `_FALHAS_INTERNAS` continua só no executor.
- Em `somente_protecao` também ficam de fora a âncora `stopInicial` da gestão (é `store.set_position`, parte da catraca) e o contexto técnico (`snapshot_getter`); o `par` do `ciclo_a1` é uma cópia com `rules.alvo = False` quando `alvoDinamico` está ligado.
- Guarda de rollback: o parâmetro `fr_ok` é aceito mas não é critério (o critério é a R1 do motor via `revalidar_nao_validado`); a guarda recebe uma cópia rasa da posição e reatribui a marca.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Alvo estendido não chegava à sombra**
- **Found during:** Task 2
- **Issue:** o alvo dinâmico estendido atualiza `pos` mas não `pos_ef`; a cópia da sombra (feita de `pos_ef`) veria o alvo velho e geraria divergência falsa contra o legado, que não vendeu.
- **Fix:** uma linha `pos_ef = {**pos_ef, "alvo": novo_alvo}` no ramo de sucesso da extensão (`pos_ef` não é lido depois pelo legado: inerte em off, golden verde).
- **Commit:** febf0634

**2. [Rule 2 - Missing critical] Guarda não escreve quando a marca não é dict**
- **Found during:** Task 3 (`test_guarda_estado_desconhecido_bloqueia`)
- **Issue:** `store.atualizar_marca_nao_validado` (53-04) devolve False sem escrita quando `marcoNaoValidado[marco]` não é dict; a guarda respeita (não grava e continua bloqueando).
- **Fix:** nenhuma mudança de store (fora do escopo): a variante string `"x"` do teste só prova o bloqueio e o warn; a parte "marca limpa com 9,90" vale para as variantes dict (estado `validado`, `None`, ausente). Marca string só sai quando o usuário regrava o marco (`manual=True`).
- **Commit:** a9bca788

Fora isso, nenhum desvio de regra. A guarda da catraca (W-a) não precisou de código novo em agent.py: a preservação da marca já é do 53-04 (`set_position manual=False`); o teste prova em on e em off.

## Pendências (para o orquestrador)

1. `pending_orders.py` (~198-207) segue sem editar: ao criar posição NOVA por ordem pendente executada ele faz `positions.append({...})` sem `posicaoId`, sem marcos e sem carimbo de vigência. Consequência concreta em on: o `ordem_id` dessa posição cai em `...:legado:...:sem-carimbo` e, como nasce sem stop/alvo, não existe Ordem até o usuário gravar o marco por `store.set_position` (que carimba); uma recompra por esse caminho no mesmo dia não ganha nonce novo (a chave R8 do dia pode ficar igual à de uma venda anterior do mesmo ticker). Decidir em plano próprio se `pending_orders` deve carimbar `posicaoId`.
2. Marca `marcoNaoValidado` malformada (não dict dentro do marco) nunca é limpa pela guarda nem por `decidir_escopo` (o `store` recusa a escrita): bloqueia a venda até o usuário regravar o marco. Fail-closed intencional; vale registrar no runbook (53-12).
3. O 53-10 precisa chamar `registrar_tick` e passar `tick_em` a `run_cycle_for`/`sombra_somente`, e `somente_protecao=True` só em on (o contrato está testado em `test_motor_ciclo_on.py`).
4. Testes lentos no sandbox (Yahoo negado): `test_fase3_operador`, `test_push_payload`, `test_agent`, `test_agente_sem_cotacao`. Rodar na suíte canônica fora do sandbox.
5. Consumo de contexto aproximado: plano denso lido por trechos, em torno de 55-60% do orçamento; a Task 2 foi commitada antes da Task 3 (nunca seguiu com Task 2 sem commit).

## Known Stubs

Nenhum.

## Self-Check: PASSED

Arquivos criados/modificados existem; commits ce318d34, 66817fd8, febf0634 e a9bca788 existem; STATE.md e ROADMAP.md não editados; nenhum `gsd-sdk` chamado.
