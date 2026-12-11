"""Derecho de oposición y borrado: retira de la base los datos que alguien ha pedido quitar.

Se edita el fichero `excluir.txt` (en la raíz del repositorio, se puede hacer desde la web de GitHub):
una línea por petición. En cada recogida diaria se aplica a toda la base.

    # comentario
    Juan Pérez García          -> nombre de una persona o empresa: se borra como adjudicataria o promotora
    B12345678                  -> NIF: igual
    prensa:1a2b3c4d5e6f7a8b     -> identificador exacto de una ficha: se borra la ficha entera
"""
from __future__ import annotations

from pathlib import Path

from .texto import norm

RUTA = Path(__file__).resolve().parents[1] / "excluir.txt"
RETIRADO = "(dato retirado a petición del interesado)"


def leer(ruta: Path | str = RUTA) -> list[str]:
    p = Path(ruta)
    if not p.exists():
        return []
    entradas = []
    for linea in p.read_text(encoding="utf-8-sig").splitlines():
        linea = linea.split("#", 1)[0].strip() if not linea.lstrip().startswith("#") else ""
        if len(linea) >= 4:  # nada demasiado corto, que borraría de más
            entradas.append(linea)
    return entradas


def aplicar(con, ruta: Path | str = RUTA) -> int:
    """Aplica las peticiones a la base. Devuelve cuántas fichas se han tocado."""
    con.create_function("norm", 1, norm, deterministic=True)
    tocadas = 0
    for e in leer(ruta):
        if ":" in e and " " not in e:  # identificador de ficha
            tocadas += con.execute("DELETE FROM obras WHERE id = ?", (e,)).rowcount
            con.execute("DELETE FROM eventos WHERE obra_id = ?", (e,))
            continue
        patron = f"%{norm(e)}%"
        nif = e.upper().replace(" ", "").replace("-", "")
        tocadas += con.execute(
            """UPDATE obras SET adjudicataria = ?, adjudicataria_nif = NULL
               WHERE adjudicataria != ? AND (norm(adjudicataria) LIKE ? OR adjudicataria_nif LIKE ?)""",
            (RETIRADO, RETIRADO, patron, f"%{nif}%")).rowcount
        tocadas += con.execute(
            "UPDATE obras SET solicitante = NULL WHERE norm(solicitante) LIKE ?", (patron,)).rowcount
        # el nombre también puede estar en el título (noticias, BOE): esas fichas se quitan enteras
        ids = [r[0] for r in con.execute(
            "SELECT id FROM obras WHERE categoria IN ('noticia', 'autorizacion') AND norm(titulo) LIKE ?", (patron,))]
        for i in ids:
            con.execute("DELETE FROM obras WHERE id = ?", (i,))
            con.execute("DELETE FROM eventos WHERE obra_id = ?", (i,))
        tocadas += len(ids)
    con.commit()
    return tocadas
