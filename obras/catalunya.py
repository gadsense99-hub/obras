"""Plantas solares y parques eólicos de Cataluña en tramitación o autorizados (datos abiertos de la Generalitat).

Conjuntos «Plantes solars fotovoltaiques a Catalunya» (instalaciones sobre terreno de más de 100 kW) y
«Parcs eòlics de Catalunya» del portal https://analisi.transparenciacatalunya.cat (Departament de Territori,
Habitatge i Transició Ecològica; reutilización libre citando la fuente). Traen el nombre del proyecto, la
potencia, el municipio, la empresa solicitante y el estado de la tramitación.

Solo se guardan los que están en tramitación o autorizados (los denegados, desistidos o ya en servicio no
son obra por hacer). Un proyecto que ocupa varios municipios viene en varias filas: se junta en una ficha.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from . import bocyl

PORTAL = "https://analisi.transparenciacatalunya.cat"
CONJUNTOS = {
    "solar": ("ggx8-jkp4", "Planta solar fotovoltaica"),
    "eolica": ("dh5g-4nit", "Parque eólico"),
}
ESTADOS = {"En tramitació": "EN_TRAMITE", "Autoritzat": "AUTORIZADA", "Aprovat": "AUTORIZADA",
           "En servei": "EN_SERVICIO", "No autoritzat": "DENEGADA", "Desistit": "DESISTIDA"}
ACTIVOS = ("EN_TRAMITE", "AUTORIZADA")  # obra por hacer: solo estos entran como fichas nuevas
_ORDEN_ESTADO = {"EN_TRAMITE": 0, "AUTORIZADA": 1, "DENEGADA": 2, "DESISTIDA": 2, "EN_SERVICIO": 3}
_PROVINCIA = {"08": "Barcelona", "17": "Girona", "25": "Lleida", "43": "Tarragona"}


def _leer(url: str, intentos: int = 4):
    for i in range(intentos):
        try:
            peticion = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (buscador de obras)"})
            with urllib.request.urlopen(peticion, timeout=120) as r:
                return json.load(r)
        except Exception:
            if i == intentos - 1:
                raise
            time.sleep(10 * (i + 1))


def _municipio(nombre: str) -> str:
    """'Planes d'Hostoles, les' -> 'les Planes d'Hostoles'; 'Bisbal d'Empordà, la' -> 'la Bisbal d'Empordà'."""
    m = re.match(r"^(.+?),\s*(el|la|els|les|l')$", nombre.strip(), re.I)
    if m:
        return f"{m.group(2)}{'' if m.group(2).endswith(chr(39)) else ' '}{m.group(1)}"
    return nombre.strip()


def _numero(texto) -> float | None:
    try:
        return float(str(texto).replace(",", "."))
    except (TypeError, ValueError):
        return None


def _mw(x: float) -> str:
    return (f"{x:.2f}".rstrip("0").rstrip(".")).replace(".", ",")


def a_obras(tipo: str, filas: list[dict], hoy: str) -> list[dict]:
    """Filas del portal -> fichas (una por solicitud)."""
    conjunto, nombre_tipo = CONJUNTOS[tipo]
    por_solicitud: dict[str, list[dict]] = {}
    for f in filas:
        if f.get("estat") in ESTADOS and f.get("sol_licitud"):
            por_solicitud.setdefault(f["sol_licitud"].strip(), []).append(f)
    obras = []
    for solicitud, grupo in por_solicitud.items():
        f = grupo[0]
        nombre = (f.get("nom") or "").strip()
        potencia = _numero(f.get("pot_ncia_mw"))
        municipios = list(dict.fromkeys(_municipio(g["municipi"]) for g in grupo if g.get("municipi")))
        provincias = list(dict.fromkeys(_PROVINCIA.get(str(g.get("codi_municipi", ""))[:2]) for g in grupo))
        provincias = [p for p in provincias if p]
        solicitante = (f.get("sol_licitant") or "").strip() or None
        particular = bool(solicitante and not bocyl.es_organizacion(solicitante))
        titulo = f"{nombre_tipo} «{nombre}»" if nombre else nombre_tipo
        if potencia:
            titulo += f" de {_mw(potencia)} MW"
        aeros = _numero(f.get("n_m_aerogeneradors"))
        if aeros:
            titulo += f" ({int(aeros)} aerogenerador{'' if int(aeros) == 1 else 'es'})"
        if particular:
            titulo += " (promovido por un particular)"
        ponencia = (f.get("data_pon_ncia") or "")[:10] or None
        estado_amb = " · ".join(x for x in [f.get("estat_ambiental"), f.get("sentit_acord")] if x)
        obras.append({
            "id": f"catalunya:{tipo}:{solicitud}",
            "fuente": "catalunya",
            "expediente": solicitud,
            "categoria": "autorizacion",
            "estado": ESTADOS[f["estat"]],
            "titulo": titulo,
            "organo": "Generalitat de Catalunya · Ponència d'Energies Renovables"
                      + (f" (tràmit ambiental: {estado_amb})" if estado_amb else ""),
            "solicitante": None if particular else solicitante,
            "duracion": f"{_mw(potencia)} MW" if potencia else None,
            "municipio": ", ".join(municipios) or None,
            "provincia": provincias[0] if len(provincias) == 1 else None,
            "comunidad": "Cataluña",
            "fecha_publicacion": ponencia or hoy,
            "enlace": f"{PORTAL}/d/{conjunto}",
            # Cambia cuando cambia el estado: así se actualiza la ficha (y no se repite el aviso)
            "actualizado": f"{ponencia or '2000-01-01'}T00:00:0{_ORDEN_ESTADO[ESTADOS[f['estat']]]}Z",
        })
    return obras


def buscar_todo(primera_carga: bool = False) -> list[dict]:
    """Todos los proyectos en tramitación o autorizados. En la primera carga, los que no tienen fecha de
    ponencia no reciben fecha (para no fingir que se publicaron hoy)."""
    hoy = datetime.now(timezone.utc).date().isoformat()
    obras = []
    for tipo, (conjunto, _) in CONJUNTOS.items():
        filas = _leer(f"{PORTAL}/resource/{conjunto}.json?$limit=50000&$order=" + urllib.parse.quote("sol_licitud"))
        if not isinstance(filas, list) or not filas or "sol_licitud" not in filas[0]:
            raise RuntimeError(f"el conjunto {conjunto} de Cataluña ha cambiado de formato")
        for o in a_obras(tipo, filas, hoy):
            if primera_carga and o["fecha_publicacion"] == hoy:
                o["fecha_publicacion"] = None
            obras.append(o)
    return obras


def cerrar(con, obras: list[dict]) -> int:
    """Actualiza las fichas que ya teníamos y han dejado de estar activas (denegadas, desistidas o en servicio).
    No crea fichas nuevas para ellas."""
    n = 0
    for o in obras:
        n += con.execute("UPDATE obras SET estado = ?, actualizado = ? WHERE id = ? AND estado != ?",
                         (o["estado"], o["actualizado"], o["id"], o["estado"])).rowcount
    con.commit()
    return n
