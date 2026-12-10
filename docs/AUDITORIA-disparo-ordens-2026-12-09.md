# Auditoria profunda — por que o Operador não dispara ordens (2026-12-09)

Escopo: cadeia de disparo automático (stop, alvo, trailing, entrada automática, ordens pendentes, push) no commit `fed81caf`, que é o mesmo deploy de produção desde 2026-12-03 (Railway `93be8d13`). Auditoria só lê. Nenhuma correção foi aplicada.

Método: 1 mapa (Explore) + 6 finders em paralelo + 8 verificadores adversariais. Foram 2 por grupo de achados (cotação, push, sincronia, execução/testes), e não 2 por achado, para reduzir custo. Também entraram os logs de produção do Railway (só leitura) e a suíte canônica.

## 1. Sumário executivo

O motor de stop/alvo está correto quando recebe preço e o usuário está no laço. A suíte prova isso com 116 testes de execução verdes. A falha mora nas bordas, e o código esconde todas elas. Há três modos, um por camada, e todos silenciosos:

1. **A cotação some.** O agente lê só a brapi (`get_quotes_exclusive`), sem fallback. A fatia de spot (408 req/dia + reserva de 123) é compartilhada com as telas. Quando ela esgota, todo ticker volta com `price=None`, e o ciclo pula a posição sem log de servidor e sem push. Em produção, todo dia útil às 17:08 BRT, o `snapshot-diario` registra 13/13 tickers sem cotação e `gravadas=0/15`.
2. **O usuário não está onde a UI diz.** No iPhone, a UI lê o estado local. Pode mostrar "Operador ligado · Executar" enquanto o servidor tem `serverEnabled=false`, que deixa o usuário fora do laço, ou `appMode=estudo`, que faz o ciclo só sinalizar.
3. **O push não tem para onde ir e ninguém fica sabendo.** O token APNs só é registrado por toque manual em "Ativar push". `send_to_user` devolve `sent=0` sem levantar erro. `_notify` descarta esse retorno, e o contador de falhas só conta exceções.

Tendência: os testes validam o motor com entradas perfeitas (preço injetado, `serverEnabled` gravado direto no kv, pregão forçado). Todos os defeitos reais estão do lado mockado dessa fronteira.

## 2. Evidência de produção (Railway, `b3agente`/production)

- Deploy ativo: `fed81caf`, de 2026-12-03 15:59Z. A task do scheduler está viva, porque os hooks pós-fechamento rodam a cada 5 min.
- Todo dia útil (03, 04, 07 e 08/12):
  `snapshot-diario: gravadas=0/15 semCotacao=0 erros=0 tickersSemCotacao=B3SA3,BBAS3,BBDC3,BBDC4,CSAN3,GOAU4,ITUB4,PETR3,PETR4,RENT3,VALE3,VIVT3,WEGE3`, seguido de `15 conta(s) sem ponto de fechamento`.
- No mesmo intervalo, `dia-na-bolsa ... yahoo=66`: o Yahoo responde, a brapi do agente não.
- Nenhuma linha `[agent]`/`[pending-orders]` de falha. **Isso não prova nada.** O laço só imprime em falha e o ciclo normal não loga (ver A3).
- **Prova decisiva (stream DNS do Railway, 08/12, `@qname:brapi.dev`):** o serviço resolve `brapi.dev` a cada tick, de 5 a 7 lookups a cada ~5 min, até **18:15:15Z (15:15 BRT)**. Depois disso, **zero lookups até o fim do pregão**, inclusive no snapshot das 17:05–17:15 BRT. No mesmo período, `query1.finance.yahoo.com` tem centenas de lookups por hora. Duas conclusões:
  - Há tráfego real para a brapi, então o `BRAPI_TOKEN` existe e responde.
  - O agente deixa de chamá-la no meio da tarde. Esse é o padrão de `brapi_budget.reservar("spot")` negando localmente (orçamento esgotado), não o de erro HTTP nem de token ausente.

  Das 15:15 às 16:55 BRT, nenhuma posição de nenhum usuário tem stop, alvo ou pendente avaliado.

## 3. Achados confirmados (ordenados por severidade)

### Críticos / altos

| # | Onde | Problema | Evidência | Correção sugerida |
|---|---|---|---|---|
| A1 (crítico) | `server/app/candle_provider.py:608-653`, `brapi_budget.py:37,44-46,153-205` | O agente, as ordens pendentes e o snapshot leem só a brapi, sem fallback e sem fatia própria. A fatia de spot (408 + reserva 123 de um teto de 714/dia) é a mesma das telas (`_quote_brapi`, `candle_provider.py:~499`). Quando esgota, `price=None` para todos. | Simulação de 2 verificadores, com orçamento e TTL reais e 13 tickers: com o ciclo a cada 300 s, o primeiro `None` aparece às 15:56–16:00. Com `intervalMin=15` e só o agente, não esgota (364 de 408). Então o esgotamento em produção depende da soma dos consumidores (telas, pendentes, vários usuários). **Em produção, o egress para `brapi.dev` para às 15:15 BRT** (DNS de 08/12, seção 2), o que confirma o esgotamento. | Criar uma fatia `agente` no `brapi_budget` com prioridade sobre as telas, dimensionada pelos tickers distintos de posições e pendentes. Ou fazer fallback **por lote** para o Yahoo, com `source` rotulado, sem misturar fontes no mesmo ciclo (ADR-008). |
| A2 | `server/app/agent.py:1149-1150, 1193-1196, 1384-1388` | Com `price is None`, o ciclo dá `continue` sem registro. O único rastro é um warn no Diário do usuário, cujo texto culpa "provável rate-limit do provedor". O agent.py não usa obslog: `grep -c obslog` dá 0. | Leitura confirmada (trecho em `agent.py:1193-1196`). | Usar `obslog.log("agent", ..., level="warn")` com o motivo categorizado: sem token, orçamento esgotado ou HTTP. Mandar push de classe `protecao` "stop/alvo não avaliados: sem cotação", no máximo 1 por dia. |
| A3 | `server/app/agent.py:1578-1930` | O laço e o ciclo não emitem nenhum log no caminho normal. Os `print` usam o prefixo `[agent]` e só saem em falha. Não há como saber pelos logs se o Operador rodou. | Os logs de 5 pregões não têm nenhuma linha do laço. | Um `obslog` por tick de pregão com: usuários, executadas, tickers sem cotação, kill-switch e gate. |
| A4 | `web/src/App.jsx:7000-7003`, `web/src/notify.js:338-360` | O token APNs só é registrado em `onAtivarPush`, o botão "Ativar push". Nada registra no boot ou no login, nem renova depois de reinstalar o app ou de a Apple descartar o token. | `grep registerPush(` tem 1 chamador. `syncPushPrefs` manda `token=""`. | Chamar `registerPush` automaticamente no boot, quando há sessão e a permissão já foi concedida. É idempotente: `register_token` deduplica. |
| A5 | `server/app/main.py:5909-5919` (`_notify`), `push.py:364-368`, `agent.py:77-85,1912-1918` | `_notify` descarta `{sent,total,detalhes}`. Sem APNs ou sem token, `send_to_user` retorna antes de `_registrar_envio`. `_registrar_push_falho` só conta exceções, que nunca ocorrem. | Empírico: sem token, o retorno é `{'sent':0,'total':0,'detalhes':[]}`, `pushHistory=None` e `PUSH_FAIL_TODAY.falhas=0`. | `_notify` deve devolver e logar o resultado. Com `sent==0`, registrar warn no Diário, incrementar o contador e gravar o histórico antes dos retornos antecipados. O caminho de timing (`agent.py:1560`) já faz isso e serve de modelo. |
| A6 | `server/app/main.py:5616` (ciclo imediato), `5655` (`/api/cycle`), `5842` (run-now) | Esses três caminhos chamam `run_cycle_for` sem push. Um stop executado por eles, inclusive o ciclo do app aberto no iPhone, nunca notifica, e o laço agendado não repete porque a posição já foi vendida. | Empírico (TestClient): `/api/cycle` vendeu PETR4 por stop e o espião de `send_to_user` registrou `[]`. | Extrair `_push_eventos(conn, uid, events, notify)` de `agent.py:1886-1916` e chamar nos três caminhos. No `/api/cycle`, em primeiro plano, o caso é médio. No imediato e no run-now, alto. |
| A7 | `web/src/persistence.js:487` (`SERVER_KEYS`), `:2146` | `allocPct` não está em `SERVER_KEYS`. O slider de alocação do iPhone (App.jsx:10609) nunca chega ao servidor, que usa 5% (agent.py:953) para dimensionar a entrada automática. | Empírico: `putAgent({allocPct:15})` logado gera 0 requisições; o local fica em 15. | Adicionar `allocPct` a `SERVER_KEYS`, com um guardião: toda chave lida por `agent_params` precisa estar em `SERVER_KEYS`. |
| A8 | `server/app/main.py:5808` | `/api/agent/status` expõe `minhaProtecaoSemOperador`, mas nenhum arquivo de `web/src` o lê. Quem tem stop/alvo armado com o Operador do servidor desligado não vê aviso fora de Perfil → Logs. | Grep: o único resultado é o emissor. | Ler no AgenteScreen e no OperadorIACard e exibir um banner "Stop/alvo armados, Operador no servidor desligado". |

### Médios

| # | Onde | Problema | Correção |
|---|---|---|---|
| M1 | `web/src/persistence.js:830-986` (`putConfig`), `:819` (`getState`), `:1869-1885` (`_semearDoServidor`) | No iPhone, `appMode` só sobe ao servidor no `putConfig` que o altera. Nada reconcilia no boot nem no login. Com o servidor em `estudo` e o app em Operador, o ciclo só sinaliza. O AgenteScreen mitiga isso (lê `srv.meuModo`, quick 261014-upj), mas o card da Home e o assistente não. | Na hidratação logada, ler `config.appMode` e `agent` do servidor (expor `meuAppMode` no status) e reenviar o pendente local ou avisar. |
| M2 | `web/src/persistence.js:~963` (`write()`) antes de `api.putConfig` (~986) | Se a rede falha, o local fica "operador" e o servidor "estudo", sem retry. O erro aparece na UI, mas o local não é revertido. | Gravar o local só depois de o servidor confirmar, ou reverter no `catch`. |
| M3 | `web/src/App.jsx:6107-6118` (OperadorIACard), `:11526`, `operadorIA.js:6-12` | A Home e o contexto do assistente leem `doc.agent` local. O `getState` não adota `agent` do servidor. | Adotar `serverEnabled`, `mode` e `entradaAuto` do `/api/agent/status` no `getState` logado. |
| M4 | `server/app/agent.py:1872-1884` | `LAST_USER_RUN` é gravado antes do ciclo, e o intervalo padrão é 15 min. Um ciclo sem cotação ou com erro consome o intervalo. O stop reage com até ~15 min, mais o TTL de 5 a 15 min da cotação. | Gravar `LAST_USER_RUN` só se o ciclo avaliou preço, ou reduzir o intervalo do laço de proteção (stop/alvo) separado do de entrada. |
| M5 | `server/app/agent.py:1304-1315` | O teto diário (`maxOpsDia`=3) e o teto por operação (`maxValorOp`) bloqueiam a venda por stop/alvo, só com warn, sem push e repetido a cada ciclo. Entradas e liquidação de opções consomem o mesmo contador. **É decisão documentada** (docs/plano-operador-entrada-e-modos.md D2, 2026-08-07; travada em test_agent.py:107-125). Reproduzido: com `opsToday=3`, `executed=0` e "stop atingido ficou registrado, sem execução". | Decisão de produto: isentar a saída protetora dos tetos, ou ao menos notificar por push quando o teto vetar um stop. |
| M6 | `docs/adr/008-fonte-de-cotacoes-selecionavel.md:~191` | O ADR diz "o Yahoo assume o resto do dia via hard-stop", mas isso não vale para o agente (test_candle_provider.py:492 trava o contrário). O risco de cerca de 9× a cota foi aceito com uma premissa errada para o consumidor mais crítico. | Corrigir o adendo junto com A1. |
| M7 | `server/app/snapshot_diario.py:203-208, 289-291` | No ramo em que o lote inteiro vem sem cotação, o log sai com `semCotacao=0 erros=0` (o contador é de contas) e omite `erro`. Por isso uma falha total parece zero. | Incluir `erro=` no log e usar nível warn quando `gravadas==0`. |
| M8 | `server/tests/*` | Nenhum teste liga `run_cycle_for`/`scheduler_loop` ao getter real `get_quotes_exclusive` sob orçamento. O wiring do startup (main.py:5897) roda de forma incidental em `with TestClient(app)`, sem nenhuma asserção. | `test_scheduler_cotacao_real_orcamento_negado` (asserta um sinal observável), `test_scheduler_cotacao_real_vende_no_stop` e `test_startup_agente_wiring`. |
| M9 | `server/app/agent.py:1280-1411` | Não há try por posição. Uma posição com dado corrompido (por exemplo `qty` string) derruba o ciclo inteiro do usuário. Reproduzido pelo finder, mas não por um segundo verificador, e não há caminho de escrita real conhecido que gere esse dado. | try/except por posição, com warn. |

### Baixos

- `server/app/push.py:61-67`: tokens antigos se acumulam até 5 por conta, e cada reinstalação deixa mais um.
- `server/app/agent.py:1226-1261`: com `rules.alvo=False` e trailing ligado, o stop não sobe acima do alvo, que fica congelado. O aviso sai 1 vez por dia.
- Rebaixamento `set_config` → `mode=sinalizar` (`store.py:305-345`): é decisão documentada (quick 261014-upj) e já visível na UI. Não é defeito. Só deixa de ser visto quando o servidor nunca soube do Operador (ver M1).

## 4. Refutados ou descartados

- **"O assert de venda em `test_agent.py:407` depende do relógio real"**: refutado. A fixture autouse `_pregao_aberto` (linhas 15-19) fixa quarta 14:00 BRT. O `if` é redundante, mas inofensivo.
- **"O teto de operações viola o guardrail Stop/alvo nunca são vetados"**: o guardrail trata de parecer e geometria, não de teto operacional configurado. Ficou como M5, decisão de produto.
- **"Eventos de bloqueio nunca geram push" como bug**: é decisão explícita em `agent.py:1042`, e há caminhos próprios para timing e pendentes. Virou parte de A2 e A8, como lacuna de produto.
- **"Token brapi ausente" como causa**: refutado pelo DNS de produção. Há lookups de `brapi.dev` durante toda a manhã e o início da tarde.
- **Divergência de assinatura startup × `scheduler_loop`**: descartada. Os posicionais batem e o resto vai por kwarg com nome correto.
- **`in_market_hours` com fuso do container**: descartado. Usa `datetime.now(BRT)` explícito e ficou True de 13:00Z a 19:54Z nos dias 03 a 09/12.
- **ADR-017 suspendendo a entrada automática**: descartado. O Adendo 2 trocou a flag pelo gate `elegivel is True`. Se nenhum setup está elegível na janela, a entrada automática fica desligada por desenho, sem aviso. Não confirmado em produção.
- **Severidades rebaixadas pelos verificadores**: A5 (`_notify`) de crítico para alto. Testes de integração e de startup de crítico/alto para médio (M8). A1 foi rebaixada a alto pelos verificadores, porque dependia da soma de consumidores. Voltou a **crítico** com a prova DNS de produção.

## 5. Suíte canônica (executada nesta auditoria, sandbox, venv 3.14.6)

```
backend: 1 failed, 3969 passed, 5 skipped, 3 xfailed in 2976.38s
FAILED tests/test_gate_liquidez_rotas.py::test_abrir_collar_sem_mercado_400_incondicional_mesmo_com_flag  (502 != 400)
  → isolado: 1 passed in 29.63s; sandbox bloqueou query1/2.finance.yahoo.com → dependente de rede/ordem, não relacionado à cadeia auditada
web (rodada à parte, pois executar.sh aborta após falha do backend): ok=239 falhas=0
```

Testes alvo rodados pelos finders, todos verdes: execução/marcos/pendentes 116 passed; cotação/orçamento 94 passed; push 45 passed + 2 web ok; scheduler 19 passed; sync web 6/6 ok. **Verde aqui não prova funcionamento**: prova o contrato projetado, inclusive o `price=None` silencioso.

## 6. Cobertura declarada

Coberto:
- scheduler e gates;
- fonte de cotação e orçamento;
- avaliação e execução;
- sincronia entre cliente e servidor;
- push;
- testes;
- logs de produção (só leitura, sem segredos).

**Não coberto ou não confirmado:**
- estado real dos 15 usuários em produção (`serverEnabled`, `mode`, `appMode`, `pushTokens`), lido do kv;
- consumo real do orçamento brapi por consumidor e `headerRateLimit`. O DNS prova o esgotamento, mas não diz quem gastou a cota;
- valor de `APNS_SANDBOX`;
- kill-switch persistido.

Os itens acima exigem `/observabilidade` autenticado ou acesso ao DB, e não foram acessados. Ficaram de fora também: o código nativo iOS (`web/ios`, gitignored), o merge de identidades × `pushTokens`, e a elegibilidade atual do `signal_ledger`.

## 7. Próximos passos (priorizados)

1. **Medir antes de corrigir (5 min, painel admin):** abrir `/observabilidade` ou Perfil → Observabilidade e ler:
   - orçamento brapi (fatia spot e reserva, `headerRateLimit`);
   - `lacoVivo`, kill-switch, `LAST_RUN.usuarios`;
   - na sua conta: `meuServerEnabled`, `meuModo`, `push.meusAparelhos`, e se o Diário tem "SEM cotação".

   A1 já está provada em produção (a cota esgota às 15:15 BRT). Esta leitura mostra, na sua conta, se M1 (modo divergente) e A4 (sem token de push) também se aplicam, e quem consome a fatia spot.
2. **Corrigir a cadeia de cotação (A1, A2, A3, M7):** fatia ou prioridade do agente no orçamento, ou fallback rotulado por lote, mais log e push de "sem cotação". Isso destrava stop, alvo e pendentes para todos.
3. **Fechar push e visibilidade (A4, A5, A6, A7, A8):** registro automático do token, `_notify` com diagnóstico, push nos três caminhos de ciclo, `allocPct` em `SERVER_KEYS`, banner de proteção sem Operador. Depois, M1 a M3 (reconciliar o estado do iPhone com o servidor).
