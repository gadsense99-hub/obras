"""Proyectos privados del Boletín Oficial de Navarra (BON).

Cada número tiene su sumario en HTML (bon.navarra.es/es/boletin/-/sumario/AAAA/N, con la cabecera "BOLETÍN Nº 240 -
1 de diciembre de 2026"; un número que no existe da una página sin esa cabecera) ordenado por ámbito ("1. Comunidad
Foral de Navarra", "2. Administración Local de Navarra"), sección ("1.3. Ordenación del Territorio y Urbanismo",
"2.2. Disposiciones y anuncios ordenados por localidad"), localidad (b-denominacion) y anuncio, cuyo texto completo
está en HTML (/es/anuncio/-/texto/AAAA/N/i). En Navarra no hay boletín provincial: publican aquí los ayuntamientos.
Se analizan como el BOJA (obras/boja.py). El texto se corta en la firma: detrás suelen ir las relaciones de bienes
afectados, con nombres de particulares.
"""
from __future__ import annotations

import html
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import boja, docm
from .bocm import _leer
from .bopa import _MESES, _NO, _SI, _texto
from .lugares import municipio_ine
from .texto import quitar_direccion

WEB = "https://bon.navarra.es/es/"
SUMARIO = WEB + "boletin/-/sumario/{anio}/{num}"
COMUNIDAD = "Navarra"
DIAS_ATRAS = 365
_CABECERA = re.compile(r"BOLET[ÍI]N N\S*\s*(\d+)\s*-\s*(\d{1,2}) de (\w+) de (\d{4})")
_PIEZA = re.compile(r'<p class="hd [^"]*\bb-(?P<clase>ambito|seccion|subseccion|denominacion)">\s*(?P<nombre>.*?)\s*</p>|'
                    r'<a href="(?P<url>https://bon\.navarra\.es/es/anuncio/-/texto/(?P<id>\d{4}/\d+/\d+))"[^>]*>'
                    r'\s*(?P<sum>.*?)\s*</a>', re.S)
# promotor aceptado: con forma de sociedad o de organización (lo demás suelen ser familias o personas)
_ORGANIZACION = re.compile(
    r"\b(?:S\.?\s?L\.?(?:\s?U\.?|\s?P\.?)?|S\.?\s?A\.?(?:\s?U\.?)?|S\.?\s?COOP\.?|Cooperativa|Junta|Mancomunidad|"
    r"Asociaci[oó]n|Ayuntamiento|Concejo|Fundaci[oó]n|Comunidad|Consorcio|Federaci[oó]n|Club|Universidad|Gobierno|"
    r"Departamento|Sociedad (?:An[oó]nima|Limitada|Cooperativa|Agraria)|S\.?A\.?T\.?|Parroquia|Arzobispado|"
    r"Obispado|Colegio|Entidad|Empresa|Instituto|Servicio|Confederaci[oó]n|Canal|Iberdrola|Endesa|Naturgy|"
    r"Red El[ée]ctrica|Nasuvinsa|NILSA|Navarra de)\b", re.I)
_SECCION_NO =re.compile(r"Disposiciones Generales|Autoridades|Oposiciones|Justicia|Subvenciones|Contrataci|"
                         r"Personal|Ordenanzas fiscales", re.I)


def _fecha(pagina: str) -> date | None:
    m = _CABECERA.search(pagina)
    if not m or m.group(3).lower() not in _MESES:
        return None
    return date(int(m.group(4)), _MESES.index(m.group(3).lower()) + 1, int(m.group(2)))


def _localidad(nombre: str) -> str:
    """'ANCÍN / ANTZIN' -> 'Ancín'; 'PAMPLONA / IRUÑA' -> 'Pamplona'."""
    nombre = nombre.split("/")[0].strip()
    nombre = " ".join(p.capitalize() for p in nombre.split())
    return re.sub(r"(?<=\s)(De|Del|La|Las|Los|Y|El)\b", lambda m: m.group(1).lower(), nombre)


def candidatos(pagina: str, dia: date) -> list[dict]:
    salida, ambito, seccion, localidad = [], "", "", ""
    for m in _PIEZA.finditer(pagina):
        if m.group("clase"):
            nombre = _texto(m.group("nombre"))
            if m.group("clase") == "ambito":
                ambito, seccion, localidad = nombre, "", ""
            elif m.group("clase") == "seccion":
                seccion, localidad = nombre, ""
            elif m.group("clase") == "denominacion":
                localidad = nombre
            continue
        # el atributo title a veces trae comillas sin escapar y su final se cuela: '...de Cintruénigo"> Aprobación'
        sumario = _texto(html.unescape(m.group("sum").split('">')[-1])).strip(" .")
        if not ambito or _SECCION_NO.search(seccion) or not _SI.search(sumario) or _NO.search(sumario):
            continue
        local = ambito.startswith("2")
        organismo = (("Ayuntamiento de " + _localidad(localidad)) if local and localidad
                     and not re.match(r"(?:MANCOMUNIDAD|CONCEJO|CONSORCIO|AGRUPACI)", localidad) else
                     _localidad(localidad) if localidad else "Gobierno de Navarra")
        salida.append({"organismo": organismo, "seccion": seccion, "sumario": sumario, "id": m.group("id"),
                       "url": m.group("url"), "fecha": dia.isoformat(), "local": local})
    return salida


def _cuerpo(datos: bytes, sumario: str) -> str:
    texto = _texto(re.sub(r"<script.*?</script>|<style.*?</style>", " ", datos.decode("utf-8", "replace"), flags=re.S))
    inicio = texto.find(sumario[:60])
    if inicio >= 0:
        texto = texto[inicio + len(sumario):]
    # firma ("Pamplona, 1 de noviembre de 2026.–La directora del Servicio...") y lo que va detrás (bienes afectados)
    texto = re.split(r"\b\d{4}\.?\s*[–—-]\s*(?:El|La|Los|Las)\s|RELACI[ÓO]N (?:DE|CONCRETA E INDIVIDUALIZADA DE) BIENES|"
                     r"C[oó]digo del anuncio", texto, maxsplit=1)[0]
    return texto.strip(" .")


def a_obra(c: dict, datos: bytes | None) -> dict | None:
    if not datos:
        return None
    sumario = re.sub(r"\.?\s*C[oó]digo de expediente:.*$", "", c["sumario"]).strip(" .")
    sumario = re.sub(r"^INFORMACI[ÓO]N P[ÚU]BLICA\.\s*", "Información pública: ", sumario)
    sumario = sumario[0].upper() + sumario[1:] if sumario else sumario
    cuerpo = _cuerpo(datos, c["sumario"])
    pista = re.sub(r"^Ayuntamiento de ", "", c["organismo"]) if c["local"] else None
    desc = docm._descripcion(sumario)
    if not desc and c["local"]:
        desc = sumario  # los ayuntamientos ya ponen solo lo que se hace: "Aprobación inicial del proyecto de..."
    clave = c["id"].replace("/", "-")
    o = boja.ficha(sumario, (f"Proyecto: {desc}; " if desc else "") + sumario + ". " + cuerpo, ident=f"bon:{clave}",
                   fuente="bon", fecha=c["fecha"], enlace=c["url"], organo=c["organismo"], expediente=clave,
                   comunidad=COMUNIDAD, locales=True, pista=pista, titulo_completo=True)
    if not o:
        return None
    o["titulo"] = re.sub(r":\s*[•—–-]\s*", ": ", docm._pulir(o["titulo"], desc))
    if o["solicitante"] and not _ORGANIZACION.search(o["solicitante"]):
        o["solicitante"] = None  # "Hermanos X Y", "Sociedad X Francisco José y Nekane": familias, no empresas
        if "promovido por" not in o["titulo"]:
            o["titulo"] += " (promovido por un particular)"
    particular = " (promovido por un particular)" if "promovido por un particular" in o["titulo"] else ""
    # el sumario ya dice qué es: se usa tal cual (el texto lo repite peor)
    m = re.match(r"(?:SEGUNDA )?INFORMACI[ÓO]N P[ÚU]BLICA\.\s*(.+)", c["sumario"], re.I)
    licencia = re.match(r"(Solicitud|Concesi[oó]n) de licencia de actividad\.\s*(Modificaci[oó]n\.\s*)?(.+)", sumario, re.I)
    if m:
        o["titulo"] = "Información pública: " + re.sub(r"\.?\s*C[oó]digo de expediente:.*$", "", m.group(1)).strip(" .")
    elif licencia:
        o["titulo"] = ("Licencia de actividad" + (" concedida" if licencia.group(1).lower().startswith("conc") else "")
                       + ": " + licencia.group(3).strip(" .") + (" (modificación)" if licencia.group(2) else "")
                       + particular)
    elif c["local"]:
        o["titulo"] = sumario + particular
    elif re.match(r"[^:]{0,60}:\s*Proyecto\b(?:,| debe)", o["titulo"]):
        return None  # "Proyecto debe ser sometido a evaluación...": no dice qué es
    titular = re.search(r",\s*cuyo titular es (.+?)\s*$", o["titulo"])
    if titular:
        o["titulo"] = o["titulo"][:titular.start()]
        if _ORGANIZACION.search(titular.group(1)):
            o["solicitante"] = titular.group(1).strip(" .")
    if particular or not o["solicitante"]:
        o["titulo"] = quitar_direccion(o["titulo"])  # "en calle Nueva 20": podría ser la casa de un particular
    if not o["municipio"] or o.get("provincia") != "Navarra":
        # "en términos municipales de Los Arcos, Sorlada y Mues"
        sitio = re.search(r"t[ée]rminos? municipal(?:es)? de (.+?)(?=[.;(]|$)", o["titulo"])
        nombres = re.split(r",\s*|\s+y\s+", sitio.group(1)) if sitio else []
        hallados = [ine[0] for ine in (municipio_ine(n.strip(), "Navarra", COMUNIDAD) for n in nombres) if ine]
        if hallados and len(hallados) == len(nombres):
            o["municipio"], o["provincia"] = ", ".join(hallados), "Navarra"
    if pista and (not o["municipio"] or o.get("provincia") != "Navarra"):
        ine = municipio_ine(pista, "Navarra", COMUNIDAD)
        if ine:
            o["municipio"], o["provincia"] = ine
    if o.get("provincia") != "Navarra":
        o["municipio"] = None
    o["provincia"] = "Navarra"  # comunidad uniprovincial
    return o


def _ultimo() -> tuple[int, int]:
    """(año, número) del último boletín, por los enlaces de la portada."""
    datos = _leer(WEB) or b""
    nums = [(int(a), int(n)) for a, n in re.findall(rb"/anuncio/-/texto/(\d{4})/(\d+)/", datos)]
    if not nums:
        hoy = datetime.now(timezone.utc).date()
        return hoy.year, 300
    return max(nums)


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    desde = hoy - timedelta(days=dias)
    anio, num = _ultimo()
    obras, fallos = {}, 0
    while anio >= desde.year:
        if num < 1 or fallos > 80:
            anio, num, fallos = anio - 1, 300, 0  # el año anterior, desde arriba (los que no existen se saltan)
            continue
        datos = _leer(SUMARIO.format(anio=anio, num=num))
        num -= 1
        pagina = datos.decode("utf-8", "replace") if datos else ""
        dia = _fecha(pagina)
        if not dia:
            fallos += 1
            continue
        fallos = 0
        if dia > hoy:
            continue
        if dia < desde:
            break
        for c in candidatos(pagina, dia):
            o = a_obra(c, _leer(c["url"]))
            if o:
                obras[o["id"]] = o
            time.sleep(pausa)
    return [o for o in map(boja.titulo_final, obras.values()) if o]
