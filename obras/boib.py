"""Proyectos privados del Boletín Oficial de las Illes Balears (BOIB).

En Baleares no hay boletines provinciales: en el BOIB publican el Govern, los consells insulares y TODOS los
ayuntamientos. Cada boletín tiene un número interno (https://www.caib.es/eboibfront/es/AAAA/NNNNN/) y la lista de
boletines de cada mes está en .../es/AAAA/mes/M (con los meses contados desde 0: enero = 0). De cada boletín se leen
las secciones «III. Otras disposiciones y actos administrativos» y «V. Anuncios», se eligen las informaciones
públicas y autorizaciones que suelen ser un proyecto concreto (informes de impacto ambiental, plantas solares,
licencias y proyectos en suelo rústico, planes urbanísticos...) y se analiza su texto igual que el BOJA
(obras/boja.py): qué se hace, quién lo promueve (solo empresas: los particulares no se nombran), dónde.
"""
from __future__ import annotations

import html
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import boja, docm
from .bocm import _leer
from .lugares import municipio_ine, ubicar

WEB = "https://www.caib.es/eboibfront/es/"
MES = WEB + "{anio}/mes/{mes}"            # mes contado desde 0
BOLETIN = WEB + "{anio}/{num}/"
COMUNIDAD = "Illes Balears"
DIAS_ATRAS = 365
_MESES = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                       "septiembre", "octubre", "noviembre", "diciembre"], 1)}
_FECHA = re.compile(r"N[úu]m\.\s*\d+\s*-\s*(\d{1,2})\s*/\s*([A-Za-z]+)\s*/\s*(\d{4})")
_SECCION = re.compile(r'href="(/eboibfront/es/\d{4}/\d+/seccion-(?:iii|v)-[^"]+)"')
_ENTRADA = re.compile(r'<h3 class="organisme">(?P<org>.*?)</h3>|<li>\s*<p>(?P<sum>.*?)</p>|'
                      r'rel="bookmark" href="(?P<url>https://www\.caib\.es/eboibfront/es/\d{4}/\d+/\d+/[^"]*)"', re.S)
# Lo que puede ser un proyecto concreto...
_SI = re.compile(r"informaci[oó]n p[uú]blica|autorizaci[oó]n|licencia|proyecto|parque (?:solar|e[oó]lico)|planta|"
                 r"instalaci[oó]n|impacto ambiental|plan (?:especial|parcial)|urbaniza|inter[eé]s (?:general|auton[oó]mico)|"
                 r"declaraci[oó]n de utilidad|actividad", re.I)
# ...y lo que no lo es (o ya no lo será)
_NO = re.compile(r"corrig|correcci[oó]n de errores|notific|emplaza(?!miento (?:en|de la|del)\b)|deneg|archiv|desist|caducidad|extinci[oó]n|"
                 r"extingue|revoca|sancion|requerimiento|subvenci|ayudas?\b|empleo|plazas?\b|oposici|concurso|"
                 r"nombramiento|bolsa|presupuesto|ordenanza|tasas?\b|impuesto|padr[oó]n|cobranza|bienes y derechos|"
                 r"expropia|pliegos|licitaci[oó]n|formalizaci[oó]n|contrato|convenio|delegaci[oó]n|calendario|"
                 r"tarifas?\b|precios? p[uú]blicos?|taxi|vados?\b|terrazas?\b|mercadillo|fiestas?\b|cementerio|"
                 r"carrera profesional|retribu|estrategia|protecci[oó]n civil|inspecci[oó]n|reactivaci[oó]n econ|"
                 r"estatutos|registro de|inventario|conservaci[oó]n de la naturaleza", re.I)


def _texto(fragmento: str) -> str:
    texto = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())
    return re.sub(r"\s+([,.;:)])", r"\1", texto)


def boletines(desde: date, hasta: date) -> list[tuple[int, int]]:
    """(año, número interno) de los boletines publicados entre dos fechas (por meses: se filtran luego por día)."""
    salida, anio, mes = [], desde.year, desde.month
    while (anio, mes) <= (hasta.year, hasta.month):
        datos = _leer(MES.format(anio=anio, mes=mes - 1))
        if datos:
            for n in sorted({int(x) for x in re.findall(rf'href="/eboibfront/es/{anio}/(\d+)/"',
                                                         datos.decode("utf-8", "replace"))}):
                salida.append((anio, n))
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)
    return list(dict.fromkeys(salida))


def _organismo(fragmento: str) -> str:
    """'ADMINISTRACIÓN DE LA COMUNIDAD AUTÓNOMA<strong>CONSEJERÍA DEL MAR</strong>' -> 'Consejería del Mar'."""
    fuerte = re.search(r"<strong>(.*?)</strong>", fragmento, re.S)
    nombre = _texto(fuerte.group(1) if fuerte else fragmento)
    if nombre.isupper():
        nombre = " ".join(p.capitalize() for p in nombre.split())
        nombre = re.sub(r"(?<=\s)(De|Del|La|Las|Los|Y|I|El|En|Para|Sa|Ses|Es|Des)\b", lambda m: m.group(1).lower(), nombre)
    return nombre


def candidatos(anio: int, num: int, desde: date, hasta: date) -> list[dict]:
    """Anuncios de un boletín que pueden ser un proyecto concreto (vacío si es de fuera de las fechas)."""
    datos = _leer(BOLETIN.format(anio=anio, num=num))
    if not datos:
        return []
    pagina = datos.decode("utf-8", "replace")
    f = _FECHA.search(pagina)
    if not f or f.group(2).lower() not in _MESES:
        return []
    dia = date(int(f.group(3)), _MESES[f.group(2).lower()], int(f.group(1)))
    if not desde <= dia <= hasta:
        return []
    salida = []
    for ruta in dict.fromkeys(_SECCION.findall(pagina)):
        seccion = _leer("https://www.caib.es" + ruta)
        if not seccion:
            continue
        organismo, actual = "", None
        for m in _ENTRADA.finditer(re.sub(r"<script.*?</script>", " ", seccion.decode("utf-8", "replace"), flags=re.S)):
            if m.group("org") is not None:
                organismo = _organismo(m.group("org"))
            elif m.group("sum") is not None:
                actual = {"organismo": organismo, "sumario": _texto(m.group("sum")), "url": None,
                          "fecha": dia.isoformat()}
                salida.append(actual)
            elif m.group("url") and actual and not actual["url"]:
                actual["url"] = m.group("url")
    return [e for e in salida if e["url"] and _SI.search(e["sumario"]) and not _NO.search(e["sumario"])]


def _cuerpo(datos: bytes) -> str:
    texto = _texto(re.sub(r"<script.*?</script>|<style.*?</style>", " ", datos.decode("utf-8", "replace"), flags=re.S))
    texto = texto.split("de la disposición: Versión PDF", 1)[-1]
    texto = texto.split("Esta versión HTML se muestra", 1)[0]
    return re.sub(r"^\s*Texto\s+", "", texto).strip()


def _ayuntamiento(organismo: str) -> str | None:
    """'Ayuntamiento de Sant Josep de sa Talaia' -> 'Sant Josep de sa Talaia'."""
    m = re.match(r"Ayuntamiento de (.+?)\s*$", organismo.strip(), re.I)
    return m.group(1).strip() if m else None


# Acuerdos de las comisiones insulares de urbanismo: varios expedientes en un anuncio, cada uno en forma de ficha
# ("EXPEDIENTE: 1507763Q PROMOTOR: X, SL ASUNTO: proyecto de ... EMPLAZAMIENTO: POLÍGONO 6, PARCELA 407 MUNICIPIO: ALCÚDIA")
_BLOQUE = re.compile(r"EXPEDIENTE\s*:\s*(?P<exp>\S+)\s+(?:PROMOTOR(?:A)?\s*:\s*(?P<prom>.+?)\s+)?ASUNTO\s*:\s*"
                     r"(?P<asunto>.+?)\s+EMPLAZAMIENTO\s*:\s*(?P<donde>.+?)\s+MUNICIPIO\s*:\s*"
                     r"(?P<muni>[A-ZÁÉÍÓÚÑÀÈÒÏÜÇ' -]+?)(?=\s+[A-ZÁÉÍÓÚ]?[a-záéíóúñ]|\s+[A-Z]{3,}\s*:|\s*$)", re.S)


def _abreviaturas(texto: str) -> str:
    """'pol. 34, parc. 45' -> 'polígono 34, parcela 45' (para que se pueda quitar del título)."""
    texto = re.sub(r"\bpol\.\s*(?=\d)", "polígono ", texto, flags=re.I)
    return re.sub(r"\bparcs?\.\s*(?=\d)", "parcela ", texto, flags=re.I)


def _varias(c: dict, cuerpo: str, clave: str) -> list[dict]:
    salida = []
    for i, b in enumerate(_BLOQUE.finditer(cuerpo), 1):
        asunto = re.sub(r"^(?:el |la )?", "", b.group("asunto").strip(" .,"))
        asunto = asunto[0].upper() + asunto[1:]
        muni = b.group("muni").strip().title()
        texto = (f"Proyecto: {asunto}, en el término municipal de {muni}. "
                 + (f"Promotor: {b.group('prom')}. " if b.group("prom") else ""))
        o = boja.ficha(f"Declaración de interés general: {asunto}", texto, ident=f"boib:{clave}-{i}",
                       fuente="boib", fecha=c["fecha"], enlace=c["url"], organo=c["organismo"],
                       expediente=b.group("exp"), comunidad=COMUNIDAD, locales=True, titulo_completo=True)
        if o:
            ine = municipio_ine(muni, "Illes Balears", COMUNIDAD)
            if ine:
                o["municipio"], o["provincia"] = ine
            o["provincia"] = o["provincia"] or "Illes Balears"
            salida.append(o)
    return salida


def a_obras(c: dict, datos: bytes | None) -> list[dict]:
    """Un anuncio -> sus fichas (normalmente una; los acuerdos de las comisiones insulares traen varias)."""
    if not datos:
        return []
    cuerpo = _abreviaturas(_cuerpo(datos))
    ident = re.search(r"/(\d{4})/\d+/(\d+)/", c["url"])
    clave = f"{ident.group(1)}/{ident.group(2)}" if ident else c["url"]
    if len(_BLOQUE.findall(cuerpo)) >= 1 and re.search(r"inter[eé]s general|acuerdos", c["sumario"], re.I):
        return _varias(c, cuerpo, clave)
    o = a_obra(c, cuerpo, clave)
    return [o] if o else []


def _limpiar_titulo(titulo: str) -> str:
    """Restos de redacción: 'T.M. de Manacor (Exp. 174a/2025)', 'Básico y de ejecución de...' (sin 'Proyecto')."""
    titulo = re.sub(r",?\s*\(\s*exp(?:te)?\.?\s*[^)]*\)", "", titulo, flags=re.I)
    titulo = re.sub(r",?\s*(?:del\s+)?T\.?\s?M\.?\s+de\s+[^,.;()]+", "", titulo)
    titulo = re.sub(r"(: |^)(B[aá]sico|De ejecuci[oó]n)\b", lambda m: m.group(1) + "Proyecto " + m.group(2).lower(),
                    titulo)
    return titulo.strip(" ,.;")


def a_obra(c: dict, cuerpo: str, clave: str) -> dict | None:
    # "Información pública del expediente 2026/614021 relativa al proyecto de «X», en..." -> "Información pública: «X», en..."
    sumario = re.sub(r"^(Informaci[oó]n p[uú]blica) del expediente \S+ relativa (?:al proyecto de|a la actuaci[oó]n|al)\s*",
                     r"\1: ", _abreviaturas(c["sumario"]))
    pista = _ayuntamiento(c["organismo"])
    # el sumario ya dice qué se hace y dónde: va delante del texto (que suele empezar con párrafos de leyes)
    desc = docm._descripcion(sumario)
    o = boja.ficha(sumario, (f"Proyecto: {desc}; " if desc else "") + sumario + ". " + cuerpo, ident=f"boib:{clave}",
                   fuente="boib", fecha=c["fecha"], enlace=c["url"],
                   organo=c["organismo"] or "Govern de les Illes Balears", expediente=clave, comunidad=COMUNIDAD,
                   locales=True, pista=pista, titulo_completo=True)
    if o:
        o["titulo"] = _limpiar_titulo(docm._pulir(o["titulo"], desc))
    if o and pista and not o["municipio"]:
        # el anuncio de un ayuntamiento trata de su propio término municipal
        lugar = ubicar(pista)
        if lugar["municipio"] and lugar["comunidad"] == COMUNIDAD:
            o["municipio"], o["provincia"] = lugar["municipio"], lugar["provincia"]
        else:
            ine = municipio_ine(pista, "Illes Balears", COMUNIDAD)
            if ine:
                o["municipio"], o["provincia"] = ine
    if o and not o["provincia"]:
        o["provincia"] = "Illes Balears"  # comunidad uniprovincial
    return o


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    desde = hoy - timedelta(days=dias)
    obras = {}
    for anio, num in boletines(desde, hoy):
        for c in candidatos(anio, num, desde, hoy):
            for o in a_obras(c, _leer(c["url"])):
                obras[o["id"]] = o
            time.sleep(pausa)
    return [o for o in map(boja.titulo_final, obras.values()) if o]
