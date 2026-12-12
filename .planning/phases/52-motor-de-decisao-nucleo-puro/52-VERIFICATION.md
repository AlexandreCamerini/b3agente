---
phase: 52-motor-de-decisao-nucleo-puro
verified: 2026-12-12T00:00:00Z
status: human_needed
score: 5/6 critérios verificados (1 pendente: suíte canônica fora do sandbox)
overrides_applied: 0
human_verification:
  - test: "Rodar `bash scripts/executar.sh --testes` fora do sandbox (com rede)"
    expected: "Suítes pytest do backend + web/tests/*.mjs verdes"
    why_human: "No sandbox da verificação os testes que chamam query1/query2.finance.yahoo.com foram negados por rede; a execução não concluiu. Regra 4 do CLAUDE.md: a suíte canônica é do orquestrador."
---

# Fase 52: Motor de Decisão — núcleo puro — Verificação

**Objetivo:** pacote `server/boris_engine/` puro e determinístico, R1–R9, calendário, T1–T8, sem tocar `server/app/` nem `web/`.
**Re-verificação:** não (inicial). HEAD verificado: ec675509.

## Critério → evidência

| # | Critério (CONTEXT / ROADMAP SC) | Status | Evidência (saída real) |
|---|---|---|---|
| 1 | `pytest tests/engine -q` verde na venv compartilhada e na lateral | VERIFICADO | Compartilhada: `410 passed, 2 skipped in 0.59s` (oráculos pulados). Lateral: `418 passed, 98 warnings in 3.93s` (Pandas4Warning em `oraculo_t7.py:78`, inofensivo). |
| 2 | Cobertura de linhas ≥ 90% | VERIFICADO | `TOTAL 641 stmts, 3 miss, 99%` (calendario 100, decidir 100, tipos 100, regras 99, opcoes 98, watchdog 96, idempotencia 100, `__init__` 100). |
| 3 | Guardião AST de pureza verde; sem `import app`/`from app` | VERIFICADO | `grep -rn "import app" server/boris_engine` → vazio; `grep -rn "from app" server/boris_engine` → vazio. `test_engine_pureza.py` (171 linhas) dentro das suítes verdes. Sem `server/pyproject.toml` (`No such file`). Sem TBD/FIXME/XXX em `boris_engine` e `tests/engine`. |
| 4 | T1 RENT3 (enfileira com 27,16 de 10/12; executa a 27,89, nunca 27,16); T2 stop 9,85 vs mercado 9,75 → 422; execuções dentro da faixa mín–máx do candle 5m | VERIFICADO | `test_engine_casos_t1_t2_t6.py`: abertura real `(27.89, 28.16, 27.78, 27.94)`; `checar_faixa` rejeita 27,16 e 27,89 fora do candle 14:00 (negativos explícitos); `assert e.preco_execucao == 27.89`, `!= 27.16`; `test_t2_salvar_stop_venda_9_85_com_mercado_9_75_da_422`. Todos passam na suíte (critério 1). |
| 5 | ADR-028 com matriz situação × LEAN × Nautilus × B3 × regra, cada célula citada ou `[a confirmar]` | VERIFICADO | `docs/adr/028-semantica-de-ordens.md` (244 linhas) tem a matriz (linhas 80–98): citações no formato `caminho::função@SHA:linhas` (LEAN `@ae2f7e1`, Nautilus `@bd3661b`), B3 por OC/Manual, lacunas marcadas `[a confirmar]` (ex.: leilão de volatilidade, estilo de exercício, grade 2027). Não reabri o clone LEAN/Nautilus para reconferir cada linha citada. |
| 6 | Nenhuma linha alterada em `server/app/` nem `web/`; suíte canônica verde | PARCIAL | Fronteira: `git diff --stat 49311e02 -- server/app web` → saída vazia. `git diff --name-only 49311e02 HEAD` fora de `boris_engine/`, `tests/engine/`, `docs/adr/028`, `requirements-dev.txt`, `.planning/` → vazio. `requirements.txt` e `requirements-prod.txt` sem diff. Suíte canônica: `scripts/executar.sh --testes` rodou no sandbox, mas houve negação de rede para `query1/query2.finance.yahoo.com:443` e a execução não concluiu (parou em ~42%, sem resultado final). Os 52-0x-SUMMARY também não a rodaram. NÃO VERIFICADO. |

**Pontuação:** 5/6 verificados; 1 pendente de execução humana/orquestrador.

## Arquivos da fase (31 em `49311e02..HEAD`, +4363)

`server/boris_engine/{__init__,calendario,decidir,idempotencia,opcoes,regras,tipos,watchdog}.py`, `server/tests/engine/*`, `docs/adr/028-semantica-de-ordens.md`, `server/requirements-dev.txt`, 5 SUMMARYs.

## Anti-padrões

Nenhum bloqueador. Sem marcadores de dívida. Aviso menor: `Pandas4Warning` (`Timestamp.utcnow`) no oráculo T7 da venv lateral; só aparece com dependência de dev.

## Observações

- Working tree tem `.planning/ROADMAP.md` modificado e PLANs/RESEARCH não rastreados, mais `server/.coverage` (artefato da cobertura, não commitar).
- Itens do ADR marcados "proposto/aguarda Fase 3" (ATRIBUICAO vs ADR-023) são decisão consciente de D-08, não lacuna.

## Veredito

`human_needed`: todos os critérios verificáveis no sandbox passam; falta apenas a suíte canônica completa (`bash scripts/executar.sh --testes`), que precisa de rede e é do orquestrador.

_Verificador: Claude (gsd-verifier)_

## Adendo 2026-12-12 — critério 6 fechado pelo orquestrador

Suíte canônica `bash scripts/executar.sh --testes` rodada fora do sandbox (terminal do usuário, com rede) no commit efcca775:
backend `4767 passed, 7 skipped, 3 xfailed, 1219 warnings in 130.42s`; web 244 `[OK]`, nenhuma linha `FALHOU`.
Critério 6 passa a VERIFICADO; score 6/6. O status `human_needed` original fica preservado acima (histórico não se reescreve).
