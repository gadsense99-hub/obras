"""Proyectos del Boletín Oficial del Territorio Histórico de Álava (BOTHA, Diputación Foral de Álava).

Aquí publican la Diputación y los ayuntamientos alaveses (licencias de actividad, planes, proyectos de urbanización,
suelo no urbanizable...). El sumario de cada día es una página HTML (Inicio/SGBO5001.aspx?FechaBotha=DD/MM/AAAA; un
día sin boletín da "nº  del lunes, 1 de enero de 0001") con, de cada anuncio, la cabecera del organismo
(titulo_bloque_resultados), su resumen en euskera y en castellano y el enlace al texto (Busquedas/Resultado.aspx?
File=Boletines/AAAA/NNN/AAAA_NNN_NNNNN_C.xml, _C = castellano). El texto en castellano va primero y acaba en la firma:
después viene en euskera. Se analiza como el BOJA (obras/boja.py), con los filtros del BOPA.
"""
from __future__ import annotations

import html
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import boja, bopa, docm
from .bocm import _leer
from .lugares import municipio_ine
from .texto import nombre_organismo, quitar_direccion

WEB = "https://www.araba.eus/botha/"
SUMARIO = WEB + "Inicio/SGBO5001.aspx?FechaBotha={d:%d/%m/%Y}"
COMUNIDAD = "País Vasco"
PROVINCIA = "Álava"
DIAS_ATRAS = 365
_MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
          "noviembre", "diciembre"]
_PIEZA = re.compile(r"class='titulo_bloque_resultados'[^>]*>(?P<org>.*?)</div>|"
                    r"<a id=\"\w+_Hyperlink1\" href=\"\.\./(?P<url>Busquedas/Resultado\.aspx\?File=Boletines/"
                    r"(?P<cod>\d{4}/\d+/\d{4}_\d+_\d+)_C\.xml)[^\"]*\"[^>]*>(?P<sum>.*?)</a>", re.S)
# la firma: "Vitoria-Gasteiz, 16 de noviembre de 2026", "En Llodio, a 3 de diciembre de 2026"
_FIRMA = re.compile(r"\b(?:En )?[A-ZÁÉÍÓÚ][\w-]+(?: [\w-]+){0,3},? (?:a )?\d{1,2} de (?:" + "|".join(_MESES)
                    + r") de \d{4}\b")


def candidatos(pagina: str, dia: date) -> list[dict]:
    salida, organismo = [], ""
    for m in _PIEZA.finditer(pagina):
        if m.group("org") is not None:
            organismo = bopa._texto(m.group("org"))
            continue
        sumario = bopa._texto(m.group("sum")).strip(" .")
        if bopa._SI.search(sumario) and not bopa._NO.search(sumario):
            salida.append({"organismo": organismo, "sumario": sumario, "cod": m.group("cod").replace("/", "-"),
                           "url": WEB + html.unescape(m.group("url")), "fecha": dia.isoformat()})
    return salida


def _cuerpo(datos: bytes, sumario: str) -> str:
    texto = bopa._texto(re.sub(r"<script.*?</script>|<style.*?</style>", " ", datos.decode("utf-8", "replace"),
                               flags=re.S))
    inicio = texto.find(sumario[:60])
    if inicio >= 0:
        texto = texto[inicio + len(sumario):]
    firma = _FIRMA.search(texto)
    return (texto[:firma.start()] if firma else texto[:4000]).strip(" .")


def _ayuntamiento(organismo: str) -> str | None:
    m = re.match(r"(?:Ayuntamiento|Junta Administrativa|Concejo) de ([^()]+?)\s*(?:\(.*)?$", organismo.strip(), re.I)
    if not m:
        return None
    r = municipio_ine(m.group(1).strip().title(), PROVINCIA, COMUNIDAD)
    return r[0] if r else None


def pulir(o: dict, desc: str | None = None) -> None:
    """Arreglos de título, promotor y municipio comunes al BOTHA y al BOG."""
    t = re.sub(r":\s*[•—–-]\s*", ": ", docm._pulir(o["titulo"], desc))
    t = re.sub(r"^([^:]{3,40}: )(?:Y|E) (?:el|la|los|las) ", r"\1", t)  # "Información pública: Y el estudio de..."
    from . import bocyl, empresas
    # "Promovido por Iván X Y consistente en...", "promovido por Aurelio y Joaquín X": personas -> un particular
    m = re.search(r"\b[Pp]romovid[oa]s? por (?:D\.ª?|Dña\.|[Dd]on|[Dd]oña)?\s*(?P<p>[^()]+?)"
                  r"(?=,? (?:consistente en|para) |\s*\(|$)", t)
    if m and not (empresas.es_empresa(m.group("p")) or bocyl.es_organizacion(m.group("p"))
                  or re.match(r"(?:el|la|los|las) ", m.group("p"))):
        t = t[:m.start()] + ("Promovido" if t[m.start()] == "P" else "promovido") + " por un particular" + t[m.end():]
    # "Promovido por X, consistente en la construcción de una perrera" -> "Construcción de una perrera (...)"
    m = re.match(r"^(?:[^:]{3,40}: )?Promovid[oa] por (?P<p>.+?),? consistente en (?:la |el |los |las )?(?P<q>.{10,})$", t)
    if m:
        t = m.group("q")[0].upper() + m.group("q")[1:] + (" (promovido por un particular)" if m.group("p") == "un particular" else "")
    # "redactado por el Ingeniero Técnico Agrícola, Javier X Y" -> sin el nombre
    t = re.sub(r"(redactad[oa]s? por (?:el|la) [^,]{3,60}?),\s*[A-ZÁÉÍÓÚ][\wáéíóúñ]+(?:\s+(?:de\s+)?[A-ZÁÉÍÓÚ][\wáéíóúñ-]*){1,4}",
               r"\1", t)
    # "Anuncio: Promovido por Bodegas X, SL, para ejecutar una canalización" -> "Ejecutar una canalización (Bodegas X, SL)"
    m = re.match(r"^(?:[^:]{3,40}: )?Promovid[oa] por (?:el |la )?(?P<p>.+?),? para (?:la |el |los |las )?(?P<q>.{10,})$", t)
    if m:
        t = m.group("q")[0].upper() + m.group("q")[1:]
    t = re.sub(r"^([^:]{3,40}: )(.)", lambda x: x.group(1) + x.group(2).upper(), t)
    # restos de un apellido partido por el PDF: "redactado por un técnico tibel Uranga (Tinko...)" -> sin ellos
    t = re.sub(r"(por un técnico|por (?:el|la) [^,(]{3,40}?)\s+[a-záéíóúñ]{2,10}\s+[A-ZÁÉÍÓÚ][\wáéíóúñ-]+(?=\s*\(|[,.]|$)",
               r"\1", t)
    # código de explotación ganadera (REGA) o de instalación: señala la finca de alguien
    t = re.sub(r"\s*,?\s*(?:con )?(?:n\.?\s?º|número|código(?: REGA)?|REGA)\s*[A-Z]{0,2}\s?\d[\d.]{9,}\b", "", t)
    o["titulo"] = t[0].upper() + t[1:]
    if o.get("solicitante"):
        # "Diputación Foral de Gipuzkoa como beneficiario de las mismas" -> sin la cola
        o["solicitante"] = re.sub(r"\s+(?:como|en calidad de|en su condición de) .*$", "", o["solicitante"])
        # "Jambo Renovables, SLU. * Proyecto", "Ekian Berri, AIE, en suelo no urbanizable de..." -> solo la empresa
        o["solicitante"] = re.sub(r"(\b(?:S\.?L\.?U?|S\.?A\.?U?|AIE|S\. ?Coop))\.?(?:[\s,.*].*)?$", r"\1",
                                  o["solicitante"]).strip(" ,*")
        o["solicitante"] = re.sub(r"(?<=\w)\.$", lambda x: x.group(0) if re.search(r"\b\w\.\w\.$", o["solicitante"])
                                  else "", o["solicitante"])  # "S.L." sí; "Proyecto." no
    from . import bocyl, empresas
    if (not o.get("solicitante") or re.search(r"comunidad de (?:propietarios|vecinos)", o["solicitante"], re.I)
            or not (empresas.es_empresa(o["solicitante"]) or bocyl.es_organizacion(o["solicitante"]))):
        # sin empresa conocida ("Comunidad de propietarios"), la calle y el número podrían ser una casa
        o["titulo"] = quitar_direccion(o["titulo"])
        # sin la palabra calle: "Sustitución del edificio de Mandabide número 9 (Villa X)" -> "... del edificio (Villa X)"
        o["titulo"] = re.sub(r"\s+(?:de|en) [A-ZÁÉÍÓÚ][\wáéíóúñ-]+(?: [A-ZÁÉÍÓÚ][\wáéíóúñ-]+){0,2},? (?:número|nº|n\.º) \d+\w?\b",
                             "", o["titulo"])
    if o.get("municipio"):
        o["municipio"] = re.sub(r",?\s*(?:Territorio Hist[oó]rico de )?(?:[ÁA]lava|Gipuzkoa|Bizkaia)$", "", o["municipio"]).strip(" ,") or None


def a_obra(c: dict, datos: bytes | None) -> dict | None:
    if not datos:
        return None
    sumario = re.sub(r"\.?\s*Exptes?\.?\s.*$", "", c["sumario"]).strip(" .")
    sumario = sumario[0].upper() + sumario[1:] if sumario else sumario
    cuerpo = _cuerpo(datos, c["sumario"])
    # "Orden Foral (Departamento de...)", "Decreto Foral...": son de la Diputación
    organo = re.sub(r"^(?:Orden|Decreto) Foral\b", "Diputación Foral de Álava", c["organismo"].strip())
    # "AYUNTAMIENTO DE VITORIA-GASTEIZ (Departamento de...)": las mayúsculas, solo en la parte de antes del paréntesis
    partes = re.match(r"^([^()]+?)(\s*\(.*\))?$", organo)
    if partes:
        organo = nombre_organismo(partes.group(1)) + (partes.group(2) or "")
    organo = re.sub(r"^Departamento \((Departamento [^)]+)\)$", r"Diputación Foral de Álava (\1)", organo)
    organo = organo or "Diputación Foral de Álava"
    pista = _ayuntamiento(organo)
    desc = docm._descripcion(sumario)
    o = boja.ficha(sumario, (f"Proyecto: {desc}; " if desc else "") + sumario + ". " + cuerpo,
                   ident=f"botha:{c['cod']}", fuente="botha", fecha=c["fecha"], enlace=c["url"], organo=organo,
                   expediente=c["cod"], comunidad=COMUNIDAD, locales=True, pista=pista, titulo_completo=True)
    if not o:
        return None
    pulir(o, desc)
    if o.get("provincia") != PROVINCIA:
        o["municipio"] = None
    if not o.get("municipio") and pista:
        o["municipio"] = pista
    o["provincia"] = PROVINCIA
    return o


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    for n in range(dias + 1):
        dia = hoy - timedelta(days=n)
        if dia.weekday() >= 5:
            continue  # lunes, miércoles y viernes (y algún extraordinario entre semana)
        datos = _leer(SUMARIO.format(d=dia))
        if not datos:
            continue
        pagina = datos.decode("utf-8", "replace")
        if not re.search(rf"Sumario del Bolet[ií]n n\S*\s*\d+ del \w+, {dia.day} de {_MESES[dia.month - 1]} de {dia.year}",
                         pagina):
            continue
        for c in candidatos(pagina, dia):
            o = a_obra(c, _leer(c["url"]))
            if o:
                obras[o["id"]] = o
            time.sleep(pausa)
    return [o for o in map(boja.titulo_final, obras.values()) if o]
