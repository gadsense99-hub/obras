#!/usr/bin/env bash
# Filtros y estado del bot (data/bot.db). El repositorio es público, así que se guarda CIFRADO
# (data/bot.db.enc) con el token del bot como contraseña: nadie más puede leer el número de chat ni los filtros.
#   scripts/botdb.sh abrir    -> descifra data/bot.db.enc en data/bot.db (si existe)
#   scripts/botdb.sh cerrar   -> si data/bot.db ha cambiado, lo vuelve a cifrar en data/bot.db.enc
# Necesita la variable TELEGRAM_TOKEN.
set -euo pipefail

ENC=data/bot.db.enc
DB=data/bot.db
HUELLA=data/.bot.db.huella

cifrado() { openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -pass env:TELEGRAM_TOKEN "$@"; }

abrir() {
  mkdir -p data
  : "${TELEGRAM_TOKEN:?Falta el secreto TELEGRAM_TOKEN}"
  if [[ -f "$ENC" ]]; then
    if ! cifrado -d -in "$ENC" -out "$DB" 2>/dev/null; then
      # Pasa si se ha cambiado el token del bot: se empieza de cero (los filtros vuelven a los de por defecto)
      echo "AVISO: no se pudo descifrar $ENC (¿se ha cambiado el token del bot?). Se empieza con filtros nuevos."
      rm -f "$DB"
    fi
  fi
  # Huella de lo que hay guardado; si no hay copia cifrada, cualquier bot.db cuenta como cambio
  if [[ -f "$ENC" && -f "$DB" ]]; then sha256sum "$DB" | cut -d' ' -f1 > "$HUELLA"; else echo "nada" > "$HUELLA"; fi
}

cerrar() {
  : "${TELEGRAM_TOKEN:?Falta el secreto TELEGRAM_TOKEN}"
  [[ -f "$DB" ]] || exit 0
  if [[ -f "$HUELLA" && "$(sha256sum "$DB" | cut -d' ' -f1)" == "$(cat "$HUELLA")" ]]; then
    echo "Los filtros del bot no han cambiado."
    exit 0
  fi
  cifrado -salt -in "$DB" -out "$ENC"
  echo "Filtros del bot guardados (cifrados)."
}

"$@"
