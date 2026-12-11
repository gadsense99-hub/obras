"""Proyectos privados del Diario Oficial de Extremadura (DOE).

El DOE publica cada día su sumario en una página (https://doe.juntaex.es/ultimosdoe/mostrardoe.php?fecha=AAAAMMDD&t=o)
y cada anuncio en HTML ("otros formatos"). Del sumario se eligen por su materia los anuncios que suelen ser un
proyecto concreto: informaciones públicas (instalaciones eléctricas y fotovoltaicas, autorizaciones ambientales de
granjas e industrias, calificaciones urbanísticas...), autorizaciones ambientales, impacto ambiental, energía y
urbanismo de los ayuntamientos. Después se lee su texto y se analiza igual que el BOJA (obras/boja.py): qué se va a
hacer, quién lo promueve (solo empresas: los particulares no se nombran), dónde.
"""
from __future__ import annotations

import html
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import boja
from .bocm import _leer

SUMARIO = "https://doe.juntaex.es/ultimosdoe/mostrardoe.php?fecha={dia:%Y%m%d}&t=o"
ANUNCIO = "https://doe.juntaex.es/otrosFormatos/html.php?{q}"
PDF = "https://doe.juntaex.es{ruta}"
COMUNIDAD = "Extremadura"
DIAS_ATRAS = 365
# Materias del sumario que suelen ser un proyecto concreto ("Información pública.-", "Impacto ambiental.-"...)
_MATERIA = re.compile(r"Informaci[oó]n p[uú]blica|Urbanismo|Impacto ambiental|Autorizaci[oó]n ambiental|"
                      r"Energ[ií]a el[eé]ctrica|Instalaciones|Calificaci[oó]n|Ordenaci[oó]n del territorio")
_NO_MATERIA = re.compile(r"Notificaci|Citaci|Subvenci|Ayudas|Procesos selectivos|Personal|Tributos")
_ENTRADA = re.compile(r'<span class="(d4|DOE2|DOE4)">(.*?)</span>|<a class="enlace_dis" href="([^"]+\.pdf)"|'
                      r'href="\.\./otrosFormatos/html\.php\?([^"]+)"', re.S)


def _texto(fragmento: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())


def candidatos(dia: date) -> list[dict]:
    """Anuncios de un día cuya materia promete un proyecto concreto (vacío si ese día no hubo DOE)."""
    datos = _leer(SUMARIO.format(dia=dia))
    if not datos:
        return []
    pagina = datos.decode("utf-8", "replace")
    if f"{dia:%Y}/" not in pagina or "otrosFormatos" not in pagina:
        return []  # sin boletín ese día
    entradas, seccion, organismo = [], "", ""
    for m in _ENTRADA.finditer(pagina):
        clase, contenido, pdf, q = m.groups()
        if clase == "d4":
            seccion = _texto(contenido)
        elif clase == "DOE2":
            texto = _texto(contenido)
            if texto.endswith(".-"):
                entradas.append({"seccion": seccion, "organismo": organismo, "materia": texto[:-2],
                                 "titulo": "", "pdf": None, "q": None, "fecha": dia.isoformat()})
            else:
                organismo = texto
        elif clase == "DOE4" and entradas and not entradas[-1]["titulo"]:
            entradas[-1]["titulo"] = _texto(contenido)
        elif pdf and entradas and not entradas[-1]["pdf"]:
            entradas[-1]["pdf"] = PDF.format(ruta=pdf)
        elif q and entradas and not entradas[-1]["q"]:
            entradas[-1]["q"] = html.unescape(q)
    return [e for e in entradas
            if e["q"] and e["titulo"] and e["seccion"].startswith(("III", "IV")) and _MATERIA.search(e["materia"])
            and not _NO_MATERIA.search(e["materia"]) and not e["organismo"].startswith(("PARTICULARES", "NOTAR"))]


def _ayuntamiento(organismo: str) -> str | None:
    """'AYUNTAMIENTO DE VILLANUEVA DE LA VERA' -> 'Villanueva de la Vera'."""
    m = re.match(r"AYUNTAMIENTO DE (.+)$", organismo.strip())
    if not m:
        return None
    nombre = m.group(1).strip().title()
    return nombre[0] + re.sub(r"\b(De|Del|La|Las|Los|El|Y)\b", lambda x: x.group(1).lower(), nombre[1:])


def a_obra(c: dict, datos: bytes | None) -> dict | None:
    if not datos:
        return None
    pagina = datos.decode("utf-8", "replace")
    inicio = pagina.find("TEXTO ORIGINAL")
    cuerpo = _texto(pagina[inicio:] if inicio >= 0 else pagina)
    cuerpo = re.sub(r"^TEXTO ORIGINAL\s*", "", cuerpo)
    # el pie de la página (avisos, menús) no es parte del anuncio
    cuerpo = re.split(r"\sNota: Este documento carece|\sSubir \^", cuerpo)[0]
    pista = _ayuntamiento(c["organismo"])
    organo = f"Ayuntamiento de {pista}" if pista else c["organismo"].title().replace(" De ", " de ") \
        .replace(" Y ", " y ").replace(" Del ", " del ").replace(" La ", " la ")
    ident = re.search(r"xml=(\d+)", c["q"])
    return boja.ficha(c["titulo"], cuerpo, ident=f"doe:{ident.group(1) if ident else c['q']}", fuente="doe",
                      fecha=c["fecha"], enlace=c["pdf"] or ANUNCIO.format(q=c["q"]), organo=organo,
                      expediente=ident.group(1) if ident else "", comunidad=COMUNIDAD, locales=True, pista=pista,
                      titulo_completo=True)


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    dia = hoy - timedelta(days=dias)
    while dia <= hoy:
        if dia.weekday() < 5:  # el DOE sale de lunes a viernes
            for c in candidatos(dia):
                o = a_obra(c, _leer(ANUNCIO.format(q=c["q"])))
                if o:
                    obras[o["id"]] = o
                time.sleep(pausa)
        dia += timedelta(days=1)
    return list(obras.values())
