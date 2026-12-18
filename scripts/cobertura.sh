#!/usr/bin/env bash
# cobertura.sh — medição NUMÉRICA de cobertura de testes do backend (achado C-29, REPORT-01).
#
#   bash scripts/cobertura.sh            # suíte pytest inteira sobre server/app
#   bash scripts/cobertura.sh --rapido   # subconjunto: test_frescor*, test_motor_*, test_marcos*
#   PYTHON=/caminho/python bash scripts/cobertura.sh --rapido
#
# Saída: relatório texto por módulo + total em server/.cobertura/relatorio.txt
# (dados brutos em server/.coverage; ambos no .gitignore). Imprime o % total.
# NÃO define limiar de reprovação (decisão do Alex): o exit code é o do pytest.
# A suíte canônica de validação continua sendo `bash scripts/executar.sh --testes`.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.."
RAIZ="$(pwd)"
SERVER="$RAIZ/server"

RAPIDO=0
for a in "$@"; do
  case "$a" in
    --rapido) RAPIDO=1 ;;
    -h|--help) sed -n '2,10p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "argumento desconhecido: $a (use --rapido)" >&2; exit 2 ;;
  esac
done

# Interpretador: env PYTHON > venv local > venv do clone principal (worktree) > python3.
if [ -z "${PYTHON:-}" ]; then
  PYTHON=""
  CANDIDATOS=("$SERVER/.venv/bin/python")
  COMMON="$(git -C "$RAIZ" rev-parse --git-common-dir 2>/dev/null || true)"
  if [ -n "$COMMON" ]; then
    case "$COMMON" in /*) ;; *) COMMON="$RAIZ/$COMMON" ;; esac
    PRINCIPAL="$(cd "$(dirname "$COMMON")" 2>/dev/null && pwd || true)"
    [ -n "$PRINCIPAL" ] && CANDIDATOS+=("$PRINCIPAL/server/.venv/bin/python")
  fi
  for c in "${CANDIDATOS[@]}"; do [ -x "$c" ] && { PYTHON="$c"; break; }; done
  [ -n "$PYTHON" ] || PYTHON="python3"
fi

if ! "$PYTHON" -c "import coverage, pytest" >/dev/null 2>&1; then
  echo "coverage/pytest não importa em: $PYTHON" >&2
  echo "Instale as dependências de dev: $PYTHON -m pip install -r server/requirements.txt" >&2
  exit 3
fi

SAIDA="$SERVER/.cobertura"
mkdir -p "$SAIDA"
export COVERAGE_FILE="$SERVER/.coverage"
rm -f "$COVERAGE_FILE"

ALVOS=(tests)
if [ "$RAPIDO" -eq 1 ]; then
  ALVOS=()
  for f in "$SERVER"/tests/test_frescor*.py "$SERVER"/tests/test_motor_*.py "$SERVER"/tests/test_marcos*.py; do
    [ -e "$f" ] && ALVOS+=("tests/$(basename "$f")")
  done
  [ "${#ALVOS[@]}" -gt 0 ] || { echo "nenhum teste do subconjunto --rapido encontrado" >&2; exit 4; }
  echo "modo --rapido: ${#ALVOS[@]} arquivos de teste"
else
  echo "modo completo: suíte pytest inteira"
fi

cd "$SERVER"
RC=0
"$PYTHON" -m coverage run --source=app -m pytest -q "${ALVOS[@]}" || RC=$?

"$PYTHON" -m coverage report --skip-empty > "$SAIDA/relatorio.txt" || true
cat "$SAIDA/relatorio.txt"
TOTAL="$(awk '$1=="TOTAL"{print $NF}' "$SAIDA/relatorio.txt")"
echo
echo "Cobertura total (linhas, server/app): ${TOTAL:-n/d}"
echo "Relatório: $SAIDA/relatorio.txt"
[ "$RC" -eq 0 ] || echo "AVISO: pytest saiu com código $RC (medição parcial/inválida se houve falhas)" >&2
exit "$RC"
