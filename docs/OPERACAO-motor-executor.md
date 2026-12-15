# OPERAÇÃO — Motor executor de stop/alvo (Fase 53, ADR-028)

Runbook da virada `off` → `sombra` → `on`, do rollback e das medições do executor
que chama `boris_engine.decidir` para stop/alvo de ação (A1). Sem promessa de
resultado: o motor decide por regra determinística e o runbook só diz como ligar,
ler e desligar. Decisões de origem: `DECISIONS.md` (entradas da Fase 53) e
`docs/adr/028-semantica-de-ordens.md` §8. Nenhum segredo entra neste arquivo: só
nomes de variável de ambiente (valores ficam no Railway).

## O que é

A variável de ambiente `B3_MOTOR_EXECUTOR` tem três valores:

| Valor | O que acontece |
|---|---|
| `off` (padrão) | Produção idêntica à de hoje: o ramo legado de A1 executa; o motor não decide. |
| `sombra` | O legado executa igual; o motor decide em paralelo e a divergência vai para `execucoes_sombra` e para o log. A sombra nunca vende, nunca grava a chave R8 que o `on` lê. |
| `on` | O motor executa A1 (`executor.ciclo_a1` → `executor.aplicar`). O legado de A1 fica atrás de `modo != "on"` (D-03). |

Valor inválido = `off`, com log de nível error. A variável é lida a cada chamada
(`motor_insumos.modo`), mas `os.environ` só muda quando o processo reinicia: a
troca de valor vale **com restart do processo** (ver Rollback).

Fora da A1 nada mudou: A2 a A5 e P1 ficam no legado (D-04); trailing e alvo
dinâmico continuam calculados no app, antes do `decidir` (D-05).

## Pré-requisitos

- Deploy só-backend com bump manual de `SERVER_BUILD_ID`, feito pelo Alex DEPOIS do
  pregão de 14/12, que roda em `off` como baseline (D-02). Nada desta fase sobe
  antes do fim desse pregão e do aval do Alex.
- O deploy sozinho não muda o comportamento: sem a variável, o modo é `off`. O que
  muda em `off` (delta inerte, D-01): campos novos nos mapeadores (open/high/low),
  tabelas vazias `execucoes` e `execucoes_sombra`, campos aditivos de posição
  (`posicaoId`, `stopCriadaEm`, `alvoCriadaEm`), kv global `motorUltimoTick`
  gravado a cada tick, espera do laço por `wait_for` (equivale ao `sleep`), a guarda
  de rollback `agent._guarda_marca_nao_validado` no ramo legado de A1 (inerte sem
  marca), o kv `agentLog` no retrato do golden, a guarda `_silencioso` do resumo
  (só age com `somente_protecao=True`, que o `off` nunca usa) e o guardião estático
  `web/tests/test_motor_campos_servidor.mjs` (sem mudança em `web/src`).
- O staging não exercita `on` fora do horário real do pregão (R-15): não serve de
  prova de virada.
- Zero requisição nova à brapi ou ao Yahoo (D-08, literal): contas H-01 no tick e a
  sombra `sombra_somente` só leem o cache de processo (`peek_quote`), sem snapshot. O
  teste de contagem de chamadas off × sombra × on com conta H-01
  (`server/tests/test_motor_scheduler.py`) é a prova. Ampliar isso (buscar cotação
  das contas H-01 no tick) é decisão do Alex, com teto de tickers, não do executor.

## Virada off → sombra

1. Antes do pregão da virada, registrar na tabela abaixo (preencher com data): se a
   troca da variável no Railway reinicia o serviço sozinha ou exige restart manual,
   e a latência medida entre a troca e o processo novo no ar (horário da troca ×
   início do processo novo no log de deploy do Railway ou `/api/health`). Sem esse
   registro a virada não acontece (condição (5) do Critério para on).
   Medição: `GET /api/health` traz `processoIniciadoEm` (ISO UTC, só muda quando o
   processo reinicia) e `motorModo` (`off|sombra|on`, `null` se a leitura falhar).
   Rode `python3 scripts/medir_restart_railway.py --url <URL_BASE> --esperado <modo>
   [--saida arquivo.json]` ANTES de trocar a env (só lê `/api/health`; stdlib pura).
   Ele guarda a base e mede, a partir de T0 (instante da troca), a primeira falha, o
   processo novo (`processoIniciadoEm` mudou), `motorModo` esperado, `lacoVivo` e a
   indisponibilidade somada. Três modos de T0:
   - interativo (padrão): o script pede Enter NO INSTANTE em que você aplica a troca;
   - `--troca-iso 2026-12-15T09:58:30Z`: você já trocou e informa o horário (UTC);
   - `--cmd-troca '<comando>'`: o script dispara o SEU comando e conta T0 antes dele.
     É mutação de produção: só com ordem explícita do Alex.
   Saídas: 0 = medido (imprime a linha pronta para a tabela abaixo, falta a assinatura
   do Alex); 1 = timeout sem processo novo/modo esperado (a troca NÃO reiniciou o
   serviço sozinha, restart manual); 2 = pré-condição (health inacessível, build sem
   `processoIniciadoEm`, argumento inválido); 3 = anomalia (o processo reiniciou com
   `motorModo` != esperado: a env não foi aplicada). `--autoteste` valida o script
   contra um servidor falso local.
   Decisão fechada (2026-12-14, Alex: "deixa público como está"): `/api/health` é público e `motorModo` expõe a configuração do executor a qualquer um; não é segredo, sem restrição a admin nem a `X-Observabilidade-Chave`.
2. Trocar `B3_MOTOR_EXECUTOR` para `sombra` no Railway e garantir o restart.
3. Confirmar no log que o modo é `sombra` e que as linhas `motor h01 tick` aparecem
   no pregão.

| Virada | Data | Troca reinicia sozinha? | Latência troca → processo novo | Assinatura do Alex |
|---|---|---|---|---|
| off → sombra | 2026-12-15 | sim (`processoIniciadoEm` mudou: 01:59:41Z → 02:14:34Z) | ≈ 41 s até o processo novo, ≈ 46 s até responder 200 com `motorModo=sombra`; fora do ar 12,3 s (502 às 02:14:27Z, depois TimeoutError até o 1º 200) | |
| sombra → on | | | | |

Nota (medição de 2026-12-15, troca real pelo conector do Railway, `set-variables`, projeto bolsIA, produção, serviço b3agente, concluída às 02:13:53Z no máximo; 1º 502 às 02:14:27Z, ≈ 34 s após a troca; 1º 200 do processo novo ~02:14:39Z; tempos contados de 02:13:53Z, ± alguns segundos porque o horário exato da chamada não foi capturado): o script mediu 14,9 s contra um T0 sintético (`--troca-iso` 40 s no futuro), então o número válido é o de ≈ 41 s (processo novo) e ≈ 46 s (200 com `motorModo=sombra`) da troca real; a medição interativa da aba 0 (T0 = Enter minutos antes da troca, 506 s) é inválida; e `lacoVivo=true` no 1º 200 do processo novo vem do heartbeat persistido no kv, não prova que o laço novo já bateu (confirmar nas linhas `motor h01 tick` do log).

## Leitura da sombra

Fontes: tabela `execucoes_sombra` (SQLite do servidor) e as linhas de log
"sombra: divergência legado x motor". Colunas úteis: `dia_pregao`, `ticker`,
`tipo_marco`, `acao_motor`, `regra_motor`, `preco_motor`, `executou_legado`,
`preco_legado`, `motivo_legado`, `rotulos` (lista JSON), `divergente`.

Só `nao_explicada` conta contra a virada, e conta por PERTINÊNCIA na lista JSON
`rotulos`, nunca por igualdade da lista (a linha pode trazer também a etiqueta
`trajetoria_marca`):

```sql
SELECT dia_pregao, ticker, tipo_marco, acao_motor, regra_motor, preco_motor,
       executou_legado, preco_legado, motivo_legado, rotulos
FROM execucoes_sombra
WHERE EXISTS (SELECT 1 FROM json_each(rotulos) WHERE value = 'nao_explicada')
ORDER BY dia_pregao, criado_em;
```

Contagem por dia e rótulo:

```sql
SELECT e.dia_pregao, j.value AS rotulo, COUNT(*) AS linhas
FROM execucoes_sombra e, json_each(e.rotulos) j
GROUP BY e.dia_pregao, j.value
ORDER BY e.dia_pregao, j.value;
```

Rótulos esperados (1 a 9, não contam): `h01_sem_serverEnabled`, `d09_call_vendida`,
`r2_sem_abertura`, `alvo_no_limite`, `gap_abertura` (só com os dois lados
executando), `r5_lacuna`, `a13_irmas`, `r1_mais_estrita`, `politica_produto`.
Execução por gap do motor (não barrada por política) sem rompimento visto pelo
legado é SEMPRE `nao_explicada`: a prova A1 de `regras.py:102-120` não distingue a
abertura da véspera (daí a medição D-08).

Simplificação da sombra (orquestrador, 2026-12-13; ver `DECISIONS.md` "Simplificação
da sombra, 2026-12-13" e o bloco de mesmo nome do `53-CONTEXT.md`, citados só por
título e data): não há classificação que tire linha da contagem. A linha divergente
cujo (t, marco) tem marca nao_validado leva a etiqueta informativa
`trajetoria_marca` como último rótulo (53-08). Sem rótulo esperado, sai
`["nao_explicada", "trajetoria_marca"]` e conta como `nao_explicada`; com rótulo
esperado, mantém o rótulo e ganha a etiqueta (ex.: `["politica_produto",
"trajetoria_marca"]`).

Procedimento de revisão manual antes da virada:

1. Por sessão de sombra, listar à parte as linhas com `trajetoria_marca`:

```sql
SELECT dia_pregao, ticker, tipo_marco, acao_motor, regra_motor, preco_motor,
       executou_legado, preco_legado, motivo_legado, rotulos
FROM execucoes_sombra
WHERE dia_pregao = :dia
  AND EXISTS (SELECT 1 FROM json_each(rotulos) WHERE value = 'trajetoria_marca')
ORDER BY criado_em;
```

2. O Alex revisa cada linha (o que o `on` teria feito com a marca; se a venda ou o
   bloqueio do motor seria correto) e registra aqui data, linha e parecer. Sem o
   registro de todas as linhas `trajetoria_marca` dos pregões contados, a virada
   não acontece.
3. Por sessão, o Alex também faz a revisão manual das linhas com os rótulos 4 a 9
   (`alvo_no_limite`, `gap_abertura`, `r5_lacuna`, `a13_irmas`, `r1_mais_estrita`,
   `politica_produto`) antes da virada.

| Data | Pregão | Linha (id) | Parecer | Alex |
|---|---|---|---|---|
| | | | | |

Quatro divergências sombra × on na trajetória da marca são conhecidas e podem NÃO
gerar linha nenhuma (os dois lados sem executar); a revisão manual não as prova, e
elas ficam em Limitações conhecidas: (1) gap legítimo com recusa da política ou
lastro; (2) gap legítimo que sai ENFILEIRAR; (3) conta H-01 em `sombra_somente` sem
evolução da marca; (4) `/api/cycle` em sombra × `_CYCLE_BUSY`.

No caso legítimo com volta no tick de nascimento (R2 do motor, legado sem
rompimento visto), a linha sai `nao_explicada` por desenho, com a etiqueta
`trajetoria_marca`; com a leitura (A) isso pode ocorrer em qualquer pregão com gap
de abertura recuperado, não só depois de restart: cada ocorrência zera a contagem
de pregões limpos até o Alex revisar a linha.

## Critério para on

TODAS as condições:

1. **Sombra limpa.** ≥ 2 pregões completos em sombra sem `nao_explicada`, revisados
   pelo Alex. Linha com a etiqueta `trajetoria_marca` sem rótulo esperado conta como
   `nao_explicada`. Além disso, a virada exige a revisão manual registrada de TODAS
   as linhas `trajetoria_marca` desses pregões (inclusive as que têm rótulo
   esperado) e a revisão, por sessão, das linhas com rótulos 4 a 9 (`alvo_no_limite`,
   `gap_abertura`, `r5_lacuna`, `a13_irmas`, `r1_mais_estrita`, `politica_produto`),
   conforme a Leitura da sombra (Simplificação da sombra, 2026-12-13). As quatro
   divergências conhecidas na trajetória da marca podem não gerar linha e não são
   provadas por este critério: o Alex as conhece (Limitações conhecidas) antes de
   assinar.
2. **Medição D-08.** Nesses pregões, open/low/high de cada fonte nos primeiros 20
   min do contínuo são do dia corrente (não do pregão anterior): comparar as linhas "medicao D-08 abertura"
   com a vela diária da véspera no `candle_cache`; open igual ao da véspera depois
   da abertura é reprovação. Sem esta condição a prova A1 da R2 não distingue a
   abertura de ontem: o filtro da vela da véspera do executor é heurístico e não age
   sem vela em cache.
3. **Assinatura** do Alex (a assinatura vale para as condições (1) e (2)), com data, nesta tabela ou no `DECISIONS.md`, da medição
   D-08 e da revisão da condição (1).
4. **H-01.** Nas 2 sessões de sombra, ≥ 1 linha obslog `motor h01 tick` com
   `decidiu` ≥ 1 (houve decisão H-01 com cache fresco), OU registro explícito,
   assinado e datado pelo Alex, de que H-01 fica sem efeito no tick e as contas sem
   `serverEnabled` ficam protegidas só pelo despertar. Para justificar o registro,
   somar `sem_cache`, `cache_velho` e `cache_fresco` das linhas `motor h01 tick` do
   dia (campos `modo`, `contas`, `tickers`, `sem_cache`, `cache_velho`,
   `cache_fresco`, `executou`, `decidiu`).
5. **Restart.** Registro datado, feito antes do pregão da virada para `on`, de que a
   troca de env reinicia o processo (sozinha ou com restart manual) e da latência
   medida, porque o rollback real é troca de env + restart (tabela da seção Virada
   off → sombra).

| Condição | Data | Registro | Assinatura do Alex |
|---|---|---|---|
| (1) sombra limpa + revisões | | | |
| (2) medição D-08 | | | |
| (3) assinatura | | | |
| (4) H-01 | | | |
| (5) restart | | | |

## Virada sombra → on

1. Trocar `B3_MOTOR_EXECUTOR` para `on` e garantir o restart (latência registrada
   na condição (5)). Caminho recomendado: sempre passar por sombra.
2. O que muda para o usuário:
   - no pregão, `/api/cycle`, run-now e o ciclo imediato de buy/sell só acordam o
     laço; a meta do despertar é até 5 s com o laço ocioso (o tick em andamento pode
     atrasar: durante o corpo do tick o pedido espera o fim do tick); a latência
     pedido→início fica no obslog; respostas com o mesmo formato, `executed: 0` e
     `acordado: true`;
   - fora do pregão `/api/cycle` roda o ciclo de hoje (com vencimento); com
     kill-switch ligado o despertar não acorda;
   - toast "Proteções conferidas pelo servidor em instantes." (D-10);
   - PUT de stop/alvo: 422 em lado errado contra cotação válida em cache, grava
     "não validado" sem cotação válida, geometria segue 400 (D-07, H-03, H-04);
   - contas sem `serverEnabled` são decididas no tick só com cotação de cache e
     avisadas quando executa ou é barrada (D-11, H-01); o aviso "Operador desligado"
     continua como hoje.
3. Acompanhar no primeiro pregão: linhas `motor h01 tick`, tabela `execucoes`
   (uma linha por venda do motor, com `idade_cotacao_s`, `fonte`, `regra_id`,
   `versao_motor`) e os avisos de marco (`avisoMarcoNaoValidado`).

## Rollback

Rollback `on` → `off` ou `sombra`: troca de env + restart do processo (R-18:
`os.environ` só muda no restart). A latência registrada na seção Virada off →
sombra é o tempo de exposição.

1. ANTES de trocar a env, listar no kv as posições com `marcoNaoValidado` (por
   conta). Anotar ticker, marco e estado (`pendente` ou `lado_errado`).
2. Trocar a env para `off` ou `sombra` e garantir o restart.
3. Depois da troca, o ramo legado de A1 não vende marco ainda marcado: avisa 1×/dia
   (`avisoMarcoNaoValidado`), limpa a marca na 1ª cotação válida do lado certo e,
   com cotação válida do lado errado, passa a marca `pendente` para `lado_errado`.
   O critério de "válida" é o da R1 do motor (`motor_insumos.validar_ao_salvar`:
   sessão contínua e `as_of` a partir do início do contínuo), não o frescor por idade
   do legado (53-09, revisão pós-gate rodada 1). D-13 estreita: na volta para `on`, a
   marca não é tratada como gap legítimo.
4. A guarda do legado (`agent._guarda_marca_nao_validado`) grava só a marca, nunca
   `stopCriadaEm`/`alvoCriadaEm`, e só mexe na marca com a sessão no contínuo
   (DECISIONS "Fase 53: regra da D-13 depois do gate 53-13", itens 1, 3, 5 e 6 e
   "Item 4 (revisado, 2026-12-13): piso de armação", que substitui os itens 2 e 4
   antigos).
5. Volta sombra → on no mesmo pregão: coberta pelo marcador do piso de armação
   gravado pela sombra (gravação em sombra confirmada pelo Alex na linha
   `Confirmação de proveniência da D-13 (2026-12-13)` do `53-CONTEXT.md`, resposta
   literal:
   "Siga c as recomendações"). Em sombra → on no mesmo pregão só executa cruzamento
   posterior (R3).
6. Volta off → on no mesmo pregão: é restart sem marcador (o `off` não grava) e o
   gap tardio da Fase 52 vale no 1º tick do processo novo (laço parado); custo
   aceito.
7. Risco da virada, com destaque: na ida off → on com marca limpa em off (a guarda
   legada limpou `marcoNaoValidado` na 1ª cotação válida do lado certo, sem carimbo),
   a posição volta para `on` com o carimbo da véspera e sem marcador, então o 1º tick
   do processo novo pode vender no gap a preço de abertura com o mercado já do lado
   certo. Por isso o caminho recomendado de virada e de volta é off → sombra → on (a
   sombra grava o marcador e observa os tickers antes do `on`). Off → on direto com
   marca limpa em off é custo aceito pelo Alex (c1 aceito, 2026-12-13; resposta
   literal "P, c1 aceito, c3 ciente"), sem bloqueio por código.
8. Idempotência persistida em `execucoes` (chave R8 única) evita reexecução. As
   tabelas `execucoes` e `execucoes_sombra` podem ficar; a migração reversível é
   `DROP TABLE execucoes; DROP TABLE execucoes_sombra;` (nenhum leitor legado
   depende delas).
9. Troubleshooting: uma marca `marcoNaoValidado` malformada (valor que não é objeto)
   bloqueia a venda e repete o aviso: `store.atualizar_marca_nao_validado` devolve
   False e nada limpa a marca. O usuário resolve salvando o marco de novo no modal
   (fail-closed intencional).

## Medição D-08

Nos primeiros 20 min do contínuo, `motor_sombra.medir_abertura` grava 1 linha de
obslog "medicao D-08 abertura" por ticker por minuto (sem rede), com `t`, `asOf` e
os campos `price`, `open`, `low`, `high`, `fonte` (origem da cotação) e `openVespera` (open da vela diária da véspera no `candle_cache`, quando há). Conferir se são do dia corrente antes
de confiar na R2: comparar o `open` com o da vela diária da véspera no
`candle_cache`; igual depois da abertura = fonte devolvendo o pregão anterior.

Janela de 1200 s: a R2 sem abertura provada só enfileira dentro de
`janela_abertura_s = 1200` (20 min do contínuo). Fora da janela, a ausência de
abertura não enfileira e a R3 executa a `min(gatilho, último)`.

## Medição do orçamento

D-12 (Opção B): A1 roda na cadência `intervalMin` de hoje. Antes de reavaliar a
Opção A (A1 a cada 300 s), medir em sombra a fatia `agente` da brapi (orçamento de
15k requisições/mês para o app inteiro, ADR-010). A fase não acrescenta requisição:
contas H-01 e a sombra só leem cache. Cadência `intervalMin` da Opção B e a perda de
marca atrasada de execuções tardias estão em `DECISIONS.md` (D-12).

## Limitações conhecidas

- **D-09:** parte livre de ação com CALL vendida fica sem proteção automática até a
  Fase 3 (em `on`, stop/alvo da ação com CALL vendida aberta bloqueia a saída inteira
  e avisa).
- **Escopo:** A2 a A5 e P1 seguem no legado (D-04); `execucoes` sem rota de leitura
  até a Fase 4; watchdog de 750 s é Fase 4.
- **D-13 estreita** (gate 53-13 item 4, composição do Esclarecimento do item 4,
  confirmada pelo Alex em 2026-12-13): em `on`, stop/alvo salvo sem cotação válida
  cuja 1ª cotação válida já está do lado errado só executa como gap legítimo se foi
  salvo antes do contínuo desse pregão E havia referência E ela estava do lado
  certo. Nos demais casos (salvo durante o contínuo, sem referência, referência do
  lado errado) não executa: fica em `lado_errado`, com aviso `lado_errado_ao_salvar`
  1×/dia, até uma cotação válida do lado certo; o usuário revisa o marco ou vende a
  mercado.
- A regra da D-13 é a de `DECISIONS.md` "Fase 53: regra da D-13 depois do gate
  53-13", itens 1, 3, 5 e 6 e "Item 4 (revisado, 2026-12-13): piso de armação" (que
  substitui os itens 2 e 4 antigos), citada por referência, não reescrita aqui.
  Confirmação do Alex, linha "Confirmação da regra provisória da D-13" do
  `53-CONTEXT.md` (2026-12-13, resposta literal "A", à pergunta "Confirma a regra
  provisória da D-13 (itens 1-6) com a leitura A ou B para o piso de armação?").
  Efeito operacional do piso de armação: depois do 1º tick válido do ticker no
  pregão (ou, para ticker que o laço não observava, do 1º tick do laço no processo)
  só cruzamento posterior executa (R3), inclusive depois de recusa de política
  (Estudo/sinalizar, tetos), lastro liberado, conta que vira elegível tarde e
  R5-ATRASO. Com o laço já rodando e o ticker observado, o caso legítimo com volta e
  o T1 do incidente saem pela R2 no tick de nascimento (leitura (A), confirmada em
  2026-12-13).
- **Custos aceitos da D-13:**
  - stop salvo sem referência fica sem proteção automática até a 1ª cotação válida do lado certo (adendo) ou edição;
  - caso residual, estreitado pelo item 5 (idade da referência): stop salvo durante o
    contínuo, sem cotação válida até o fechamento e com referência do lado certo do
    pregão anterior ao salvamento (`refEm` ≥ início do contínuo do último pregão
    encerrado antes de `salvoEm`) vende no gap de abertura do pregão seguinte se a
    1ª cotação válida já vier cruzada no tick de nascimento do marcador do ticker
    (ticker observado pelo laço desde antes ou 1º tick do processo; leitura (A));
    referência mais velha conta como sem referência;
  - recusa transitória (banco ocupado) no tick de nascimento perde o gap; a proteção
    segue pela R3;
  - ticker que o laço não observava (conta que fica elegível tarde) não tem gap;
  - fora do laço (rotas, passada rápida do despertar) não há decisão de gap e a marca
    não é limpa. Regra do despertar fora do laço, linha `Confirmação da regra fora do
    laço da D-13` do `53-CONTEXT.md` (2026-12-13): "P, c1 aceito, c3 ciente"; opção
    (P), c1 aceito, c3 ciente; c2 confirmado na linha `Confirmação de proveniência
    da D-13 (2026-12-13)` ("Siga c as recomendações"). Com a opção (P), a passada
    rápida do despertar (PUT, buy/sell, `/api/cycle` em on) é fora do laço: se ela vê
    primeiro a 1ª cotação válida já cruzada de um stop sem marca, a venda sai pela R3
    a mercado (T1: 27,94) e não pela R2 a 27,89 do tick de nascimento; a passada não
    escreve `LAST_USER_RUN`, então o laço segue rodando a conta na cadência
    `intervalMin`;
  - restart com marcador persistido mantém o piso do marcador (só R3; c3 ciente,
    2026-12-13);
  - conta com `intervalMin` maior, não devida no tick de nascimento do marcador, só
    tem R3 no tick seguinte;
  - exceção no `quotes_getter` no 1º tick deixa os tickers da conta não observados
    (piso do 1º tick, lado conservador);
  - a 1ª cotação válida sem prova de abertura (sem open/low/high do dia) consome o
    tick de nascimento do marcador do ticker: se a abertura do dia tinha cruzado o
    marco, o gap legítimo se perde no pregão e sobra só a R3 (custo aceito, aviso
    para ciência na pergunta da regra fora do laço, registrado no DECISIONS "Regra
    fora do laço, 2026-12-13" (Custos registrados junto); depende da medição D-08,
    gate 53-13 item 9 (c), condição (2) do Critério para on).
- **Divergências conhecidas sombra × on na trajetória da marca** (mantidas pela
  Simplificação da sombra, DECISIONS "Simplificação da sombra, 2026-12-13"):
  - gap legítimo com recusa da política ou lastro: o `on` limpa a marca e a sombra
    grava `lado_errado` pela guarda legada;
  - gap legítimo que sai ENFILEIRAR: o `on` limpa a marca e vende pela R3 no tick
    seguinte, e a sombra fica em `lado_errado`;
  - conta H-01 em `sombra_somente` sem evolução da marca (confirmado na execução do
    53-10: o marcador é o mesmo em sombra e em on, a marca difere);
  - `/api/cycle` em sombra × `_CYCLE_BUSY` deixando o ticker sem observação no tick.
  Podem não gerar linha nenhuma na sombra; quando geram, a linha leva
  `trajetoria_marca` e passa pela revisão manual antes da virada.
- **Sem backfill de carimbo:** posições abertas antes do deploy não têm
  `stopCriadaEm`/`alvoCriadaEm`, então `criada_em` é None e a R2 nunca se aplica a
  elas; o gap de abertura segue a R3 do motor até o usuário regravar o marco com valor
  novo. Não há backfill nesta fase. Backfill com carimbo conservador (por exemplo o
  instante do deploy) é decisão do Alex e fica listado como opção, não implementado;
  o reenvio do mesmo valor pelo modal não carimba.
- **Cache frio depois de restart:** depois de um restart do Railway, o cache de
  cotação em processo (`candle_provider.peek_quote`) está frio, e contas sem
  `serverEnabled` ficam sem proteção no tick até alguém abrir cotação daquele ticker
  (aceito no gate 53-13 item 5; item 5 confirmado de forma específica em 2026-12-13
  na linha `Confirmação de proveniência da D-13 (2026-12-13)`). O sinal de observação
  é a linha `motor h01 tick` com `sem_cache` alto logo depois do restart; o despertar
  e o ciclo de contas com `serverEnabled` não dependem desse cache.
- **Tick H-01:** o tick periódico de conta H-01 roda só proteção (sem entradas nem
  opções, sem catraca); a passada rápida do despertar roda o ciclo completo, com
  entradas e opções, como o `/api/cycle` de hoje.
- **`/api/cycle` em `on`** ainda chama `get_quotes_exclusive` para montar
  `out["quotes"]` (só resposta de estado, não execução).
- **`pending_orders.py`** (~198-207) cria posição nova sem
  `posicaoId`/marcos/carimbo: em `on` essa posição não tem Ordem até o usuário gravar
  um marco por `store.set_position`; recompra no mesmo dia por esse caminho não ganha
  nonce novo e a chave R8 pode coincidir com a de uma venda anterior do mesmo ticker.
  Não corrigido na Fase 53; plano próprio. **Corrigido no quick 261214-pid
  (2026-12-14):** o trecho era `_restaurar_posicao` (venda pendente total); a
  posição volta com o mesmo `posicaoId` e, no cancelamento, com marcos e carimbos
  originais. Compra pendente já nascia via `store.buy`.
- **Laço do agente:** o corpo do tick não tem `try/finally` (os guardiões de fonte
  proíbem reindentar); cancelar no meio do tick deixa o registro do despertador
  velho até o próximo `registrar`. Efeito prático só em shutdown.
- **Paridade (exceção datada, gate 53-13 item 10 (a)):** os campos de execução só do
  servidor não existem no `deviceStore`; ver nota no `CLAUDE.md` depois do aval do
  Alex.
