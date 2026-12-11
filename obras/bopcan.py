"""Proyectos de los boletines provinciales de Canarias: BOP de Las Palmas y BOP de Santa Cruz de Tenerife.

Aquí publican los ayuntamientos y cabildos canarios (evaluaciones de impacto de explotaciones ganaderas, calificaciones
territoriales, licencias de actividad, modificaciones de planes) y la Subdelegación del Gobierno (parques eólicos
marinos, líneas). Las dos webs son el mismo programa: un sumario por fecha (sumario.php?codigopub=1&
fecha_mas_reciente=AAAA-MM-DD) con secciones, organismos («<b><i>AYUNTAMIENTO DE X</i></b>») y el resumen de cada
anuncio («- Evaluación de impacto ambiental simplificada de explotación bovina en El Llano... en Betancuria»). No hay
página ni PDF por anuncio: el enlace es el boletín entero del día.
"""
from __future__ import annotations

import html
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import boja, bocant, boc, bopse
from .bocm import _leer
from .lugares import municipio_ine
from .texto import norm, quitar_direccion

COMUNIDAD = "Canarias"
DIAS_ATRAS = 365
BOLETINES = {
    # clave: (web, provincia, nombre)
    "lp": ("https://www.boplaspalmas.net/nbop2/", "Las Palmas", "BOP de Las Palmas"),
    "tf": ("https://www.bopsantacruzdetenerife.es/bopsc2/", "Santa Cruz de Tenerife", "BOP de Santa Cruz de Tenerife"),
}
_CABECERA = re.compile(r"(?:n[úu]mero|N[º°])\s*(\d+)\s*,\s*de fecha\s+(\d{1,2})-(\d{1,2})-(\d{2})\b", re.I)
_PIEZA = re.compile(r'<font color="navy">(?P<sec>[^<]*)</font>|<b><i>(?P<org>.*?)</i></b>|<br>\s*-\s*(?P<sum>[^<]+)')
_PDF = re.compile(r'href="(\.\./boletines/\d{4}/[\d-]+/[\d-]+\.pdf)"')
# Lo que no es un proyecto concreto, además de lo del BOC de Cantabria
_NO = re.compile(r"objetos perdidos|ayudas? |prestaci[oó]n|consejo de la juventud|reglamento|tribunal|"
                 r"proceso selectivo|subvenci|horario|electoral|concesi[oó]n demanial|mandato|"
                 r"carnaval|correcci[oó]n de error|reparcelaci|junta de compensaci[oó]n|auxilios|adquirir|adquisici[oó]n|mercado|festival|"
                 r"ruidos?\b|inversiones financieramente|cesi[oó]n de uso|ampliaci[oó]n (?:de|del) plazo|"
                 r"modificaci[oó]n de errores|puestos|certificado|becas|foodtruck|subasta|pr[oó]rroga|extranjeros|"
                 r"bandera|denominaci[oó]n de (?:la )?calle|n[uú]meros de gobierno|modificaci[oó]n de cr[eé]dito|"
                 r"\bdeleg|biosfera|escudo|plantilla|personal|productividad|comisi[oó]n de servicios|funcionari|"
                 r"carrera profesional|recurso contencioso", re.I)


def _texto(fragmento: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())


def _decodificar(datos: bytes) -> str:
    try:
        return datos.decode("utf-8")
    except UnicodeDecodeError:
        return datos.decode("latin-1")


def leer_dia(clave: str, dia: date) -> tuple[str, str | None] | None:
    """(página, enlace al PDF del boletín) del día, o None si ese día no hubo boletín."""
    web = BOLETINES[clave][0]
    datos = _leer(f"{web}sumario.php?codigopub=1&fecha_mas_reciente={dia.isoformat()}")
    if not datos:
        return None
    pagina = _decodificar(datos)
    cab = _CABECERA.search(_texto(pagina))
    if not cab:
        return None
    d, m, a = int(cab.group(2)), int(cab.group(3)), 2000 + int(cab.group(4))
    if (a, m, d) != (dia.year, dia.month, dia.day):
        return None  # sin boletín ese día la web enseña otro
    pdf = _PDF.search(pagina)
    return pagina, (web + pdf.group(1)) if pdf else None


def candidatos(pagina: str) -> list[dict]:
    salida, seccion, organismo = [], "", ""
    for m in _PIEZA.finditer(pagina):
        if m.group("sec") is not None and m.group("sec").strip():
            seccion = _texto(m.group("sec"))
        elif m.group("org") is not None:
            organismo = _texto(m.group("org"))
        elif m.group("sum") is not None:
            sumario = _texto(m.group("sum"))
            if re.search(r"ADMINISTRACI[OÓ]N DE JUSTICIA|ANUNCIOS PARTICULARES", seccion, re.I):
                continue
            if bocant._SI.search(sumario) and not bocant._NO.search(sumario) and not _NO.search(sumario):
                salida.append({"organismo": organismo, "sumario": sumario})
    return salida


def _organo(nombre: str) -> str:
    """'EXCMO. AYUNTAMIENTO DE SAN BARTOLOMÉ DE TIRAJANA' -> 'Ayuntamiento de San Bartolomé de Tirajana'."""
    nombre = re.sub(r"^(?:EXCMO\.|ILUSTRE|ILTRE\.|M\.?\s?I\.)\s*", "", nombre.strip(), flags=re.I)
    menudas = {"de", "del", "la", "las", "el", "los", "y", "en"}
    palabras = nombre.lower().split()
    return " ".join(p if (p in menudas and i) else p[:1].upper() + p[1:] for i, p in enumerate(palabras))


def pulir(titulo: str) -> str:
    """'Anuncio: X' -> 'X'; 'Información pública: Información pública del X' -> 'Información pública: X';
    'Aprobación de plan urbanístico: Aprobación inicial del proyecto X' -> 'Aprobación inicial del proyecto X'."""
    t = re.sub(r"^Anuncio: ", "", titulo)
    t = re.sub(r"^(Informaci[oó]n p[uú]blica): Informaci[oó]n p[uú]blica (?:del? |de la )?", r"\1: ", t)
    t = re.sub(r"^[^:]{3,40}: (Aprobaci[oó]n (?:inicial|provisional|definitiva))", r"\1", t)
    t = re.sub(r"^(\w[^:]{2,40}: )(\w)", lambda m: m.group(1) + m.group(2).upper(), t)
    if t.count("“") != t.count("”"):  # comillas sueltas del resumen
        t = t.replace("“", "").replace("”", "")
    return t[:1].upper() + t[1:]


def a_obra(c: dict, clave: str, fecha: str, enlace: str | None, i: int) -> dict | None:
    _, provincia, nombre = BOLETINES[clave]
    organo = _organo(c["organismo"]) or nombre
    ayto = boc._ayuntamiento(organo)
    sumario = re.sub(r"^Anuncio (?:relativo a|de) (?:la |el )?", "", c["sumario"], flags=re.I).strip(" .")
    sumario = sumario[:1].upper() + sumario[1:]
    args = dict(ident=f"bopcan:{clave}:{fecha}-{i}", fuente="bopcan", fecha=fecha, enlace=enlace or BOLETINES[clave][0],
                organo=organo, expediente=f"{nombre} {fecha}", comunidad=COMUNIDAD, locales=True, pista=ayto,
                titulo_completo=True)
    o = (boja.ficha(sumario, sumario + ".", **args) or
         boja.ficha(quitar_direccion(sumario), f"Proyecto: {sumario}; {sumario}.", ya_elegido=True, **args))
    if not o:
        return None
    if o["solicitante"]:  # "interesada Wencoe Astilleros, S.L.", "Entidad Líneas Marítimas Romero, S.L."
        o["solicitante"] = re.sub(r"^(?:la |el )?(?:interesad[oa]|entidad|sociedad|mercantil)\s+", "", o["solicitante"],
                                   flags=re.I)
    else:
        o["titulo"] = quitar_direccion(bopse._CALLE.sub("", o["titulo"]))
        # restos de la dirección de un local: "-33 y 35, P4093, Edificio 1, Local A1"
        o["titulo"] = re.sub(r"(?:,\s*|\s*-\s*)(?:\d+ y \d+|P\d{3,}|Edificio \w+|Local [A-Z]?\d+\w*)(?=\s*[,(-]|\s*$)", "",
                             o["titulo"])
        o["titulo"] = re.sub(r"(?:,\s*|\s*-\s*)(?:\d+ y \d+|P\d{3,}|Edificio \w+|Local [A-Z]?\d+\w*)(?=\s*[,(-]|\s*$)", "",
                             o["titulo"])
    o["titulo"] = pulir(o["titulo"])
    if o["municipio"]:  # "Guía de Isora, Tenerife" -> "Guía de Isora"
        partes = [p.strip() for p in o["municipio"].split(",")
                  if not re.fullmatch(r"(?:isla de )?(?:Tenerife|Gran Canaria|La Gomera|La Palma|El Hierro|Lanzarote|"
                                      r"Fuerteventura|La Graciosa)", p.strip(), re.I)]
        o["municipio"] = ", ".join(partes) or None
    if o.get("provincia") not in (None, provincia):
        o["municipio"] = None
    if not o["municipio"] and ayto:
        ine = municipio_ine(ayto, provincia, COMUNIDAD)
        if ine:
            o["municipio"] = ine[0]
    o["provincia"] = provincia
    return o


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    for clave in BOLETINES:
        for n in range(dias + 1):
            dia = hoy - timedelta(days=n)
            if dia.weekday() >= 5:  # salen de lunes a viernes
                continue
            leido = leer_dia(clave, dia)
            if not leido:
                continue
            pagina, enlace = leido
            for i, c in enumerate(candidatos(pagina), 1):
                o = a_obra(c, clave, dia.isoformat(), enlace, i)
                if o:
                    obras[o["id"]] = o
            time.sleep(pausa)
    return list(obras.values())
