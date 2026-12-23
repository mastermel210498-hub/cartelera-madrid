#!/usr/bin/env bash
# Run de las cadenas LOCALES (las que bloquean a GitHub Actions: Yelmo, Cinesa, Verdi, Berlanga…)
# desde una máquina con IP española, y push SOLO de docs/data. Las páginas estáticas (y AdSense)
# las sigue generando Actions en su siguiente run.
#
# Versión Linux de scripts/yelmo_local.ps1. Pensado para cron (ver scripts/instalar_locales.sh).
# La lista de cadenas sale de chains.SOLO_LOCAL: si se añade una, no hay que tocar este script.
# Log: ~/.local/state/cartelera/locales_AAAA-MM-DD.log
#
# Corre en una máquina Linux con IP española (temporal hasta tener una Raspberry Pi en casa).

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/cartelera"
mkdir -p "$LOG_DIR"
LOG="$LOG_DIR/locales_$(date +%F).log"
exec >>"$LOG" 2>&1
echo "===== $(date '+%F %T') ====="

cd "$REPO"
export TZ=Europe/Madrid PYTHONUNBUFFERED=1 PYTHONUTF8=1
# Si la máquina sale a internet por proxy, defínelo en scripts/locales.env (no se sube al repo):
#   export HTTPS_PROXY=http://proxy:8080 HTTP_PROXY=http://proxy:8080 NO_PROXY=localhost
[ -f scripts/locales.env ] && . scripts/locales.env
PY="$REPO/.venv/bin/python"

# Partir de lo último publicado (el clon es solo para esto)
git pull --rebase --autostash -X theirs
# Dependencias al día con pyproject.toml (si falla la red, sigue con lo instalado: --solo-datos no
# necesita las de la web)
"$REPO/.venv/bin/python" -m pip install -q -e . >/dev/null 2>&1 || echo "Aviso: no se pudieron actualizar las dependencias"

# Las solo-locales y, de respaldo, las que desde Actions fallan a ratos (chains.RESPALDO_LOCAL)
CADENAS="$("$PY" -c 'from cartelera.chains import SOLO_LOCAL, RESPALDO_LOCAL; print(",".join(sorted(SOLO_LOCAL | RESPALDO_LOCAL)))')"
echo "Cadenas locales: $CADENAS"
"$PY" -m cartelera -c "$CADENAS" -o docs/data --solo-datos --git-pull

git add docs/data
if git diff --cached --quiet; then
    echo "Sin cambios en los datos"
else
    git commit -m "datos: locales $(date '+%F %H:%M')"
    git pull --rebase --autostash -X theirs   # si Actions tocó los mismos JSON, gana este run
    git push
fi
echo "OK $(date '+%T')"
