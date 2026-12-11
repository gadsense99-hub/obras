"""Proyectos privados del Boletín Oficial del Principado de Asturias (BOPA).

El sumario de cada día es una página HTML (bopa-sumario?...p_r_p_summaryDate=DD/MM/AAAA) con secciones (<h4>
"I. Principado de Asturias", "IV. Administración Local"...), apartados (<h5> "ANUNCIOS", "AYUNTAMIENTOS"), organismos
(<h6>) y, de cada anuncio, su resumen (<dt>, acaba en "[Cód. 2026-09896]") y el enlace al texto completo en HTML. Se
eligen las informaciones públicas y autorizaciones que suelen ser un proyecto concreto (minas, líneas eléctricas,
evaluaciones ambientales, licencias de actividad y usos en suelo no urbanizable de los ayuntamientos...) y se analizan
como el BOJA (obras/boja.py): qué se hace, quién lo promueve (solo empresas), dónde ("en el concejo de Salas").
En Asturias no hay boletín provincial: los ayuntamientos publican también en el BOPA.
"""
from __future__ import annotations

import html
import re
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

from . import boja, docm
from .bocm import _leer
from .lugares import municipio_ine

WEB = "https://miprincipado.asturias.es/"
SUMARIO = (WEB + "bopa-sumario?p_p_id=pa_sede_bopa_web_portlet_SedeBopaSummaryWeb&p_p_lifecycle=0&p_p_state=normal"
           "&p_p_mode=view&p_r_p_summaryDate={fecha}&p_r_p_summaryIsSearch=false")
TEXTO = (WEB + "bopa/disposiciones?p_p_id=pa_sede_bopa_web_portlet_SedeBopaDispositionWeb&p_p_lifecycle=0"
         "&_pa_sede_bopa_web_portlet_SedeBopaDispositionWeb_mvcRenderCommandName=%2Fdisposition%2Fdetail"
         "&p_r_p_dispositionText={cod}&p_r_p_dispositionReference={cod}&p_r_p_dispositionDate={fecha}")
COMUNIDAD = "Asturias"
DIAS_ATRAS = 365
_MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
          "noviembre", "diciembre"]
_PIEZA = re.compile(r"<h4>(?P<sec>.*?)</h4>|<h5>(?P<apa>.*?)</h5>|<h6[^>]*>(?P<org>.*?)</h6>|<dt>(?P<sum>.*?)</dt>", re.S)
_COD = re.compile(r"\[C[oó]d\.\s*(\d{4}-\d{5})\]")
_APARTADO_NO = re.compile(r"AUTORIDADES Y PERSONAL|DISPOSICIONES GENERALES", re.I)
_SI = re.compile(r"informaci[oó]n p[uú]blica|autorizaci[oó]n|licencia|proyecto|parque (?:solar|e[oó]lico)|planta|"
                 r"instalaci[oó]n|impacto ambiental|plan (?:especial|parcial)|urbaniza|estudio de detalle|"
                 r"suelo no urbanizable|declaraci[oó]n de utilidad|actividad|construcci[oó]n|cambio de uso", re.I)
_NO = re.compile(r"corrig|correcci[oó]n de errore?s?\b|notific|emplaza(?!miento (?:en|de la|del)\b)|deneg|denieg|archiv|"
                 r"desist|"
                 r"caducidad|extinci[oó]n|extingue|revoca|sancion|requerimiento|subvenci|ayudas?\b|empleo|plazas?\b|"
                 r"oposici|concurso|nombramiento|bolsa|presupuesto|ordenanza|tasas?\b|impuesto|padr[oó]n|cobranza|"
                 r"bienes y derechos|expropia|pliegos|licitaci[oó]n|formalizaci[oó]n|contrato|convenio|delegaci[oó]n|"
                 r"calendario|tarifas?\b|precios? p[uú]blicos?|taxi|vados?\b|terrazas?\b|fiestas?\b|cementerio|"
                 r"retribu|estrategia|protecci[oó]n civil|inspecci[oó]n|estatutos|registro de|inventario|"
                 r"interesad[oa]s desconocid|recurso|matrimonio|caza|pesca|coto|fundaci[oó]n|"
                 r"aprovechamientos? (?:de pastos|forestal|madera)|primera ocupaci[oó]n|ruina|consulta p[uú]blica|"
                 r"decreto|plan de investigaci|permiso de investigaci|sondeos", re.I)


def _texto(fragmento: str) -> str:
    texto = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())
    return re.sub(r"\s+([,.;:)])", r"\1", texto)


def candidatos(pagina: str, dia: date) -> list[dict]:
    """Anuncios de un sumario que pueden ser un proyecto concreto."""
    salida, seccion, apartado, organismo = [], "", "", ""
    for m in _PIEZA.finditer(pagina):
        if m.group("sec") is not None:
            seccion, apartado, organismo = _texto(m.group("sec")), "", ""
        elif m.group("apa") is not None:
            apartado, organismo = _texto(m.group("apa")), ""
        elif m.group("org") is not None:
            organismo = _organismo(_texto(m.group("org")))
            if re.match(r"(?:de|del) ", organismo, re.I) and re.search(r"AYUNTAMIENTO", apartado, re.I):
                organismo = "Ayuntamiento " + organismo[0].lower() + organismo[1:]  # "DE GIJÓN" bajo AYUNTAMIENTOS
        else:
            cod = _COD.search(m.group("sum"))
            sumario = _texto(_COD.sub("", m.group("sum"))).strip(" .")
            if (cod and seccion and not _APARTADO_NO.search(apartado) and _SI.search(sumario)
                    and not _NO.search(sumario)):
                salida.append({"organismo": organismo or apartado.title(), "seccion": seccion, "sumario": sumario,
                               "cod": cod.group(1), "fecha": dia.isoformat(),
                               "url": TEXTO.format(cod=cod.group(1), fecha=quote(dia.strftime("%d/%m/%Y"), safe=""))})
    return salida


def _organismo(nombre: str) -> str:
    """'AYUNTAMIENTO DE SALAS' -> 'Ayuntamiento de Salas'."""
    if not nombre.isupper():
        return nombre
    nombre = " ".join(p.capitalize() for p in nombre.split())
    return re.sub(r"(?<=\s)(De|Del|La|Las|Los|Y|El|En|Para)\b", lambda m: m.group(1).lower(), nombre)


def _cuerpo(datos: bytes, sumario: str) -> str:
    texto = _texto(re.sub(r"<script.*?</script>|<style.*?</style>", " ", datos.decode("utf-8", "replace"), flags=re.S))
    inicio = texto.find(sumario[:60])
    if inicio >= 0:
        texto = texto[inicio + len(sumario):]
    return re.split(r"\s*C[oó]d\.\s*\d{4}-\d{5}\.?\s*Regresar", texto, maxsplit=1)[0].strip(" .")


def _ayuntamiento(organismo: str) -> str | None:
    m = re.match(r"Ayuntamiento de (.+?)\s*$", organismo.strip(), re.I)
    return m.group(1).strip() if m else None


_CONCEJO = re.compile(r"\b(?:en el|del) (?:concejo|t[ée]rmino municipal|municipio) de ([A-ZÁÉÍÓÚÑ][\w' -]+?)"
                      r"(?=[.,;(]|\s+(?:y|a favor|promovid|por)\b|$)")


def a_obra(c: dict, datos: bytes | None) -> dict | None:
    if not datos:
        return None
    sumario = re.sub(r"\.?\s*Exptes?\.?\s.*$", "", c["sumario"]).strip(" .")
    # "Anuncio. Licencia ambiental para..." (ayuntamientos) -> "Licencia ambiental para..."
    sumario = re.sub(r"^(?:Anuncio|Edicto)\.\s*", "", sumario)
    # "España, S. A. (Llanera)", "baterías P. S. IM2": siglas con espacios -> "S.A.", para no cortar ahí la frase
    sumario = re.sub(r"\b([A-Z])\.\s(?=[A-Z]\.)", r"\1.", sumario)
    sumario = sumario[0].upper() + sumario[1:] if sumario else sumario
    cuerpo = _cuerpo(datos, c["sumario"])
    pista = _ayuntamiento(c["organismo"])
    desc = docm._descripcion(sumario)
    o = boja.ficha(sumario, (f"Proyecto: {desc}; " if desc else "") + sumario + ". " + cuerpo, ident=f"bopa:{c['cod']}",
                   fuente="bopa", fecha=c["fecha"], enlace=c["url"], organo=c["organismo"] or "Principado de Asturias",
                   expediente=c["cod"], comunidad=COMUNIDAD, locales=True, pista=pista, titulo_completo=True)
    if not o:
        return None
    o["titulo"] = re.sub(r":\s*[•—–-]\s*", ": ", docm._pulir(o["titulo"], desc))  # viñetas de las listas
    concejo = _CONCEJO.search(sumario) or _CONCEJO.search(cuerpo[:3000])
    ine = municipio_ine(concejo.group(1).strip(), "Asturias", COMUNIDAD) if concejo else None
    if not ine:
        # "...y sus infraestructuras de evacuación (Grado)", "Instalación de X, Llanera."
        final = re.search(r"[(,]\s*([A-ZÁÉÍÓÚÑ][\w' -]{2,40}?)\)?[”\"»]?\s*$", sumario)
        ine = municipio_ine(final.group(1).strip(), "Asturias", COMUNIDAD) if final else None
    if not ine and pista:
        ine = municipio_ine(pista, "Asturias", COMUNIDAD)
    if ine and (not o["municipio"] or o.get("provincia") != "Asturias"):
        o["municipio"], o["provincia"] = ine
    elif o.get("provincia") != "Asturias":
        o["municipio"] = None
    o["provincia"] = "Asturias"  # comunidad uniprovincial
    return o


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    for n in range(dias + 1):
        dia = hoy - timedelta(days=n)
        if dia.weekday() >= 5:
            continue  # el BOPA no sale en fin de semana
        datos = _leer(SUMARIO.format(fecha=quote(dia.strftime("%d/%m/%Y"), safe="")))
        if not datos:
            continue
        pagina = datos.decode("utf-8", "replace")
        # sin boletín ese día la página no trae su cabecera: "Boletín Nº 236 del miércoles 09 de diciembre de 2026"
        if not re.search(rf"Bolet[ií]n N\S*\s*\d+ del \w+ 0?{dia.day} de {_MESES[dia.month - 1]} de {dia.year}", pagina):
            continue
        for c in candidatos(pagina, dia):
            o = a_obra(c, _leer(c["url"]))
            if o:
                obras[o["id"]] = o
            time.sleep(pausa)
    return [o for o in map(boja.titulo_final, obras.values()) if o]
