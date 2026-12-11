"""Proyectos del Butlletí Oficial de la Província de Tarragona (BOPT, Diputació de Tarragona).

Publican los ayuntamientos y consejos comarcales de la provincia: proyectos de obras municipales, proyectos de
actuación específica en suelo no urbanizable, licencias ambientales, planes urbanísticos... El sumario de cada día es
un PDF (/bopt/web/sumari-del-dia/AAAA-MM-DD) con un enlace a la página de cada anuncio (/bopt/web/anunci/ID), que
trae el resumen («Projecte de reforma del bar de la piscina municipal. Aprovació definitiva.»), el anunciante, el
tipo de anuncio, la fecha y el número de registro. El texto completo solo está en PDF: no hay promotor. Los resúmenes
están en catalán, como los del BOP de Girona: se usan sus mismas reglas.
"""
from __future__ import annotations

import html
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import bopgi
from .bocm import _leer
from .lugares import municipio_ine
from .texto import norm

WEB = "https://www.dipta.cat/bopt/web"
SUMARIO = WEB + "/sumari-del-dia/{d:%Y-%m-%d}"
ANUNCIO = WEB + "/anunci/{id}"
COMUNIDAD = "Cataluña"
PROVINCIA = "Tarragona"
DIAS_ATRAS = 180  # cada día son ~60 páginas de anuncio: la primera carga se queda en medio año

_ID = re.compile(rb"/bopt/web/anunci/(\d+)")


def _texto(fragmento: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())


def anuncios_del_dia(dia: date) -> list[str]:
    """Números de anuncio del sumario en PDF de ese día (vacío si no hubo boletín)."""
    try:
        datos = _leer(SUMARIO.format(d=dia), intentos=2)
    except Exception:  # un día sin boletín da error 500
        return []
    if not datos or not datos.startswith(b"%PDF"):
        return []
    vistos = []
    for i in _ID.findall(datos):
        i = i.decode()
        if i not in vistos:
            vistos.append(i)
    return vistos


def leer_anuncio(ident: str) -> dict | None:
    datos = _leer(ANUNCIO.format(id=ident))
    if not datos:
        return None
    pagina = datos.decode("utf-8", "replace")
    titulo = re.search(r"<h1[^>]*>(.*?)</h1>", pagina, re.S)
    texto = _texto(re.sub(r"<(script|style).*?</\1>", "", pagina, flags=re.S))
    org = re.search(r"Anunciant:\s*(.+?)\s+Tipus d", texto)
    tipo = re.search(r"Tipus d.anunci:\s*(.+?)\s+Data de publicaci", texto)
    fecha = re.search(r"Data de publicaci\S*:\s*(\d{2})/(\d{2})/(\d{4})", texto)
    registro = re.search(r"N\S*mero de Registre:\s*([\d-]+)", texto)
    if not (titulo and fecha):
        return None
    return {"id": ident, "sumario": _texto(titulo.group(1)), "organismo": org.group(1) if org else "",
            "tipo": tipo.group(1) if tipo else "", "registro": registro.group(1) if registro else ident,
            "fecha": f"{fecha.group(3)}-{fecha.group(2)}-{fecha.group(1)}", "url": ANUNCIO.format(id=ident)}


def interesa(a: dict) -> bool:
    s = norm(a["sumario"])
    if re.search(r"personal|ordenances fiscals|subhast|edictes judicials|pressupost", norm(a["tipo"])):
        return False
    return bool(bopgi._SI.search(s)) and not bopgi.descartado(s)


def _organismo(nombre: str) -> str:
    """'AJUNTAMENT LLOAR, EL' -> 'Ajuntament del Lloar'; 'AJUNTAMENT MÓRA D'EBRE' -> 'Ajuntament de Móra d'Ebre'."""
    m = re.match(r"AJUNTAMENT\s+(.+?)(?:,\s*(EL|LA|ELS|LES|L'))?\s*$", nombre.strip(), re.I)
    if not m:
        return bopgi._organismo(nombre)
    lugar = bopgi._organismo(m.group(1))
    articulo = (m.group(2) or "").lower()
    if articulo:
        lugar = (articulo if articulo == "l'" else articulo + " ") + lugar
    prep = {"el ": "del ", "els ": "dels "}.get(articulo + " " if articulo and articulo != "l'" else "", "de ")
    if prep != "de ":
        lugar = lugar.split(" ", 1)[1]
        return f"Ajuntament {prep}{lugar}"
    return f"Ajuntament {'d' + chr(39) if re.match(r'[aeiouàèéíòóú]', lugar, re.I) else 'de '}{lugar}"


def _municipio(organismo: str) -> tuple[str, str] | None:
    m = re.match(r"AJUNTAMENT\s+(.+?)(?:,\s*(EL|LA|ELS|LES|L'))?\s*$", organismo.strip(), re.I)
    if not m:
        return None
    nombre = ((m.group(2) + " ") if m.group(2) and m.group(2) != "L'" else (m.group(2) or "")) + m.group(1)
    for prueba in (nombre, m.group(1), re.split(r" I |,", m.group(1))[0]):
        ine = municipio_ine(prueba, PROVINCIA, COMUNIDAD)
        if ine:
            return ine
    return None


def a_obra(a: dict) -> dict | None:
    titulo = bopgi.limpiar(re.sub(r"\.?\s*Anunci en PDF\s*$", "", a["sumario"]))
    if len(titulo) < 25:
        return None
    if len(titulo) > 230:
        titulo = titulo[:229].rsplit(" ", 1)[0] + "…"
    s = norm(a["sumario"])
    if bopgi._PRIVADO.search(s):
        categoria, estado = "autorizacion", bopgi._estado(s)
        titulo = bopgi.sin_adreca(titulo)  # trámite privado: sin la dirección de la finca
    else:
        categoria, estado = "proyecto", "INFO_PUBLICA"
    ine = _municipio(a["organismo"])
    return {"id": f"boptgn:{a['registro']}", "fuente": "boptgn", "expediente": a["registro"],
            "categoria": categoria, "estado": estado, "titulo": titulo,
            "organo": _organismo(a["organismo"]) if a["organismo"] else "Diputació de Tarragona",
            "solicitante": None, "duracion": None,
            "municipio": ine[0] if ine else None, "provincia": PROVINCIA, "comunidad": COMUNIDAD,
            "fecha_publicacion": a["fecha"], "enlace": a["url"], "actualizado": f"{a['fecha']}T00:00:00Z"}


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.2) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    for n in range(min(dias, DIAS_ATRAS) + 1):
        dia = hoy - timedelta(days=n)
        if dia.weekday() >= 5:
            continue
        for ident in anuncios_del_dia(dia):
            a = leer_anuncio(ident)
            if a and interesa(a):
                o = a_obra(a)
                if o:
                    obras[o["id"]] = o
            time.sleep(pausa)
    return list(obras.values())
