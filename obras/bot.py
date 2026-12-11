"""Bot de Telegram: responde a preguntas y guarda los filtros de aviso de cada usuario.

Uso:
    python -m obras.bot                 # contesta los mensajes pendientes y termina
    python -m obras.bot --escuchar 10   # se queda escuchando 10 minutos (pruebas en local)
"""
from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

from . import consultas, db, empresas, fases, telegram
from .texto import (COMUNIDADES_LISTA, PROVINCIAS_LISTA, esc, euros, interpretar, leer_importe, norm,
                    reconocer_zona, _zona_parecida)

RUTA_BOT_DB = Path(__file__).resolve().parents[1] / "data" / "bot.db"

ESQUEMA = """
CREATE TABLE IF NOT EXISTS suscriptores (
    chat_id INTEGER PRIMARY KEY,
    nombre TEXT,
    activo INTEGER NOT NULL DEFAULT 1,
    zonas TEXT DEFAULT '',            -- provincias o comunidades separadas por comas ('' = toda España)
    importe_min REAL DEFAULT 0,
    categorias TEXT DEFAULT 'obra,proyecto,licencia,autorizacion,noticia',
    adjudicadas INTEGER NOT NULL DEFAULT 1,  -- avisar también cuando se adjudica una obra
    alta TEXT
);
CREATE TABLE IF NOT EXISTS estado (clave TEXT PRIMARY KEY, valor TEXT);
"""

AYUDA = """<b>Buscador de obras</b> 🏗️

Escríbeme lo que buscas con tus palabras, por ejemplo:
• <i>hoteles en Málaga este año</i>
• <i>obras en Zaragoza por menos de 200k</i>
• <i>colegios adjudicados en noviembre en Sevilla</i>
• <i>licencias en Madrid este mes</i>
• <i>noticias de residencias en Valencia</i>
• <i>obras ganadas por Ferrovial</i>
• <i>autorizaciones en Burgos</i> (proyectos privados de los boletines oficiales)
• <i>plantas solares de más de 50 MW en Aragón</i> · <i>naves en Valladolid</i> · <i>talleres en Getafe</i>
• <i>asfaltado en Talavera desde marzo</i> (también entiende pueblos y ciudades)
• <i>las que cierran esta semana en Murcia</i> · <i>las más grandes en Andalucía</i>
• <i>de medio millón para arriba en Galicia los últimos tres meses</i>
• <i>obras en ejecución en Zaragoza</i> · <i>naves en proyecto en Huesca</i> · <i>a punto de empezar en Teruel</i> (por fase)

<b>Qué tipos de obra hay</b>
🏗️ Licitaciones públicas de obra (toda España)
🔧 Contratos menores de obra pública (menos de 40.000 €)
📐 Proyectos y direcciones de obra (anuncian obras futuras)
🏢 Licencias de obra privada concedidas (de momento solo Madrid capital; las que se piden en otros sitios salen en ⚡)
🔨 Reformas privadas declaradas (de momento solo Madrid capital)
⚡ Proyectos privados en trámite: BOE, boletines de Castilla y León, Castilla-La Mancha, Andalucía, Extremadura, Galicia, Aragón y Comunidad de Madrid (estos dos, con licencias de actividad) y registros de renovables de Cataluña, Aragón y Navarra (plantas solares, eólicos, naves, talleres, granjas, industria…)
📰 Noticias de proyectos privados en prensa (toda España; son pistas, hay que confirmarlas)

<b>Avisos diarios</b> (cada mañana te mando lo nuevo que encaje):
/zonas Málaga, Sevilla — provincias o comunidades (/zonas todas = toda España)
/minimo 100000 — presupuesto mínimo en euros (0 = sin mínimo)
/tipos — qué tipos quieres recibir
/adjudicaciones si · no — avisar cuando se adjudica una obra (y a quién)
/filtros — ver tus filtros
/pausa · /reanudar — parar o volver a recibir avisos

<b>Otras órdenes</b>
/nuevas — lo último que encaja con tus filtros
/empresa Nombre o NIF — ficha de una empresa: obras que ha ganado o promueve, dónde trabaja, quién la contrata (con su contacto), cuántas tiene en marcha y enlaces para buscar su web y sus datos del Registro Mercantil
/ayuda — este mensaje"""

AYUDA_TIPOS = """Dime qué tipos quieres recibir en los avisos (puedes poner varios):
<code>/tipos obras proyectos licencias autorizaciones noticias</code>

• <b>obras</b> — licitaciones públicas de obra
• <b>menores</b> — contratos menores de obra pública (muchos al día)
• <b>proyectos</b> — redacción de proyectos y direcciones de obra
• <b>licencias</b> — licencias de obra privada (Madrid)
• <b>reformas</b> — reformas privadas declaradas (Madrid; muchas al día)
• <b>autorizaciones</b> — proyectos privados en trámite en boletines oficiales (energía, naves, granjas…)
• <b>noticias</b> — proyectos privados en prensa
• <b>publicas</b> = obras + menores + proyectos · <b>privadas</b> = licencias + reformas + autorizaciones + noticias · <b>todo</b>"""

_TIPOS_PALABRA = {
    "obras": ["obra"], "obra": ["obra"], "licitaciones": ["obra"], "menores": ["menor"], "menor": ["menor"],
    "proyectos": ["proyecto"], "proyecto": ["proyecto"], "licencias": ["licencia"], "licencia": ["licencia"],
    "reformas": ["reforma"], "reforma": ["reforma"], "noticias": ["noticia"], "noticia": ["noticia"],
    "prensa": ["noticia"], "autorizaciones": ["autorizacion"], "autorizacion": ["autorizacion"],
    "boe": ["autorizacion"], "energia": ["autorizacion"], "renovables": ["autorizacion"],
    "publicas": ["obra", "menor", "proyecto"], "privadas": ["licencia", "reforma", "autorizacion", "noticia"],
    "todo": list(consultas.CATEGORIAS), "todos": list(consultas.CATEGORIAS), "todas": list(consultas.CATEGORIAS),
}


def leer_tipos(texto: str) -> list[str]:
    """'/tipos obras y licencias' -> ['obra', 'licencia'] (en el orden de CATEGORIAS)."""
    elegidas = set()
    for palabra in re.findall(r"[a-zñ]+", norm(texto)):
        elegidas.update(_TIPOS_PALABRA.get(palabra, []))
    return [c for c in consultas.CATEGORIAS if c in elegidas]


def conectar_bot(ruta=RUTA_BOT_DB) -> sqlite3.Connection:
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta)
    con.row_factory = sqlite3.Row
    con.executescript(ESQUEMA)
    return con


def _leer_estado(con, clave, defecto=None):
    r = con.execute("SELECT valor FROM estado WHERE clave=?", (clave,)).fetchone()
    return r["valor"] if r else defecto


def _guardar_estado(con, clave, valor):
    con.execute("INSERT INTO estado VALUES (?,?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor",
                (clave, str(valor)))


def permitidos() -> set[str]:
    """Números de chat autorizados (secreto TELEGRAM_PERMITIDOS, separados por comas)."""
    # Admite comas, espacios, punto y coma o saltos de línea entre números (los grupos empiezan por "-")
    return set(re.findall(r"-?\d+", os.environ.get("TELEGRAM_PERMITIDOS", "")))


_ES_SALUDO = re.compile(r"\W*(?:hola|buenas|buenos dias|buenas tardes|buenas noches|hey|hello|hi|ey|que tal|saludos)"
                        r"(?:\W+(?:bot|amigo|amiga|majo|maja|crack|tio|tia|jefe|de nuevo|otra vez|que tal|como estas|buenas|buenos dias))*\W*")
_CORTESIA = (r"(?:(?:muchas |mil )?gracias(?: por (?:todo|la ayuda|tu ayuda|la informacion))?|ok|okey|okay|vale|perfecto|genial|estupendo|de acuerdo|entendido|guay|"
             r"bien|muy bien|bueno|listo|hecho|de nada|👍|🙏|👌)")
_APELATIVO = r"(?:bot|amigo|amiga|majo|maja|crack|tio|tia|hombre|jefe|jefa|campeon|maquina|colega|figura)"
_ES_CORTESIA = re.compile(rf"\W*{_CORTESIA}(?:\W+{_CORTESIA})*(?:\W+{_APELATIVO})?\W*")
_ES_AYUDA = re.compile(r"\W*(?:ayuda|ayudame|help|menu|comandos|ordenes|instrucciones|opciones|"
                       r"(?:que|como) (?:puedo|puedes|se puede|sabes) (?:hacer|buscar|preguntar)(?: contigo)?|"
                       r"como (?:funciona|funcionas|se usa|te uso|va esto|te pregunto)|que haces|para que sirves|"
                       r"que eres|quien eres|no se que (?:poner|escribir|buscar))\W*")
_ES_NOVEDADES = re.compile(r"\W*(?:que hay (?:de )?nuevo(?: hoy)?|que hay hoy|novedades|ultimas novedades|lo ultimo|"
                           r"algo nuevo|hay algo nuevo|hay novedades|que ha salido(?: hoy)?)\W*")


def permitido(chat_id: int) -> bool:
    """El bot es privado: solo contesta a los chats del secreto TELEGRAM_PERMITIDOS."""
    return str(chat_id) in permitidos()


def _describir_filtros(s) -> str:
    zonas = s["zonas"] or "toda España"
    cats = [c for c in (s["categorias"] or consultas.CATEGORIAS_POR_DEFECTO).split(",") if c in consultas.CATEGORIAS]
    tipos = "\n".join(f"   {consultas.CATEGORIAS[c][0]} {consultas.CATEGORIAS[c][2]}" for c in cats) or "   (ninguno)"
    return (f"<b>Tus avisos</b> {'✅ activos' if s['activo'] else '⏸️ en pausa'}\n"
            f"📍 Zonas: {esc(zonas.replace(',', ', '))}\n"
            f"💶 Mínimo: {euros(s['importe_min']) if s['importe_min'] else 'sin mínimo'}"
            f"{' (lo que no tiene importe publicado se avisa igual)' if s['importe_min'] else ''}\n"
            f"🏗️ Tipos:\n{tipos}\n"
            f"🏆 Avisar adjudicaciones: {'sí' if s['adjudicadas'] else 'no'}")


def _lista_resultados(filas, total, cabecera) -> list[str]:
    if not filas:
        return [f"{cabecera}\n\nNo he encontrado nada con eso. Prueba con otras palabras, una zona más amplia "
                "o sin fechas (las licencias de Madrid se publican con unas semanas de retraso)."]
    bloques = [consultas.ficha(o) for o in filas]
    pie = f"<i>Mostrando {len(filas)} de {total}.</i>" if total > len(filas) else ""
    return [cabecera] + bloques + ([pie] if pie else [])


def responder(cb, co, chat_id: int, nombre: str, texto: str) -> list[str]:
    """Devuelve la lista de bloques de respuesta (se agrupan en mensajes al enviar)."""
    texto = (texto or "").strip()
    if not texto:
        return []
    if not permitido(chat_id):
        return ["🔒 Este bot es privado.\n\nTu número de chat es <code>{}</code>. Si eres el dueño, añádelo en GitHub: "
                "<i>Settings → Secrets and variables → Actions → TELEGRAM_PERMITIDOS</i> (si hay varios, "
                "sepáralos con comas).".format(chat_id)]

    s = cb.execute("SELECT * FROM suscriptores WHERE chat_id=?", (chat_id,)).fetchone()
    if s is None:
        cb.execute("INSERT INTO suscriptores (chat_id, alta) VALUES (?,?)", (chat_id, db.ahora()))
        cb.commit()
        s = cb.execute("SELECT * FROM suscriptores WHERE chat_id=?", (chat_id,)).fetchone()
        if not texto.startswith("/"):
            saludo = ["¡Hola! Ya estás dado de alta: cada mañana te llegarán las obras nuevas. 👋"]
            t0 = norm(texto)
            if _ES_SALUDO.fullmatch(t0) or _ES_CORTESIA.fullmatch(t0) or _ES_AYUDA.fullmatch(t0):
                return saludo + [AYUDA]
            return saludo + responder(cb, co, chat_id, nombre, texto)  # y contestar a lo que ha preguntado
    if not texto.startswith("/"):
        t0 = norm(texto)
        if _ES_SALUDO.fullmatch(t0):
            return ["¡Hola! 👋 Dime qué obras buscas, por ejemplo <i>obras en Zaragoza por menos de 200k</i>. "
                    "Escribe /ayuda para ver todo lo que sé hacer."]
        if _ES_CORTESIA.fullmatch(t0):
            return ["¡A mandar! 👍 Cuando quieras, pregúntame otra cosa."
                    if "gracias" not in t0 else "¡De nada! 😊 Aquí estoy para lo que necesites."]
        if _ES_AYUDA.fullmatch(t0):
            texto = "/ayuda"
        elif _ES_NOVEDADES.fullmatch(t0):
            texto = "/nuevas"

    orden, _, resto = texto.partition(" ")
    orden = orden.split("@")[0].lower() if orden.startswith("/") else ""
    resto = resto.strip()

    def actualizar(campo, valor):
        cb.execute(f"UPDATE suscriptores SET {campo}=? WHERE chat_id=?", (valor, chat_id))
        cb.commit()
        return cb.execute("SELECT * FROM suscriptores WHERE chat_id=?", (chat_id,)).fetchone()

    if orden in ("/start", "/ayuda", "/help"):
        return [AYUDA]
    if orden == "/filtros":
        return [_describir_filtros(s)]
    if orden == "/pausa":
        return [_describir_filtros(actualizar("activo", 0))]
    if orden == "/reanudar":
        return [_describir_filtros(actualizar("activo", 1))]
    if orden == "/zonas":
        if not resto:
            return ["Dime las zonas separadas por comas, por ejemplo: <code>/zonas Málaga, Sevilla, Cataluña</code>\n"
                    "Para toda España: <code>/zonas todas</code>"]
        if norm(resto) in ("todas", "todo", "espana", "toda espana"):
            return [_describir_filtros(actualizar("zonas", ""))]
        buenas, malas, corregidas = [], [], []
        for trozo in re.split(r"[,;\n]", resto):
            if not trozo.strip():
                continue
            z = reconocer_zona(trozo)
            if z:
                buenas.append(z[1])
                continue
            # "Málaga y Sevilla" (pero sin romper "Castilla y León")
            for sub in re.split(r"\s+y\s+", trozo):
                zz = reconocer_zona(sub)
                if not zz:  # falta de ortografía: 'Zaragosa' -> Zaragoza (se le dice cómo se ha entendido)
                    zz = _zona_parecida(re.sub(r"\s+", " ", norm(sub).replace("-", " ")).strip())
                    if zz:
                        corregidas.append(f"«{esc(sub.strip())}» como {esc(zz[1])}")
                (buenas.append(zz[1]) if zz else malas.append(sub.strip()))
        resp = []
        if corregidas:
            resp.append("He entendido " + ", ".join(corregidas) + ".")
        if buenas:
            resp.append(_describir_filtros(actualizar("zonas", ",".join(dict.fromkeys(buenas)))))
        if malas:
            resp.append(f"No reconozco: {esc(', '.join(malas))}. Usa nombres de provincia o comunidad.")
        return resp
    if orden == "/minimo":
        n = leer_importe(resto)
        if n is None:
            return ["Escribe el importe en euros, por ejemplo: <code>/minimo 100000</code>, "
                    "<code>/minimo 200k</code> o <code>/minimo 1,5 millones</code> (0 = sin mínimo)"]
        return [_describir_filtros(actualizar("importe_min", n))]
    if orden == "/tipos":
        cats = leer_tipos(resto)
        if not cats:
            return [AYUDA_TIPOS]
        return [_describir_filtros(actualizar("categorias", ",".join(cats)))]
    if orden == "/adjudicaciones":
        v = {"si": 1, "sí": 1, "no": 0}.get(norm(resto))
        if v is None:
            return ["Escribe <code>/adjudicaciones si</code> o <code>/adjudicaciones no</code>"]
        return [_describir_filtros(actualizar("adjudicadas", v))]
    if orden == "/nuevas":
        f = {"provincias": [], "comunidades": [], "palabras": []}
        for z in (s["zonas"] or "").split(","):
            if z in PROVINCIAS_LISTA:
                f["provincias"].append(z)
            elif z in COMUNIDADES_LISTA:
                f["comunidades"].append(z)
        if s["importe_min"]:
            f["importe_min"] = s["importe_min"]
            f["incluir_sin_importe"] = True  # igual que los avisos
        f["categorias"] = (s["categorias"] or consultas.CATEGORIAS_POR_DEFECTO).split(",")
        filas, total = consultas.buscar(co, f, limite=10)
        return _lista_resultados(filas, total, "<b>Últimas obras con tus filtros</b>")
    if orden == "/empresa":
        if len(resto.strip()) < 3:
            return ["Escribe el nombre o el NIF de la empresa, por ejemplo: <code>/empresa Ferrovial</code>"]
        cand = empresas.candidatas(co, resto.strip())
        if not cand:
            return [f"No encuentro ninguna empresa «{esc(resto.strip())}» entre las que han ganado obras públicas "
                    "o promueven proyectos. Prueba con otra parte del nombre o con su NIF."]
        # Una sola, o una que destaca mucho sobre las demás: su ficha directamente
        if len(cand) == 1 or cand[0]["n"] >= 5 * cand[1]["n"]:
            return [empresas.ficha(co, cand[0])]
        lineas = [f"He encontrado varias empresas con «{esc(resto.strip())}». Toca la que buscas:"]
        lineas += [f"• {esc(c['nombre'])}" + (f" (NIF {c['nif']})" if c["nif"] else "") + f" — {c['n']} {'obra' if c['n'] == 1 else 'obras'}\n"
                   f"   {c['orden']}" for c in cand]
        return ["\n".join(lineas)]
    if orden.startswith("/e_"):
        emp = empresas.resolver(co, orden)
        if not emp:
            return ["No encuentro esa empresa. Búscala por su nombre: <code>/empresa Nombre</code>"]
        return [empresas.ficha(co, emp)]
    if orden:
        return ["No conozco esa orden. Escribe /ayuda para ver lo que sé hacer."]

    # Texto libre: búsqueda
    f = interpretar(texto)
    if not f.get("categorias"):
        # Las reformas pequeñas de Madrid son decenas de miles: solo salen si se piden expresamente
        f["categorias_por_defecto"] = True
        f["categorias"] = [c for c in consultas.CATEGORIAS if c != "reforma"]
    # Solo una cantidad ("200k", "dos millones y medio"): no se sabe si es mínimo o máximo
    cifras = [p for p in f["palabras"] if re.fullmatch(r"[\d.,]+(?:k|m|mil|millon(?:es)?|euros?|€)?", p)]
    nada_mas = not any(v for k, v in f.items() if k not in ("categorias", "categorias_por_defecto", "palabras"))
    cantidad = leer_importe(cifras[0]) if cifras else (leer_importe(texto) if nada_mas and not f["palabras"] else None)
    if cantidad and cantidad >= 1000 and len(cifras) == len(f["palabras"]) and not f.get("importe_min") \
            and not f.get("importe_max"):
        c = esc(euros(cantidad))
        return [f"¿Buscas obras de <b>más</b> o de <b>menos</b> de {c}? Escríbelo así, por ejemplo: "
                f"<i>más de {c} en Sevilla</i> o <i>menos de {c}</i>."]
    # Nada reconocible (ni siquiera un tipo, como "licitaciones" o "noticias", que vale para ver las últimas)
    if f.get("categorias_por_defecto") and not any(
            v for k, v in f.items() if k not in ("categorias", "categorias_por_defecto")) and \
            not re.search(r"\b(?:obras?|licitacion(?:es)?)\b", norm(texto)):  # "obras en marcha" = lo último
        return ["No he entendido qué buscas. Prueba con algo como <i>hoteles en Málaga este año</i> "
                "o <i>obras en Zaragoza por menos de 200k</i>."]
    filas, total = consultas.buscar(co, f, limite=8)
    return _lista_resultados(filas, total, f"🔎 {esc(_resumen(f))}: <b>{total}</b> resultados")


def _resumen(f: dict) -> str:
    """Cómo ha entendido el bot la pregunta, para que el usuario lo vea."""
    def fecha(x):
        a, m, d = x.split("-")
        return f"{d}/{m}/{a}"
    cats = [] if f.get("categorias_por_defecto") else (f.get("categorias") or [])
    q = [" + ".join(consultas.CATEGORIAS[c][2] for c in cats if c in consultas.CATEGORIAS) or "obras"]
    if f["palabras"]:
        q.append("«" + " ".join(f["palabras"]) + "»")
    lugares = list(dict.fromkeys(m["isla"] for m in f.get("municipios", []) if m.get("isla")))  # "en Lanzarote"
    lugares += [f"{m['nombre']} ({m['provincia']})" if m["nombre"] != m["provincia"] else f"{m['nombre']} ciudad"
                for m in f.get("municipios", []) if not m.get("isla")] + f["provincias"] + f["comunidades"]
    if lugares:
        q.append("en " + ", ".join(lugares))
    if f.get("importe_min") and f.get("importe_max"):
        q.append(f"entre {euros(f['importe_min'])} y {euros(f['importe_max'])}")
    elif f.get("importe_min"):
        q.append(f"de más de {euros(f['importe_min'])}")
    elif f.get("importe_max"):
        q.append(f"de menos de {euros(f['importe_max'])}")
    mw = lambda v: f"{v:g}".replace(".", ",") + " MW"  # noqa: E731
    if f.get("potencia_min") and f.get("potencia_max"):
        q.append(f"de {mw(f['potencia_min'])} a {mw(f['potencia_max'])} de potencia")
    elif f.get("potencia_min"):
        q.append(f"de {mw(f['potencia_min'])} o más de potencia")
    elif f.get("potencia_max"):
        q.append(f"de {mw(f['potencia_max'])} o menos de potencia")
    if f.get("desde") and f.get("hasta"):
        q.append(f"del {fecha(f['desde'])} al {fecha(f['hasta'])}")
    elif f.get("desde"):
        q.append(f"desde el {fecha(f['desde'])}")
    elif f.get("hasta"):
        q.append(f"hasta el {fecha(f['hasta'])}")
    if f.get("empresa"):
        q.append(f"de la empresa «{f['empresa']}»")
    elif f.get("adjudicadas"):
        q.append("adjudicadas")
    if f.get("sin_adjudicar"):
        q.append("sin adjudicar")
    if f.get("abiertas"):
        q.append("en plazo de ofertas")
    if f.get("fases"):
        q.append("(" + " o ".join(fases.FASES[x][1].lower() for x in f["fases"]) + ")")
    if f.get("orden") == "importe":
        q.append("(las más grandes primero)")
    elif f.get("orden") == "importe_asc":
        q.append("(las más baratas primero)")
    elif f.get("orden") == "plazo":
        q.append(f"que cierran hasta el {fecha(f['plazo_hasta'])}" if f.get("plazo_hasta")
                 else "(las que cierran antes, primero)")
    texto = " ".join(q)
    if f.get("corregido"):  # que se vea que ha corregido una falta, por si no era eso
        texto += " · entendí " + ", ".join(f"«{escrito}» como {bueno}" for escrito, bueno in f["corregido"])
    return texto


def procesar_pendientes(cb, co, espera: int = 0) -> int:
    """Lee los mensajes nuevos de Telegram y los contesta. Devuelve cuántos ha procesado."""
    offset = int(_leer_estado(cb, "offset", "0"))
    r = telegram.llamar("getUpdates", espera_http=espera + 30, offset=offset, timeout=espera)
    n = 0
    if not r.get("ok", True):
        raise RuntimeError(f"Telegram no acepta la consulta: {r.get('description')}")
    for u in r.get("result", []):
        m = u.get("message") or u.get("edited_message")
        if m and "text" in m:
            chat = m["chat"]["id"]
            nombre = m["chat"].get("first_name") or m["chat"].get("title") or ""
            try:
                bloques = responder(cb, co, chat, nombre, m["text"])
            except Exception as e:
                print(f"  error respondiendo: {e}", file=sys.stderr)
                bloques = ["Ha habido un error al buscar. Inténtalo de nuevo en un rato."]
            if bloques and not telegram.enviar_bloques(chat, bloques):
                # Telegram no ha aceptado la respuesta (red caída): no dar el mensaje por leído, se reintenta luego
                cb.commit()
                raise RuntimeError("no se pudo enviar la respuesta")
            n += 1
        offset = max(offset, u["update_id"] + 1)
        _guardar_estado(cb, "offset", offset)
        cb.commit()
    _guardar_estado(cb, "offset", offset)
    cb.commit()
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Bot de Telegram del buscador de obras")
    ap.add_argument("--escuchar", type=float, default=0, help="minutos que se queda escuchando")
    ap.add_argument("--db", default=str(db.RUTA_DB))
    ap.add_argument("--bot-db", default=str(RUTA_BOT_DB))
    args = ap.parse_args(argv)
    if not telegram.token():
        print("Falta TELEGRAM_TOKEN", file=sys.stderr)
        return 1
    co, cb = db.conectar(args.db), conectar_bot(args.bot_db)
    fin = time.time() + args.escuchar * 60
    total, fallos = 0, 0
    while True:
        espera = min(50, max(0, int(fin - time.time())))
        try:
            total += procesar_pendientes(cb, co, espera=espera)
            fallos = 0
        except Exception as e:  # corte de red o Telegram caído: esperar y reintentar
            fallos += 1
            print(f"  aviso: no se pudo hablar con Telegram ({e}); reintento", file=sys.stderr)
            if time.time() >= fin and fallos >= 3:
                print(f"Mensajes contestados: {total}. Telegram no responde; se reintentará en la próxima ejecución.")
                return 0
            time.sleep(min(60, 10 * fallos))
            continue
        if time.time() >= fin:
            break
    print(f"Mensajes contestados: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
