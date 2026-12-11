"""Plantas solares y parques eólicos en tramitación o autorizados de Aragón y Navarra (datos abiertos).

- Aragón: «Energías renovables en Aragón» (opendata.aragon.es, CC BY 4.0, datos de ICEARAGON): proyectos
  admitidos a trámite y con autorización previa o de construcción (los que ya funcionan van aparte y no
  se leen). Traen nombre, empresa titular, potencia y el contorno del terreno.
- Navarra: «Plantas solares fotovoltaicas en tramitación» y «Parques eólicos en tramitación» (IDENA,
  Gobierno de Navarra, CC BY 4.0). Traen nombre, promotor, potencia, expediente y declaración ambiental.

Ninguno trae el municipio: se averigua con el contorno (obras/geo.py). Para no repetir esas consultas cada
día, la ubicación de los proyectos que ya están en la base se reutiliza.
Ninguno trae fechas: en la primera carga se dejan sin fecha; los que aparecen después, con la del día.
"""
from __future__ import annotations

import csv
import io
import re
import struct
import time
import unicodedata
import urllib.request
import zipfile
from datetime import datetime, timezone

from . import bocyl, geo
from .lugares import comunidad_de

ARAGON = "https://opendata.aragon.es/GA_OD_Core/download?resource_id={}&formato=csv"
ARAGON_FICHA = "https://opendata.aragon.es/datos/catalogo/dataset/energias-renovables-en-aragon"
# recurso -> (tipo, estado). Orden: de menos a más avanzado (si un proyecto sale en dos, gana el último)
ARAGON_RECURSOS = [
    (317, "eolica", "EN_TRAMITE"),   # pendientes de admisión a trámite
    (323, "solar", "EN_TRAMITE"),
    (312, "eolica", "EN_TRAMITE"),   # admitidos a trámite
    (321, "solar", "EN_TRAMITE"),
    (320, "solar", "AUTORIZADA"),    # autorización previa
    (313, "eolica", "AUTORIZADA"),   # autorización previa y de construcción
    (318, "solar", "AUTORIZADA"),    # autorización de construcción
]
ARAGON_OPCIONALES = (317, 320, 323)
ARAGON_EN_SERVICIO = [(314, "eolica"), (319, "solar")]  # para descartar lo que ya funciona
NAVARRA = "https://idena.navarra.es/descargas/{}.zip"
NAVARRA_FICHA = "https://datosabiertos.navarra.es/es/dataset?q=en+tramitaci%C3%B3n+energ%C3%ADa"
NAVARRA_CAPAS = [("ENERGI_Pol_PSolarTra", "solar"), ("ENERGI_Lin_PeolicoTra", "eolica")]
NOMBRE_TIPO = {"solar": "Planta solar fotovoltaica", "eolica": "Parque eólico"}
ORGANO = {"Aragón": "Gobierno de Aragón · Dirección General de Energía y Minas",
          "Navarra": "Gobierno de Navarra · Servicio de Transición Energética"}


def _bajar(url: str, intentos: int = 4) -> bytes:
    for i in range(intentos):
        try:
            peticion = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (buscador de obras)"})
            with urllib.request.urlopen(peticion, timeout=180) as r:
                return r.read()
        except Exception:
            if i == intentos - 1:
                raise
            time.sleep(10 * (i + 1))
    return b""


def clave(nombre: str) -> str:
    s = unicodedata.normalize("NFKD", nombre.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def _numero(texto) -> float | None:
    try:
        x = float(str(texto).replace(",", "."))
        return x if x > 0 else None
    except (TypeError, ValueError):
        return None


def _mw(x: float) -> str:
    return (f"{x:.2f}".rstrip("0").rstrip(".")).replace(".", ",")


# ---------- lectura de ficheros ----------

def leer_csv_aragon(datos: bytes) -> list[dict]:
    texto = datos.decode("utf-8-sig", "replace")
    if texto.lstrip().startswith("<"):  # el portal devuelve una página de error en vez del CSV
        return []
    csv.field_size_limit(1 << 30)
    return list(csv.DictReader(io.StringIO(texto)))


def leer_shapefile(zip_bytes: bytes) -> list[dict]:
    """Filas del .dbf con sus puntos del .shp (polígonos o líneas) en '_puntos'."""
    z = zipfile.ZipFile(io.BytesIO(zip_bytes))
    nombres = z.namelist()
    dbf = z.read(next(n for n in nombres if n.lower().endswith(".dbf")))
    shp = z.read(next(n for n in nombres if n.lower().endswith(".shp")))
    n, lcab, lreg = struct.unpack("<IHH", dbf[4:12])
    campos, pos = [], 32
    while dbf[pos] != 0x0D:
        d = dbf[pos:pos + 32]
        campos.append((d[:11].split(b"\0")[0].decode("latin-1"), d[16]))
        pos += 32
    filas = []
    for i in range(n):
        r = dbf[lcab + i * lreg: lcab + (i + 1) * lreg]
        if r[:1] == b"*":  # registro borrado
            filas.append(None)
            continue
        p, fila = 1, {}
        for nombre, largo in campos:
            crudo = r[p:p + largo]
            try:
                fila[nombre] = crudo.decode("utf-8").strip()
            except UnicodeDecodeError:
                fila[nombre] = crudo.decode("latin-1").strip()
            p += largo
        filas.append(fila)
    # geometrías, en el mismo orden
    pos, k = 100, 0
    while pos + 8 <= len(shp) and k < len(filas):
        largo = struct.unpack(">i", shp[pos + 4:pos + 8])[0] * 2
        cont = shp[pos + 8:pos + 8 + largo]
        puntos = []
        if len(cont) >= 44 and struct.unpack("<i", cont[:4])[0] in (3, 5, 13, 15, 23, 25):
            npartes, npuntos = struct.unpack("<ii", cont[36:44])
            ini = 44 + 4 * npartes
            puntos = [struct.unpack("<dd", cont[ini + 16 * j: ini + 16 * j + 16]) for j in range(npuntos)]
        if filas[k] is not None:
            filas[k]["_puntos"] = puntos
        pos += 8 + largo
        k += 1
    return [f for f in filas if f]


# ---------- fichas ----------

def _ficha(region: str, tipo: str, nombre: str, promotor: str | None, potencia: float | None,
           aeros: float | None, estado: str, expediente: str | None, extra: str | None, puntos, enlace: str) -> dict:
    promotor = (promotor or "").strip().strip(",").strip() or None
    particular = bool(promotor and bocyl.parece_persona(promotor))
    titulo = f"{NOMBRE_TIPO[tipo]} «{nombre}»"
    if potencia:
        titulo += f" de {_mw(potencia)} MW"
    if aeros:
        titulo += f" ({int(aeros)} aerogenerador{'' if int(aeros) == 1 else 'es'})"
    if particular:
        titulo += " (promovido por un particular)"
    return {
        "id": f"{clave(region)}:{tipo}:{clave(nombre)}",
        "fuente": "renovables",
        "expediente": expediente,
        "categoria": "autorizacion",
        "estado": estado,
        "titulo": titulo,
        "organo": ORGANO[region] + (f" ({extra})" if extra else ""),
        "solicitante": None if particular else promotor,
        "duracion": f"{_mw(potencia)} MW" if potencia else None,
        "comunidad": region,
        "enlace": enlace,
        "_puntos": puntos,
        # cambia al avanzar el estado: así se actualiza la ficha
        "actualizado": "2000-01-01T00:00:0" + ("1Z" if estado == "AUTORIZADA" else "0Z"),
    }


def aragon() -> list[dict]:
    fichas: dict[str, dict] = {}
    for recurso, tipo, estado in ARAGON_RECURSOS:
        try:
            filas = leer_csv_aragon(_bajar(ARAGON.format(recurso)))
        except Exception:
            if recurso in ARAGON_OPCIONALES:  # listas pequeñas que el portal a veces no sirve
                continue
            raise
        for f in filas:
            nombre = " ".join((f.get("parque") or f.get("nombre") or "").split())
            if not nombre:
                continue
            potencia = _numero(f.get("potencia")) or _numero(f.get("potencia_inversior_mwp")) \
                or _numero(f.get("potencia_placas_mwp"))
            o = _ficha("Aragón", tipo, _nombre_bonito(nombre), f.get("titular") or f.get("promotor"), potencia, None, estado,
                       None, None, geo.puntos_wkt(f.get("shape", "")), ARAGON_FICHA)
            if o["id"] in fichas and fichas[o["id"]]["estado"] == estado:  # mismo proyecto en varios trozos
                fichas[o["id"]]["_puntos"] += o["_puntos"]
            else:
                fichas[o["id"]] = o
    for recurso, tipo in ARAGON_EN_SERVICIO:
        try:
            for f in leer_csv_aragon(_bajar(ARAGON.format(recurso))):
                nombre = " ".join((f.get("parque") or f.get("nombre") or "").split())
                fichas.pop(f"{clave('Aragón')}:{tipo}:{clave(nombre)}", None)
        except Exception:  # noqa: BLE001  (si no se puede leer, mejor una ficha de más que ninguna)
            pass
    return list(fichas.values())


def _nombre_bonito(nombre: str) -> str:
    """'TUDELA II' -> 'Tudela II' (los nombres de Navarra vienen en mayúsculas)."""
    palabras = []
    for i, w in enumerate(nombre.split()):
        if i > 0 and w.isupper() and w.lower() in ("de", "del", "la", "las", "los", "el", "y", "en"):
            palabras.append(w.lower())
        elif not w.isupper() or re.fullmatch(r"[IVX]+|P?S?FV|PE|[A-Z]?\d+\w*|\W*\w\W*", w):
            palabras.append(w)
        else:
            palabras.append(re.sub(r"[^\W\d_]+", lambda m: m.group(0).capitalize(), w))
    return " ".join(palabras)


def navarra() -> list[dict]:
    fichas: dict[str, dict] = {}
    for capa, tipo in NAVARRA_CAPAS:
        for f in leer_shapefile(_bajar(NAVARRA.format(capa))):
            nombre = " ".join((f.get("NOMBRE") or "").split())
            if not nombre:
                continue
            exp = (f.get("EXPEDIENTE") or "").strip()
            dia = (f.get("DIA") or "").strip()
            extra = "; ".join(x for x in [f"tramitación ministerial" if "MINISTERIAL" in exp.upper() else "",
                                           f"declaración ambiental {dia}" if dia else ""] if x)
            o = _ficha("Navarra", tipo, _nombre_bonito(nombre), f.get("PROMOTOR"),
                       _numero(f.get("POT_MW")), _numero(f.get("NUMAEROS")), "EN_TRAMITE",
                       exp if exp and "MINISTERIAL" not in exp.upper() else None, extra or None,
                       f.get("_puntos", []), NAVARRA_FICHA)
            if o["id"] in fichas:
                fichas[o["id"]]["_puntos"] += o["_puntos"]
            else:
                fichas[o["id"]] = o
    return list(fichas.values())


def buscar_todo(conocidos: dict | None = None, primera_carga: bool = False) -> list[dict]:
    """Proyectos de Aragón y Navarra. `conocidos`: {id: (municipio, provincia, fecha)} de la base, para no
    volver a situarlos ni cambiarles la fecha. Si falla una comunidad, se sigue con la otra."""
    conocidos = conocidos or {}
    hoy = datetime.now(timezone.utc).date().isoformat()
    obras, errores = [], []
    for leer in (aragon, navarra):
        try:
            obras += leer()
        except Exception as e:  # noqa: BLE001
            errores.append(f"{leer.__name__}: {e}")
    if errores and not obras:
        raise RuntimeError("; ".join(errores))
    for o in obras:
        puntos = o.pop("_puntos")
        if o["id"] in conocidos:
            o["municipio"], o["provincia"], o["fecha_publicacion"] = conocidos[o["id"]]
        else:
            sitio = geo.situar(puntos) if puntos else {"municipio": None, "provincia": None}
            o["municipio"], o["provincia"] = sitio["municipio"], sitio["provincia"]
            o["fecha_publicacion"] = None if primera_carga else hoy
        if not o["provincia"] and o["comunidad"] == "Navarra":
            o["provincia"] = "Navarra"
        if o["provincia"]:  # un proyecto del registro de una comunidad puede caer al otro lado de la raya
            o["comunidad"] = comunidad_de(o["provincia"]) or o["comunidad"]
    if errores:
        print("AVISO renovables:", "; ".join(errores))
    return obras
