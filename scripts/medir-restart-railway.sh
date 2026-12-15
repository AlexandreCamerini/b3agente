#!/usr/bin/env bash
# Mede a latência troca-de-env -> processo novo no ar (UAT 4, Fase 53).
# Uso: scripts/medir-restart-railway.sh <URL_BASE> <modo_esperado> [horario_da_troca_ISO] [timeout_s]
#   Rode ANTES de trocar B3_MOTOR_EXECUTOR no Railway: o script lê o processoIniciadoEm
#   atual como base, e espera ele mudar E motorModo == modo esperado.
#   horario_da_troca_ISO (opcional, ex. 2026-12-15T09:58:30Z): senão vale o instante em
#   que você aperta Enter (o script pausa até lá).
set -euo pipefail
URL="${1:?uso: $0 <URL_BASE> <modo_esperado> [troca_ISO] [timeout_s]}"
ESPERADO="${2:?informe o modo esperado (off|sombra|on)}"
TROCA_ISO="${3:-}"
TIMEOUT="${4:-600}"
URL="${URL%/}"
case "$ESPERADO" in off|sombra|on) ;; *) echo "modo inválido: $ESPERADO" >&2; exit 2;; esac

lerjson() { # $1=json $2=campo
  python3 -c 'import json,sys
try: v=json.loads(sys.argv[1]).get(sys.argv[2])
except Exception: v=None
print("" if v is None else v)' "$1" "$2"
}
epoch() { python3 -c 'import sys,datetime as d
print(d.datetime.fromisoformat(sys.argv[1].replace("Z","+00:00")).timestamp())' "$1"; }

H=$(curl -fsS --max-time 10 "$URL/api/health") || { echo "health inacessível em $URL" >&2; exit 2; }
BASE=$(lerjson "$H" processoIniciadoEm)
[ -n "$BASE" ] || { echo "health sem processoIniciadoEm: o build novo ainda não está no ar" >&2; exit 2; }
echo "base: processoIniciadoEm=$BASE motorModo=$(lerjson "$H" motorModo)"

if [ -n "$TROCA_ISO" ]; then
  T0=$(epoch "$TROCA_ISO")
else
  read -r -p "Troque a env no Railway e tecle Enter NO INSTANTE da troca... " _
  T0=$(python3 -c 'import time;print(time.time())')
fi

while :; do
  AGORA=$(python3 -c 'import time;print(time.time())')
  DECOR=$(python3 -c 'import sys;print(float(sys.argv[1])-float(sys.argv[2]))' "$AGORA" "$T0")
  if python3 -c 'import sys;sys.exit(0 if float(sys.argv[1])>float(sys.argv[2]) else 1)' "$DECOR" "$TIMEOUT"; then
    echo "TIMEOUT após ${TIMEOUT}s sem processo novo com motorModo=$ESPERADO" >&2; exit 1
  fi
  H=$(curl -fsS --max-time 5 "$URL/api/health" 2>/dev/null || true)
  P=$(lerjson "$H" processoIniciadoEm); M=$(lerjson "$H" motorModo)
  if [ -n "$P" ] && [ "$P" != "$BASE" ] && [ "$M" = "$ESPERADO" ]; then
    LAT=$(python3 -c 'import sys;print(round(float(sys.argv[1])-float(sys.argv[2])))' "$AGORA" "$T0")
    echo "| $ESPERADO | $(date -u +%F) | sim (processoIniciadoEm mudou: $BASE -> $P) | ${LAT} s | |"
    exit 0
  fi
  sleep 2
done
