"""Proyectos privados del Boletín Oficial de Cantabria (BOC).

La lista de boletines de cada mes es un JSON (busquedaBoletines.do?mes=M&year=AAAA) y el sumario de cada uno una página
HTML (verBoletin.do?idBolOrd=ID) con secciones, organismos y, de cada anuncio, un resumen y su PDF. El texto completo
solo está en PDF (el recolector no usa librerías externas), pero el resumen ya dice qué se hace y dónde:
"Información pública del expediente de solicitud de autorización para reforma y cambio de uso de tres cabañas pasiegas de
Los Pandos, en el municipio de San Pedro del Romeral". Se lee la sección «7. Otros anuncios» (Urbanismo, Medio
Ambiente y Energía, Varios; no «Particulares» ni «Estatutos»). En Cantabria no hay boletín provincial: publican
también todos los ayuntamientos. Sin texto no hay promotor: los anuncios de la Comisión Regional de Urbanismo son
casi siempre de particulares.
"""
from __future__ import annotations

import html
import json
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import boja, docm
from .bocm import _leer
from .lugares import municipio_ine
from .texto import quitar_direccion

WEB = "https://boc.cantabria.es/boces/"
MES = WEB + "busquedaBoletines.do?mes={mes}&year={anio}"
BOLETIN = WEB + "verBoletin.do?idBolOrd={id}"
COMUNIDAD = "Cantabria"
DIAS_ATRAS = 365
_PIEZA = re.compile(r'<span class="titulo2[^"]*">(?P<sec>.*?)</span>|<span class="spanH5">(?P<sub>.*?)</span>|'
                    r'<span class="spanH4">(?P<org>.*?)</span>|<span class="spanH6">(?P<org2>.*?)</span>|'
                    r'<p>(?P<sum>.*?)</p>|href="(?P<url>verAnuncioAction\.do\?idAnuBlob=\d+)"[^>]*>PDF \((?P<cve>BOC-\d{4}-\d+)',
                    re.S)
_SUBSECCION_NO = re.compile(r"Estatutos|Particulares", re.I)
_SI = re.compile(r"informaci[oó]n p[uú]blica|autorizaci[oó]n|licencia|proyecto|parque (?:solar|e[oó]lico)|planta|"
                 r"instalaci[oó]n|impacto ambiental|plan (?:especial|parcial)|urbaniza|estudio de detalle|"
                 r"inter[eé]s (?:general|regional)|declaraci[oó]n de utilidad|actividad|construcci[oó]n|"
                 r"cambio de uso|ampliaci[oó]n|legalizaci[oó]n|rehabilitaci[oó]n", re.I)
_NO = re.compile(r"corrig|correcci[oó]n de errores|notific|emplaza(?!miento (?:en|de la|del)\b)|deneg|archiv|desist|"
                 r"caducidad|extinci[oó]n|extingue|revoca|sancion|requerimiento|subvenci|ayudas?\b|empleo|plazas?\b|"
                 r"oposici|concurso|nombramiento|bolsa|presupuesto|ordenanza|tasas?\b|impuesto|padr[oó]n|cobranza|"
                 r"bienes y derechos|expropia|pliegos|licitaci[oó]n|formalizaci[oó]n|contrato|convenio|delegaci[oó]n|"
                 r"calendario|tarifas?\b|precios? p[uú]blicos?|taxi|vados?\b|terrazas?\b|fiestas?\b|cementerio|"
                 r"retribu|estrategia|protecci[oó]n civil|inspecci[oó]n|estatutos|registro de|inventario|"
                 r"desafectaci[oó]n|matrimonio|caza|pesca|coto|montes? de utilidad|aprovechamientos? (?:de pastos|"
                 r"forestal|madera)|primera ocupaci[oó]n|abandon|ruina|orden de ejecuci[oó]n|consulta p[uú]blica|"
                 r"decreto|orden \w+/\d+", re.I)


def _texto(fragmento: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())


def boletines(desde: date, hasta: date) -> list[tuple[int, date]]:
    """(id interno, fecha) de los boletines ordinarios y extraordinarios entre dos fechas."""
    salida, anio, mes = [], desde.year, desde.month
    while (anio, mes) <= (hasta.year, hasta.month):
        datos = _leer(MES.format(anio=anio, mes=mes))
        try:
            lista = json.loads(datos.decode("utf-8", "replace")) if datos else []
        except ValueError:
            lista = []
        for b in lista:
            dia = datetime.fromtimestamp(b["fecBolMilis"] / 1000, timezone(timedelta(hours=1))).date()
            # los extraordinarios (tipoBol 1/3) se abren con otra dirección y casi nunca traen proyectos
            if b.get("tipoBol") == 0 and desde <= dia <= hasta:
                salida.append((b["id"], dia))
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)
    return salida


def candidatos(pagina: str, dia: date) -> list[dict]:
    """Anuncios de la sección 7 de un sumario que pueden ser un proyecto concreto."""
    salida, seccion, sub, organismo, actual = [], "", "", "", None
    for m in _PIEZA.finditer(pagina):
        if m.group("sec") is not None:
            seccion, sub, organismo = _texto(m.group("sec")), "", ""
        elif m.group("sub") is not None:
            sub = _texto(m.group("sub"))
        elif m.group("org") is not None:
            organismo = _texto(m.group("org"))
        elif m.group("sum") is not None:
            actual = None
            if seccion.startswith("7.") and not _SUBSECCION_NO.search(sub):
                actual = {"organismo": organismo, "seccion": sub, "sumario": _texto(m.group("sum")),
                          "url": None, "cve": None, "fecha": dia.isoformat()}
                salida.append(actual)
        elif m.group("url") and actual and not actual["url"]:
            actual["url"], actual["cve"] = WEB + m.group("url"), m.group("cve")
    return [e for e in salida
            if e["url"] and _SI.search(e["sumario"]) and not _NO.search(e["sumario"])]


def _ayuntamiento(organismo: str) -> str | None:
    m = re.match(r"Ayuntamiento de (.+?)\s*$", organismo.strip(), re.I)
    return m.group(1).strip() if m else None


# "... de Los Pandos, en el municipio de San Pedro del Romeral. Expediente 317344." -> el municipio
_MUNICIPIO = re.compile(r"\b(?:(?:el|del) )?(?:t[ée]rmino municipal|municipio) de ([A-ZÁÉÍÓÚÑ][\w' -]+?)(?=[.,;(]|\s+y\s|$)")
# Sin texto no se sabe si promueve una empresa: la dirección exacta podría ser la casa de un particular
# ("en el barrio Rosario, 3151", "en barrio Menocal, P-20", "en la calle X, 5"): fuera, queda el pueblo y el municipio
_SENAS = re.compile(r",?\s*(?:en |sit[oa] en |ubicad[oa] en )?(?:el )?(?:barrio|bº|b\.º|lugar|sitio|paraje|mies|"
                    r"calle|c/|avenida|avda\.?|plaza|paseo|camino|carretera|urbanizaci[oó]n)\s[^,;()]{1,40}?"
                    r"(?:,?\s*(?:n\.?[º°o]\s*|núm\.?\s*|número\s*)?[A-Z]?-?\d+[\w-]*)(?=\s*[,;()]|\s+(?:en|de|del)\s|$)", re.I)


def a_obra(c: dict) -> dict | None:
    sumario = re.sub(r"\.?\s*Expedientes?\s*(?:n\.?[º°o]\s*)?[\w/.-]+\.?\s*$", "", c["sumario"]).strip(" .")
    # "Información pública del expediente de solicitud de autorización para X" (Dirección General de Urbanismo: suelo
    # rústico o servidumbre de costas) -> "Autorización urbanística: X"
    sumario = re.sub(r"^Informaci[oó]n p[uú]blica del expediente de solicitud de autorizaci[oó]n (?:para|de)\s+",
                     "Autorización urbanística: ", sumario)
    sumario = re.sub(r"^(Autorización urbanística: )(\w)", lambda m: m.group(1) + m.group(2).upper(), sumario)
    sumario = quitar_direccion(_SENAS.sub("", sumario))
    pista = _ayuntamiento(c["organismo"])
    desc = docm._descripcion(sumario) or (sumario.split(": ", 1)[1] if sumario.startswith("Autorización urbanística: ")
                                          else None)
    o = boja.ficha(sumario, (f"Proyecto: {desc}; " if desc else "") + sumario + ".", ident=f"bocant:{c['cve']}",
                   fuente="bocant", fecha=c["fecha"], enlace=c["url"], organo=c["organismo"] or "Gobierno de Cantabria",
                   expediente=c["cve"], comunidad=COMUNIDAD, locales=True, pista=pista, titulo_completo=True)
    if not o:
        return None
    o["titulo"] = re.sub(r": Ejecuci[oó]n(?: denominad[oa])?\s+", ": ", docm._pulir(o["titulo"], desc))
    if sumario.startswith("Autorización urbanística: "):
        o["titulo"] = re.sub(r"^Anuncio: ", "Autorización urbanística: ", o["titulo"])
    muni = _MUNICIPIO.search(c["sumario"])
    ine = municipio_ine(muni.group(1).strip(), "Cantabria", COMUNIDAD) if muni else None
    if not ine:  # "Ampliación de nave almacén, en Voto": el sitio al final
        final = re.search(r",? en ([A-ZÁÉÍÓÚÑ][\w' -]+?)\s*$", sumario)
        ine = municipio_ine(final.group(1), "Cantabria", COMUNIDAD) if final else None
    if not ine and pista:
        ine = municipio_ine(pista, "Cantabria", COMUNIDAD)
    if ine:
        o["municipio"], o["provincia"] = ine
    elif o.get("provincia") != "Cantabria":
        o["municipio"] = None
    o["provincia"] = "Cantabria"  # comunidad uniprovincial
    return o


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    for ident, dia in boletines(hoy - timedelta(days=dias), hoy):
        datos = _leer(BOLETIN.format(id=ident))
        if datos:
            for c in candidatos(datos.decode("latin-1"), dia):
                o = a_obra(c)
                if o:
                    obras[o["id"]] = o
        time.sleep(pausa)
    return [o for o in map(boja.titulo_final, obras.values()) if o]
