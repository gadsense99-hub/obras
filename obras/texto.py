"""Utilidades de texto: quitar tildes, reconocer provincias y entender búsquedas sencillas."""
from __future__ import annotations

import difflib
import html
import re
import unicodedata
from datetime import date, timedelta
from functools import lru_cache

from .nuts import COMUNIDADES, PROVINCIAS


def norm(s: str | None) -> str:
    """minúsculas y sin tildes: 'Málaga' -> 'malaga'."""
    s = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def texto_buscable(s: str | None) -> str:
    """Texto para buscar por palabras: sin tildes ni signos, con un espacio al principio y al final.
    'Obras en Vigo (Pontevedra).' -> ' obras en vigo pontevedra '"""
    return " " + " ".join(re.findall(r"[a-z0-9]+", norm(s))) + " "


# Referencias catastrales: urbana (14 o 20 caracteres, "8034201VM4083S0001WX") y rústica ("28026A002000200000DK")
# (también la rústica sin los 6 últimos: "39039A00100475" = provincia y municipio, A, polígono 001, parcela 00475)
_CATASTRO_CODIGO = r"(?:\d{7}[A-Z]{2}\d{4}[A-Z](?:\d{4}[A-Z]{2})?|\d{5}[A-Z]\d{12}[A-Z]{2}|\d{5}[A-Z]\d{8}\b)"
_CATASTRO = re.compile(
    r",?\s*(?:con |y |de |e )?(?:en )?(?:la |las |sus? )?(?:parcelas? |finca )?(?:con )?(?:las? )?"
    r"referencias? catastral(?:es)?\s*(?:n\.?[º°o]\s*|número\s*)?:?\s*"
    r"(?:[0-9A-Zª](?:[0-9A-Zª ]|\ba\b){12,26}[0-9A-Z](?:\s*(?:,|y|e)\s*[0-9A-Zª][0-9A-Zª ]{12,26}[0-9A-Z])*)?|"
    r",?\s*\(?\s*(?:RC|Ref\.?\s*Cat\.?)\s*:?\s*" + _CATASTRO_CODIGO + r"\s*\)?|"
    r",?\s*\b(?:en |de )?(?:la )?(?:finca |parcela )?" + _CATASTRO_CODIGO + r"\b", re.I)
# "parcela 59 del polígono 17", "parcelas 3 y 10.003 del polígono 7", "polígono 2, parcela 34"
# (no "polígono industrial"); números de parcela con miles, letras, "bis" o guiones
_NUM_PARCELA = r"\d[\d.]*(?:\s?(?:bis|(?![ye]\b)[a-z]\b))?(?:\s?-\s?\d[\d.]*[a-z]?)*(?:\s?\([a-z]\))?"
_LISTA_PARCELAS = rf"{_NUM_PARCELA}(?:\s*(?:,\s*(?:y|e)?|y|e)\s*{_NUM_PARCELA})*"
_DEL_CATASTRO = r"(?:,?\s+del catastro(?: de r[uú]stica| r[uú]stico)?)?"
_POLIGONO = re.compile(
    # primero "polígono 502, parcela 117" (si no, se quitaría el polígono y quedaría la parcela)
    rf",?\s*(?:en |de |-\s*)?(?:la finca (?:catastral )?|el )?(?:pol[ií]gono |polig\.\s*|pol\.\s*)(?:n\.?[º°o]\s*)?\d+,?\s*(?:y\s*)?parcelas? "
    rf"(?:n\.?[º°o]\s*)?{_LISTA_PARCELAS}{_DEL_CATASTRO}|"
    rf",?\s*(?:en |de |y |e |sit[ao] en |situada en |ubicad[oa] en )?(?:la |las |varias )?(?:parcelas? "
    rf"(?:catastral(?:es)? )?(?:n\.?[º°o]\s*)?{_LISTA_PARCELAS}(?:\s*«[^»]{{1,40}}»)?(?:,?\s*recinto \d+)?,?\s*-?\s*|"
    rf"varias parcelas )?(?:del |de (?:los )?)?pol[ií]gonos? (?:catastral )?(?:n\.?[º°o]\s*)?\d+(?:\s*(?:,|y)\s*\d+)*"
    rf"(?:\s*\([^()]{{1,40}}\))?(?!\s*industrial){_DEL_CATASTRO}",
    re.I)


# "con emplazamiento en sa Tallada d'en Forn parcela 167", "PFV Mallorca V Parcela 189, 190, 191, del municipio":
# una parcela suelta (sin polígono) también señala la finca. No si va con artículo ("Plan Especial de la parcela 2
# del A.E. 10": es una parcela urbana de un plan) ni detrás de "manzana"/"sector".
_PARCELA_SUELTA = re.compile(
    rf"(?<!\bla)(?<!\blas)(?<!\bmanzana)(?<!\bsector),?(?:\s+en)?\s+parcelas?\s+(?:n\.?[º°o]\s*)?{_LISTA_PARCELAS}"
    rf"(?=\s*(?:[,;)]|$|del municipio|del t[ée]rmino|en el|de [A-ZÁÉÍÓÚ]|\())", re.I)


def quitar_catastro(texto: str) -> str:
    """Quita referencias catastrales y 'polígono X, parcela Y' de un título (pueden señalar la finca de alguien)."""
    limpio = _PARCELA_SUELTA.sub("", _POLIGONO.sub("", _CATASTRO.sub("", texto or "")))
    # código REGA de la explotación ganadera ("REGA: ES450690000074", "explotación ganadera ES501050000054")
    limpio = re.sub(r"\s*(?:\(?(?:c[oó]digo\s+)?REGA\)?:?\s*(?:n\.?[º°]\s*)?)?\bES\s?\d{12}\b\)?", "", limpio)
    limpio = re.sub(r"\s+([,.;)])", r"\1", re.sub(r"\(\s*\)", "", limpio))
    # lo que queda al quitar la referencia: "en la finca sita en y, que se tramita amparada..."
    limpio = re.sub(r",?\s*en (?:la|una) finca sit[ao] en(?:\s+y)?(?:,\s*que se tramita\b.*)?(?=[,.;]|$)", "", limpio)
    return re.sub(r"\s{2,}", " ", limpio).strip(" ,;")


_DIRECCION = re.compile(
    # también "..., calle Rafael Alberti, del 1 al 27", "calle San Millán, 50", "calle Juan Lascarro, número 29"
    r"(?:,?\s*(?:situad[oa]s? |sit[oa]s? |ubicad[oa]s? )?(?:\ben (?:la |el )?|\bal )|,\s*|\s+y (?:la |el )?)(?:(?:calle|avenida|avda\.|"
    r"plaza|paseo|traves[ií]a|ronda|carrer|camino)\s|c/\s?)(?:[^,;().]|\.(?!\s)){1,60}?(?:\s*,?\s*(?:(?:\bn[úu]meros?|\bn[úu]ms?\.?|"
    r"\bn\.?\s?[º°o](?![a-záéíóúñ]))\s*[\w/-]+(?:\s+y\s+\d+\b)?|\d+[A-Za-z]?\b|"
    r"del \d+ al \d+)|(?=[,;()…]|$))(?:,?\s*del \d+ al \d+)?"
    # "16-18", "1, 2, 3, 5 y 7", "80-local izquierdo", "1- 1ª planta", ", local 25"
    r"(?:\s*(?:[-–,]|y)\s*\d+[A-Za-z]?\b)*(?:\s*[-,]?\s*(?:\d+[ºª]\s*)?(?:local|bajo|planta|piso|puerta)\b"
    r"(?:\s+(?:izquierd[oa]|derech[oa]|baja|alta|puerta|\d+\w*)\b)*|\s+(?:izquierd[oa]|derech[oa])\b)?", re.I)


# "a favor del empresario JUAN ANTONIO X Y con NIF 52684281K", "para Juan José X Y DNI: 75239232E": nombre y DNI de un
# autónomo en el título de un contrato. Solo con la etiqueta (DNI/NIF...) delante: "Expediente 2026/AR46U/00000377E" no.
_NOMBRE_Y_DNI = re.compile(
    r"(?P<nombre>(?:(?:D\.ª?|Dña\.?|Dª|Don|Doña)\s*)?(?:[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑa-záéíóúñü'-]+\s+){1,4}"
    r"[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑa-záéíóúñü'-]+\s*,?\s*)?"
    r"(?:con\s+)?(?:D\.?N\.?I\.?|N\.?I\.?F\.?|C\.?I\.?F\.?|NIE)\s*(?:n\.?[º°o]\.?\s*)?:?\s*"
    # "52684281K", "52.584.357-D", "52 584 357 D", "X-1234567-L"
    r"(?:\d{1,2}[.\s]?\d{3}[.\s]?\d{3}\s?-?\s?[A-Z]|[XYZ][-.\s]?\d{7}[-.\s]?[A-Z])\b")


# Piso y puerta de una vivienda ("planta 3, letra E", "portal A, planta 1, letra B", "3ºB", "1º C", "2º izquierda"):
# la calle de un bloque no señala a nadie; el piso, sí
_PISO = re.compile(r",?\s*(?:portal\s+\w{1,3},?\s*)?(?:planta|piso)\s*\d+\w{0,2},?\s*(?:letras?|puertas?)\s*\w{1,3}\b"
                   r"(?:\s*(?:,|y)\s*\d{1,3}[A-Za-z]?\b)*|"
                   r",?\s*[-–]?\s*\b\d{1,2}\s?[º°ª]\s*(?:[A-H]\b|izq\w*|dcha\.?|dch\w*|derech\w*|d[uú]plex\s*\w?\b)"
                   r"(?:\s*y\s*\d{1,2}\s?[º°ª]\s*(?:[A-H]\b|d[uú]plex\s*\w?\b))?", re.I)


def quitar_piso(texto: str) -> str:
    """Solo en títulos de viviendas: 'Reforma de la vivienda en calle X 29, planta 3, letra E.' -> '... calle X 29.'"""
    if not texto or not re.search(r"(?i)viviend", texto):
        return texto
    return re.sub(r"\s+([,.;)])", r"\1", _PISO.sub("", texto)).strip()


def quitar_dni(texto: str) -> str:
    """Quita el DNI de una persona y el nombre que lo precede ('... con el proveedor un autónomo')."""
    limpio = _NOMBRE_Y_DNI.sub(lambda m: "un autónomo" if m.group("nombre") else "", texto or "")
    return re.sub(r"\s{2,}", " ", re.sub(r"\s+([,.;)])", r"\1", limpio)).strip(" ,;")


# "redactado por el arquitecto Juan José X Y (Coal. nº 2.611)", "firmado por Pablo X Y con n.º de colegiado 3219 del
# Colegio Oficial de Ingenieros Industriales", "redactada por la funcionaria Fátima X Y": el nombre del técnico fuera
# (se deja la profesión). Las empresas ("redactado por Gestión de Planeamiento y Arquitectura, S. L.") se quedan.
_PALABRA = r"(?:[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+|[A-ZÁÉÍÓÚÑ]{2,}|[A-ZÁÉÍÓÚÑ]\.)"
_FIRMANTE = re.compile(
    # ("firmado en marzo de 2026 por X", "redactado el 3 de mayo de 2026 por X")
    r"(?P<antes>\b(?:redactad|firmad|suscrit|elaborad|realizad)[oa]s?"
    r"(?:\s+(?:en (?:\w+ de )?\d{4}|el \d{1,2} de \w+ de \d{4}|con fecha [\d/.-]+))?\s+por\s+(?:(?:el|la|los|las)\s+)?"
    r"(?i:(?:arquitect[oa]s?|ingenier[oa]s?|t[ée]cnic[oa]s?|funcionari[oa]|aparejador(?:a)?|"
    r"de caminos,? canales y puertos|industrial|agr[oó]nom[oa]|de montes|superior|municipal|"
    r"del servicio [a-záéíóú ]{3,30}|ICCP)\s*,?\s*)*)"
    r"(?:(?:D|Dña|Doña|Don|D\.ª|Dª|DON|DOÑA)\.?\s*)?"
    # palabras del nombre: "Luis", "LUIS", "I." (inicial); de 2 a 5, y quizá un segundo nombre tras "y"
    rf"(?P<nombre>{_PALABRA}(?:[\s-]+(?:de |del |de la |DE |DEL )?{_PALABRA}){{1,4}}"
    rf"(?:\s+y\s+(?:(?:D|Dña|Doña|Don|D\.ª|Dª)\.?\s*)?{_PALABRA}(?:[\s-]+(?:de |del |de la )?{_PALABRA}){{1,4}})?)"
    r"(?P<despues>\s*(?i:\((?:Coal?|col(?:egiado)?)\.?[^)]{0,30}\)|,?\s*con\s+n\.?\s?[º°o]\.?\s*de colegiad[oa]\s*[\d.]+"
    r"(?:\s+del Colegio Oficial de [^,;.(]{0,60})?|,?\s*colegiad[oa]\s*(?:n\.?\s?[º°o]\.?\s*)?[\d.]+"
    r"(?:\s+del Colegio Oficial de [^,;.(]{0,60})?)?)")


_NO_PERSONA = re.compile(
    r"\b(?:Estudio|Arquitect\w*|Ingenier\w*|Consult\w*|Diputaci\w*|Ayuntamiento|Servicios?|Oficina|Departamento|"
    r"Direcci\w*|Gesti\w*|Proyect\w*|Urbanismo|Grupo|Taller|Universidad|Junta|Consejer\w*|Confederaci\w*|Empresa|"
    r"Instituto|Agencia|Sociedad|Colegio|Comunidad|Mancomunidad|Consorcio|Gobierno|Generalitat|Cabildo|Consell|"
    r"Ministerio|Demarcaci\w*|Secci\w*|[ÁA]rea|Unidad|Equipo|Gabinete|Asociaci\w*|Fundaci\w*|Promociones|Obras|"
    r"Construcciones|Infraestructuras|Planeamiento|Territorio|Redacci\w*|Medio|Agua|Aguas|Canal|Puertos?|"
    r"Arquitectura|Ingenier[ií]a|T[ée]cnic[ao]|Municipal|Provincial|Pliego|Anexo|Memoria|Obra|Asociad[oa]s|"
    r"Partners|SLP|SLU|SAU|SL|SA|SCP|CB|UTE)\b", re.I)


# "por la Arquitecta Doña Ana X Y", "del Arquitecto Colegiado N º 2281 D. Bernardo X Y", "Ingeniero Civil, D. Alberto X"
# (tras la profesión; "calle D. Alejo Abellán" o "Plaza Don Juan Calvo" no son técnicos y se quedan)
_TECNICO_DON = re.compile(
    r"(?P<antes>(?i:\b(?:arquitect[oa]|ingenier[oa](?: civil| industrial| agr[oó]nomo| de montes| de caminos[^,]{0,30})?"
    r"|t[ée]cnic[oa](?: municipal)?|aparejador(?:a)?|colegiad[oa](?:\s+n\.?\s?[º°o]?\s*[\d.]+)?|un técnico)\s*,?\s*"
    r"(?:y\s+)?))(?:D|Dña|Dª|D\.ª|Doña|Don|DON|DOÑA)\.?\s*"
    rf"(?P<nombre>{_PALABRA}(?:[\s-]+(?:de |del |de la )?{_PALABRA}){{1,4}}"
    rf"(?:\s+y\s+(?:(?:D|Dña|Doña|Don|D\.ª|Dª)\.?\s*)?{_PALABRA}(?:[\s-]+(?:de |del |de la )?{_PALABRA}){{1,4}})?)")
# "Contrato de gasto menor, con Francisco Javier X Y, que tiene por objeto..." -> "con un autónomo"
_CONTRATO_CON = re.compile(r"(?P<antes>\b[Cc]ontrat\w*[^,.]{0,40},?\s+con)\s+(?P<nombre>[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+"
                           r"(?:\s+(?:de |del )?[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+){2,4})(?=\s*,)")


def _empresa_detras(texto: str, m) -> bool:
    """¿Lo que parece un nombre es una empresa? ('Nedgia Andalucía S.A.', 'Ruíz-Larrea & Asociados')"""
    ventana = texto[m.start("nombre"):m.end("nombre") + 14]
    resto = texto[m.end("nombre"):m.end("nombre") + 14]
    return bool(re.search(r"\bS\.\s?(?:L|A|COOP)\b", ventana) or
                re.match(r",?\s*S\.?\s?[LA]\b|,?\s*SL|,?\s*SA\b|\s*&|\s+(?:Ingenier|Arquitect|Consult|Estudio|Proyect|"
                         r"y Asociados|Asociados)", resto))


def quitar_firmantes(texto: str) -> str:
    texto = texto or ""
    texto = _TECNICO_DON.sub(lambda m: m.group(0) if _empresa_detras(texto, m) or _NO_PERSONA.search(m.group("nombre"))
                             else m.group("antes").rstrip(" ,y") + " ", texto)
    texto = _CONTRATO_CON.sub(lambda m: m.group(0) if _NO_PERSONA.search(m.group("nombre"))
                              else m.group("antes") + " un autónomo", texto)

    def cambio(m):
        if _empresa_detras(texto, m):
            return m.group(0)  # es una empresa
        organismo = _NO_PERSONA.search(m.group("nombre"))
        if organismo:
            delante = m.group("nombre")[:organismo.start()].split()
            cola = m.group("nombre")[organismo.start():] + texto[m.end("nombre"):m.end("nombre") + 25]
            if len(delante) < 2 or re.search(r"\b(?:SLP|SLU|SL|SA|SAU|S\.\s?L|S\.\s?A)\b", cola):
                # "Oficina Técnica Municipal", "EPTISA SERVICIOS DE INGENIERIA", "RAMÓN X ESTUDIO DE ARQUITECTURA SLP"
                return m.group(0)
            # "D. Juan Luis Torres Sánchez Obra financiada...": el nombre acaba antes de "Obra"
            sobra = m.group("nombre")[organismo.start():] + texto[m.end("nombre"):m.end()]
            return cambio_nombre(m) + sobra
        return cambio_nombre(m)

    def cambio_nombre(m):
        antes = m.group("antes").rstrip(" ,")
        if re.search(r"\bpor(?:\s+(?:el|la|los|las))?$", antes):
            # "redactado por D. Luis X" -> "redactado por un técnico"
            antes = re.sub(r"\bpor(?:\s+(?:el|la|los|las))?$", "por un técnico", antes)
        return antes + " "
    limpio = _FIRMANTE.sub(cambio, texto or "")
    # restos de un apellido partido por el PDF: "Jon Arra tibel Uranga" -> "un técnico tibel Uranga" -> "un técnico"
    limpio = re.sub(r"(por un técnico)\s+[a-záéíóúñ]{2,10}(?:\s+[A-ZÁÉÍÓÚ][\wáéíóúñ-]*){1,3}(?=\s*\(|[,.;]|$)",
                    r"\1", limpio)
    # "redactado por el arquitecto técnico del Ayuntamiento, D. Jesús X Y" -> sin el nombre
    limpio = re.sub(r"((?:redactad|firmad|elaborad|suscrit)[oa]s? por (?:el|la|los|las) [^.;,]{3,80}?),\s*"
                    r"(?:D\.ª?|Dª\.?|Dña\.?|Don|Doña)\s*[A-ZÁÉÍÓÚ][\wáéíóúñ]+(?:\s+(?:de\s+(?:la\s+)?)?[A-ZÁÉÍÓÚ][\wáéíóúñ-]*){1,4}",
                    r"\1", limpio)
    def senyor(m):
        if _NO_PERSONA.search(m.group("nombre")) or _empresa_detras(m.string, m):
            return m.group(0)
        # "redactat pel Sr. X" -> "redactat pel tècnic"; "elaborat pel responsable d'Operacions, Sr. X" -> "... d'Operacions"
        if re.search(r"\b(?:pel|pels|pe|per|per la|per part de la|per part del)$", m.string[:m.start()] + m.group("antes").rstrip()):
            return m.group("antes").rstrip() + (" tècnica" if re.match(r"\s*,?\s*[Ss]ra", m.group(0)) else " tècnic")
        return m.group("antes")
    limpio = _SENYOR.sub(senyor, limpio)
    limpio = _FACTURA.sub(lambda m: m.group(0) if _NO_PERSONA.search(m.group("nombre")) or _empresa_detras(limpio, m)
                          else m.group("antes") + " de un autónomo", limpio)
    limpio = _SOLICITANTE.sub(lambda m: m.group(0) if _NO_PERSONA.search(m.group("nombre")) else m.group("antes"), limpio)
    def de_don(m):
        delante = m.string[max(0, m.start() - 30):m.start()].lower()
        if (_NO_PERSONA.search(m.group("nombre")) or _empresa_detras(m.string, m)
                or re.search(r"(?:calle|c/|plaza|pza\.|avenida|avda\.|paseo|r[uú]a|carrer|avinguda|pla[çc]a|travesía|"
                             r"camino|cami|barrio|barri|memoria|colegio|ceip|instituto|fundación|hospital|grupo|"
                             r"monumento|estatua|busto|panteón)\s*$", delante)):
            return m.group(0)
        if m.group("antes").endswith(("a", "con")) and not m.group("antes").endswith("de"):
            return m.group("antes") + " un autónomo"  # "adjudicar mediante contrato menor a D. X"
        if re.search(r"(?:proyecto|memoria valorada|direcci[oó]n|estudio|informe)(?: de ejecuci[oó]n| t[eé]cnico)?\s*$",
                     delante):
            return m.group("antes") + " un técnico"
        return m.group("antes") + " un particular"
    limpio = _DE_DON.sub(de_don, limpio)

    def don_suelto(m):
        # último repaso: "D./Don/Doña <nombre>" en cualquier sitio, salvo si nombra un lugar ("CEIP Doña Rosa X",
        # "Hospital D. José X", "calle D. Alejo X", "parque público D. Pedro X") o una empresa
        if _APARTADO.match(m.group("nombre")):
            return m.group(0)  # "c. ... d. Plazo de ejecución": es un apartado del anuncio, no un tratamiento
        delante = m.string[max(0, m.start() - 120):m.start()].lower()
        cerca = delante[-45:]
        detras = m.string[m.end():m.end() + 30].lower()
        if (_NO_PERSONA.search(m.group("nombre")) or _empresa_detras(m.string, m)
                or _SITIO_DON.search(cerca) or re.search(r"\bcalles\b|\bc/", delante[-90:])):
            return m.group(0)
        # sin los nombres de empresa ("Runitek Ingenieros S.L (lotes 2 a 10) y D. X": X es otro adjudicatario)
        sin_empresas = re.sub(r"[\wáéíóúñ]+\s*,?\s*s\.?\s?[la]\b\.?[^,;]{0,25}", "", cerca)
        if (re.search(r"arquitect|ingenier|t[eé]cnic|aparejador|colegiad|redactad|firmad|elaborad|suscrit|autor|"
                      r"direcci[oó]n facultativa", sin_empresas)
                or re.match(r"\W*(?:colegiad|arquitect|ingenier|t[eé]cnic)", detras)):
            # el técnico que firma: "redactado por un técnico", "el arquitecto" sin el nombre
            return m.group("pre") + (" un técnico" if re.search(r"\bpor\s*$", cerca) else "\x01")
        if re.search(r"(?:\by|adjudic\w*(?: a)?|contrat\w*(?: con)?|a favor de)\s*$", cerca):
            return m.group("pre") + " un autónomo"
        if re.search(r"(?:\bpor|vivienda|solicitud de|a instancia de|interesad[oa]|titular)\s*$", cerca):
            return m.group("pre") + " un particular"
        return m.group(0)  # sin pistas de que sea una persona ("en Don Juan de Aragón, 21", "campo Doña Julita")
    limpio = _DON_SUELTO.sub(don_suelto, limpio)
    # restos donde se quitó un nombre (marca \x01): "Los Arquitectos y", "por un técnico y, Arquitectos", "Arquitecto:, y"
    limpio = re.sub(r"\s+y\s*\x01", "\x01", limpio)
    limpio = re.sub(r"\s*:\s*\x01", "", limpio)
    limpio = re.sub(r"(un técnico)\s+y(?=\s*[,.;)–]|$)", r"\1", limpio.replace("\x01", ""))
    limpio = re.sub(r",\s*(?=[,.])", "", limpio)
    return re.sub(r"\s+([,.;)])", r"\1", re.sub(r"\s{2,}", " ", limpio)).strip()


# Palabras de un nombre en cualquier caja ("d. alvaro salas cardero"), sin las que siguen a un nombre en una frase
_PALABRA_NOMBRE = (r"(?!(?:en|y|e|el|la|los|las|con|para|por|que|del|al|a|de|o|u|colegiad[oa]|arquitect[oa]s?|ingenier[oa]s?|"
                   r"t[eé]cnic[oa]s?|n[úu]m|lote|lotes)\b)[A-Za-zÁÉÍÓÚÑáéíóúñüÜ][a-záéíóúñü]+")
_DON_SUELTO = re.compile(r"(?P<pre>\s*[,:(–-]?\s*)(?<![\w.-])(?:[Dd]\.ª?|[Dd]ña\.?|[Dd]ª\.?|[Dd]on|[Dd]oña|DON|DOÑA)\s+"
                         rf"(?P<nombre>{_PALABRA_NOMBRE}(?:\s+(?:de\s+(?:la\s+|los\s+)?|del\s+)?{_PALABRA_NOMBRE}){{1,4}})")
_APARTADO = re.compile(
    r"(?i)(?:plazo|lugar|duraci|divisi|admisi|c[oó]digo|cpv|pr[oó]rroga|fecha|importe|presupuesto|valor|tramitaci|"
    r"procedimiento|criterio|garant|descripci|objeto|tipo|forma|modalidad|revisi|clasificaci|solvencia|requisito|"
    r"documentaci|apertura|perfil|contrato|entidad|domicilio|localidad|tel[eé]fono|obtenci|variantes|mesa|"
    r"n[uú]mero|dependencia|direcci[oó]n|ubicaci|situaci)")
_SITIO_DON = re.compile(
    r"(?:calle|c/|plaza|pza\.?|pl\.|avenida|avda?\.|paseo|r[uú]a|carrer|travesía|camino|parque(?: público)?|jardín|"
    r"hospital|ceip|c\.e\.i\.p\.|colegio|instituto|ies|escuela|maestro|maestra|casa|museo|archivo|palacio|molina|"
    r"aldea|llanos|reverendo|padre|ermita|iglesia|fundación|centro|residencia|pabellón|polideportivo|estadio|"
    r"monumento|estatua|busto|panteón|memoria|cementerio|barrio|urbanización|finca|cortijo|torre|puente|teatro|"
    r"biblioteca|auditorio|grupo escolar|infante|infanta|rey|reina|santo|beato)(?:\s+[\w.]+)?\s*$|de\s*$")


_NOMBRE_PROPIO = (r"(?P<nombre>[A-ZÁÉÍÓÚÑÀÈÒÏÜÇ][a-záéíóúñàèòïüç·]+(?:[\s-]+(?:de\s+|del\s+|d'|i\s+)?"
                  r"(?!Sra?\b|Don\b|Doña\b|D\.)[A-ZÁÉÍÓÚÑÀÈÒÏÜÇ][a-záéíóúñàèòïüç·]+){1,4})")
# "redactat per l'enginyer industrial Sr. Bartolomé X Y" -> "redactat per l'enginyer industrial" (no "Ntra. Sra. del Pilar")
_SENYOR = re.compile(r"(?P<antes>\s*,?\s*)(?<!Ntra\. )(?<!Ntra\.)(?<!Nuestra )(?<!N\. )(?<!Ntra )(?<!Na )(?<!Nª )"
                     r"(?<!Nostra )(?:[Ss]r|[Ss]ra|Srª)\.\s*" + _NOMBRE_PROPIO
                     + r"(?:\s+(?:i|y)\s+(?:la\s+|el\s+)?(?:[Ss]r|[Ss]ra)\.\s*[A-ZÁÉÍÓÚÑÀÈÒÏÜÇ][\wáéíóúñàèòïüç·]+"
                       r"(?:\s+(?:i\s+)?[A-ZÁÉÍÓÚÑÀÈÒÏÜÇ][\wáéíóúñàèòïüç·]+){1,3})?")
# "Factura Manuel X Y mano de obra" -> "Factura de un autónomo mano de obra"; "factura 60 Agu.10 Pedro X Y"
_FACTURA = re.compile(r"(?P<antes>\b[Ff]actura(?:\s+(?:n\.?\s?[º°o]\.?\s*)?[\w/.-]*\d[\w/.-]*){0,2}(?:\s+de)?)\s+"
                      + _NOMBRE_PROPIO.replace("{1,4}", "{2,4}"))
# "jira-4969 - solicitante luis gomez" -> "jira-4969 - solicitante"
_SOLICITANTE = re.compile(r"(?P<antes>\b[Ss]olicitant[ea]:?)\s+(?P<nombre>(?!(?:de|del|el|la|los|las|un|una|y|e)\b)"
                          r"[a-záéíóúñA-ZÁÉÍÓÚÑ]+(?:\s+(?!(?:de|del|el|la|y|e|en|para|por)\b)[a-záéíóúñA-ZÁÉÍÓÚÑ]+){1,3})"
                          r"(?=\s*[-–,.;(]|\s*$)")
# "obras artísticas de Don José X Y y Doña María Z W" -> "... de un particular" (no "Plaza de Don Juan Calvo")
_DE_DON = re.compile(r"(?P<antes>(?<!calle )(?<!plaza )(?<!Plaza )(?<!Calle )(?<!avenida )(?<!Avenida )(?<!paseo )"
                     r"(?<!Paseo )(?<!Pza\. )(?<!Avda\. )(?<!C/ )\b(?:de|a|con))\s+(?:Don|Doña|D\.|Dña\.|D\.ª)\s+"
                     r"(?!Benito\b|[ÁA]lvaro\b|Menc[ií]a\b|Rodrigo\b|Fadrique\b)"  # pueblos: Don Benito, Doña Mencía...
                     # sin "de"/"del" sueltos en el nombre: "D. X Y de Gemeplus consultoría" no se come la empresa
                     + _NOMBRE_PROPIO.replace("{1,4}", "{2,4}").replace(r"(?:de\s+|del\s+|d'|i\s+)?", r"(?:de la\s+)?")
                     + r"(?:\s+y\s+(?:Don|Doña|D\.|Dña\.|D\.ª)\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñ]+){1,4})?")


def quitar_direccion(texto: str) -> str:
    """'nave en la calle Mayor, n.º 3, de Soria' -> 'nave, de Soria' (para proyectos sin empresa conocida)."""
    limpio = re.sub(r"(\w)\(", r"\1 (", _DIRECCION.sub("", texto or ""))
    return re.sub(r"\s{2,}", " ", re.sub(r"\s+([,.;)])", r"\1", limpio)).strip(" ,;")


def esc(s) -> str:
    return html.escape(str(s or ""), quote=False)


def euros(x) -> str:
    if x is None:
        return "importe no indicado"
    return f"{x:,.0f} €".replace(",", ".")


# --- provincias y comunidades -------------------------------------------------
PROVINCIAS_LISTA = sorted(set(PROVINCIAS.values()))
COMUNIDADES_LISTA = sorted(set(COMUNIDADES.values()))

_ALIAS = {
    "alacant": "Alicante", "castello": "Castellón", "la coruna": "A Coruña", "coruna": "A Coruña",
    "gerona": "Girona", "lerida": "Lleida", "orense": "Ourense", "vizcaya": "Bizkaia", "biscay": "Bizkaia",
    "guipuzcoa": "Gipuzkoa", "araba": "Álava", "baleares": "Illes Balears", "islas baleares": "Illes Balears",
    "balears": "Illes Balears", "mallorca": "Illes Balears",
    "ibiza": "Illes Balears", "eivissa": "Illes Balears", "menorca": "Illes Balears",
    "tenerife": "Santa Cruz de Tenerife", "gran canaria": "Las Palmas", "navarra": "Navarra", "rioja": "La Rioja",
    "bcn": "Barcelona",
    # costas y comarcas muy conocidas que caen en una sola provincia
    "costa blanca": "Alicante", "costa del sol": "Málaga", "costa brava": "Girona", "costa dorada": "Tarragona",
    "costa daurada": "Tarragona", "costa tropical": "Granada", "costa calida": "Murcia",
    "costa de almeria": "Almería", "costa del azahar": "Castellón", "rias baixas": "Pontevedra",
    "lanzarote": "Las Palmas", "fuerteventura": "Las Palmas", "la palma": "Santa Cruz de Tenerife",
    "la gomera": "Santa Cruz de Tenerife", "el hierro": "Santa Cruz de Tenerife", "formentera": "Illes Balears",
}
_ALIAS_CCAA = {"catalunya": "Cataluña", "euskadi": "País Vasco", "pais vasco": "País Vasco",
               "pais valenciano": "Comunidad Valenciana", "comunitat valenciana": "Comunidad Valenciana",
               "comunidad valenciana": "Comunidad Valenciana", "valenciana": "Comunidad Valenciana",
               "castilla la mancha": "Castilla-La Mancha", "castilla mancha": "Castilla-La Mancha",
               "clm": "Castilla-La Mancha", "castilla y leon": "Castilla y León", "castilla leon": "Castilla y León",
               "cyl": "Castilla y León",
               "islas canarias": "Canarias", "canarias": "Canarias", "principado de asturias": "Asturias",
               "region de murcia": "Murcia", "comunidad de madrid": "Madrid", "galiza": "Galicia",
               "comunidad foral de navarra": "Navarra", "aragon": "Aragón"}

# "Madrid capital", "Asturias capital"...: la ciudad que es capital de la provincia
_CAPITAL = {"Illes Balears": "Palma", "Las Palmas": "Las Palmas de Gran Canaria", "Bizkaia": "Bilbao",
            "Gipuzkoa": "Donostia/San Sebastián", "Álava": "Vitoria-Gasteiz", "Asturias": "Oviedo",
            "Cantabria": "Santander", "Navarra": "Pamplona/Iruña", "La Rioja": "Logroño",
            "Castellón": "Castelló de la Plana", "Alicante": "Alacant/Alicante", "Valencia": "València"}


@lru_cache(maxsize=1)
def zonas_conocidas() -> dict[str, tuple[str, str]]:
    """texto normalizado -> ('provincia'|'comunidad', nombre oficial). Las provincias ganan."""
    z = {}
    for c in COMUNIDADES_LISTA:
        z[norm(c).replace("-", " ")] = ("comunidad", c)
    for k, v in _ALIAS_CCAA.items():
        z[k] = ("comunidad", v)
    for p in PROVINCIAS_LISTA:
        z[norm(p)] = ("provincia", p)
    for k, v in _ALIAS.items():
        z[k] = ("provincia", v)
    return z


def reconocer_zona(texto: str) -> tuple[str, str] | None:
    """'Málaga' -> ('provincia', 'Málaga'); 'Comunidad de Madrid' -> ('comunidad', 'Madrid')..."""
    t = re.sub(r"\s+", " ", norm(texto).replace("-", " ")).strip()
    zonas = zonas_conocidas()
    if t in zonas:
        return zonas[t]
    sin = re.sub(r"^(?:la |el |las |los )?(?:provincia de |comunidad autonoma de |comunidad de |region de )", "", t)
    return zonas.get(sin)


# --- municipios -----------------------------------------------------------------
# Nombres cortos con los que la gente llama a ciudades cuyo nombre oficial es más largo
# (o que comparten nombre con un pueblo pequeño de otra provincia: 'Talavera' de Lleida)
_MUNICIPIO_POPULAR = {
    "talavera": "talavera de la reina", "santiago": "santiago de compostela", "jerez": "jerez de la frontera",
    "la linea": "la linea de la concepcion", "las rozas": "las rozas de madrid",
    "el puerto": "el puerto de santa maria", "hospitalet": "l'hospitalet de llobregat",
    "sant cugat": "sant cugat del valles", "alcala": None,  # hay varias Alcalá: no se adivina
    "donosti": "donostia", "san sebastian": "donostia", "gasteiz": "vitoria",
    "palma de mallorca": "palma", "las palmas de gran canaria": None,
}


@lru_cache(maxsize=1)
def _municipios() -> dict[str, tuple[str, str]]:
    from .lugares import _municipios as lista  # importación tardía: lugares usa este módulo
    m = dict(lista())
    for corto, largo in _MUNICIPIO_POPULAR.items():
        if largo is None:
            m.pop(corto, None)
        elif largo in lista():
            m[corto] = lista()[largo]
    return m


def _variantes_municipio(oficial: str) -> list[str]:
    """'Elx/Elche' -> ['elx', 'elche']; 'Puerto de Santa María, El' -> ['el puerto de santa maria', ...]"""
    salida = []
    for parte in oficial.split("/"):
        parte = parte.strip()
        if ", " in parte:
            base, art = parte.rsplit(", ", 1)
            salida.append(norm(f"{art}{base}" if art.endswith("'") else f"{art} {base}"))
            salida.append(norm(base))
        else:
            salida.append(norm(parte))
    return [" ".join(re.findall(r"[a-z0-9]+", v)) for v in dict.fromkeys(salida)]


def _nombre_bonito(oficial: str) -> str:
    """'Elx/Elche' -> 'Elche'; 'Rozas de Madrid, Las' -> 'Las Rozas de Madrid'."""
    partes = oficial.split("/")
    n = partes[-1] if len(partes) > 1 else partes[0]
    if ", " in n:
        base, art = n.rsplit(", ", 1)
        n = f"{art}{base}" if art.endswith("'") else f"{art} {base}"
    return n.strip()


def _municipio(nombre_norm: str) -> dict | None:
    m = _municipios().get(nombre_norm)
    if not m:
        return None
    oficial, provincia = m
    return {"nombre": _nombre_bonito(oficial), "provincia": provincia, "variantes": _variantes_municipio(oficial)}


# --- organismos escritos todo en minúsculas o todo en mayúsculas -------------------------------------------------
_MENUDAS = {"de", "del", "la", "las", "los", "el", "y", "e", "en", "para", "a", "al", "por", "con", "i", "des", "dels",
            "per", "les", "els", "da", "do", "das", "dos", "o", "sobre"}


def nombre_organismo(nombre: str | None) -> str | None:
    """'Departamento de economía, competitividad y empleo' -> 'Departamento de Economía, Competitividad y Empleo';
    'JUNTA DE GOBIERNO DEL AYUNTAMIENTO DE SANTANYÍ' -> 'Junta de Gobierno del Ayuntamiento de Santanyí'.
    Los que ya mezclan mayúsculas y minúsculas no se tocan."""
    if not nombre or len(nombre.split()) < 3:
        return nombre
    todo_minusculas = not re.search(r"[A-ZÁÉÍÓÚÑÀÈÒÇÜ]", nombre[1:])
    if not (todo_minusculas or nombre == nombre.upper()):
        return nombre
    salida = []
    for i, palabra in enumerate(re.split(r"(\s+)", nombre.lower())):
        anterior = "".join(salida).rstrip()
        if palabra.strip() and (i == 0 or palabra not in _MENUDAS or anterior.endswith(".")):
            # "d'economia", "l'habitatge": la mayúscula tras el apóstrofo
            m = re.match(r"^([dl]')(.+)$", palabra)
            palabra = m.group(1) + m.group(2)[:1].upper() + m.group(2)[1:] if m else palabra[:1].upper() + palabra[1:]
            palabra = re.sub(r"-(\w)", lambda x: "-" + x.group(1).upper(), palabra)  # "Iruraiz-Gauna", "Oyón-Oion"
        salida.append(palabra)
    return re.sub(r"\s{2,}", " ", "".join(salida))


# --- islas: "hoteles en Lanzarote" son los municipios de la isla, no toda la provincia de Las Palmas ---------------
_ISLAS = {
    "lanzarote": ("Las Palmas", ["Arrecife", "Haría", "San Bartolomé", "Teguise", "Tías", "Tinajo", "Yaiza"]),
    "fuerteventura": ("Las Palmas", ["Antigua", "Betancuria", "La Oliva", "Pájara", "Puerto del Rosario", "Tuineje"]),
    "la palma": ("Santa Cruz de Tenerife", [
        "Barlovento", "Breña Alta", "Breña Baja", "Fuencaliente de la Palma", "Garafía", "Los Llanos de Aridane",
        "El Paso", "Puntagorda", "Puntallana", "San Andrés y Sauces", "Santa Cruz de la Palma", "Tazacorte",
        "Tijarafe", "Villa de Mazo"]),
    "la gomera": ("Santa Cruz de Tenerife", ["Agulo", "Alajeró", "Hermigua", "San Sebastián de la Gomera",
                                             "Valle Gran Rey", "Vallehermoso"]),
    "el hierro": ("Santa Cruz de Tenerife", ["Frontera", "Valverde", "El Pinar de El Hierro"]),
    "menorca": ("Illes Balears", ["Alaior", "Ciutadella de Menorca", "Es Castell", "Es Mercadal", "Es Migjorn Gran",
                                  "Ferreries", "Maó", "Sant Lluís"]),
    "ibiza": ("Illes Balears", ["Eivissa", "Sant Antoni de Portmany", "Sant Joan de Labritja", "Sant Josep de sa Talaia",
                                "Santa Eulària des Riu"]),
    "formentera": ("Illes Balears", ["Formentera"]),
}
# las islas grandes: la provincia menos las demás islas
_ISLAS_RESTO = {"gran canaria": ("Las Palmas", ("lanzarote", "fuerteventura")),
                "tenerife": ("Santa Cruz de Tenerife", ("la palma", "la gomera", "el hierro")),
                "mallorca": ("Illes Balears", ("menorca", "ibiza", "formentera"))}
_NOMBRE_ISLA = {"lanzarote": "Lanzarote", "fuerteventura": "Fuerteventura", "la palma": "La Palma",
                "la gomera": "La Gomera", "el hierro": "El Hierro", "menorca": "Menorca", "ibiza": "Ibiza",
                "eivissa": "Ibiza", "formentera": "Formentera", "gran canaria": "Gran Canaria", "tenerife": "Tenerife",
                "mallorca": "Mallorca"}


@lru_cache(maxsize=None)
def municipios_isla(clave: str) -> tuple[str, str, tuple[str, ...]]:
    """(nombre de la isla, provincia, municipios con el nombre de la base) de 'lanzarote', 'eivissa', 'mallorca'..."""
    from .lugares import _todos_los_municipios, municipio_ine
    clave = "ibiza" if clave == "eivissa" else clave
    if clave in _ISLAS_RESTO:
        provincia, otras = _ISLAS_RESTO[clave]
        fuera = {norm(m) for o in otras for m in municipios_isla(o)[2]}
        nombres = sorted({m for lista in _todos_los_municipios().values() for m, p in lista
                          if p == provincia and norm(m) not in fuera})
    else:
        provincia, lista = _ISLAS[clave]
        nombres = [(municipio_ine(m, provincia) or (m,))[0] for m in lista]
    return _NOMBRE_ISLA[clave], provincia, tuple(nombres)


def _islas_en(t: str, f: dict) -> str:
    """Añade a f["municipios"] los de las islas nombradas y las quita del texto."""
    for clave in sorted(_NOMBRE_ISLA, key=len, reverse=True):
        # "Santa Cruz de Tenerife", "Santa Cruz de La Palma", "Las Palmas de Gran Canaria" no son la isla
        patron = rf"(?<!santa cruz de )(?<!las palmas de )\b{clave}\b"
        if not re.search(patron, t):
            continue
        isla, provincia, nombres = municipios_isla(clave)
        f["municipios"] += [{"nombre": n, "provincia": provincia, "variantes": _variantes_municipio(n), "isla": isla}
                            for n in nombres]
        t = re.sub(patron, lambda x: " " * len(x.group(0)), t)
    return t


# --- búsqueda en lenguaje sencillo ---------------------------------------------
_VACIAS = set("""
a al algo alguna algun algunas algunos ante busca buscame buscar busco con cual cuales de del desde
dime donde e el ella en entre es esta estan este esto hay hasta la las lo los me mi mas menos para
por que quiero se sobre su sus te un una unas unos y o obras obra licitacion licitaciones
ano anos mes meses semana semanas dia dias trimestre hoy ayer manana ultimo ultimos ultima ultimas
reciente recientes nuevo nuevos nueva nuevas abierta abiertas plazo comunidad provincia zona municipio
ayuntamiento adjudicada adjudicadas adjudicado adjudicados enseñame ensename ver
dame muestrame necesito ponme sacame listame lista listado cuantas cuantos cuanto mira mirame encuentra
encuentrame tengo tienes puedes podrias favor gracias hola importe presupuesto precio euros eur mil millones
millon pasado pasada tipo tipos contrato contratos publica publicas publico publicos sin mucho
cerca alrededor alrededores junto hace arriba abajo adelante pronto ya todo toda todos todas cosa cosas
info sitio sitios area alli aqui actual actuales hayan haya sea sean son estas estos esas esos
adjudicacion adjudicaciones adjudicar
quien quienes promueve promueven promotor promotora promotores promotoras empresa empresas
""".split())


def _raiz(p: str) -> str:
    if len(p) > 5 and p.endswith("es"):
        return p[:-2]
    if len(p) > 3 and p.endswith("s"):
        return p[:-1]
    return p


_NUM = r"(\d+(?:[.,]\d+)*)\s*(millones|millon|mill|m|mil|k|euros|eur|€)?(?![a-z0-9])"
_EUR = r"(?:\s*(?:euros?|eur|€))?"
_MAX = r"(?:no mas de|menos de|menor(?:es)? (?:de|que|a)|inferior(?:es)? a|por debajo de|maximo(?: de)?|hasta|como mucho|<=?)"
_MIN = r"(?:mas de|mayor(?:es)? (?:de|que|a)|superior(?:es)? a|por encima de|minimo(?: de)?|a partir de|desde|>=?)"

_MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre"]
_MES = "(" + "|".join(_MESES) + ")"
_ANIO = r"((?:19|20)\d\d)(?!\s*(?:€|eur|euros|mil|k|m|millon|millones)\b)(?![\d.,])"

_NUM_PALABRA = {"un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
                "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "quince": 15, "veinte": 20,
                "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80,
                "noventa": 90, "cien": 100, "ciento": 100, "doscientos": 200, "doscientas": 200,
                "trescientos": 300, "trescientas": 300, "cuatrocientos": 400, "cuatrocientas": 400,
                "quinientos": 500, "quinientas": 500, "seiscientos": 600, "seiscientas": 600,
                "setecientos": 700, "setecientas": 700, "ochocientos": 800, "ochocientas": 800,
                "novecientos": 900, "novecientas": 900}
_PAL_NUM = "(" + "|".join(sorted(_NUM_PALABRA, key=len, reverse=True)) + ")"
_UNIDADES = r"(?:mil|millon|millones|dias?|semanas?|mes|meses|anos?|trimestres?)"


def _numero_es(s: str) -> float:
    """Número escrito a la española o a la inglesa: '200.000,50' '200000' '1,5' '1.5' '200,000' '1.234.567'."""
    if "," in s and "." in s:  # el último separador es el decimal
        if s.rfind(",") > s.rfind("."):
            return float(s.replace(".", "").replace(",", "."))
        return float(s.replace(",", ""))
    sep = "," if "," in s else "." if "." in s else ""
    if not sep:
        return float(s)
    partes = s.split(sep)
    # '200.000' / '1.234.567' / '200,000': grupos de 3 cifras = separador de miles
    if len(partes) > 2 or (len(partes[-1]) == 3 and len(partes[0]) <= 3):
        return float(s.replace(sep, ""))
    return float(s.replace(sep, "."))  # '1,5' / '1.5' / '200000,5'


def _a_numero(s: str, u: str | None) -> float:
    u = (u or "").strip()
    if u in ("euros", "eur", "€"):
        u = ""
    n = _numero_es(s)
    if u.startswith("mill") or u == "m":
        n *= 1_000_000
    elif u in ("mil", "k"):
        n *= 1_000
    return n


def _numeros_en_cifras(t: str) -> str:
    """'medio millón' -> '0,5 millones'; 'tres meses' -> '3 meses'; '500 000' -> '500000'."""
    t = re.sub(r"\bmedio millon\b", "0,5 millones", t)
    t = re.sub(r"\b(?:un )?millon y medio\b", "1,5 millones", t)
    t = re.sub(rf"\b{_PAL_NUM} millones y medio\b", lambda m: f"{_NUM_PALABRA[m.group(1)]},5 millones", t)
    t = re.sub(r"\b(\d+) millones y medio\b", r"\1,5 millones", t)
    t = re.sub(rf"\b{_PAL_NUM}\s+(?={_UNIDADES}\b)", lambda m: f"{_NUM_PALABRA[m.group(1)]} ", t)
    # miles separados por espacios: '1 500 000' (pero no '2025 100' ni 'últimos 3 000 días')
    t = re.sub(r"(?<![\d.,])(\d{1,3})((?: \d{3})+)(?![\d.,])", lambda m: m.group(1) + m.group(2).replace(" ", ""), t)
    return t


# Fase de la obra (obras/fases.py). El texto ya viene normalizado (minúsculas, sin tildes)
_PALABRAS_FASE = [
    (r"\b(?:en (?:ejecucion|construccion|obras)|(?:que )?(?:se )?estan? (?:haciendo|construyendo|ejecutando)|"
     r"en fase de (?:ejecucion|construccion|obras?))\b", ["inicio", "ejecucion"]),
    (r"\b(?:a punto de (?:empezar|comenzar|arrancar|iniciarse)|(?:que )?(?:van a|vayan a) (?:empezar|comenzar|arrancar)|"
     r"(?:que )?empiezan pronto|por empezar|sin empezar|recien adjudicad[ao]s|proximas a (?:empezar|comenzar))\b",
     ["inicio"]),
    (r"\b(?:en (?:fase de )?(?:proyecto|planificacion|estudio|tramite|tramitacion)|futuras?|previstas?|planificad[ao]s?|"
     r"(?:que )?se van a (?:hacer|construir)|que vienen)\b", ["planificacion", "proyecto"]),
    (r"\ben (?:fase de )?licitacion\b", ["licitacion"]),
    # "acabados" no: "acabados de lujo" es otra cosa
    (r"\b(?:terminad[ao]s|acabadas|finalizad[ao]s|ya hechas|concluid[ao]s)\b", ["terminada"]),
]

_PALABRAS_TIPO = [
    (r"\b(?:obras? |reformas? )?privad[ao]s?\b", ["licencia", "reforma", "autorizacion", "noticia"]),
    (r"\b(?:autorizaci[oó]n(?:es)?|boe|bocyl|boletin(?:es)? oficial(?:es)?|renovables|grandes proyectos)\b",
     ["autorizacion"]),
    # Las licencias de Madrid capital y las que anuncian los boletines (actividad, suelo rústico, ambientales)
    (r"\blicencias?(?: de obras?)?\b", ["licencia", "autorizacion"]),
    (r"\b(?:declaraci[oa]n(?:es)? responsables?|reformas? pequenas?|pequenas? reformas?|obras? pequenas?|"
     r"reformas? de (?:locales?|viviendas?|pisos?))\b", ["reforma"]),
    (r"\b(?:noticias?|prensa|periodicos?)\b", ["noticia"]),
    (r"\b(?:contratos? menores?|obras? menores?|menores)\b", ["menor"]),
    (r"\b(?:licitaciones|concursos?(?: publicos?)?|publicas|obra publica|contratacion publica)\b",
     ["obra", "menor", "proyecto"]),
]


def leer_importe(texto: str) -> float | None:
    """'200.000' / '200k' / '1,5 millones' / 'medio millón' / '0' -> euros. None si no hay número."""
    t = _numeros_en_cifras(norm(texto).replace("€", " € "))
    if t.strip() in ("sin minimo", "ninguno", "nada", "no"):
        return 0.0
    m = re.search(_NUM, t)
    return _a_numero(m.group(1), m.group(2)) if m else None


def _fin_de_mes(a: int, m: int) -> date:
    return (date(a + (m == 12), m % 12 + 1, 1) - timedelta(days=1))


def _inicio_trimestre(d: date) -> date:
    return date(d.year, 3 * ((d.month - 1) // 3) + 1, 1)


def _anio_del_mes(mes: int, anio: int | None, hoy: date) -> int:
    """'marzo' sin año: el último marzo que ya ha empezado."""
    return anio or (hoy.year if mes <= hoy.month else hoy.year - 1)


_FIN_EMPRESA = re.compile(r"\s(?:en|desde|durante|este|esta|ultim[oa]s?|entre|hoy|ayer|(?:por|de) (?:mas|menos)|"
                          r"a partir|antes|hace|(?:el|la) (?:ano|mes|semana) pasad[oa]|el (?:ano|mes)|"
                          r"(?:en|de|del) 20\d\d|de (?:" + "|".join(_MESES) + r"))\s")

# Plazo de ofertas que termina pronto: "las que cierran pronto", "que acaban esta semana", "último día"
_CIERRE = re.compile(
    r"\b(?:que (?:cierr|acab|termin|venc|finaliz|caduc)\w*|(?:cierr|acab|termin|venc|finaliz)(?:a|an|e|en) "
    r"(?=pronto|ya|hoy|manana|esta semana|este mes|la semana que viene|la proxima semana|en \d+ dias)|"
    r"plazo (?:que )?(?:acab|termin|cierr|venc|finaliz)\w*|(?:fin|cierre) del? plazo|ultimo dia(?: de plazo)?|"
    r"a punto de (?:cerrar|acabar|terminar)|por cerrar)\b")
_HORIZONTE = re.compile(r"\b(pronto|ya|hoy|manana|esta semana|este mes|la semana que viene|la proxima semana|"
                        r"en (\d+) dias)\b")


def _quitar(t: str, m) -> str:
    return t[:m.start()] + " " + t[m.end():]


def _fechas_con_preposicion(t: str, f: dict, hoy: date) -> str:
    """Fechas con 'desde', 'hasta', 'hace', rangos de meses... Van antes que los importes:
    en 'desde 2025' el número es un año, no 2.025 €."""
    # rangos de meses: "de enero a marzo", "entre enero y marzo de 2025"
    m = re.search(rf"\b(?:de|entre|desde)\s+{_MES}\s+(?:a|y|hasta)\s+{_MES}(?:\s+(?:de|del)\s+{_ANIO})?", t)
    if m:
        m1, m2 = _MESES.index(m.group(1)) + 1, _MESES.index(m.group(2)) + 1
        a1 = _anio_del_mes(m1, int(m.group(3)) if m.group(3) else None, hoy)
        a2 = a1 + (m2 < m1)
        f["desde"], f["hasta"] = date(a1, m1, 1).isoformat(), _fin_de_mes(a2, m2).isoformat()
        return _quitar(t, m)

    # "desde marzo", "a partir del 15 de marzo de 2025", "desde 2025", "antes de junio", "hasta 2024"
    for prep, clave in ((r"desde|a partir de(?:l)?|despues de(?:l)?|posteriores? a(?:l)?", "desde"),
                        (r"hasta|antes de(?:l)?|anteriores? a(?:l)?", "hasta")):
        m = re.search(rf"\b(?:{prep})\s+(?:el\s+|la\s+)?(?:(\d{{1,2}}) de\s+)?{_MES}(?:\s+(?:de|del)\s+{_ANIO})?\b", t)
        if m:
            mes = _MESES.index(m.group(2)) + 1
            anio = _anio_del_mes(mes, int(m.group(3)) if m.group(3) else None, hoy)
            if clave == "desde":
                f["desde"] = date(anio, mes, int(m.group(1)) if m.group(1) else 1).isoformat()
            else:
                antes = m.group(0).startswith(("antes", "anterior"))
                if m.group(1):
                    d = date(anio, mes, int(m.group(1)))
                    f["hasta"] = (d - timedelta(days=1) if antes else d).isoformat()
                else:
                    f["hasta"] = (date(anio, mes, 1) - timedelta(days=1) if antes
                                  else _fin_de_mes(anio, mes)).isoformat()
            t = _quitar(t, m)
            continue
        m = re.search(rf"\b(?:{prep})\s+(?:el\s+(?:ano\s+)?)?{_ANIO}", t)
        if m:
            a = int(m.group(1))
            antes = m.group(0).startswith(("antes", "anterior"))
            f[clave] = (f"{a}-01-01" if clave == "desde" else f"{a - 1}-12-31" if antes else f"{a}-12-31")
            t = _quitar(t, m)

    # "hace 3 días", "desde hace dos semanas", "en los últimos 3 meses", "último mes", "última semana"
    m = re.search(r"\b(?:desde )?hace (\d+) (dias?|semanas?|mes(?:es)?|anos?)\b", t) or \
        re.search(r"\b(?:en )?(?:l[oa]s )?ultim[oa]s? (\d+) (dias?|semanas?|mes(?:es)?|anos?|trimestres?)\b", t)
    if m:
        unidad = m.group(2)
        dias = {"d": 1, "s": 7, "m": 30, "a": 365, "t": 91}[unidad[0]]
        f["desde"] = (hoy - timedelta(days=int(m.group(1)) * dias)).isoformat()
        return _quitar(t, m)
    return t


def _fechas(t: str, f: dict, hoy: date) -> str:
    """Resto de fechas: 'este año', 'el mes pasado', 'ayer', 'en 2025', 'en marzo'... (las quita del texto)."""
    lunes = hoy - timedelta(days=hoy.weekday())
    trimestre = _inicio_trimestre(hoy)
    reglas = [
        (r"\b(?:el )?ano pasado\b|\bel pasado ano\b",
         lambda: (f"{hoy.year - 1}-01-01", f"{hoy.year - 1}-12-31")),
        (r"\b(?:este ano|en lo que va de ano|lo que llevamos de ano)\b", lambda: (f"{hoy.year}-01-01", None)),
        (r"\b(?:el )?mes pasado\b|\bel pasado mes\b|\bmes anterior\b",
         lambda: ((hoy.replace(day=1) - timedelta(days=1)).replace(day=1).isoformat(),
                  (hoy.replace(day=1) - timedelta(days=1)).isoformat())),
        (r"\beste mes\b", lambda: (hoy.replace(day=1).isoformat(), None)),
        (r"\bultimo mes\b", lambda: ((hoy - timedelta(days=30)).isoformat(), None)),
        (r"\b(?:la )?semana pasada\b|\bla pasada semana\b|\bsemana anterior\b",
         lambda: ((lunes - timedelta(days=7)).isoformat(), (lunes - timedelta(days=1)).isoformat())),
        (r"\besta semana\b", lambda: (lunes.isoformat(), None)),
        (r"\b(?:ultima semana|semana)\b", lambda: ((hoy - timedelta(days=7)).isoformat(), None)),
        (r"\beste trimestre\b", lambda: (trimestre.isoformat(), None)),
        (r"\b(?:el )?trimestre (?:pasado|anterior)\b",
         lambda: (_inicio_trimestre(trimestre - timedelta(days=1)).isoformat(),
                  (trimestre - timedelta(days=1)).isoformat())),
        (r"\bultimo trimestre\b", lambda: ((hoy - timedelta(days=91)).isoformat(), None)),
        (r"\bantes de ayer\b|\banteayer\b", lambda: ((hoy - timedelta(days=2)).isoformat(),) * 2),
        (r"\bayer\b", lambda: ((hoy - timedelta(days=1)).isoformat(),) * 2),
        (r"\bhoy\b", lambda: (hoy.isoformat(), None)),
    ]
    for patron, calc in reglas:
        m = re.search(patron, t)
        if m:
            desde, hasta = calc()
            f["desde"] = desde
            if hasta:
                f["hasta"] = hasta
            return _quitar(t, m)

    # años y meses sueltos: "en 2025", "de 2024 a 2025", "en marzo", "marzo de 2025"
    anios = sorted({int(a) for a in re.findall(rf"\b{_ANIO}", t)})
    anio = anios[0] if len(anios) == 1 else None
    if anios:
        f["desde"], f["hasta"] = f"{anios[0]}-01-01", f"{anios[-1]}-12-31"
        t = re.sub(rf"\b(?:de |del |el |en )?{_ANIO}", " ", t)
    for i, mes in enumerate(_MESES, start=1):
        mm = re.search(rf"\b{mes}\b", t)
        if mm:
            a = _anio_del_mes(i, anio, hoy)
            f["desde"], f["hasta"] = date(a, i, 1).isoformat(), _fin_de_mes(a, i).isoformat()
            t = _quitar(t, mm)
            break
    return t


def _importes(t: str, f: dict) -> str:
    # rango: "entre 100 y 300 mil", "de 200.000 a 400.000 €"
    m = re.search(rf"\bentre\s+{_NUM}{_EUR}\s+y\s+{_NUM}", t) or re.search(rf"\bde\s+{_NUM}{_EUR}\s+a\s+{_NUM}", t)
    if m and not m.group(2) and not m.group(4) and all(re.fullmatch(r"(?:19|20)\d\d", m.group(i)) for i in (1, 3)):
        m = None  # "de 2024 a 2025" son años, no euros
    if m:
        u2 = m.group(4)
        f["importe_min"] = _a_numero(m.group(1), m.group(2) or u2)
        f["importe_max"] = _a_numero(m.group(3), u2)
        t = _quitar(t, m)
    # por detrás: "100 mil euros o más", "de medio millón para arriba", "300k o menos"
    m = re.search(rf"(?:\bde\s+)?{_NUM}{_EUR}\s*(?:o mas|o superior(?:es)?|para arriba|en adelante|como minimo)\b", t)
    if m:
        f["importe_min"] = _a_numero(m.group(1), m.group(2))
        t = _quitar(t, m)
    m = re.search(rf"(?:\bde\s+)?{_NUM}{_EUR}\s*(?:o menos|o inferior(?:es)?|para abajo|como maximo)\b", t)
    if m:
        f["importe_max"] = _a_numero(m.group(1), m.group(2))
        t = _quitar(t, m)
    m = re.search(rf"(?<![a-z]){_MAX}\s+(?:de\s+)?{_NUM}", t)
    if m:
        f["importe_max"] = _a_numero(m.group(1), m.group(2))
        t = _quitar(t, m)
    m = re.search(rf"(?<![a-z]){_MIN}\s+(?:de\s+)?{_NUM}", t)
    if m:
        f["importe_min"] = _a_numero(m.group(1), m.group(2))
        t = _quitar(t, m)
    return t


_POT = r"(\d+(?:[.,]\d+)?)\s*(mw|mwp|mwn|megavatios?|kw|kwp|kilovatios?)\b"


def _potencia(t: str, f: dict) -> str:
    """'de más de 50 MW', 'menos de 5 megavatios', 'entre 10 y 50 MW' -> potencia_min/max en MW (no son euros)."""
    def mw(num: str, unidad: str) -> float:
        v = float(num.replace(",", "."))
        return v / 1000 if unidad.startswith("k") else v
    m = re.search(rf"\bentre\s+(\d+(?:[.,]\d+)?)\s*(?:mw|megavatios?)?\s+y\s+{_POT}", t)
    if m:
        f["potencia_min"], f["potencia_max"] = mw(m.group(1), m.group(3)), mw(m.group(2), m.group(3))
        return _quitar(t, m)
    formas = [
        (rf"(?<![a-z]){_MAX}\s+(?:de\s+)?{_POT}", "potencia_max"),
        (rf"(?<![a-z]){_MIN}\s+(?:de\s+)?{_POT}", "potencia_min"),
        (rf"(?:\bde\s+)?{_POT}\s*(?:o menos|o inferior(?:es)?|para abajo|como maximo)\b", "potencia_max"),
        (rf"(?:\bde\s+)?{_POT}\s*(?:o mas|o superior(?:es)?|para arriba|en adelante|como minimo)\b", "potencia_min"),
        (rf"(?:\bde\s+)?{_POT}", "potencia_min"),  # "plantas de 50 MW": de 50 MW en adelante
    ]
    for patron, clave in formas:
        m = re.search(patron, t)
        if m:
            f[clave] = mw(m.group(1), m.group(2))
            return _quitar(t, m)
    return t


def _plazo(t: str, f: dict, hoy: date) -> str:
    """'las que cierran pronto', 'que acaban esta semana': en plazo, ordenadas por fecha límite."""
    m = _CIERRE.search(t)
    if not m:
        return t
    f["abiertas"] = True
    f["orden"] = "plazo"
    resto = t[m.end():m.end() + 30]
    h = _HORIZONTE.match(resto.strip()) if resto.strip() else None
    t = _quitar(t, m)
    if h:
        clave = h.group(1)
        lunes = hoy - timedelta(days=hoy.weekday())
        limite = {"hoy": hoy, "ya": hoy, "manana": hoy + timedelta(days=1),
                  "esta semana": lunes + timedelta(days=6),
                  "la semana que viene": lunes + timedelta(days=13), "la proxima semana": lunes + timedelta(days=13),
                  "este mes": _fin_de_mes(hoy.year, hoy.month)}.get(clave)
        if clave.startswith("en "):
            limite = hoy + timedelta(days=int(h.group(2)))
        if limite:
            f["plazo_hasta"] = limite.isoformat()
        t = t.replace(" " + clave + " ", " ", 1) if (" " + clave + " ") in t else t
    return t


def _zona_parecida(palabras: str) -> tuple[str, str] | None:
    """Corrige faltas en provincias y comunidades: 'zaragosa' -> Zaragoza (solo si se parece mucho)."""
    if len(palabras) < 5:
        return None
    claves = [k for k in zonas_conocidas() if len(k) >= 4]
    cerca = difflib.get_close_matches(palabras, claves, n=1, cutoff=0.82)
    return zonas_conocidas()[cerca[0]] if cerca else None


def interpretar(consulta: str, hoy: date | None = None) -> dict:
    """'hoteles en Málaga este año' -> {'palabras': ['hotel'], 'provincias': ['Málaga'], 'desde': '2026-01-01'}"""
    hoy = hoy or date.today()
    original = " " + consulta + " "
    t = " " + _numeros_en_cifras(norm(consulta).replace("€", " € ").replace("-", " ")) + " "
    t = re.sub(r"[¿?¡!;:()\"«»]|(?<!\d),|,(?!\d)", " ", t)  # signos fuera (pero no la coma de '1,5')
    t = re.sub(r"\s+", " ", t)
    f: dict = {"palabras": [], "provincias": [], "comunidades": [], "municipios": []}

    # --- empresa: "ganadas por Ferrovial", "adjudicadas a Acciona" (se queda con el resto de la frase)
    m = re.search(r"\b(?:ganad[ao]s? por|(?:que )?(?:ha|han) ganado|adjudicad[ao]s? a|promovid[ao]s? por|"
                  # ("promotora de viviendas", "quien promueve el hotel": ahí no viene un nombre)
                  r"(?:(?:lo )?que (?:promueven?|tiene en marcha|esta haciendo)|(?<!quien )promueven?|"
                  r"del promotor|de la promotora|(?:la )?promotora)(?=\s+(?!(?:de|del|el|la|los|las|un|una|y|"
                  r"privad[ao]s?|public[ao]s?)\b))|de la empresa|la empresa|empresa)\s+(.+)$", t)
    # "proyectos promovidos por Naturgy": aquí "proyectos" no son contratos de redacción de proyectos
    por_promotor = bool(m and re.search(r"promo", m.group(0)[:m.start(1) - m.start()]))
    if m:
        # El nombre acaba donde empiezan otras condiciones: "ganadas por Ferrovial en Murcia en 2025"
        resto = " " + m.group(1) + " "
        corte = _FIN_EMPRESA.search(resto)
        nombre, cola = (resto[:corte.start()], resto[corte.start():]) if corte else (resto, "")
        if nombre.strip():
            f["empresa"] = nombre.strip()
            t = t[:m.start()] + cola + " "

    # --- plazo que termina, fechas, importes (en este orden: "desde 2025" es una fecha, no 2.025 €)
    t = _plazo(t, f, hoy)
    t = _fechas_con_preposicion(t, f, hoy)
    t = _potencia(t, f)
    t = _importes(t, f)
    if "desde" not in f and "hasta" not in f:
        t = _fechas(t, f, hoy)

    # --- fase de la obra ("en ejecución", "a punto de empezar", "en proyecto", "terminadas")
    for patron, fs in _PALABRAS_FASE:
        m = re.search(patron, t)
        if m:
            f.setdefault("fases", [])
            f["fases"] += [x for x in fs if x not in f["fases"]]
            t = _quitar(t, m)
    # "obras en marcha / en curso / en proceso": no es una palabra que buscar
    t = re.sub(r"\ben (?:marcha|curso|proceso)\b", " ", t)
    # --- estado y tipo
    if re.search(r"\badjudicad|\badjudicacion(?:es)?\b", t):
        f["adjudicadas"] = True
    if re.search(r"\b(?:abiert|en plazo|plazo abierto|para presentar|se puede presentar|se pueden presentar|"
                 r"sigue abierto|siguen abiertas|vigentes?)", t):
        f["abiertas"] = True
    m = re.search(r"\bsin adjudicar\b|\bpendientes?(?: de adjudicar| de adjudicacion)?\b|\bpor adjudicar\b|"
                  r"\bno adjudicad[ao]s?\b", t)
    if m:
        f["sin_adjudicar"] = True
        t = _quitar(t, m)
    # orden: las más grandes / las más baratas
    m = re.search(r"\b(?:l[oa]s? )?mas (?:baratas?|baratos?|pequen[oa]s?|economic[oa]s?)\b|"
                  r"\bmenor(?:es)? importes?\b|\bde menos dinero\b", t)
    if m:
        f["orden"] = "importe_asc"
        t = _quitar(t, m)
    m = re.search(r"\b(?:l[oa]s? )?mas (?:grandes?|car[ao]s?|importantes?|gordas?|dinero)\b|"
                  r"\bl[oa]s mayores\b(?! de edad)|\b(?:de )?mayor(?:es)? importes?\b|\bl[oa]s (?:grandes|gordas)\b", t)
    if m:
        f["orden"] = "importe"
        t = _quitar(t, m)
    # tipos: privadas, licencias, noticias, contratos menores, proyectos
    cats = []
    for patron, tipos in _PALABRAS_TIPO:
        m = re.search(patron, t)
        if m:
            cats += [c for c in tipos if c not in cats]
            t = _quitar(t, m)
    m = re.search(r"\b(?:proyectos?|redaccion(?: de proyectos?)?|direccion de obras?)\b", t)
    if por_promotor and m:
        t = _quitar(t, m)
    elif m and not re.search(r"\bobras? del proyecto\b", t):
        cats.append("proyecto")
        t = re.sub(r"\b(?:proyectos?|redaccion|direccion)\b", " ", t)
    if cats:
        f["categorias"] = cats

    t = _islas_en(t, f)

    # --- zonas (de más larga a más corta, para 'santa cruz de tenerife' antes que 'tenerife';
    #     después se ordenan como las escribió el usuario)
    posicion = {}
    for clave, (tipo, nombre) in sorted(zonas_conocidas().items(), key=lambda kv: -len(kv[0])):
        m = re.search(rf"\b{re.escape(clave)}\b(?: capital\b)?", t)
        if not m:
            continue
        if tipo == "provincia" and m.group(0).endswith("capital"):
            ciudad = _CAPITAL.get(nombre, nombre)
            muni = _municipio(norm(_nombre_bonito(ciudad))) or {
                "nombre": _nombre_bonito(ciudad), "provincia": nombre, "variantes": _variantes_municipio(ciudad)}
            f["municipios"].append(muni)
        elif nombre not in f["provincias"] + f["comunidades"]:
            (f["provincias"] if tipo == "provincia" else f["comunidades"]).append(nombre)
            posicion[nombre] = m.start()
        t = re.sub(rf"\b{re.escape(clave)}\b(?: capital\b)?", lambda x: " " * len(x.group(0)), t)
    f["provincias"].sort(key=lambda p: posicion.get(p, 0))
    f["comunidades"].sort(key=lambda c: posicion.get(c, 0))

    # --- municipios: "en Marbella", "cerca de Vigo", "colegio de Alcalá de Henares" (este, si va en mayúscula)
    mayusculas = {norm(w) for w in re.findall(r"[A-ZÁÉÍÓÚÑ][\wáéíóúñü'·]*", original)}
    palabras = t.split()
    i = 0
    while i < len(palabras):
        prep = palabras[i]
        prev2 = " ".join(palabras[max(0, i - 1):i + 1])
        inicio = i + 1
        valido = prep in ("en", "por") or prev2 in ("cerca de", "alrededor de", "junto a", "zona de", "entorno de",
                                                    "municipio de", "pueblo de", "ciudad de", "localidad de")
        if prep in ("de", "del") and not valido:
            # 'de'/'del' + nombre solo si el usuario lo escribió con mayúscula ('colegio de Getafe')
            valido = i + 1 < len(palabras) and palabras[i + 1] in mayusculas
        if valido:
            for n in range(min(7, len(palabras) - inicio), 0, -1):
                cand = " ".join(palabras[inicio:inicio + n])
                muni = _municipio(cand)
                if muni:
                    f["municipios"].append(muni)
                    palabras[inicio:inicio + n] = []
                    break
            else:
                # ¿una provincia o comunidad mal escrita? ('en zaragosa')
                for n in (3, 2, 1):
                    cand = " ".join(palabras[inicio:inicio + n])
                    if len(palabras) - inicio < n or cand in _VACIAS or any(
                            w in _VACIAS or w in _MESES for w in cand.split()):
                        continue
                    z = _zona_parecida(cand)
                    if z:
                        tipo, nombre = z
                        if nombre not in f["provincias"] + f["comunidades"]:
                            (f["provincias"] if tipo == "provincia" else f["comunidades"]).append(nombre)
                        f.setdefault("corregido", []).append((cand, nombre))
                        palabras[inicio:inicio + n] = []
                        break
        i += 1
    t = " " + " ".join(palabras) + " "

    for p in re.findall(r"[a-z0-9]+", t):
        if p not in _VACIAS and p not in _MESES and len(p) > 2 and not p.isdigit():
            r = _raiz(p)
            if r not in f["palabras"]:
                f["palabras"].append(r)
    return f
