"""Proyectos privados de Andalucía (Boletín Oficial de la Junta de Andalucía, datos abiertos).

La Junta publica en el BOJA (sección 5, Anuncios) las autorizaciones ambientales de naves, plantas de residuos,
desguaces, granjas, plantas solares y baterías, las autorizaciones de instalaciones eléctricas y los planes
urbanísticos que promueven particulares y empresas, casi siempre con el nombre de la empresa promotora,
el proyecto y el municipio.

Datos: API de búsqueda del BOJA del portal de datos abiertos de la Junta de Andalucía
(https://www.juntadeandalucia.es/datosabiertos, conjuntos «BOJA - Disposiciones del año ...»).

Privacidad: solo se guarda el título que se construye (proyecto, trámite) y el promotor si es una empresa u
organización; si es una persona, se pone «un particular». Los anuncios que listan personas (notificaciones,
expropiaciones) se descartan.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

from . import boe, bocyl
from .lugares import comunidad_de
from .texto import norm

API = "https://www.juntadeandalucia.es/ssdigitales/datasets/contentapi/search/boja.json"
COMUNIDAD = "Andalucía"
DIAS_ATRAS = 365  # primera carga: un año de anuncios
POR_PAGINA = 50   # la API no admite más
_CAMPOS = ("data.d_date,data.t_number,data.t_sectionN2,data.t_asumarioNoHtml,data.t_bodyNoHtml,"
           "data.t_organisation")

# Trámites andaluces de proyectos (además de los que reconoce el módulo del BOE)
_TRAMITE = re.compile(
    r"\b(autorizacion ambiental (?:unificada|integrada)|calificacion ambiental|"
    r"autorizacion administrativa (?:previa|de construccion)|utilidad publica|"
    r"plan (?:especial|parcial|de reforma interior)|proyecto de (?:urbanizacion|actuacion)|"
    r"actuacion extraordinaria|informe vinculante)\b")
# Lo que no es una obra nueva o nombra a particulares
_FUERA = re.compile(
    r"\b(prorroga|notifica\w*|estatutos|permiso de investigacion|permisos de investigacion|"
    r"concesion de explotacion|derechos mineros|cuadriculas? mineras?|desfavorable|caducidad|archivo|"
    r"rectificacion de errores|correccion de errores|aguas regeneradas|ocupacion temporal|monte publico|"
    r"urgente ocupacion|bienes y derechos|relacion de (?:bienes|propietarios|afectados)|proyecto de orden|"
    r"version preliminar|mejores tecnicas disponibles|adaptacion a las mtd|revision de la autorizacion|"
    r"revision de oficio|"
    r"modificacion no sustancial|cese de|extincion|se extingue|revoca|revocacion|transmision de (?:la )?titularidad|cambio de titularidad|"
    r"informe de seguridad|subvencion\w*|convocatoria|bases reguladoras|oposicion|ordenanza|"
    r"plan general de ordenacion|plan de ordenacion del territorio|plan de gestion|plan de restauracion|"
    r"deslinde|vias? pecuarias?|oferta publica de (?:venta|alquiler|arrendamiento)|enajenacion|subasta|"
    r"prestacion de (?:los )?servicios?|maquinas expendedoras|consulta popular|autocaravanas|"
    r"monte protector|plan territorial|concentracion parcelaria|proyecto de (?:decreto|ley)|"
    r"anteproyecto de (?:ley|decreto))\b")
# Licencias municipales de actividad u obra de un negocio concreto (BOA, BOCM...)
_LICENCIA_LOCAL = re.compile(
    r"\b(licencias? (?:ambiental|(?:de )?actividad|de apertura|urbanistica|de obras?)|actividad clasificada|"
    r"autorizacion (?:especial|excepcional) en suelo|autorizacion urbanistica|suelo (?:no urbanizable|rustico)|"
    r"uso excepcional|"
    r"calificacion (?:ambiental|urbanistica)|interes publico (?:o|y) social|declaracion de interes)\b")
_DNI = re.compile(r"\b\d{8}[A-Z]\b|\b[XYZ]\d{7}[A-Z]\b")

# Promotor en forma de ficha: "Promotor: Polisur 2000, S.A." / "Peticionario: Pedrola Solar, S.L."
_PROMOTOR_FICHA = re.compile(
    r"\b(?:Promotor(?:a)?|Peticionari[oa]|Titular(?: de la solicitud)?|Solicitante|Entidad (?:promotora|solicitante)|"
    r"Empresa)\s*:\s*"
    r"(.{2,160})")
# Promotor en el texto: "promovido por X", "otorga ... a X, para", "petición realizada por la entidad X"
_PROMOTOR_TEXTO = re.compile(
    r"(?:[Pp]romovid[oa]s? por|[Ss]olicitad[oa]s? por|presentad[oa]s? por|a instancias? de|a favor de|"
    r"cuy[oa] promotor(?:a)? es|siendo (?:el )?promotor(?:a)?|se otorga a|"
    r"petici[oó]n (?:realizada |formulada )?por|a petici[oó]n de|titularidad de|del titular|"
    # BOCM: "se hace público que por Sener Tafs, S. A. U., se ha solicitado licencia para..."
    r"hace p[uú]blico que por|"
    r"(?:otorga|concede)(?: la| una)? (?:(?:modificaci[oó]n sustancial de la |nueva )?autorizaci[oó]n "
    r"ambiental unificada(?: simplificada)?|autorizaci[oó]n administrativa[^,]{0,60}?) a)"
    r"\s+(?:la (?:entidad|mercantil|sociedad|empresa)\s+)?(.{2,160})")
# Dónde acaba el nombre de la empresa
_FIN_NOMBRE = re.compile(
    r",?\s+(?:con\b|NIF|CIF|para\b|correspondiente|mediante|en (?:el|los) t[ée]rminos?|en calidad|por la que|"
    r"relativ[oa]|que se|situad|ubicad|y domicilio|domiciliad|a ubicar|a instalar|a construir|"
    r"(?:la |las )?autorizaci[oó]n)|\s+[-–]\s|\s+[-–]$|\.?\s*[–—]\s*(?=[A-ZÁÉÍÓÚÑ])|"
    # tras las siglas de la sociedad, lo que siga ya no es el nombre ("Migasa Aceite, S.L.U. Segundo. ...")
    r"(?<=[A-Za-z]\.[A-Za-z]\.)\s+(?=[A-ZÁÉÍÓÚÑ][a-záéíóúñ])|(?<=[A-Za-z]\.[A-Za-z]\.[A-Za-z]\.)\s+(?=[A-ZÁÉÍÓÚÑ])|"
    # "Soto Perella SL. La Calzada...", "Gravera X, SL. Dicho proyecto", "Sabinar Hive, S.L Según la documentación"
    r"(?:(?<=\bSL\.)|(?<=\bSA\.)|(?<=\bSLU\.)|(?<=\bSAU\.)|(?<=\bSLP\.)|(?<=\bS\.L)|(?<=\bS\.A))\s+(?=[A-ZÁÉÍÓÚÑ][a-záéíóúñ])|"
    r",?\s+(?:seg[uú]n\b|y redactad|redactad)|"
    r",?\s+(?:acompañad|T[ée]rminos? municipal|comunic[aá]ndose)|\s+(?:Alta|Baja|Media) Tensi[oó]n\b|"
    # "Viride 2015 SL en el polígono 4, parcelas...", "Canal de Isabel II en el citado escrito", "..., dentro de la
    # alternativa técnica", "Mario ..., se encuentra contemplada", "Vacunoplus, SLU y se modifican", "..., redactado"
    r",?\s+(?:en (?:el |los |las )?(?:pol[ií]gonos?|parcelas?|parajes?|sitio)\b|en (?:el |la )?citad[oa]|en relaci[oó]n|"
    r"dentro de|se encuentra|y se modific|redactad)|"
    r"\s+(?:Ubicaci[oó]n|Domicilio|Emplazamiento|Municipio|T[ée]rmino|Actividad|Expediente|Provincia|"
    r"Finalidad|Objeto|Registro|Referencia|Situaci[oó]n|Localizaci[oó]n)\b|\s+T\.?\s?[Mm]\.?\s*:|"
    r"\s+(?:Se (?:hace|somete|publica)|Lo que se|Lo cual)\b|\s*[-–]\s*(?:EXPTES?|Exptes?|Expedientes?)\b|"
    # "Redexis GLP, SL de extensión de redes": tras las siglas, "de" + minúscula ya no es el nombre
    r"(?:(?<=\bSL)|(?<=\bSA)|(?<=\bSLU)|(?<=\bSAU)),?\s+(?=de [a-záéíóú])|,\s*de (?:conformidad|acuerdo)\b|,?\s+se est[aá] tramitando\b|,?\s+se ha(?:n)? (?:solicitado|presentado)\b|,\s*(?:el \d{1,2} de [a-z]+|junto\b|en fecha\b|una?\s|una?$)|"
    # DOGC: "Pacadar, SAU, y firmado por <persona>, ingeniero", ", y tramitado por la Dirección General...",
    # ", y enviado por el ayuntamiento", ", en idéntica fecha", ", en los municipios de..."
    r",?\s+[ye]\s+(?:tramitad|firmad|enviad|remitid|incluyen|presentad)\w*\b|"
    r",\s*en (?:los municipios|la misma fecha|id[ée]ntica fecha)\b|\s+[A-HJ-NP-SUVW]-?\d{7}[0-9A-J]\b|"
    r"[;•(«\n]|:\s|\.\s*$")
_SIGLAS_FINAL = re.compile(r"(?:\b(?:S\.?\s?[LA]\.?(?:\s?[UL]\.?)?|S\.?\s?COOP\.?|M\.P\.?(?:S\.A\.?)?|"
                           r"S\.?A\.?T\.?|C\.?B\.?|Inc\.|Ltd\.)|\b[A-Z]\.)$")
# Abreviaturas que acaban en punto sin acabar la frase ("Soterramiento de la LAMT en Avda. Juan Carlos I")
_ABREVIATURA = re.compile(r"\b(?:Avda|Avd|Av|Ctra|Crta|Pza|Pl|Urb|Pol|Ind|Sr|Sra|Excmo|Excma|Ilmo|Ilma|Dña|"
                          r"[Nn]úm|Pº|Apdo|Ref|[Aa]rt|Sta|Sto)\.$")

# Qué se va a hacer
_ACTIVIDAD = re.compile(r"\b(?:Actividad|Finalidad de la instalaci[oó]n|Objeto(?: del proyecto)?|Proyecto|"
                        r"Denominaci[oó]n(?: del proyecto)?|Instalaci[oó]n)\s*:\s*(.{5,260})")
_PROYECTO_ENTRE_COMILLAS = re.compile(
    r"(?:proyecto|instalaci[oó]n|planta|parque|denominad[oa]|conjunto|plan(?: especial| parcial)?|"
    r"documento)\b[^«».]{0,80}?«([^»]{6,200})»")
_FIN_PROYECTO = (r"(?=,?\s+(?:ubicad[oa]s? |situad[oa]s? |sit[oa]s? )?en (?:el|los) t[ée]rminos? municipal|"
                 r",?\s+(?:ubicad[oa]s?|situad[oa]s?) en |,\s*t[ée]rmino|,?\s+en [A-ZÁÉÍÓÚ]|\s+\((?:expediente|expte)|"
                 r"\s+\([A-ZÁÉÍÓÚ][a-záéíóú]+\)|"
                 r",\s+promovid|(?<!\b[A-Z])\.\s|(?<!\b[A-Z])\.$)")  # sin cortar en "S. A."
# "para «Complejo turístico rural Landscape Resort»", "para la actuación «Fábrica de piensos avícolas»"
_PARA_COMILLAS = re.compile(r"\bpara (?:el |la |la actuaci[oó]n |el proyecto )?«([^»]{6,200})»")
# "para la ejecución de X", "para una planta de fabricación de heparinas", "de las instalaciones de granja porcina"
_PARA = re.compile(
    r"\b(?:para (?:la |el |los |las )?(?:ejecuci[oó]n de |instalaci[oó]n de |implantaci[oó]n de |"
    r"construcci[oó]n de |(?:el )?proyecto de |proyecto |actuaci[oó]n )|para (?=una? |el |la )|"
    r"de las instalaciones de |de la instalaci[oó]n de )"
    r"(?:la |el |las |los |un |una )?(.{6,240}?)" + _FIN_PROYECTO)
# "relativo al Plan de Reforma Interior PRI SUNC-1 de Carataunas", "del Proyecto de Línea aérea ... en los términos"
_DEL = re.compile(
    r"\b(?:relativ[oa] a(?:l| la)?|del|al|el|la|a) ((?:[Pp]royecto|[Pp]lan (?:de [Rr]eforma|[Ee]special|[Pp]arcial)|"
    r"[Ii]nnovaci[oó]n|[Ee]studio de [Oo]rdenaci[oó]n|[Cc]omplejo)\b[^()]{4,200}?)" + _FIN_PROYECTO)
_CARACTERISTICAS = re.compile(r"Caracter[ií]sticas (?:fundamentales|principales)\s*:\s*(.{5,400})")
_EXPTE = re.compile(r"\b(?:N[úu]m\.?\s*)?(?:Expediente|Expte)\.?(?:\s*OA)?\s*:?\s*(?:n[úu]m\.?\s*|n\.?º\s*)?"
                    r"([A-Z0-9][\w./-]*\d[\w./-]*)", re.I)
_TIPO_TRAMITE = [
    (re.compile(r"\binformacion publica|participacion publica|audiencia\b"), "Información pública"),
    (re.compile(r"\binforme vinculante\b"), "Autorización ambiental (informe vinculante)"),
    (re.compile(r"\b(?:informe|declaracion) de impacto ambiental\b"), "Evaluación de impacto ambiental"),
    (re.compile(r"\bdeclara\w* (?:como )?prioritari"), "Proyecto declarado prioritario"),
    (re.compile(r"\bmodificacion sustancial\b|\bmodifica\w* (?:de )?la autorizacion ambiental\b"),
     "Modificación de autorización ambiental"),
    (re.compile(r"\bautorizacion ambiental (?:unificada|integrada)\b.{0,80}\b(?:otorga|otorgada|concede)|"
                r"\b(?:otorga|otorgada|concede)\b.{0,80}\bautorizacion ambiental"), "Autorización ambiental otorgada"),
    (re.compile(r"\butilidad publica\b"), "Declaración de utilidad pública"),
    (re.compile(r"\binforme ambiental estrategico\b"), "Evaluación ambiental de plan urbanístico"),
    (re.compile(r"\baprobacion (?:inicial|definitiva|provisional)\b"), "Aprobación de plan urbanístico"),
    (re.compile(r"\bplan (?:especial|parcial)|proyecto de actuacion|plan de reforma interior\b"), "Plan urbanístico"),
    (re.compile(r"\bautorizacion ambiental (?:unificada|integrada)\b"), "Autorización ambiental"),
    (re.compile(r"\b(?:autoriza|concede|otorga)\b"), "Autorización concedida"),
]


def _consulta(consulta: str, inicio: int, intentos: int = 4) -> dict:
    url = (f"{API}?q={urllib.parse.quote(consulta)}&_source={_CAMPOS}&sort=data.d_dateUTC:asc"
           f"&size={POR_PAGINA}&from={inicio}")
    for i in range(intentos):
        try:
            peticion = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (buscador de obras)"})
            with urllib.request.urlopen(peticion, timeout=120) as r:
                return json.load(r)
        except Exception:
            if i == intentos - 1:
                raise
            time.sleep(10 * (i + 1))
    return {}


def descargar(desde: date, hasta: date) -> list[dict]:
    """Todos los anuncios (sección 5) publicados entre dos fechas, día a día. La API solo ordena por fecha y los
    anuncios del mismo día salen en orden variable: al pasar de página alguno podría saltarse. Por eso se pide cada
    día por separado (casi siempre cabe en una página) y, si faltan anuncios, se repiten las páginas."""
    anuncios, vistos = [], set()
    dia = desde
    while dia <= hasta:
        consulta = f'data.t_sectionN1:"5. Anuncios" AND data.d_dateUTC:[{dia.isoformat()} TO {dia.isoformat()}]'
        del_dia: set = set()
        for _ronda in range(5):
            n, total = 0, 0
            while True:
                d = _consulta(consulta, n)
                total = d.get("numResultados", 0)
                for r in d.get("resultado", []):
                    del_dia.add(r["_id"])
                    if r["_id"] not in vistos:
                        vistos.add(r["_id"])
                        anuncios.append(r)
                n += POR_PAGINA
                if not d.get("resultado") or n >= total:
                    break
            if len(del_dia) >= total:
                break
        dia += timedelta(days=1)
    return anuncios


def _limpio(texto: str) -> str:
    return " ".join((texto or "").split())


def interesa(sumario: str, cuerpo: str, locales: bool = False, titulo_completo: bool = False) -> bool:
    """¿Es un proyecto concreto? Con `locales`, también las licencias municipales (ambientales, de actividad,
    usos en suelo rústico...) que en otros boletines publican los ayuntamientos. Con `titulo_completo` (boletines
    cuyo sumario ya dice todo el trámite, como el DOE) las exclusiones solo miran el título: el texto de un proyecto
    eléctrico suele citar de paso la "relación de bienes y derechos" o la "notificación" a los propietarios."""
    s = norm(sumario)
    t = norm(sumario + " " + cuerpo[:2500])
    if _FUERA.search(s) or boe._FUERA.search(s) or bocyl._FUERA_LOCAL.search(s):
        return False
    if re.search(r"\b(notifica\w*|bienes y derechos|urgente ocupacion|permiso de investigacion)\b",
                 s if titulo_completo else t):
        return False
    if locales and _LICENCIA_LOCAL.search(s):
        return True
    if titulo_completo and re.search(r"\b(?:estudio|evaluacion|declaracion|informe) de impacto ambiental\b|"
                                     r"\bdeclara\w* (?:como )?prioritari\w* (?:el|la) proyecto|"
                                     r"\bprograma de actuacion urbanizadora\b|\bagente urbanizador\b", s):
        return True
    return bool(boe.interesa(sumario + " " + cuerpo[:1500]) or
                (_TRAMITE.search(t) and boe._QUE.search(t)) or
                re.search(r"\b(?:autorizacion ambiental unificada|plan (?:especial|parcial|de reforma interior))\b", s))


def _cortar_nombre(texto: str) -> str | None:
    """'Polisur 2000, S.A. Ubicación: Término...' -> 'Polisur 2000, S.A.'"""
    nombre = texto
    for m in _FIN_NOMBRE.finditer(texto):
        if re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{3}", texto[:m.start()]):  # 'S.A.T. Eurosol': no quedarse en 'S.A.T.'
            nombre = texto[:m.start()]
            if texto[m.start():m.start() + 1] == "." and re.search(r"\b[A-Z]\.?\s?[A-Z]$", nombre):
                nombre += "."  # el punto final es parte de las siglas ("S. L.")
            break
    # Un punto seguido de mayúscula termina la frase, salvo que sea parte de unas siglas (S.L., S.A.U., M.P.)
    for p in re.finditer(r"\.\s+(?=[A-ZÁÉÍÓÚÑ])", nombre):
        if not _SIGLAS_FINAL.search(nombre[:p.start() + 1]):
            nombre = nombre[:p.start() + 1]
            break
    # Tras unas siglas con espacios ("UFD Distribución Electricidad, S. A. N.º expediente") acaba el nombre
    m = re.match(r"(.+?,?\s*(?:S\.\s?L\.(?:\s?[UP]\.)?|S\.\s?A\.(?:\s?U\.)?|S\.\s?C\.(?:\s?L\.)?|S\.\s?COOP\.))"
                 r"(?=[\s,.;]|$)", nombre)
    if m:
        nombre = m.group(1)
    nombre = nombre.strip(" ,:")
    if not _SIGLAS_FINAL.search(nombre):
        nombre = nombre.rstrip(".")
    if len(nombre) < 2 or len(nombre) > 110 or not re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{2}", nombre):
        return None
    return nombre


def _pulir(nombre: str) -> str:
    """'la Asociación X' -> 'Asociación X'; 'Agromarqueras, SL..' -> 'Agromarqueras, SL.'"""
    nombre = re.sub(r"^(?:el|la|los|las)\s+(?=[A-ZÁÉÍÓÚÑ])", "", nombre.strip())
    return re.sub(r"\.{2,}$", ".", nombre)


def _promotor(cuerpo: str) -> tuple[str | None, bool]:
    """(empresa promotora, hay un particular). Nunca devuelve el nombre de una persona."""
    persona = False
    for patron in (_PROMOTOR_FICHA, _PROMOTOR_TEXTO):
        for m in patron.finditer(cuerpo[:4000]):
            nombre = _cortar_nombre(m.group(1))
            if nombre:
                # "mercantil Toroverde Parks, SLU", "la promotora “Crisnova Vidrio, S.A.”", "Ayuntamiento de X y"
                nombre = re.sub(r"^(?:(?:la |el )?(?:mercantil|sociedad|entidad|empresa|promotora)\s+)+", "", nombre)
                nombre = re.sub(r"(?:,?\s+(?:y|e|de)(?:\s+se)?)+$", "", nombre.strip(" “”\"'")).strip(" ,“”\"'")
                # "la Axencia Galega de Infraestruturas" -> "Axencia Galega de Infraestruturas"
                nombre = re.sub(r"^(?:el|la|los|las)\s+(?=[A-ZÁÉÍÓÚÑ])", "", nombre)
                # 'Junta de Compensación “Las Tablas Oeste' -> comillas cerradas
                if nombre.count("“") > nombre.count("”"):
                    nombre += "”"
            if not nombre or re.match(r"(?:el|la|los|las|este|esta|dicha?|citad[oa])\b", nombre, re.I):
                continue
            if re.fullmatch(r"(?:Ayuntamiento|Concello|Consejer[ií]a|Conseller[ií]a|Junta|Xunta|Diputaci[oó]n|"
                            r"Administraci[oó]n|Comunidad|Entidad|Empresa|Sociedad)", nombre):
                continue  # "el Ayuntamiento" a secas no dice quién
            if re.match(r"[a-záéíóúñ]{3,}\b", nombre):  # "autoridad Portuaria" (no "i-DE Redes")
                nombre = nombre[0].upper() + nombre[1:]
            # "José García Pérez, (actuando) en representación de (la sociedad) «Edifinver, S.A.»": vale la empresa
            rep = re.search(r"en (?:nombre y )?representaci[oó]n de", nombre, re.I)
            if (bocyl._PERSONA.search(nombre) or _DNI.search(nombre) or rep
                    or re.match(r"(?:Don|Doña|D\.ª)\s", nombre)):
                # "D.ª Ana López en representación de Neumáticos Pérez, S. L.": vale la empresa, nunca la persona
                rep = re.search(r"en (?:nombre y )?representaci[oó]n de (?:la (?:entidad|mercantil|sociedad|empresa) )?"
                                r"(.+)", nombre, re.I)
                empresa = _cortar_nombre(rep.group(1).replace("“", "").replace("”", "").replace('"', "")) if rep else None
                if empresa and bocyl.es_organizacion(empresa) and not bocyl._PERSONA.search(empresa):
                    return _pulir(empresa), False
                persona = True  # puede ser el técnico que firma: se sigue buscando la empresa
                continue
            if bocyl.es_organizacion(nombre):
                return _pulir(nombre), False
            # Sin forma de empresa: solo se dice "un particular" si tiene pinta de nombre y apellidos (un nombre que
            # no se reconoce, como una junta de compensación o un organismo en otra lengua, no se da por persona)
            persona = persona or bocyl.parece_persona(nombre)
    return None, persona


def _frase(texto: str, maximo: int = 200) -> str:
    """Primera frase de un texto (sin cortar siglas como 'S.L.' ni decimales), como mucho `maximo` letras."""
    for p in re.finditer(r"[.;]\s+(?=[A-ZÁÉÍÓÚÑ•])|\.?\s+(?=\d{1,2}\.\s+[A-ZÁÉÍÓÚÑ])|\s+(?:Promotor|Titular|Municipio|Ubicaci[oó]n|Emplazamiento|"
                         r"Expediente|Peticionario|Presupuesto|Plazo|Procedimiento)\s*:|\s[a-z]\)\s", texto):
        if not _SIGLAS_FINAL.search(texto[:p.start() + 1]) and not _ABREVIATURA.search(texto[:p.start() + 1]):
            texto = texto[:p.start()]
            break
    texto = re.sub(r"^(?:Denominaci[oó]n|Nombre|Descripci[oó]n|Proyecto)\s*:\s*", "", texto.strip())
    # Una referencia catastral señala una finca concreta (a veces de un particular): no se guarda
    texto = re.sub(r",?\s*(?:con |y )?referencia catastral:?\s*[0-9A-Z]{14,20}", "", texto)
    texto = re.sub(r",?\s*parcela (?:n[úu]m\.?\s*)?\d+,?\s*del pol[ií]gono \d+", "", texto)
    texto = texto.strip(" .,;:")
    if len(texto) > maximo:
        texto = texto[:maximo].rsplit(",", 1)[0] if "," in texto[60:maximo] else texto[:maximo].rsplit(" ", 1)[0]
    return texto


# "Anuncio de la Dirección General de Recursos Hídricos de información pública del «Proyecto X», del ..."
_ANUNCIO_DE = re.compile(r"^Anuncio (?:de|del) (?:la |el )?[^«]{3,160}?\bde (?:apertura de(?: tr[aá]mite de)? )?"
                         r"informaci[oó]n p[uú]blica (?:del?|de la|relativ[oa] a(?:l| la)?|sobre(?: el| la)?|para (?:la |el )?)\s*"
                         r"(?:(?:solicitud de |expediente de )?)", re.I)


def titulo_final(o: dict | None, maximo: int = 230) -> dict | None:
    """Repaso final del título de los boletines (BOIB, BOC, BOPV): fuera los que no dicen nada ('Información
    pública: «', 'Información pública los', 'Y, por tanto, ...'), códigos de expediente '(RE029/24)', y como mucho
    `maximo` letras (cortado en una coma o palabra, con '…')."""
    if not o or not o.get("titulo"):
        return None
    t = " ".join(o["titulo"].split())
    m = _ANUNCIO_DE.match(t)
    if m:
        t = "Información pública: " + t[m.end():]
    t = re.sub(r"\s*\((?:RE|Exp\.?|Expte\.?)\s?[\w/.-]+\)", "", t)
    if t.count("«") != t.count("»"):
        t = t.replace("«", "").replace("»", "")
    t = re.sub(r": «([^«»]+)»", r": \1", t)  # 'Información pública: «Proyecto X», en...' -> sin comillas
    t = re.sub(r"\.\s*\((promovido por)", r" (\1", t)
    t = re.sub(r"\s+([,.;)])", r"\1", t).strip(" ,;")
    tipo = re.match(r"[^:]{3,60}:\s*", t)
    resto = t[tipo.end():] if tipo else t
    if (not re.search(r"[a-záéíóúñ]{3,}", resto, re.I) or re.match(r"(?:Y|E|O),\s", t)
            or (not tipo and len(t) < 30) or re.search(r"\b(?:de|del|para),\s*\d", t[:40])
            or re.fullmatch(r"(?:Proyecto|Anuncio|Expediente|Solicitud|Actividad)\W*", resto, re.I)
            or re.search(r"\b(?:los|las|el|la|de|del|en|y)$", resto)):
        return None
    if len(t) > maximo:
        corte = t[:maximo]
        t = (corte.rsplit(",", 1)[0] if "," in corte[120:] else corte.rsplit(" ", 1)[0]).rstrip(" ,;(") + "…"
    o["titulo"] = t
    return o


def _vale(descripcion: str | None) -> bool:
    return bool(descripcion and len(descripcion) >= 6 and not re.search(r"\bque se cita\b", descripcion, re.I)
                # "proyecto: Titular de la solicitud: ..." es una etiqueta de ficha, no el nombre del proyecto
                and not re.match(r"\w+\s*:", descripcion)
                and not re.match(r"(?:Ley|Real Decreto|Decreto|Orden|Reglamento|Autorizaci[oó]n|Declaraci[oó]n|"
                                 r"Aclaraci[oó]n|Cumplimiento de sus fines|"
                                 r"Solicitud|Resoluci[oó]n|Procedimiento|Expediente|Actuaci[oó]n n|Presupuesto|"
                                 r"Titular|Promotor|Peticionari[oa]|Proyecto\s*:\s*Titular|"
                                 r"[A-Za-z]\)\s)\b", descripcion)
                # fórmulas que no dicen qué se construye
                and not re.search(r"\b(?:en cuesti[oó]n|referenciad[oa]|citad[oa] proyectista|Administraciones P[uú]blicas|"
                                  r"BOLET[IÍ]N OFICIAL|a los efectos|describir y justificar|general conocimiento|"
                                  r"pudiendo ser examinad|puedan? ser examinad|resto de (?:la )?documentaci[oó]n|"
                                  r"Transici[oó]n Ecol[oó]gica|Reto Demogr[aá]fico|"
                                  r"Pol[ií]tica Energ[eé]tica)\b", descripcion, re.I)
                # "21.792.197,14 euros", "Actuación n.º 1": no dicen qué se hace
                and len(re.findall(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{3,}", re.sub(r"\beuros?\b", "", descripcion))) >= 2)


def _que(sumario: str, cuerpo: str) -> str | None:
    """Descripción corta de lo que se va a construir o instalar."""
    texto = cuerpo[:5000]
    # 1) Ficha: "Características fundamentales: Planta solar «Los Llanos I» de 5 MW..." (lo más concreto)
    m = _CARACTERISTICAS.search(texto)
    if m and _vale(_frase(m.group(1))):
        return _frase(m.group(1))
    # 2) Ficha: "Actividad: Instalación de almacenamiento...", "Finalidad de la instalación: ..."
    for m in _ACTIVIDAD.finditer(texto):
        frase = _frase(m.group(1))
        if _vale(frase):
            # "Producción de energía eléctrica mediante tecnología fotovoltaica" dice poco: mejor el nombre
            if re.match(r"(?:Producci[oó]n|Distribuci[oó]n|Transporte) de energ[ií]a", frase):
                nombre = re.search(r"(?:denominad[oa]|planta|parque|instalaci[oó]n|proyecto)[^«».]{0,60}«([^»]{3,120})»",
                                   texto, re.I)
                if nombre:
                    frase += f": «{nombre.group(1).strip()}»"
            return frase
    # 3) Nombre entre comillas: "para «Complejo turístico rural Landscape Resort»"
    for t in (texto, sumario):
        m = _PARA_COMILLAS.search(t)
        if m and _vale(m.group(1)):
            return m.group(1).strip()
    for t in (sumario, texto):
        m = _PROYECTO_ENTRE_COMILLAS.search(t)
        if m and _vale(m.group(1)):
            previo = t[max(0, m.start(1) - 90):m.start(1) - 1]
            tipo = re.search(r"((?:proyecto|instalaci[oó]n|planta|parque|conjunto|plan)\b[^«»,.]{0,70}?)\s*$",
                             previo, re.I)
            return (tipo.group(1).strip() + " «" + m.group(1).strip() + "»") if tipo else m.group(1).strip()
    # 4) En el texto: "relativo al Plan de Reforma Interior ...", "para una planta de ..."
    for patron in (_DEL, _PARA):
        for t in (sumario, texto):
            for m in patron.finditer(t):
                if _vale(m.group(1)):
                    return _frase(m.group(1).strip(" .,"))
    return None


def _tramite(sumario: str) -> str:
    s = norm(sumario)
    for patron, nombre in _TIPO_TRAMITE:
        if patron.search(s):
            return nombre
    return "Anuncio"


def _estado(sumario: str) -> str:
    s = norm(sumario)
    if re.search(r"\binformacion publica|participacion publica|tramite de audiencia|aprobacion inicial|"
                 r"informe ambiental estrategico|competencia de proyectos\b", s):
        return "INFO_PUBLICA"
    if re.search(r"\b(?:otorga\w*|concede\w*|concedid\w*|autoriza\w*|aprobacion definitiva|informe vinculante|"
                 r"declara,? en concreto)\b", s):
        return "AUTORIZADA"
    return boe._estado(sumario)


def _titulo(sumario: str, cuerpo: str) -> str:
    que = _que(sumario, cuerpo)
    if que:
        # Una referencia catastral señala una finca concreta (a veces de un particular): no se guarda
        que = re.sub(r",?\s*(?:con |y )?referencia catastral:?\s*[0-9A-Z]{14,20}", "", que)
        que = re.sub(r",?\s*parcela (?:n[úu]m\.?\s*)?\d+,?\s*del pol[ií]gono \d+", "", que).strip(" ,.")
        # Relleno de redacción: "Se trata de la instalación de...", "...está compuesta por las siguientes instalaciones"
        que = re.sub(r"^(?:Se trata de|Consiste en|Comprende|Se proyecta|"
                     r"(?:El|Este) proyecto (?:b[aá]sico )?(?:consiste en|tiene por objeto)|"
                     r"La actividad (?:que )?(?:se )?(?:va a desarrollar|desarrollar[aá]|desarrolla|desarrollada)"
                     r"(?: en (?:la|el) (?:industria|instalaci[oó]n|explotaci[oó]n))?(?: consiste en| es la propia de)?)"
                     r"\s+(?:la |el |los |las |un |una )?", "", que, flags=re.I)
        que = re.sub(r"\s+(?:est[aá] compuest[oa]|dispone de una superficie|consta de)\b.*$", "", que).strip(" ,.:")
        if not que:
            que = "proyecto"
        que = que[0].upper() + que[1:]
        if len(que) > 220:
            que = que[:217].rsplit(" ", 1)[0] + "…"
        return f"{_tramite(sumario)}: {que}"
    # Sin descripción: el sumario sin la fórmula de inicio ("Anuncio de 2 de ... de la Delegación ..., por el que")
    corto = re.sub(r"\s*\(PP\.?\s*[\d/]+\)\.?\s*$", "", sumario)
    m = re.search(r"\bpor (?:el|la) que se (?:da publicidad a |hace p[uú]blic[oa] |publica |somete a )?", corto)
    if m:
        corto = corto[m.end():]
    else:
        corto = re.sub(r"^(?:Anuncio|Resoluci[oó]n|Acuerdo|Edicto)[^,]{0,60},\s*(?:de|del)\s+[^,]{0,200},\s*",
                       "", corto)
    corto = corto.strip(" .")
    # Si ni así se sabe qué se va a hacer ("la nueva autorización otorgada en esta provincia"), no sirve
    if not re.search(r"\b(plan|proyecto|planta|instalaci|parque|linea|central|nave|complejo|urbaniz|explotaci|"
                     r"desaladora|desalacion|biogas|biometano|fabrica|industria|hotel|residencia|subestacion|"
                     r"edificio|estudio de ordenacion)", norm(corto)):
        return ""
    return corto[0].upper() + corto[1:] if corto else sumario


def _municipios_limpios(texto: str | None) -> str | None:
    """'Afectados: Puebla de Don Fabrique' -> 'Puebla de Don Fabrique'; quita restos de frase que no son pueblos."""
    if not texto:
        return None
    from .lugares import _municipios
    conocidos = _municipios()
    buenos = []
    for parte in texto.split(", "):
        parte = re.sub(r"^(?:afectados?|afectadas?)\s*:?\s*", "", parte.strip(), flags=re.I)
        if re.search(r"[\d*]|\b(?:DNI|NIF|CIF|NIE)\b", parte):  # restos de un documento de identidad
            continue
        if re.fullmatch(r"(?:[A-Z]\.\s?){1,4}[A-Z]?\.?", parte) or re.match(
                r"(?:Av|Avda|C|CR|Ctra|Calle|Pza|Pl|Avenida|Plaza|Paseo|Camino|Carretera|Ronda|Traves[ií]a|Pol[ií]gono|"
                r"Paraje|Finca|Parcela|Sector)(?:[./\s]|$)", parte):
            continue  # siglas de sociedad ("S.A") o direcciones ("Av. Madrid")
        parte = re.sub(r"\s*-\s+", "-", parte)                  # 'Vélez- Málaga' -> 'Vélez-Málaga'
        parte = re.sub(r"\s+(?:en|de|del|y|e)(?:\s+(?:la|el|los|las))?$", "", parte)  # 'Dos Hermanas en la'
        if norm(parte) in conocidos or (len(parte) >= 3 and len(parte.split()) <= 4 and parte[:1].isupper()
                                        and not re.search(r"\b(?:sometid|procedimiento|autorizaci|proyecto|documento|"
                                                          r"solicitad|promovid|por\b|"
                                                          r"ambiental|estrategic|expediente)", norm(parte))):
            if norm(parte) not in {norm(b) for b in buenos}:  # 'Navalmoral de la Mata, Navalmoral de la Mata'
                buenos.append(parte)
    return ", ".join(buenos) or None


def _lugar(sumario: str, cuerpo: str, comunidad: str = COMUNIDAD, pista: str | None = None) -> dict:
    """`pista`: municipio que se sabe por otro lado (el ayuntamiento que publica el anuncio)."""
    texto = re.sub(r"\bVva\.\s*", "Villanueva ", sumario + ". " + cuerpo[:3000])
    if pista:
        texto = pista + ". " + texto
    lugar = boe._lugar(texto, comunidad)
    lugar["municipio"] = _municipios_limpios(lugar.get("municipio"))
    if pista and not lugar.get("municipio"):
        # lo que se encontró no era un pueblo ("en CR Campo Real, km 2": una carretera): el del ayuntamiento
        propio = boe._lugar(pista, comunidad)
        propio["municipio"] = _municipios_limpios(propio.get("municipio"))
        if propio.get("municipio") and propio.get("provincia"):
            lugar = propio
    fuera = lugar.get("provincia") and comunidad_de(lugar["provincia"]) != comunidad
    if fuera or not lugar.get("provincia"):
        # el texto completo nombra lugares de fuera (oficinas, otros tramos...): probar solo con el título,
        # y aceptarlo solo si da un municipio concreto de la comunidad (no una provincia supuesta)
        otro = boe._lugar((pista + ". " if pista else "") + sumario, comunidad)
        otro["municipio"] = _municipios_limpios(otro.get("municipio"))
        if otro.get("municipio") and otro.get("provincia") and comunidad_de(otro["provincia"]) == comunidad:
            lugar = otro
        elif fuera:
            lugar = {"municipio": None, "provincia": None, "comunidad": None}
    if not lugar.get("provincia"):  # la Delegación Territorial en X tramita los proyectos de la provincia X
        m = re.search(r"Delegaci[oó]n Territorial[^,]{0,160}? en (Almer[ií]a|C[aá]diz|C[oó]rdoba|Granada|Huelva|"
                      r"Ja[eé]n|M[aá]laga|Sevilla)\b", sumario)
        if m:
            lugar["provincia"] = boe._zona_provincia(m.group(1))
    lugar["comunidad"] = comunidad
    return lugar


def a_obra(r: dict) -> dict | None:
    """Un resultado de la API -> ficha de obra (o None si no interesa)."""
    x = r.get("_source", {}).get("data", {})
    sumario, cuerpo = _limpio(x.get("t_asumarioNoHtml")), _limpio(x.get("t_bodyNoHtml"))
    m = re.search(r"(\d{4})\.(\d+)\.(\d+)$", r.get("_id", ""))
    if not sumario or not m:
        return None
    try:
        fecha = datetime.strptime(x.get("d_date", ""), "%d/%m/%Y").date().isoformat()
    except ValueError:
        return None
    anio, numero, orden = m.groups()
    return ficha(sumario, cuerpo, ident=f"boja:{anio}/{numero}/{orden}", fuente="boja", fecha=fecha,
                 enlace=f"https://www.juntadeandalucia.es/boja/{anio}/{numero}/{orden}",
                 organo=_limpio(x.get("t_organisation")) or "Junta de Andalucía",
                 expediente=f"BOJA {anio}/{numero}/{orden}")


def ficha(sumario: str, cuerpo: str, *, ident: str, fuente: str, fecha: str, enlace: str, organo: str,
          expediente: str, comunidad: str = COMUNIDAD, locales: bool = False, pista: str | None = None,
          titulo_completo: bool = False, ya_elegido: bool = False) -> dict | None:
    """Anuncio de un boletín -> ficha de obra (o None si no es un proyecto concreto). Con `ya_elegido`, el boletín ya
    ha decidido por su cuenta que es un proyecto (sumarios cortos en los que `interesa` no tiene en qué fijarse): solo
    se aplican las exclusiones."""
    if ya_elegido:
        s = norm(sumario)
        if (_FUERA.search(s) or boe._FUERA.search(s) or bocyl._FUERA_LOCAL.search(s) or
                re.search(r"\b(notifica\w*|bienes y derechos|urgente ocupacion|permiso de investigacion)\b", s)):
            return None
    elif not interesa(sumario, cuerpo, locales, titulo_completo):
        return None
    promotor, particular = _promotor(cuerpo)
    titulo = _titulo(sumario, cuerpo)
    if not titulo or re.search(r"\bque se cita\b", titulo):
        return None  # no se sabe qué proyecto es: no le sirve a nadie
    if bocyl._PERSONA.search(titulo) or _DNI.search(titulo):
        return None  # el título nombraría a una persona
    if not promotor:
        # Sin empresa conocida, la dirección exacta podría ser la casa de un particular: se deja solo el municipio
        titulo = re.sub(r",?\s+(?:(?:sit[oa]|ubicad[oa]) )?en (?:la |el )?(?:calle|c/|avenida|avda\.?|plaza|paseo|camino|"
                        r"carretera|ronda|traves[ií]a|urbanizaci[oó]n|finca|parcela|inmueble)\b.*$", "", titulo,
                        flags=re.I).rstrip(" ,.")
        if particular:
            titulo += " (promovido por un particular)"
    lugar = _lugar(sumario, cuerpo, comunidad, pista)
    expte = _EXPTE.search(cuerpo[:3000])
    potencia = boe._MW.search(titulo) or boe._MW.search(cuerpo[:3000])
    return {
        "id": ident,
        "fuente": fuente,
        "expediente": expte.group(1).rstrip(".") if expte else expediente,
        "categoria": "autorizacion",
        "estado": _estado(sumario),
        "titulo": titulo,
        "organo": organo,
        "solicitante": promotor,
        "duracion": f"{potencia.group(1)} {potencia.group(2)}" if potencia else None,
        "municipio": lugar.get("municipio"),
        "provincia": lugar.get("provincia"),
        "comunidad": lugar["comunidad"],
        "fecha_publicacion": fecha,
        "enlace": enlace,
        "actualizado": f"{fecha}T00:00:00Z",
    }


def buscar_todo(dias: int = DIAS_ATRAS, hoy: date | None = None) -> list[dict]:
    hoy = hoy or datetime.now(timezone.utc).date()
    obras = {}
    for r in descargar(hoy - timedelta(days=dias), hoy):
        o = a_obra(r)
        if o:
            obras[o["id"]] = o
    return list(obras.values())
