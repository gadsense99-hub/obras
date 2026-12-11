"""Comprobación de seguridad de la base de datos antes de guardarla.

    python -m obras.comprobar data/obras.db --guardar-conteo   # al descargarla: apunta cuántas obras tiene
    python -m obras.comprobar data/obras.db                    # antes de subirla: falla si está dañada
                                                               # o si ha perdido obras
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

MARGEN = 0.98  # se permite perder como mucho un 2 % (limpiezas); más es señal de un fallo


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ruta")
    ap.add_argument("--guardar-conteo", action="store_true")
    args = ap.parse_args(argv)
    ruta = Path(args.ruta)
    fichero_conteo = ruta.with_name("conteo_previo.txt")

    con = sqlite3.connect(ruta)
    estado = con.execute("PRAGMA integrity_check").fetchone()[0]
    if estado != "ok":
        print(f"ERROR: la base de datos está dañada ({estado}). No se guarda.", file=sys.stderr)
        return 1
    n = con.execute("SELECT COUNT(*) FROM obras").fetchone()[0]
    con.close()

    if args.guardar_conteo:
        fichero_conteo.write_text(str(n))
        print(f"Base correcta: {n} obras.")
        return 0

    if fichero_conteo.exists():
        previo = int(fichero_conteo.read_text().strip() or 0)
        if n < previo * MARGEN:
            print(f"ERROR: la base tenía {previo} obras y ahora {n}. Algo ha ido mal: no se sobrescribe.",
                  file=sys.stderr)
            return 1
        print(f"Base correcta: {previo} → {n} obras.")
    else:
        print(f"Base correcta: {n} obras (primera vez).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
