"""Proyectos privados del Boletín Oficial de Aragón (BOA), con los boletines de las provincias de Huesca, Teruel y
Zaragoza que se publican con él.

El BOA tiene una API de datos abiertos que devuelve en JSON todo lo publicado un día, con el texto completo de cada
anuncio (https://www.boa.aragon.es/cgi-bin/EBOA/BRSCGI?CMD=VERLST&BASE=BZHT&SEC=OPENDATABOAJSONAPP&PUBL-C=AAAAMMDD):
basta una petición por día. Se miran las secciones III (otras disposiciones), V (anuncios) y las de los boletines
provinciales (VI Huesca, VII Teruel, VIII Zaragoza): licencias ambientales de actividad clasificada de los
ayuntamientos (naves, talleres, granjas, gimnasios...), autorizaciones de instalaciones eléctricas, evaluaciones de
impacto ambiental, planes y proyectos de urbanización... Cada anuncio se analiza igual que el BOJA (obras/boja.py).
"""
from __future__ import annotations

import html
import json
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import boja, bocyl
from .bocm import _leer
from .lugares import municipio_ine, ubicar
from .texto import norm

API = ("https://www.boa.aragon.es/cgi-bin/EBOA/BRSCGI?CMD=VERLST&BASE=BZHT&DOCS=1-1000"
       "&SEC=OPENDATABOAJSONAPP&OUTPUTMODE=JSON&SEPARADOR=&PUBL-C={dia:%Y%m%d}")
COMUNIDAD = "Aragón"
DIAS_ATRAS = 365
# Secciones con anuncios de proyectos (I = disposiciones generales y II = personal, no)
_SECCION = re.compile(r"^(?:III|V|VI|VII|VIII)\.")
# Lo que seguro que no es un proyecto (se descarta antes de analizarlo)
_NO = re.compile(r"sentencias? dictada|suspensi[oó]n inmediata|presupuest|ordenanza|plantilla|oposici|concurso|plaza|bolsa de|nombramiento|subvenci|"
                 r"convocatoria|cobranza|padr[oó]n|\btasas?\b|impuesto|modificaci[oó]n de cr[eé]ditos?|"
                 r"cr[eé]dito extraordinario|suplemento de cr[eé]dito|relaci[oó]n de puestos|delegaci[oó]n de|"
                 r"notificaci|emplaza|edicto|cuenta general|junta general|regantes|reglamento|estatutos|"
                 r"enajenaci|arrendamiento|arriendo|subasta|precio p[uú]blico|deslinde|v[ií]as? pecuarias?|"
                 r"caza|pesca|monte|bienes y derechos|expropia|correcci[oó]n de errores|rectificaci[oó]n de error|"
                 r"desestima|deniega|archivo|caducidad|extinci[oó]n|revoca|actas previas|levantamiento de actas|"
                 r"vigencia|pr[oó]rroga|videoc[aá]maras?|curso de|servicios m[ií]nimos|convenio|"
                 r"prestaci[oó]n patrimonial|imposici[oó]n y ordenaci", re.I)
# Títulos que el analizador saca de una frase que no dice qué se hace ("Tramitación según establece la normativa",
# "Extensión natural de Redes financiada por distribuidora", "La Resolución de 20 de octubre...")
_TITULO_MALO = re.compile(r"^(?:Tramitaci[oó]n|Extensi[oó]n natural|NER\b|Particular para|Proyecto modificado presentado|"
                          r"Proyecto t[eé]cnico(?: redactado|$)|Sentencias?\b|Proyecto aprobado y presentaci|Proyecto citado|Proyecto (?:referenciado|indicado|mencionado)\b|La Resoluci[oó]n|Levantamiento|Delegaci[oó]n|"
                          r"Informaci[oó]n p[uú]blica la|Reconoce|Por (?:este|el) Ayuntamiento|En cumplimiento)", re.I)
_DICE_QUE = re.compile(r"instalaci[oó]n|proyecto|licencia|planta|parque|l[ií]nea|subestaci[oó]n|explotaci[oó]n|nave|"
                       r"plan (?:especial|parcial)|urbanizaci[oó]n|actividad|construcci[oó]n|almacenamiento|granja|"
                       r"centro|hotel|vivienda", re.I)


# --- Solicitudes de licencia de los ayuntamientos (boletines provinciales) ------------------------------------------
# "Hilario X, en nombre y representación de Talleres Hiar, S.L., ha solicitado licencia ambiental de actividad
# clasificada para la instalación de un taller de mecanizado, a ubicar en calle La Mora, núm. 4-8, de esta localidad."
# "Solicitada por Industrial Zootécnica Aragonesa, S.L., licencia de actividad clasificada para ..."
# "Por Cintasa, S.A., se ha solicitado licencia urbanística y de actividad para ..."
# El Ayuntamiento de Zaragoza publica varias en un mismo anuncio: "Alier, S.A., ha solicitado ... (Expediente ...)."
_TIPO_LICENCIA = (r"(?P<tipo>(?:la |el )?(?:licencias?|autorizaci[oó]n especial|calificaci[oó]n)\b[^;]{0,160}?)"
                  r"\s+(?:para|de las siguientes actividades y obras:|relativa a)\s+")
_FIN_QUE = (r"(?=,?\s+(?:con emplazamiento|a ubicar|ubicad[oa]s?|situad[oa]s?|sit[oa]s?\b|que se (?:va a llevar|desarrollar)|"
            r"en (?:la |el )?(?:calle|c/|avenida|avda|plaza|paseo|camino|carretera|pol[ií]gono|parcela|paraje|partida|"
            r"t[ée]rmino|T\.\s?M|n[úu]cleo|finca|siguiente emplazamiento|nave)\b|"
            r"en el t[ée]rmino|seg[uú]n|redactad|con c[oó]digo|con referencia)|"
            r"\.\s|\.$|;|\s+\((?:Expediente|Expte|expediente))")
_SOLICITUD = re.compile(
    # el solicitante: unas iniciales ("P J. P. H.") o un nombre (con "S.L.", "S.A.U."... dentro)
    r"(?:(?:^|(?<=[.:;)] ))(?:Por\s+)?(?P<quien>(?:[A-ZÁÉÍÓÚÑ]\.?\s){1,5}[A-ZÁÉÍÓÚÑ]\.?|"
    r"[^.;:()]{2,200}?(?:\b[SL]\.\s?[AL]\.(?:\s?U\.)?)?[^.;:()]{0,40}?),?\s+"
    r"(?:(?:se\s+)?ha(?:n)?\s+solicitado|solicitan?),?\s+|"
    r"solicitad[oa],?\s+(?:a (?:esta|la) Alcald[ií]a\s+|ante (?:este|el) Ayuntamiento\s+)?por\s+(?P<quien2>[^;]{2,200}?),?\s+(?=(?:la |el )?(?:licencia|autorizaci|calificaci)|para\b))"
    # "Solicitada, por Certrasma SL, para la realización de las siguientes actividades y obras: ..." (el tipo de
    # licencia va en el título del anuncio)
    r"(?:" + _TIPO_LICENCIA + r"|para\s+(?:la realizaci[oó]n de las siguientes actividades y obras:\s*)?)" +
    r"(?:la |el |una? )?(?:realizaci[oó]n de |instalaci[oó]n de |implantaci[oó]n de |ejercicio de (?:la )?actividad de |"
    r"desarrollo de la actividad de |actividad de |la actividad de )?(?:la |el |una? )?"
    # el resto (dónde) se mira sin consumirlo: puede contener la siguiente solicitud del mismo anuncio
    r"(?P<que>[^;]{4,300}?)" + _FIN_QUE + r"(?=(?P<resto>[^;]{0,400}))", re.I)
_SITIO = re.compile(r"^,?\s*(?:con emplazamiento|a ubicar|ubicad[oa]s?|situad[oa]s?|sit[oa]s?)\s+en\s+([^.;(]{4,120}?)"
                    r"(?=,?\s+(?:con referencia|referencia|de (?:este|esta)|del t[ée]rmino|seg[uú]n|redactad|y parcela)|"
                    r"[.;(]|$)", re.I)
# Nombre de persona o fórmula que no puede ir en un título
_PERSONA_TITULO = re.compile(r"\b(?:[Dd]on|[Dd]o[ñn]a|D\.?ª|Sr|Sra)\.?\s+[A-ZÁÉÍÓÚÑ]|representaci[oó]n de|\bha solicitado\b|"
                             r"^Habi[eé]ndose|redactad[oa] por|ingenier[oa] |arquitect[oa] |del Colegio Oficial|Autor del Proyecto|"
                             r"t[eé]cnico de [A-ZÁÉÍÓÚÑ]", re.I)
_COLA_TITULO = re.compile(r",?\s+(?:a ubicar|con emplazamiento|seg[uú]n (?:el )?proyecto|redactad[oa]s?|visad[oa]s?|presentad[oa]s? por|"
                          r"-?\s*Interesad[oa]:|-?\s*Representante:|"
                          r"con c[oó]digo de explotaci[oó]n|con referencia catastral|parcelas? \d|pol[ií]gono \d|"
                          r"sit[oa] en T\.?\s?M)\b.*$|\s+Promotor(?:es|a)?$", re.I)


_OFICIAL_LARGO = re.compile(r"^(?:Da publicidad a (?:la )?)?(?:ANUNCIO|RESOLUCI[OÓ]N|ORDEN)\b.*?,?\s*"
                            r"por (?:la|el) que(?:,[^,]{0,120},)? se\s+", re.I)
# "Solicitada a esta Alcaldía por Rubén García López licencia..." (nombre sin "don"/"doña")
_POR_NOMBRE = re.compile(r"\bpor\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+(?:de\s+(?:la\s+)?)?[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){1,4})"
                         r"(?=,?\s+(?:licencia|autorizaci|calificaci|para (?:la|el)\b|solicitando|se ha\b|ha solicitado))")


def _acortar(t: str) -> str:
    """'ANUNCIO por el que se da publicidad a la Resolución..., por la que se otorga X' -> 'otorga X'."""
    for _ in range(3):
        nuevo = _OFICIAL_LARGO.sub("", t, count=1)
        if nuevo == t:
            break
        t = nuevo
    return t


_NOMBRE_FINAL = re.compile(r"\b(?:a|de|por|para)\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+){2,3})\s*[.]?$")


def _nombra_persona(t: str) -> bool:
    # "... licencia ... para explotación porcina a Jesús Pérez López" (nombre al final)
    m = _NOMBRE_FINAL.search(t or "")
    if m and bocyl.parece_persona(m.group(1)) and not bocyl.es_organizacion(m.group(1)):
        return True
    for m in _POR_NOMBRE.finditer(t or ""):
        nombre = m.group(1)
        if bocyl.parece_persona(nombre) and not bocyl.es_organizacion(t[m.start(1):m.end(1) + 30]):
            return True
    return False


def _tipo_licencia(tipo: str) -> str:
    t = norm(tipo)
    if "urbanistic" in t and "activ" in t:
        return "Licencia urbanística y de actividad"
    if "activ" in t or "ambiental" in t:
        return "Licencia de actividad"
    if "obra" in t or "urbanistic" in t:
        return "Licencia de obras"
    if "autorizacion especial" in t or "calificacion" in t:
        return "Autorización en suelo no urbanizable"
    return "Licencia"


def solicitudes(cuerpo: str, tipo_anuncio: str = "") -> list[dict]:
    """Solicitudes de licencia de un anuncio municipal: [{'titulo', 'promotor'}].
    Nunca devuelve nombres de personas: del 'X en representación de Y' se queda con Y si es una empresa.
    tipo_anuncio: el título oficial, por si el texto no dice qué licencia es."""
    salida = []
    # abreviaturas con punto que no acaban la frase ("calle La Mora, núm. 4", "Pg. López Soriano")
    cuerpo = re.sub(r"\b(n[úu]m|N[úu]m|Pg|Avda|Avd|Ctra|Pol|Pza|Urb|Ind|Sta|Sto|Bº|Pº)\.\s", r"\1 ", cuerpo[:20000])
    cuerpo = re.sub(r"\bn\.\s?º", "nº", cuerpo)
    # "Vista la solicitud presentada por X, y examinada la documentación ... en relación con la concesión de
    # licencia urbanística para ..." -> "X ha solicitado licencia urbanística para ..."
    cuerpo = re.sub(r"Vista la solicitud presentada por (.{2,150}?),? y examinada la documentaci[oó]n que la "
                    r"acompaña,? en relaci[oó]n con la concesi[oó]n de ", r"\1 ha solicitado ", cuerpo, flags=re.I)
    # Ayuntamiento de Zaragoza: "Actividad: Bar-cafetería (III.1). Ubicación: Don Juan de Aragón, núm 21." (sin
    # titular: un local de negocio, su dirección no es la casa de nadie)
    for m in re.finditer(r"Actividad:\s*((?:[^.;(]|\([^)]{0,20}\))+?)\.\s*Ubicaci[oó]n:\s*([^.;]{3,150}?)\.(?:\s|$)", cuerpo):
        que = re.sub(r"\s*\([IVX]+\.\d+(?:\s*(?:y|,)\s*[IVX]+\.\d+)*\)", "", m.group(1)).strip(" ,")
        lugar = m.group(2).strip(" ,")
        if _NO.search(que) or re.search(r"\d{5,}|parcelas? \d|pol[ií]gono \d+\b", lugar, re.I):
            continue
        salida.append({"titulo": f"Licencia de actividad: {que[0].upper() + que[1:]}, en {lugar}", "promotor": None})
    if salida:
        return salida
    for m in _SOLICITUD.finditer(cuerpo):
        quien = (m.group("quien") or m.group("quien2") or "").strip(" ,")
        rep = re.search(r"en (?:nombre y )?representaci[oó]n de (?:la (?:entidad|mercantil|sociedad|empresa) )?(.+)$",
                        quien, re.I)
        if rep:
            quien = rep.group(1).strip(" ,")
        quien = re.sub(r"^(?:la |el )?(?:mercantil|sociedad|entidad|empresa)\s+", "", quien, flags=re.I)
        empresa = None
        iniciales = re.fullmatch(r"(?:[A-ZÁÉÍÓÚÑ]\.?\s?){2,6}", quien)  # "J.M.S.L.", "P J. P. H.": una persona
        if (bocyl.es_organizacion(quien) and not iniciales and not bocyl._PERSONA.search(quien)
                and not _PERSONA_TITULO.search(quien)):
            empresa = boja._pulir(quien)
        que = re.sub(r"\s+", " ", m.group("que")).strip(" ,.:")
        que = _COLA_TITULO.sub("", que).strip(" ,.:")
        if len(que) < 4 or _PERSONA_TITULO.search(que) or _NO.search(que):
            continue
        que = que[0].upper() + que[1:]
        if len(que) > 200:
            que = que[:197].rsplit(" ", 1)[0] + "…"
        titulo = f"{_tipo_licencia(m.group('tipo') or tipo_anuncio)}: {que}"
        sitio = _SITIO.search(m.group("resto") or "")
        if empresa and sitio and not _PERSONA_TITULO.search(sitio.group(1)):
            # la dirección solo si es de una empresa (la de un particular podría ser su casa)
            lugar = re.sub(r",?\s*(?:con )?referencia catastral.*$", "", sitio.group(1)).strip(" ,")
            if lugar and not re.search(r"\d{5,}|parcelas? \d|pol[ií]gono \d+\b", lugar, re.I):
                titulo += f", en {lugar}"
        elif not empresa:
            titulo += " (promovido por un particular)"
        salida.append({"titulo": titulo, "promotor": empresa})
    return salida


def _que(titulo: str) -> str:
    return titulo.partition(": ")[2] or titulo


def _titulo_malo(titulo: str) -> bool:
    que = _que(titulo)
    return bool(_TITULO_MALO.match(que)) or que.count(")") > que.count("(")


def _limpio(texto: str) -> str:
    texto = html.unescape(re.sub(r"<[^>]+>", " ", texto or ""))
    texto = re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", texto)  # caracteres de control sueltos ("Limitada \x7f")
    return re.sub(r"\s+([,.;:)])", r"\1", " ".join(texto.split()))


def _enlace(url: str) -> str | None:
    m = re.search(r"https?://\S+?(?=[`´'\s]|$)", url or "")
    return m.group(0) if m else None


def _ayuntamiento(emisor: str) -> str | None:
    """'AYUNTAMIENTO DE MONZÓN' / 'Ayuntamientos - Monzón - Secretaría' / 'EXCMO. AYUNTAMIENTO DE ZARAGOZA. ÁREA...'
    -> el municipio."""
    m = re.match(r"Ayuntamientos - (.+?) - ", emisor)
    if not m:
        m = re.match(r"(?:EXCMO\.\s*)?AYUNTAMIENTO DE (.+?)(?:\.\s|$)", emisor.strip(), re.I)
    if not m:
        return None
    nombre = m.group(1).strip()
    if nombre.isupper():
        nombre = nombre.title()
        nombre = nombre[0] + re.sub(r"\b(De|Del|La|Las|Los|El|Y)\b", lambda x: x.group(1).lower(), nombre[1:])
    return nombre


def _organo(emisor: str) -> str:
    pista = _ayuntamiento(emisor)
    if pista:
        return f"Ayuntamiento de {pista}"
    partes = [p.strip() for p in emisor.split(" - ") if p.strip()]
    nombre = partes[0] if partes else emisor
    if nombre.isupper():
        nombre = nombre.capitalize()
    return nombre


def leer_dia(dia: date) -> list[dict]:
    """Todo lo publicado en el BOA un día (vacío si ese día no hubo boletín o la API no responde)."""
    datos = _leer(API.format(dia=dia))
    if not datos:
        return []
    texto = datos.decode("cp1252", "replace").strip()
    if not texto.startswith("["):
        return []  # sin boletín ese día (o la API devuelve su portada)
    try:
        return json.loads(texto, strict=False)  # el texto lleva saltos de línea sin escapar
    except ValueError:
        return []


def _situar(o: dict, pista: str | None) -> None:
    """El anuncio de un ayuntamiento trata de su propio término municipal."""
    if not pista or o.get("provincia"):
        return
    lugar = ubicar(pista)
    if lugar["municipio"] and lugar["comunidad"] == COMUNIDAD:
        o["municipio"], o["provincia"] = lugar["municipio"], lugar["provincia"]
    else:
        ine = municipio_ine(pista, comunidad=COMUNIDAD)
        if ine:
            o["municipio"], o["provincia"] = ine


def a_obras(d: dict) -> list[dict]:
    """Un anuncio del BOA -> sus fichas (un anuncio municipal puede traer varias solicitudes de licencia)."""
    fichas = _a_obras(d)
    # "...autorización administrativa de la Memoria anual 2026 presentada por Redexis GLP, SL de extensión de redes de
    # gas en la provincia de Zaragoza": el título no puede quedarse en "Año 2026 en la provincia de Zaragoza"
    memoria = re.search(r"Memoria anual (\d{4}) presentada por (.+?,?\s*S\.?\s?[AL]\.?U?\.?),?\s+de (extensi[oó]n de .+?)"
                        r"(?:\.\s|\.?$)", _limpio(d.get("Titulo")) or "")
    for o in fichas:
        if memoria:
            o["titulo"] = f"Memoria anual {memoria.group(1)} de {memoria.group(3)}"
            o["solicitante"] = memoria.group(2)
        # códigos del catálogo de actividades de Aragón ("Bar (III.1)", "III.18", "(III,1, III.7)")
        o["titulo"] = re.sub(r"\s*\(?\bIII[.,]\d+(?:\s*(?:,|y)\s*III[.,]\d+)*\)?", "", o["titulo"]).strip()
        if o.get("solicitante"):  # "GRUPO X S.L.,licencia ambiental de actividades clasificadas"
            o["solicitante"] = re.sub(r",?\s*(?:solicitando|licencia)\b.*$", "", o["solicitante"]).strip(" ,") or None
    return fichas


def _a_obras(d: dict) -> list[dict]:
    if not _SECCION.match(d.get("Seccion") or ""):
        return []
    titulo = _limpio(d.get("Titulo"))
    cuerpo = _limpio(d.get("Texto"))
    if not titulo or _NO.search(titulo):
        return []
    fecha = d.get("FechaPublicacion") or ""
    fecha = f"{fecha[:4]}-{fecha[4:6]}-{fecha[6:8]}" if re.fullmatch(r"\d{8}", fecha) else None
    emisor = d.get("Emisor") or ""
    pista = _ayuntamiento(emisor)
    ident = (d.get("DOCN") or "").strip()
    if not ident or not fecha:
        return []
    enlace = _enlace(d.get("UrlPdf")) or _enlace(d.get("UrlBCOM"))
    sols = solicitudes(cuerpo, titulo)
    if sols:
        fichas = []
        for i, s in enumerate(sols, 1):
            o = {"id": f"boa:{ident}" + (f"-{i}" if len(sols) > 1 else ""), "fuente": "boa", "expediente": ident,
                 "categoria": "autorizacion", "estado": "INFO_PUBLICA", "titulo": s["titulo"],
                 "organo": _organo(emisor), "solicitante": s["promotor"], "duracion": None,
                 "municipio": None, "provincia": None, "comunidad": COMUNIDAD, "fecha_publicacion": fecha,
                 "enlace": enlace, "actualizado": f"{fecha}T00:00:00Z"}
            if not pista:  # anuncio de la Comunidad: el lugar sale del texto
                lugar = boja._lugar(titulo, cuerpo, COMUNIDAD, None)
                o["municipio"], o["provincia"] = lugar.get("municipio"), lugar.get("provincia")
            _situar(o, pista)
            fichas.append(o)
        return fichas
    o = a_obra(d)
    return [o] if o else []


def a_obra(d: dict) -> dict | None:
    if not _SECCION.match(d.get("Seccion") or ""):
        return None
    titulo = _limpio(d.get("Titulo"))
    cuerpo = _limpio(d.get("Texto"))
    if not titulo or _NO.search(titulo):
        return None
    oficial = titulo if not titulo.endswith("...") and len(titulo) >= 25 else None
    if not oficial:
        # el boletín de Zaragoza corta el título ("ANUNCIO sobre la aprobación de ..."): vale la primera frase
        titulo = boja._frase(cuerpo, 300) or titulo
    fecha = d.get("FechaPublicacion") or ""
    fecha = f"{fecha[:4]}-{fecha[4:6]}-{fecha[6:8]}" if re.fullmatch(r"\d{8}", fecha) else None
    emisor = d.get("Emisor") or ""
    pista = _ayuntamiento(emisor)
    ident = (d.get("DOCN") or "").strip()
    if not ident or not fecha:
        return None
    o = boja.ficha(titulo, titulo + ". " + cuerpo, ident=f"boa:{ident}", fuente="boa", fecha=fecha,
                   enlace=_enlace(d.get("UrlPdf")) or _enlace(d.get("UrlBCOM")), organo=_organo(emisor),
                   expediente=ident, comunidad=COMUNIDAD, locales=True, pista=pista, titulo_completo=True)
    if o:
        # "..., visado por el Colegio...", "..., a ubicar", "...con código de explotación es44..." no dicen nada
        o["titulo"] = _COLA_TITULO.sub("", o["titulo"]).rstrip(" ,.;")
        # "Da publicidad a la Resolución de..., del Instituto..., por la que se modifica X" -> "Modifica X"
        corto = _acortar(o["titulo"])
        if corto != o["titulo"] and len(corto) >= 20:
            o["titulo"] = corto[0].upper() + corto[1:]
        # "Autorización concedida: Proyecto" (una palabra) no dice qué se hace
        if (_titulo_malo(o["titulo"]) or _PERSONA_TITULO.search(o["titulo"]) or _nombra_persona(o["titulo"])
                or len(_que(o["titulo"]).split()) < 2):
            if (not (oficial and _DICE_QUE.search(oficial)) or bocyl._PERSONA.search(oficial)
                    or _PERSONA_TITULO.search(oficial) or _nombra_persona(oficial) or _NO.search(oficial)):
                return None  # no se sabe qué se hace (o nombra a una persona): no le sirve a nadie
            # "RESOLUCIÓN de 2 de marzo..., de la Directora General..., por la que se otorga X" -> "Otorga X"
            corto = _acortar(oficial)
            if len(corto) < 20:
                corto = oficial
            o["titulo"] = _COLA_TITULO.sub("", corto[0].upper() + corto[1:]).rstrip(" .,")
        if o["titulo"].count("«") > o["titulo"].count("»"):
            o["titulo"] += "»"
        if o["solicitante"]:
            o["solicitante"] = re.sub(r",?\s*(?:solicitando|licencia)\b.*$", "", o["solicitante"]).strip(" ,")
    if o:
        _situar(o, pista)
    return o


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.5) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    dia = hoy - timedelta(days=dias)
    while dia <= hoy:
        if dia.weekday() < 5:  # el BOA sale de lunes a viernes
            for d in leer_dia(dia):
                for o in a_obras(d):
                    obras[o["id"]] = o
            time.sleep(pausa)
        dia += timedelta(days=1)
    return list(obras.values())
