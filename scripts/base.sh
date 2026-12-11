#!/usr/bin/env bash
# Guarda y recupera la base de obras en la release "datos" del repositorio.
#   scripts/base.sh bajar   -> deja la última copia en data/obras.db
#   scripts/base.sh subir   -> sube data/obras.db como copia nueva y borra las antiguas (se quedan 3)
# Necesita GH_TOKEN y GITHUB_REPOSITORY (los pone GitHub Actions).
set -euo pipefail

TAG=datos
COPIAS=3
API="repos/${GITHUB_REPOSITORY}/releases"

release_json() {
  # Imprime el JSON de la release, o "NO_EXISTE" si GitHub dice 404. Cualquier otro error: parar.
  local out
  if out=$(gh api "$API/tags/$TAG" 2>&1); then
    echo "$out"
  elif grep -q "HTTP 404" <<<"$out"; then
    echo "NO_EXISTE"
  else
    echo "ERROR consultando GitHub: $out" >&2
    exit 1
  fi
}

copias() {  # nombres de las copias, de la más nueva a la más antigua (si el JSON no se entiende, para)
  local nombres
  nombres=$(python -c 'import json,sys; [print(a["name"]) for a in json.load(sys.stdin)["assets"]]' <<<"$1")
  { grep -E '^obras-[0-9]{8}-[0-9]{6}\.db\.gz$' <<<"$nombres" || true; } | sort -r
}

bajar() {
  mkdir -p data
  local json ultima
  json=$(release_json)
  if [[ "$json" == "NO_EXISTE" ]]; then
    echo "No existe la release '$TAG': primera ejecución, se empieza con la base vacía."
    return 0
  fi
  ultima=$(copias "$json" | head -n1)
  if [[ -z "$ultima" ]]; then
    echo "ERROR: la release '$TAG' existe pero no tiene ninguna copia de la base. No se continúa" \
         "para no empezar de cero por error." >&2
    exit 1
  fi
  gh release download "$TAG" -p "$ultima" -O data/obras.db.gz --clobber
  gunzip -f data/obras.db.gz
  echo "Base recuperada: $ultima"
}

subir() {
  local json nombre
  json=$(release_json)
  if [[ "$json" == "NO_EXISTE" ]]; then
    gh release create "$TAG" --title "Datos" \
      --notes "Copias de la base de datos de obras. Se actualizan solas cada día; no borrar."
  fi
  nombre="obras-$(date -u +%Y%m%d-%H%M%S).db.gz"
  gzip -9 -c data/obras.db > "data/$nombre"
  gh release upload "$TAG" "data/$nombre"     # primero se sube la nueva...
  rm -f "data/$nombre"
  json=$(release_json)
  copias "$json" | tail -n +$((COPIAS + 1)) | while read -r vieja; do   # ...y luego se borran las viejas
    gh release delete-asset "$TAG" "$vieja" --yes
  done
  echo "Base guardada como $nombre"
}

"$@"
