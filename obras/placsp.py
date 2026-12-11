"""Lectura de la Plataforma de Contratación del Sector Público (PLACSP).

Descarga las páginas del feed ATOM (formato CODICE) y convierte cada licitación
en un diccionario sencillo. Solo se quedan las que son obras (o proyectos de obra).
Solo usa la librería estándar de Python.
"""
from __future__ import annotations

import re
import shutil
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from .lugares import comunidad_de
from .lugares import _municipios, _nombre_municipio, ubicar as ubicar_texto
from .nuts import ubicar as ubicar_nuts
from .texto import norm, reconocer_zona

FEEDS = {
    # Licitaciones publicadas directamente en la Plataforma (Estado, ayuntamientos, etc.)
    "estatal": "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom",
    # Plataformas autonómicas agregadas (Madrid, Cataluña, Andalucía, País Vasco, Galicia...)
    "autonomicas": "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_1044/PlataformasAgregadasSinMenores.atom",
    # Contratos menores (obras de menos de 40.000 EUR: pequeñas reparaciones y reformas públicas)
    "menores": "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_1143/contratosMenoresPerfilesContratantes.atom",
}

ZIP_MENSUAL = {
    "estatal": "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3_{mes}.zip",
    "autonomicas": "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_1044/PlataformasAgregadasSinMenores_{mes}.zip",
    "menores": "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_1143/contratosMenoresPerfilesContratantes_{mes}.zip",
}

NS = {
    "a": "http://www.w3.org/2005/Atom",
    "cbc": "urn:dgpe:names:draft:codice:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:dgpe:names:draft:codice:schema:xsd:CommonAggregateComponents-2",
    "cpe": "urn:dgpe:names:draft:codice-place-ext:schema:xsd:CommonAggregateComponents-2",
    "cbe": "urn:dgpe:names:draft:codice-place-ext:schema:xsd:CommonBasicComponents-2",
    "at": "http://purl.org/atompub/tombstones/1.0",
}

# CPV de servicios que anuncian una obra futura (redacción de proyecto, dirección de obra).
CPV_PROYECTO = ("7122", "7124", "71247", "71248", "71520", "71521")

USER_AGENT = "buscador-obras/1.0 (datos abiertos PLACSP)"


def descargar(url: str, destino: str, intentos: int = 4, timeout: int = 400) -> None:
    """Descarga url a un fichero. Las páginas pesan varios MB y tardan en llegar."""
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as r, open(destino, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
            return
        except Exception as e:  # red inestable: reintentar con espera
            if i == intentos - 1:
                raise
            print(f"  aviso: fallo descargando ({e}); reintento {i + 2}/{intentos}")
            time.sleep(15 * (i + 1))


def a_utc(fecha: str | None) -> str | None:
    """'2026-11-30T20:07:41.554+01:00' -> '2026-11-30T19:07:41Z' (comparable como texto)."""
    if not fecha:
        return None
    try:
        d = datetime.fromisoformat(fecha.strip().replace("Z", "+00:00"))
    except ValueError:
        return fecha.strip()
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _t(el, ruta: str) -> str | None:
    if el is None:
        return None
    x = el.find(ruta, NS)
    if x is None or x.text is None:
        return None
    s = x.text.strip()
    return s or None


def _num(s: str | None) -> float | None:
    try:
        n = float(s) if s else None
    except ValueError:
        return None
    return n if n is None or n >= 0 else None


def _fecha(f: str | None, max_anios: int = 3) -> str | None:
    """Fecha AAAA-MM-DD válida o None (en origen hay erratas como '0026-05-18')."""
    if not f:
        return None
    f = f.strip()[:10]
    try:
        d = datetime.strptime(f, "%Y-%m-%d")
    except ValueError:
        return None
    if not 1990 <= d.year <= datetime.now().year + max_anios:
        return None
    return f


def importe_adjudicado(importes: list[float], presupuesto: float | None) -> float | None:
    """Suma de lo adjudicado en cada lote, sin inventar cifras.

    En acuerdos marco a veces cada lote repite el importe total: si todos coinciden se cuenta una vez.
    Si el resultado supera el presupuesto (la ley no lo permite), es un error de origen: no se da cifra."""
    if not importes:
        return None
    total = importes[0] if len(set(importes)) == 1 else sum(importes)
    if presupuesto and total > presupuesto * 1.05:
        return None
    return total


def _id_esquema(padre, ruta: str, esquema: str) -> str | None:
    if padre is None:
        return None
    for x in padre.iterfind(ruta, NS):
        if x.get("schemeName") == esquema and x.text:
            return x.text.strip()
    return None


def _sede(wp) -> str | None:
    """Ciudad y código postal de una empresa adjudicataria: 'VALENCIA', '46023' -> 'Valencia (46023)'."""
    ciudad = _t(wp, "cac:PhysicalLocation/cac:Address/cbc:CityName")
    cp = _t(wp, "cac:PhysicalLocation/cac:Address/cbc:PostalZone")
    if ciudad and (ciudad.isupper() or ciudad.islower()):
        ciudad = ciudad.title().replace(" De ", " de ").replace(" Del ", " del ").replace(" La ", " la ")
    if ciudad and norm(ciudad) in ("espana", "spain", "es", "-", "."):
        # "España (28051)": la provincia sale del código postal
        from .geo import PROVINCIAS
        ciudad = PROVINCIAS.get((cp or "")[:2]) if cp and re.fullmatch(r"\d{5}", cp) else None
        if ciudad:
            ciudad = f"provincia de {ciudad}"
    if ciudad and cp:
        return f"{ciudad} ({cp})"
    return ciudad or None


def nif_empresa(nif: str | None) -> str | None:
    """Devuelve el NIF solo si es de una empresa/entidad (empieza por letra A-W, salvo K/L/M/X/Y/Z).
    Los DNI/NIE de personas físicas (autónomos) no se guardan: son datos personales."""
    if not nif:
        return None
    n = nif.strip().upper().replace("-", "").replace(" ", "")
    if n.startswith("ES") and len(n) > 9:
        n = n[2:]
    if re.fullmatch(r"[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]", n):
        return n
    return None


def _sin_dni(nif: str | None) -> str | None:
    """El NIF del órgano tal cual, salvo que sea un DNI/NIE de persona (8 cifras y letra, o X/Y/Z...)."""
    if nif and re.fullmatch(r"(?:ES)?(?:\d{8}|[XYZ]\d{7})[A-Z]", nif.strip().upper().replace("-", "").replace(" ", "")):
        return None
    return nif


_ES_AYUNTAMIENTO = re.compile(r"\b(ayuntamiento|ajuntament|concello|udala|alcaldia|junta de gobierno local|"
                              r"gobierno de zaragoza|"  # así se llama el órgano de contratación del Ayuntamiento
                              r"pleno del|concejo|entidad local menor)\b")


_ARTICULOS = {"el", "la", "los", "las", "o", "a", "os", "as", "es", "sa", "ses", "els", "l'", "l"}


def limpiar_municipio(nombre: str | None) -> str | None:
    """'Pino (O)' -> 'O Pino'; 'Telde (Las Palmas de Gran Canaria)' -> 'Telde';
    'Cangas de Onís, Principado de Asturias' -> 'Cangas de Onís'; 'MADRID' -> 'Madrid'."""
    if not nombre:
        return None
    n = re.sub(r"\s+", " ", nombre).strip(" .,-")
    if n.isupper() and len(n) > 3:
        n = n.title()
        n = n[0] + re.sub(r"\b(De|Del|La|Las|Los|El|Y|I|D'|L'|Dels|Les)(?=[\s'])",
                          lambda x: x.group(1).lower(), n[1:])
    m = re.fullmatch(r"(.+?)\s*\(([^()]+)\)", n)
    if m:
        base, extra = m.group(1).strip(), m.group(2).strip()
        if norm(extra) in _ARTICULOS:
            art = extra[0].upper() + extra[1:]
            n = f"{art}{base}" if art.endswith("'") else f"{art} {base}"
        else:
            n = base  # lo de dentro del paréntesis suele ser la provincia
    if "," in n:
        base, extra = (x.strip() for x in n.split(",", 1))
        if norm(extra) in _ARTICULOS:
            n = f"{extra[0].upper()}{extra[1:]} {base}"
        elif reconocer_zona(re.sub(r"\d+", "", extra).strip()) or norm(extra) in ("espana", "spain"):
            n = base
    n = re.sub(r"^(?:T\.?\s?M\.?|t[ée]rmino municipal de)\s+", "", n, flags=re.I)  # 'TM Formentera'
    n = re.sub(r"\s*\b\d{5}\b\s*|(?<=[a-zA-ZáéíóúñÁÉÍÓÚÑ])\d+$", "", n).strip(" ,.-")  # códigos postales pegados
    if re.search(r"\d|^(?:c/|calle|avda|avenida|plaza|paseo|carretera)\b|\b(?:varias|ubicaciones|municipios|anexo|"
                 r"actuaciones|diversos|distintos)\b", n, re.I):
        # Una dirección o una lista: vale solo si una de sus partes es un municipio conocido
        partes = [p.strip() for p in n.split(",")]
        candidatas = []
        for parte in partes:
            candidatas += [parte, parte.rsplit(" en ", 1)[-1].strip()]
        for parte in candidatas:
            if reconocer_zona(parte) and len(partes) > 1:
                continue  # 'Sedaví, Valencia': 'Valencia' es la provincia, no el municipio
            lug = ubicar_texto(parte)
            if lug.get("municipio") and norm(lug["municipio"]) == norm(parte):
                return lug["municipio"]
        return None
    if n.isupper() and len(n) > 3:  # 'PICASSENT, Valencia' -> tras quitar la provincia, 'PICASSENT'
        return limpiar_municipio(n)
    if n and n.islower():  # 'cadiz', 'belmonte de san jose' -> el nombre oficial, con mayúsculas y tildes
        oficial = _municipios().get(norm(n))
        return _nombre_municipio(oficial[0]) if oficial else limpiar_municipio(n.upper())
    if re.search(r"\b(?:pliego|nacional|establecid[oa]|seg[uú]n|todo el|toda espa[nñ]a|[aá]mbito|varios|varias)\b",
                 n, re.I):
        return None  # 'Según lo establecido en el Pliego', 'Nacional'
    if n and reconocer_zona(n) and not ubicar_texto(n).get("municipio"):
        return None  # una isla o una provincia ('Mallorca', 'Cantabria', 'Vizcaya'), no un municipio
    if n and "/" in n:  # 'Alicante / Alacant' -> 'Alicante'
        oficial = ubicar_texto(n).get("municipio")
        if oficial and norm(oficial) in {norm(p.strip()) for p in n.split("/")}:
            return oficial
    return n or None


def situar(comunidad, provincia, ciudad_obra, subentidad, titulo, organo, ciudad_organo):
    """Decide comunidad, provincia y municipio de la obra sin inventar nada.

    Orden: lo que dice la propia obra (NUTS y ciudad) > lugar nombrado en el título > municipio del
    ayuntamiento que contrata. La sede de un organismo que no es ayuntamiento NO se usa como lugar de la obra.
    Lo que contradice la provincia/comunidad oficial (NUTS) se descarta.
    """
    if not provincia and subentidad:
        z = reconocer_zona(subentidad)
        if z and z[0] == "provincia" and (not comunidad or comunidad_de(z[1]) == comunidad):
            provincia = z[1]
            comunidad = comunidad or comunidad_de(z[1])
    municipio = limpiar_municipio(ciudad_obra)
    ciudad_organo = limpiar_municipio(ciudad_organo)
    if municipio and norm(municipio) in ("espana", "spain"):
        municipio = None
    if municipio and provincia:  # un municipio conocido de otra provincia es un error del anuncio: se descarta
        lug = ubicar_texto(municipio)
        if lug["provincia"] and lug["provincia"] != provincia:
            municipio = None
    es_ayto = bool(organo and _ES_AYUNTAMIENTO.search(norm(organo)))
    if not municipio or not provincia:
        for texto in (titulo, organo if es_ayto else None):
            lug = ubicar_texto(texto, pista=provincia or comunidad)
            if not lug["provincia"]:
                continue
            if (comunidad and lug["comunidad"] != comunidad) or (provincia and lug["provincia"] != provincia):
                continue
            provincia, comunidad = lug["provincia"], lug["comunidad"]
            municipio = municipio or lug["municipio"]
            if municipio:
                break
    if not municipio and es_ayto and ciudad_organo:
        lug = ubicar_texto(ciudad_organo.title() if ciudad_organo.isupper() else ciudad_organo)
        if not provincia or lug["provincia"] in (None, provincia):
            municipio = ciudad_organo
    return comunidad, provincia, municipio


def leer_pagina(ruta_fichero: str, fuente: str):
    """Devuelve (obras, borradas, url_siguiente, fechas_entradas, feed_updated)."""
    raiz = ET.parse(ruta_fichero).getroot()
    siguiente = None
    for l in raiz.findall("a:link", NS):
        if l.get("rel") == "next":
            siguiente = l.get("href")
    feed_updated = a_utc(_t(raiz, "a:updated"))

    obras, fechas = [], []
    for e in raiz.findall("a:entry", NS):
        act = a_utc(_t(e, "a:updated"))
        if act:
            fechas.append(act)
        o = leer_entrada(e, fuente)
        if o:
            obras.append(o)

    borradas = []
    for d in raiz.findall("at:deleted-entry", NS):
        borradas.append((d.get("ref"), a_utc(d.get("when"))))
    return obras, borradas, siguiente, fechas, feed_updated


def leer_entrada(e, fuente: str) -> dict | None:
    cfs = e.find("cpe:ContractFolderStatus", NS)
    if cfs is None:
        return None
    pp = cfs.find("cac:ProcurementProject", NS)
    tipo = _t(pp, "cbc:TypeCode")
    cpvs = []
    for c in cfs.iterfind(".//cac:RequiredCommodityClassification/cbc:ItemClassificationCode", NS):
        if c.text and c.text.strip() not in cpvs:
            cpvs.append(c.text.strip())

    if tipo == "3" or any(c.startswith("45") for c in cpvs):
        categoria = "menor" if fuente == "menores" else "obra"
    elif any(c.startswith(CPV_PROYECTO) for c in cpvs):
        categoria = "proyecto"
    else:
        return None

    party = cfs.find("cpe:LocatedContractingParty/cac:Party", NS)
    loc = pp.find("cac:RealizedLocation", NS) if pp is not None else None
    if loc is None:  # en contratos por lotes el lugar puede venir solo dentro de cada lote
        loc = cfs.find("cac:ProcurementProjectLot/cac:ProcurementProject/cac:RealizedLocation", NS)

    importe = _num(_t(pp, "cac:BudgetAmount/cbc:TaxExclusiveAmount")) or _num(
        _t(pp, "cac:BudgetAmount/cbc:EstimatedOverallContractAmount"))

    dur = pp.find("cac:PlannedPeriod/cbc:DurationMeasure", NS) if pp is not None else None
    duracion = None
    if dur is not None and dur.text:
        unidad = {"MON": "meses", "DAY": "días", "ANN": "años"}.get(dur.get("unitCode"), dur.get("unitCode") or "")
        duracion = f"{dur.text.strip()} {unidad}".strip()

    fin = _fecha(_t(cfs, "cac:TenderingProcess/cac:TenderSubmissionDeadlinePeriod/cbc:EndDate"), max_anios=12)
    hora = _t(cfs, "cac:TenderingProcess/cac:TenderSubmissionDeadlinePeriod/cbc:EndTime")
    plazo = f"{fin} {hora[:5]}" if fin and hora else fin

    pubs = [f for f in (_fecha(x.text) for x in cfs.iterfind("cpe:ValidNoticeInfo//cbc:IssueDate", NS)) if f]

    ganadores, nifs, importes_adj, fechas_adj, sedes = [], [], [], [], []
    for tr in cfs.findall("cac:TenderResult", NS):
        wp = tr.find("cac:WinningParty", NS)
        nombre = _t(wp, "cac:PartyName/cbc:Name")
        if nombre and nombre not in ganadores:
            ganadores.append(nombre)
            nif = nif_empresa(_id_esquema(wp, "cac:PartyIdentification/cbc:ID", "NIF"))
            if nif:
                nifs.append(nif)
                sede = _sede(wp)
                if sede and sede not in sedes:
                    sedes.append(sede)
        imp = _num(_t(tr, "cac:AwardedTenderedProject/cac:LegalMonetaryTotal/cbc:TaxExclusiveAmount"))
        if imp:
            importes_adj.append(imp)
        f = _fecha(_t(tr, "cbc:AwardDate"))
        if f:
            fechas_adj.append(f)

    nuts = _t(loc, "cbc:CountrySubentityCode")
    comunidad, provincia = ubicar_nuts(nuts)
    titulo = _t(pp, "cbc:Name") or _t(e, "a:title")
    organo = _t(party, "cac:PartyName/cbc:Name")
    comunidad, provincia, municipio = situar(comunidad, provincia, _t(loc, "cac:Address/cbc:CityName"),
                                             _t(loc, "cbc:CountrySubentity"), titulo, organo,
                                             _t(party, "cac:PostalAddress/cbc:CityName"))

    enlace = None
    l = e.find("a:link", NS)
    if l is not None:
        enlace = l.get("href")

    return {
        "id": _t(e, "a:id"),
        "fuente": fuente,
        "expediente": _t(cfs, "cbc:ContractFolderID"),
        "categoria": categoria,
        "estado": _t(cfs, "cbe:ContractFolderStatusCode"),
        "titulo": titulo,
        "organo": organo,
        # algún ayuntamiento pequeño pone el DNI del alcalde en vez del CIF: ese no se guarda
        "organo_nif": _sin_dni(_id_esquema(party, "cac:PartyIdentification/cbc:ID", "NIF")),
        "organo_telefono": _t(party, "cac:Contact/cbc:Telephone"),
        "organo_email": _t(party, "cac:Contact/cbc:ElectronicMail"),
        "organo_ciudad": _t(party, "cac:PostalAddress/cbc:CityName"),
        "organo_cp": _t(party, "cac:PostalAddress/cbc:PostalZone"),
        "tipo_contrato": tipo,
        "cpv": ",".join(cpvs) or None,
        "importe": importe,
        "importe_con_iva": _num(_t(pp, "cac:BudgetAmount/cbc:TotalAmount")),
        "comunidad": comunidad,
        "provincia": provincia,
        "nuts": nuts,
        "municipio": municipio,
        "duracion": duracion,
        "plazo_ofertas": plazo,
        "fecha_publicacion": min(pubs) if pubs else None,
        "adjudicataria": "; ".join(ganadores) or None,
        "adjudicataria_nif": "; ".join(nifs) or None,
        "adjudicataria_sede": "; ".join(sedes) or None,
        "importe_adjudicacion": importe_adjudicado(importes_adj, importe),
        "fecha_adjudicacion": max(fechas_adj) if fechas_adj else None,
        "enlace": enlace,
        "actualizado": a_utc(_t(e, "a:updated")),
    }
