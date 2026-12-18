# Cobertura de testes do backend (achado C-29)

Medição numérica de cobertura de linhas de `server/app` pela suíte pytest.

## Como rodar

```bash
bash scripts/cobertura.sh            # suíte pytest inteira
bash scripts/cobertura.sh --rapido   # só test_frescor*, test_motor_*, test_marcos*
PYTHON=/caminho/python bash scripts/cobertura.sh --rapido
```

Requer `coverage` no venv (`pip install -r server/requirements.txt`; é dep de dev,
não entra em `requirements-prod.txt`). Saída: tabela por módulo + TOTAL em
`server/.cobertura/relatorio.txt` e o % total no terminal. Artefatos
(`server/.cobertura/`, `server/.coverage`) são ignorados pelo git.

## O que NÃO é medido

- Frontend (`web/`, `web-admin/`) e suítes `web/tests/*.mjs`.
- Cobertura de ramos (só linhas) e qualidade das asserções: % alto não prova teste bom.
- Código fora de `server/app` (scripts, backtests).
- Com `--rapido` o número é parcial por construção; não compare com a rodada completa.

## Política

Não há limiar de reprovação (decisão do Alex). O exit code é o do pytest.
A suíte canônica de validação continua sendo `bash scripts/executar.sh --testes`.
