"""Proyectos privados y licencias de actividad del Boletín Oficial de la Comunidad de Madrid (BOCM).

El BOCM publica cada día su sumario en XML (https://www.bocm.es/boletin/CM_Boletin_BOCM/AAAA/MM/DD/...xml)
y cada anuncio con su texto completo. Del sumario se eligen por su etiqueta los anuncios que suelen ser un
proyecto concreto (licencias de actividad de los ayuntamientos, autorizaciones de instalaciones eléctricas y
fotovoltaicas, evaluaciones de impacto ambiental, autorizaciones ambientales integradas, proyectos de
urbanización, planes parciales y especiales...). Después se lee su texto y se analiza igual que el BOJA
(obras/boja.py): qué se va a hacer, quién lo promueve (solo empresas: los particulares no se nombran), dónde.
"""
from __future__ import annotations

import os
import re
import ssl
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

from . import boja, bocyl

SUMARIO = "https://www.bocm.es/boletin/CM_Boletin_BOCM/{a}/{m:02d}/{d:02d}/BOCM-{a}{m:02d}{d:02d}1.xml"
COMUNIDAD = "Madrid"
DIAS_ATRAS = 365
# Etiquetas del sumario que suelen ser un proyecto concreto
_ETIQUETA = re.compile(
    r"\b(Licencias?\.?\s.*Licencia actividad|Licencia actividad|Autorizaci[oó]n instalaci[oó]n (?:el[eé]ctrica|fotovoltaica)|"
    r"Impacto [Aa]mbiental|Autorizaci[oó]n ambiental integrada|Autorizaci[oó]n administrativa|"
    r"Proyecto urbanizaci[oó]n|Proyecto urban[ií]stico|Plan parcial|Plan especial(?! infraestructuras)|"
    r"Plan sectorizaci[oó]n|Iniciativa urban[ií]stic[ao]|Calificaci[oó]n urban[ií]stica)\b")


# Certificados intermedios públicos que algunas webs oficiales no envían (p. ej. el BOP de Ciudad Real):
# Windows los completa solo, pero el Linux de GitHub no. Se añaden a los de siempre; la comprobación sigue entera.
_CONTEXTO = ssl.create_default_context()
_CONTEXTO.load_verify_locations(cafile=os.path.join(os.path.dirname(__file__), "datos", "intermedios.pem"))


def _leer(url: str, intentos: int = 4) -> bytes | None:
    for i in range(intentos):
        try:
            peticion = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (buscador de obras)"})
            with urllib.request.urlopen(peticion, timeout=120, context=_CONTEXTO) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:  # festivo (no hay boletín) o anuncio retirado
                return None
            if i == intentos - 1:
                raise
            time.sleep(10 * (i + 1))
        except Exception:
            if i == intentos - 1:
                raise
            time.sleep(10 * (i + 1))
    return None


def _xml(datos: bytes | None):
    try:
        return ET.fromstring(datos) if datos and datos.lstrip()[:1] == b"<" else None
    except ET.ParseError:
        return None


def candidatos(dia: date) -> list[dict]:
    """Anuncios de un día cuya etiqueta promete un proyecto concreto (vacío si ese día no hubo boletín)."""
    raiz = _xml(_leer(SUMARIO.format(a=dia.year, m=dia.month, d=dia.day)))
    if raiz is None or raiz.findtext("metadatos/fecha_publicacion") != dia.strftime("%Y/%m/%d"):
        return []
    elegidos = []
    for seccion in raiz.iter("seccion"):
        for organismo in seccion.iter("organismo"):
            for d in organismo.iter("disposicion"):
                titulo = " ".join((d.findtext("titulo") or "").split())
                etiqueta = titulo.split("–")[0] if not titulo.startswith("–") else titulo
                if _ETIQUETA.search(etiqueta) and d.findtext("url_xml"):
                    elegidos.append({"id": d.findtext("identificador"), "xml": d.findtext("url_xml"),
                                     "html": d.findtext("url_html"), "organismo": organismo.get("nombre") or "",
                                     "seccion": seccion.get("nombre") or "", "fecha": dia.isoformat()})
    return elegidos


def _ayuntamiento(organismo: str, seccion: str) -> str | None:
    """En la sección III (Administración Local) el organismo es el municipio: 'ALCALÁ DE HENARES'."""
    if not seccion.strip().startswith("III") or not organismo or re.search(r"MANCOMUNIDAD|CONSORCIO", organismo):
        return None
    return organismo.title().replace(" De ", " de ").replace(" Del ", " del ").replace(" La ", " la ") \
        .replace(" Los ", " los ").replace(" Las ", " las ").replace(" El ", " el ").replace(" Y ", " y ")


def a_obra(c: dict, datos: bytes | None) -> dict | None:
    raiz = _xml(datos)
    if raiz is None:
        return None
    titulo = " ".join((raiz.findtext("metadatos/titulo") or "").split())
    sumario = titulo.split("–", 1)[1].strip() if "–" in titulo else titulo
    cuerpo = " ".join((raiz.findtext("texto") or "").split())
    # el texto repite la cabecera (sección, organismo, número): se empieza en el propio anuncio
    if sumario[:60] and sumario[:60] in cuerpo:
        cuerpo = cuerpo[cuerpo.index(sumario[:60]):]
    # Administración local: el título es solo una etiqueta («El Álamo. Urbanismo. Proyecto urbanización»)
    etiqueta = len(sumario) < 150 and re.match(r"^[^.]{2,60}\.\s+(?:[^.]{2,80}\.\s+)*[^.]{2,80}$", sumario)
    if etiqueta and cuerpo.startswith(sumario):
        cuerpo = cuerpo[len(sumario):].strip()
    organo = " ".join((raiz.findtext("metadatos/departamento") or c.get("organismo") or "").split()).title()
    pista = _ayuntamiento(c["organismo"], c["seccion"])
    if pista:
        organo = f"Ayuntamiento de {pista}"
    o = boja.ficha(sumario, cuerpo, ident=f"bocm:{c['id']}", fuente="bocm", fecha=c["fecha"],
                   enlace=c["html"] or c["xml"], organo=organo, expediente=c["id"], comunidad=COMUNIDAD,
                   locales=True, pista=pista)
    if o and re.search(r"\b(?:celebraci[oó]n|evento|espect[aá]culo|concierto|feria|estructuras temporales)\b",
                         o["titulo"], re.I):
        return None  # actos temporales, no obras
    if o and re.search(r"se ha detectado (?:un )?error|rectificaci[oó]n de(?:l)? error|correcci[oó]n de errores",
                       cuerpo[:700], re.I):
        return None  # corrección de una errata de un anuncio anterior, no un proyecto nuevo
    if o and re.search(r"para (?:la parcela|el edificio|el inmueble|la finca|los edificios|las parcelas)$", o["titulo"]):
        # "Plan Especial para el edificio": falta el sitio. Con empresa detrás, la dirección; si no, solo el distrito
        sitio = re.search(r"para (?:la parcela|el edificio|el inmueble|la finca|los edificios|las parcelas)\s+"
                          r"(?:situad[oa]s? |sit[oa]s? |ubicad[oa]s? )?en (.{4,120}?),\s*(Distrito de [^,.;]+)", cuerpo)
        if sitio:
            o["titulo"] += f" en {sitio.group(1)} ({sitio.group(2)})" if o["solicitante"] else f" ({sitio.group(2)})"
    if o and etiqueta and o["titulo"].startswith(sumario[:30]):
        # Sin descripción mejor: la etiqueta («Proyecto urbanización») y la primera frase del anuncio
        resto = _FORMULA.sub("", cuerpo, count=1)
        if resto != cuerpo and len(resto) > 20:
            resto = resto[0].upper() + resto[1:]
        else:
            resto = cuerpo
        primera = boja._frase(resto, 220)
        persona = bocyl._PERSONA.search(primera) or boja._DNI.search(primera)
        if persona:
            primera = primera[:persona.start()].rsplit(",", 1)[0]
        if primera.count("“") > primera.count("”") or primera.count("«") > primera.count("»"):
            primera = re.sub(r"\s*\S*[“«][^“«]*$", "", primera)  # comillas abiertas que se cortaron
        tipo = sumario.rsplit(". ", 1)[-1]
        o["titulo"] = f"{tipo}: {primera}" if len(primera) > 30 else sumario
    return o


# "Por acuerdo de la Junta de Gobierno Local ... de fecha X, se ha aprobado inicialmente el ..." -> lo que se aprueba
_FORMULA = re.compile(
    r"^(?:Por (?:el|medio del) presente(?: anuncio| edicto)?,? se hace p[uú]blico que\s+)?"
    r"(?:Aprobad[oa]s? (?:inicial|definitiv|provisional)\w* por [^,]{0,160},\s*(?:(?:el|la|los|las) )?(?=[A-ZÁÉÍÓÚ])|"
    r"(?:Por (?:acuerdo|resoluci[oó]n|decreto)\b|Por (?:el|la) (?:Ayuntamiento |Junta |Alcald[ií]a|Pleno|Concejal)|"
    r"(?:El|La) (?:Pleno|Junta de Gobierno|Alcald[ií]a|Ayuntamiento)\b|Mediante (?:acuerdo|resoluci[oó]n|decreto)\b)"
    # sin pasar de la primera frase, salvo los puntos de "Excmo.", "Sr." o "Primero.-"
    r"(?:[^.]|\.(?=[-.])|(?<=\.)\.|(?<=\bExcmo)\.|(?<=\bIlmo)\.|(?<=\bSr)\.){0,320}?\b(?:"
    # "se ordena el nuevo trámite de información pública del expediente 766/2023 de", "Primero..Someter a ... el"
    r"(?:se )?(?:orden\w*|somet\w*|(?:han |ha )?adoptad[oa]s?[^:]{0,60}:\s*Primero\.*\s*Someter)"
    r"(?: el nuevo)?(?: a)?(?: tr[aá]mite de)? informaci[oó]n p[uú]blica(?: del expediente [\w/.-]+ de)?|"
    r"(?:acord[oóa]\w*\s+)?aprob[oóa]\w*|acord[oóa]\w*(?!\s+aprob)|adoptado (?:el )?acuerdo de aprobaci[oó]n)"
    r"(?:\s+(?:inicial|definitiv|provisional)\w*)?\s*(?:,\s*)?(?:(?:de |del |el |la |los |las )(?:documento (?:de |del ))?)?)",
    re.I)


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    dia = hoy - timedelta(days=dias)
    while dia <= hoy:
        if dia.weekday() < 6:  # el BOCM sale de lunes a sábado
            for c in candidatos(dia):
                o = a_obra(c, _leer(c["xml"]))
                if o:
                    obras[o["id"]] = o
                time.sleep(pausa)
        dia += timedelta(days=1)
    return list(obras.values())
