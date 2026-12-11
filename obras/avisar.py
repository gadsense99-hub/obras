"""Manda por Telegram las obras nuevas / adjudicadas que encajan con los filtros de cada usuario.

Uso:  python -m obras.avisar      (se ejecuta justo después del recolector)
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone

from . import consultas, db, telegram
from .bot import RUTA_BOT_DB, _guardar_estado, _leer_estado, conectar_bot, permitidos
from .recolectar import avisos_de_salud
from .texto import esc

MAX_FICHAS = 40  # por persona y día; el resto se resume


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Enviar avisos de obras por Telegram")
    ap.add_argument("--db", default=str(db.RUTA_DB))
    ap.add_argument("--bot-db", default=str(RUTA_BOT_DB))
    args = ap.parse_args(argv)

    co, cb = db.conectar(args.db), conectar_bot(args.bot_db)
    if not telegram.token():
        print("Sin TELEGRAM_TOKEN: no se envían avisos (quedan pendientes).")
        return 0

    pendientes = co.execute(
        """SELECT e.n, e.tipo AS evento, o.* FROM eventos e JOIN obras o ON o.id = e.obra_id
           WHERE e.notificado = 0 ORDER BY e.tipo DESC, o.importe DESC""").fetchall()
    # Los chats autorizados reciben avisos aunque aún no hayan escrito al bot (con los filtros por defecto)
    for chat in permitidos():
        if chat.lstrip("-").isdigit():
            cb.execute("INSERT OR IGNORE INTO suscriptores (chat_id, alta) VALUES (?,?)", (int(chat), db.ahora()))
    cb.commit()
    suscriptores = cb.execute("SELECT * FROM suscriptores WHERE activo = 1").fetchall()
    print(f"Avisos pendientes: {len(pendientes)}. Personas suscritas: {len(suscriptores)}.")

    # Una obra puede tener dos avisos pendientes (aparece y se adjudica el mismo día): se manda una vez,
    # con la información más reciente (la adjudicación)
    por_obra = {}
    for o in pendientes:
        if o["evento"] not in ("nueva", "adjudicada"):
            continue
        previo = por_obra.get(o["id"])
        if previo is None or o["evento"] == "adjudicada":
            por_obra[o["id"]] = o

    salud = avisos_de_salud(co)
    autorizados = permitidos()
    orden_cat = {c: i for i, c in enumerate(consultas.CATEGORIAS)}
    ultimo_evento = max((o["n"] for o in pendientes), default=0)
    todo_enviado = True
    for s in suscriptores:
        if str(s["chat_id"]) not in autorizados:
            continue  # ya no está autorizado: no se le manda nada
        # Si ayer el envío falló para otra persona, los avisos siguen pendientes: quien ya los recibió
        # no debe recibirlos dos veces
        ya_recibido = int(_leer_estado(cb, f"recibido:{s['chat_id']}", "0"))
        elegidas = [o for o in por_obra.values()
                    if o["n"] > ya_recibido and (o["evento"] == "nueva" or s["adjudicadas"])
                    and consultas.encaja(o, s)]
        # Primero lo más útil: obras en plazo de presentar ofertas, luego por tipo e importe
        elegidas.sort(key=lambda o: (o["evento"] != "nueva", o["estado"] != "PUB",
                                     orden_cat.get(o["categoria"], 9), -(o["importe"] or 0)))
        if elegidas:
            nuevas = sum(1 for o in elegidas if o["evento"] == "nueva")
            adjud = len(elegidas) - nuevas
            bloques = [consultas.ficha(o, o["evento"]) for o in elegidas[:MAX_FICHAS]]
            resto = len(elegidas) - MAX_FICHAS
            if resto > 0:
                bloques.append(f"<i>…y {resto} más. Para recibir solo lo que te interesa, elige tus provincias con "
                               f"/zonas y un presupuesto mínimo con /minimo. También puedes buscarlas escribiéndome "
                               f"(por ejemplo, <b>obras de ayer en Sevilla</b>).</i>")
            partes = []
            if nuevas:
                partes.append(f"{nuevas} novedad{'es' if nuevas != 1 else ''}")
            if adjud:
                partes.append(f"{adjud} adjudicaci{'ones' if adjud != 1 else 'ón'}")
            ok = telegram.enviar_bloques(s["chat_id"], bloques, cabecera=f"🔔 <b>Hoy: {' y '.join(partes)}</b>")
            todo_enviado = todo_enviado and ok
            print(f"  {s['chat_id']}: {len(elegidas)} avisos{'' if ok else ' (FALLO al enviar)'}")
        else:
            ok = True
        if ok:
            _guardar_estado(cb, f"recibido:{s['chat_id']}", max(ultimo_evento, ya_recibido))
            cb.commit()

        # Avisos de que una fuente lleva días sin datos (como mucho uno por semana y fuente)
        for texto in salud:
            clave = f"salud:{s['chat_id']}:{texto}"
            ultimo = _leer_estado(cb, clave)
            hace_semana = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
            if not ultimo or ultimo < hace_semana:
                if telegram.enviar(s["chat_id"], f"⚠️ {esc(texto)}\nSuele ser un fallo temporal de la fuente; "
                                                 "cuando vuelva, se recupera lo pendiente automáticamente."):
                    _guardar_estado(cb, clave, db.ahora())
    cb.commit()

    if not todo_enviado:
        print("Algún envío ha fallado: los avisos quedan pendientes y se reintentarán en la próxima ejecución.")
        return 0
    co.execute("UPDATE eventos SET notificado = 1 WHERE notificado = 0 AND n <= ?",
               (max((o["n"] for o in pendientes), default=0),))
    co.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
