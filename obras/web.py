"""Datos de la web privada (carpeta web/): exporta las obras vivas y las del último año a un JSON comprimido.

    python -m obras.web --db data/obras.db --carpeta web-datos

Escribe tres ficheros: vivas.json.gz (planificación, proyecto, licitación, a punto de empezar) y ejecucion.json.gz
(en ejecución; la web solo lo descarga si se pide esa fase) y resto.json.gz (solo {id: [fase, estado, fecha]} de las terminadas,
anuladas y demás que no van en los otros dos: sirve para que una obra guardada diga en qué ha quedado). Después scripts/web.sh los cifra con la clave de la web
(secreto WEB_CLAVE): en internet solo están cifrados y la página los descifra en el navegador al escribir la clave.
No van las terminadas ni las anuladas (eso sigue en el bot), ni las reformas pequeñas de Madrid. De lo que está en
ejecución, solo lo adjudicado o autorizado en el último año (y sin los contratos menores).
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from . import db, fases, temas
from .texto import norm

CATEGORIAS = ("obra", "menor", "proyecto", "autorizacion", "licencia", "noticia")
CAMPOS = ["id", "cat", "fase", "titulo", "municipio", "provincia", "comunidad", "lat", "lon", "importe",
          "importe_adj", "fecha", "fecha_adj", "plazo", "estado", "organo", "telefono", "email", "adjudicataria",
          "adjudicataria_nif", "adjudicataria_sede", "promotor", "enlace", "detalle", "visto", "fuente", "temas"]


def _clave(nombre: str) -> str:
    return " ".join(norm(nombre).replace("-", " ").replace("´", "'").split())


def coordenadas() -> dict[tuple[str, str], tuple[float, float]]:
    ruta = Path(__file__).resolve().parent / "datos" / "coordenadas.csv"
    salida = {}
    with open(ruta, encoding="utf-8") as fichero:
        for f in csv.DictReader(fichero):
            salida[(f["provincia"], _clave(f["municipio"]))] = (float(f["lat"]), float(f["lon"]))
    return salida


def exportar(con, hoy: date | None = None) -> dict[str, dict]:
    """{'vivas': {...}, 'ejecucion': {...}} con 'generado', 'campos' y 'obras' (listas en el orden de CAMPOS)."""
    hoy = hoy or date.today()
    hace_un_ano = (hoy - timedelta(days=365)).isoformat()
    coords = coordenadas()
    partes = {"vivas": [], "ejecucion": []}
    resto = {}
    marcas = ",".join("?" * len(CATEGORIAS))
    for o in con.execute(f"SELECT * FROM obras WHERE categoria IN ({marcas})", CATEGORIAS):
        fase = fases.de_fila(o, hoy)
        if fase not in ("planificacion", "proyecto", "licitacion", "inicio", "ejecucion"):
            resto[o["id"]] = [fase, o["estado"], o["fecha_adjudicacion"]]
            continue
        reciente = max(o["fecha_publicacion"] or "", o["fecha_adjudicacion"] or "") >= hace_un_ano
        if fase == "ejecucion" and (not reciente or o["categoria"] == "menor"):
            resto[o["id"]] = [fase, o["estado"], o["fecha_adjudicacion"]]
            continue
        lat = lon = None
        if o["municipio"] and o["provincia"]:
            c = coords.get((o["provincia"], _clave(o["municipio"])))
            if c:
                lat, lon = c
        titulo = o["titulo"] or ""
        if len(titulo) > 260:
            titulo = titulo[:257].rsplit(" ", 1)[0] + "…"
        partes["ejecucion" if fase == "ejecucion" else "vivas"].append([
            o["id"], o["categoria"], fase, titulo, o["municipio"], o["provincia"], o["comunidad"], lat, lon,
            o["importe"], o["importe_adjudicacion"], o["fecha_publicacion"], o["fecha_adjudicacion"],
            o["plazo_ofertas"], o["estado"], o["organo"], o["organo_telefono"], o["organo_email"], o["adjudicataria"],
            o["adjudicataria_nif"], o["adjudicataria_sede"],
            o["solicitante"] if o["categoria"] in ("autorizacion", "licencia") else None, o["enlace"], o["duracion"], (o["visto_primera_vez"] or "")[:20] or None,
            o["fuente"], temas.temas(o["titulo"], o["categoria"], o["cpv"]),
        ])
    generado = db.ahora()
    for filas in partes.values():
        filas.sort(key=lambda f: max(f[11] or "", f[12] or ""), reverse=True)
    # los sinónimos del bot ("nave" -> "nau", "naves"...) para que la web busque igual
    from .consultas import SINONIMOS
    sinonimos = {k: v for k, v in SINONIMOS.items() if v}
    # islas para el filtro de lugar: {"Lanzarote": ["Las Palmas", [municipios]]}
    from .texto import _NOMBRE_ISLA, municipios_isla
    islas = {}
    for clave in _NOMBRE_ISLA:
        isla, provincia, municipios = municipios_isla(clave)
        islas[isla] = [provincia, list(municipios)]
    salida = {k: {"generado": generado, "campos": CAMPOS, "obras": v, "sinonimos": sinonimos, "islas": islas,
                  "temas": temas.TEMAS} for k, v in partes.items()}
    salida["resto"] = {"generado": generado, "obras": resto}
    return salida


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Exporta los datos de la web")
    ap.add_argument("--db", default=str(db.RUTA_DB))
    ap.add_argument("--carpeta", default="web-datos")
    args = ap.parse_args(argv)
    carpeta = Path(args.carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    for nombre, datos in exportar(db.conectar(args.db)).items():
        crudo = json.dumps(datos, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ruta = carpeta / f"{nombre}.json.gz"
        with gzip.open(ruta, "wb", compresslevel=9) as f:
            f.write(crudo)
        print(f"{nombre}: {len(datos['obras'])} obras, {ruta.stat().st_size / 1e6:.1f} MB comprimido")
    return 0


if __name__ == "__main__":
    sys.exit(main())
