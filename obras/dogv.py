"""Proyectos privados del Diari Oficial de la Generalitat Valenciana (DOGV).

La web del DOGV se alimenta de un servicio JSON abierto (el mismo que usa su página, sin claves ni captcha para leer):
  dogv-portal/dogv?date=AAAA-MM-DD&lang=es   -> sumario del día (cabecera + disposiciones con sección y organismo)
  dogv-portal/disposicion/ID?lang=es         -> la disposición con su texto en HTML ("texto")
Se leen "III. Actos administrativos" (autorizaciones y otros asuntos) y "V. Anuncios" (urbanismo y otros): autorizaciones
ambientales integradas, instalaciones eléctricas y fotovoltaicas, programas de actuación integrada, planes... Los
ayuntamientos valencianos publican sus licencias en los BOP de Alicante, Valencia y Castellón (no leídos).
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone

from . import boja, docm
from .bopa import _NO, _SI, _texto
from .lugares import municipio_ine
from .texto import quitar_direccion

API = "https://dogv.gva.es/dogv-portal/"
PDF = "https://dogv.gva.es/datos"
COMUNIDAD = "Comunidad Valenciana"
DIAS_ATRAS = 365
_SECCION_SI = re.compile(r"^(?:III|V)\.", re.I)
_SUBSECCION_NO = re.compile(r"SUBVENCIONES|BECAS|CONTRATACI|PERSONAL|OPOSICIONES", re.I)


def _json(url: str, intentos: int = 3):
    """JSON del servicio; None si responde con error de petición (440 = día sin DOGV): eso no se reintenta."""
    for i in range(intentos):
        try:
            peticion = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (buscador de obras)",
                                                            "Accept": "application/json"})
            with urllib.request.urlopen(peticion, timeout=120) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if 400 <= e.code < 500 or i == intentos - 1:
                return None if 400 <= e.code < 500 else _fallo(e)
        except ValueError:
            return None
        except Exception as e:
            if i == intentos - 1:
                raise
        time.sleep(10 * (i + 1))
    return None


def _fallo(e: Exception):
    raise e


def candidatos(sumario: dict, dia: date) -> list[dict]:
    salida = []
    for d in (sumario or {}).get("disposiciones") or []:
        seccion = ((d.get("seccion") or {}).get("descripcion") or "")
        sub = ((d.get("subseccion") or {}).get("descripcion") or "")
        titulo = " ".join((d.get("titulo") or "").split())
        if (not _SECCION_SI.match(seccion) or _SUBSECCION_NO.search(sub) or not _SI.search(titulo)
                or _NO.search(titulo)):
            continue
        salida.append({"id": d["id"], "organismo": (d.get("organismo") or "").strip(), "sumario": titulo,
                       "cod": d.get("codigoInsercion") or str(d["id"]), "fecha": dia.isoformat(),
                       "pdf": PDF + d["urlPdf"] if d.get("urlPdf") else API + f"disposicion/{d['id']}/pdf"})
    return salida


# "...por la que se otorga a X, SL, autorización ... para una central fotovoltaica ubicada en Pilar de la Horadada de
# potencia instalada 1,5 MW, denominada FV Los Llanos" -> "Central fotovoltaica ubicada en ..., denominada FV Los Llanos"
_INSTALACION = re.compile(
    r"\b(?:para|de|a) (?:una |la |el |un )?((?:central|planta|instalaci[oó]n|parque|l[ií]nea|subestaci[oó]n|"
    r"industria|explotaci[oó]n|centro de (?:transformaci[oó]n|almacenamiento)|sistema de almacenamiento)\b.{10,220}?)"
    r"(?=, a situar|, e infraestructura|\.\s|\.?$)", re.I)


def _instalacion(sumario: str) -> str | None:
    m = _INSTALACION.search(sumario)
    if not m or re.search(r"\bplan (?:especial|parcial|general|de reforma)|\bprograma de actuaci|\bmodificaci[oó]n puntual",
                          sumario, re.I):
        return None
    texto = m.group(1).strip(" ,.")
    return texto[0].upper() + texto[1:]


def _ayuntamiento(organismo: str) -> str | None:
    m = re.match(r"Ayuntamiento de (.+?)\s*$", organismo, re.I)
    return m.group(1).strip() if m else None


def a_obra(c: dict, disposicion: dict | None) -> dict | None:
    if not disposicion:
        return None
    sumario = re.sub(r"\.?\s*(?:Exptes?\.?|Expediente|N[úu]m(?:ero)?\. expediente)\s.*$", "", c["sumario"]).strip(" .")
    sumario = re.sub(r"\.\s*[A-Z]{3,}[\w/-]*\d[\w/-]*$", "", sumario)  # "...MW. ATALFE/2024/27/03"
    cuerpo = _texto(re.sub(r"<style.*?</style>", " ", disposicion.get("texto") or "", flags=re.S))
    # se corta en la firma ("València, 27 de octubre de 2026.— El jefe del servicio...") y lo que va detrás
    cuerpo = re.split(r"\b\d{4}\.?\s*[–—-]\s*(?:El|La|Los|Las)\s|RELACI[ÓO]N (?:DE|CONCRETA)[^.]{0,40}BIENES",
                      cuerpo, maxsplit=1)[0]
    pista = _ayuntamiento(c["organismo"])
    desc = docm._descripcion(sumario)
    instalacion = None if desc else _instalacion(sumario)
    desc = desc or instalacion
    cod = c["cod"].replace("/", "-")
    o = boja.ficha(sumario, (f"Proyecto: {desc}; " if desc else "") + sumario + ". " + cuerpo, ident=f"dogv:{cod}",
                   fuente="dogv", fecha=c["fecha"], enlace=c["pdf"],
                   organo=c["organismo"] or "Generalitat Valenciana", expediente=c["cod"], comunidad=COMUNIDAD,
                   locales=True, pista=pista, titulo_completo=True)
    if not o:
        return None
    o["titulo"] = re.sub(r":\s*[•—–-]\s*", ": ", docm._pulir(o["titulo"], desc))
    if instalacion and instalacion[:25] not in o["titulo"]:
        # el sumario dice mejor qué es que el texto ("Desde el centro de protección y medida parte la línea...")
        o["titulo"] = (o["titulo"].split(": ", 1)[0] if ": " in o["titulo"] else boja._tramite(sumario)) + ": " + instalacion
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
    if not o["solicitante"]:
        o["titulo"] = quitar_direccion(o["titulo"])  # sin empresa conocida, la dirección podría ser una casa
    return o


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    for n in range(dias + 1):
        dia = hoy - timedelta(days=n)
        if dia.weekday() >= 5:
            continue
        sumario = _json(f"{API}dogv?date={dia.isoformat()}&lang=es")
        fecha = (sumario or {}).get("fechaSumario") or ""
        if fecha != dia.strftime("%d-%m-%Y"):
            continue  # sin DOGV ese día (el servicio da error o el de otra fecha)
        for c in candidatos(sumario, dia):
            o = a_obra(c, _json(f"{API}disposicion/{c['id']}?lang=es"))
            if o:
                obras[o["id"]] = o
            time.sleep(pausa)
    return [o for o in map(boja.titulo_final, obras.values()) if o]
