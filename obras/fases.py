"""Fase en la que está cada obra: planificación, proyecto, licitación, a punto de empezar, en ejecución, terminada.

Las fuentes no dicen cuándo empieza ni cuándo acaba una obra: después de adjudicarse (o de autorizarse) se estima
con su plazo de ejecución. Por eso esas fases se muestran como «estimadas».
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

# clave: (icono, nombre, explicación)
FASES = {
    "planificacion": ("💡", "Planificación", "idea o anuncio previo: aún sin proyecto ni licitación"),
    "proyecto": ("📐", "Proyecto", "se está redactando el proyecto o tramitando su autorización"),
    "licitacion": ("📣", "Licitación", "buscando empresa: ofertas en plazo o pendiente de adjudicar"),
    "inicio": ("🚦", "A punto de empezar", "adjudicada, autorizada o con licencia hace poco"),
    "ejecucion": ("🏗️", "En ejecución", "estimado con su plazo de obra"),
    "terminada": ("✅", "Terminada", "estimado con su plazo de obra"),
    "anulada": ("❌", "Anulada o desistida", ""),
}

_ANULADA = {"ANUL", "BORRADA", "DENEGADA", "DESISTIDA"}
_TRAMITE = {"INFO_PUBLICA", "IMPACTO_AMBIENTAL", "EN_TRAMITE"}
_DURACION = re.compile(r"(\d+(?:[.,]\d+)?)\s*(d[ií]as?|mes(?:es)?|a[ñn]os?)", re.I)
# Desde que se adjudica hasta que empieza la obra (firma del contrato, acta de replanteo...)
_ARRANQUE_MESES = 2


def _hoy() -> date:
    return datetime.now(timezone(timedelta(hours=1))).date()


def _dia(f: str | None) -> date | None:
    try:
        return date.fromisoformat(f[:10]) if f else None
    except ValueError:
        return None


def meses_de_obra(duracion: str | None) -> float | None:
    """'6 meses' -> 6; '70 días' -> 2.3; '2 años' -> 24."""
    m = _DURACION.search(duracion or "")
    if not m:
        return None
    n = float(m.group(1).replace(",", "."))
    u = m.group(2).lower()
    return n / 30.4 if u.startswith("d") else n * 12 if u.startswith("a") else n


def _por_tiempo(desde: date | None, meses_inicio: float, meses_fin: float, hoy: date) -> str | None:
    if not desde:
        return None
    meses = (hoy - desde).days / 30.4
    if meses < meses_inicio:
        return "inicio"
    return "ejecucion" if meses < meses_fin else "terminada"


def fase(categoria: str | None, estado: str | None, fecha_publicacion: str | None = None,
         fecha_adjudicacion: str | None = None, duracion: str | None = None, actualizado: str | None = None,
         hoy: date | None = None) -> str | None:
    hoy = hoy or _hoy()
    if estado in _ANULADA:
        return "anulada"
    if estado == "EN_SERVICIO":
        return "terminada"
    if categoria == "noticia" or estado == "PRE":
        return "planificacion"
    publicada = _dia(fecha_publicacion) or _dia(actualizado)
    if categoria == "autorizacion":
        if estado in _TRAMITE:
            return "proyecto"
        return _por_tiempo(publicada, 12, 36, hoy)  # autorizada: se suele empezar en el año siguiente
    if categoria == "licencia":
        return _por_tiempo(_dia(fecha_adjudicacion) or publicada, 6, 24, hoy)
    if categoria == "reforma":
        return _por_tiempo(publicada, 1, 4, hoy)
    if categoria == "proyecto":
        return "proyecto"
    if categoria in ("obra", "menor"):
        if estado in ("PUB", "EV"):
            # Las que la fuente nunca cerró (sin noticias en casi un año) no se sabe en qué quedaron
            if publicada and (hoy - publicada).days > 300:
                return None
            return "licitacion"
        if estado in ("ADJ", "RES"):
            meses = meses_de_obra(duracion) or (3 if categoria == "menor" else 12)
            inicio = 1 if categoria == "menor" else _ARRANQUE_MESES
            return _por_tiempo(_dia(fecha_adjudicacion) or publicada, inicio, inicio + meses, hoy)
    return None


def de_fila(o, hoy: date | None = None) -> str | None:
    return fase(o["categoria"], o["estado"], o["fecha_publicacion"], o["fecha_adjudicacion"], o["duracion"],
                o["actualizado"], hoy)


def texto(clave: str | None) -> str:
    """'ejecucion' -> '🏗️ En ejecución (estimado con su plazo de obra)'"""
    if clave not in FASES:
        return ""
    icono, nombre, explicacion = FASES[clave]
    return f"{icono} {nombre}" + (f" ({explicacion})" if explicacion else "")
