"""Situar en el mapa proyectos que solo traen su forma (coordenadas), sin el municipio.

Las coordenadas vienen en ETRS89 / UTM huso 30N (EPSG:25830), la proyección oficial en la Península.
El municipio se pregunta al Instituto Geográfico Nacional (servicio público de unidades administrativas):
devuelve el término municipal que contiene cada punto. Se preguntan varios puntos del terreno (centro y
extremos): si salen varios municipios se ponen todos (muchos proyectos ocupan varios términos).
"""
from __future__ import annotations

import math
import re
import time
import urllib.request

IGN = ("https://www.ign.es/wms-inspire/unidades-administrativas?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetFeatureInfo"
       "&LAYERS=AU.AdministrativeUnit&QUERY_LAYERS=AU.AdministrativeUnit&CRS=EPSG:4326&STYLES="
       "&BBOX={s:.6f},{o:.6f},{n:.6f},{e:.6f}&WIDTH=3&HEIGHT=3&I=1&J=1&INFO_FORMAT=text/plain&FEATURE_COUNT=10")
# Código INE de provincia -> nombre usado en la base
PROVINCIAS = {
    "01": "Álava", "02": "Albacete", "03": "Alicante", "04": "Almería", "05": "Ávila", "06": "Badajoz",
    "07": "Illes Balears", "08": "Barcelona", "09": "Burgos", "10": "Cáceres", "11": "Cádiz", "12": "Castellón",
    "13": "Ciudad Real", "14": "Córdoba", "15": "A Coruña", "16": "Cuenca", "17": "Girona", "18": "Granada",
    "19": "Guadalajara", "20": "Gipuzkoa", "21": "Huelva", "22": "Huesca", "23": "Jaén", "24": "León",
    "25": "Lleida", "26": "La Rioja", "27": "Lugo", "28": "Madrid", "29": "Málaga", "30": "Murcia",
    "31": "Navarra", "32": "Ourense", "33": "Asturias", "34": "Palencia", "35": "Las Palmas", "36": "Pontevedra",
    "37": "Salamanca", "38": "Santa Cruz de Tenerife", "39": "Cantabria", "40": "Segovia", "41": "Sevilla",
    "42": "Soria", "43": "Tarragona", "44": "Teruel", "45": "Toledo", "46": "Valencia", "47": "Valladolid",
    "48": "Bizkaia", "49": "Zamora", "50": "Zaragoza", "51": "Ceuta", "52": "Melilla",
}


def utm_a_grados(x: float, y: float, huso: int = 30) -> tuple[float, float]:
    """UTM (ETRS89/GRS80, hemisferio norte) -> (longitud, latitud) en grados."""
    a, f = 6378137.0, 1 / 298.257222101
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    k0 = 0.9996
    x -= 500000.0
    m = y / k0
    mu = m / (a * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    fi1 = (mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu)
           + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu)
           + (151 * e1 ** 3 / 96) * math.sin(6 * mu) + (1097 * e1 ** 4 / 512) * math.sin(8 * mu))
    n1 = a / math.sqrt(1 - e2 * math.sin(fi1) ** 2)
    t1 = math.tan(fi1) ** 2
    c1 = ep2 * math.cos(fi1) ** 2
    r1 = a * (1 - e2) / (1 - e2 * math.sin(fi1) ** 2) ** 1.5
    d = x / (n1 * k0)
    lat = fi1 - (n1 * math.tan(fi1) / r1) * (
        d ** 2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1 ** 2 - 9 * ep2) * d ** 4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1 ** 2 - 252 * ep2 - 3 * c1 ** 2) * d ** 6 / 720)
    lon = (d - (1 + 2 * t1 + c1) * d ** 3 / 6
           + (5 - 2 * c1 + 28 * t1 - 3 * c1 ** 2 + 8 * ep2 + 24 * t1 ** 2) * d ** 5 / 120) / math.cos(fi1)
    return math.degrees(lon) + (huso * 6 - 183), math.degrees(lat)


def puntos_wkt(wkt: str) -> list[tuple[float, float]]:
    """'POLYGON ((x y, x y, ...))' o 'MULTIPOLYGON (...)' -> lista de (x, y)."""
    numeros = re.findall(r"(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)", wkt or "")
    return [(float(x), float(y)) for x, y in numeros]


def muestra(puntos: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Centro y extremos (oeste, este, sur, norte) de una forma."""
    if not puntos:
        return []
    cx = sum(p[0] for p in puntos) / len(puntos)
    cy = sum(p[1] for p in puntos) / len(puntos)
    extremos = [min(puntos), max(puntos), min(puntos, key=lambda p: p[1]), max(puntos, key=lambda p: p[1])]
    return list(dict.fromkeys([(cx, cy)] + extremos))


def _preguntar(lon: float, lat: float, intentos: int = 3) -> tuple[str, str] | None:
    """(municipio, código INE de provincia) del término municipal que contiene el punto, o None."""
    d = 0.0005
    url = IGN.format(s=lat - d, o=lon - d, n=lat + d, e=lon + d)
    for i in range(intentos):
        try:
            peticion = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (buscador de obras)"})
            with urllib.request.urlopen(peticion, timeout=30) as r:
                texto = r.read().decode("utf-8", "replace")
            break
        except Exception:
            if i == intentos - 1:
                return None
            time.sleep(3 * (i + 1))
    return leer_respuesta(texto)


def leer_respuesta(texto: str) -> tuple[str, str] | None:
    """Respuesta del IGN -> (municipio, código INE de provincia) del nivel municipal (4thOrder)."""
    for bloque in texto.split("--------------------------------------------"):
        if "4thOrder" in bloque:
            codigo = re.search(r"nationalcode = (\d{11})", bloque)
            nombre = re.search(r"nameunit = (.+)", bloque)
            if codigo and nombre:
                return nombre.group(1).strip(), codigo.group(1)[4:6]
    return None


def situar(puntos_utm: list[tuple[float, float]], pausa: float = 0.1) -> dict:
    """{'municipio': 'A, B' o None, 'provincia': ... o None} a partir de las coordenadas de un terreno
    (se mira en qué término municipal cae el centro y cada extremo)."""
    municipios, provincias = [], []
    for x, y in muestra(puntos_utm):
        lon, lat = utm_a_grados(x, y)
        r = _preguntar(lon, lat)
        time.sleep(pausa)
        if r and r[1] in PROVINCIAS:
            municipios.append(r[0])
            provincias.append(PROVINCIAS[r[1]])
    provincia = provincias[0] if provincias and len(set(provincias)) == 1 else None
    return {"municipio": ", ".join(dict.fromkeys(municipios)) or None, "provincia": provincia}
