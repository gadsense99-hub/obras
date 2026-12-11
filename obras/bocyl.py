"""Proyectos privados de Castilla y León (Boletín Oficial de Castilla y León, datos abiertos).

Los ayuntamientos de Castilla y León publican en el BOCYL la información pública de las obras que necesitan
permiso especial: naves, granjas, plantas solares, hoteles rurales, campings, antenas, líneas eléctricas...
(«autorización de uso excepcional en suelo rústico», «licencia ambiental», «licencia urbanística»), casi
siempre con el nombre de la empresa promotora. La Junta publica también autorizaciones de instalaciones.

Datos: https://datosabiertos.jcyl.es (conjunto «Boletín Oficial de Castilla y León», licencia CC BY 4.0).
El fichero trae todas las disposiciones desde 2020; se leen las de los dos últimos años.

Privacidad: el BOCYL ya omite el nombre de los particulares. Aun así, si el promotor no tiene forma de
empresa u organización, se sustituye por «un particular» (también en el título).
"""
from __future__ import annotations

import csv
import os
import re
from datetime import datetime, timedelta, timezone

from . import boe, placsp
from .lugares import comunidad_de
from .texto import norm, quitar_direccion

URL = "https://datosabiertos.jcyl.es/web/jcyl/risp/es/sector-publico/bocyl/1284948181134.csv"
COMUNIDAD = "Castilla y León"
DIAS_ATRAS = 730  # se cargan los anuncios de los dos últimos años

# Trámites locales de obra privada (además de los que ya reconoce el módulo del BOE)
_LOCAL = re.compile(
    r"\b(uso excepcional|suelo rustico|suelo no urbanizable|licencia ambiental|licencia urbanistica|"
    r"autorizacion ambiental|comunicacion ambiental|proyecto de urbanizacion|plan parcial|"
    r"proyecto de actuacion)\b")
_FASE = re.compile(r"\b(informacion publica|aprobacion (?:inicial|definitiva|provisional)|se concede|se otorga|"
                   r"otorga|concede|solicitud)\b")
_FUERA_LOCAL = re.compile(
    r"\b(sondeo|captacion de aguas?|torre (?:anemometrica|meteorologica)|subvencion\w*|convocatoria|"
    r"bases reguladoras|ordenanza|presupuesto general|modificacion puntual|normas urbanisticas|"
    r"plan general|catalogo|bien de interes cultural|oposicion|concurso de traslados|"
    # trámites sobre instalaciones que ya existen, sin obra nueva
    r"adaptacion a las mtd|mejores tecnicas disponibles|revision de la autorizacion|modificacion no sustancial|"
    r"por (?:la|el) que se modifica (?:la|el) (?:orden|resolucion|acuerdo))\b")
# Promotor entre comillas españolas: «promovida por «Freigel Foodsolutions, S.A.»»
_PROMOTOR = re.compile(r"(?:(?:promovid[oa]s?|solicitad[oa]s?|presentad[oa]s?|instad[oa]s?) por|a instancia de|"
                       r"a favor de|titularidad de|cuyo (?:titular|promotor) es)\s+«([^»]{2,120})»")
# Formas de empresa u organización (si no, se trata como particular)
_ORGANIZACION = re.compile(
    r"(?:\bS\.?\s?[LA]\.?(?:\s?[UL]\.?)?(?=[\s,.;)»]|$)|\bS\.?\s?COOP|\bSoc\.|\bSdad\.|\bS\.?A\.?T\.?(?=[\s,.;)»]|$)|"
    r"\bS\.?C\.?L?\.?(?=[\s,.;)»]|$)|\bC\.?B\.?(?=[\s,.;)»]|$)|\bT\.C\.|\bS\.P\.L\.|\bU\.?T\.?E\.?\b|"
    r"\bA\.?\s?I\.?\s?E\.?(?=[\s,.;)»]|$)|\bS\.?C\.?P\.?(?=[\s,.;)»]|$)|\bS\.?L\.?P\.?(?=[\s,.;)»]|$)|"
    # en catalán, gallego y euskera
    r"\b(?:Societat|Comunitat|Ajuntament|Concello|Udala|Consell|Consorci|Associaci[oó]|Fundaci[oó]|"
    r"Diputaci[oó]|Cooperativa|Agr[aà]ria|Regants|Regantes|Mancomunitat|Entitat|Agrupaci[oó]|"
    r"Axencia|Ag[eè]ncia|Xunta|Deputaci[oó]n|Conseller[ií]a|Direcci[oó]n Xeral|Autoridade|Sociedade|"
    r"Universidade|Consorcio|Entidade|Comunidade|Federaci[oó]n?|Real Club|Club|Mutua|MCSS)\b|"
    # organismos públicos
    r"\b(?:Organismo|Ministerio|Instituto|Universidad|Agencia|Confederaci[oó]n|Consejer[ií]a|Gobierno|"
    r"Direcci[oó]n General|Autoridad Portuaria|Canal de Isabel II|Empresa Municipal|Mancomunidad|"
    r"Comisi[oó]n Gestora|Entidad Urban[ií]stica|Agrupaci[oó]n de Inter[eé]s)\b|"
    r"\b(?:Sociedad|Cooperativa|Comunidad|Fundaci[oó]n|Ayuntamiento|Junta|Asociaci[oó]n|Diputaci[oó]n|"
    r"Confederaci[oó]n|Mancomunidad|Universidad|Hermandad|Obispado|Di[oó]cesis|Parroquia|Cabildo|Consejo|"
    r"Club|Grupo|Colegio|Agrupaci[oó]n|Federaci[oó]n|Congregaci[oó]n|Hijas|Hermanos|Investments|Company|"
    r"Towers?|Towerco|Telecom|Networks|Redes|Energ[ií]a|Energy|Solar|Renovables?|Wind|Infraestructuras|"
    r"Iberdrola|Endesa|Naturgy|Telef[oó]nica|Orange|Vodafone|Cellnex|i-DE|Lyntia|Avatel|Fondo)\b)", re.I)
# Tratamientos de persona: si aparecen, el anuncio nombra a un particular y no se guarda
# ("Don" en mayúscula no cuenta: es parte de topónimos como Calzada de Don Diego)
# Tratamientos de persona: "D. Juan", "D.ª Ana", "D.a Ana" (así lo escribe el BOCM), "Dña. Ana", "don Juan"
_PERSONA = re.compile(r"(?:\bD\.\s?[ªa]?|\bDña\.|\bDª)\s+[A-ZÁÉÍÓÚÑ]|\b(?:don|doña)\s+[A-ZÁÉÍÓÚÑ](?:[a-záéíóúñ]|\.)")
# (también con iniciales: "promovido por doña M.B.E")
_AYTO = re.compile(r"^AYUNTAMIENTO DE (.+?)\s*\(([^()]+)\)\s*$", re.I)
_EXPTE = re.compile(r"\bExpte?\.?:?\s*(?:n\.?º\s*)?([\w./-]*\d[\w./-]*)", re.I)
_IDENT = re.compile(r"BOCYL-D-\d{8}(?:-\d+)+")


# Palabras de empresa que también son apellidos ("Jaime Company Ventura", "Inmaculada Solar Pérez")
_APELLIDO_DUDOSO = re.compile(r"^(?:Company|Solar|Fondo|Grupo|Redes|Junta|Consejo|Colegio)$", re.I)


def es_organizacion(nombre: str) -> bool:
    encontrados = [m.group(0) for m in _ORGANIZACION.finditer(nombre)]
    if not encontrados:
        return False
    if all(_APELLIDO_DUDOSO.match(e.strip()) for e in encontrados):
        # solo hay palabras dudosas y no van delante: si es "Nombre Apellido Apellido" (3 a 5 palabras, ninguna otra
        # de negocio: "Atlántida Solar", "Excavaciones y Transportes Hermanos X" no), es una persona
        palabras = nombre.split()
        if (3 <= len(palabras) <= 5 and not re.search(r"\d", nombre)
                and not _APELLIDO_DUDOSO.match(palabras[0])
                and not any(_NEGOCIO.search(p) for p in palabras if not _APELLIDO_DUDOSO.match(p))
                and all(re.match(r"[A-ZÁÉÍÓÚÑÀÈÒÇ][a-záéíóúñàèòïüç'·-]+$|(?:de|del|la|las|los|y|i)$", p)
                        for p in palabras)):
            return False
    return True


# Palabras de nombre comercial (las empresas de los registros de renovables a menudo van sin "S.L.")
_NEGOCIO = re.compile(
    r"\b(?:energ[ií]as?|e[oó]lic[ao]s?|solar\w*|fotovoltaic\w*|renovables?|molinos?|instalaciones|servicios|"
    r"alternativas|inversiones|desarrollos?|proyectos?|promociones|construcciones|ingenier[ií]a|power|green|"
    r"wind|sun|pv|fv|psfv|holding|capital|partners|gesti[oó]n|explotaciones|agr[ií]col\w*|ganader\w*|"
    r"inmobiliari\w*|industrial\w*|hoteles?|parque|planta|bienes|herederos|biodi[eé]sel|biog[aá]s|qu[ií]mic\w*|"
    r"farma\w*|metal\w*|aceros?|recycling|reciclaj\w*|residuos|chatarr\w*|aluminios?|log[ií]stic\w*|"
    r"transportes|materiales|hormigones|[aá]ridos|canteras?)\b", re.I)


def parece_persona(nombre: str) -> bool:
    """¿Es el nombre de una persona? ('Juan Pérez Gómez' sí; 'ACCIONA', 'Molinos del Jalón', 'Rigel 860' no)."""
    if not nombre or es_organizacion(nombre) or _NEGOCIO.search(nombre) or re.search(r"\d", nombre):
        return False
    palabras = re.findall(r"[A-Za-zÁÉÍÓÚÑÜÀÈÒÏÇáéíóúñüàèòïç'·]+", nombre)
    return 2 <= len(palabras) <= 6


def interesa(titulo: str) -> bool:
    t = norm(titulo)
    if boe._FUERA.search(t) or _FUERA_LOCAL.search(t) or _PERSONA.search(titulo):
        return False
    if boe.interesa(titulo):
        return True
    return bool(_LOCAL.search(t) and _FASE.search(t))


def _titulo_y_promotor(titulo: str) -> tuple[str, str | None]:
    """Devuelve el título (con los particulares anonimizados) y la empresa promotora, si la hay."""
    promotor = None
    for m in list(_PROMOTOR.finditer(titulo))[::-1]:
        nombre = m.group(1).strip(" ,")
        if es_organizacion(nombre):
            promotor = promotor or nombre
        else:
            titulo = titulo[:m.start(1) - 1] + "un particular" + titulo[m.end(1) + 1:]
    if not promotor:
        emp = boe._EMPRESA.search(titulo)
        if emp:
            promotor = emp.group(1).strip(" ,")
    return titulo, promotor


def _nombre_propio(texto: str) -> str:
    return boe._bonito(texto.strip().title())


def _lugar(titulo: str, organismo: str) -> dict:
    lugar = boe._lugar(titulo, COMUNIDAD)
    if lugar.get("provincia") and comunidad_de(lugar["provincia"]) != COMUNIDAD:
        lugar = {"municipio": None, "provincia": None, "comunidad": None}
    ayto = _AYTO.match(organismo.strip())
    if ayto:
        prov = boe._zona_provincia(ayto.group(2))
        if prov and comunidad_de(prov) == COMUNIDAD and (not lugar["provincia"] or lugar["provincia"] == prov):
            if not lugar["municipio"] or lugar["provincia"] != prov:
                lugar["municipio"] = _nombre_propio(ayto.group(1))
            lugar["provincia"] = prov
    lugar["comunidad"] = COMUNIDAD
    return lugar


def _organo(organismo: str, suborganismo: str) -> str:
    o = _nombre_propio(organismo) if organismo.isupper() else organismo.strip()
    o = re.sub(r"\(([^()]+)\)", lambda m: "(" + _nombre_propio(m.group(1)) + ")", o)
    sub = suborganismo.strip()
    return f"{o} · {_nombre_propio(sub) if sub.isupper() else sub}" if sub else o


def leer_csv(ruta: str, desde: str) -> list[dict]:
    """Anuncios de interés publicados desde `desde` (AAAA-MM-DD)."""
    obras = []
    with open(ruta, encoding="cp1252", errors="replace", newline="") as f:
        lector = csv.reader(f, delimiter="#")
        cab = [norm(c) for c in next(lector)]
        try:
            i_fecha = cab.index("fecha publicacion")
            i_titulo, i_org = cab.index("titulo"), cab.index("organismo")
            i_sub = cab.index("suborganismo")
            i_html, i_pdf = cab.index("enlace fichero html"), cab.index("enlace fichero pdf")
        except ValueError:
            raise RuntimeError(f"el fichero del BOCYL ha cambiado de formato (columnas: {cab})")
        for r in lector:
            if len(r) < len(cab):
                continue
            try:
                fecha = datetime.strptime(r[i_fecha].strip(), "%d/%m/%Y").date().isoformat()
            except ValueError:
                continue
            titulo = " ".join(r[i_titulo].split())
            if fecha < desde or not titulo or not interesa(titulo):
                continue
            ident = _IDENT.search(r[i_html] + " " + r[i_pdf])
            if not ident:
                continue
            titulo, promotor = _titulo_y_promotor(titulo)
            lugar = _lugar(titulo, r[i_org])
            expte = _EXPTE.search(titulo)
            if not promotor:  # sin empresa conocida, la dirección podría ser la casa de un particular
                titulo = quitar_direccion(titulo)
            potencia = boe._MW.search(titulo)
            enlace = r[i_html].strip().replace("http://", "https://", 1) or None
            obras.append({
                "id": f"bocyl:{ident.group(0)}",
                "fuente": "bocyl",
                "expediente": expte.group(1).rstrip(".") if expte else ident.group(0),
                "categoria": "autorizacion",
                "estado": boe._estado(titulo),
                "titulo": titulo,
                "organo": _organo(r[i_org], r[i_sub]),
                "solicitante": promotor,
                "duracion": f"{potencia.group(1)} {potencia.group(2)}" if potencia else None,
                "municipio": lugar["municipio"],
                "provincia": lugar["provincia"],
                "comunidad": lugar["comunidad"],
                "fecha_publicacion": fecha,
                "enlace": enlace,
                "actualizado": f"{fecha}T00:00:00Z",
            })
    # Una sola ficha por anuncio: el fichero a veces repite filas, y algunos anuncios se republican
    # idénticos semanas después (se queda la primera publicación, para no avisar dos veces)
    unicas, vistos = {}, set()
    for o in sorted(obras, key=lambda x: (x["fecha_publicacion"], x["id"])):
        clave = norm(o["titulo"])
        if o["id"] in unicas or clave in vistos:
            continue
        vistos.add(clave)
        unicas[o["id"]] = o
    return list(unicas.values())


def descargar_todo(tmp: str, dias: int = DIAS_ATRAS) -> list[dict]:
    ruta = os.path.join(tmp, "bocyl.csv")
    placsp.descargar(URL, ruta)
    desde = (datetime.now(timezone.utc) - timedelta(days=dias)).date().isoformat()
    return leer_csv(ruta, desde)
