"""Grandes proyectos privados que pasan por el BOE (datos abiertos oficiales).

Cada día el BOE publica, en la sección III (resoluciones) y en la V-B (otros anuncios oficiales),
autorizaciones e informaciones públicas de proyectos privados: plantas solares, parques eólicos,
subestaciones, baterías, plantas de biogás o hidrógeno, industrias... Indican el promotor (empresa) y el
municipio, y son obras grandes antes de que empiecen. Aquí se leen los sumarios diarios y se quedan
solo esos anuncios.

API: https://www.boe.es/datosabiertos/api/boe/sumario/AAAAMMDD (reutilización libre citando la fuente).
"""
from __future__ import annotations

import re
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

from .lugares import comunidad_de, ubicar
from .texto import norm, reconocer_zona

URL_SUMARIO = "https://www.boe.es/datosabiertos/api/boe/sumario/{fecha}"
USER_AGENT = "buscador-obras/1.0 (datos abiertos BOE)"
SECCIONES = ("3", "5B")

# Lo que se construye: instalaciones y proyectos
_QUE = re.compile(
    r"\b(planta|parque|instalacion|fotovoltaic\w*|solar|eolic\w*|subestacion|linea (?:aerea|subterranea|electrica)|"
    r"almacenamiento|baterias|hidrogeno|electrolizador|biogas|biometano|hibridacion|repotenciacion|"
    r"centro de datos|centro logistico|nave|industria\w*|fabrica|urbanizacion|complejo|hotel|edificio|"
    r"gasoducto|oleoducto|desaladora|depuradora|embalse|presa|central (?:hidroelectrica|termica)|"
    r"proyecto de construccion|proyecto basico)\b")
# El trámite: autorización, impacto ambiental, información pública, utilidad pública
_TRAMITE = re.compile(
    r"\b(autorizacion administrativa|autorizacion ambiental|declaracion de impacto ambiental|"
    r"impacto ambiental|utilidad publica|informacion publica|evaluacion ambiental)\b")
# Lo que no interesa (agua, títulos, correcciones, denegaciones, deslindes...)
_FUERA = re.compile(
    r"\b(concesion de aguas?|aguas (?:publicas|subterraneas|superficiales)|aprovechamiento de \d|vertido|"
    r"extravio|titulo universitario|se corrigen errores|correccion de errores|desestima|deniega|denegacion|"
    r"caducidad|archivo del|se archiva|deslinde|dominio publico maritimo|ordenanza|licencia transitoria|"
    r"servicio portuario|concesion para la (?:habilitacion|explotacion) de un local|oficina de \d|"
    r"extincion|se extingue|revocacion|se revoca|renuncia|desistimiento|transmision de la titularidad|cambio de titularidad|"
    r"tramo urbano|linea limite de edificacion|necesidad de ocupacion|expropiacion|pastos|"
    r"proyecto de trazado|estudio informativo)\b")
# Organismos cuyos anuncios casi nunca son obra privada, salvo que hablen de construir
_SOLO_SI_CONSTRUYE = re.compile(r"\b(autoridad portuaria|confederacion hidrografica|demarcacion de carreteras|"
                                r"administrador de infraestructuras ferroviarias|costas)\b")

_SOCIEDAD = (r"(?:S\.?\s?L\.?\s?U\.?|S\.?\s?A\.?\s?U\.?|S\.?\s?L\.?\s?L\.?|S\.?\s?L\.?|S\.?\s?A\.?|S\.?\s?COOP\.?|"
             r"Sociedad An[oó]nima(?: Unipersonal)?|Sociedad Limitada(?: Unipersonal)?)")
# Empresa promotora: "...otorga a Planta FV 127, SLU, autorización..." / "cuyo titular es Red Eléctrica de España, SAU"
_EMPRESA = re.compile(
    r"(?:otorga a|concede a(?: favor de)?|a favor de|concesi[oó]n a|solicitud de|promovid[oa] por|presentada por|"
    r"solicitada por|cuyo (?:titular|promotor) es|titularidad de|promotor[a]?:?|titular:?|de la empresa)\s+"
    r"(?:la (?:sociedad|mercantil|empresa)\s+)?"
    rf"([A-ZÁÉÍÓÚÑ0-9][^,;()«»\"]{{1,80}}?,?\s+{_SOCIEDAD})(?=[\s,.;)]|$)")
# "término municipal de Tordesillas (Valladolid)" / "TM Salteras (Sevilla)" / "términos municipales de A, B y C"
_TM = re.compile(r"(?:t[ée]rminos? municipal(?:es)?|\bT\.\s?M\.|\bTM)\s+(?:de\s+)?"
                 r"(.+?)(?=\s*\(|,\s*(?:en|isla|provincia|en la|para|resultando|con)\b|\s+en la (?:provincia|comarca|isla)|"
                 r"\.\s|\.$|;|$)", re.I)
_PROV_PAREN = re.compile(r"^\s*\(([^()]+)\)")
_NOMBRE = r"[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+(?:[ -](?:de |del )?[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+)*"
_PROVINCIA_DE = re.compile(rf"\bprovincias? de ({_NOMBRE}(?:(?:,\s*|\s+y\s+|\s+e\s+){_NOMBRE})*)")
# La oficina que publica ("Subdelegación del Gobierno en Zaragoza") no es el lugar de la obra, solo una pista
_OFICINA = re.compile(r"(?:Subdelegaci[oó]n|Delegaci[oó]n)(?: Territorial)?(?: del Gobierno)?"
                      r"(?:(?!por (?:el|la) (?:que|cual)|sobre |de [Aa]utorizaci|somete|\.).){0,170}?"
                      r"\ben ([A-ZÁÉÍÓÚÑ][\wáéíóúñ]+(?: de [A-ZÁÉÍÓÚÑ][\wáéíóúñ]+)?)")
# "en La Luisiana (Sevilla)", "situado en A, B y C (Burgos)", "en Langa de Duero (Soria) y La Vid y Barrios (Burgos)"
_LUGAR_PAREN = re.compile(r"(?:\ben |(?<=\))\s*(?:,|y|e)\s+)([A-ZÁÉÍÓÚÑ][^()]{0,160}?)\s*\(([^()]+)\)")


def _partir(lista: str) -> list[str]:
    """'A, B y C' -> ['A', 'B', 'C'], pero 'La Vid y Barrios' (un solo municipio) se respeta."""
    from .lugares import _municipios
    conocidos = _municipios()
    salida = []
    for trozo in re.split(r",\s*", lista):
        trozo = re.sub(r"^(?:y|e)\s+(?=[A-ZÁÉÍÓÚÑ])", "", trozo.replace("’", "'").strip(" ."), flags=re.I)
        if not trozo:
            continue
        if norm(trozo) in conocidos or not re.search(r"\s(?:y|e|i)\s", trozo):
            salida.append(trozo)
        else:
            # 'Calera y Chozas y Alcolea de Tajo' -> ['Calera y Chozas', 'Alcolea de Tajo']
            piezas = re.split(r"\s+(y|e|i)\s+", trozo)
            actual = piezas[0]
            for i in range(1, len(piezas) - 1, 2):
                junto = f"{actual} {piezas[i]} {piezas[i + 1]}"
                if norm(junto) in conocidos:
                    actual = junto
                else:
                    salida.append(actual.strip(" ."))
                    actual = piezas[i + 1]
            salida.append(actual.strip(" ."))
            salida = [x for x in salida if x]
    # Lo que sigue a la lista suele ser el resto de la frase ("..., De doble circuito a 400 kV"): se corta
    # en el primer trozo que no parece un nombre de municipio
    buenos = []
    for n in salida:
        n = n.replace("’", "'").strip(" .\"'”“«»")
        if norm(n) not in conocidos:
            n = re.sub(r"\s+en(?:\s+(?:la|el|las|los))?(?:\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+)?$", "", n)  # 'Agost en la'
            n = re.sub(r"^De\s+(?=[A-ZÁÉÍÓÚÑ])", "", n)  # 'De Lopera'
        if norm(n) in conocidos or _PARECE_MUNICIPIO.fullmatch(n):
            buenos.append(n)
        else:
            break
    return buenos


_PARECE_MUNICIPIO = re.compile(
    r"(?!(?:De|Del|La|Las|Los|El|En|Y|E|Sita|Sito|Promovid[oa]|Expediente)\b)"
    r"[A-ZÁÉÍÓÚÑ][\wáéíóúñüàèòïç'·-]*(?:\s+(?:(?:de|del|la|las|los|el|i)\s+)*(?:[dl]')?[A-ZÁÉÍÓÚÑ]"
    r"[\wáéíóúñüàèòïç'·-]*){0,4}"
    r"|(?:La|Las|Los|El|O|A|L')\s?[A-ZÁÉÍÓÚÑ][\wáéíóúñüàèòïç'·-]*(?:\s+(?:(?:de|del|la|las|los|el|i)\s+)*"
    r"(?:[dl]')?[A-ZÁÉÍÓÚÑ][\wáéíóúñüàèòïç'·-]*){0,4}")
_MW = re.compile(r"(\d+(?:[.,]\d+)?)\s*(MW|MWp|MWn|kW|kWp)\b")


def descargar_sumario(dia: date, intentos: int = 3) -> bytes | None:
    """XML del sumario del BOE de ese día, o None si ese día no hubo BOE (domingos, festivos)."""
    url = URL_SUMARIO.format(fecha=dia.strftime("%Y%m%d"))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/xml"})
    for i in range(intentos):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None  # no hay BOE ese día
            if i == intentos - 1:
                raise
        except Exception:
            if i == intentos - 1:
                raise
        time.sleep(10 * (i + 1))
    return None


def interesa(titulo: str) -> bool:
    t = norm(titulo)
    if not (_QUE.search(t) and _TRAMITE.search(t)) or _FUERA.search(t):
        return False
    if _SOLO_SI_CONSTRUYE.search(t) and not re.search(r"\b(?:construccion|construir|obras de)\b", t):
        return False
    return True


def _estado(titulo: str) -> str:
    t = norm(titulo)
    if re.search(r"\binforme de impacto ambiental|declaracion de impacto ambiental\b", t) and \
            re.search(r"\bse formula\b", t):
        return "IMPACTO_AMBIENTAL"
    if "informacion publica" in t:
        return "INFO_PUBLICA"
    if re.search(r"\b(?:se otorga|otorga|se concede|concede|se autoriza|autoriza a|concesion a|se declara|"
                 r"declara,? en concreto)\b", t) or (t.startswith(("resolucion", "anuncio de resolucion"))
                                                    and "autorizacion administrativa" in t):
        return "AUTORIZADA"
    return "INFO_PUBLICA"


def _zona_provincia(texto: str) -> str | None:
    z = reconocer_zona(texto.strip())
    return z[1] if z and z[0] == "provincia" else None


def _bonito(nombre: str) -> str:
    """'Morón De La Frontera' -> 'Morón de la Frontera'."""
    n = nombre.strip(" .")
    if n.isupper() and len(n) > 3:  # 'LA ADRADA' -> 'La Adrada'
        n = n.title()
    n = n[:1].upper() + n[1:]
    return n[:1] + re.sub(r"\b(De|Del|La|Las|Los|El|Y|I)\b(?=\s)", lambda m: m.group(1).lower(), n[1:])


def _lugar(titulo: str, departamento: str) -> dict:
    """Municipio(s) y provincia de la obra, sin confundirlos con la oficina que publica el anuncio."""
    oficina = _OFICINA.search(titulo)
    pista = oficina.group(1) if oficina else None
    if not pista:  # anuncios de comunidades autónomas: su nombre sirve de pista
        pista = re.sub(r"^(?:comunidad autonoma de(?:l| la| las| los)?|comunitat|comunidad foral de|principado de|"
                       r"region de|ciudad de)\s+", "", norm(departamento))
    texto = titulo[:oficina.start()] + titulo[oficina.end():] if oficina else titulo
    # Provincias nombradas expresamente ("en la provincia de Zaragoza", "en las provincias de Toledo y Madrid")
    provs = []
    for m in _PROVINCIA_DE.finditer(texto):
        for trozo in re.split(r",\s*|\s+y\s+", m.group(1)):
            p = _zona_provincia(trozo)
            if p and p not in provs:
                provs.append(p)
    texto = _PROVINCIA_DE.sub(" ", texto)  # "provincia de Badajoz" no es la ciudad de Badajoz

    def resultado(nombres, prov):
        municipio = ", ".join(_bonito(n) for n in nombres) or None
        return {"municipio": municipio, "provincia": prov, "comunidad": comunidad_de(prov) if prov else None}

    for m in _TM.finditer(texto):
        nombres = _partir(m.group(1))
        if not nombres:
            continue
        tras = _PROV_PAREN.match(texto[m.end():])
        prov = _zona_provincia(tras.group(1)) if tras else None
        if not prov and len(provs) == 1:
            prov = provs[0]
        if not prov:  # deducirla del propio municipio
            prov = ubicar(_bonito(nombres[0]), pista=pista)["provincia"]
        return resultado(nombres, prov)

    # "en La Luisiana (Sevilla)": lugar seguido de su provincia entre paréntesis
    pares = []
    for m in _LUGAR_PAREN.finditer(texto):
        prov = _zona_provincia(m.group(2))
        if not prov:
            continue
        lista = re.split(r"\ben ", m.group(1))[-1]  # quedarse con lo que va tras el último "en"
        for n in _partir(lista):
            if norm(n) != norm(prov) and n[:1].isupper():
                pares.append((n, prov))
    if pares:
        provincias_vistas = {p for _, p in pares}
        if len(provincias_vistas) == 1:
            return resultado([n for n, _ in pares], pares[0][1])
        return {"municipio": ", ".join(f"{_bonito(n)} ({p})" for n, p in pares), "provincia": None,
                "comunidad": (lambda cs: cs.pop() if len(cs) == 1 else None)({comunidad_de(p) for _, p in pares})}

    lugar = ubicar(texto, pista=pista)
    dudoso = lugar.pop("dudoso", False)
    if len(provs) == 1 and lugar["provincia"] != provs[0]:
        lugar = {"municipio": None, "provincia": provs[0], "comunidad": comunidad_de(provs[0])}
    elif len(provs) > 1 and not lugar["provincia"]:
        coms = {comunidad_de(p) for p in provs}
        lugar = {"municipio": None, "provincia": None, "comunidad": coms.pop() if len(coms) == 1 else None}
    if not lugar["provincia"] and not dudoso and not provs:
        p = _zona_provincia(pista or "")  # la (Sub)delegación en X tramita obras de la provincia X
        if p and oficina:
            lugar = {"municipio": None, "provincia": p, "comunidad": comunidad_de(p)}
    if len(provs) > 1 and not lugar["municipio"]:
        lugar["municipio"] = "Provincias de " + " y ".join(provs)
    if not lugar["comunidad"]:
        z = reconocer_zona(pista or "")
        if z and z[0] == "comunidad":
            lugar["comunidad"] = z[1]
    return lugar


def leer_sumario(xml_bytes: bytes, dia: date) -> list[dict]:
    raiz = ET.fromstring(xml_bytes)
    obras = []
    for sec in raiz.iter("seccion"):
        if sec.get("codigo") not in SECCIONES:
            continue
        for dep in sec.iter("departamento"):
            for it in dep.iter("item"):
                titulo = (it.findtext("titulo") or "").strip()
                ident = (it.findtext("identificador") or "").strip()
                if not titulo or not ident or not interesa(titulo):
                    continue
                emp = _EMPRESA.search(titulo)
                potencia = _MW.search(titulo)
                lugar = _lugar(titulo, dep.get("nombre") or "")
                obras.append({
                    "id": f"boe:{ident}",
                    "fuente": "boe",
                    "expediente": ident,
                    "categoria": "autorizacion",
                    "estado": _estado(titulo),
                    "titulo": titulo,
                    "organo": (dep.get("nombre") or "").title().replace(" De ", " de ").replace(" Y ", " y ")
                              .replace(" Del ", " del ").replace(" La ", " la ").replace(" El ", " el "),
                    "solicitante": emp.group(1).strip(" ,") if emp else None,
                    "duracion": f"{potencia.group(1)} {potencia.group(2)}" if potencia else None,
                    "municipio": lugar["municipio"],
                    "provincia": lugar["provincia"],
                    "comunidad": lugar["comunidad"],
                    "fecha_publicacion": dia.isoformat(),
                    "enlace": (it.findtext("url_html") or "").strip() or None,
                    "actualizado": datetime(dia.year, dia.month, dia.day, tzinfo=timezone.utc)
                    .strftime("%Y-%m-%dT%H:%M:%SZ"),
                })
    return obras


def buscar_todo(dias: int = 3, hoy: date | None = None) -> list[dict]:
    """Lee los sumarios de los últimos `dias` días (incluido hoy)."""
    hoy = hoy or datetime.now(timezone.utc).date()
    obras, leidos, fallos = [], 0, 0
    for n in range(dias - 1, -1, -1):
        dia = hoy - timedelta(days=n)
        try:
            xml = descargar_sumario(dia)
        except Exception as e:
            print(f"  aviso: no se pudo leer el BOE del {dia}: {e}")
            fallos += 1
            continue
        if xml is None:
            continue
        leidos += 1
        obras += leer_sumario(xml, dia)
        time.sleep(1)
    if fallos and not leidos:
        raise RuntimeError("no se ha podido leer ningún sumario del BOE")
    return obras
