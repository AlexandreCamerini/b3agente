# 53-12: proposta de notas para o CLAUDE.md (aguarda "aprovado" do Alex)

Estado: NADA foi aplicado ao `CLAUDE.md` (`git diff --quiet CLAUDE.md` sai 0). Só
depois do "aprovado" do Alex (mensagem dele, não de agente) o executor ACRESCENTA
os dois trechos abaixo, sem apagar nem reescrever texto existente. É a "reversão
deliberada com nota" que a regra de guardiões exige.

## Nota 1: guardrail "Stop/alvo nunca são vetados" (geometria 400 × 422)

Onde: logo depois da frase "Marco legado inválido não dispara venda (D-13)." do
bullet, como parágrafo indentado de continuação (texto antigo preservado).

Texto a acrescentar:

```
  NOTA (Fase 53, 2026-12-14; gate 53-13): o 400 da lista acima vale com
  `B3_MOTOR_EXECUTOR=off` (padrão) e `sombra`. Com `on`, os itens relativos à
  cotação (stop ≥ cotação, alvo ≤ cotação) saem do 400: marco ALTERADO do lado
  errado contra cotação válida em cache é recusado com 422 (`R4-LADO-ERRADO`,
  `motor_insumos.validar_ao_salvar`, H-04/R-06), e sem cotação válida (cache
  frio, fora do contínuo) o PUT grava com a marca "não validado" e revalida no 1º
  ciclo com cotação válida (H-03). O 400 fica só para a geometria sem preço
  (valor ≤ 0, stop ≥ alvo, alvo ≤ preço médio), via `setups.validar_marcos` com
  `avg` e sem cotação. D-13 da Fase 53 (não confundir com a D-13 da Fase 50
  acima), estreita, gate 53-13 item 4, na composição do Esclarecimento do item 4:
  se a 1ª cotação válida já está do lado errado, só executa como gap legítimo
  quando o marco foi salvo antes do contínuo desse pregão, com referência presente
  e do lado certo; salvo durante o contínuo, sem referência ou com referência do
  lado errado não executa (fica `lado_errado`, com aviso, até a 1ª cotação válida
  do lado certo). Regra completa: DECISIONS.md "Fase 53: regra da D-13 depois do
  gate 53-13" e docs/OPERACAO-motor-executor.md.
```

## Nota 2: guardrail "Paridade obrigatória" (exceção datada)

Onde: logo depois do bullet "Paridade obrigatória" (mesmo bullet, como parágrafo
indentado de continuação).

Texto a acrescentar:

```
  EXCEÇÃO (Fase 53, aprovada no Gate 53-13 item 10 (a), 2026-12-12; confirmada de
  forma específica em 2026-12-13): os campos de execução só do servidor
  (`posicaoId`, `stopCriadaEm`, `alvoCriadaEm`, `marcoNaoValidado` com
  `precoRefSalvar`/`fonteRef`/`refEm`, e `regra_id`/`execucao_id` no histórico)
  são campos de motor do servidor e NÃO entram no `deviceStore`: ele não os produz
  porque não executa A1 em conta logada (H-07/D-06) e só os adota pela carteira do
  servidor (`_adotarCarteiraDoServidor`). O guardião estático
  `web/tests/test_motor_campos_servidor.mjs` trava essa adoção. Campo novo que o
  aparelho ESCREVA continua exigindo os dois stores.
```

## Verificação depois do "aprovado"

- `git diff CLAUDE.md | grep '^-[^-]'` vazio (só acréscimo).
- `grep -c "Fase 53" CLAUDE.md` sobe em ≥ 2 em relação ao HEAD.
- `git diff CLAUDE.md | grep -c "Gate 53-13"` ≥ 1.
