"""Boletines provinciales de los que solo se lee el sumario del día (organismo + título): Córdoba, Badajoz y
Ciudad Real. El texto va en PDF (Badajoz lo da también en HTML, pero no hace falta): no hay promotor, y la ficha
se hace como en el BOP de Sevilla (obras/bopse.py: filtros, títulos, sin direcciones ni nombres de particulares).

- Córdoba (bop.dipucordoba.es/dia/DD-MM-AAAA): página de Next.js; el sumario va en los datos del script
  (emisor en "h2", anuncio en "announcement" con su PDF /visor-pdf/DD-MM-AAAA/BOP-A-AAAA-NNNN.pdf).
- Badajoz (dip-badajoz.es/bop/index.php?FechaSolicitada=AAAAMMDD): organismos en p.nivel2/3/4, anuncios en
  <article> con "[ 04872]" y el enlace a ventana_anuncio.php.
- Ciudad Real (bop.dipucr.es/bop/AAAA/MM/DD, en latin-1): municipio en p.clasificaciones (bajo AYUNTAMIENTOS),
  anuncio en <li id="NNNN"> con el enlace al PDF.
"""
from __future__ import annotations

import html
import re
import time
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace


from . import bocant, boja, bopse
from .bocm import _leer
from .lugares import nombre_oficial
from .texto import nombre_organismo

DIAS_ATRAS = 365


def _texto(fragmento: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragmento)).split())


def _vale(sumario: str) -> bool:
    return bool(bocant._SI.search(sumario)) and not bocant._NO.search(sumario) and not bopse._NO.search(sumario)


# --- Córdoba ---------------------------------------------------------------------------------------------------
_CO_PIEZA = re.compile(r'"h2",null,\{"children":"(?P<org>[^"]+)"\}|'
                       r'"className":"announcement[^"]*","children":\[\["\$","p",null,\{"children":\[" ?",'
                       r'"(?P<sum>(?:[^"\\]|\\.)+)"\]\}\],\["\$","p",null,\{"className":"ps-2","children":\["\$","\$L\w+",null,'
                       r'\{"href":"(?P<url>/visor-pdf/[^"]+/(?P<cod>BOP-A-\d{4}-\d+)\.pdf)"')


def cordoba(pagina: str, dia: date) -> list[dict]:
    s = pagina.replace('\\"', '"')
    salida, organismo = [], ""
    for m in _CO_PIEZA.finditer(s):
        if m.group("org"):
            organismo = m.group("org")
        elif _vale(m.group("sum")):
            salida.append({"organismo": organismo, "sumario": m.group("sum").replace('\\"', '"').strip(" ."),
                           "cve": m.group("cod"), "url": "https://bop.dipucordoba.es" + m.group("url"),
                           "fecha": dia.isoformat()})
    return salida


# --- Badajoz ---------------------------------------------------------------------------------------------------
_BA_PIEZA = re.compile(r'<p class="nivel(?P<nivel>\d)"\s*>(?P<org>.*?)</p>|'
                       r'<dt>\[\s*(?P<num>\d+)\]</dt>\s*<dd>\s*<span><a href="(?P<url>ventana_anuncio\.php\?[^"]+)"[^>]*>'
                       r'(?P<sum>.*?)</a>', re.S)


def badajoz(pagina: str, dia: date) -> list[dict]:
    salida, niveles = [], {}
    for m in _BA_PIEZA.finditer(pagina):
        if m.group("org") is not None:
            n = int(m.group("nivel"))
            niveles = {k: v for k, v in niveles.items() if k < n}
            niveles[n] = _texto(m.group("org"))
            continue
        sumario = _texto(m.group("sum")).strip(" .")
        if _vale(sumario):
            organismo = niveles[max(niveles)] if niveles else ""
            salida.append({"organismo": organismo, "sumario": sumario, "cve": f"{dia.year}-{int(m.group('num'))}",
                           "url": "https://www.dip-badajoz.es/bop/" + html.unescape(m.group("url")),
                           "fecha": dia.isoformat()})
    return salida


# --- Ciudad Real -------------------------------------------------------------------------------------------------
_CR_PIEZA = re.compile(r'<h3 class="admons">(?P<sec>.*?)</h3>|<p class="clasificaciones">(?P<org>.*?)</p>|'
                       r'<li id="(?P<num>\d+)">\s*<p><a href="(?P<url>[^"]+)"[^>]*>(?P<sum>.*?)</a>', re.S)


def ciudad_real(pagina: str, dia: date) -> list[dict]:
    salida, seccion, organismo = [], "", ""
    for m in _CR_PIEZA.finditer(pagina):
        if m.group("sec") is not None:
            seccion, organismo = _texto(m.group("sec")), ""
        elif m.group("org") is not None:
            organismo = _texto(m.group("org"))
            if re.search(r"AYUNTAMIENTO", seccion, re.I) and not re.match(r"(?i)ayuntamiento", organismo):
                organismo = "Ayuntamiento de " + organismo  # "ALDEA DEL REY" bajo AYUNTAMIENTOS
        else:
            sumario = _texto(m.group("sum")).strip(" .")
            if _vale(sumario):
                salida.append({"organismo": organismo or seccion, "sumario": sumario,
                               "cve": f"{dia.year}-{m.group('num')}", "url": html.unescape(m.group("url")),
                               "fecha": dia.isoformat()})
    return salida


# --- Pontevedra (en gallego) -------------------------------------------------------------------------------------
# boppo.depo.gal/detalle/-/boppo/AAAA/MM/DD: <p class="Org"> (Provincial, Municipal, Consellería...) y de cada anuncio
# <span class="pub"> (el concello con el nombre del INE: "Guarda, A") + <p class="sumario"><a href=...>TÍTULO EN MAYÚSCULAS
_PO_PIEZA = re.compile(r'<p class="Org">(?P<sec>.*?)</p>|<span class="pub">(?P<org>.*?)</span>.*?'
                       r'<p class="sumario"><a href="(?P<url>[^"]+/(?P<cod>\d{8,}))">(?P<sum>.*?)</a>', re.S)
_SI_GL = re.compile(r"proxecto|licenza|informaci[oó]n p[uú]blica|autorizaci[oó]n|urbaniz|plan (?:especial|parcial|xeral)|"
                    r"estudo de detalle|actividade|solo r[uú]stico|\bnave|instalaci[oó]n|parque e[oó]lico|fotovoltaic|"
                    r"construci[oó]n|ampliaci[oó]n|modificaci[oó]n puntual|avaliaci[oó]n ambiental", re.I)
_NO_GL = re.compile(r"cobranza|padr[oó]n|orzament|persoal|aspirantes|delegaci[oó]n|convenio|bases|subvenci|axuda|"
                    r"taxa|prezo|nomeamento|vodas|calendario|xunta de goberno|extracto|ordenanza|contas? xera|"
                    r"correcci[oó]n|emprego|oposici|selecci[oó]n|cr[eé]dito|expropiaci|bens e dereitos|notificaci|"
                    r"licitaci|contrataci[oó]n|formalizaci|imposto|emprega|entidades colaboradoras|colonias? felinas|horarios?|"
                    r"\bfesta|taxi|\boep\b|procesos? selectivos?|regulamento|recurso|contencioso|"
                    r"desestimaci|actuaci[oó]ns administrativas|\bselo\b|pesca|cineg|cinex|caza|expropiatori|"
                    r"necesidade de ocupaci|erro\b|erros\b|plazo presentaci|funcionari|interin|policía|"
                    r"concesión administrativa en relación|vivenda mestre|ces/cer|explosivos|edicto|"
                    r"t[oó]picos?|nomenclatura|toponimia|r[uú]as?\b.{0,20}denominaci|sinalizaci[oó]n|obrigaci|"
                    r"desestiment|desistiment|cesi[oó]n de uso|permuta|cont[ií]a|\bprograma\b|"
                    r"^informaci[oó]n p[uú]blica:?\s*cnc", re.I)


def pontevedra(pagina: str, dia: date) -> list[dict]:
    from .texto import _nombre_bonito
    salida, seccion = [], ""
    for m in _PO_PIEZA.finditer(pagina):
        if m.group("sec") is not None:
            seccion = _texto(m.group("sec"))
            continue
        sumario = _texto(m.group("sum")).strip(" .")
        if not _SI_GL.search(sumario) or _NO_GL.search(sumario) or bopse._NO.search(sumario):
            continue
        organismo = _texto(m.group("org"))
        if seccion.lower() == "municipal" and not re.search(r"(?i)concello|xerencia|consorcio|mancomunidade", organismo):
            # "Guarda, A" -> "Concello de A Guarda"; "Cangas De Morrazo" -> "Concello de Cangas" (nombre del INE)
            organismo = "Concello de " + (nombre_oficial(_nombre_bonito(organismo), "Pontevedra") or _nombre_bonito(organismo))
        salida.append({"organismo": organismo, "sumario": sumario, "cve": m.group("cod"),
                       "url": "https://boppo.depo.gal" + m.group("url"), "fecha": dia.isoformat()})
    return salida


# --- Castellón ---------------------------------------------------------------------------------------------------
# JSF/PrimeFaces: la portada trae el sumario del último boletín ("Sumario BOP Nº 149" + "10/12/2026"); los anteriores
# solo con el formulario de búsqueda (no se lee). La recogida diaria va guardando lo de cada día.
_CS_PIEZA = re.compile(r'<span class="titulo3">(?P<org>.*?)</span>|'
                       r'descargarAnuncio/es/(?P<cod>\w+)"><span[^>]*></span><span[^>]*>ui-button</span></a></span>'
                       r'<span class="titulo4">(?P<sum>.*?)</span>', re.S)
_CS_FECHA = re.compile(r"Sumario BOP N\S*\s*\d+</label></td><td[^>]*><label[^>]*>(\d{2})/(\d{2})/(\d{4})</label>")


def castellon(pagina: str, dia: date) -> list[dict]:
    salida, organismo = [], ""
    pagina = re.sub(r"<script.*?</script>", "", pagina, flags=re.S)  # PrimeFaces mete uno tras cada enlace
    for m in _CS_PIEZA.finditer(pagina):
        if m.group("org") is not None:
            organismo = _texto(m.group("org"))
            # "AJUNTAMENT D'AIN", "AJUNTAMENT DE CASTELLÓ DE LA PLANA" -> "Ayuntamiento de ..."
            organismo = nombre_organismo(re.sub(r"^AJUNTAMENT (?:DE |D')", "AYUNTAMIENTO DE ", organismo))
            continue
        sumario = re.sub(r"^Anuncio\s+", "", _texto(m.group("sum")), flags=re.I).strip(" .")
        if _vale(sumario):
            salida.append({"organismo": organismo, "sumario": sumario[:1].upper() + sumario[1:],
                           "cve": f"{dia.year}-{m.group('cod')}",
                           "url": "https://bop.dipcas.es/PortalBOP/api/descargarAnuncio/es/" + m.group("cod"),
                           "fecha": dia.isoformat()})
    return salida


def _castellon_todo(dias: int, hoy: date | None) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    datos = _leer("https://bop.dipcas.es/PortalBOP/")
    if not datos:
        raise RuntimeError("no se pudo leer la portada del BOP de Castellón")
    pagina = datos.decode("utf-8", "replace")
    f = _CS_FECHA.search(pagina)
    if not f:
        raise RuntimeError("la portada del BOP de Castellón no trae la fecha del sumario")
    dia = date(int(f.group(3)), int(f.group(2)), int(f.group(1)))
    if (hoy - dia).days > dias:
        return []
    obras = {}
    for c in castellon(pagina, dia):
        o = bopse.a_obra(c, "bopcs")
        if o:
            obras[o["id"]] = o
    return [o for o in map(boja.titulo_final, obras.values()) if o]


# fuente -> (provincia, diputación, URL del día, analizador, codificación, comprobación de que es el boletín de ese día)
_BOLETINES = {
    "bopco": ("Córdoba", "Diputación de Córdoba", "https://bop.dipucordoba.es/dia/{d:%d-%m-%Y}", cordoba, "utf-8",
              r"del día {d:%d-%m-%Y}"),
    "bopba": ("Badajoz", "Diputación de Badajoz", "https://www.dip-badajoz.es/bop/index.php?FechaSolicitada={d:%Y%m%d}",
              badajoz, "utf-8", r"FechaSolicitada={d:%Y%m%d}000000"),
    "bopcr": ("Ciudad Real", "Diputación de Ciudad Real", "https://bop.dipucr.es/bop/{d:%Y/%m/%d}", ciudad_real,
              "cp1252", r"N\S{{1,2}}mero \d+ \S+ \w+ {d.day} de"),
    "bopo": ("Pontevedra", "Deputación de Pontevedra", "https://boppo.depo.gal/detalle/-/boppo/{d:%Y/%m/%d}", pontevedra,
             "utf-8", r"sum\.bop\.PONTEVEDRA\.{d:%Y%m%d}\."),
    "bopcs": ("Castellón", "Diputación de Castellón", "https://bop.dipcas.es/PortalBOP/", castellon, "utf-8", ""),
}
for _f, (_prov, _dip, _url, *_resto) in _BOLETINES.items():
    bopse.BOLETINES.setdefault(_f, (_url.split("/", 3)[0] + "//" + _url.split("/", 3)[2], _prov, "", _dip))


def buscar_todo(fuente: str, dias: int = DIAS_ATRAS, hoy: date | None = None, pausa: float = 0.3) -> list[dict]:
    if fuente == "bopcs":
        return _castellon_todo(dias, hoy)
    _, _, url, analizar, codificacion, marca = _BOLETINES[fuente]
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    for n in range(dias + 1):
        dia = hoy - timedelta(days=n)
        if dia.weekday() >= 5:
            continue
        datos = _leer(url.format(d=dia))
        if not datos:
            continue
        pagina = datos.decode(codificacion, "replace")
        if not re.search(marca.format(d=dia), pagina):
            continue  # día sin boletín: la web enseña otro
        for c in analizar(pagina, dia):
            o = bopse.a_obra(c, fuente)
            if o:
                obras[o["id"]] = o
        time.sleep(pausa)
    return [o for o in map(boja.titulo_final, obras.values()) if o]


# para recolectar.BOLETINES: un "módulo" por fuente con DIAS_ATRAS y buscar_todo(dias)
LECTORES = {f: SimpleNamespace(DIAS_ATRAS=DIAS_ATRAS, buscar_todo=lambda dias=DIAS_ATRAS, hoy=None, f=f: buscar_todo(f, dias, hoy))
            for f in _BOLETINES}
