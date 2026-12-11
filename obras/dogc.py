"""Proyectos privados del Diari Oficial de la Generalitat de Catalunya (DOGC).

La web del DOGC se alimenta de un servicio JSON abierto (POST, sin claves ni captcha):
  portaldogc.gencat.cat/eadop-rest/api/dogc/summaryDOGC   numDOGC=N&language=es -> sumario del número N
  portaldogc.gencat.cat/eadop-rest/api/dogc/documentDOGC  documentId=ID&language=es -> el texto en HTML
Los números son consecutivos (uno por día de boletín; un número que no existe da error 500): el último se busca por
bisección. Se leen "Anuncios" y "Administración local" (autorizaciones de renovables, ambientales de granjas e
industrias, gas, informaciones públicas) y, de "Disposiciones generales", los edictos de las comisiones territoriales
de urbanismo (su título solo dice el municipio: el plan concreto va en el texto, tras "Exp.:").
Los ayuntamientos catalanes publican sus licencias en los BOP (el de Barcelona, por el CIDO, no las trae).
"""
from __future__ import annotations

import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

from . import boja, docm
from .bopa import _NO, _SI, _texto
from .lugares import municipio_ine
from .texto import quitar_direccion

API = "https://portaldogc.gencat.cat/eadop-rest/api/dogc/"
FICHA = "https://dogc.gencat.cat/es/document-del-dogc/?documentId={id}"
COMUNIDAD = "Cataluña"
DIAS_ATRAS = 365
_SECCIONES = ("Anuncios", "Administración local", "Disposiciones generales")
# el servidor solo ofrece cifrados antiguos que Python 3.10+ rechaza por defecto: se baja el nivel de seguridad de los
# cifrados (el certificado se sigue verificando)
_TLS = ssl.create_default_context()
_TLS.set_ciphers("DEFAULT:@SECLEVEL=1")
_TRAMITADOR = re.compile(r"(?:Direcci[oó]n General|Departamento|Servicio Territorial|Oficina de Gesti[oó]n|"
                         r"Generalitat|Comisi[oó]n Territorial)\b", re.I)
_URBANISMO = re.compile(r"Comisi[oó]n Territorial de Urbanismo .*referente al municipio de (.+?)\s*$", re.I)


def _post(servicio: str, datos: dict, intentos: int = 3):
    """JSON del servicio; None si no existe (error 4xx/500 con 'No existe')."""
    cuerpo = urllib.parse.urlencode(datos).encode()
    for i in range(intentos):
        try:
            peticion = urllib.request.Request(API + servicio, data=cuerpo, method="POST",
                                              headers={"User-Agent": "Mozilla/5.0 (buscador de obras)",
                                                       "Accept": "application/json"})
            with urllib.request.urlopen(peticion, timeout=120, context=_TLS) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            texto = e.read().decode("utf-8", "replace") if e.fp else ""
            e.close()
            if "No existe" in texto or 400 <= e.code < 500:
                return None
            if i == intentos - 1:
                raise
        except ValueError:
            return None
        except Exception:
            if i == intentos - 1:
                raise
        time.sleep(10 * (i + 1))
    return None


def sumario(num: int) -> dict | None:
    datos = _post("summaryDOGC", {"numDOGC": str(num), "language": "es"})
    sumaris = (datos or {}).get("sumaris") or []
    return sumaris[0] if sumaris else None


def _fecha(s: dict) -> date | None:
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})$", (s or {}).get("dateDOGC") or "")
    return date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None


def ultimo(desde: int = 9800) -> int:
    """Último número publicado: se sube a saltos hasta pasarse y luego bisección."""
    bajo, paso = desde, 64
    while not sumario(bajo):
        bajo -= paso  # por si el punto de partida aún no existe
    alto = bajo + paso
    while sumario(alto):
        bajo, alto = alto, alto + paso
    while alto - bajo > 1:
        medio = (bajo + alto) // 2
        if sumario(medio):
            bajo = medio
        else:
            alto = medio
    return bajo


def candidatos(s: dict, dia: date) -> list[dict]:
    salida = []
    for seccion in (s or {}).get("section") or []:
        nombre = seccion.get("title") or ""
        if nombre not in _SECCIONES:
            continue
        for cabecera in seccion.get("header") or []:
            organismo = (cabecera.get("title") or "").strip()
            for doc in cabecera.get("document") or []:
                titulo = _texto(doc.get("title") or "")  # trae etiquetas: "Baterías <i>stand alone</i>"
                ident = re.search(r"documentId=(\d+)", doc.get("linkDownloadDocumentPDF") or "")
                if not ident:
                    continue
                urbanismo = _URBANISMO.search(titulo)
                if nombre == "Disposiciones generales" and not urbanismo:
                    continue
                if not urbanismo and (not _SI.search(titulo) or _NO.search(titulo)
                                      or re.search(r"bienes y (?:los )?derechos", titulo, re.I)):
                    continue
                salida.append({"id": ident.group(1), "organismo": organismo, "sumario": titulo,
                               "fecha": dia.isoformat(), "municipio_ctu": urbanismo.group(1) if urbanismo else None,
                               "local": nombre == "Administración local"})
    return salida


def _ayuntamiento(organismo: str) -> str | None:
    m = re.match(r"Ayuntamiento de (.+?)\s*$", organismo, re.I)
    return m.group(1).strip() if m else None


def a_obra(c: dict, documento: dict | None) -> dict | None:
    if not documento:
        return None
    cuerpo = _texto(re.sub(r"<style.*?</style>", " ", documento.get("textDocument") or "", flags=re.S))
    # firma ("Barcelona, 9 de noviembre de 2026 - El director...") y lo que va detrás (relaciones de bienes)
    cuerpo = re.split(r"\b\d{4}\s*[–—-]\s*(?:El|La|Los|Las)\s|RELACI[ÓO]N (?:DE|CONCRETA)[^.]{0,40}BIENES",
                      cuerpo, maxsplit=1)[0]
    sumario = c["sumario"]
    pista = c["municipio_ctu"] or _ayuntamiento(c["organismo"])
    if c["municipio_ctu"]:
        # "Exp.: 2025 / 088453 / T Plan especial centro de culto en la calle..., en el término municipal de Tarragona"
        m = re.search(r"Exp(?:ediente)?\.?:\s*[\d\s/]+[A-Z]?\s+(.{8,250}?)(?=\s+(?:Vist[ao]s?|Visto|De acuerdo|"
                      r"La Comisi|Exp\.?:)|$)", cuerpo)
        if not m:
            return None
        sumario = "Aprobación de plan urbanístico: " + m.group(1).strip(" .")
    sumario = re.sub(r"^(?:Resoluci[oó]n|Edicto|Anuncio) [A-Z]{2,4}/\d+/\d{4}, de \d{1,2} de \w+,\s*", "", sumario)
    desc = docm._descripcion(sumario)
    o = boja.ficha(sumario, (f"Proyecto: {desc}; " if desc else "") + sumario + ". " + cuerpo, ident=f"dogc:{c['id']}",
                   fuente="dogc", fecha=c["fecha"], enlace=FICHA.format(id=c["id"]),
                   organo=c["organismo"] or "Generalitat de Catalunya", expediente=c["id"], comunidad=COMUNIDAD,
                   locales=True, pista=pista, titulo_completo=True)
    if not o:
        return None
    o["titulo"] = re.sub(r":\s*[•—–-]\s*", ": ", docm._pulir(o["titulo"], desc))
    # "...en el término municipal de Alcarràs (exp; por la que se hace público el Acuerdo..." -> sin la cola
    o["titulo"] = re.sub(r"\s*(?:\((?:exp|expediente)\b.*|;\s*(?:por (?:la|el) que|de (?:informe|declaraci|resoluci)).*)$",
                         "", o["titulo"], flags=re.I).rstrip(" ,.;")
    if pista and (not o["municipio"] or o.get("comunidad") != COMUNIDAD):
        ine = municipio_ine(pista, None, COMUNIDAD)
        if ine:
            o["municipio"], o["provincia"] = ine
            o["comunidad"] = COMUNIDAD
    if o.get("comunidad") != COMUNIDAD:
        o["municipio"] = o["provincia"] = None
        o["comunidad"] = COMUNIDAD
    if o["municipio"] and not o.get("provincia"):
        ine = municipio_ine(o["municipio"].split(",")[0].strip(), None, COMUNIDAD)
        o["provincia"] = ine[1] if ine else None
    if o["solicitante"] and _TRAMITADOR.match(o["solicitante"]):
        o["solicitante"] = None  # quien tramita ("Dirección General de Energía, en idéntica fecha"), no quien promueve
    if re.match(r"[^:]{0,60}:\s*Interposici[oó]n del recurso", o["titulo"]):
        return None
    if not o["solicitante"]:
        o["titulo"] = quitar_direccion(o["titulo"])  # sin empresa conocida, la dirección podría ser una casa
    return o


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    desde = hoy - timedelta(days=dias)
    obras = {}
    num = ultimo()
    fallos = 0
    while num > 0 and fallos < 10:
        s = sumario(num)
        num -= 1
        dia = _fecha(s)
        if not dia:
            fallos += 1
            continue
        fallos = 0
        if dia > hoy:
            continue
        if dia < desde:
            break
        for c in candidatos(s, dia):
            o = a_obra(c, _post("documentDOGC", {"documentId": c["id"], "language": "es"}))
            if o:
                obras[o["id"]] = o
            time.sleep(pausa)
    return [o for o in map(boja.titulo_final, obras.values()) if o]
