"""Proyectos del Boletín Oficial de Gipuzkoa (BOG, Diputación Foral de Gipuzkoa).

El sumario de cada día es una página estática (gao-bog/castell/bog/AAAA/MM/DD/bcAAMMDD.htm, en latin-1; sin boletín
no existe) con secciones (li.seccion), organismos (li.organismo) y, de cada anuncio, su título (titulo_anuncio) y el
enlace al texto en HTML (cNNNNNNN.htm, solo en castellano). El texto acaba en la firma ("Zarautz, a 27 de noviembre de
2026.—El alcalde."). Se analiza como el BOJA (obras/boja.py), con los filtros del BOPA y los arreglos del BOTHA.
"""
from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urljoin

from . import boja, bopa, botha, docm
from .bocm import _leer
from .lugares import municipio_ine
from .texto import nombre_organismo

WEB = "https://egoitza.gipuzkoa.eus/gao-bog/"
SUMARIO = WEB + "castell/bog/{d:%Y/%m/%d}/bc{d:%y%m%d}.htm"
COMUNIDAD = "País Vasco"
PROVINCIA = "Gipuzkoa"
DIAS_ATRAS = 365
_PIEZA = re.compile(r'<li class="seccion">\s*<p>(?P<sec>.*?)</p>|<li class="organismo">\s*<a name="\d+">(?P<org>.*?)</a>|'
                    r'<div class="titulo_anuncio">(?P<sum>.*?)</div>.*?<a class="descarga_html" href="(?P<url>[^"]+)"',
                    re.S)
_SECCION_NO = re.compile(r"DISPOSICIONES GENERALES|AUTORIDADES|ADMINISTRACI[OÓ]N DE JUSTICIA|PARTICULARES", re.I)


def candidatos(pagina: str, dia: date) -> list[dict]:
    salida, seccion, organismo = [], "", ""
    base = SUMARIO.format(d=dia)
    for m in _PIEZA.finditer(pagina):
        if m.group("sec") is not None:
            seccion, organismo = bopa._texto(m.group("sec")), ""
        elif m.group("org") is not None:
            organismo = bopa._texto(m.group("org"))
        else:
            sumario = bopa._texto(m.group("sum")).strip(" .")
            if (not _SECCION_NO.search(seccion) and bopa._SI.search(sumario) and not bopa._NO.search(sumario)):
                url = urljoin(base, m.group("url"))
                cod = re.search(r"/c(\d+)\.htm$", url)
                salida.append({"organismo": organismo, "sumario": sumario, "url": url, "fecha": dia.isoformat(),
                               "cod": f"{dia.year}-{cod.group(1) if cod else url.rsplit('/', 1)[-1]}"})
    return salida


def _cuerpo(datos: bytes, organismo: str) -> str:
    texto = bopa._texto(re.sub(r"<script.*?</script>|<style.*?</style>", " ", datos.decode("latin-1"), flags=re.S))
    # cabecera: "Gipuzkoako Aldizkari Ofiziala 234 Miércoles, a 9 de diciembre de 2026 3 ADMINISTRACIÓN LOCAL AYUNTAMIENTO DE X"
    inicio = texto.find(organismo[:40]) if organismo else -1
    if inicio >= 0:
        texto = texto[inicio + len(organismo):]
    else:
        texto = re.sub(r"^.*?\d{4}\s+\d+\s+", "", texto[:400], count=1) + texto[400:]
    firma = botha._FIRMA.search(texto)
    return (texto[:firma.start()] if firma else texto[:4000]).strip(" .")


def _ayuntamiento(organismo: str) -> str | None:
    m = re.match(r"Ayuntamiento de (.+?)\s*$", organismo.strip(), re.I)
    if not m:
        return None
    r = municipio_ine(m.group(1).strip().title(), PROVINCIA, COMUNIDAD)
    return r[0] if r else None


def a_obra(c: dict, datos: bytes | None) -> dict | None:
    if not datos:
        return None
    sumario = re.sub(r"\.?\s*Exptes?\.?\s.*$", "", c["sumario"]).strip(" .")
    sumario = sumario[0].upper() + sumario[1:] if sumario else sumario
    cuerpo = _cuerpo(datos, c["organismo"])
    organo = nombre_organismo(c["organismo"]) or "Diputación Foral de Gipuzkoa"
    if re.match(r"Departamento\b", organo):
        organo = f"Diputación Foral de Gipuzkoa ({organo})"
    pista = _ayuntamiento(organo)
    desc = docm._descripcion(sumario)
    o = boja.ficha(sumario, (f"Proyecto: {desc}; " if desc else "") + sumario + ". " + cuerpo,
                   ident=f"bog:{c['cod']}", fuente="bog", fecha=c["fecha"], enlace=c["url"], organo=organo,
                   expediente=c["cod"], comunidad=COMUNIDAD, locales=True, pista=pista, titulo_completo=True)
    if not o:
        return None
    botha.pulir(o, desc)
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
            continue
        datos = _leer(SUMARIO.format(d=dia))
        if not datos:
            continue
        pagina = datos.decode("latin-1")
        if not re.search(rf"{dia:%d-%m-%Y},(?:&nbsp;|\s)*N[uú]mero", pagina):
            continue
        for c in candidatos(pagina, dia):
            o = a_obra(c, _leer(c["url"]))
            if o:
                obras[o["id"]] = o
            time.sleep(pausa)
    return [o for o in map(boja.titulo_final, obras.values()) if o]
