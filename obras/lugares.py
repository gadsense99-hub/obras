"""Situar un texto en el mapa: municipio, provincia y comunidad mencionados.

Usa la lista oficial de municipios del INE (obras/datos/municipios.csv, sin nombres repetidos en
varias provincias ni nombres que son palabras corrientes) más provincias y comunidades.
Solo cuenta nombres escritos con mayúscula y que no formen parte de una calle o barrio
('barrio de Salamanca' no es la provincia de Salamanca).
"""
from __future__ import annotations

import csv
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from .nuts import COMUNIDADES, PROVINCIAS
from .texto import norm, zonas_conocidas

RUTA = Path(__file__).resolve().parent / "datos" / "municipios.csv"

_NO_LUGAR = re.compile(
    r"(?:calle|c/|avenida|avda\.?|av\.|barrio|plaza|pza\.?|paseo|glorieta|carretera|camino|travesia|ronda|"
    r"hotel|distrito|estadio|calle de|real club|club|equipo|cd|ud|sd|fc|real|atletico|deportivo|racing|"
    r"sporting|athletic|celta|betis|universidad|ciudad deportiva)\s+(?:de\s+(?:la\s+|los\s+|las\s+)?|del\s+)?$")


@lru_cache(maxsize=1)
def _municipios() -> dict[str, tuple[str, str]]:
    with open(RUTA, encoding="utf-8") as f:
        return {r["clave"]: (r["municipio"], r["provincia"]) for r in csv.DictReader(f)}


@lru_cache(maxsize=1)
def _patron():
    claves = set(_municipios()) | set(zonas_conocidas())
    alternativas = sorted(claves, key=len, reverse=True)
    return re.compile(r"\b(" + "|".join(re.escape(c) for c in alternativas) + r")\b")


def comunidad_de(provincia: str | None) -> str | None:
    if not provincia:
        return None
    cod = next((k for k, v in PROVINCIAS.items() if v == provincia), "")
    return COMUNIDADES.get(cod[:4])


_PROVINCIA_INE = dict(zip([f"{i:02d}" for i in range(1, 53)], [
    "Álava", "Albacete", "Alicante", "Almería", "Ávila", "Badajoz", "Illes Balears", "Barcelona", "Burgos", "Cáceres",
    "Cádiz", "Castellón", "Ciudad Real", "Córdoba", "A Coruña", "Cuenca", "Girona", "Granada", "Guadalajara",
    "Gipuzkoa", "Huelva", "Huesca", "Jaén", "León", "Lleida", "La Rioja", "Lugo", "Madrid", "Málaga", "Murcia",
    "Navarra", "Ourense", "Asturias", "Palencia", "Las Palmas", "Pontevedra", "Salamanca", "Santa Cruz de Tenerife",
    "Cantabria", "Segovia", "Sevilla", "Soria", "Tarragona", "Teruel", "Toledo", "Valencia", "Valladolid", "Bizkaia",
    "Zamora", "Zaragoza", "Ceuta", "Melilla"]))


@lru_cache(maxsize=1)
def _todos_los_municipios() -> dict[str, list[tuple[str, str]]]:
    """Todos los municipios del INE (también los repetidos y los que son palabras corrientes): nombre -> [(municipio,
    provincia)]. Solo sirve cuando ya se sabe que el texto es un municipio ("Ayuntamiento de Pioz (Guadalajara)")."""
    salida: dict[str, list[tuple[str, str]]] = {}
    with open(RUTA.parent / "ine_municipios_2026.csv", encoding="utf-8") as f:
        next(f)  # título de la tabla
        for fila in csv.DictReader(f):
            nombre = _nombre_municipio(fila["NOMBRE"])
            for variante in {nombre} | {_nombre_municipio(p) for p in fila["NOMBRE"].split("/")}:
                salida.setdefault(norm(variante), []).append((nombre, _PROVINCIA_INE[fila["CPRO"]]))
    return salida


def municipio_ine(nombre: str | None, provincia: str | None = None,
                  comunidad: str | None = None) -> tuple[str, str] | None:
    """(municipio, provincia) del ayuntamiento llamado `nombre`, si en esa provincia o comunidad hay uno solo."""
    if not nombre:
        return None
    hay = [(m, p) for m, p in _todos_los_municipios().get(norm(nombre), [])
           if (not provincia or p == provincia) and (not comunidad or comunidad_de(p) == comunidad)]
    hay = list(dict.fromkeys(hay))
    if not hay and (provincia or comunidad):
        # una letra distinta ("Villanueva de Sijena" / "Sigena"), solo dentro de la provincia o comunidad sabida
        import difflib
        nombres = [n for n, lista in _todos_los_municipios().items()
                   if any((not provincia or p == provincia) and (not comunidad or comunidad_de(p) == comunidad)
                          for _, p in lista)]
        cerca = difflib.get_close_matches(norm(nombre), nombres, n=2, cutoff=0.92)
        if len(cerca) == 1 and len(norm(nombre)) >= 8:
            return municipio_ine(cerca[0], provincia, comunidad)
        # nombre corto del ayuntamiento ("Ciutadella" -> "Ciutadella de Menorca"): uno solo que empiece así
        empiezan = [n for n in nombres if n.startswith(norm(nombre) + " ")]
        if len(empiezan) == 1 and len(norm(nombre)) >= 6:
            return municipio_ine(empiezan[0], provincia, comunidad)
        # sin el artículo ("Ayuntamiento de Astillero" -> El Astillero)
        for articulo in ("el", "la", "los", "las", "l'", "a", "o", "as", "os"):
            con_articulo = [n for n in nombres if n in (f"{articulo} {norm(nombre)}", f"{articulo}{norm(nombre)}")]
            if len(con_articulo) == 1 and not re.match(r"(?:el|la|los|las)\s", norm(nombre)):
                return municipio_ine(con_articulo[0], provincia, comunidad)
    return hay[0] if len(hay) == 1 else None


# Nombres que se usan mucho y no son los del INE
_NOMBRE_USUAL = {"mahon": "Maó", "palma de mallorca": "Palma", "vitoria": "Vitoria-Gasteiz", "ibiza": "Eivissa",
                 "san vicente raspeig": "San Vicente del Raspeig", "benasal": "Benassal", "alfarp": "Alfarb",
                 "la cisterniga": "Cistérniga", "casas ibanez": "Casas-Ibáñez", "lozoyuela": "Lozoyuela-Navas-Sieteiglesias",
                 "cangas de morrazo": "Cangas", "cangas do morrazo": "Cangas"}


def nombre_oficial(municipio: str | None, provincia: str | None) -> str | None:
    """El nombre del INE de un municipio escrito de otra forma, dentro de su provincia, o None si no se sabe.
    'Jaen' -> 'Jaén'; 'Zaratán, Valladolid' -> 'Zaratán'; 'Concello de Ferrol' -> 'Ferrol'; 'Mahón' -> 'Maó';
    'Molina de Segura -Murcia' -> 'Molina de Segura'. Las listas de varios municipios ('Valladolid, Zaratán') no se tocan."""
    if not municipio or not provincia:
        return None
    t = re.sub(r"[´`’]", "'", municipio).strip(" .,")
    t = re.sub(r"^(?:concello|ayuntamiento|ajuntament|concejo|municipio|t\.?\s?m\.?) (?:de |d'|del )?", "", t, flags=re.I)
    t = re.sub(r"\s+exp\.?$", "", t, flags=re.I)
    zonas = zonas_conocidas()
    partes = [x for x in re.split(r"\s*(?:,|\.\s|\s-\s?|\(|\)|/)\s*", t) if x.strip()]
    candidatos = [t]
    if len(partes) > 1 and all(norm(x) in zonas or norm(x) in ("espana", "spain") for x in partes[1:]):
        candidatos.append(partes[0])  # "Maó, Menorca, Illes Balears", "Mahón. Baleares"
    for c in candidatos:
        c = _NOMBRE_USUAL.get(norm(c), c)
        r = municipio_ine(c, provincia)
        if r:
            nombre = r[0]
            return nombre[:1].upper() + nombre[1:]  # "la Pobla de Vallbona" -> "La Pobla de Vallbona"
    return None


def _nombre_municipio(oficial: str) -> str:
    """'Coruña, A' -> 'A Coruña'; 'Elx/Elche' -> 'Elche'."""
    partes = oficial.split("/")
    n = partes[-1] if len(partes) > 1 else partes[0]
    # solo si tras la coma va un artículo: "Castell d'Aro, Platja d'Aro i s'Agaró" es el nombre entero
    if ", " in n and (len(n.rsplit(", ", 1)[1]) <= 4 or n.endswith("'")):
        base, art = n.rsplit(", ", 1)
        n = f"{art}{base}" if art.endswith("'") else f"{art} {base}"
    return n.strip()


def ubicar(texto: str | None, pista: str | None = None) -> dict:
    """Devuelve {'municipio', 'provincia', 'comunidad'} (los que se puedan saber) del texto.

    `pista` (opcional) es una provincia o comunidad que se sabe por otro lado (la zona del periódico, la
    provincia oficial del contrato): sirve para elegir cuando el texto nombra lugares de varias provincias.
    Si aun así hay duda, no se elige ninguno: mejor sin lugar que con un lugar equivocado.
    """
    res = {"municipio": None, "provincia": None, "comunidad": None}
    if not texto:
        return res
    original = unicodedata.normalize("NFC", texto)
    t = norm(original)
    if len(t) != len(original):  # caracteres raros: no arriesgar con las posiciones
        original = t
    zonas = zonas_conocidas()
    muni = _municipios()
    candidatos = []                 # (municipio, provincia, inicio, fin)
    provincias, comunidades = [], []
    for m in _patron().finditer(t):
        clave = m.group(1)
        primera = next((c for c in original[m.start():m.end()] if c.isalpha()), "")
        if not primera.isupper():
            continue
        if _NO_LUGAR.search(t[max(0, m.start() - 25):m.start()]):
            continue
        if clave in muni:
            nombre, prov = muni[clave]
            candidatos.append((_nombre_municipio(nombre), prov, m.start(), m.end()))
        elif clave in zonas:
            tipo, nombre = zonas[clave]
            (provincias if tipo == "provincia" else comunidades).append(nombre)

    # Zonas nombradas en el propio texto: el municipio tiene que encajar con ellas
    z_prov, z_com = set(provincias), set(comunidades)

    def encaja(prov, zp, zc):
        return (not zp or prov in zp) and (not zc or comunidad_de(prov) in zc)

    elegido = None
    validos = [c for c in candidatos if encaja(c[1], z_prov, z_com)]
    if len({c[1] for c in validos}) > 1 and pista:
        # Varias provincias posibles: la pista (zona del periódico, provincia oficial) solo sirve para desempatar
        zp = zonas.get(norm(pista))
        if zp:
            con_pista = [c for c in validos if encaja(c[1], {zp[1]} if zp[0] == "provincia" else set(),
                                                         {zp[1]} if zp[0] == "comunidad" else set())]
            if con_pista:
                validos = con_pista
    if len({c[1] for c in validos}) == 1:
        elegido = validos[0]
    elif len(validos) > 1:
        # "Los Silos de Gandia": el lugar que va detrás de "de" es el más concreto
        for a, b in zip(validos, validos[1:]):
            if a[1] != b[1] and re.fullmatch(r"\s+(?:de|del|en)\s+", t[a[3]:b[2]]):
                elegido = b
        # si no, varias provincias distintas sin forma de decidir: no se elige
    if elegido:
        res["municipio"], res["provincia"] = elegido[0], elegido[1]
    elif len(set(provincias)) == 1:
        res["provincia"] = provincias[0]
    elif validos:
        res["dudoso"] = True  # nombra lugares de varias provincias: no se puede saber cuál
    if res["provincia"]:
        cp = comunidad_de(res["provincia"])
        if z_com and cp not in z_com:
            # p. ej. 'Comunidad de Madrid' + provincia de otra comunidad: no se sabe cuál vale
            res["municipio"] = res["provincia"] = None
        else:
            res["comunidad"] = cp
    if not res["comunidad"] and len(set(comunidades)) == 1:
        res["comunidad"] = comunidades[0]
    return res
