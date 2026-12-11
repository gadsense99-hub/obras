"""Recolector diario de obras de la Plataforma de Contratación.

Uso:
    python -m obras.recolectar                    # actualización normal (lo que hace GitHub cada día)
    python -m obras.recolectar --paginas 3        # limitar páginas por fuente (pruebas)
    python -m obras.recolectar --mes 202611       # carga histórica de un mes (zip), sin avisos
    python -m obras.recolectar --archivo x.atom   # procesar un fichero ya descargado (pruebas)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone

from . import (boa, boc, bocant, bocm, bocyl, boe, boib, boja, bon, bopa, bopbcn, bopcan, bopgi, bog, bopgr, bopsum, botha, bopse, boptgn, bopv, catalunya, db, docm, doe, dog, dogc, dogv, excluir, madrid, noticias,
               placsp, renovables, zaragoza)

SOLAPE_HORAS = 24          # releer un margen hacia atrás por si llegan entradas con retraso
PAGINAS_PRIMERA_VEZ = 15   # si la base está vacía, cuántas páginas leer como máximo por fuente
DIAS_FEED_PARADO = 3       # avisar si una fuente no se actualiza en estos días
# GitHub corta la recogida a las 3 h y entonces se pierde todo el día (base y web). La Plataforma es muy lenta
# (3-7 min por página): a partir de este momento se deja de leer y lo pendiente queda para la próxima vez.
FIN = None                 # datetime UTC; lo pone main() con --minutos


def _sin_tiempo() -> bool:
    return FIN is not None and datetime.now(timezone.utc) >= FIN


def _menos_horas(marca: str, horas: int) -> str:
    d = datetime.strptime(marca, "%Y-%m-%dT%H:%M:%SZ") - timedelta(hours=horas)
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def procesar_fichero(con, ruta: str, fuente: str, avisar: bool, stats: dict):
    obras, borradas, siguiente, fechas, feed_upd = placsp.leer_pagina(ruta, fuente)
    for o in obras:
        r = db.guardar_obra(con, o, avisar=avisar)
        if r:
            stats[r] += 1
    for ref, cuando in borradas:
        db.marcar_borrada(con, ref, cuando)
    stats["entradas"] += len(fechas)
    con.commit()
    return siguiente, fechas, feed_upd


def recolectar_fuente(con, fuente: str, max_paginas: int | None, tmp: str) -> dict:
    stats = {"nueva": 0, "actualizada": 0, "entradas": 0, "paginas": 0}
    marca = db.leer_marca(con, fuente) or None
    limite = _menos_horas(marca, SOLAPE_HORAS) if marca else None
    tope = max_paginas or (PAGINAS_PRIMERA_VEZ if not marca else 200)
    # La primera vez no se avisa (si no, llegarían cientos de mensajes de golpe).
    avisar = marca is not None

    url = placsp.FEEDS[fuente]
    mas_reciente, feed_upd_primero = marca, None
    enlazado = False
    while url and stats["paginas"] < tope:
        if _sin_tiempo():
            # sin tiempo: lo leído ya está guardado, pero la marca no avanza y mañana se sigue desde ella
            print(f"AVISO: [{fuente}] sin tiempo tras {stats['paginas']} páginas; se seguirá en la próxima recogida",
                  flush=True)
            if stats["paginas"]:
                db.guardar_marca(con, fuente, marca, feed_upd_primero)
                con.commit()
            stats["feed_actualizado"] = feed_upd_primero
            return stats
        print(f"  [{fuente}] página {stats['paginas'] + 1}: {url.rsplit('/', 1)[-1]}", flush=True)
        ruta = os.path.join(tmp, f"{fuente}.atom")
        placsp.descargar(url, ruta)
        url, fechas, feed_upd = procesar_fichero(con, ruta, fuente, avisar, stats)
        stats["paginas"] += 1
        feed_upd_primero = feed_upd_primero or feed_upd
        if fechas:
            mas_reciente = max(mas_reciente or "", max(fechas))
            if limite and min(fechas) < limite:
                enlazado = True
                break  # ya hemos llegado a lo que teníamos leído
    if marca and url and not enlazado:
        # Se ha cortado por el tope sin llegar a lo ya leído (p. ej. la fuente vuelve tras semanas parada):
        # no se avanza la marca, para que el hueco no se pierda en silencio.
        # Se rellena con los ficheros mensuales completos, desde el mes de la marca hasta hoy.
        print(f"  [{fuente}] hueco desde {marca}: se rellena con los ficheros mensuales", flush=True)
        try:
            for mes in _meses_desde(marca):
                s = cargar_mes(con, fuente, mes, tmp, avisar=True)
                for k in ("nueva", "actualizada", "entradas"):
                    stats[k] += s[k]
        except Exception as e:  # noqa: BLE001
            print(f"AVISO: [{fuente}] no se pudo rellenar el hueco desde {marca} ({e}); se reintentará mañana.",
                  flush=True)
            mas_reciente = marca
    db.guardar_marca(con, fuente, mas_reciente, feed_upd_primero)
    con.commit()
    stats["feed_actualizado"] = feed_upd_primero
    return stats


def _meses_desde(fecha: str) -> list[str]:
    """'2026-10-20...' -> ['202610', '202611', '202612'] (hasta el mes actual)."""
    anio, mes = int(fecha[:4]), int(fecha[5:7])
    hoy = datetime.now(timezone.utc)
    meses = []
    while (anio, mes) <= (hoy.year, hoy.month):
        meses.append(f"{anio}{mes:02d}")
        anio, mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)
    return meses


def cargar_mes(con, fuente: str, mes: str, tmp: str, avisar: bool = False) -> dict:
    stats = {"nueva": 0, "actualizada": 0, "entradas": 0, "paginas": 0}
    if mes.lower().endswith(".zip") and os.path.exists(mes):
        ruta_zip = mes  # zip ya descargado
    else:
        url = placsp.ZIP_MENSUAL[fuente].format(mes=mes)
        ruta_zip = os.path.join(tmp, f"{fuente}_{mes}.zip")
        print(f"  [{fuente}] descargando histórico {mes}...", flush=True)
        placsp.descargar(url, ruta_zip, timeout=900)
    ruta = os.path.join(tmp, "pagina.atom")
    mas_reciente = None
    with zipfile.ZipFile(ruta_zip) as z:
        for nombre in sorted(z.namelist()):
            if not nombre.endswith(".atom"):
                continue
            with z.open(nombre) as origen, open(ruta, "wb") as destino:
                shutil.copyfileobj(origen, destino, 1 << 20)
            _, fechas, _ = procesar_fichero(con, ruta, fuente, avisar, stats)
            if fechas:
                mas_reciente = max(mas_reciente or "", max(fechas))
            stats["paginas"] += 1
    # Apuntar hasta dónde se ha leído: la recogida diaria seguirá desde aquí sin dejar huecos
    db.guardar_marca(con, fuente, mas_reciente, None)
    con.commit()
    return stats


def guardar_lista(con, fuente: str, obras: list[dict]) -> dict:
    """Guarda obras de fuentes que no son la Plataforma (Madrid, BOE, BOCYL, prensa)."""
    stats = {"nueva": 0, "actualizada": 0, "entradas": len(obras), "paginas": 1}
    avisar = db.leer_marca(con, fuente) is not None  # la primera carga no avisa
    for o in obras:
        r = db.guardar_obra(con, o, avisar=avisar)
        if r:
            stats[r] += 1
    marca = max((o["actualizado"] for o in obras if o.get("actualizado")), default=None)
    db.guardar_marca(con, fuente, marca, None)
    con.commit()
    return stats


def escribir_estado(con, ruta_db: str, fallidas: list[str], salud: list[str]) -> None:
    """Resumen legible de la última ejecución (data/estado.json). Se guarda en el repositorio cada día:
    así se ve de un vistazo que todo funciona y GitHub no desactiva las tareas por falta de actividad."""
    estado = {
        "ultima_ejecucion": db.ahora(),
        "obras_total": con.execute("SELECT COUNT(*) FROM obras").fetchone()[0],
        "obras_por_tipo": dict(con.execute("SELECT categoria, COUNT(*) FROM obras GROUP BY 1 ORDER BY 1").fetchall()),
        "fuentes": {r["fuente"]: {"ultimo_dato": r["marca"], "fuente_actualizada": r["feed_actualizado"]}
                    for r in con.execute("SELECT * FROM fuentes ORDER BY fuente")},
        "errores_hoy": fallidas,
        "avisos": salud,
    }
    destino = os.path.join(os.path.dirname(os.path.abspath(ruta_db)), "estado.json")
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=2)


NOMBRES_FUENTE = {"estatal": "Plataforma de Contratación (Estado y ayuntamientos)",
                  "autonomicas": "plataformas autonómicas de contratación",
                  "menores": "contratos menores", "madrid": "licencias del Ayuntamiento de Madrid",
                  "boe": "Boletín Oficial del Estado (grandes proyectos privados)",
                  "bocyl": "Boletín Oficial de Castilla y León (proyectos privados)",
                  "boja": "Boletín Oficial de la Junta de Andalucía (proyectos privados)",
                  "bocm": "Boletín Oficial de la Comunidad de Madrid (proyectos y licencias de actividad)",
                  "doe": "Diario Oficial de Extremadura (proyectos privados)",
                  "docm": "Diario Oficial de Castilla-La Mancha (proyectos privados)",
                  "dog": "Diario Oficial de Galicia (proyectos privados)",
                  "boa": "Boletín Oficial de Aragón y boletines de Huesca, Teruel y Zaragoza (proyectos y licencias de actividad)",
                  "boib": "Boletín Oficial de las Illes Balears (proyectos privados y de los ayuntamientos)",
                  "boc": "Boletín Oficial de Canarias (proyectos privados)",
                  "bopv": "Boletín Oficial del País Vasco (proyectos privados y autorizaciones ambientales)",
                  "bocant": "Boletín Oficial de Cantabria (proyectos privados y de los ayuntamientos)",
                  "bopa": "Boletín Oficial del Principado de Asturias (proyectos privados y de los ayuntamientos)",
                  "bon": "Boletín Oficial de Navarra (proyectos privados y de los ayuntamientos)",
                  "dogv": "Diari Oficial de la Generalitat Valenciana (proyectos privados y planes)",
                  "dogc": "Diari Oficial de la Generalitat de Catalunya (proyectos privados y planes)",
                  "bopgi": "Boletín Oficial de la Provincia de Girona (ayuntamientos: proyectos, licencias y planes)",
                  "bopse": "Boletín Oficial de la Provincia de Sevilla (ayuntamientos y Junta: licencias, planes, instalaciones)",
                  "bopco": "Boletín Oficial de la Provincia de Córdoba (ayuntamientos y Diputación: proyectos, licencias, planes)",
                  "bopba": "Boletín Oficial de la Provincia de Badajoz (ayuntamientos: licencias de actividad, planes)",
                  "bopcr": "Boletín Oficial de la Provincia de Ciudad Real (ayuntamientos: licencias de actividad, planes)",
                  "bopo": "Boletín Oficial da Provincia de Pontevedra (concellos: proyectos, licencias y planes)",
                  "bopcs": "Boletín Oficial de la Provincia de Castellón (solo el último boletín de cada día)",
                  "bog": "Boletín Oficial de Gipuzkoa (ayuntamientos, Diputación y Gobierno Vasco)",
                  "botha": "Boletín Oficial del Territorio Histórico de Álava (ayuntamientos, Diputación y Gobierno Vasco)",
                  "bopgr": "Boletín Oficial de la Provincia de Granada (ayuntamientos y Junta: licencias, planes, instalaciones)",
                  "bopcan": "Boletines provinciales de Las Palmas y Santa Cruz de Tenerife (ayuntamientos y cabildos)",
                  "boptgn": "Boletín Oficial de la Provincia de Tarragona (ayuntamientos: proyectos, licencias y planes)",
                  "bopbcn": "Boletín Oficial de la Provincia de Barcelona (ayuntamientos: proyectos, licencias y planes)",
                  "zaragoza": "contratación del Ayuntamiento de Zaragoza",
                  "catalunya": "renovables en tramitación de la Generalitat de Catalunya",
                  "renovables": "renovables en tramitación de Aragón y Navarra",
                  "prensa": "noticias de prensa"}


def dias_desde(marca: str | None, minimo: int = 2, maximo: int = 30) -> int:
    """Días a buscar hacia atrás: desde la última lectura correcta (+1 de margen), entre minimo y maximo."""
    if not marca:
        return maximo
    try:
        d = datetime.strptime(marca, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return maximo
    return max(minimo, min(maximo, (datetime.now(timezone.utc) - d).days + 2))


def avisos_de_salud(con) -> list[str]:
    """Fuentes que llevan días sin publicar o sin poder leerse (para avisar al usuario)."""
    avisos = []
    limite = (datetime.now(timezone.utc) - timedelta(days=DIAS_FEED_PARADO)).strftime("%Y-%m-%dT%H:%M:%SZ")
    for r in con.execute("SELECT fuente, feed_actualizado, ultima_ejecucion FROM fuentes"):
        nombre = NOMBRES_FUENTE.get(r["fuente"], r["fuente"])
        if r["ultima_ejecucion"] and r["ultima_ejecucion"] < limite:
            avisos.append(f"No se ha podido leer la fuente «{nombre}» desde el {r['ultima_ejecucion'][:10]}.")
        elif r["feed_actualizado"] and r["feed_actualizado"] < limite:
            avisos.append(f"La fuente «{nombre}» no publica nada nuevo desde el {r['feed_actualizado'][:10]}.")
    return avisos


# Boletines autonómicos que se leen día a día (todos con DIAS_ATRAS y buscar_todo(dias))
BOLETINES = {"boja": boja, "bocm": bocm, "doe": doe, "docm": docm, "dog": dog, "boa": boa, "boib": boib, "boc": boc,
             "bopv": bopv, "bocant": bocant, "bopa": bopa, "bon": bon, "dogv": dogv, "dogc": dogc, "bopgi": bopgi,
             "bopse": bopse, "bopgr": bopgr, "botha": botha, "bog": bog, **bopsum.LECTORES, "bopcan": bopcan, "boptgn": boptgn, "bopbcn": bopbcn}
OTRAS_FUENTES = ["madrid", "boe", "bocyl", *BOLETINES, "zaragoza", "catalunya", "renovables", "prensa"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Recolector de obras (Plataforma de Contratación, Madrid, prensa)")
    ap.add_argument("--fuente", choices=list(placsp.FEEDS) + OTRAS_FUENTES, action="append",
                    help="fuente a leer (por defecto todas)")
    ap.add_argument("--paginas", type=int, help="máximo de páginas por fuente")
    ap.add_argument("--mes", help="carga histórica de un mes AAAAMM (sin avisos)")
    ap.add_argument("--archivo", help="procesar un fichero .atom local")
    ap.add_argument("--dias", type=int, help="BOE, boletines autonómicos y prensa: días hacia atrás a leer (por defecto, desde la última vez)")
    ap.add_argument("--db", default=str(db.RUTA_DB), help="ruta de la base de datos")
    ap.add_argument("--minutos", type=int, help="dejar de leer pasados estos minutos (lo pendiente, otro día)")
    args = ap.parse_args(argv)
    global FIN
    FIN = datetime.now(timezone.utc) + timedelta(minutes=args.minutos) if args.minutos else None

    con = db.conectar(args.db)
    # La Plataforma, al final: es la lenta y la única que sabe cortar a medias y seguir otro día
    fuentes = args.fuente or (OTRAS_FUENTES + list(placsp.FEEDS))
    errores, fallidas = 0, []
    with tempfile.TemporaryDirectory() as tmp:
        if args.archivo:
            stats = {"nueva": 0, "actualizada": 0, "entradas": 0}
            procesar_fichero(con, args.archivo, fuentes[0], True, stats)
            print(f"{args.archivo}: {stats}")
        else:
            for f in fuentes:
                if _sin_tiempo():
                    print(f"AVISO: [{f}] no leída por falta de tiempo; se leerá en la próxima recogida", flush=True)
                    continue
                try:
                    if f == "madrid":
                        if args.mes:
                            continue
                        s = guardar_lista(con, f, madrid.descargar_todo(tmp))
                    elif f == "boe":
                        if args.mes:
                            continue
                        s = guardar_lista(con, f, boe.buscar_todo(args.dias or dias_desde(db.leer_marca(con, f), 3, 30)))
                    elif f == "bocyl":
                        if args.mes:
                            continue
                        s = guardar_lista(con, f, bocyl.descargar_todo(tmp))
                    elif f in BOLETINES:
                        if args.mes:
                            continue
                        # 1.ª vez: un año; luego, desde la última lectura (con margen)
                        marca = db.leer_marca(con, f)
                        dias = args.dias or (dias_desde(marca, 3, 60) if marca else BOLETINES[f].DIAS_ATRAS)
                        s = guardar_lista(con, f, BOLETINES[f].buscar_todo(dias))
                    elif f == "zaragoza":
                        if args.mes:
                            continue
                        # Lo que ya tiene ficha de la Plataforma (mismo expediente y título) no se repite; y si una
                        # obra de esta fuente aparece después en la Plataforma, se queda solo la de la Plataforma
                        ya = {zaragoza.clave(e, t) for (e, t) in con.execute(
                            "SELECT expediente, titulo FROM obras WHERE fuente IN ('estatal', 'menores', "
                            "'autonomicas') AND provincia = 'Zaragoza'")}
                        for (i, e, t) in con.execute("SELECT id, expediente, titulo FROM obras "
                                                     "WHERE fuente = 'zaragoza'").fetchall():
                            if zaragoza.clave(e, t) in ya:
                                con.execute("DELETE FROM obras WHERE id = ?", (i,))
                                con.execute("DELETE FROM eventos WHERE obra_id = ?", (i,))
                        s = guardar_lista(con, f, zaragoza.buscar_todo(ya))
                    elif f == "catalunya":
                        if args.mes:
                            continue
                        primera = db.leer_marca(con, f) is None
                        todas = catalunya.buscar_todo(primera_carga=primera)
                        s = guardar_lista(con, f, [o for o in todas if o["estado"] in catalunya.ACTIVOS])
                        catalunya.cerrar(con, [o for o in todas if o["estado"] not in catalunya.ACTIVOS])
                    elif f == "renovables":
                        if args.mes:
                            continue
                        conocidos = {r["id"]: (r["municipio"], r["provincia"], r["fecha_publicacion"]) for r in
                                     con.execute("SELECT id, municipio, provincia, fecha_publicacion FROM obras "
                                                 "WHERE fuente = 'renovables'")}
                        primera = db.leer_marca(con, f) is None
                        s = guardar_lista(con, f, renovables.buscar_todo(conocidos, primera_carga=primera))
                    elif f == "prensa":
                        if args.mes:
                            continue
                        nuevas = noticias.buscar_todo(args.dias or dias_desde(db.leer_marca(con, f)))
                        # la misma noticia contada por otros periódicos los días anteriores no se repite
                        anteriores = [t for (t,) in con.execute(
                            "SELECT titulo FROM obras WHERE fuente = 'prensa' AND fecha_publicacion >= ?",
                            ((datetime.now(timezone.utc) - timedelta(days=20)).strftime("%Y-%m-%d"),))]
                        s = guardar_lista(con, f, noticias.quitar_repetidas(nuevas, anteriores))
                    elif args.mes:
                        s = cargar_mes(con, f, args.mes, tmp)
                    else:
                        s = recolectar_fuente(con, f, args.paginas, tmp)
                    print(f"[{f}] {s['paginas']} páginas, {s['entradas']} registros leídos, "
                          f"{s['nueva']} nuevas, {s['actualizada']} actualizadas")
                except Exception as e:  # una fuente caída no debe tumbar la otra
                    errores += 1
                    fallidas.append(f"{f}: {e}")
                    print(f"[{f}] ERROR: {e}", file=sys.stderr)

    db.limpiar(con)
    retiradas = excluir.aplicar(con)  # peticiones de borrado (excluir.txt)
    if retiradas:
        print(f"Datos retirados a petición de los interesados: {retiradas} fichas.")
    total = con.execute("SELECT COUNT(*) FROM obras").fetchone()[0]
    pend = con.execute("SELECT COUNT(*) FROM eventos WHERE notificado=0").fetchone()[0]
    print(f"Total en la base: {total} obras. Avisos pendientes: {pend}.")
    salud = avisos_de_salud(con)
    for a in salud:
        print("AVISO:", a)
    if not args.archivo:
        escribir_estado(con, args.db, fallidas, salud)
    con.close()
    if args.mes:
        return 1 if errores else 0  # carga histórica: cualquier fallo debe verse
    return 1 if errores == len(fuentes) and not args.archivo else 0


if __name__ == "__main__":
    sys.exit(main())
