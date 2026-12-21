"""Tema de cada obra (hotel, residencia de mayores, de estudiantes, viviendas, colegio...) para el filtro de la web.

Sale del título (en castellano, catalán y gallego) y, si el título no lo dice, del código CPV. Una obra puede tener
varios temas ("hotel y viviendas"). «via» (calles, asfalto, carreteras, tuberías, alumbrado, parques) solo se pone si
no hay un edificio de por medio: la web no enseña esas obras salvo que se pidan.
"""
from __future__ import annotations

import re

from .texto import texto_buscable

# clave: nombre en el filtro (en este orden)
TEMAS = {
    "hotel": "Hoteles y turismo",
    "mayores": "Residencias de mayores y sociales",
    "estudiantes": "Residencias de estudiantes",
    "vivienda": "Viviendas",
    "educacion": "Colegios y universidades",
    "sanidad": "Hospitales y centros de salud",
    "deporte": "Deporte y piscinas",
    "comercio": "Locales, oficinas y restaurantes",
    "industria": "Naves, industria y logística",
    "energia": "Energía",
    "agro": "Granjas y agricultura",
    "publico": "Edificios públicos y cultura",
    "urbanismo": "Planes y urbanizaciones",
    "otros": "Otros",
    "via": "Calles, asfalto y redes",
}

_ESTUDIANTES = (r"(?:residenci\w*|allotjament\w*|alojamiento\w*|aloxamento\w*) (?:\w+ ){0,4}?(?:estudiant\w*|universitari\w*|"
                r"escolar\w*|estudantes|alumn\w*|juvenil\w*)|residenci\w* (?:\w+ ){0,3}?campus|colegios? mayor(?:es)? univ\w*|"
                r"col legi major|student (?:housing|living)")
# Texto que se mira ya sin tildes, signos ni mayúsculas: " residencia de la tercera edad "
_PATRONES = {k: re.compile(r"\b(?:" + v + r")\b") for k, v in {
    "hotel": r"hotel(?!e?s? (?:d |de |para )?(?:entitats|entidades|empres\w*|asociaciones|industrial\w*))(?:es|s|er[oa]s?|ers)?|"
             r"aparthotel\w*|apartahotel\w*|hostal(?:es|s)?|hostels?|hospederias?|(?:albergues?|albergs?)(?! (?:\w+ )?(?:de |para |d )?(?:animales|animals|canino|felino|perros))|resorts?|"
             r"balnearios?|campings?|campamentos? (?:de turismo|turistic\w*)|glamping|agroturismo\w*|turismo rural|"
             r"casas? rural(?:es)?|cases? rurals?|parador(?:es)? (?:de turismo|nacional)|parador de|"
             r"(?:apartament\w*|apartament|alojamiento\w*|allotjament\w*|establecimiento\w*|vivienda\w*|habitatge\w*|complejo|"
             r"bungalow\w*) (?:de uso |d us |\w+ )?(?:turistic\w*|vacacional\w*|rural(?:es)?)",
    "mayores": r"residenci(?:a|as|es)|geriatric\w*|centros? de (?:dia|mayores)|centres? de dia|llar de jubilats|"
               r"hogar(?:es)? (?:de |del )?(?:mayor\w*|jubilad\w*|pensionista\w*)|tercera edad|gent gran|"
               r"personas mayores|persoas maiores|sociosanitari\w*|(?:vivienda|piso|apartamento|habitatge)s? tutela\w*|"
               r"senior living|centros? (?:ocupacional\w*|de acogida(?! (?:de )?(?:animales|fauna)))|personas? (?:con|amb) (?:\w+ )?discapaci\w*",
    "estudiantes": _ESTUDIANTES,
    "vivienda": r"viviendas?|vvdas?|viv|vpo|vpp|habitatges?|vivendas?|pisos|residencial(?:es)?|unifamiliar(?:es)?|"
                r"plurifamiliar(?:s|es)?|cohousing|coliving|build to rent|alojamientos? dotacional\w*|allotjaments? dotacional\w*",
    "educacion": r"colegios?|ceip\w*|c e i p|i e s|c i f p|cpee?|cra|ies|iesos?|cifp|escuelas?|escoles?|escolas?|escolar(?:es|s)?|guarderias?|"
                 r"llars? d infants|instituts?|institutos? (?:de )?(?:educacion|ensenanza|secundaria)|educativ[oa]s?|"
                 r"educatius?|universidad(?:es)?|universitat|universidade|universitari[oa]s?|facultad|facultat|facultade|"
                 r"aulas?|aularios?|conservatorios?|centros? docentes?|formacion profesional|campus",
    "sanidad": r"hospital(?:es|s|ari[oa]s?)?|centros? de salud|centros? de saude|centros? sanitarios?|clinicas?|ambulatorios?|"
               r"consultorios?|consultoris?|(?:el|del) cap|centres? d atencio primaria|centre de salut|urgencias|quirofanos?|"
               r"quirurgic\w*|uci|oncolog\w*|radioterapia|resonancia|chuac|chuvi|sanitari[oa]s? integrad\w*",
    "deporte": r"polideportiv\w*|poliesportiu\w*|polideportiu\w*|deportiv[oa]s?|esportiu\w*|esportives?|piscinas?|"
               r"piscin(?:a|es)|pabellon(?:es)?|pavello\w*|pavillon|campos? de futbol|camps? de futbol|cesped artificial|gespa artificial|"
               r"estadios?|padel|tenis|gimnasios?|gimnas|frontones?|fronton|vestuarios?|vestidors?|skate\w*|pumptrack|"
               r"pistas? de (?:atletismo|patin\w*)|rocodromo|velodromo|frontoi",
    "comercio": r"oficinas?|oficines|coworking|locales? comercial(?:es)?|(?:de|del|un|en|dos|tres|los|el|varios|para|\d) local(?:es)?(?! social)|restaurantes?|restaurants?|cafeterias?|"
                r"bar|bares|supermercados?|supermercats?|centros? comercial(?:es)?|tiendas?|comercios?|comercial(?:es)?|"
                r"mercados? (?:municipal|de abastos|central)|mercat municipal|gasolineras?|estacion(?:es)? de servicio|"
                r"parques? comercial(?:es)?|hipermercado|quioscos?|kioscos?|lavanderia|peluqueria",
    "industria": r"naves?|naus?|fabricas?|fabriques?|industrial(?:es|s)?|industrias?|almacen(?:es)?|magatzems?|logistic[oa]s?|"
                 r"plantas? de (?:reciclaje|tratamiento|valorizacion|produccion|hormigon|aridos|compostaje|clasificacion)|"
                 r"centros? de datos|data center|talleres?|canteras?|bodegas?|almazaras?|matadero|gestion de residuos|"
                 r"puntos? limpios?|desguace|vertedero|ecoparque",
    "energia": r"fotovoltaic\w*|solar(?:es)?|eolic\w*|aerogenerador\w*|psfv|fv|pfv|parc eolic|biogas|biometano|biomasa|hidrogeno|"
               r"baterias?|bess|almacenamiento energetico|subestacion(?:es)?|laat|lamt|lsmt|lsat|kv|mw|mwp|"
               r"lineas? electricas?|linia electrica|(?:media|alta|baja|mitjana|baixa) tensio\w*|"
               r"centros? de transformacion|centres? de transformacio|autoconsumo|autoconsum|instalacion(?:es)? electricas?|"
               r"instalacio electrica|hidroelectric\w*|red de calor|gasoducto|gas natural",
    "agro": r"granjas?|explotacion(?:es)? (?:\w+ ){0,2}?(?:porcin\w*|avicol\w*|ganader\w*|bovin\w*|vacun\w*|ovin\w*|caprin\w*|"
            r"cunicol\w*|agricol\w*|agropecuari\w*|agrari\w*)|porcin[oa]s?|avicol\w*|ganader[oa]s?|cebaderos?|invernaderos?|"
            r"regadios?|regantes|agricolas?|agrari[oa]s?|agropecuari[oa]s?|cerdos|gallinas|pollos|terneros|ramader\w*|acuicol\w*",
    "publico": r"ayuntamiento de \w+ (?:edificio|sede)|casas? consistorial(?:es)?|casa de la vila|edificios? municipal(?:es)?|"
               r"centros? (?:civic\w*|cultural(?:es)?|social(?:es)?|polivalente\w*|multiusos)|centre civic|centre cultural|"
               r"casas? de (?:la )?cultura|bibliotecas?|biblioteques?|museos?|museus?|teatros?|teatres?|auditorios?|auditoris?|"
               r"iglesias?|esglesia|igrexa|ermitas?|(?:el|del|al|los) (?:castillos?|castell|palacios?|palau)|murallas?|monasterios?|conventos?|catedral|"
               r"comisarias?|cuartel(?:es)?|casa cuartel|juzgados?|palacio de justicia|parque de bomberos|bomberos|"
               r"centro penitenciario|penitenciari\w*|cementerios?|cementiris?|tanatorios?|salon(?:es)? de actos|sala polivalent\w*|"
               r"casal|local social|locales sociales|edificios? administrativos?|sede|yacimiento|"
               r"arqueologic\w*|cine|archivo|edificio (?:de )?usos multiples",
    "urbanismo": r"plan(?:es)? (?:especial|parcial|general|de reforma|basico)(?:es)?|pla (?:especial|parcial|general|de millora)|"
                 r"estudios? de detalle|estudi de detall|reparcelacion|pgou|pgom|poum|pxom|proyectos? de urbanizacion|"
                 r"projectes? d urbanitzacio|programa de actuacion integrada|agente urbanizador|sector(?:es)? (?:sur|s |ur |sunc)\w*|"
                 r"modificaci\w* puntual|unidad de actuacion|unidad de ejecucion|ordenacion urbana",
}.items()}

# "Residencia" que no es un edificio de mayores
_NO_RESIDENCIA = re.compile(r"\b(?:(?:lugar|permiso|primera|segunda|autorizacion) (?:de )?residencia|residencia (?:habitual|canina|"
                            r"felina|oficial|de (?:animales|mascotas|perros|artistas|tiempo libre)|militar|logistica)|"
                            r"residencia de verano|animales? (?:\w+ )?residencia)\b")
# Nombres de calle ("calle Hospital", "avda. de la Universidad", "camino del cementerio") y sitios que solo sirven para
# situarse ("junto al colegio", "acceso al hospital"): no dicen de qué es la obra
_ART = r"(?:(?:de|del|d|la|las|los|el|els|les|l|a|al|os|as|do|da|dos|das|en|s n) )*"
_CALLE = re.compile(r"\b(?:calles?|c|cl|avda|avd|avenidas?|av|avinguda|plazas?|pza|plz|placa|placeta|praza|paseos?|passeig|po|camino|"
                    r"camins?|cami|carretera|ctra|carrers?|rua|travesia|ronda|glorieta|rotonda|barrio|barri|bulevar|senda) " + _ART
                    + r"(?:\w+)")
_JUNTO = re.compile(r"\b(?:junto|frente|front|proxim[oa]s?|proximidades|accesos?|acces|aceras?|entorno|entorn|aledanos|exterior(?:es)?|"
                    r"alrededor(?:es)?|contiguo|anex[oa]|tramo|parada) (?:\w+ )?(?:a|al|de|del|dels|d|con) " + _ART + r"(?:\w+)")

_OBRA_CALLE = (r"(?:obras?|obres|mejoras?|millora|mellora|remodelacion|remodelacio|urbanizacion|urbanitzacio|reurbanizacion|"
               r"reurbanitzacio|renovacion|renovacio|adecuacion|acondicionamiento|condicionament|reforma|arreglo|arranjament|"
               r"reparacion|reparacio|humanizacion|peatonalizacion|regeneracion|rehabilitacion|ensanche|ampliacion|reordenacion|"
               r"construccion|adequacio|semipeatonalizacion|conversion)")
_VIA = re.compile(r"\b(?:" + "|".join([
    r"\w*paviment\w*", r"\w*asfalt\w*", r"aglomerado\w*", r"firmes?", r"rodadura", r"bacheos?", r"calzadas?", r"calcada", r"calcades",
    r"acerad\w*", r"aceras?", r"vorer(?:a|es)", r"voravies?", r"beirarruas", r"bordillos?", r"adoquin\w*", r"empedrado", r"hormigonado",
    r"viales?", r"vials?", r"viari\w*", r"vias? publicas?", r"via verde", r"vias? urbanas?", r"viarios?", r"carreter(?:a|as|es)",
    r"autovias?", r"autopistas?", r"autopistes?", r"travesias?", r"rotondas?", r"glorietas?", r"carril(?:es)?", r"carrils?",
    r"ciclovia\w*", r"ciclable\w*", r"sendas?", r"senderos?", r"itinerario peatonal\w*", r"pasarelas?", r"passarel\w*", r"puentes?(?! (?:genil|la reina|de garcia|del arzobispo|viesgo))",
    r"ponts?(?! de suert)", r"viaductos?", r"tunel(?:es)?", r"badenes", r"resaltos", r"pasos? (?:de peatones|elevados?|inferior)",
    r"semafor\w*", r"senalizacion", r"senyalitzacio", r"barreras? de seguridad", r"marcas viales", r"aparcamientos? (?:publico|disuasorio|en superficie)",
    r"caminos? (?:rural\w*|vecinal\w*|agricola\w*|forestal\w*|public\w*|municipal\w*)", r"camins? (?:rural\w*|public\w*|municipal\w*)",
    r"caminos?", r"camins", r"camino", r"pistas? forestal\w*", r"talud\w*", r"taluss\w*", r"escolleras?", r"muros? de contencion", r"desprendimientos?",
    r"alumbrado", r"enllumenat", r"iluminacion publica", r"luminarias", r"saneamiento", r"sanejament", r"alcantarillad\w*", r"clavegueram",
    r"colector(?:es)?", r"col lectors?", r"pluviales?", r"pluvials?", r"abastecimiento", r"abastament", r"abastecemento",
    r"red(?:es)? (?:de |municipal(?:es)? de )?(?:agua|distribucion|aguas|riego|saneamiento|hidrantes|fecales|pluviales)\w*",
    r"xarx(?:a|es) (?:d |de |municipal\w* d )?(?:aigua|aigues|clavegueram|sanejament)\w*", r"conduccion(?:es)?", r"tuberias?", r"canonada",
    r"bombeos?", r"edar", r"edars", r"etap", r"depuradoras?", r"depositos? (?:de agua|de abastecimiento|regulador\w*|municipal\w*)",
    r"diposits? d aigua", r"aguas residuales", r"aigues residuals", r"potabilizadora", r"sondeos?", r"pozos?(?! alcon)", r"imbornales",
    r"presas?", r"encauzamiento", r"cauces?", r"paseo maritimo", r"(?:la|las|de) playas?", r"diques?", r"muelles?",
    r"ferroviari\w*", r"tranvia\w*", r"via ferrea", r"catenaria", r"parques? infantil\w*", r"parcs? infantils?", r"areas? de juegos?",
    r"zonas? verdes?", r"zones? verdes?", r"jardines", r"jardineria", r"ajardinamiento", r"mobiliario urbano", r"marquesinas", r"contenedores soterrados",
    r"espacios? publicos?", r"espais? publics?", r"accesibilidad (?:urbana|peatonal|en calles)",
    r"parques? (?:urbano|municipal|publico|fluvial|periurbano|lineal|canino)\w*",
    r"plataforma unica", r"red viaria", r"xarxa viaria", r"infraestructuras? (?:urbanas?|viarias?|hidraulicas?)", r"soterramiento",
    r"planes? provinciales? (?:de )?(?:obras|cooperacion)", r"reposicion de servicios",
    _OBRA_CALLE + r" (?:(?:y|e|i) \w+ )?" + _ART.replace("|en|", "|") + r"(?:varias |diversas |varies |diversos )?(?:calles?|c|avda|avenidas?|avinguda|plazas?|placa|placeta|"
    r"praza|paseos?|passeig|carrers?|ruas?|vias|parques?|parc|jardin)",
    r"(?:en varias|en diversas|diversos|varias|diversas|diferentes) (?:calles|carrers|vias|ruas)", r"(?:mejoras?|obras?|obres|actuaciones|puesta en valor) (?:en|de) (?:la |las )?(?:calles?|c|avda|avenidas?|plazas?)", r"^ (?:calles?|avda|avenida|plaza|carrer)",
]) + r")\b")
_VIA_CPV = re.compile(r"\b(?:45233|4523[12](?!4)|45234|4524|45221|45222|4511[127]|4531611|71311|71322[1-5]|3492|3499)")
# Lo que es calle o tubería aunque el título cite un edificio detrás ("red de abastecimiento junto al palacio")
_VIA_FUERTE = re.compile(r"\b(?:\w*pavimentaci\w*|\w*asfaltad\w*|asfaltat\w*|aglomerado|bacheos?|calzadas?|acerad\w*|aceras|vorer(?:a|es)|"
                         r"alumbrado publico|enllumenat public|saneamiento|sanejament|alcantarillad\w*|clavegueram|colector(?:es)?|"
                         r"abastecimiento|abastament|tuberias?|canonada|carreter(?:a|as|es)|carril bici|caminos? rural\w*)\b")
# Trabajos en un edificio aunque no se diga cuál: no se esconden
_EDIFICIO = re.compile(r"\b(?:edificios?|edifici|edificacion(?:es)?|inmuebles?|fachadas?|facana|cubiertas?|coberta|ascensor\w*|"
                       r"climatiz\w*|aseos|aire acondicionado|calefaccion|naves?|naus?|fabricas?|almacen(?:es)?|talleres?|bodegas?|modulos?|"
                       r"demolicion|centros?(?! (?:historic|urban|de la (?:ciudad|localidad)|del pueblo)))\b")
# "Resolución de la Delegación Territorial de Economía, Industria y Comercio..., por la que se X": solo cuenta X
_ORGANISMO = re.compile(r"^ (?:anuncio|resolucion|orden|informacion|acuerdo|anunci|edicte|edicto)\b.*?\b(?:por|pel|per) (?:(?:el|la) )?que (?:se )?")

# Si el título no dice nada, el código CPV (solo los precisos)
_CPV = [
    (re.compile(r"4521470|4521471|4521472"), "estudiantes"), (re.compile(r"4521241"), "hotel"),
    (re.compile(r"452152"), "mayores"), (re.compile(r"45211(?:[123]0|1|34)"), "vivienda"), (re.compile(r"45214"), "educacion"),
    (re.compile(r"45215[1]"), "sanidad"), (re.compile(r"452122|452361|45236[12]"), "deporte"),
    (re.compile(r"452131|4521242"), "comercio"), (re.compile(r"452132"), "industria"),
    (re.compile(r"093[13]|45251|452612"), "energia"), (re.compile(r"45216|452123|4521235"), "publico"),
]
PUBLICAS = ("obra", "menor", "proyecto")


def temas(titulo: str | None, categoria: str | None = None, cpv: str | None = None) -> list[str]:
    """['hotel'], ['vivienda', 'comercio'], ['via'], ['otros']..."""
    t = " " + _ORGANISMO.sub("", texto_buscable(titulo)).strip() + " "
    limpio = _NO_RESIDENCIA.sub(" ", _CALLE.sub(" ", _JUNTO.sub(" ", t)))
    salida = [k for k, p in _PATRONES.items() if p.search(limpio)]
    if "estudiantes" in salida:  # "residencia universitaria" no es de mayores ni un aula
        resto = _PATRONES["estudiantes"].sub(" ", limpio)
        salida = [k for k in salida if k == "estudiantes" or _PATRONES[k].search(resto)]
    if "hotel" in salida and "vivienda" in salida:  # "vivienda de uso turístico"
        resto = _PATRONES["hotel"].sub(" ", limpio)
        if not _PATRONES["vivienda"].search(resto):
            salida.remove("vivienda")
    if categoria == "licencia" and not salida:
        salida = ["comercio"] if "actividad" in t else []
    if categoria in PUBLICAS:
        edificio = [k for k in salida if k not in ("energia", "agro", "urbanismo", "industria")]
        fuerte = _VIA_FUERTE.search(limpio)
        if (fuerte and edificio and "deporte" not in edificio and not _EDIFICIO.search(limpio)
                and all(fuerte.start() < _PATRONES[k].search(limpio).start() for k in edificio)):
            return ["via"]
        if not edificio and not _EDIFICIO.search(limpio) and _VIA.search(t):
            # "alumbrado con placas solares", "abastecimiento al polígono industrial", "camino agrícola": sigue siendo calle
            return ["via"]
        if not salida and not _EDIFICIO.search(limpio) and _VIA_CPV.search(cpv or ""):
            return ["via"]
    if not salida and cpv:
        salida = [k for p, k in _CPV if p.match(cpv)][:1]
    return salida or ["otros"]
