"""Proyectos del Butlletí Oficial de la Província de Girona (BOP de Girona, Diputació de Girona).

Aquí publican los ayuntamientos y consejos comarcales de la provincia: exposiciones públicas de proyectos en suelo no
urbanizable (naves agrícolas y ganaderas, viviendas rurales, hoteles), licencias ambientales de actividades, planes
especiales y de mejora urbana, proyectos de urbanización... El sumario de cada número es una página HTML (en catalán)
con secciones y, de cada edicto, «NÚMERO - ORGANISMO - Resumen» y el enlace a su PDF. El texto solo está en PDF: no
hay promotor (casi siempre son particulares o el propio ayuntamiento) y el título es el resumen del sumario.
Un número se pide con el formulario de búsqueda de la web (año y número), que devuelve /bop/mostra-bop/FECHA/AÑO/N.
"""
from __future__ import annotations

import html
import http.cookiejar
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

from .lugares import municipio_ine
from .texto import norm

WEB = "https://www.ddgi.cat"
CERCA = WEB + "/bop/cerca"
PORTADA = WEB + "/bop/"
COMUNIDAD = "Cataluña"
PROVINCIA = "Girona"
DIAS_ATRAS = 365

_CABECERA = re.compile(r"Bop n\S*mero:\s*(\d+)/(\d+)\s*-\s*(\d{2})/(\d{2})/(\d{4})")
_PIEZA = re.compile(r'<h2 class="seccioTau">\s*(?P<sec>.*?)\s*</h2>|'
                    r'<a href="(?P<url>[^"]+\.pdf)"[^>]*>\s*(?P<num>\d+)\s*-\s*<span>(?P<org>.*?)</span>\s*-\s*'
                    r'(?P<sum>.*?)\s*</a>', re.S)

# Lo que es un proyecto concreto (sobre el resumen normalizado: minúsculas y sin tildes)
# (el trámite puede ir delante, como en Girona, o detrás: "Projecte de X. Aprovació inicial." en Tarragona)
_SI = re.compile(r"(?=.*\b(?:exposicio publica|informacio publica|aprovacio (?:inicial|provisional|definitiva)|"
                 r"aprovacio)\b).*\b(?:"
                 r"projecte|nau|naus|llicencia|activitat|construccio|ampliacio|instal·lacio|installacio|pla especial|"
                 r"pla de millora|pla parcial|modificacio puntual|urbanitzacio|habitatge|explotacio|granja|hotel|"
                 r"edifici|reforma|rehabilitacio|legalitzacio|canvi d'us|magatzem|planta|parc (?:solar|eolic)|"
                 r"fotovoltaica|estacio base|antena|camping|turisme rural|masia|piscina|cobert|estable|porcs?|"
                 r"bovin|avicol|aviram|industria|taller|benzinera|supermercat|residencia|aparcament)\b"
                 r"|\bsol·licitud de llicencia\b|\bllicencia ambiental\b|\bcomunicacio previa\b.*\bactivitat\b"
                 r"|\bprojecte d'(?:actuacio especifica|urbanitzacio|obres)\b")
_NO = re.compile(r"\b(?:pressupost|credit|plantilla|oposicio|bases|convocatoria|subvenci|ajuts?|ordenanca|taxa|"
                 r"preus? public|delegacio|nomenament|llista|padro|cobrament|tribut|impost|licitacio|contracte|"
                 r"adjudicacio|formalitzacio|correccio d'errad\w*|correccio d'errors|reparcel\w*|rectificacio|cartipas|retribucio|personal|"
                 r"compte general|modificacio de credits?|inventari|calendari|festes|reglament(?! intern)|estatuts|conveni|"
                 r"denegacio|desistiment|caducitat|arxiu|baixa d'ofici|notificacio|edicte de citacio|"
                 r"memoria valorada|obres d'emergencia|pla economic|pla de mesures antifrau|incendis forestals|"
                 r"prevencio d'incendis|gats|colonies|cementiri|nínxols?|ninxols?|plurianual|operacio de credit|"
                 r"proteccio civil|bonificacio|exempcio|biosfera|sense efecte|bens? cultural|esmena d'error|"
                 r"^(?:aprovacio \w+ (?:de la )?|exposicio publica de la )?relacio (?:concreta|de propietaris|de bens)|"
                 r"^suspensio)")  # raíces sin \b al final: "subvencions", "pressupostos", "crèdits"


def descartado(s: str) -> bool:
    """`s` normalizado. Fuera lo de _NO y las expropiaciones, salvo si el anuncio aprueba a la vez un proyecto de obra
    ("Projecte de sanejament de Bítem + relació de béns afectats per l'expropiació")."""
    if _NO.search(s):
        return True
    if "expropiacio" in s:
        return not re.search(r"\bprojecte (?!d'expropiacio)", s) or "relacio" in s.split("projecte", 1)[0]
    return False
# Trámites de proyectos de otros (particulares y empresas) o de planeamiento; el resto son obras del ayuntamiento
_PRIVADO = re.compile(r"\b(?:llicencia|activitat|sol·licitud|sollicitud|actuacio especifica|actuacio urbanistica|"
                      r"sol no urbanitzable|ramader|granja|explotacio|caracter provisional|pla especial|"
                      r"pla de millora|pla parcial|modificacio puntual|poum|pgou|pla general|reparcel|"
                      r"sector|sud\b|pau\d|ua\b|unitat d'actuacio|habitatges? (?:unifamiliar|plurifamiliar)|hotel|"
                      r"camping|turisme rural|masia|nau|naus|legalitzacio|magatzem|empresa)\b")
_ALIAS: dict[str, str] = {}
# Finca concreta: polígono y parcela, referencia catastral, dirección con número
# (también abreviado, como en Tarragona: "al pol. 13, parc. 201", "a les parc. 18, 21b i 21c del pol. 155")
_POL = r"(?:pol\.|pol[ií]gon)"
_PARC = r"(?:parc\.|parcel·?l?(?:a|es))"
_NUMS = r"\d+[a-z]?(?:\s*(?:,|\bi\b|\by\b|-)\s*\d+[a-z]?)*"
_CATASTRO = re.compile(r",?\s*(?:a |al |en |de |situa(?:t|da|ts|des) (?:a|al|en) |emplaçament:\s*)?"
                       r"(?:la finca (?:situada |ubicada )?(?:a |al |en )?)?"
                       rf"(?:el )?{_POL}\s*\d+[\s,]*(?:i\s+)?(?:de la |la |les )?{_PARC}\s*{_NUMS}"
                       r"|,?\s*(?:amb )?refer[eè]ncia cadastral\s*[0-9A-Z]{14,20}"
                       rf"|,?\s*(?:a |al |en |situa(?:t|da|ts|des) (?:a|al|en) )?(?:la |les )?{_PARC}\s*{_NUMS}\s*(?:,\s*)?"
                       rf"(?:del )?{_POL}\s*\d+", re.I)
# Dirección con número en trámites privados ("situada al carrer Onze de Setembre, 12", "amb emplaçament a la plaça
# Euskadi, núm. 1", "al C/ Rambla, 27-29", "a l'avinguda Meridiana, 236B"): solo para `autorizacion`
_ADRECA_PRIVADA = re.compile(
    r",?\s*\b(?:(?:situad?[ae]s?|situats?|ubicad?[ae]s?|ubicats?|amb emplaçament|a l'emplaçament|emplaçament)\s+)?"
    r"(?:\b(?:a|al|en|de|del|dels)\s+)?(?:la |el |les |els |l')?"
    r"\b(?:carrer|c\.|c/|avinguda|avda\.|av\.|passeig|pg\.|pla[cç]a|pl\.|ronda|rambla|travessera)\s+"
    r"[^,;()]{1,50}?,?\s*(?:n[úu]m(?:ero)?\.?\s*)?\d+[A-Za-z]?\b(?:\s*(?:-|,|\bi\b|\by\b)\s*\d+[A-Za-z]?\b)*", re.I)


def sin_adreca(titulo: str) -> str:
    t = _ADRECA_PRIVADA.sub("", titulo)
    t = re.sub(r"\s+i(?=\s*,)", "", t)  # "...de les parcel·les i, al districte" (quedaba la "i" de dos direcciones)
    t = re.sub(r",\s*(?:bx|baixos?|nv\.\s*\d+|local\s+\w+|pis\s+\w+|porta\s+\w+)\b\.?", "", t, flags=re.I)
    return re.sub(r"\s+([,.;)])", r"\1", re.sub(r"\s{2,}", " ", t)).strip(" ,;")


# Particulares con iniciales delante: "J.M.C.E. promou", "M.M.V.Y, tramita", "L.C.S. sol·licita"
_INICIALS = re.compile(r"^(?:[A-ZÀÈÉÍÒÓÚÇ]\.\s?){2,}[A-ZÀÈÉÍÒÓÚÇ]?\.?,?\s+(?=\w)")
# (las carreteras con punto kilométrico no son la casa de nadie: se dejan)
_ADRECA = re.compile(r",?\s*(?:situa(?:t|da|ts|des) |ubica(?:t|da|ts|des) )?\b(?:a|al|en|de|del|dels) (?:la |el )?(?:carrer|c/|avinguda|av\.|"
                     r"passeig|pg\.|pla[cç]a|pl\.|ronda|cam[ií]|paratge|ve[iï]nat|lloc)\s[^,;()]{1,40}?"
                     r"(?:(?:,\s*|\s+)(?:n[úu]m\.?\s*|n\.?\s?[º°o]\s*)?\d+[a-z]?\b(?:\s*[-i]\s*\d+[a-z]?\b)?)"
                     r"(?=\s*[,;()]|\s+(?:de|del|a|al|i)\s|$)", re.I)


def _texto(fragmento: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())


class _Sesion:
    """La web solo da un número antiguo a través de su formulario de búsqueda (con cookie de sesión)."""

    def __init__(self):
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.op.addheaders = [("User-Agent", "Mozilla/5.0 (buscador de obras)")]

    def leer(self, url: str, datos: bytes | None = None, intentos: int = 4) -> str | None:
        for i in range(intentos):
            try:
                with self.op.open(url, datos, timeout=120) as r:
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                if i == intentos - 1:
                    raise
            except Exception:
                if i == intentos - 1:
                    raise
            time.sleep(10 * (i + 1))
        return None

    def numero(self, anio: int, num: int) -> str | None:
        """Sumario del número `num` del año `anio` (None si no existe)."""
        formulario = self.leer(CERCA)
        if not formulario:
            return None
        estado = re.search(r'name="jakarta\.faces\.ViewState"[^>]*value="([^"]+)"', formulario)
        accion = re.search(r'id="formCercaData"[^>]*action="([^"]+)"', formulario)
        boton = re.search(r'name="(formCercaData:j_idt\d+)" value="Cerca"', formulario)
        if not (estado and accion and boton):
            raise RuntimeError("BOP de Girona: el formulario de búsqueda ha cambiado")
        datos = urllib.parse.urlencode({
            "formCercaData": "formCercaData", "formCercaData:data": "", "formCercaData:exercici": str(anio),
            "formCercaData:numBop": str(num), boton.group(1): "Cerca",
            "jakarta.faces.ViewState": estado.group(1)}).encode()
        pagina = self.leer(WEB + html.unescape(accion.group(1)), datos)
        cab = _CABECERA.search(pagina or "")
        if not cab or int(cab.group(1)) != num or int(cab.group(5)) != anio:
            return None
        return pagina


def fecha_de(pagina: str) -> date | None:
    cab = _CABECERA.search(pagina or "")
    return date(int(cab.group(5)), int(cab.group(4)), int(cab.group(3))) if cab else None


def candidatos(pagina: str) -> list[dict]:
    """Edictos de un sumario que pueden ser un proyecto concreto."""
    dia, salida, seccion = fecha_de(pagina), [], ""
    for m in _PIEZA.finditer(pagina):
        if m.group("sec") is not None:
            seccion = _texto(m.group("sec"))
            continue
        sumario, organismo = _texto(m.group("sum")), _texto(m.group("org"))
        s = norm(sumario)
        if ("urbanistiques col" in norm(seccion) or not _SI.search(s) or descartado(s)):
            continue
        anio = re.search(r"/pdf/(\d{4})/", m.group("url"))
        salida.append({"num": m.group("num"), "anio": anio.group(1) if anio else str(dia.year), "url": m.group("url"),
                       "organismo": organismo, "sumario": sumario, "seccion": seccion,
                       "fecha": dia.isoformat() if dia else None})
    return salida


def _organismo(nombre: str) -> str:
    """'AJUNTAMENT DE SANT FELIU DE GUÍXOLS' -> 'Ajuntament de Sant Feliu de Guíxols'."""
    menudas = {"de", "del", "dels", "la", "les", "el", "els", "i", "d", "l", "a"}
    partes = re.split(r"(\s+|')", nombre.strip().lower())
    salida = []
    for i, p in enumerate(partes):
        salida.append(p if (p in menudas and i > 0) or not p.strip() or p == "'" else p[:1].upper() + p[1:])
    return "".join(salida)


def _municipio(organismo: str, sumario: str) -> tuple[str, str] | None:
    ayto = re.match(r"Ajuntament (de |d'|del |dels )(.+)$", organismo, re.I)
    if ayto:
        nombre = ({"del ": "el ", "dels ": "els "}.get(ayto.group(1).lower(), "")) + ayto.group(2)
        # "Palamós i Sant Joan" (nombre largo del ayuntamiento), "Castell d'Aro, Platja d'Aro i s'Agaró"
        for prueba in (nombre, re.split(r",| i ", nombre)[0], _ALIAS.get(norm(nombre), "")):
            ine = municipio_ine(prueba, PROVINCIA, COMUNIDAD) if prueba else None
            if ine:
                return ine
    # consells comarcals: "... al terme municipal de Maçanet de Cabrenys", "... de Ger"
    for patron in (r"\bterme municipal (?:de |d')([A-ZÀÈÉÍÒÓÚÇ][\w'·-]+(?:\s+(?:de |d'|del |la |les |i )?[A-ZÀÈÉÍÒÓÚÇ][\w'·-]+)*)",
                   r"\b(?:de |d')([A-ZÀÈÉÍÒÓÚÇ][\w'·-]+(?:\s+(?:de |d'|del |la |les |i )?[A-ZÀÈÉÍÒÓÚÇ][\w'·-]+)*)\s*$"):
        m = re.search(patron, sumario)
        if m:
            ine = municipio_ine(m.group(1), PROVINCIA, COMUNIDAD)
            if ine:
                return ine
    return None


def _estado(s: str) -> str:
    if re.search(r"\baprovacio definitiva|atorgament|concessio de llicencia|\bs'atorga", s):
        return "AUTORIZADA"
    return "INFO_PUBLICA"


def limpiar(sumario: str) -> str:
    """Quita la finca exacta (polígono/parcela, catastro, calle y número): suele ser de un particular."""
    t = _INICIALS.sub("Un particular ", sumario.strip())
    t = _ADRECA.sub("", _CATASTRO.sub("", t))
    t = re.sub(r"\s*\((?:exp(?:edient)?\.?|expt\.?)[^)]*\)", "", t, flags=re.I)
    t = re.sub(r",?\s*(?:exp(?:edient)?\.?|expt\.?)\s*(?:n[úu]m\.?\s*)?[\w/.-]*\d[\w/.-]*\s*$", "", t, flags=re.I)
    t = re.sub(r"\s+([,.;)])", r"\1", re.sub(r"\s{2,}", " ", t)).strip(" ,;.")
    return t[:1].upper() + t[1:]


def a_obra(c: dict) -> dict | None:
    titulo = limpiar(c["sumario"])
    if len(titulo) < 25:
        return None
    if len(titulo) > 230:
        titulo = titulo[:229].rsplit(" ", 1)[0] + "…"
    organismo = _organismo(c["organismo"])
    ine = _municipio(organismo, c["sumario"])
    s = norm(c["sumario"])
    if _PRIVADO.search(s):
        categoria, estado = "autorizacion", _estado(s)
        titulo = sin_adreca(titulo)  # trámite privado: sin la dirección de la finca
    else:
        # proyecto del propio ayuntamiento (reurbanización, pabellón, alumbrado...): anuncia una obra que se licitará
        categoria, estado = "proyecto", "INFO_PUBLICA"
    return {"id": f"bopgi:{c['anio']}-{c['num']}", "fuente": "bopgi", "expediente": f"{c['anio']}/{c['num']}",
            "categoria": categoria, "estado": estado, "titulo": titulo,
            "organo": organismo, "solicitante": None, "duracion": None,
            "municipio": ine[0] if ine else None, "provincia": PROVINCIA, "comunidad": COMUNIDAD,
            "fecha_publicacion": c["fecha"], "enlace": c["url"], "actualizado": f"{c['fecha']}T00:00:00Z"}


def ultimo(sesion: _Sesion | None = None) -> tuple[int, int] | None:
    """(año, número) del último boletín, de la portada."""
    pagina = (sesion or _Sesion()).leer(PORTADA)
    cab = _CABECERA.search(pagina or "")
    return (int(cab.group(5)), int(cab.group(1))) if cab else None


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    desde = hoy - timedelta(days=dias)
    sesion = _Sesion()
    ult = ultimo(sesion)
    if not ult:
        raise RuntimeError("BOP de Girona: no se encuentra el último boletín")
    anio, num = ult
    obras, fallos = {}, 0
    while anio >= desde.year - 1:
        if num < 1:  # números del año anterior: se empieza alto y se baja hasta encontrar el último
            anio, num, fallos = anio - 1, 270, -60
            continue
        pagina = sesion.numero(anio, num)
        num -= 1
        if not pagina:
            fallos += 1
            if fallos > 15:
                break
            continue
        fallos = 0
        dia = fecha_de(pagina)
        if dia and dia < desde:
            break
        for c in candidatos(pagina):
            o = a_obra(c)
            if o:
                obras[o["id"]] = o
        time.sleep(pausa)
    return list(obras.values())
