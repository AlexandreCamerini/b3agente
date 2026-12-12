# Quick 261212-men: grade horária da B3 por data (inverno americano, contínuo até 17:55)

Pedido do Alex (2026-12-12): "Sim, faça a quick". Só backend. Branch `claude/grade-b3-inverno`, base 6643dc9e (main com o #77). Prazo: o pregão de segunda-feira, 14/12/2026.

## Fato (fonte oficial, PDF conferido)

**OC 055/2026-VNC** (B3, publicado em 29/10/2026, vigente desde 03/11/2026). Grade do mercado à vista:
- pré-abertura das 09:45 às 10:00;
- negociação contínua das 10:00 às **17:55**;
- call de fechamento das 17:55 às 18:00;
- **sem after-market diário**. O ofício só prevê after-market para ações no dia de vencimento de opções, das 19:25 às 19:40.

**OC 005/2026-PRE**, horário de verão americano (de 09/03 a 02/11/2026):
- contínuo até 16:55;
- call das 16:55 às 17:00;
- after-market das 17:30 às 18:00.

A grade troca junto com o horário de verão dos EUA. O DST americano começa no 2º domingo de março e termina no 1º domingo de novembro, e a B3 aplica a troca a partir do dia útil seguinte. Em 2026 isso dá 09/03 e 03/11; 02/11 é feriado de Finados.

Leitura de referência, **sem merge**: branch `claude/motor-fase1-nucleo`. Para ler sem trocar de branch: `git show claude/motor-fase1-nucleo:server/boris_engine/calendario.py` e `git show claude/motor-fase1-nucleo:.planning/phases/52-motor-de-decisao-nucleo-puro/52-RESEARCH-B3.md`.

## Bug

`server/app/pregao.py` tem constantes fixas: `FECHAMENTO=(16,55)`, `AFTER_INICIO=(17,30)`, `AFTER_FIM=(18,0)`. Os consumidores já mapeados:

| Onde | O que acontece |
|---|---|
| `pregao.in_market_hours` (:144), via `agent.py:506`; é a fonte única de agent, intraday e timing | Desde 03/11 o agente **não vigia stop nem alvo das 16:55 às 17:55**. |
| `main.py:1828-1831` (status do mercado, com abertura e fechamento exibidos) | Exibe 16:55. |
| `main.py:3368-3372` e `main.py:5735` | Textos que usam a abertura; conferir. |
| `snapshot_diario.py:46-48` (`INICIO_MIN=pregao.FECHAMENTO`, `FIM=(17,15)`, janela [17:05, 17:15)), agendado por `agent.py:2127` | Grava o "fechamento" do patrimônio **com o mercado aberto**. |
| `dia_na_bolsa.py:178-216` (`INICIO_MIN=(17,10)`, padrão 17:20) e `dia_na_bolsa.py:907` (`atrasado` a partir de (17,30)) | Card e push "Seu dia na bolsa" saem antes do fechamento. O corte do push às 20h (`PUSH_ATE_HORA=20`) **não muda**. |
| `brapi_budget.py:14,99,122,262-270` (`_ORCAMENTO_FIM` 17:15, janela contínua de 6h55, ramo `AFTER_FIM`) | Janela do orçamento errada no inverno. |
| `agent.py:715-732`, `:804`, `:824` | Corte do vencimento no próprio dia = `pregao.AFTER_FIM` (18:00). Decisão do Alex em `DECISIONS.md` (2026-12-12). **Mantém 18:00 nos dois regimes.** No inverno, 18:00 coincide com o fim do call; muda só o comentário e o nome, o valor não. |
| `frescor.py:111` | Usa `ABERTURA`; não muda. |
| `web/src/persistence.js:43-45` (`FECHAMENTO_PREGAO="18:00"`, vencimento) e o comentário em `:2322` | O valor está certo. Mexer em `web/src` só se for indispensável; nesse caso, `bash scripts/bump.sh`. |

## Escopo

1. **`pregao.py`: grade por data.**
   - Uma função `grade(d)` que devolve abertura, fechamento do contínuo, fim do call e after-market (`(ini, fim)` ou `None`).
   - A grade vem da regra do DST americano, com efeito a partir do dia útil seguinte, **ou** de uma tabela datada. Escolher a mais conservadora e registrar a escolha em `DECISIONS.md`.
   - As constantes `ABERTURA`, `FECHAMENTO` e `AFTER_*` continuam exportadas por compatibilidade, documentadas como grade de verão (legado). **Todos os consumidores passam a ler a grade do dia.**
   - `in_market_hours(now)` usa a grade do dia.
   - After-market só existe no verão. `B3_AFTER_MARKET` continua sendo o interruptor.
2. **Janelas de pós-fechamento.** Cada uma mantém o mesmo deslocamento em relação ao fim do call que tem hoje no verão (premissa declarada; o Alex pode trocar). No inverno:

   | Janela | Regra | Inverno |
   |---|---|---|
   | snapshot | [fim_call + 5 min, fim_call + 15 min) | [18:05, 18:15) |
   | "Seu dia na bolsa", horário padrão | fim_call + 20 min | 18:20 |
   | `INICIO_MIN` do "Seu dia na bolsa" | fim_call + 10 min | 18:10 |
   | `atrasado` | fim_call + 30 min | 18:30 |
   | `_ORCAMENTO_FIM` | fim_call + 15 min | 18:15 |

   - O corte das 20h do push não muda.
   - Os overrides por env dessas janelas continuam funcionando, com o assert de faixa relativo à grade do dia.
3. **`main.py`.** O status do mercado devolve o fechamento do dia (hoje, 17:55).
4. **Build.** Bump manual de `SERVER_BUILD_ID` para `F10-20261212-01`, só no backend. Se mexer em `web/src`, usar `bash scripts/bump.sh F10-20261212-01`.

## Testes (TDD)

Guardiões **nunca** se apagam: atualizar com nota datada de 2026-12-12.

Casos mínimos de `in_market_hours`:

| Data e hora (BRT) | Esperado |
|---|---|
| dia útil de dezembro/2026, 17:30 | `True` |
| idem, 17:54 | `True` |
| idem, 17:55 | `False` |
| julho/2026, 16:54 | `True` |
| julho/2026, 17:00 | `False` |
| 03/11/2026 (terça), 17:30 | `True` (já é inverno) |
| 09/03/2026, 17:30 | `False` (já é verão) |

Outros casos obrigatórios:
- 02/11/2026 é feriado.
- O snapshot de dezembro não grava às 17:05; grava em [18:05, 18:15).
- O vencimento no próprio dia segue com corte às 18:00.

Guardiões que tocam a grade:
- `server/tests/test_pregao_calendario.py`
- `test_execucao_fora_pregao.py`
- `test_agent_options.py`
- `test_opcoes_lastreadas_vencimento.py`
- `test_fuso_dias_ate_vencimento.py`
- `test_vencimento_pos_fechamento.py`
- `test_brapi_budget.py`
- `test_fase5_rejeicao_rotas.py`
- os testes de `snapshot_diario` e `dia_na_bolsa` (`test_dia_na_bolsa_job.py`)
- `web/tests/test_execucao_fora_pregao.mjs`
- `web/tests/test_notif_pregao.mjs`

Teste com relógio fixo que assume fechamento às 16:55 num dia de inverno precisa ser revisto: mudar a data para o verão **ou** o horário, sempre com nota.

## Restrições

- Sem push, merge ou deploy.
- Segredos nunca em comando.
- `App.jsx` nunca lido inteiro.
- Sem os mutadores `gsd-sdk state.*`; `STATE.md` só à mão, pelo orquestrador.
- O venv é o compartilhado: `/Users/acamerini/dev/borisv2/server/.venv/bin/python`. O worktree não tem `.venv`.
- A suíte canônica roda fora do sandbox, pelo orquestrador, no fim.
