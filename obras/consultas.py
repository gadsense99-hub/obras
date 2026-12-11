"""Búsquedas sobre la base de obras y formato de las fichas para Telegram."""
from __future__ import annotations

import html
import re
import sqlite3
from datetime import datetime, timedelta, timezone

from . import empresas, fases
from .db import MARCA_EMPRESAS
from .texto import esc, euros, norm

_HORA_ESPANA = timezone(timedelta(hours=1))  # basta para comparar fechas (sin depender de tzdata)

ESTADOS = {
    "PRE": "Anuncio previo", "PUB": "En plazo de ofertas", "EV": "Pendiente de adjudicar",
    "ADJ": "Adjudicada", "RES": "Resuelta", "ANUL": "Anulada", "BORRADA": "Retirada",
    "CONCEDIDA": "Licencia concedida", "PRESENTADA": "Declaración presentada", "NOTICIA": "Noticia",
    "AUTORIZADA": "Autorizada", "INFO_PUBLICA": "En información pública", "IMPACTO_AMBIENTAL": "Evaluación ambiental",
    "EN_TRAMITE": "En tramitación", "EN_SERVICIO": "Ya en servicio", "DENEGADA": "No autorizada",
    "DESISTIDA": "Desistida por el promotor",
}


_MW = re.compile(r"(\d+(?:[.,]\d+)*)\s*(MW|MWp|MWn|MWe|kW|kWp|kWn|megavatios?|kilovatios?)\b", re.I)


def potencia(texto: str | None) -> float | None:
    """Mayor potencia citada en un texto, en MW: 'planta de 52,16 MWp' -> 52.16; '1.250 kW' -> 1.25."""
    mayor = None
    for m in _MW.finditer(texto or ""):
        num = m.group(1)
        if "," in num:
            num = num.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+", num):
            num = num.replace(".", "")  # '1.250' son mil doscientos cincuenta
        try:
            v = float(num)
        except ValueError:
            continue
        if m.group(2).lower().startswith("k"):
            v /= 1000
        mayor = v if mayor is None else max(mayor, v)
    return mayor


def preparar(con: sqlite3.Connection) -> None:
    con.create_function("norm", 1, norm, deterministic=True)
    con.create_function("potencia", 1, potencia, deterministic=True)
    con.create_function("fase", 6, fases.fase)  # no determinista: depende del día


def _fecha(f: str | None) -> str:
    if not f:
        return ""
    a, m, d = f[:10].split("-")
    return f"{d}/{m}/{a}" + (f" {f[11:16]}" if len(f) > 11 else "")


CATEGORIAS = {
    # clave: (icono, explicación corta, nombre en plural para /tipos)
    "obra": ("🏗️", "Licitación pública de obra", "obras"),
    "menor": ("🔧", "Contrato menor de obra pública (menos de 40.000 €)", "menores"),
    "proyecto": ("📐", "Proyecto o dirección de obra: anuncia una obra futura", "proyectos"),
    "licencia": ("🏢", "Licencia de obra privada concedida (Ayuntamiento de Madrid)", "licencias"),
    "reforma": ("🔨", "Obra privada pequeña declarada (Ayuntamiento de Madrid)", "reformas"),
    "autorizacion": ("⚡", "Proyecto privado en trámite oficial (boletines y registros oficiales): energía, industria, "
                     "naves, granjas, turismo, urbanizaciones...",
                     "autorizaciones"),
    "noticia": ("📰", "Noticia de prensa: pista para investigar, no es un dato oficial", "noticias"),
}
CATEGORIAS_POR_DEFECTO = "obra,proyecto,licencia,autorizacion,noticia"  # avisos; menores y reformas son muchísimas


def _enlace(url: str | None, texto: str) -> str:
    if not url:
        return ""
    return f'🔗 <a href="{html.escape(url, quote=True)}">{texto}</a>'


def _ficha_boe(o, icono: str, explicacion: str) -> str:
    titulo = o["titulo"] or ""
    if len(titulo) > 400:
        titulo = titulo[:397] + "..."
    lineas = [f"{icono} <b>{esc(titulo)}</b>", f"<i>{explicacion}</i>"]
    lugar = ", ".join(x for x in [o["municipio"], o["provincia"] or o["comunidad"]] if x)
    lineas.append(f"📍 {esc(lugar)}" if lugar else "📍 Lugar: ver el anuncio")
    estado = ESTADOS.get(o["estado"], o["estado"] or "")
    lineas.append(f"📋 {esc(estado)}" + (f" · {esc(o['duracion'])}" if o["duracion"] else ""))
    lineas.append(_linea_fase(o))
    if o["solicitante"]:
        p = f"🏢 Promotor: <b>{esc(o['solicitante'])}</b>"
        if empresas.es_empresa(o["solicitante"]):
            p += f"\n     Ficha de la empresa: {empresas.orden_para(None, o['solicitante'])}"
        lineas.append(p)
    if o["fuente"] == "catalunya":  # registro de la Generalitat, no un boletín
        fecha = f" · ponencia del {_fecha(o['fecha_publicacion'])}" if o["fecha_publicacion"] else ""
        lineas.append(f"🏛️ {esc(o['organo'] or '')}{fecha}")
        lineas.append(f"🗂️ Solicitud {esc(o['expediente'])}")
        lineas.append(_enlace(o["enlace"], "Ver el registro de la Generalitat (buscar por la solicitud)"))
        return "\n".join(x for x in lineas if x)
    if o["fuente"] == "renovables":  # registros de proyectos del Gobierno de Aragón y de Navarra
        fecha = f" · visto el {_fecha(o['fecha_publicacion'])}" if o["fecha_publicacion"] else ""
        lineas.append(f"🏛️ {esc(o['organo'] or '')}{fecha}")
        if o["expediente"]:
            lineas.append(f"🗂️ Expediente {esc(o['expediente'])}")
        lineas.append(_enlace(o["enlace"], "Ver los datos abiertos (buscar por el nombre)"))
        return "\n".join(x for x in lineas if x)
    boletin = {"bocyl": "BOCYL", "boja": "BOJA", "bocm": "BOCM", "doe": "DOE", "docm": "DOCM", "dog": "DOG", "boa": "BOA",
               "boib": "BOIB", "boc": "BOC", "bopv": "BOPV",
               "bocant": "BOC Cantabria", "bopa": "BOPA", "bon": "BON", "dogv": "DOGV", "dogc": "DOGC", "bopgi": "BOP Girona", "bopse": "BOP Sevilla", "bopgr": "BOP Granada", "botha": "BOTHA", "bog": "BOG", "bopco": "BOP Córdoba", "bopba": "BOP Badajoz", "bopcr": "BOP Ciudad Real", "bopcs": "BOP Castellón", "bopo": "BOP Pontevedra", "bopcan": "BOP", "boptgn": "BOP Tarragona", "bopbcn": "BOP Barcelona"}.get(o["fuente"], "BOE")
    if o["fuente"] == "bopcan":
        boletin = "BOP de Las Palmas" if str(o["id"]).startswith("bopcan:lp") else "BOP de Santa Cruz de Tenerife"
    lineas.append(f"🏛️ {esc(o['organo'] or '')} · {boletin} del {_fecha(o['fecha_publicacion'])}")
    lineas.append(_enlace(o["enlace"], f"Ver el anuncio en el {boletin}"))
    return "\n".join(x for x in lineas if x)


def _linea_fase(o) -> str:
    f = fases.de_fila(o)
    return "🧭 Fase: " + fases.texto(f) if f else ""


def _ficha_privada(o, icono: str, explicacion: str) -> str:
    lineas = [f"{icono} <b>{esc(o['titulo'])}</b>", f"<i>{explicacion}</i>"]
    if o["categoria"] == "noticia":
        lugar = ", ".join(x for x in [o["municipio"], o["provincia"] or o["comunidad"]] if x)
        lineas.append(f"📍 {esc(lugar)} <i>(según la noticia; confirmar)</i>" if lugar
                      else "📍 Lugar no indicado en el titular")
        lineas.append(f"🗞️ {esc(o['organo'] or 'Medio desconocido')} · {_fecha(o['fecha_publicacion'])}")
        lineas.append(_enlace(o["enlace"], "Leer la noticia"))
        return "\n".join(x for x in lineas if x)
    lineas.append(f"📍 {esc(o['direccion'] or 'Dirección no indicada')}, Madrid")
    lineas.append(f"🏛️ {esc(o['organo'])}")
    if o["solicitante"]:
        lineas.append(f"👤 Solicitante: {esc(o['solicitante'])} (el Ayuntamiento no publica su nombre)")
    fechas = f"📅 Presentada el {_fecha(o['fecha_publicacion'])}"
    if o["categoria"] == "licencia" and o["fecha_adjudicacion"]:
        fechas += f" · concedida el {_fecha(o['fecha_adjudicacion'])}"
    lineas.append(fechas)
    lineas.append(_linea_fase(o))
    lineas.append(f"🗂️ Expediente {esc(o['expediente'])}")
    lineas.append(_enlace(o["enlace"], "Ver en el mapa"))
    return "\n".join(x for x in lineas if x)


def ficha(o, tipo_evento: str | None = None) -> str:
    """Texto HTML de una obra para Telegram."""
    icono, explicacion, _ = CATEGORIAS.get(o["categoria"], ("🏗️", "", ""))
    if o["categoria"] == "autorizacion":
        return _ficha_boe(o, icono, explicacion)
    if o["fuente"] in ("bopgi", "boptgn", "bopbcn"):  # proyecto municipal publicado en el boletín provincial (aún sin licitar)
        return _ficha_boe(o, icono, "Proyecto de obra del ayuntamiento aprobado o en exposición pública: "
                                    "se licitará más adelante")
    if o["categoria"] in ("licencia", "reforma", "noticia"):
        return _ficha_privada(o, icono, explicacion)
    icono = {"adjudicada": "🏆", "anulada": "❌"}.get(tipo_evento, icono)
    titulo = o["titulo"] or "(sin título)"
    if len(titulo) > 220:
        titulo = titulo[:217] + "..."
    lineas = [f"{icono} <b>{esc(titulo)}</b>"]
    if o["categoria"] in ("proyecto", "menor"):
        lineas.append(f"<i>{explicacion}</i>")
    lugar = ", ".join(x for x in [o["municipio"], o["provincia"] or o["comunidad"]] if x)
    lineas.append(f"📍 {esc(lugar)}" if lugar else "📍 Lugar no indicado (ver ficha oficial)")
    imp = euros(o["importe"]) + (" sin IVA" if o["importe"] else "")
    linea = f"💶 {imp}"
    if o["estado"] == "PUB" and o["plazo_ofertas"]:
        cerrado = o["plazo_ofertas"][:10] < datetime.now(_HORA_ESPANA).strftime("%Y-%m-%d")
        linea += (f" · plazo de ofertas cerrado el {_fecha(o['plazo_ofertas'])[:10]}" if cerrado
                  else f" · ofertas hasta {_fecha(o['plazo_ofertas'])}")
    elif o["estado"]:
        linea += f" · {ESTADOS.get(o['estado'], o['estado'])}"
    lineas.append(linea)
    if fases.de_fila(o):
        lineas.append(_linea_fase(o))
    contacto = " · ".join(esc(x) for x in [o["organo_telefono"], o["organo_email"]] if x)
    lineas.append(f"🏛️ Contrata: {esc(o['organo'])}" + (f"\n     📞 {contacto}" if contacto else ""))
    if o["adjudicataria"]:
        a = f"🏆 Adjudicada a <b>{esc(o['adjudicataria'])}</b>"
        # El NIF solo se muestra si hay una única adjudicataria (si no, no se sabe de quién es cada uno)
        if o["adjudicataria_nif"] and ";" not in o["adjudicataria"] and ";" not in o["adjudicataria_nif"]:
            a += f" (NIF {esc(o['adjudicataria_nif'])})"
        if o["importe_adjudicacion"]:
            a += f" por {euros(o['importe_adjudicacion'])} sin IVA"
        else:
            a += " (importe: ver ficha oficial)"
        if o["adjudicataria_sede"] and ";" not in o["adjudicataria"]:
            a += f"\n     Sede: {esc(o['adjudicataria_sede'])}"
        fichas = [empresas.orden_para(nif, n) for n, nif in empresas.empresas_de(o)]
        if fichas:
            a += "\n     Ficha de la empresa: " + " ".join(fichas)
        lineas.append(a)
    elif o["estado"] == "RES":
        lineas.append("ℹ️ Resuelta sin adjudicataria publicada (puede haber quedado desierta)")
    if o["enlace"]:
        lineas.append(_enlace(o["enlace"], "Ver ficha oficial"))
    return "\n".join(lineas)


# Palabra que escribe el usuario (ya sin plural) -> otras formas en que aparece en los anuncios oficiales
_GANADO = ["explotacion porcin", "explotacion avicol", "explotacion ganader", "explotacion vacun",
           "explotacion ovin", "explotacion caprin", "explotacion cunicol", "explotaciones ganader", "cebadero"]
_ALOJAMIENTO = ["hostal ", "hostales", "alojamiento rural", "alojamientos rural", "alojamiento turistic", "apartamentos turistic",
                "casa rural", "casas rural", "turismo rural", "hospederia"]
# Los proyectos eléctricos de los boletines dicen "media tensión", "20 kV", "LAMT"... y no "eléctrica"
_ELECTRICO = ["electric", "media tension", "alta tension", "baja tension", "kv", "lamt", "lsmt", "laat", "lsat",
              "subestacion", "centro de transformacion"]
SINONIMOS = {
    # (el texto llega ya partido en palabras sueltas y sin plural: 'placas solares' -> 'placa', 'solar')
    "granja": _GANADO, "ganaderia": _GANADO,
    "hotel": _ALOJAMIENTO, "alojamiento": ["hotel", "hostal", "casa rural", "apartamentos turistic"],
    "camping": ["campamento turistic", "campamento de turismo"],
    "placa": ["fotovoltaic", "placas solares", "placa solar"],
    "solar": ["fotovoltaic"], "fotovoltaica": ["solar"],
    "eolico": ["eolic", "aerogenerador"], "eolica": ["eolic", "aerogenerador"],
    "antena": ["estacion base", "torre de telefonia", "torre de telecomunicacion", "estacion de telecomunicacion",
               "infraestructura de telecomunicacion", "telefonia movil"],
    "gasolinera": ["estacion de servicio"],
    "vivienda": ["residencial", "piso"], "piso": ["vivienda", "residencial"],
    "protegida": ["proteccion oficial", "vpo ", "vpp ", "vivienda social"], "vpo": ["proteccion oficial", "protegida"],
    "nave": ["edificio industrial", "almacen agricola"],
    # vocabulario de obra pública: lo que dice el usuario y cómo lo escriben los pliegos
    "asfaltado": ["asfalt", "reasfalt", "aglomerado", "pavimentacion", "firme", "rodadura", "bacheo"],
    "asfalto": ["asfalt", "reasfalt", "aglomerado", "pavimentacion", "firme", "rodadura", "bacheo"],
    "aglomerado": ["asfalt", "pavimentacion", "firme"], "bacheo": ["asfalt", "firme", "pavimentacion"],
    "pavimentacion": ["pavimento", "asfalt", "aglomerado", "firme", "repavimentacion"],
    "pavimento": ["pavimentacion", "repavimentacion"],
    "alcantarillado": ["saneamiento", "colector", "pluvial", "aguas residuales"],
    "saneamiento": ["alcantarillado", "colector", "aguas residuales"],
    "abastecimiento": ["agua potable", "red de agua", "deposito de agua", "conduccion de agua"],
    "alumbrado": ["iluminacion", "luminaria", "farola"], "iluminacion": ["alumbrado", "luminaria"],
    "farola": ["alumbrado", "luminaria"],
    "polideportivo": ["pabellon deportivo", "pabellon polideportivo", "pabellon municipal", "instalaciones deportivas",
                      "instalacion deportiva", "pista polideportiva"],
    "pabellon": ["polideportivo"],
    "colegio": ["ceip", "cra ", "centro educativo", "centro de educacion", "escuela infantil"],
    "escuela": ["colegio", "ceip"], "guarderia": ["escuela infantil", "educacion infantil"],
    "instituto": ["ies ", "educacion secundaria"],
    "ambulatorio": ["centro de salud", "consultorio"], "consultorio": ["centro de salud"],
    "depuradora": ["edar", "depuracion", "estacion depuradora"], "edar": ["depuradora", "depuracion"],
    "demolicion": ["derribo", "demoler"], "derribo": ["demolicion", "demoler"],
    "cubierta": ["tejado"], "tejado": ["cubierta"],
    "bano": ["aseo"], "aseo": ["bano"],
    "climatizacion": ["calefaccion", "aire acondicionado"], "calefaccion": ["climatizacion", "caldera"],
    "ascensor": ["elevador"],
    "rotonda": ["glorieta"], "glorieta": ["rotonda"],
    "cementerio": ["nicho", "columbario"], "nicho": ["cementerio"],
    "reforma": ["rehabilitacion", "remodelacion"],
    "rehabilitacion": ["reforma", "remodelacion"],
    "electrica": _ELECTRICO, "electrico": _ELECTRICO,
    "linea": ["lamt", "lsmt", "laat", "lsat", "lmt"],
    "parking": ["aparcamiento", "estacionamiento"], "aparcamiento": ["parking", "estacionamiento"],
    "urbanizacion": ["reurbanizacion", "urbanizar"],
}
# Muchos anuncios y contratos van en catalán/valenciano o gallego: la palabra en castellano los encuentra también
_OTRAS_LENGUAS = {
    "nave": ["nau ", "naus "], "vivienda": ["habitatge", "vivenda"], "piso": ["habitatge"],
    "granja": ["explotacio ramader", "explotacio porcin", "explotacio avicol", "explotacion gandeir", "granxa"],
    "ganaderia": ["explotacio ramader", "explotacion gandeir"],
    "alojamiento": ["allotjament", "aloxamento"], "hotel": ["allotjament turistic", "turisme rural"],
    "pavimentacion": ["pavimentacio "], "pavimento": ["paviment "],
    "alcantarillado": ["clavegueram", "sanejament", "saneamento"], "saneamiento": ["sanejament", "clavegueram",
                                                                                   "saneamento"],
    "abastecimiento": ["abastament", "abastiment", "abastecemento", "aigua potable", "auga potable"],
    "alumbrado": ["enllumenat", "alumeado"], "iluminacion": ["enllumenat"], "farola": ["enllumenat"],
    "cubierta": ["coberta", "cuberta"], "tejado": ["teulada", "coberta"],
    "polideportivo": ["poliesportiu", "pavello esportiu", "pavello poliesportiu"], "pabellon": ["pavello "],
    "guarderia": ["escola bressol", "escola infantil"], "cementerio": ["cementiri", "cemiterio"],
    "nicho": ["ninxol"], "demolicion": ["enderroc", "demolicio "], "derribo": ["enderroc"],
    "aparcamiento": ["aparcament"], "parking": ["aparcament"], "urbanizacion": ["urbanitzacio"],
    "rehabilitacion": ["rehabilitacio "], "climatizacion": ["climatitzacio"], "ascensor": ["ascensor"],
    "depuradora": ["depuracio "], "rotonda": ["rotonda"], "ambulatorio": ["centre de salut", "centro de saude"],
    "consultorio": ["consultori ", "centre de salut"],
}
for _clave, _formas in _OTRAS_LENGUAS.items():
    SINONIMOS[_clave] = SINONIMOS.get(_clave, []) + [f for f in _formas if f != _clave]


def buscar(con: sqlite3.Connection, f: dict, limite: int = 10) -> tuple[list, int]:
    """Devuelve (filas, total) según los filtros de texto.interpretar()."""
    preparar(con)
    where, params = [], []
    for p in f.get("palabras", []):
        # coincide con el comienzo de una palabra: 'nave' encuentra 'naves' pero no 'navegación'.
        # Algunas palabras corrientes se buscan también como las escriben los boletines oficiales.
        variantes = [norm(p)] + SINONIMOS.get(norm(p), [])
        if norm(p) in SINONIMOS:
            # tipo de obra (hotel, nave, colegio...): solo en título y organismo, no en el lugar ni en la empresa
            marca = f"instr(texto_busqueda, ' {MARCA_EMPRESAS} ')"
            cond = f"(instr(texto_busqueda, ?) > 0 AND ({marca} = 0 OR instr(texto_busqueda, ?) < {marca}))"
            where.append("(" + " OR ".join(cond for _ in variantes) + ")")
            for v in variantes:
                params += [f" {v}", f" {v}"]
        else:
            where.append("(" + " OR ".join("texto_busqueda LIKE ?" for _ in variantes) + ")")
            params += [f"% {v}%" for v in variantes]
    zonas = []
    for mu in f.get("municipios", []):
        # el municipio puede estar en su campo o solo en el título ('Obras en la calle Mayor de Getafe'):
        # se exige la palabra completa y la provincia correcta
        variantes = mu["variantes"] or [norm(mu["nombre"])]
        zonas.append("(provincia = ? AND (" + " OR ".join("texto_busqueda LIKE ?" for _ in variantes) + "))")
        params += [mu["provincia"]] + [f"% {v} %" for v in variantes]
    if f.get("provincias"):
        zonas.append(f"provincia IN ({','.join('?' * len(f['provincias']))})")
        params += f["provincias"]
    if f.get("comunidades"):
        zonas.append(f"comunidad IN ({','.join('?' * len(f['comunidades']))})")
        params += f["comunidades"]
    if zonas:
        where.append("(" + " OR ".join(zonas) + ")")
    fecha = "COALESCE(fecha_publicacion, substr(actualizado,1,10))"
    # "adjudicadas el mes pasado": la fecha que importa es la de adjudicación
    fecha_filtro = f"COALESCE(fecha_adjudicacion, {fecha})" if f.get("adjudicadas") or f.get("empresa") else fecha
    if f.get("desde"):
        where.append(f"{fecha_filtro} >= ?")
        params.append(f["desde"])
    if f.get("hasta"):
        where.append(f"{fecha_filtro} <= ?")
        params.append(f["hasta"])
    if f.get("importe_min"):
        where.append("(importe >= ? OR importe IS NULL)" if f.get("incluir_sin_importe") else "importe >= ?")
        params.append(f["importe_min"])
    if f.get("importe_max"):
        where.append("importe <= ?")
        params.append(f["importe_max"])
    # Solo salen las que dicen su potencia: la de la ficha (en proyectos privados va en 'duracion') o la del título
    pot = "potencia(COALESCE(CASE WHEN categoria = 'autorizacion' THEN duracion END, titulo))"
    if f.get("potencia_min"):
        where.append(f"{pot} >= ?")
        params.append(f["potencia_min"])
    if f.get("potencia_max"):
        where.append(f"{pot} <= ?")
        params.append(f["potencia_max"])
    if f.get("empresa"):
        emp = f["empresa"].strip()
        # la que ganó un contrato público, o la que promueve un gran proyecto privado (BOE)
        where.append("(norm(adjudicataria) LIKE ? OR adjudicataria_nif LIKE ? OR "
                     "(categoria = 'autorizacion' AND norm(solicitante) LIKE ?))")
        params += [f"%{norm(emp)}%", f"%{emp.upper().replace(' ', '')}%" if len(emp) >= 8 else "-",
                   f"%{norm(emp)}%"]
    if f.get("adjudicadas"):
        where.append("adjudicataria IS NOT NULL")
    if f.get("sin_adjudicar"):
        where.append("estado IN ('PRE','PUB','EV')")
    if f.get("abiertas"):  # en plazo: publicadas y con la fecha límite sin pasar
        where.append("estado = 'PUB' AND (plazo_ofertas IS NULL OR substr(plazo_ofertas,1,10) >= ?)")
        params.append(datetime.now(_HORA_ESPANA).strftime("%Y-%m-%d"))
    if f.get("plazo_hasta"):  # "las que cierran esta semana"
        where.append("plazo_ofertas IS NOT NULL AND substr(plazo_ofertas,1,10) <= ?")
        params.append(f["plazo_hasta"])
    if f.get("fases"):
        where.append("fase(categoria, estado, fecha_publicacion, fecha_adjudicacion, duracion, actualizado) "
                     f"IN ({','.join('?' * len(f['fases']))})")
        params += f["fases"]
    if f.get("categorias"):
        where.append(f"categoria IN ({','.join('?' * len(f['categorias']))})")
        params += f["categorias"]
    w = ("WHERE " + " AND ".join(where)) if where else ""
    orden = {"importe": "importe IS NULL, importe DESC",
             "importe_asc": "importe IS NULL, importe ASC",
             "plazo": f"plazo_ofertas IS NULL, plazo_ofertas ASC, {fecha} DESC",
             "adjudicacion": f"COALESCE(fecha_adjudicacion, {fecha}) DESC"}.get(
        # por defecto, lo oficial primero: las noticias de prensa son pistas y van detrás
        f.get("orden"), f"categoria = 'noticia', {fecha} DESC, actualizado DESC")
    total = con.execute(f"SELECT COUNT(*) FROM obras {w}", params).fetchone()[0]
    filas = con.execute(f"SELECT * FROM obras {w} ORDER BY {orden} LIMIT ?",
                        params + [limite]).fetchall()
    return filas, total


def encaja(o, s) -> bool:
    """¿La obra o encaja con los filtros del suscriptor s?"""
    zonas = [z.strip() for z in (s["zonas"] or "").split(",") if z.strip()]
    if zonas and o["provincia"] not in zonas and o["comunidad"] not in zonas:
        return False
    # Si no se conoce el importe (licencias, noticias...) no se descarta: mejor avisar que perderla
    if s["importe_min"] and o["importe"] is not None and o["importe"] < s["importe_min"]:
        return False
    cats = [c.strip() for c in (s["categorias"] or CATEGORIAS_POR_DEFECTO).split(",")]
    if o["categoria"] not in cats:
        return False
    return True
