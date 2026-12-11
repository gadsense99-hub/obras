"""Proyectos privados del Diario Oficial de Castilla-La Mancha (DOCM).

El DOCM publica cada día su sumario en una página (https://docm.jccm.es/docm/cambiarBoletin.do?fecha=AAAAMMDD) y
cada disposición en HTML. Del sumario se eligen:
- en «III. Otras disposiciones», las materias que suelen ser un proyecto concreto (medio ambiente: informes y
  declaraciones de impacto ambiental de plantas solares, granjas, industrias...; instalaciones eléctricas; proyectos
  declarados prioritarios; urbanismo; industria; minas);
- en «V. Anuncios», las informaciones públicas de la Junta y de los ayuntamientos (calificaciones y licencias
  urbanísticas en suelo rústico, licencias de actividad, autorizaciones ambientales, planes y urbanizaciones...).
Después se lee su texto y se analiza igual que el BOJA (obras/boja.py): qué se va a hacer, quién lo promueve (solo
empresas: los particulares no se nombran), dónde.
"""
from __future__ import annotations

import html
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import boja
from .bocm import _leer
from .lugares import municipio_ine, ubicar

WEB = "https://docm.jccm.es/docm/"
SUMARIO = WEB + "cambiarBoletin.do?fecha={dia:%Y%m%d}"
ANUNCIO = WEB + "verArchivoHtml.do?ruta={ruta}&tipo=rutaDocm"
PDF = WEB + "descargarArchivo.do?ruta={ruta}&tipo=rutaDocm"
COMUNIDAD = "Castilla-La Mancha"
DIAS_ATRAS = 365
# Materias de la sección III que suelen ser un proyecto concreto ("Medio Ambiente. Resolución de...")
_MATERIA = re.compile(r"^(?:Medio Ambiente|Instalaciones El[eé]ctricas|Energ[ií]a|Econom[ií]a|Urbanismo|"
                      r"Ordenaci[oó]n del Territorio|Industria|Minas|Aguas|Evaluaci[oó]n Ambiental)\.")
# En los anuncios (sección V), los que pueden ser un proyecto
_ANUNCIO_SI = re.compile(r"informaci[oó]n p[uú]blica|licencia|calificaci[oó]n|proyecto|autorizaci[oó]n|"
                         r"plan (?:especial|parcial)|urbaniza|impacto ambiental|actividad|instalaci[oó]n", re.I)
_ANUNCIO_NO = re.compile(r"notificaci|empleo p[uú]blico|oferta de empleo|deslinde|amojonamiento|ordenanza|"
                         r"presupuesto|selecci[oó]n de personal|plaza|subvenci|cobranza|padr[oó]n|tasa|"
                         r"expropiaci|bienes y derechos|monte (?:n[uú]mero|de utilidad)|coto|caza", re.I)
_ENTRADA = re.compile(r'<h\d[^>]*>(?P<h>.*?)</h\d>|<p class = "organismo"[^>]*>(?P<org>.*?)</p>|'
                      r'<p class = "sumario">(?P<sum>.*?)</p>|'
                      r"verArchivoHtml\.do\?ruta=(?P<html>[^&']+\.html)", re.S)


def _texto(fragmento: str) -> str:
    texto = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())
    return re.sub(r"\s+([,.;:)])", r"\1", texto)  # "Resolución de 01/12/2026 , de" -> "..., de"


def candidatos(dia: date) -> list[dict]:
    """Disposiciones de un día que pueden ser un proyecto concreto (vacío si ese día no hubo DOCM)."""
    datos = _leer(SUMARIO.format(dia=dia))
    if not datos:
        return []
    pagina = datos.decode("utf-8", "replace")
    if f"ruta={dia:%Y/%m/%d}/" not in pagina:
        return []  # sin boletín ese día (la web devuelve entonces el último)
    entradas, seccion, organismo = [], "", ""
    for m in _ENTRADA.finditer(pagina):
        if m.group("h"):
            texto = _texto(m.group("h"))
            if re.match(r"[IVX]+\.-", texto):
                seccion, organismo = texto, ""
            elif m.group(0).startswith("<h4"):  # <h4 class="tituloOrganismo">
                organismo = texto
        elif m.group("org"):
            organismo = _texto(m.group("org"))
        elif m.group("sum"):
            entradas.append({"seccion": seccion, "organismo": organismo, "sumario": _texto(m.group("sum")),
                             "ruta": None, "fecha": dia.isoformat()})
        elif m.group("html") and entradas and not entradas[-1]["ruta"]:
            entradas[-1]["ruta"] = m.group("html")
    salida = []
    for e in entradas:
        if not e["ruta"]:
            continue
        s = e["sumario"]
        if e["seccion"].startswith("III") and _MATERIA.match(s):
            pass
        elif e["seccion"].startswith("V.") and _ANUNCIO_SI.search(s) and not _ANUNCIO_NO.search(s):
            pass
        else:
            continue
        salida.append(e)
    return salida


def _titulo(sumario: str) -> str:
    """'Medio Ambiente. Resolución de ... [NID 2026/8675]' -> 'Resolución de ...'"""
    t = re.sub(r"\s*\[NID [^\]]*\]\s*$", "", sumario)
    m = _MATERIA.match(t)
    return t[m.end():].strip() if m else t


# Qué se hace, según el sumario: "...del proyecto: Planta solar X (expediente ...), situado en el término municipal
# de Y (Cuenca), cuya promotora es Z", "...licencia urbanística para construcción de una nave en polígono 4..."
_DESC = re.compile(r"\b(?:(?:del|al|el) proyecto(?: denominado)?:?|proyecto de ejecuci[oó]n:|"
                   r"(?:del|al|el) (?:plan o programa|plan|programa)(?: denominado)?:|"
                   r"(?:licencia|calificaci[oó]n)[^.]{0,140}? para(?: la| el)?)\s+(.+)", re.I)
# Si no: "...de la aprobación inicial del Plan Especial de Reforma Interior de las zonas verdes del antiguo Mercado"
# (no "aprobación de las bases para...", ni "autorización de la instalación eléctrica de alta tensión", que dicen poco)
_DESC2 = re.compile(r"\baprobaci[oó]n (?:inicial|definitiva|provisional) (?:del?|de la)\s+"
                    r"((?:Plan|Programa|Estudio|Proyecto|Modificaci[oó]n|Cat[aá]logo|Delimitaci[oó]n|Reparcelaci[oó]n)\b.+)")
_FIN_DESC = re.compile(r"\s*\((?i:expediente|expte|ref)|,\s*(?:situad|ubicad|sit[oa]s? |en el t[ée]rmino|en t[ée]rmino|"
                       r"cuy[oa] promotor|promovid|de conformidad|a solicitud|solicitad|con referencia|titular)|"
                       r",?\s+en (?:el )?pol[ií]gono|,?\s+en (?:la )?parcela|,?\s+en (?:el )?paraje|,?\s+en suelo|"
                       r",?\s+en [A-ZÁÉÍÓÚ][^,()]{1,50}\(|,\s*con n[uú]mero de expediente|"
                       r",?\s+en (?:el|los) (?:ayuntamientos?|concellos?|municipios?)\b|\s*\([A-Z]{1,4}/[\d/.]+\)|"
                       r"\.\s*$|\.\s+(?=[A-ZÁÉÍÓÚ])")


def _descripcion(titulo: str) -> str | None:
    m = _DESC.search(titulo) or _DESC2.search(titulo)
    if not m:
        return None
    desc = _FIN_DESC.split(m.group(1), maxsplit=1)[0].strip(" ,.:")
    desc = re.sub(r"^\d{4,}-\d+\s+", "", desc)  # "162702-00900 Planta solar..." (código interno)
    desc = re.sub(r"^(?:de ejecuci[oó]n )?(?:de |del )", "", desc)  # "proyecto de línea..." -> "línea..."
    return desc[0].upper() + desc[1:] if len(desc) >= 8 else None


def _pulir(titulo: str, desc: str | None) -> str:
    """Quita restos de redacción del título: 'Con título: Proyecto de...', '(Expediente PRO-SC-20-810)',
    finales cortados ('... en la', '... situada'). Si solo dice 'Proyecto (de ejecución)', usa lo del sumario."""
    tramite, sep, que = titulo.partition(": ")
    if not sep:
        tramite, que = "", titulo
    que = re.sub(r"^(?:Con t[ií]tulo|Proyecto t[eé]cnico|Denominado|Instalaci[oó]n de energ[ií]a el[eé]ctrica "
                 r"denominad[oa])\s*:\s*", "", que, flags=re.I)
    que = re.sub(r",?\s*\(?\s*expediente\s*:?\s*\(?[A-Z0-9][\w /.-]*\)?\.?", "", que, flags=re.I)
    que = re.sub(r"(?:\s+(?:en|de|del|a|para)(?:\s+(?:la|el|los|las))?|\s+(?:situad|ubicad|sit)[oa]s?)\s*$", "",
                 que).strip(" ,.;:-")
    if desc and re.fullmatch(r"Proyecto(?: de ejecuci[oó]n| t[eé]cnico| b[aá]sico)?", que, re.I):
        que = desc
    if not que:
        return titulo
    que = que[0].upper() + que[1:]
    return f"{tramite}: {que}" if tramite else que


def _ayuntamiento(organismo: str) -> str | None:
    """'Ayuntamiento de Madridejos (Toledo)' -> 'Madridejos'."""
    m = re.match(r"Ayuntamiento de (.+?)(?:\s*\([^)]*\))?\s*$", organismo.strip())
    return m.group(1).strip() if m else None


def a_obra(c: dict, datos: bytes | None) -> dict | None:
    if not datos:
        return None
    pagina = datos.decode("utf-8", "replace")
    pagina = re.sub(r"<script.*?</script>|<style.*?</style>", " ", pagina, flags=re.S)
    texto = _texto(pagina)
    # el texto empieza tras el número de la disposición: "... cuya promotora es X, SL. [2026/8675] La Ley ..."
    nid = re.search(r"\[(\d{4}/\d+)\]", texto)
    cuerpo = texto[nid.end():].strip() if nid else texto
    titulo = _titulo(c["sumario"])
    # el sumario ya dice qué se hace, dónde y quién lo promueve: va delante del texto (que en los informes de
    # impacto ambiental empieza con varios párrafos de leyes)
    desc = _descripcion(titulo)
    # (con punto y coma: "...Villanueva de la Jara 1. Resolución" se tomaría por el comienzo de una lista numerada)
    cuerpo = (f"Proyecto: {desc}; " if desc else "") + titulo + ". " + cuerpo
    pista = _ayuntamiento(c["organismo"])
    ident = re.search(r"(\d{4})_(\d+)\.html$", c["ruta"])
    clave = f"{ident.group(1)}/{ident.group(2)}" if ident else c["ruta"]
    o = boja.ficha(titulo, cuerpo, ident=f"docm:{clave}", fuente="docm", fecha=c["fecha"],
                   enlace=PDF.format(ruta=c["ruta"].replace("/html/", "/pdf/").replace(".html", ".pdf")),
                   organo=c["organismo"], expediente=clave, comunidad=COMUNIDAD, locales=True, pista=pista,
                   titulo_completo=True)
    if o:
        o["titulo"] = _pulir(o["titulo"], desc)
    if o and pista and not o["provincia"]:
        # el anuncio de un ayuntamiento trata de su propio término municipal
        lugar = ubicar(pista)
        if lugar["municipio"] and lugar["comunidad"] == COMUNIDAD:
            o["municipio"], o["provincia"] = lugar["municipio"], lugar["provincia"]
        else:  # nombres repetidos o cortos (Pioz, Fuencaliente): la lista entera del INE, en su provincia
            provincia = re.search(r"\(([^()]+)\)\s*$", c["organismo"])
            ine = municipio_ine(pista, provincia.group(1).strip() if provincia else None, COMUNIDAD)
            if ine:
                o["municipio"], o["provincia"] = ine
    return o


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    dia = hoy - timedelta(days=dias)
    while dia <= hoy:
        if dia.weekday() < 5:  # el DOCM sale de lunes a viernes
            for c in candidatos(dia):
                o = a_obra(c, _leer(ANUNCIO.format(ruta=c["ruta"])))
                if o:
                    obras[o["id"]] = o
                time.sleep(pausa)
        dia += timedelta(days=1)
    return list(obras.values())
