"""Proyectos privados del Diario Oficial de Galicia (DOG).

El DOG publica cada día su sumario por secciones en páginas con la fecha en la dirección
(https://www.xunta.gal/dog/Publicados/AAAA/AAAAMMDD/SeccionesN_es.html, N = 1, 2, 3...) y cada anuncio en HTML, en
castellano. Se leen «III. Otras disposiciones» y «VI. Anuncios» (sin «c) Otros anuncios», que son de particulares,
notarías y comunidades), y se eligen las informaciones públicas y autorizaciones que suelen ser un proyecto concreto:
parques eólicos y solares, líneas, industrias, granjas, concesiones, planes y licencias municipales...
Después se lee su texto y se analiza igual que el BOJA (obras/boja.py): qué se hace, quién lo promueve (solo
empresas: los particulares no se nombran), dónde.
"""
from __future__ import annotations

import csv
import functools
import html
import os
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import boja, docm
from .bocm import _leer
from .lugares import municipio_ine, ubicar
from .texto import norm

WEB = "https://www.xunta.gal"
SECCION = WEB + "/dog/Publicados/{dia:%Y}/{dia:%Y%m%d}/Secciones{n}_es.html"
COMUNIDAD = "Galicia"
DIAS_ATRAS = 365
_ENTRADA = re.compile(r'<p class="dog-toc-nivel-1">(?P<n1>.*?)</p>|<p class="dog-toc-nivel-2">(?P<n2>.*?)</p>|'
                      r'<p class="dog-toc-organismo">(?P<org>.*?)</p>|'
                      r'<li class="dog-toc-sumario"><a href="(?P<url>[^"]+_es\.html)"[^>]*>(?P<sum>.*?)</a>', re.S)
# Lo que puede ser un proyecto concreto...
_SI = re.compile(r"informaci[oó]n p[uú]blica|autorizaci[oó]n|licencia|proyecto|parque e[oó]lico|planta|"
                 r"instalaci[oó]n|impacto ambiental|plan (?:especial|parcial)|urbaniza|concesi[oó]n", re.I)
# ...y lo que no lo es (o ya no lo será: denegaciones, archivos, caducidades)
_NO = re.compile(r"corrige el error|correcci[oó]n de errores|notific|emplaza(?!miento (?:en|de la|del)\b)|deneg|archiv|desist|caducidad|extinci[oó]n|extingue|revoca|sancion|requerimiento|"
                 r"parejas de hecho|justicia gratuita|subvenci|ayudas?\b|empleo|plazas?\b|oposici|concurso|"
                 r"nombramiento|cooperativa|liquidador|biomasa|registro de|bienes y derechos|expropia|"
                 r"pliegos|licitaci[oó]n|formalizaci[oó]n|contrato", re.I)


def _texto(fragmento: str) -> str:
    texto = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())
    return re.sub(r"\s+([,.;:)])", r"\1", texto)


def candidatos(dia: date) -> list[dict]:
    """Anuncios de un día que pueden ser un proyecto concreto (vacío si ese día no hubo DOG)."""
    entradas = []
    for n in range(1, 10):
        datos = _leer(SECCION.format(dia=dia, n=n))
        if not datos:  # no hay más secciones (o no hubo DOG ese día)
            break
        seccion = subseccion = organismo = ""
        for m in _ENTRADA.finditer(datos.decode("utf-8", "replace")):
            if m.group("n1") is not None:
                seccion, subseccion, organismo = _texto(m.group("n1")), "", ""
            elif m.group("n2") is not None:
                subseccion = _texto(m.group("n2"))
            elif m.group("org") is not None:
                organismo = _texto(m.group("org"))
            elif m.group("url"):
                entradas.append({"seccion": seccion, "subseccion": subseccion, "organismo": organismo,
                                 "sumario": _texto(m.group("sum")), "url": WEB + m.group("url"),
                                 "fecha": dia.isoformat()})
    return [e for e in entradas
            if e["seccion"].startswith(("III.", "VI.")) and not e["subseccion"].startswith("c)")
            and _SI.search(e["sumario"]) and not _NO.search(e["sumario"])]


def _ayuntamiento(organismo: str) -> str | None:
    """'Ayuntamiento de Ames' -> 'Ames'; 'Concello de Ourense' -> 'Ourense'."""
    m = re.match(r"(?:Ayuntamiento|Concello) de (.+?)(?:\s*\([^)]*\))?\s*$", organismo.strip())
    return m.group(1).strip() if m else None


_EN_AYTOS = re.compile(r"(?:\ben (?:el|los)|,) (?:t[ée]rminos? municipal(?:es)? de|ayuntamientos?(?: de)?) "
                       r"(.+?)(?=\s*\(|\.|,\s+(?:[a-záéíóú]|y\s+(?:se|la|el|en|por))|\s+y (?:se|la|el|en|por|declaraci)|"
                       r"\s+promovid|\s+para\b|$)")
_OFICINA = re.compile(r"\b((?:Departamento|Jefatura|Servicio|Delegaci[oó]n) (?:Territorial|Provincial)) de "
                      r"(?:A Coruña|La Coruña|Lugo|Ourense|Orense|Pontevedra|Vigo|Santiago)\b")
_PROVINCIAS_GALICIA = {"15": "A Coruña", "27": "Lugo", "32": "Ourense", "36": "Pontevedra"}


@functools.lru_cache(maxsize=1)
def _concellos() -> dict[str, tuple[str, str]]:
    """Los 313 municipios gallegos del INE, también los de nombre corto que la lista general deja fuera por ser
    palabras corrientes (Tui, Teo, Xove...): aquí solo se usan tras "ayuntamiento de", donde no hay duda."""
    salida = {}
    with open(os.path.join(os.path.dirname(__file__), "datos", "ine_municipios_2026.csv"), encoding="utf-8") as f:
        next(f)  # título de la tabla
        for fila in csv.DictReader(f):
            if fila["CODAUTO"] == "12":
                nombre = fila["NOMBRE"]
                m = re.match(r"(.+), (O|A|Os|As)$", nombre)  # "Corgo, O" -> "O Corgo"
                if m:
                    nombre = f"{m.group(2)} {m.group(1)}"
                salida[norm(nombre)] = (nombre, _PROVINCIAS_GALICIA[fila["CPRO"]])
    return salida


def _ayuntamientos(sumario: str) -> tuple[str, str] | None:
    """'...en los ayuntamientos de Cervo y de Xove (Lugo)' -> ('Cervo, Xove', 'Lugo'). Solo si todos son municipios
    gallegos conocidos de una misma provincia (si no, mejor no decir nada)."""
    m = _EN_AYTOS.search(sumario)
    if not m:
        return None
    nombres, provincias = [], set()
    # "ayuntamiento de Negreira, A Coruña": tras la coma va la provincia (las listas acaban en "y ...")
    lista = re.sub(r"(?<=\w),\s*(?:A Coruña|La Coruña|Lugo|Ourense|Orense|Pontevedra)\s*$", "", m.group(1))
    for trozo in re.split(r",\s*|\s+y\s+(?:de\s+)?|\s+e\s+", lista):
        trozo = re.sub(r"^de\s+", "", trozo.strip())
        if not trozo:
            continue
        concello = _concellos().get(norm(trozo))
        if not concello:
            return None
        nombres.append(concello[0])
        provincias.add(concello[1])
    if not nombres or len(provincias) != 1:
        return None
    return ", ".join(nombres), provincias.pop()


def a_obra(c: dict, datos: bytes | None) -> dict | None:
    if not datos:
        return None
    pagina = re.sub(r"<script.*?</script>|<style.*?</style>", " ", datos.decode("utf-8", "replace"), flags=re.S)
    texto = _texto(pagina)
    # el texto va tras el sumario repetido en la cabecera ("VI. Anuncios a) ... Organismo SUMARIO") y acaba en
    # los enlaces de navegación
    inicio = texto.rfind(c["sumario"][:80])
    cuerpo = texto[inicio + len(c["sumario"]):] if inicio >= 0 else texto
    cuerpo = re.split(r"\sIr al anterior\s|\s©\s*Xunta de Galicia", cuerpo)[0].strip()
    # "Departamento Territorial de Lugo" es la oficina que tramita, no el sitio de la obra
    sumario = _OFICINA.sub(r"\1", c["sumario"])
    cuerpo = _OFICINA.sub(r"\1", cuerpo)
    pista = _ayuntamiento(c["organismo"])
    ident = re.search(r"/(Anuncio[^/]+)_es\.html$", c["url"])
    clave = ident.group(1) if ident else c["url"]
    # lo que dice el sumario ("...del proyecto del parque eólico Ferroedo, situado en...") va delante del texto
    desc = docm._descripcion(sumario)
    cuerpo = (f"Proyecto: {desc}; " if desc else "") + sumario + ". " + cuerpo
    o = boja.ficha(sumario, cuerpo, ident=f"dog:{clave}", fuente="dog", fecha=c["fecha"],
                   enlace=c["url"], organo=c["organismo"], expediente=clave, comunidad=COMUNIDAD, locales=True,
                   pista=pista, titulo_completo=True)
    if o:
        o["titulo"] = docm._pulir(o["titulo"], desc)
        # El sumario dice dónde: "...en el ayuntamiento de Tui", "...en los ayuntamientos de Cervo y de Xove (Lugo)".
        # Es más fiable que el texto, que nombra la oficina que tramita ("Departamento Territorial de A Coruña").
        lugar = _ayuntamientos(c["sumario"])
        if lugar:
            o["municipio"], o["provincia"] = lugar
    if o and pista and not o["provincia"]:
        # el anuncio de un ayuntamiento trata de su propio término municipal
        lugar = ubicar(pista)
        if lugar["municipio"] and lugar["comunidad"] == COMUNIDAD:
            o["municipio"], o["provincia"] = lugar["municipio"], lugar["provincia"]
        else:  # nombres cortos que la lista general deja fuera (Teo, Ames, Mos)
            ine = municipio_ine(pista, comunidad=COMUNIDAD)
            if ine:
                o["municipio"], o["provincia"] = ine
    return o


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    dia = hoy - timedelta(days=dias)
    while dia <= hoy:
        if dia.weekday() < 5:  # el DOG sale de lunes a viernes
            for c in candidatos(dia):
                o = a_obra(c, _leer(c["url"]))
                if o:
                    obras[o["id"]] = o
                time.sleep(pausa)
        dia += timedelta(days=1)
    return list(obras.values())
