"""Base de datos SQLite (data/obras.db)."""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .texto import (COMUNIDADES_LISTA, PROVINCIAS_LISTA, nombre_organismo, quitar_catastro, quitar_direccion,
                    quitar_dni, quitar_firmantes, quitar_piso, texto_buscable)

RUTA_DB = Path(__file__).resolve().parents[1] / "data" / "obras.db"

CAMPOS = [
    "id", "fuente", "expediente", "categoria", "estado", "titulo",
    "organo", "organo_nif", "organo_telefono", "organo_email", "organo_ciudad", "organo_cp",
    "tipo_contrato", "cpv", "importe", "importe_con_iva",
    "comunidad", "provincia", "nuts", "municipio", "duracion", "plazo_ofertas", "fecha_publicacion",
    "adjudicataria", "adjudicataria_nif", "importe_adjudicacion", "fecha_adjudicacion",
    "enlace", "actualizado", "direccion", "solicitante", "texto_busqueda",
    "adjudicataria_sede",  # ciudad y CP de la empresa ganadora (solo empresas, nunca de autónomos)
]

ESQUEMA = """
CREATE TABLE IF NOT EXISTS obras (
    id TEXT PRIMARY KEY,
    fuente TEXT, expediente TEXT, categoria TEXT, estado TEXT, titulo TEXT,
    organo TEXT, organo_nif TEXT, organo_telefono TEXT, organo_email TEXT,
    organo_ciudad TEXT, organo_cp TEXT,
    tipo_contrato TEXT, cpv TEXT, importe REAL, importe_con_iva REAL,
    comunidad TEXT, provincia TEXT, nuts TEXT, municipio TEXT, duracion TEXT,
    plazo_ofertas TEXT, fecha_publicacion TEXT,
    adjudicataria TEXT, adjudicataria_nif TEXT, importe_adjudicacion REAL, fecha_adjudicacion TEXT,
    enlace TEXT, actualizado TEXT, visto_primera_vez TEXT,
    direccion TEXT, solicitante TEXT, texto_busqueda TEXT
);
CREATE INDEX IF NOT EXISTS ix_obras_provincia ON obras(provincia);
CREATE INDEX IF NOT EXISTS ix_obras_estado ON obras(estado);
CREATE INDEX IF NOT EXISTS ix_obras_actualizado ON obras(actualizado);
CREATE INDEX IF NOT EXISTS ix_obras_categoria ON obras(categoria);

-- Cambios interesantes pendientes de avisar por Telegram
CREATE TABLE IF NOT EXISTS eventos (
    n INTEGER PRIMARY KEY AUTOINCREMENT,
    obra_id TEXT NOT NULL,
    tipo TEXT NOT NULL,          -- nueva | adjudicada | anulada
    fecha TEXT NOT NULL,
    notificado INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_eventos_pend ON eventos(notificado);

-- Hasta dónde se ha leído cada fuente
CREATE TABLE IF NOT EXISTS fuentes (
    fuente TEXT PRIMARY KEY,
    marca TEXT,                  -- fecha (UTC) de la entrada más reciente leída
    feed_actualizado TEXT,       -- fecha que declara el propio feed
    ultima_ejecucion TEXT
);
"""


def ahora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def conectar(ruta: Path | str = RUTA_DB) -> sqlite3.Connection:
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta, timeout=300)
    con.row_factory = sqlite3.Row
    con.executescript(ESQUEMA)
    # Si la base es de una versión anterior, añadir las columnas que falten
    existentes = {r[1] for r in con.execute("PRAGMA table_info(obras)")}
    for c in CAMPOS:
        if c not in existentes:
            con.execute(f"ALTER TABLE obras ADD COLUMN {c} {'REAL' if c.startswith('importe') else 'TEXT'}")
    # Texto de búsqueda: v2 = sin signos y con espacio al final (palabras completas); v3 = con MARCA_EMPRESAS
    if con.execute("PRAGMA user_version").fetchone()[0] < VERSION_TEXTO:
        con.create_function("buscable", 1, texto_buscable, deterministic=True)
        con.execute(f"UPDATE obras SET texto_busqueda = buscable({_SQL_TEXTO})")
        con.execute(f"PRAGMA user_version = {VERSION_TEXTO}")
        con.commit()
    return con


VERSION_TEXTO = 4  # 3-4: con MARCA_EMPRESAS
_CAMPOS_TEXTO = ("titulo", "organo", "municipio", "direccion", "expediente", "adjudicataria")
# Lo que va antes de MARCA_EMPRESAS es la obra (título y organismo); detrás, lugar, expediente y empresas. Las palabras de
# tipo de obra ("hotel") solo se buscan delante: si no, "Decoraciones Hoteleras, S.L." pintando un colegio sería un hotel.
MARCA_EMPRESAS = "zzempresaszz"
_CAMPOS_OBRA = ("titulo", "organo")  # sin el municipio: hay un pueblo llamado Naves (Lleida)
_SQL_TEXTO = " || ' ' || ".join([f"COALESCE({c},'')" for c in _CAMPOS_OBRA] + [f"'{MARCA_EMPRESAS}'"]
                                + [f"COALESCE({c},'')" for c in _CAMPOS_TEXTO if c not in _CAMPOS_OBRA])


def texto_de(o) -> str:
    """texto_busqueda de una obra (dict o fila)."""
    partes = [str(o[c] or "") for c in _CAMPOS_OBRA] + [MARCA_EMPRESAS]
    partes += [str(o[c] or "") for c in _CAMPOS_TEXTO if c not in _CAMPOS_OBRA]
    return texto_buscable(" ".join(partes))


# Nombres comerciales sin forma jurídica ("Excavaciones Paco", "Relux Suministros para la Construcción")
_OFICIO = re.compile(
    r"\b(?:construcci\w*|constructora|suministros?|solutions?|soluciones|arquitect\w*|excavaci\w*|reformas|obras|"
    r"transportes?|talleres|taller|el[eé]ctric\w*|electricidad|fontaner\w*|pinturas?|jardiner\w*|hermanos|hnos|"
    r"ingenier\w*|instalaci\w*|montajes?|estructuras|cerrajer\w*|carpinter\w*|asfalt\w*|aglomerad\w*|hormig\w*|"
    r"[aá]ridos|maquinaria|mantenimientos?|proyectos?|servicios|multiservicios|gesti[oó]n|sistemas|tecnolog\w*|"
    r"industri\w*|grupo|empresa|comercial|materiales|t[eé]cnicas|viales|se[nñ]aliz\w*|contratas|edificaci\w*|"
    r"promoci\w*|desarrollos|ambiental|energ\w*|climatiz\w*|telecom\w*|limpiezas?|cubiertas|impermeabiliz\w*|"
    r"demolici\w*|tierras|piscinas|ascensores|iluminaci\w*|alumbrado|riegos?|forestal\w*|agr[ií]col\w*|viveros?|"
    r"consult\w*|estudio|topograf\w*|geot[eé]cni\w*|laboratorios?|accesib\w*|e hijos|y c[ií]a|associats|"
    r"arquitectura|dise[nñ]o|urbaniza\w*|canteras?|gr[uú]as|andamios|vidrios|cristaler\w*|aluminios?|"
    r"hidr[aá]ulic\w*|saneamientos?|perforaci\w*|sondeos|parques|deportiv\w*|mobiliario|equipamientos?|"
    r"studio|alquiler\w*|eventos|iberia|espa[nñ]a|instlaciones|internacional|global|europa)\b", re.I)


_POR_FINAL = re.compile(r"\s*,?\s+(?:por|a instancia de|promovid[oa] por|solicitad[oa] por|presentad[oa] por)\s+"
                        r"(?:(?:D|Dña|Dª|Don|Doña)\.?\s+)?(?P<nombre>[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+"
                        r"(?:\s+(?:de |del |de la )?[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+){1,4})\s*\.?\s*$")


_PALABRA_EMPRESA = re.compile(r"\b(?:El[eé]ctric\w*|Energ\w*|Solar|Renovables?|Concesiones|Inversiones|Promociones|"
                              r"Construcciones|Hermanos|Gesti[oó]n|Servicios|Desarrollos|Proyectos|Inmobiliari\w*|"
                              r"Espa[nñ]ola?|Ib[eé]rica|Canarias|Agr[ií]col\w*|Ganader\w*|Industrial\w*|Comunidad|"
                              r"Regantes|Asociaci[oó]n|Fundaci[oó]n|Cooperativa|Hermandad|Cofrad[ií]a|Parroquia|"
                              r"Obispado|Club|Grupo|Holding|Capital|Partners|Sociedad|Compa[nñ][ií]a)\b")


def _es_persona(nombre: str) -> bool:
    from . import bocyl, empresas
    if nombre in ("un particular", "un autónomo"):
        return False
    if empresas.es_empresa(nombre) or bocyl.es_organizacion(nombre) or _OFICIO.search(nombre) or _PALABRA_EMPRESA.search(nombre):
        return False
    return bool(bocyl._PERSONA.search(nombre) or bocyl.parece_persona(nombre))


def _sin_particular_final(titulo: str) -> str:
    """'... para bar-restaurante (Costa Teguise) por Andrés X Y' -> '... (Costa Teguise) (promovido por un particular)'."""
    from . import bocyl, empresas
    from .lugares import municipio_ine
    m = _POR_FINAL.search(titulo)
    # nombre y dos apellidos como poco: "Cobra Concesiones" o "Madrid Destino" son empresas sin la forma jurídica
    if (not m or len(re.findall(r"[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+", m.group("nombre"))) < 3
            or not bocyl.parece_persona(m.group("nombre")) or empresas.es_empresa(m.group("nombre"))
            or _PALABRA_EMPRESA.search(m.group("nombre")) or municipio_ine(m.group("nombre"))):
        return titulo
    return titulo[:m.start()].rstrip(" ,") + " (promovido por un particular)"


# Obras públicas y planeamiento: la calle no es dato de nadie ("pavimentación de la calle Pajares", "LAMT ... C/ X")
_INFRAESTRUCTURA = re.compile(
    r"(?i)urbaniz|paviment|alumbrado|abastecimiento|saneamiento|colector|plan (?:especial|parcial|general)|"
    r"estudio de detalle|reparcelaci|\bcalles\b|l[ií]nea|\bLA?MT\b|\bLSMT\b|subestaci|centro de transformaci|\bCT\b|"
    r"fibra|dominio p[uú]blico|arroyo|red de|acerado|aceras|vial\b|viales|instalación deportiva|cementerio|"
    r"telefon[ií]a|antena|estación base|normalizaci[oó]n de fincas|cruce|urbanit|modificaci[oó] puntual|\bPGOU\b|"
    r"\bPOUM\b|\bPGM\b|estudi de detall|pla (?:especial|parcial|general)|tal[uú]s|unitat d'actuaci|"
    r"unidad de actuaci|pol[ií]gon d'actuaci|planeamiento")
_REPRESENTANTE = re.compile(r",?\s*(?:representad[oa]|actuando en (?:su )?nombre|en su representación|"
                            r"\(?(?:n[úu]mero de |n\.?[º°] de )?(?:el |del )?expediente\b|\.\s+El órgano|"
                            r",?\s*en el término municipal)\b.*$", re.I)
# Colas de frase que los analizadores dejan detrás del promotor ("X, SL, calificación urbanística y la", "X Antecedentes...")
_COLA_SOLICITANTE = re.compile(
    r"(?:\s+(?:Antecedentes|El objeto|En el envío|bajo los expedientes|en los municipios)\b|\.\s+\d{1,2}\.[-º]?\s|"
    r"\s+X\d{3}\b|,?\s+(?:en )?(?:la )?calle\b|(?:\s+y)?,?\s+como (?:presidente|presidenta|representante|"
    r"administrador|administradora|apoderad[oa]|titular|propietari[oa])\b|"
    r",\s+(?:calificación|a fin de|para la|ubicad[oa]|de forma|que responde|por los motivos|y se ordena|facilitando|"
    r"y cuyo|cuya|objeto de|conforme al|de suspensión|e infraestructura|resolución del|se está|sit[oa]s?|"
    r"en (?=[A-ZÁÉÍÓÚ]))).*$")
# "Áridos X e Hijos, SL, Juan X Y y Hermanos X, SL": la persona en medio de dos empresas
_PERSONA_ENTRE = re.compile(r"(?P<f>\b(?:SL|SA|S\.L\.|S\.A\.|SLU|SAU)),\s+(?P<n>[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+){2,3})"
                            r"(?=\s+y\s+|,\s+)")
_NEGOCIO_CB = re.compile(r"(?i)\b(?:dehesa|finca|reciclad|granja|explotaci|hermanos|hnos|vi[ñn]a|bodega|casa|hostal|bar|"
                         r"restaurante|taller|transporte|construcci|cortijo|huerta|vivero|panader|carnicer|auto|comercial|"
                         r"agr[oíi]|ganad|servicio|instalaci|obras|reformas|electricidad|fontaner)\w*")


def limpiar_solicitante(s: str) -> str | None:
    """Sin colas de texto, sin representantes y sin nombres de persona aunque vayan en una lista de promotores."""
    s = re.sub(r"\s+y$", "", _COLA_SOLICITANTE.sub("", _REPRESENTANTE.sub("", s)).strip(" ,\"")).strip(" ,") or None
    if not s:
        return None
    # "González Costa Santiago y Perez Valle María Ángeles Comunidad de Bienes", "Eugenio Led, CB": personas
    cb = re.fullmatch(r"(.+?),?\s+(?:Comunidad de Bienes|C\.\s?B\.?|CB)", s)
    if cb and not _NEGOCIO_CB.search(cb.group(1)) and all(
            bocyl_parece(p) for p in re.split(r"\s+y\s+|,\s+", cb.group(1))):
        return "un particular"
    if _es_persona(s):  # "Bernardo X Y como presidente de la Junta..." -> tras cortar, queda la persona
        return "un particular"
    return _PERSONA_ENTRE.sub(lambda m: m.group("f") + ", un particular" if _es_persona(m.group("n")) else m.group(0), s)


def bocyl_parece(nombre: str) -> bool:
    from . import bocyl, empresas
    return (bool(re.fullmatch(r"[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+(?:\s+(?:de\s+)?[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+){1,4}", nombre.strip()))
            and not empresas.es_empresa(nombre) and not bocyl.es_organizacion(nombre))


_PROMOVIDO_POR = re.compile(r"\b(?P<v>promovid[oa]s?|solicitad[oa]s?|presentad[oa]s?) por (?!(?:el|la|los|las|un|una|D\.|Don|Doña)\b)"
                            r"(?P<nombre>[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+(?:\s+(?:de\s+(?:la\s+)?|del\s+)?[A-ZÁÉÍÓÚÑ][a-záéíóúñü-]+){2,4})"
                            r"(?=\s*[,.;(]|\s+(?:en|para|y)\b|\s*$)")


def _sin_promotor_persona(titulo: str, categoria: str | None = None) -> str:
    """'promovida por Javier González Hernández, en el término' -> 'promovida por un particular, en el término'."""
    from . import empresas
    from .lugares import municipio_ine

    def cambio(m):
        n = m.group("nombre")
        if (empresas.es_empresa(n) or _PALABRA_EMPRESA.search(n) or municipio_ine(n) or not _es_persona(n)
                or re.match(r"\s*,?\s*(?:S\.?\s?[LA]\b|SLU?\b|SAU?\b)", titulo[m.end():m.end() + 8])):
            return m.group(0)
        quien = "un autónomo" if categoria in ("obra", "menor", "proyecto") else "un particular"
        return f"{m.group('v')} por {quien}"
    return _PROMOVIDO_POR.sub(cambio, titulo)


def sin_personas(adjudicatarias: str) -> str:
    """'ACCIONA SA; Juan Pérez Gómez (Jardinería Pérez)' -> 'ACCIONA SA; un autónomo'."""
    from . import bocyl, empresas  # aquí para no crear importaciones circulares
    partes = []
    for p in adjudicatarias.split(";"):
        p = p.strip()
        if not p:
            continue
        nombre = re.sub(r"\(.*?\)", " ", p).strip()
        if re.fullmatch(r"(?:\d{1,2}[.\s]?\d{3}[.\s]?\d{3}\s?-?\s?[A-Z]|[XYZ][-.]?\d{7}[-.]?[A-Z])", nombre):
            partes.append("un autónomo")  # solo el DNI
            continue
        # "D. Juan X Y y D. Adolfo Z W, Unión Temporal de Empresas": UTE de dos personas (no "Construcciones D. Ogando SL")
        if re.match(r"(?:D\.|Dña\.?|D\.ª|Don|Doña)\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+", nombre):
            partes.append("un autónomo")
            continue
        if (not empresas.es_empresa(p) and not bocyl.es_organizacion(p) and not _OFICIO.search(nombre)
                and (bocyl.parece_persona(nombre) or bocyl._PERSONA.search(p))):
            p = "un autónomo"
        partes.append(p)
    return "; ".join(partes)


# Licitaciones de prueba de las plataformas ("test", "dd", "Exemple obert", "20250528 lots"), siempre de 1 a 1.000 €
_PRUEBA = re.compile(r"(?:test|tests|prova\w*|proves|prueba|pruebas|[a-z]{1,4}|desc|racional|exemple obert|esda portal|"
                     r"acord marc ted|\d{4} catcom|\d{8}\b.{0,40}|(?:directe2|expedient|requeriments|adjudicacio)\b.{0,25})",
                     re.I)


def es_prueba(o: dict) -> bool:
    importe = o.get("importe")
    return (o.get("fuente") in ("estatal", "autonomicas", "menores") and importe is not None and importe < 1500
            and bool(_PRUEBA.fullmatch((o.get("titulo") or "").strip())))


def guardar_obra(con: sqlite3.Connection, o: dict, avisar: bool = True) -> str | None:
    """Inserta o actualiza. Devuelve 'nueva', 'actualizada' o None si no había nada nuevo."""
    if es_prueba(o):
        con.execute("DELETE FROM eventos WHERE obra_id = ?", (o["id"],))
        con.execute("DELETE FROM obras WHERE id = ?", (o["id"],))
        return None
    previa = con.execute("SELECT estado, actualizado, adjudicataria FROM obras WHERE id=?", (o["id"],)).fetchone()
    if previa and previa["actualizado"] and o["actualizado"] and o["actualizado"] <= previa["actualizado"]:
        return None  # ya tenemos esta versión o una más reciente

    # Seguro: nunca guardar como provincia o comunidad algo que no lo es ("España", "COM. DE MADRID"...),
    # porque esas obras se perderían en las búsquedas por zona
    if o.get("provincia") and o["provincia"] not in PROVINCIAS_LISTA:
        o["provincia"] = None
    if o.get("comunidad") and o["comunidad"] not in COMUNIDADES_LISTA:
        o["comunidad"] = None
    # Municipio con el nombre del INE ("Jaen", "Mahón. Baleares", "Concello de Ferrol" -> "Jaén", "Maó", "Ferrol"):
    # así cada pueblo sale una sola vez en filtros y mapa
    if o.get("municipio") and o.get("provincia"):
        from .lugares import nombre_oficial
        o["municipio"] = nombre_oficial(o["municipio"], o["provincia"]) or o["municipio"]
    # "Departamento de economía, competitividad y empleo", "JUNTA DE GOBIERNO LOCAL" -> mayúsculas iniciales
    o["organo"] = nombre_organismo(o.get("organo"))
    # Proyectos privados: sin referencias catastrales ni polígono y parcela (señalan la finca de alguien)
    if o.get("categoria") in ("autorizacion", "licencia", "reforma", "noticia") and o.get("titulo"):
        o["titulo"] = quitar_catastro(o["titulo"])

    # Contratos con el nombre y DNI del autónomo en el título ("con el proveedor JUAN X con NIF 1234...")
    if o.get("titulo"):
        o["titulo"] = quitar_firmantes(quitar_dni(o["titulo"]))
    # Promotor que es una persona ("Henrik Feldmann"), venga de la fuente que venga: nunca su nombre
    if o.get("solicitante") and _es_persona(o["solicitante"]):
        o["solicitante"] = "un particular"
    # "... licencia de actividad para bar-restaurante (Costa Teguise) por Andrés X Y": quien lo pide es un particular
    if o.get("categoria") in ("autorizacion", "licencia", "reforma") and o.get("titulo"):
        o["titulo"] = _sin_particular_final(o["titulo"])
    # Licencias y autorizaciones sin empresa conocida detrás: sin calle ni número (puede ser la casa de alguien)
    if (o.get("categoria") in ("autorizacion", "licencia") and o.get("fuente") not in ("madrid", "prensa")
            and o.get("titulo") and (not o.get("solicitante") or o["solicitante"] in ("un particular", "un autónomo"))
            and not _INFRAESTRUCTURA.search(o["titulo"])):
        o["titulo"] = quitar_direccion(o["titulo"])
    # "... 400 plazas de cerdas, promovida por Javier X Y, en el término..." -> "promovida por un particular"
    if o.get("titulo"):
        o["titulo"] = quitar_piso(_sin_promotor_persona(o["titulo"], o.get("categoria")))
        # "Adaptación vivienda un particular en C/X n.º 26": la casa de alguien, sin dirección
        if re.search(r"\bun particular\b", o["titulo"]) and not _INFRAESTRUCTURA.search(o["titulo"]):
            o["titulo"] = quitar_direccion(o["titulo"])
    # "AGROPECUARIA X SL, representado por Jesús X Y" -> "AGROPECUARIA X SL"
    if o.get("solicitante"):
        o["solicitante"] = limpiar_solicitante(o["solicitante"])

    # Adjudicatarias que son personas (autónomos): nunca su nombre
    if o.get("adjudicataria"):
        o["adjudicataria"] = sin_personas(o["adjudicataria"])

    # Texto normalizado (minúsculas, sin tildes) para buscar rápido por palabras
    o["texto_busqueda"] = texto_de({c: o.get(c) for c in _CAMPOS_TEXTO})
    valores = [o.get(c) for c in CAMPOS]
    if previa is None:
        con.execute(
            f"INSERT INTO obras ({','.join(CAMPOS)}, visto_primera_vez) VALUES ({','.join('?' * len(CAMPOS))}, ?)",
            valores + [ahora()],
        )
        if o.get("estado") not in ("ANUL", "BORRADA"):  # no avisar de algo que ya nace anulado
            _evento(con, o["id"], "nueva", avisar)
        return "nueva"

    con.execute(f"UPDATE obras SET {','.join(c + '=?' for c in CAMPOS[1:])} WHERE id=?", valores[1:] + [o["id"]])
    if o.get("adjudicataria") and not previa["adjudicataria"]:
        _evento(con, o["id"], "adjudicada", avisar)
    elif o.get("estado") == "ANUL" and previa["estado"] != "ANUL":
        _evento(con, o["id"], "anulada", avisar)
    return "actualizada"


def marcar_borrada(con: sqlite3.Connection, obra_id: str, cuando: str | None) -> None:
    con.execute("UPDATE obras SET estado='BORRADA', actualizado=COALESCE(?, actualizado) WHERE id=?", (cuando, obra_id))


def _evento(con, obra_id: str, tipo: str, avisar: bool) -> None:
    if not avisar:  # cargas iniciales e históricas: no hay nada que avisar
        return
    con.execute("INSERT INTO eventos (obra_id, tipo, fecha, notificado) VALUES (?,?,?,?)",
                (obra_id, tipo, ahora(), 0))


def limpiar(con, dias: int = 60) -> int:
    """Borra avisos ya enviados de hace más de `dias` días (la base no crece sin fin)."""
    limite = datetime.now(timezone.utc).timestamp() - dias * 86400
    lim = datetime.fromtimestamp(limite, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    n = con.execute("DELETE FROM eventos WHERE notificado = 1 AND fecha < ?", (lim,)).rowcount
    con.commit()
    return n


def leer_marca(con, fuente: str) -> str | None:
    r = con.execute("SELECT marca FROM fuentes WHERE fuente=?", (fuente,)).fetchone()
    return (r["marca"] or None) if r else None


def guardar_marca(con, fuente: str, marca: str | None, feed_actualizado: str | None) -> None:
    con.execute(
        """INSERT INTO fuentes (fuente, marca, feed_actualizado, ultima_ejecucion) VALUES (?,?,?,?)
           ON CONFLICT(fuente) DO UPDATE SET
             marca = NULLIF(MAX(COALESCE(fuentes.marca, ''), COALESCE(excluded.marca, '')), ''),
             feed_actualizado = COALESCE(excluded.feed_actualizado, fuentes.feed_actualizado),
             ultima_ejecucion = excluded.ultima_ejecucion""",
        (fuente, marca, feed_actualizado, ahora()),
    )
