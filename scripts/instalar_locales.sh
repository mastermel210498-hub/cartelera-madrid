#!/usr/bin/env bash
# Instalación (una vez) del run local en Linux: entorno, Chromium, prueba y línea de cron.
# Uso, dentro del clon:   bash scripts/instalar_locales.sh
# No necesita sudo salvo que falten librerías del sistema para Chromium (ver el aviso del final).

set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"
[ -f scripts/locales.env ] && . scripts/locales.env

echo "1/4 Entorno virtual e instalación del paquete"
python3 -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -e ".[browser]"   # playwright va en el extra [browser]

echo "2/4 Chromium para Playwright (sin sudo)"
.venv/bin/python -m playwright install chromium

echo "3/4 Prueba sin publicar nada (Verdi, la más rápida)"
TZ=Europe/Madrid .venv/bin/python -m cartelera -c verdi -o "$(mktemp -d)" --solo-datos

echo "4/4 Comprobación de que puede hacer push"
git push --dry-run >/dev/null && echo "   push OK" || {
    echo "   AVISO: no puede hacer push. Configura una deploy key con escritura (deploy key SSH del repo, ver el doc del proyecto)."; }

LINEA="7 8,16 * * * bash $REPO/scripts/locales.sh"
echo
echo "Listo. Para programarlo todos los días a las 8:07 y a las 16:07, añade esta línea con 'crontab -e':"
echo "   $LINEA"
echo "(o, de una vez:  (crontab -l 2>/dev/null; echo \"$LINEA\") | crontab - )"
echo
echo "Si la prueba de Chromium falla por librerías del sistema (libnss3, libatk…), alguien con sudo"
echo "debe ejecutar una vez:  sudo $REPO/.venv/bin/python -m playwright install-deps chromium"
