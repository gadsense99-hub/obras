"""Proyectos del Butlletí Oficial de la Província de Barcelona (BOPB, Diputació de Barcelona).

Publican los 311 ayuntamientos de la provincia: planes urbanísticos, proyectos de urbanización y de obras, proyectos de
actuación específica en suelo no urbanizable, licencias ambientales... El sumario de cada día
(/anteriors/AAAA-MM-DD) se puede filtrar por tipo de anuncio: se leen «Urbanisme» (110) y «Altres informacions
públiques» (120), 20 anuncios por página. De cada uno: anunciante, resumen (en catalán), número de registro y fecha.
El texto solo está en PDF: no hay promotor. Se usan las reglas del BOP de Girona.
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

WEB = "https://bop.diba.cat"
DIA = WEB + "/anteriors/{d:%Y-%m-%d}{pagina}?bopb_dia%5BtipusAnunci%5D={tipo}"
TIPOS = (110, 120)  # Urbanisme, Altres informacions públiques
COMUNIDAD = "Cataluña"
PROVINCIA = "Barcelona"
DIAS_ATRAS = 365

_ANUNCIO = re.compile(r'<h3 class="card-title[^"]*">\s*<a href="(?P<url>/anunci/(?P<id>\d+)/[^"]*)"[^>]*>(?P<org>.*?)</a>'
                      r'\s*</h3>\s*<p>(?P<sum>.*?)</p>(?P<resto>.*?)(?=<h3 class="card-title|</main>)', re.S)


def _texto(fragmento: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())


def anuncios(pagina: str) -> list[dict]:
    salida = []
    for m in _ANUNCIO.finditer(pagina):
        resto = _texto(m.group("resto"))
        registro = re.search(r"Registre\s*:\s*(\d+)", resto)
        fecha = re.search(r"Data de publicaci\S*\s*:\s*(\d{2})/(\d{2})/(\d{4})", resto)
        if not fecha:
            continue
        salida.append({"id": m.group("id"), "url": WEB + m.group("url").split("/", 3)[0] + "/anunci/" + m.group("id"),
                       "organismo": _texto(m.group("org")), "sumario": _texto(m.group("sum")),
                       "registro": registro.group(1) if registro else m.group("id"),
                       "fecha": f"{fecha.group(3)}-{fecha.group(2)}-{fecha.group(1)}"})
    return salida


def leer_dia(dia: date) -> list[dict] | None:
    """Anuncios del día; None si la web no responde (tiene caídas: avisado por el propio BOPB)."""
    salida = []
    for tipo in TIPOS:
        for n in range(1, 8):
            try:
                datos = _leer(DIA.format(d=dia, pagina="" if n == 1 else f"/{n}", tipo=tipo), intentos=2)
            except Exception:
                return None
            if not datos:
                break
            pagina = datos.decode("utf-8", "replace")
            trozo = anuncios(pagina)
            salida += trozo
            if not re.search(rf'href="/anteriors/{dia:%Y-%m-%d}/{n + 1}[?"]', pagina) or not trozo:
                break
    return salida


def _municipio(organismo: str) -> tuple[str, str] | None:
    ayto = re.match(r"Ajuntament (de |d'|del |dels )(.+?)(?:\.\s.*)?$", organismo, re.I)
    if not ayto:
        return None
    nombre = ({"del ": "el ", "dels ": "els "}.get(ayto.group(1).lower(), "")) + ayto.group(2)
    for prueba in (nombre, ayto.group(2), re.split(r",| i ", nombre)[0]):
        ine = municipio_ine(prueba, PROVINCIA, COMUNIDAD)
        if ine:
            return ine
    return None


def a_obra(a: dict) -> dict | None:
    s = norm(a["sumario"])
    if not bopgi._SI.search(s) or bopgi.descartado(s):
        return None
    titulo = bopgi.limpiar(a["sumario"])
    if len(titulo) < 25:
        return None
    if len(titulo) > 230:
        titulo = titulo[:229].rsplit(" ", 1)[0] + "…"
    if bopgi._PRIVADO.search(s):
        categoria, estado = "autorizacion", bopgi._estado(s)
        titulo = bopgi.sin_adreca(titulo)  # trámite privado: sin la dirección de la finca
    else:
        categoria, estado = "proyecto", "INFO_PUBLICA"
    ine = _municipio(a["organismo"])
    return {"id": f"bopbcn:{a['registro']}", "fuente": "bopbcn", "expediente": a["registro"],
            "categoria": categoria, "estado": estado, "titulo": titulo, "organo": a["organismo"] or "Diputació de Barcelona",
            "solicitante": None, "duracion": None,
            "municipio": ine[0] if ine else None, "provincia": PROVINCIA, "comunidad": COMUNIDAD,
            "fecha_publicacion": a["fecha"], "enlace": a["url"], "actualizado": f"{a['fecha']}T00:00:00Z"}


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    fallos = 0
    for n in range(dias + 1):
        dia = hoy - timedelta(days=n)
        if dia.weekday() >= 5:
            continue
        leidos = leer_dia(dia)
        if leidos is None:
            fallos += 1
            if fallos >= 3:  # la web está caída: lo que falte se lee otro día (la marca de la fuente no avanza)
                if not obras:
                    raise RuntimeError("El BOP de Barcelona no responde")
                break
            continue
        fallos = 0
        for a in leidos:
            o = a_obra(a)
            if o:
                obras[o["id"]] = o
        time.sleep(pausa)
    return list(obras.values())

