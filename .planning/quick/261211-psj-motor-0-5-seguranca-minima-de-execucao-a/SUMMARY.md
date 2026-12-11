---
quick_id: 261211-psj
status: complete
commits: [e978e3c6, 2841f9b0, 0fc9335f, f6b166b6, 7d8e4f2d, fe231ee2, 4956e236, cbacda26, 3e159ab7, 71e7bd00, 81e41db1, f5902307]
---
# Summary — Motor 0.5: segurança mínima de execução antes do pregão de 14/12

Fase 0.5 do plano "Motor de Decisão de Ordens" (ADR-028 a escrever na Fase 1).
Ataca os dois incidentes reproduzíveis sem esperar o núcleo puro. O vencimento
registrado às 10:00 como "COMPRA a 0,00" fica fechado. A venda RENT3 no
fechamento da véspera (11/12 10:05) fica fechada só se o carimbo da fonte, na
abertura, ainda for o da véspera; isso não está provado (ver "Carimbo real das
fontes").

## O que mudou

- **R1 — frescor da cotação**
  - `server/app/frescor.py` (novo, puro): `carimbo_epoch` aceita só epoch em
    segundos entre 2001 e 2100 (ms, 1e20, NaN → None); `avaliar` devolve
    `{ok, motivo: sem_carimbo | fora_do_pregao_corrente | cotacao_atrasada,
    idadeS, asOf}`; limite `B3_MOTOR_MAX_IDADE_COTACAO_S` (padrão 900) lido ao
    vivo; `frase()` arredonda a idade para cima.
  - `brapi._map_quote`, `yahoo._map_quote_row` e `yahoo._quote_chart` retêm
    `asOf` (aditivo).
  - `candle_provider.get_quotes_exclusive` anexa `frescor` em CÓPIA a toda
    cotação devolvida (cache intacto); carimbo absurdo não derruba o lote.
  - A1 (stop/alvo de ação, `agent.py`): com `frescor.ok is False` não vende,
    não ajusta trailing/gestão/alvo dinâmico, não consome teto; marco segue
    armado; warn no Diário 1x/dia; com `serverEnabled` e modo executar, push
    `cotacao_atrasada` pelo funil da 261211-nex. Vendas executadas gravam
    `asOf` e `idadeCotacaoS`. Linha `tick:` ganha `atrasadas=N`.
  - Só `fora_do_pregao_corrente`/`sem_carimbo` devolvem o intervalo do usuário;
    `cotacao_atrasada` não (evita re-busca a cada 300 s e queima da cota brapi).
  - P1 (`pending_orders`): cotação não-fresca → `OrdemPendenteErro`, ordem segue
    pendente com `ultimoErro`, aviso 1x/dia sem push.
  - `B3_DEV_MERCADO_ABERTO` libera só `fora_do_pregao_corrente`;
    `B3_AFTER_MARKET` não libera nada.
  - Cotação sem a chave `frescor` mantém o comportamento legado.
- **R7 — vencimento de opção (A3/A4)**
  - No dia do vencimento só liquida a partir de `pregao.AFTER_FIM` (18:00), não
    mais às 10:00. A revisão adversarial mostrou que ciclos manuais
    (`/api/cycle`, run-now, imediato) rodam depois de 16:55 e o candle diário
    do dia ainda está em formação; por isso 18:00 e não `FECHAMENTO`.
  - Preço de referência: `close` do candle DIÁRIO do ativo-objeto na data do
    vencimento, via `snapshot_getter` existente (sem fonte nova, ADR-020).
    Fail-closed: sem candle, ou `cacheStatus == "stale"` no próprio dia, não
    liquida e avisa 1x/dia. Evento ganha `referencia`.
  - `_bump_ops` do vencimento MANTIDO (D2 do plano do Operador fala em "mesmo
    `maxOpsDia`"); o consumo agora cai no ciclo das 18:00 ou no pregão seguinte.
  - ADR-005 com adendo datado.
  - Espelho em `web/src/persistence.js` (`deviceStore.cycle`): mesmo corte e
    mesma recusa de candle stale, via `api.technicals`.
- **`/api/health`**: HTTP 200 sempre, `ok`/`build` preservados, acrescenta
  `lacoVivo`, `heartbeatHaS`, `degradado`. Helper `agent.saude_laco`
  compartilhado com `status_snapshot` (payload byte-idêntico, testado).
- **Carimbo**: `F10-20261211-06` (`web/src/version.js` via `bump.sh` +
  `SERVER_BUILD_ID`, histórico -05 preservado). Não publicado.

## Guardiões atualizados (nota datada, nenhum apagado)

`test_execucao_fora_pregao.py` (V1, V3, V4 + V4b novo), `relogio_pregao.py`,
`test_agent_options.py`, `test_opcoes_lastreadas_vencimento.py`,
`test_push_marco_nao_executado.py`, `web/tests/test_execucao_fora_pregao.mjs`
(C6, C7, C10 novo). Intactos: `test_fase3_operador`, `test_push_payload`
(exatamente 2 `push_titulo`).

Testes novos: `test_frescor.py`, `test_frescor_getter.py`,
`test_frescor_ciclo.py`, `test_frescor_pendentes.py`,
`test_vencimento_pos_fechamento.py`, `test_health_laco.py`.

## Revisão adversarial

Três revisões (frescor, vencimento, regressão), cada uma com verificador.
Aplicados: carimbo absurdo derrubava o lote; frase "15 min, acima de 15 min";
liquidação às 16:56 com candle parcial/stale (alta); espelho web idem; frase
errada no ADR-005; re-rodada a cada 300 s com cotação atrasada.

Não aplicados (limitações conhecidas):
- `regularMarketTime` do Yahoo é hora de atualização do registro, não do
  último negócio; carimbo das 10:03 sem negócio novo passaria. Precisa captura
  real 10:00–10:15 para escolher o segundo sinal.
- `quote_cached` devolve a cotação velha até o TTL (só disponibilidade).
- Carimbo no futuro conta como idade 0 (sem teto de tolerância).
- Warn permanente com atraso estrutural pode mascarar `semCotacao`.

## Fora do escopo (segue sem frescor)

Entrada automática A5 (`fechamento15m`), opções A2, `PUT /api/position`
(ainda dispara ciclo imediato), rotas manuais, A1 local do `deviceStore`.

## Risco nº 1

O atraso real da brapi grátis nunca foi medido em pregão. Se passar de 900 s,
todo stop fica enfileirado com push `cotacao_atrasada`; com Yahoo de backup
(15 min constantes) isso é o comportamento esperado. Válvula: env
`B3_MOTOR_MAX_IDADE_COTACAO_S` no Railway. Medir em 14/12 por `idadeCotacaoS`
das vendas e `atrasadas=N` no tick.

## Carimbo real das fontes (fixtures pós-fechamento de 11/12)

- brapi MGLU3: `regularMarketTime = 2026-12-11T21:00:00.000Z` → `asOf` 18:00:00
  BRT (o mapeador converte ISO corretamente; guardiões `test_frescor*.py` usam a
  fixture real). Valor redondo no fim do after: parece carimbo de sessão, não
  de último negócio.
- Yahoo v8 chart: 18:05:49 BRT → hora de atualização do registro, não de negócio.
- Consequência: se na abertura a brapi mantiver o carimbo da véspera até o
  primeiro negócio, o caso RENT3 fica barrado (`fora_do_pregao_corrente`); se
  ela carimbar a hora da consulta, passa. O teste definitivo é a captura de
  segunda 14/12 entre 09:55 e 10:15.
