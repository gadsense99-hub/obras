"""Noticias de proyectos privados (hoteles, residencias, promociones, naves...) en prensa española.

Usa las búsquedas RSS públicas de Google Noticias. Solo se guardan noticias que se puedan
situar en España (por el titular o por el medio). Son pistas para investigar, no datos oficiales.
"""
from __future__ import annotations

import hashlib
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import timezone
from email.utils import parsedate_to_datetime

from .lugares import comunidad_de, ubicar
from .texto import norm, reconocer_zona

BUSQUEDAS = [
    '"nuevo hotel" obras', '"construirá un hotel"', '"proyecto hotelero"', '"licencia" hotel obras',
    '"residencia de mayores" construcción', '"residencia de estudiantes" construcción',
    '"promoción de viviendas" obras', '"edificio de viviendas" licencia', '"viviendas de obra nueva"',
    '"nave logística" construcción', '"centro logístico" obras', '"nave industrial" licencia',
    '"centro comercial" obras', '"parque comercial" licencia', '"supermercado" licencia obras',
    '"concede licencia de obras"', '"licencia de obra mayor"', '"primera piedra"',
    '"rehabilitación integral" edificio', '"planta industrial" construcción',
    '"centro de datos" construcción', '"planta de biogás"', '"planta de biometano"', '"hospital privado" obras',
    '"construirá" viviendas', '"nueva bodega" construcción',
    '"plan especial" hotel', '"proyecto de urbanización" viviendas', '"licencia de obras" hotel',
    '"cambio de uso" viviendas licencia', '"apartamentos turísticos" licencia obras', '"nueva fábrica" construcción',
    '"build to rent"', '"nuevo supermercado" licencia',
    # añadidas 2026-12-10 (medidas: cada una aportaba noticias válidas que las anteriores no encontraban)
    '"comienzan las obras" viviendas', '"residencial" promotora licencia', '"hotel de cinco estrellas" proyecto',
    '"arrancan las obras" hotel', '"parque empresarial" construcción', '"almacén" construcción nave',
    '"nueva planta" inversión millones', '"viviendas protegidas" promotora', '"hidrógeno verde" planta construcción',
    '"inicia las obras" supermercado', '"coliving"',
    # Zaragoza y Aragón (zona de trabajo prioritaria; medidas el 2026-12-10)
    'Zaragoza licencia obras', 'Zaragoza viviendas obras comienzan', 'Arcosur viviendas',
    'Zaragoza "promoción de viviendas"', 'Zaragoza "edificio" rehabilitación obras', 'Zaragoza "plan especial"',
    'Zaragoza empresa "nueva planta"', 'Aragón "centro de datos"', 'Aragón "inversión" planta construcción',
    'Teruel proyecto empresa construcción', 'Huesca licencia obras',
]

# Medios españoles con dominio .com (los .es/.cat/.eus/.gal se aceptan siempre)
MEDIOS_ES_COM = ("elpais.com", "elconfidencial.com", "lavanguardia.com", "expansion.com", "elmundo.es",
                 "eldiario.es", "elperiodico.com", "elcorreo.com", "diariovasco.com", "laverdad.es",
                 "lasprovincias.es", "diariodesevilla.es", "malagahoy.es", "europapress.es", "idealista.com",
                 "eleconomista.es", "cincodias.elpais.com", "hosteltur.com", "preferente.com", "elespanol.com",
                 "okdiario.com", "libremercado.com", "vozpopuli.com", "elindependiente.com", "lainformacion.com",
                 "diariodemallorca.es", "ultimahora.es", "canarias7.es", "eldia.es", "laopinion.es",
                 "heraldo.es", "farodevigo.es", "lavozdegalicia.es", "ideal.es", "diariosur.es", "levante-emv.com",
                 "informacion.es", "elnortedecastilla.es", "hoy.es", "larioja.com", "elcomercio.es",
                 "lne.es", "eldiariomontanes.es", "noticiasdenavarra.com", "diariodenavarra.es", "abc.es",
                 "larazon.es", "20minutos.es", "efe.com", "rtve.es", "cadenaser.com", "cope.es", "ondacero.es",
                 "eje-prime.com", "brainsre.news", "inmodiario.com", "observatorioinmobiliario.es",
                 "eligeeducar.es", "construible.es", "interempresas.net", "cronicaglobal.elespanol.com")

_PAISES_FUERA = re.compile(r"\b(argentina|mexico|chile|peru|colombia|uruguay|paraguay|bolivia|ecuador|venezuela|"
                           r"cuba|panama|costa rica|republica dominicana|miami|paris|lisboa|portugal|marruecos|"
                           r"andorra|quintana roo|buenos aires|cancun|bogota|lima|santiago de chile|montevideo|"
                           r"alemania|francia|italia|reino unido|londres|eeuu|ee\. ?uu\.?|estados unidos|nueva york|"
                           r"niagara|toronto|china|japon|dubai|arabia saudi|qatar|egipto|brasil|india|"
                           r"marrakech|casablanca|tanger|argelia|turquia|grecia|polonia|rumania)\b")


def _es_espanola(titulo: str, medio_url: str) -> bool:
    if _PAISES_FUERA.search(norm(titulo)):
        return False
    host = urllib.parse.urlparse(medio_url or "").netloc.lower()
    if host.endswith((".es", ".cat", ".eus", ".gal")):
        return True
    return any(host == d or host.endswith("." + d) for d in MEDIOS_ES_COM)


# Medios regionales: si el titular no dice dónde es, se asume su zona (provincia o comunidad)
MEDIO_ZONA = {
    "levante-emv.com": "Valencia", "lasprovincias.es": "Valencia", "informacion.es": "Alicante",
    "elperiodicomediterraneo.com": "Castellón", "laprovincia.es": "Las Palmas", "canarias7.es": "Las Palmas",
    "eldia.es": "Santa Cruz de Tenerife", "lne.es": "Asturias", "elcomercio.es": "Asturias",
    "ultimahora.es": "Illes Balears", "diariodemallorca.es": "Illes Balears", "heraldo.es": "Aragón",
    "elperiodicodearagon.com": "Aragón", "laverdad.es": "Murcia", "laopiniondemurcia.es": "Murcia",
    "diariovasco.com": "Gipuzkoa", "elcorreo.com": "Bizkaia", "eldiariomontanes.es": "Cantabria",
    "ideal.es": "Granada", "granadahoy.com": "Granada", "diariosur.es": "Málaga", "malagahoy.es": "Málaga",
    "laopiniondemalaga.es": "Málaga", "diariodesevilla.es": "Sevilla", "elcorreoweb.es": "Sevilla",
    "diariodecadiz.es": "Cádiz", "diariodejerez.es": "Cádiz", "europasur.es": "Cádiz",
    "huelvainformacion.es": "Huelva", "diariodealmeria.es": "Almería", "diariocordoba.com": "Córdoba",
    "hoy.es": "Extremadura", "elperiodicoextremadura.com": "Extremadura", "elnortedecastilla.es": "Valladolid",
    "diariodeleon.es": "León", "diariodeburgos.es": "Burgos", "lavozdegalicia.es": "Galicia",
    "farodevigo.es": "Pontevedra", "metropolitano.gal": "Galicia", "laopinioncoruna.es": "A Coruña",
    "laopiniondezamora.es": "Zamora", "diariodenavarra.es": "Navarra", "noticiasdenavarra.com": "Navarra",
    "larioja.com": "La Rioja", "diaridegirona.cat": "Girona", "regio7.cat": "Barcelona",
    "diaridetarragona.com": "Tarragona", "segre.com": "Lleida", "lanuevacronica.com": "León",
    "lagacetadesalamanca.es": "Salamanca", "eladelantado.com": "Segovia", "latribunadetoledo.es": "Toledo",
    "lanzadigital.com": "Ciudad Real", "nuevaalcarria.com": "Guadalajara", "eldiadecordoba.es": "Córdoba",
}

# El titular tiene que hablar de construir algo, y no de otros temas
_RELEVANTE = re.compile(
    r"\b(hotel|hoteles|hotelero|hotelera|apartahotel|apartamentos|viviendas?|pisos|residencia|residencial|"
    r"nave|naves|logistic[oa]|centro comercial|parque comercial|supermercado|edificio|promocion|promotora|"
    r"obras?|construccion|construira|construir|construye|rehabilita\w*|reforma|licencia|primera piedra|"
    r"planta|urbaniza\w*|gasolinera|clinica|complejo|chalets|unifamiliares|demolicion|derribo|"
    r"centro de salud|hospital|museo|colegio|instituto|polideportivo|pabellon|estructura|ampliar|ampliacion|"
    r"sale a licitacion|licita\w*|adjudica\w*|inversion de|invertira|invierte)\b")
_DESCARTAR = re.compile(
    r"\b(ayudas? (?:al|para el|de) alquiler|ayudas para vivienda|precios? del alquiler|subida del alquiler|"
    r"alquileres|inscripciones|sorteos?|precio de la vivienda|precios de la vivienda|hipoteca\w*|absentismo|"
    r"denuncia\w*|cierre|cierra|clausura|precinto|okupa\w*|desahucio\w*|sorteo|bono|se vende|empleo|oposicion\w*|"
    r"manifestacion|juicio|tribunal|condena\w*|incendio|accidente|muere|fallece|herido|detenido|robo|"
    r"elecciones|encuesta|estadistica|ranking|horoscopo|"
    # opinión, consejos, promesas políticas, historia y anuncios de pisos: no son obras concretas
    r"proponemos|propone|promete\w*|programa electoral|salon inmobiliario|casas y pisos|pisos en venta|"
    r"premios?|galardon\w*|award|festival|concierto|guardia civil|policia|reclaman al gobierno|"
    r"seguridad juridica|psoe unido|"
    r"que comprobar|consejos?|claves para|guia para|como elegir|anos construyendo|aniversario|"
    r"en (?:1[0-9]|20)\d\d pusieron|hace \d+ anos|efemeride\w*|"
    # molestias por obras ya en marcha, sucesos, juicios, informes y entrevistas: no son oportunidades
    r"cortes? de trafico|cortes? por obras|calles afectadas|buses|autobuses|lineas? de bus|desvios?|"
    r"excavadora|rompe|estafa|absuelt\w*|chapuza|exposicion|obras de arte|charla|jornada|anuario|informe|"
    r"economista|entrevista|opina|lo pilla|google street|clientes de|incertidumbre|"
    r"no habra|paralizacion|desecha|rechaz\w*)\b")

# Portales inmobiliarios y similares: anuncian pisos en venta, no obras nuevas
_MEDIOS_FUERA = re.compile(r"\b(?:fotocasa|idealista|pisos\.com|habitaclia|milanuncios|yaencontre|"
                           r"tucasa|enalquiler|wallapop)\b")


def relevante(titulo: str) -> bool:
    t = norm(titulo)
    return bool(_RELEVANTE.search(t)) and not _DESCARTAR.search(t)


# Barrios y grandes desarrollos que los titulares nombran sin decir la ciudad ("Arcosur toma impulso: 700 viviendas")
BARRIOS = {"arcosur": "Zaragoza", "valdespartera": "Zaragoza", "parque venecia": "Zaragoza",
           "rosales del canal": "Zaragoza", "actur": "Zaragoza", "puerta sur": "Zaragoza", "miralbueno": "Zaragoza",
           "valdefierro": "Zaragoza", "torrero": "Zaragoza", "las fuentes": None, "delicias": None,
           "valdebebas": "Madrid", "los berrocales": "Madrid", "el canaveral": "Madrid", "madrid nuevo norte": "Madrid",
           "los ahijones": "Madrid", "la marina del prat vermell": "Barcelona"}
_BARRIO = re.compile(r"\b(" + "|".join(re.escape(b) for b, c in BARRIOS.items() if c) + r")\b")


def ubicar_noticia(titulo: str, medio: str, medio_url: str) -> dict:
    """Sitúa la noticia por el titular; si no se puede, por el nombre o la web del medio."""
    barrio = _BARRIO.search(norm(titulo))
    if barrio:
        ciudad = BARRIOS[barrio.group(1)]
        lugar = ubicar(ciudad)
        if lugar["municipio"] and not ubicar(titulo).get("dudoso"):
            return {"municipio": lugar["municipio"], "provincia": lugar["provincia"], "comunidad": lugar["comunidad"]}
    host = urllib.parse.urlparse(medio_url or "").netloc.lower().removeprefix("www.")
    zona = MEDIO_ZONA.get(host)
    lugar_medio = ubicar(medio)
    pista = zona or lugar_medio["provincia"] or lugar_medio["comunidad"]
    lugar = ubicar(titulo, pista=pista)
    nada = {"municipio": None, "provincia": None, "comunidad": None}
    if lugar.pop("dudoso", False):
        return nada  # el titular nombra lugares de varias provincias: no se adivina
    if lugar["provincia"] or lugar["comunidad"]:
        return lugar
    lugar_medio.pop("dudoso", None)
    if lugar_medio["provincia"] or lugar_medio["comunidad"]:
        return lugar_medio
    if zona:
        z = reconocer_zona(zona)
        if z and z[0] == "provincia":
            return {"municipio": None, "provincia": z[1], "comunidad": comunidad_de(z[1])}
        if z:
            return {"municipio": None, "provincia": None, "comunidad": z[1]}
    return {"municipio": None, "provincia": None, "comunidad": None}


def leer_rss(xml_bytes: bytes) -> list[dict]:
    raiz = ET.fromstring(xml_bytes)
    salida = []
    for it in raiz.iterfind(".//item"):
        titulo = (it.findtext("title") or "").strip()
        fuente = it.find("source")
        medio = (fuente.text or "").strip(" -–|·\t\n") if fuente is not None else ""
        medio_url = fuente.get("url", "") if fuente is not None else ""
        if medio and titulo.endswith(" - " + medio):
            titulo = titulo[: -len(medio) - 3].strip()
        try:
            d = parsedate_to_datetime(it.findtext("pubDate"))
            if d.tzinfo is not None:
                d = d.astimezone(timezone.utc)
            fecha = d.strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            continue
        salida.append({"titulo": titulo, "medio": medio, "medio_url": medio_url,
                       "enlace": (it.findtext("link") or "").strip(), "fecha": fecha})
    return salida


def a_obra(n: dict) -> dict | None:
    if not n["titulo"] or not _es_espanola(n["titulo"], n["medio_url"]) or not relevante(n["titulo"]):
        return None
    if _MEDIOS_FUERA.search(norm(n["medio"] + " " + n["medio_url"])):
        return None
    lugar = ubicar_noticia(n["titulo"], n["medio"], n["medio_url"])
    # Solo letras y números: la misma noticia con otras comillas o puntuación es la misma
    clave = hashlib.sha1(" ".join(re.findall(r"[a-z0-9ñ]+", norm(n["titulo"]))).encode()).hexdigest()[:16]
    return {
        "id": f"prensa:{clave}",
        "fuente": "prensa",
        "categoria": "noticia",
        "estado": "NOTICIA",
        "titulo": n["titulo"],
        "organo": n["medio"] or None,
        "comunidad": lugar["comunidad"],
        "provincia": lugar["provincia"],
        "municipio": lugar["municipio"],
        "fecha_publicacion": n["fecha"][:10],
        "enlace": n["enlace"],
        "actualizado": n["fecha"],
    }


# Palabras que no distinguen una noticia de otra ("hotel", "obras", "nuevo"...): para detectar la misma noticia
# contada por varios periódicos solo cuentan las demás ("gran via 40", "puente jardin", "b&b", "141")
_CORRIENTES = set("""
a al algo ante antes asi aun bajo cada casi como con contra cual cuando de del desde donde dos e el ella ellas
ellos en entre era es esa ese eso esta este esto estos fue ha han hasta hay la las le les lo los mas me mi muy
ni no nos o otra otro para pero por porque que quien se ser si sin sobre son su sus tambien tan te tras tres
tu un una uno unos unas y ya ano anos dia dias mes meses siglo despues ahora hoy ayer manana nuevo nueva nuevos
nuevas gran grandes primer primera ultimo ultima mil millones millon euros ciudad pueblo centro zona barrio calle
ayuntamiento junta gobierno plan proyecto proyectos obra obras construccion construir construira construye
aprueba aprobado aprobada luz verde licencia licencias tendra sera seran volvera estara permitira hotel hoteles
hotelero hotelera vivienda viviendas pisos edificio edificios residencia residencial promocion promotora nave
naves planta parque comercial supermercado inversion invertira invierte euros sus sumara convertir convertira
espana espanol espanola recuperara recupera historico historica emblematico emblematica asi sera vez veces
segunda tercera cuarta quinta mayores piedra coloca colocan colocacion inicia inician parte ordena litigio
justicia tsjc tribunal supremo futura futuro""".split())


def _distintivas(titulo: str) -> set[str]:
    return {p for p in re.findall(r"[a-z0-9ñ&]+", norm(titulo)) if p not in _CORRIENTES and (len(p) >= 3 or p.isdigit())}


def misma_noticia(a: set[str], b: set[str]) -> bool:
    """Dos titulares cuentan lo mismo si comparten al menos 3 palabras distintivas y la mitad de las del más corto."""
    comunes = a & b
    return len(comunes) >= 3 and len(comunes) >= 0.5 * min(len(a), len(b))


def quitar_repetidas(obras: list[dict], anteriores: list[str] = ()) -> list[dict]:
    """Deja una sola noticia por suceso (la primera), también frente a titulares ya guardados (`anteriores`)."""
    vistos = [_distintivas(t) for t in anteriores]
    salida = []
    for o in obras:
        d = _distintivas(o["titulo"])
        if any(misma_noticia(d, v) for v in vistos):
            continue
        vistos.append(d)
        salida.append(o)
    return salida


def buscar_todo(dias: int = 2) -> list[dict]:
    vistas, obras, fallos = set(), [], 0
    for q in BUSQUEDAS:
        url = ("https://news.google.com/rss/search?q=" + urllib.parse.quote(f"{q} when:{dias}d")
               + "&hl=es&gl=ES&ceid=ES:es")
        noticias = None
        for intento in range(2):  # si Google pide calma (error 429), se espera y se reintenta una vez
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (buscador-obras)"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    noticias = leer_rss(r.read())
                break
            except Exception as e:
                if intento == 1:
                    print(f"  aviso: búsqueda de noticias fallida ({q}): {e}")
                else:
                    time.sleep(30)
        if noticias is None:
            fallos += 1
            continue
        for n in noticias:
            o = a_obra(n)
            if o and o["id"] not in vistas:
                vistas.add(o["id"])
                obras.append(o)
        time.sleep(3)  # no saturar el servicio
    if fallos == len(BUSQUEDAS):
        raise RuntimeError("no se ha podido consultar ninguna búsqueda de noticias")
    return quitar_repetidas(obras)
