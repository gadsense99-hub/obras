"""Contratos de obra del Ayuntamiento de Zaragoza y sus sociedades (Zaragoza Vivienda, Zaragoza Deporte, Ecociudad...).

El Ayuntamiento publica toda su contratación en su API de datos abiertos
(https://www.zaragoza.es/sede/servicio/contratacion-publica/contrato.json), con importes, plazos, estado y empresa
adjudicataria. En la Plataforma de Contratación del Estado solo aparece una pequeña parte, así que esta es la fuente
buena para Zaragoza capital. Se leen:
- todos los contratos de obras (`type.id==1`), incluidos los menores;
- los contratos de servicios de redacción de proyectos y dirección de obra (CPV 7122, 7124, 7152), que anuncian
  obras futuras (categoría `proyecto`, como en la Plataforma).
Lo que ya está en la Plataforma (mismo número de expediente) no se repite: se queda la ficha de la Plataforma.
Los NIF de autónomos (personas físicas) no se guardan.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse

from .bocm import _leer
from .lugares import comunidad_de
from .texto import norm

API = "https://www.zaragoza.es/sede/servicio/contratacion-publica/contrato.json"
PAGINA = 500
DESDE = "2018-01-01"  # lo anterior ya no sirve como aviso y apenas como histórico
CONSULTAS = [("type.id==1", None),                              # obras
             ("type.id==2;title==*proyecto*", "proyecto"),       # redacción de proyectos
             ("type.id==2;title==*PROYECTO*", "proyecto"),
             ("type.id==2;title==*direcci*", "proyecto")]        # dirección de obra
_CPV_PROYECTO = ("7122", "7124", "7152")
# Estado en la API -> código de la Plataforma (PUB en plazo, EV evaluación, ADJ adjudicada, RES formalizada, ANUL)
ESTADOS = {"en licitacion": "PUB", "pendiente de adjudicar": "EV", "suspendida la licitacion": "EV",
           "adjudicacion": "ADJ", "adjudicacion provisional": "ADJ", "adjudicacion definitiva": "ADJ",
           "contrato formalizado": "RES", "resuelto": "RES",
           "desierto": "ANUL", "cancelado": "ANUL", "renuncia": "ANUL", "desistido": "ANUL"}
_DNI = re.compile(r"^(?:ES)?(?:\d{8}|[XYZ]\d{7})[A-Z]$")


def _sin_tildes(texto: str) -> str:
    return texto.lower().translate(str.maketrans("áéíóúü", "aeiouu")).strip()


def normalizar_expediente(expediente: str | None) -> str:
    """'0073525-23' y '73525-23' son el mismo expediente (la Plataforma pone ceros delante)."""
    return re.sub(r"^0+", "", (expediente or "").strip().upper())


def clave(expediente: str | None, titulo: str | None) -> tuple[str, str]:
    """Mismo expediente y mismo comienzo del título = la misma obra (un '1/2025' a secas lo tienen muchos)."""
    return normalizar_expediente(expediente), " ".join(norm(titulo or "").split()[:4])


def _fecha(valor: str | None) -> str | None:
    return valor[:10] if valor and re.match(r"\d{4}-\d{2}-\d{2}", valor) else None


def _plazo(valor: str | None) -> str | None:
    """'2026-12-14T13:00:00' -> '2026-12-14 13:00' (como en la Plataforma)."""
    m = re.match(r"(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})", valor or "")
    return f"{m.group(1)} {m.group(2)}" if m else None


def _titulo(t: str) -> str:
    # Muchos vienen en mayúsculas; se dejan así (pasarlos a minúsculas estropearía calles y barrios)
    return " ".join((t or "").split()).rstrip(" .")


def a_obra(c: dict, categoria: str | None = None) -> dict | None:
    # Sin fecha de publicación, 'fechaContrato' de las que están en plazo es el FIN del plazo: se toma la más antigua
    fechas = [f for f in (_fecha(c.get("fechaContrato")), _fecha(c.get("lastUpdated"))) if f]
    fecha = _fecha(c.get("pubDate")) or (min(fechas) if fechas else None)
    if not fecha or fecha < DESDE or not c.get("title"):
        return None
    cpvs = [str(x.get("id")) for x in c.get("cpv") or [] if x.get("id")]
    if categoria == "proyecto":
        if not any(cpv.startswith(_CPV_PROYECTO) for cpv in cpvs):
            return None
    else:
        categoria = "menor" if c.get("contratoMenor") else "obra"
    ganadores, nifs, importes, fechas_adj = [], [], [], []
    for oferta in c.get("ofertas") or []:
        if not oferta.get("ganador"):
            continue
        empresa = oferta.get("empresa") or {}
        nombre = " ".join((empresa.get("nombre") or "").split())
        if nombre and nombre not in ganadores:
            ganadores.append(nombre)
            nif = (empresa.get("nif") or "").strip().upper()
            if nif and empresa.get("autonomo") != "S" and not _DNI.match(nif):  # el DNI de un autónomo, no
                nifs.append(nif)
        if oferta.get("importeSinIVA"):
            importes.append(float(oferta["importeSinIVA"]))
        if _fecha(oferta.get("fechaAdjudicacion")):
            fechas_adj.append(_fecha(oferta["fechaAdjudicacion"]))
    organo = c.get("organoContratante") or {}
    entidad = (c.get("entity") or {}).get("title") or "Ayuntamiento de Zaragoza"
    telefono = re.split(r"[,;/]", organo.get("phone") or "")[0].replace(" ", "") or None
    duracion = c.get("duracion")
    estado = ESTADOS.get(_sin_tildes((c.get("status") or {}).get("title") or ""))
    return {
        "id": f"zaragoza:{c['id']}",
        "fuente": "zaragoza",
        "expediente": (c.get("expediente") or "").strip() or None,
        "categoria": categoria,
        "estado": estado,
        "titulo": _titulo(c["title"]),
        "organo": entidad,
        "organo_telefono": telefono,
        "organo_ciudad": "Zaragoza",
        "organo_cp": organo.get("postal_code"),
        "tipo_contrato": "3" if categoria in ("obra", "menor") else "2",
        "cpv": ",".join(cpvs) or None,
        "importe": c.get("importeSinIVA") or (sum(importes) if importes else None),
        "importe_con_iva": c.get("importeConIVA"),
        "comunidad": comunidad_de("Zaragoza"),
        "provincia": "Zaragoza",
        "nuts": "ES243",
        "municipio": "Zaragoza",
        "duracion": f"{duracion} días" if isinstance(duracion, (int, float)) and duracion > 0 else None,
        "plazo_ofertas": _plazo(c.get("fechaPresentacion")) if estado == "PUB" else None,
        "fecha_publicacion": fecha,
        "adjudicataria": "; ".join(ganadores) or None,
        "adjudicataria_nif": "; ".join(nifs) or None,
        "importe_adjudicacion": sum(importes) if importes else None,
        "fecha_adjudicacion": max(fechas_adj) if fechas_adj else None,
        "enlace": c.get("url") or f"https://www.zaragoza.es/sede/servicio/contratacion-publica/{c['id']}",
        "actualizado": (c.get("lastUpdated") or f"{fecha}T00:00:00")[:19] + "Z",
    }


def _consultar(q: str) -> list[dict]:
    salida, inicio = [], 0
    while True:
        url = API + "?" + urllib.parse.urlencode({"q": q, "rows": PAGINA, "start": inicio})
        datos = _leer(url)
        if not datos:
            break
        pagina = json.loads(datos.decode("utf-8", "replace"))
        filas = pagina.get("result") or []
        salida += filas
        inicio += len(filas)
        if not filas or inicio >= int(pagina.get("totalCount") or 0):
            break
        time.sleep(1)
    return salida


def buscar_todo(ya_en_plataforma: set[tuple[str, str]] | None = None) -> list[dict]:
    """Todas las obras y proyectos (desde 2018). `ya_en_plataforma`: claves (ver clave()) de las que ya están en la
    base con ficha de la Plataforma de Contratación (no se repiten)."""
    ya = ya_en_plataforma or set()
    obras = {}
    for q, categoria in CONSULTAS:
        for c in _consultar(q):
            o = a_obra(c, categoria)
            if o and clave(o["expediente"], o["titulo"]) not in ya and o["id"] not in obras:
                obras[o["id"]] = o
    return list(obras.values())
