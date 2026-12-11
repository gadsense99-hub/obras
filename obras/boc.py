"""Proyectos privados del Boletín Oficial de Canarias (BOC).

Cada boletín tiene un número correlativo dentro del año (https://www.gobiernodecanarias.org/boc/AAAA/NNN/index.html,
que devuelve 404 si aún no existe) con su fecha en el título, y cada anuncio una versión HTML (.../AAAA/NNN/XXXX.html).
Se leen «III. Otras resoluciones» y «V. Anuncios» (sin los de licitación y contratos) y se eligen las informaciones
públicas y autorizaciones que suelen ser un proyecto concreto: instalaciones eléctricas y renovables, evaluaciones
de impacto ambiental, calificaciones territoriales, concesiones de costas, planes urbanísticos... Después se
analiza su texto igual que el BOJA (obras/boja.py): qué se hace, quién lo promueve (solo empresas), dónde.
"""
from __future__ import annotations

import html
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import boja, docm, placsp
from .bocm import _leer
from .lugares import municipio_ine, ubicar

WEB = "https://www.gobiernodecanarias.org"
BOLETIN = WEB + "/boc/{anio}/{num:03d}/index.html"
COMUNIDAD = "Canarias"
DIAS_ATRAS = 365
_MESES = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                       "septiembre", "octubre", "noviembre", "diciembre"], 1)}
_FECHA = re.compile(r"BOC - \d{4}/\d+\.\s*\w+ (\d{1,2}) de (\w+) de (\d{4})")
_ENTRADA = re.compile(r"<h4[^>]*>(?P<sec>.*?)</h4>|<h3[^>]*>(?P<sub>.*?)</h3>|<h5[^>]*>(?P<org>.*?)</h5>|"
                      r'<li class="justificado_boc">(?P<li>.*?)</li>', re.S)
_SI = re.compile(r"informaci[oó]n p[uú]blica|autorizaci[oó]n|licencia|proyecto|parque (?:solar|e[oó]lico)|planta|"
                 r"instalaci[oó]n|impacto ambiental|plan (?:especial|parcial)|urbaniza|calificaci[oó]n territorial|"
                 r"inter[eé]s (?:general|insular|p[uú]blico)|declaraci[oó]n de utilidad|concesi[oó]n|actividad", re.I)
_NO = re.compile(r"corrig|correcci[oó]n de errores|notific|emplaza(?!miento (?:en|de la|del)\b)|deneg|archiv|desist|caducidad|extinci[oó]n|"
                 r"extingue|revoca|sancion|requerimiento|subvenci|ayudas?\b|empleo|plazas?\b|oposici|concurso|"
                 r"nombramiento|bolsa|presupuesto|ordenanza|tasas?\b|impuesto|padr[oó]n|cobranza|bienes y derechos|"
                 r"expropia|pliegos|licitaci[oó]n|formalizaci[oó]n|contrato|convenio|delegaci[oó]n|calendario|"
                 r"tarifas?\b|precios? p[uú]blicos?|taxi|vados?\b|terrazas?\b|fiestas?\b|cementerio|retribu|"
                 r"estrategia|protecci[oó]n civil|inspecci[oó]n|reactivaci[oó]n econ|"
                 r"estatutos|registro de|inventario|recurso contencioso|alumbramiento de aguas|aguas subterr|"
                 r"compatibilidad", re.I)
# "...de la instalación denominada “PFV Hibridación del P.E. Doramas”, de 2,3 MW..." -> qué se hace
_DENOMINADA = re.compile(r"\b(?:instalaci[oó]n|proyecto|parque|planta|actuaci[oó]n|obras?)\b[^“\"«]{0,40}?"
                         r"denominad[oa]s?\s*[“\"«]([^”\"»]{4,160})[”\"»]", re.I)


def _texto(fragmento: str) -> str:
    texto = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())
    return re.sub(r"\s+([,.;:)])", r"\1", texto)


def _boletin(anio: int, num: int) -> tuple[date, str] | None:
    datos = _leer(BOLETIN.format(anio=anio, num=num))
    if not datos:
        return None
    pagina = datos.decode("utf-8", "replace")
    f = _FECHA.search(" ".join(pagina.split()))
    if not f or f.group(2).lower() not in _MESES:
        return None
    return date(int(f.group(3)), _MESES[f.group(2).lower()], int(f.group(1))), pagina


def _ultimo(anio: int) -> int:
    """Número del último boletín publicado en el año (0 si aún no hay ninguno)."""
    bajo, alto = 0, 400  # bajo existe (o es 0), alto no existe
    while alto - bajo > 1:
        medio = (bajo + alto) // 2
        if _leer(BOLETIN.format(anio=anio, num=medio)):
            bajo = medio
        else:
            alto = medio
    return bajo


def candidatos(pagina: str, dia: date) -> list[dict]:
    salida, seccion, subseccion, organismo = [], "", "", ""
    for m in _ENTRADA.finditer(pagina):
        if m.group("sec") is not None:
            seccion, subseccion, organismo = _texto(m.group("sec")), "", ""
        elif m.group("sub") is not None:
            subseccion, organismo = _texto(m.group("sub")), ""
        elif m.group("org") is not None:
            organismo = _texto(m.group("org"))
        else:
            li = m.group("li")
            enlace = re.search(r'href="(/boc/\d{4}/\d+/\d+\.html)"', li)
            textos = re.findall(r"<a [^>]*>(.*?)</a>", li, re.S)
            if not enlace or len(textos) < 2:
                continue
            sumario = _texto(textos[1])
            if not seccion.startswith(("III.", "V.")) or re.search(r"licitaci|contrat", subseccion, re.I):
                continue
            if _SI.search(sumario) and not _NO.search(sumario):
                salida.append({"organismo": organismo, "sumario": sumario, "url": WEB + enlace.group(1),
                               "fecha": dia.isoformat()})
    return salida


def _cuerpo(datos: bytes) -> str:
    texto = _texto(re.sub(r"<script.*?</script>|<style.*?</style>", " ", datos.decode("utf-8", "replace"), flags=re.S))
    texto = texto.split("Firma electrónica - Descargar", 1)[-1]
    return texto.split("© Gobierno de Canarias", 1)[0].strip()


def _emisor(sumario: str, organismo: str) -> tuple[str, str]:
    """'Dirección General de Costas.- Anuncio de 30 de octubre de 2026, por el que se somete...' ->
    ('Dirección General de Costas', 'Anuncio de ... por el que se somete...')."""
    m = re.match(r"(.{3,160}?)\.-\s*(.+)", sumario)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return organismo, sumario


def _ayuntamiento(organo: str) -> str | None:
    m = re.match(r"Ayuntamiento de (.+?)\s*$", organo.strip(), re.I)
    return m.group(1).strip() if m else None


def a_obra(c: dict, datos: bytes | None) -> dict | None:
    if not datos:
        return None
    organo, sumario = _emisor(c["sumario"], c["organismo"])
    # "Anuncio de 30 de octubre de 2026, por el que se somete a información pública..." -> "Información pública..."
    sumario = re.sub(r"^(?:Anuncio|Resoluci[oó]n|Edicto)(?: de \d{1,2} de \w+ de \d{4})?,?\s*(?:de [^,]{3,80}?,\s*)?"
                     r"(?:por (?:el|la) que|relativ[oa] a|sobre)\s+(?:se (?:somete|someten) a\s+)?", "", sumario)
    sumario = re.sub(r"\.?-\s*(?:Expte?|Expediente)\.?\s.*$", "", sumario, flags=re.I).rstrip(" .")
    sumario = sumario[0].upper() + sumario[1:] if sumario else sumario
    cuerpo = _cuerpo(datos)
    den = _DENOMINADA.search(sumario)
    desc = den.group(1).strip() if den else docm._descripcion(sumario)
    ident = re.search(r"/boc/(\d{4})/(\d+)/(\d+)\.html", c["url"])
    clave = f"{ident.group(1)}/{ident.group(2)}/{ident.group(3)}" if ident else c["url"]
    pista = _ayuntamiento(organo) or _ayuntamiento(c["organismo"])
    o = boja.ficha(sumario, (f"Proyecto: {desc}; " if desc else "") + sumario + ". " + cuerpo, ident=f"boc:{clave}",
                   fuente="boc", fecha=c["fecha"], enlace=c["url"], organo=organo or c["organismo"],
                   expediente=clave, comunidad=COMUNIDAD, locales=True, pista=pista, titulo_completo=True)
    if not o:
        return None
    o["titulo"] = docm._pulir(o["titulo"], desc)
    if re.match(r"(?:[^:]+: )?(?:Proyecto|La instalaci[oó]n)\b[^“\"«]{0,15}(?:,|$)|(?:[^:]+: )?Se da publicidad", o["titulo"]) \
            and desc:
        # el título no dice qué es ("Proyecto, en la oficina de..."): se usa el nombre del proyecto
        o["titulo"] = (o["titulo"].split(": ", 1)[0] if ": " in o["titulo"] else boja._tramite(sumario)) + ": " + desc
    if o["municipio"]:
        # "Guía de Isora, Tenerife" -> "Guía de Isora"; "Valle Gran Rey, Vallehermoso, La Gomera" -> sin la isla
        partes = [p.strip() for p in o["municipio"].split(",")
                  if not re.fullmatch(r"(?:isla de )?(?:Tenerife|Gran Canaria|La Gomera|La Palma|El Hierro|Lanzarote|"
                                      r"Fuerteventura|La Graciosa)", p.strip(), re.I)]
        o["municipio"] = placsp.limpiar_municipio(", ".join(partes)) if partes else None
    if pista and not o["municipio"]:
        lugar = ubicar(pista)
        if lugar["municipio"] and lugar["comunidad"] == COMUNIDAD:
            o["municipio"], o["provincia"] = lugar["municipio"], lugar["provincia"]
        else:
            ine = municipio_ine(pista, None, COMUNIDAD)
            if ine:
                o["municipio"], o["provincia"] = ine
    return o


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    desde = hoy - timedelta(days=dias)
    obras = {}
    for anio in range(hoy.year, desde.year - 1, -1):
        num = _ultimo(anio)
        while num >= 1:  # del más reciente hacia atrás, hasta salir de las fechas
            b = _boletin(anio, num)
            num -= 1
            if not b:
                continue
            dia, pagina = b
            if dia > hoy:
                continue
            if dia < desde:
                break
            for c in candidatos(pagina, dia):
                o = a_obra(c, _leer(c["url"]))
                if o:
                    obras[o["id"]] = o
                time.sleep(pausa)
    return [o for o in map(boja.titulo_final, obras.values()) if o]
