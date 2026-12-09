---
id: 261209-cot
type: quick
status: complete
data: 2026-12-09
achados: [A1, A2, A3, M4, M6, M7, M9]
commits: [e4206c06, 9cf93177, 3c264678, 732cb3b5, 46f0b6d2, 4bc7e7f0]
---

# Resumo — cotação do agente até o fechamento

## O que mudou
- A1a — `brapi_budget`: fatia `agente` = 80/700 do teto diário (81/dia), tirada da reserva (123 → 42). Teto mensal de 15k intocado.
- A1b/c — `candle_provider.get_quotes_exclusive`: brapi por ticker (fatia `agente`); o que falhar vai num lote único ao Yahoo, rotulado `source: "yahoo"`, `fallback: true`, `motivoBrapi`. Se o Yahoo também falhar, o marcador traz motivo real (sem_token / orcamento / http / yahoo_falhou). Pode-se desligar com `B3_AGENT_FALLBACK_YAHOO=0`.
- A2 — `agent._run_cycle_inner`: posição sem cotação aparece no Diário com o motivo e gera warn `[agent]`. Push "Sem cotação — stop/alvo não avaliados" no máximo 1x por usuário por dia (o 1º aviso do dia lista os tickers; um ticker que perde a cotação mais tarde no mesmo dia não gera 2º push); respeita a pref `protecao`; usa `push.send_to_user` sem mudar a assinatura.
- A3 — `scheduler_loop`: uma linha `tick:` por passada (usuarios/posicoes/fontes/semCotacao/executadas/erros), em warn quando há buraco.
- M4 — `LAST_USER_RUN` restaurado quando a passada não teve cotação (ou deu exceção).
- M9 — try/except por posição: posição corrompida não bloqueia stop de outra.
- M7 — `snapshot_diario`: lote sem cotação loga `erro=` e `motivo`, em warn.
- M6 — ADR-008: adendo de 09/12 (o agente cai para o Yahoo rotulado e tem fatia própria).
- Evento de venda agora carrega `fonte`/`fallback`.

## Verificação
`bash scripts/executar.sh --testes` (sandbox):
- backend: 3988 passed, 5 skipped, 3 xfailed em 1:59:42 (o conhecido `test_abrir_collar_sem_mercado...` passou nesta rodada);
- `EXIT=1` do script. Web: no script, todos os `.mjs` marcaram [X] porque o `mktemp -d` falhou no sandbox (`Operation not permitted`), não por teste. O mesmo loop, rodado com diretório temporário gravável, deu 239/239 OK.

## Limitações
- 81 req/dia de fatia própria não cobrem um pregão inteiro sozinhas; a garantia real é o backup Yahoo.
- Um ciclo pode misturar fontes entre tickers (cada ticker tem uma fonte só).
- A frase do push mora em `agent.py`, não em `skill_ref`.
- O push de sem-cotação existe só no `scheduler_loop`; `/api/cycle`, run-now e ciclo imediato são da sessão fix-push-sync.
- A suíte roda com o backup desligado por padrão (`server/tests/conftest.py`); só `test_candle_provider` religa.
- Conflito conhecido com o branch fix-push-sync em `agent.py` (`scheduler_loop`, envio de push de executadas) — resolver na integração.
- Fora de escopo: M5 (teto de vendas protetivas), A4–A8.
- O dedupe do push é gravado antes do envio: se o APNs falhar, não há nova tentativa no mesmo dia (o Diário e o warn continuam).
- O `test_abrir_collar_sem_mercado...` (falha conhecida) passou nesta rodada; não foi corrigido aqui.
