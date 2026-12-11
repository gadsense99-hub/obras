"""Obras privadas de la ciudad de Madrid (datos abiertos del Ayuntamiento).

- Licencias urbanísticas otorgadas  -> categoría 'licencia' (obra privada de cierta entidad)
- Declaraciones responsables         -> categoría 'reforma'  (obra privada pequeña: reformas, locales...)

Por privacidad solo se guardan las de empresas, comunidades de propietarios y organismos;
las de particulares (persona física) se descartan.
"""
from __future__ import annotations

import csv
import os
import re
import urllib.parse

from . import placsp

URL_LICENCIAS = ("https://datos.madrid.es/dataset/640505-0-licencias-urbanisticas-otorgadas/resource/"
                 "640505-1-licencias-urbanisticas-otorgadas/download/licencias.csv")
URL_DECLARACIONES = ("https://datos.madrid.es/dataset/133556-0-declaraciones-responsables/resource/"
                     "133556-0-declaraciones-responsables/download/dr.csv")
FICHA_LICENCIAS = "https://datos.madrid.es/dataset/640505-0-licencias-urbanisticas-otorgadas"
FICHA_DECLARACIONES = "https://datos.madrid.es/dataset/133556-0-declaraciones-responsables"

SOLICITANTES_OK = {"Persona Jurídica": "empresa", "Comunidad de Propietarios": "comunidad de propietarios",
                   "Organismo": "organismo público"}
DESDE = "2025-01-01"  # no cargamos expedientes más antiguos

_MESES = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                      "septiembre", "octubre", "noviembre", "diciembre"], start=1)}
_VIAS = {"CL": "Calle", "AV": "Avenida", "PS": "Paseo", "PZ": "Plaza", "CR": "Carretera", "GV": "Gran Vía",
         "RONDA": "Ronda", "CTRA": "Carretera", "TR": "Travesía", "CJ": "Callejón", "CM": "Camino",
         "GL": "Glorieta", "PJ": "Pasaje", "PQ": "Parque", "BULEVAR": "Bulevar", "CUSTA": "Cuesta"}


def fecha_es(texto: str | None) -> str | None:
    """'lunes, 2 de enero de 2023' -> '2023-01-02'."""
    if not texto:
        return None
    m = re.search(r"(\d{1,2}) de ([a-záéíóú]+) de (\d{4})", texto.lower())
    if not m or m.group(2) not in _MESES:
        return None
    return f"{m.group(3)}-{_MESES[m.group(2)]:02d}-{int(m.group(1)):02d}"


def direccion(r: dict) -> str:
    via = _VIAS.get((r.get("VIA") or "").strip().upper(), (r.get("VIA") or "").strip().title())
    calle = (r.get("DIRECCION") or "").strip().title()
    num = (r.get("Nº") or "").strip()
    return " ".join(x for x in [via, calle, num] if x)


def _organo(r: dict) -> str:
    o = (r.get("ORGANO_COMPETENTE") or "").strip()
    if not o:
        return "Ayuntamiento de Madrid"
    if o.isupper() and o not in ("AGENCIA DE ACTIVIDADES",) and not o.startswith("DIRECCION"):
        return f"Ayuntamiento de Madrid · Junta de Distrito de {o.title()}"
    return f"Ayuntamiento de Madrid · {o.capitalize()}"


def leer_csv(ruta: str, tipo: str) -> list[dict]:
    """tipo: 'licencia' o 'reforma'. Devuelve obras listas para db.guardar_obra()."""
    obras = []
    with open(ruta, encoding="utf-8-sig", newline="") as f:
        lector = csv.DictReader(f, delimiter=";")
        necesarias = {"PERSONA_INTERESADA", "Nº_EXPEDIENTE", "FECHA_ALTA", "TIPO", "DIRECCION"}
        faltan = necesarias - set(lector.fieldnames or [])
        if faltan:  # el Ayuntamiento ha cambiado el formato: que se vea el error, no leer cero en silencio
            raise RuntimeError(f"el fichero de Madrid ({tipo}) ha cambiado de formato; faltan columnas: {sorted(faltan)}")
        for r in lector:
            quien = (r.get("PERSONA_INTERESADA") or "").strip()
            if quien not in SOLICITANTES_OK:
                continue  # particulares o sin dato: no se guardan
            exp = (r.get("Nº_EXPEDIENTE") or "").strip()
            if not exp:
                continue
            alta = fecha_es(r.get("FECHA_ALTA"))
            resol = fecha_es(r.get("FECHA_FIRMA_RESOLUCION")) if tipo == "licencia" else None
            ref = resol or alta
            if not ref or ref < DESDE:
                continue
            dire = direccion(r)
            clase = (r.get("TIPO") or "").strip()
            titulo = f"{clase} en {dire}" if dire else clase
            mapa = "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote(f"{dire}, Madrid")
            obras.append({
                "id": f"madrid-{tipo}:{exp}:{clase}",
                "fuente": "madrid",
                "expediente": exp,
                "categoria": tipo,
                "estado": "CONCEDIDA" if tipo == "licencia" else "PRESENTADA",
                "titulo": titulo,
                "organo": _organo(r),
                "comunidad": "Madrid",
                "provincia": "Madrid",
                "nuts": "ES300",
                "municipio": "Madrid",
                "direccion": dire or None,
                "solicitante": SOLICITANTES_OK[quien],
                "fecha_publicacion": alta,
                "fecha_adjudicacion": resol,  # fecha en que se concedió la licencia
                "enlace": mapa if dire else (FICHA_LICENCIAS if tipo == "licencia" else FICHA_DECLARACIONES),
                "actualizado": f"{ref}T00:00:00Z",
            })
    return obras


def descargar_todo(tmp: str) -> list[dict]:
    obras = []
    for url, tipo in ((URL_LICENCIAS, "licencia"), (URL_DECLARACIONES, "reforma")):
        ruta = os.path.join(tmp, f"madrid_{tipo}.csv")
        placsp.descargar(url, ruta)
        obras += leer_csv(ruta, tipo)
    return obras
