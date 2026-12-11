"""Proyectos del Boletín Oficial de la Provincia de Sevilla (BOP de Sevilla, Diputación de Sevilla).

Aquí publican los ayuntamientos de la provincia (planes, estudios de detalle, proyectos de actuación en suelo rústico,
licencias de actividad, urbanizaciones) y la Junta (autorizaciones de instalaciones eléctricas y fotovoltaicas). El
sumario de cada día es una página HTML (/publica/consulta-de-bops/buscador/BOP-DD-MM-AAAA/) con, de cada anuncio, el
título, el organismo o municipio y su código (BOP-SE-AAAA-NNNNNN). El texto solo está en PDF: no hay promotor salvo
que lo diga el título.
"""
from __future__ import annotations

import html
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import boja, bocant
from .bocm import _leer
from .lugares import comunidad_de, municipio_ine, nombre_oficial
from .texto import nombre_organismo, norm, quitar_direccion

WEB = "https://bopsevilla.dipusevilla.es"
RUTA_DIA = "/publica/consulta-de-bops/buscador/BOP-{d:%d-%m-%Y}/"
DIA = WEB + RUTA_DIA
COMUNIDAD = "Andalucía"
PROVINCIA = "Sevilla"
DIAS_ATRAS = 365

# El mismo programa lo usan otras diputaciones (Granada): fuente -> (web, provincia, prefijo del código, diputación)
BOLETINES = {
    "bopse": ("https://bopsevilla.dipusevilla.es", "Sevilla", "BOP-SE-", "Diputación de Sevilla"),
    "bopgr": ("https://bop.dipgra.es", "Granada", "BOP-GRA-", "Diputación de Granada"),
}

_ANUNCIO = re.compile(r'<a href="(?P<url>/publica/buscador-anuncios/anuncio/[^"]+)".*?<h3 class="titulo_elemento">'
                      r'\s*(?P<titulo>.*?)</h3>(?P<resto>.*?)</li>', re.S)
_CAMPO = re.compile(r'class="campoPersonalizado campo_(\d)">(.*?)</div>', re.S)
# además de lo que descarta el BOC de Cantabria: reparcelaciones (reparto de fincas entre propietarios), vías pecuarias,
# deslindes, cuentas de las juntas de compensación
_NO = re.compile(r"reparcelaci|correcci[oó]n (?:de )?error|bandera|s[ií]mbolo|escudo|electoral|horarios? de|v[ií]a pecuaria|deslinde|junta de compensaci[oó]n|entidad urban[ií]stica|"
                 r"cuenta de liquidaci|relaci[oó]n de puestos|valoraci[oó]n de puestos|texto refundido del pgou respecto|"
                 r"concesi[oó]n demanial|mandato de gesti[oó]n|actas previas|ocupaci[oó]n de (?:fincas|terrenos)|"
                 r"incumplimiento de los deberes|estudio (?:de )?viabilidad(?!.*(?:anteproyecto|construcci[oó]n|obras?\b))|consulta preliminar|estructura de costes|numeraci[oó]n en|"
                 r"cuentas? generale?s?|denominaci[oó]n de (?:espacios|calles|v[ií]as)|mutaci[oó]n demanial|"
                 r"adquisici[oó]n de bienes|cesi[oó]n (?:gratuita )?de (?:suelo|terrenos)|^sobre el expediente|"
                 r"correcci[oó]n en (?:el )?anuncio|al cobro|recibos|investigaci[oó]n sobre bienes|"
                 r"contribuciones especiales|disoluci[oó]n|presentaci[oó]n de solicitudes|prevenci[oó]n de incendios|"
                 # personal, normas y pleitos (auditoría 2026-12-11)
                 r"reglamento|carrera profesional|plantilla|personal (?:laboral|directivo|funcionario|eventual)|"
                 r"productividad|comisi[oó]n de servicios|selecci[oó]n del personal|funcionari|recurso contencioso|"
                 r"contencioso-administrativo|plan de autoprotecci[oó]n|expresi[oó]n art[ií]stica|^instrucci[oó]n",
                 re.I)


# "en calle Mayor 3", "c/Garnacha 12", "cl/ Moravia, s/n", "en local sito en ctra. Herencia, n.º 5"
_CALLE = re.compile(r",?\s*(?:(?:en )?(?:local |nave |parcela )?sit[oa] |ubicad[oa] )?(?:en |de )?(?:la |el )?"
                    r"(?:C/\s*|cl\.?/?\s*|calle\s+|avda\.?\s+|avd\.?\s+|avenida\s+|plaza\s+|paseo\s+|camino\s+|ronda\s+|"
                    r"traves[ií]a\s+|ctra\.?\s+)[^,;()«»]{1,40}?,?\s*(?:n[úu]m\.?\s*|n\.?\s?[º°o]\.?\s*)?(?:\d+[A-Za-z]?\b|s/n)",
                    re.I)
# "con ubicación, Bloque 1 Esc. 2 Planta 3": una vivienda
_PISO = re.compile(r",?\s*(?:con (?:ubicaci[oó]n|emplazamiento),?\s*(?:en\s+)?)?(?:Bloque|Portal|Esc\.?|Escalera)\s*\d.*$", re.I)


def _texto(fragmento: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())


def candidatos(pagina: str, dia: date, fuente: str = "bopse") -> list[dict]:
    web, _, prefijo, _ = BOLETINES[fuente]
    salida = []
    for m in _ANUNCIO.finditer(pagina):
        campos = {n: _texto(v) for n, v in _CAMPO.findall(m.group("resto"))}
        sumario = _texto(m.group("titulo"))
        codigo = campos.get("3", "")
        if not codigo.startswith(prefijo):
            continue
        if not bocant._SI.search(sumario) or bocant._NO.search(sumario) or _NO.search(sumario):
            continue
        salida.append({"organismo": campos.get("1", ""), "sumario": sumario, "cve": codigo,
                       "url": web + m.group("url"), "fecha": dia.isoformat()})
    return salida


def _lugar(organismo: str, provincia: str = PROVINCIA) -> tuple[str, str] | None:
    n = norm(organismo)
    if n.startswith("gerencia de urbanismo") or n.startswith("gerencia municipal de urbanismo"):
        return (provincia, provincia)  # la del ayuntamiento de la capital
    # Granada: "AYUNTAMIENTO DE CÁDIAR", "ENTIDAD LOCAL AUTÓNOMA VENTAS DE ZAFARRAYA" (no es municipio)
    # "Ayuntamiento de X", "Concello de X", "Xerencia Municipal de Urbanismo do Concello de Vigo" -> X
    nombre = re.sub(r"^(?:.*?\b(?:do|del) )?(?:excmo\.?\s+)?(?:ayuntamiento|concello|ajuntament) (?:de |del |d')?", "",
                    organismo.strip(), flags=re.I)
    if n.startswith("entidad local"):
        return None
    comunidad = comunidad_de(provincia)
    r = municipio_ine(nombre, provincia, comunidad) or municipio_ine(nombre.title(), provincia, comunidad)
    if not r:
        oficial = nombre_oficial(nombre, provincia)  # "Cangas De Morrazo" -> "Cangas"
        r = (oficial, provincia) if oficial else None
    return r


# El resumen del sumario ya es un buen título: solo se ordena la fórmula del trámite
_FORMULA = [
    (re.compile(r"^Resoluci[oó]n de (?:modificaci[oó]n de )?autorizaciones administrativas(?: y declaraci[oó]n en "
                r"concreto de utilidad p[uú]blica)?\s+(?:de la |del |de |para (?:la |el )?)?", re.I),
     "Autorización administrativa: "),
    (re.compile(r"^Solicitud de autorizaciones administrativas\s+(?:de la |del |de |para (?:la |el )?)?", re.I),
     "Solicitud de autorización: "),
    (re.compile(r"^(?:Anuncio de )?informaci[oó]n p[uú]blica (?:y oficial )?(?:del? |de la )?(?:expediente )?(?:de |del |de la )?"
                r"(?:solicitud de )?", re.I), "Información pública: "),
    (re.compile(r"^Aprobaci[oó]n (inicial|provisional|definitiva) (?:del? |de la )?", re.I),
     lambda m: f"Aprobación {m.group(1).lower()}: "),
]


_PROMOVIDO = re.compile(r"\s*,?\s*(?:promovid[oa]s?|solicitad[oa]s?|a instancia(?:s)?)(?: por| de)? (?:D\.?ª?|Dña\.?|Don|Doña)?\s*"
                        r"(?P<nombre>[^,;()«»]+?)\s*$", re.I)
_SIGLAS = {"pgou", "sus", "sue", "suo", "ue", "aau", "peri", "pp", "pe", "sl", "sa", "slu", "nnss", "ed", "ap", "ute",
           "ie", "aaui", "ca", "pgom", "pxom", "pxou", "ed", "bic", "gr", "a-", "n-"}


def _sin_particular(t: str) -> str:
    """'AE PROMOVIDA POR M. JOSÉ X Y' -> 'AE (promovido por un particular)'; las empresas se quedan."""
    from . import bocyl, empresas
    m = _PROMOVIDO.search(t)
    if not m or empresas.es_empresa(m.group("nombre")) or bocyl.es_organizacion(m.group("nombre")):
        return t
    return t[:m.start()].rstrip(" ,") + " (promovido por un particular)"


def _sin_mayusculas(t: str) -> str:
    """'ADMISION A TRAMITE DE PROYECTO DE ACTUACION' -> 'Admision a tramite de proyecto de actuacion' (siglas aparte)."""
    letras = re.sub(r"[^A-Za-zÁÉÍÓÚÑáéíóúñ]", "", t)
    if len(letras) < 12 or sum(c.isupper() for c in letras) < 0.8 * len(letras):
        return t
    palabras = [w if w.lower() in _SIGLAS or re.fullmatch(r"[A-Z]{1,3}-?\d+\w*", w) else w.lower()
                for w in t.split(" ")]
    palabras = [w.upper() if w.lower() in _SIGLAS else w for w in palabras]
    s = " ".join(palabras)
    return s[:1].upper() + s[1:]


def titulo(sumario: str) -> str:
    t = re.sub(r"\s*[(/]\s*Expte?\.?[^)]*\)?\s*$", "", sumario).strip(" .")
    t = _sin_mayusculas(_sin_particular(t))
    for patron, cambio in _FORMULA:
        nuevo = patron.sub(cambio, t, count=1)
        if nuevo != t:
            t = re.sub(r": (\w)", lambda m: ": " + m.group(1).upper(), nuevo, count=1)
            break
    t = re.sub(r"(\S)«", r"\1 «", t)
    t = re.sub(r"^(Información pública: )?AE\b", lambda m: (m.group(1) or "") + "Actuación extraordinaria", t)
    t = t.rstrip(" -–")
    return t if len(t) <= 230 else t[:229].rsplit(" ", 1)[0] + "…"


def a_obra(c: dict, fuente: str = "bopse") -> dict | None:
    _, provincia, _, diputacion = BOLETINES[fuente]
    ayto = _lugar(c["organismo"], provincia)
    # sin texto no hay promotor: la calle y el número podrían ser la casa de un particular
    sumario = quitar_direccion(_PISO.sub("", _CALLE.sub("", c["sumario"])))
    organo = nombre_organismo(c["organismo"])
    if ayto and norm(organo) in (norm(ayto[0]), norm("Ayuntamiento de " + ayto[0])):
        organo = f"Ayuntamiento de {ayto[0]}"
    o = boja.ficha(sumario, f"Proyecto: {sumario}; {sumario}.", ident=f"{fuente}:{c['cve']}",
                   fuente=fuente, fecha=c["fecha"], enlace=c["url"], organo=organo or diputacion,
                   expediente=c["cve"], comunidad=comunidad_de(provincia), locales=True, pista=ayto[0] if ayto else None,
                   titulo_completo=True, ya_elegido=True)
    if not o:
        return None
    t = titulo(sumario)
    o["titulo"] = t + (" (promovido por un particular)" if "particular" in o["titulo"] and "particular" not in t else "")
    if o.get("provincia") != provincia:
        o["municipio"] = None
    if not o.get("municipio") and ayto:
        o["municipio"] = ayto[0]
    o["provincia"] = provincia
    return o


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3, fuente: str = "bopse") -> list[dict]:
    web = BOLETINES[fuente][0]
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    for i in range(dias + 1):
        dia = hoy - timedelta(days=i)
        if dia.weekday() == 6:  # no sale los domingos
            continue
        datos = _leer(web + RUTA_DIA.format(d=dia))
        if not datos:
            continue
        for c in candidatos(datos.decode("utf-8", "replace"), dia, fuente):
            o = a_obra(c, fuente)
            if o:
                obras[o["id"]] = o
        time.sleep(pausa)
    return list(obras.values())
