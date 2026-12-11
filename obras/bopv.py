"""Proyectos privados del Boletín Oficial del País Vasco (BOPV).

Cada sumario tiene un número correlativo dentro del año y está en la carpeta del mes en que salió
(https://www.euskadi.eus/web01-bopv/es/bopv2/datos/AAAA/MM/sAA_NNNN.shtml; un número que no está en esa carpeta
devuelve una página sin sumario). El último está en .../datos/Ultimo.shtml. Se leen «Otras disposiciones» y
«Anuncios» (sin los de contratación) y se eligen las informaciones públicas, autorizaciones ambientales, evaluaciones
de impacto, instalaciones eléctricas, planes urbanísticos... Después se analiza su texto igual que el BOJA
(obras/boja.py): qué se hace, quién lo promueve (solo empresas), dónde.
Los ayuntamientos vascos publican sus licencias en los boletines de Álava, Bizkaia y Gipuzkoa, no aquí.
"""
from __future__ import annotations

import html
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import boib, boja, bocyl, docm
from .bocm import _leer
from .lugares import municipio_ine, ubicar

WEB = "https://www.euskadi.eus/web01-bopv/es/bopv2/datos/"
ULTIMO = WEB + "Ultimo.shtml"
SUMARIO = WEB + "{anio}/{mes:02d}/s{aa:02d}_{num:04d}.shtml"
COMUNIDAD = "País Vasco"
DIAS_ATRAS = 365
_MESES = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                       "septiembre", "octubre", "noviembre", "diciembre"], 1)}
_CABECERA = re.compile(r"Sumario n\.º\s*<span>(\d+)</span>,\s*\w+ (\d{1,2}) de (\w+) de\s+(\d{4})")
_ENTRADA = re.compile(r'<h4 class="BOPVSumarioSeccion">(?P<sec>.*?)</h4>|'
                      r'<h5 class="BOPVSumarioSubSeccion">(?P<sub>.*?)</h5>|'
                      r'<h5 class="BOPVSumarioOrganismo">(?P<org>.*?)</h5>|'
                      r'<p class="BOPVSumarioTitulo"><a href="(?P<url>\d+a\.shtml)">(?P<sum>.*?)</a>', re.S)
_SI = re.compile(r"informaci[oó]n p[uú]blica|autorizaci[oó]n|licencia|proyecto|parque (?:solar|e[oó]lico)|planta|"
                 r"instalaci[oó]n|impacto ambiental|plan (?:especial|parcial)|urbaniza|declaraci[oó]n de utilidad|"
                 r"concesi[oó]n|actividad", re.I)
_NO = re.compile(r"corrig|correcci[oó]n de errores|notific|emplaza(?!miento (?:en|de la|del)\b)|deneg|archiv|desist|caducidad|extinci[oó]n|"
                 r"extingue|revoca|sancion|requerimiento|subvenci|ayudas?\b|empleo|plazas?\b|oposici|concurso|"
                 r"nombramiento|bolsa|presupuesto|ordenanza|tasas?\b|impuesto|padr[oó]n|cobranza|bienes y derechos|"
                 r"expropia|pliegos|licitaci[oó]n|formalizaci[oó]n|contrato|convenio|delegaci[oó]n|calendario|"
                 r"tarifas?\b|precios? p[uú]blicos?|retribu|estrategia|protecci[oó]n civil|inspecci[oó]n|"
                 r"reactivaci[oó]n econ|estatutos|registro de|inventario|recurso contencioso|"
                 r"compatibilidad|fundaciones|acta de infracci|apremio|euskera|becas?\b|premios?\b|cursos?\b|"
                 r"bien cultural|patrimonio cultural", re.I)
_PROVINCIAS = re.compile(r"(?:Álava|Araba|Araba/Álava|Bizkaia|Vizcaya|Gipuzkoa|Guipúzcoa)$", re.I)
# Firma del anuncio ("En Vitoria-Gasteiz, a 30 de noviembre de 2026."): no dice dónde está el proyecto
_FIRMA = re.compile(r"\bEn [A-ZÁÉÍÓÚ][\w/ -]{2,40}, a \d{1,2} de \w+ de \d{4}\.")
# "...el proyecto técnico y el estudio de impacto ambiental presentado por la empresa X, S.L., para la actividad
# de gestión de residuos no peligrosos, en el municipio de..." -> empresa y actividad
_PRESENTADO = re.compile(r"presentad[oa] por (?:la empresa |la sociedad )?(?P<emp>.+?),\s*para (?:la )?"
                         r"(?:(?P<act>actividad de .+?)|.+?)(?=,\s*en (?:el|los) (?:municipio|t[eé]rmino)|,\s*para |\.?$)")
# Anexo de los anuncios que dan publicidad a varias autorizaciones ambientales: una resolución por instalación
_AAI_QUE = re.compile(r"por la que se (.+?) (?:la |una )?Autorizaci[oó]n Ambiental (?:Integrada|[UÚ]nica)", re.I)
_AAI_ACT = re.compile(r"para la (actividad de .+?)(?=,?\s*promovid|\s+en\s+(?:el |la |los )?[A-ZÁÉÍÓÚ]|\.\s|$)|"
                      r"concedida a la (instalaci[oó]n de .+?)(?=,?\s*promovid|,\s*para\b|\.\s|$)")
_AAI_EMP = re.compile(r"promovid[oa] por (.+?)\s+en\s|concedida a (?:la instalaci[oó]n )?(.+?),?\s+para la actividad")
_AAI_LUGAR = re.compile(r"\ben ([A-ZÁÉÍÓÚ][^().,]{1,60}?)\s*\((?:Araba/)?(?:Álava|Araba|Bizkaia|Gipuzkoa)\)")


def _texto(fragmento: str) -> str:
    texto = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())
    return re.sub(r"\s+([,.;:)])", r"\1", texto)


def _pagina(url: str) -> str | None:
    datos = _leer(url)
    return datos.decode("latin-1") if datos else None


def _sumario(anio: int, num: int, mes: int) -> tuple[date, str, int] | None:
    """(fecha, página, mes) del sumario número `num`, buscándolo en la carpeta de ese mes y de los dos anteriores."""
    for m in (mes, mes - 1, mes - 2):
        if m < 1:
            break
        pagina = _pagina(SUMARIO.format(anio=anio, mes=m, aa=anio % 100, num=num))
        c = _CABECERA.search(pagina or "")
        if c and int(c.group(1)) == num and c.group(3).lower() in _MESES:
            return date(int(c.group(4)), _MESES[c.group(3).lower()], int(c.group(2))), pagina, m
    return None


def candidatos(pagina: str, dia: date, carpeta: str) -> list[dict]:
    salida, seccion, subseccion, organismo = [], "", "", ""
    for m in _ENTRADA.finditer(re.sub(r"<script.*?</script>", " ", pagina, flags=re.S)):
        if m.group("sec") is not None:
            if _texto(m.group("sec")):  # una cabecera vacía sigue en la misma sección
                seccion, subseccion = _texto(m.group("sec")), ""
        elif m.group("sub") is not None:
            if _texto(m.group("sub")):
                subseccion = _texto(m.group("sub"))
        elif m.group("org") is not None:
            if _texto(m.group("org")):
                organismo = _texto(m.group("org"))
        else:
            sumario = _texto(m.group("sum"))
            if not re.match(r"OTRAS DISPOSICIONES|ANUNCIOS", seccion) or re.search(r"contrataci", subseccion, re.I):
                continue
            if _SI.search(sumario) and not _NO.search(sumario):
                salida.append({"organismo": boib._organismo(organismo),
                               "sumario": sumario, "url": WEB + carpeta + m.group("url"), "fecha": dia.isoformat()})
    return salida


def _cuerpo(pagina: str) -> str:
    pagina = re.sub(r"<script.*?</script>|<style.*?</style>", " ", pagina, flags=re.S)
    texto = _texto(pagina[pagina.find("colCentral"):])
    texto = re.split(r"\s(?:Análisis documental|Servicios mas demandados)\b", texto, maxsplit=1)[0]
    # empieza tras el número de orden del anuncio ("... SOSTENIBILIDAD 5247 ANUNCIO del director ...")
    m = re.search(r"\s\d{3,5}\s+(?=[A-ZÁÉÍÓÚ]{4,}\b)", texto)
    return texto[m.end():] if m else texto


def _sin_provincias(o: dict) -> dict:
    """'Andoain, Gipuzkoa' -> 'Andoain'."""
    if o.get("municipio"):
        partes = [p.strip() for p in o["municipio"].split(",") if not _PROVINCIAS.match(p.strip())]
        o["municipio"] = ", ".join(partes) or None
    return o


def _autorizaciones(c: dict, cuerpo: str, clave: str) -> list[dict]:
    """Anuncio que da publicidad a varias autorizaciones ambientales -> una ficha por instalación."""
    salida = []
    trozos = re.split(r"(?=\bResoluci[oó]n del? )", cuerpo.split("ANEXO", 1)[-1])
    for i, trozo in enumerate((t for t in trozos if _AAI_QUE.search(t)), 1):
        que, act = _AAI_QUE.search(trozo).group(1).lower(), _AAI_ACT.search(trozo)
        if not act or "deneg" in que or "extingu" in que or "revoca" in que:
            continue
        tramite = ("Revisión de autorización ambiental" if "revisa" in que else
                   "Modificación de autorización ambiental" if "modifica" in que else "Autorización ambiental otorgada")
        act = (act.group(1) or act.group(2)).strip(" ,.")
        act = act[0].upper() + act[1:]
        emp = _AAI_EMP.search(trozo)
        emp = boja._cortar_nombre((emp.group(1) or emp.group(2)).strip(" ,")) if emp else None
        # solo empresas: una persona no se nombra nunca. Un nombre que no es ni empresa reconocible ni persona
        # ("Gunvor Biodiesel Berantevilla", nombre de la instalación) se deja si parece un negocio, si no se calla.
        persona = False
        if emp and (bocyl._PERSONA.search(emp) or boja._DNI.search(emp) or bocyl.parece_persona(emp)):
            emp, persona = None, True
        elif emp and not bocyl.es_organizacion(emp) and not bocyl._NEGOCIO.search(emp):
            emp = None
        lugar = _AAI_LUGAR.search(trozo)
        ine = None
        if lugar:  # "Laudio/Llodio": primero entero y si no, cada nombre
            for nombre in [lugar.group(1).strip()] + [p.strip() for p in lugar.group(1).split("/")]:
                ine = municipio_ine(nombre, None, COMUNIDAD)
                if ine:
                    break
        expte = re.search(r"\b(AA[IU]\d{5}\S*)", trozo)
        titulo = f"{tramite}: {act}" + (" (promovido por un particular)" if persona else "")
        salida.append({
            "id": f"bopv:{clave}-{i}", "fuente": "bopv", "expediente": expte.group(1).rstrip(".") if expte else clave,
            "categoria": "autorizacion", "estado": "AUTORIZADA", "titulo": titulo,
            "organo": c["organismo"] or "Gobierno Vasco", "solicitante": emp, "duracion": None,
            "municipio": ine[0] if ine else None, "provincia": ine[1] if ine else None, "comunidad": COMUNIDAD,
            "fecha_publicacion": c["fecha"], "enlace": c["url"], "actualizado": f"{c['fecha']}T00:00:00Z"})
    return salida


def a_obras(c: dict, pagina: str | None) -> list[dict]:
    if not pagina:
        return []
    cuerpo = _FIRMA.sub(" ", _cuerpo(pagina))
    ident = re.search(r"(\d{4})/\d{2}/(\d+)a\.shtml", c["url"])
    clave = f"{ident.group(1)}/{ident.group(2)}" if ident else c["url"]
    if re.search(r"publicidad a (?:las )?resoluciones de autorizaciones ambientales", c["sumario"], re.I):
        return _autorizaciones(c, cuerpo, clave)
    o = a_obra(c, cuerpo, clave)
    return [o] if o else []


def a_obra(c: dict, cuerpo: str, clave: str) -> dict | None:
    # "ANUNCIO de 24 de noviembre de 2026, del director de X, por el que se somete a información pública..." -> "Información..."
    sumario = re.sub(r"^(?:ANUNCIO|RESOLUCI[OÓ]N|EDICTO|ORDEN)\b(?: de \d{1,2} de \w+ de \d{4})?,?\s*(?:de[l]? [^,]{3,120}?,\s*)?"
                     r"(?:por (?:el|la) que|relativ[oa] a|sobre)\s+(?:se (?:somete|someten) a\s+)?", "", c["sumario"])
    sumario = sumario[0].upper() + sumario[1:] if sumario else sumario
    desc = docm._descripcion(sumario)
    p = _PRESENTADO.search(sumario)
    if p:  # "proyecto técnico presentado por la empresa X, para la actividad de Y"
        desc = (p.group("act")[0].upper() + p.group("act")[1:]) if p.group("act") else f"Proyecto técnico de {p.group('emp')}"
        cuerpo = f"Promotor: {p.group('emp')}. " + cuerpo
    elif desc:
        # "y el estudio de impacto ambiental del «Clúster...»" -> "Clúster..."
        desc = re.sub(r"^(?:[Yy] )?el estudio de impacto ambiental (?:del?|de la)\s+", "", desc)
        desc = desc[0].upper() + desc[1:]
    o = boja.ficha(sumario, (f"Proyecto: {desc}; " if desc else "") + sumario + ". " + cuerpo, ident=f"bopv:{clave}",
                   fuente="bopv", fecha=c["fecha"], enlace=c["url"], organo=c["organismo"] or "Gobierno Vasco",
                   expediente=clave, comunidad=COMUNIDAD, locales=True, titulo_completo=True)
    if not o:
        return None
    o["titulo"] = docm._pulir(o["titulo"], desc)
    if desc and re.match(r"(?:[^:]+: )?(?:T[eé]cnico|Y el estudio|Proyecto dispone|Proyecto,)\b", o["titulo"]):
        o["titulo"] = (o["titulo"].split(": ", 1)[0] if ": " in o["titulo"] else boja._tramite(sumario)) + ": " + desc
    _sin_provincias(o)
    ayto = re.match(r"Ayuntamiento de (.+?)\s*$", c["organismo"], re.I)
    if ayto and not o["municipio"]:
        lugar = ubicar(ayto.group(1))
        if lugar["municipio"] and lugar["comunidad"] == COMUNIDAD:
            o["municipio"], o["provincia"] = lugar["municipio"], lugar["provincia"]
        else:
            ine = municipio_ine(ayto.group(1), None, COMUNIDAD)
            if ine:
                o["municipio"], o["provincia"] = ine
    return o


def _ultimo() -> tuple[int, int, int]:
    """(año, mes, número) del último sumario publicado."""
    pagina = _pagina(ULTIMO) or ""
    c = _CABECERA.search(pagina)
    if not c:
        raise RuntimeError("no se encuentra el último sumario del BOPV")
    return int(c.group(4)), _MESES[c.group(3).lower()], int(c.group(1))


def _ultimo_del_anio(anio: int) -> int:
    """Último número de un año ya cerrado (sumarios de diciembre)."""
    bajo, alto = 150, 330
    while alto - bajo > 1:
        medio = (bajo + alto) // 2
        if _sumario(anio, medio, 12):
            bajo = medio
        else:
            alto = medio
    return bajo


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    desde = hoy - timedelta(days=dias)
    anio, mes, num = _ultimo()
    obras, fallos = {}, 0
    while True:
        if num < 1:  # se pasa al año anterior
            anio, mes = anio - 1, 12
            num = _ultimo_del_anio(anio)
        s = _sumario(anio, num, mes)
        num -= 1
        if not s:
            fallos += 1
            if fallos > 5:
                raise RuntimeError(f"no se encuentran los sumarios del BOPV de {anio} anteriores al n.º {num + 1}")
            continue
        fallos = 0
        dia, pagina, mes = s
        if dia > hoy:
            continue
        if dia < desde:
            break
        for c in candidatos(pagina, dia, f"{anio}/{mes:02d}/"):
            for o in a_obras(c, _pagina(c["url"])):
                obras[o["id"]] = o
            time.sleep(pausa)
    return [o for o in map(boja.titulo_final, obras.values()) if o]
