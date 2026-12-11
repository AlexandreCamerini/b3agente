---
quick_id: 261211-nex
status: complete
commits: [f30d647c]
---
# Summary — push de stop/alvo atingido e NÃO executado

Fecha o silêncio aberto pela 261210-sil. O iPhone cala o alerta local quando a
configuração diz que o servidor executa. Antes desta quick, quando um guarda
barrava a venda, o servidor só gravava um warn no Diário, sem push.

## O que mudou

- **`server/app/agent.py`**
  - O campo `naoExecutado` (`tipo`, `motivo`, `t`, `preco`, `limite`, `fonte`) entra nos warns que já existiam:
    - teto diário;
    - teto por operação;
    - lastro na pré-checagem;
    - lastro quando o motor recusa a venda (`pnl None` com a posição ainda na carteira).
  - O campo só é anexado com `ag.serverEnabled`. O `text` dos warns ficou byte-idêntico. Não entrou `t` nem `tag` no topo do evento.
  - `push_eventos_executados` envia esses eventos mesmo com `executed == 0`. O push de execução (`buy`) ficou byte-idêntico: um revisor rodou o funil antigo (`git archive HEAD`) e o novo com as mesmas entradas e o diff deu vazio.
  - Dedupe na kv `pushMarcoNaoExecutado` `{data, chaves}`:
    - chave `ticker|tipo|motivo` por dia BRT;
    - marca antes de enviar, sem `await` entre a leitura e a escrita;
    - falha de kv envia mesmo assim e registra warn no obslog;
    - classe Proteção desligada pula o envio sem marcar.
  - `_avisar_lastro_travado(..., tipo)` passa a usar a chave `lastro:<t>:<tipo>`. Sem isso, o segundo marco do dia (whipsaw) era engolido.
- **`server/app/main.py`**
  - O gate de `_ciclo_com_push` virou `executed or tem_marco_nao_executado(res)`.
  - `SERVER_BUILD_ID` = F10-20261211-05, bump manual porque o deploy é só de backend. O front segue em F10-20261211-04.
- **`server/app/push.py`**: `stop-nao-executado` e `alvo-nao-executado` mapeiam para a classe `protecao` (o interruptor "Proteção" que já existe).
- **`server/app/skill_ref.py`**
  - 4 títulos novos.
  - `PUSH_CORPOS_NAO_EXECUTADO` e `push_corpo_nao_executado`, que degrada para o `text` do evento.
- **Testes**
  - Novo: `server/tests/test_push_marco_nao_executado.py`, com 43 testes cobrindo marcação, gates, funil, dedupe, prefs, `_ciclo_com_push`, ponta a ponta, cópia e contrato com o cliente.
  - `test_push_legibilidade.py`: o parametrize de títulos ganhou as 2 tags novas.

## Desvios do PLAN

1. **Uma chamada a `push_titulo`/`_avisar` no funil.** Os dois ramos convergem numa chamada só, porque o guardião `test_push_payload` conta as chamadas em `agent.py`. O comportamento é o do plano.
2. **Cópia.** O número passou a ser rotulado como cotação ("Cotação R$ X atingiu o stop. …"), no lugar de "Stop a R$ X". A revisão mostrou que "Stop a R$ X" lia como o nível do stop, e num gap a cotação fica abaixo dele. O teto diário aparece como "(N)", igual ao Diário, sem plural errado com N=1. Pior caso medido: 109 caracteres, com cotação R$ 12.345,67 e teto de 100 operações (limite 110). Nenhum dos extremos testados precisou de corte.
3. **Dedupe do lastro no Diário.** Agora é por (ticker, marco), não só por ticker. Num dia de whipsaw o Diário pode mostrar 2 avisos de lastro, um por marco.
4. **Falha de kv no dedupe.** Continua fail-open, como estava no plano, mas agora com warn no obslog. O precedente `_push_sem_cotacao` é fail-closed: lá o risco é spam de "sem cotação"; aqui o único alerta do marco pesa mais.
5. **Teste ponta a ponta.** Usa 2 posições com `maxOpsDia=1`: uma é vendida e a outra é barrada.

## Verificação

- **TDD.** Vermelho com 36 falhas e 5 passando; depois tudo verde.
- **Guardiões que o plano toca** (9 arquivos): 242 passed, rodados de novo depois do ajuste de cópia.
- **Extras do plan-checker** (`agente_sem_cotacao`, `marcos_agente`, `execucao_fora_pregao`, `scheduler_isolamento_aviso_protecao`, `push_registro_evento`, `rebaixamento_operador`, `agent_modo_estudo`, `agent_options`, `lastro_trava`, `entrada_automatica`): verdes. Junto com os 9 acima, 383 passed na rodada do executor.
- **Workflow:**
  - plan-check (Haiku);
  - executor (Sonnet, TDD);
  - 4 revisores adversariais (guardiões, dedupe/concorrência, cópia/guardrails, contrato com o iPhone), cada um com 1 verificador independente;
  - corretor.

  Resultado: 11 achados confirmados ou parciais. 4 foram corrigidos no código, a cópia foi corrigida pelo orquestrador e o resto está documentado abaixo.
- **Suíte canônica** (`bash scripts/executar.sh --testes`): 
  - Backend: 4260 passed, 5 skipped, 3 xfailed, 0 falhas (49:39). A linha de base era 4213 passed; os +47 são os 43 testes novos mais os 4 casos novos de legibilidade.
  - Web: a metade web do script caiu no sandbox antes de rodar qualquer teste. O `mktemp -d` dele usa o temporário do sistema, que o sandbox bloqueia. Rodei à parte, do mesmo jeito que o script roda (`cd web && node tests/x.mjs`): 244 OK, 0 falhas. Esta quick não altera `web/`.

## Limitações conhecidas (não cobertas)

- **Falha de entrega consome o aviso do dia.** O push perdido (sem token ou APNs fora) não é reenviado, porque a marca é gravada antes do envio, como em `_push_sem_cotacao`. A falha aparece no `PUSH_FAIL_TODAY` e no warn "Push NÃO entregue" do Diário.
- **Lastro com Proteção desligada e religada no mesmo dia não avisa de novo**, porque o evento de lastro já é 1x/dia na fonte. Os dois tetos avisam.
- **O push não traz fonte nem ressalva de atraso**, igual ao push de execução. Mudar isso é trabalho separado, nos dois funis.
- **Marco neutralizado por `marcos_efetivos`** (alvo ≤ PM, alvo ≤ stop, stop legado inválido): o iPhone cala e o servidor não executa nem avisa. O buraco vem da 261210-sil. Corrigir exige que o cliente espelhe `validar_marcos` ou um aviso próprio.
- **Exceção por posição** no ciclo (dado corrompido, falha no motor): sem push.
- **Alvo dinâmico:** o servidor estende o alvo, e o iPhone já tinha calado o alerta de alvo atingido. Também vem da 261210-sil; é decisão de produto.
- **Fora do escopo pelo PLAN:**
  - opções (`_avaliar_opcoes`);
  - kill-switch;
  - stop diferente entre iPhone e servidor;
  - toque entre ciclos (o servidor olha só a última cotação);
  - modo sinalizar com o app fechado;
  - entrada.

  M5/D2 (isentar a saída protetora dos tetos) continua como decisão do Alex.
- Sem teste em aparelho. Não publicado.
