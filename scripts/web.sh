#!/usr/bin/env bash
# Prepara la carpeta que se publica en GitHub Pages: la página (web/) y los datos CIFRADOS con la clave de la web.
#   WEB_CLAVE=... scripts/web.sh [base.db] [carpeta]
# En internet solo están los datos cifrados: la página los descifra en el navegador al escribir la clave.
set -euo pipefail
: "${WEB_CLAVE:?Falta la clave de la web (secreto WEB_CLAVE)}"
db="${1:-data/obras.db}"
salida="${2:-_site}"
rm -rf "$salida"
mkdir -p "$salida/datos"
cp -r web/. "$salida/"
tmp="$(mktemp -d)"
python -m obras.web --db "$db" --carpeta "$tmp"
for parte in vivas ejecucion resto; do
  # mismo formato que lee web/app.js: AES-256-CBC, clave derivada con PBKDF2-SHA256 (200.000 vueltas)
  openssl enc -aes-256-cbc -pbkdf2 -md sha256 -iter 200000 -salt -pass env:WEB_CLAVE \
    -in "$tmp/$parte.json.gz" -out "$salida/datos/$parte.bin"
done
rm -rf "$tmp"
touch "$salida/.nojekyll"
echo "Web preparada en $salida"
