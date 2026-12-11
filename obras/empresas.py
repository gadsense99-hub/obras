"""Ficha de empresa: lo que dicen de ella las fuentes públicas que ya tenemos.

- Contratos públicos que ha ganado (importe, zonas, organismos que la contratan, cuántos tiene en marcha).
- Proyectos privados que promueve (boletines oficiales).
- Sede publicada en la Plataforma de Contratación (ciudad y código postal).
- Enlaces para buscar su web y contacto corporativo y sus actos en el Registro Mercantil (BORME).

Solo empresas y entidades: nunca personas (autónomos o particulares), ni nombres de administradores.
"""
from __future__ import annotations

import re
import sqlite3
import urllib.parse
import zlib
from collections import Counter
from datetime import date, timedelta

from . import fases
from .texto import esc, euros, norm

_FORMAS = re.compile(r"\b(?:s ?a ?u|s ?l ?u|s ?l ?l|s ?a ?l|s ?l|s ?a|s ?c ?l|s ?c ?p|s ?coop|sociedad|limitada|anonima|"
                     r"unipersonal|cooperativa|laboral|and|y)\b")
_EMPRESA = re.compile(r"\b(?:s\.?\s?[al]\.?(?:\s?u\.?)?|s\.?\s?coop|sociedad|limitada|an[oó]nima|ute|uni[oó]n temporal|"
                      r"cooperativa|fundaci[oó]n|asociaci[oó]n|comunidad de regantes|ayuntamiento|grupo|"
                      r"slu|sau|sl|sa)\b", re.I)


def es_empresa(nombre: str | None) -> bool:
    """¿Tiene forma de empresa o entidad? ('Naturgy Renovables SLU' sí; 'un particular' no)."""
    return bool(nombre and _EMPRESA.search(nombre))


def clave_nombre(nombre: str | None) -> str:
    """'Naturgy Renovables, S. L. U.' y 'NATURGY RENOVABLES SL' -> 'naturgy renovables'."""
    t = re.sub(r"\(.*?\)", " ", norm(nombre or ""))  # '(anteriormente denominada ...)'
    t = re.sub(r"[^a-z0-9ñ ]", " ", t.replace(".", ""))
    t = _FORMAS.sub(" ", " ".join(t.split()))
    return " ".join(t.split())


def _es_nif(q: str) -> str | None:
    n = q.strip().upper().replace("-", "").replace(" ", "")
    return n if re.fullmatch(r"[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]", n) else None


def orden_para(nif: str | None, nombre: str | None) -> str:
    """Orden de Telegram que abre la ficha: '/e_a28019206' (por NIF) o '/e_n3fa9c2d1' (por nombre)."""
    if nif and _es_nif(nif):
        return "/e_" + nif.lower()
    return "/e_n" + format(zlib.crc32(clave_nombre(nombre).encode()), "08x")


def _filas(con, donde: str, params: list):
    con.create_function("norm", 1, norm, deterministic=True)
    return con.execute(f"SELECT * FROM obras WHERE {donde}", params).fetchall()


def candidatas(con: sqlite3.Connection, q: str, maximo: int = 8) -> list[dict]:
    """Empresas cuyo nombre o NIF encaja con q: [{'nombre','nif','n','orden'}], las de más obras primero."""
    nif = _es_nif(q)
    if nif:
        filas = _filas(con, "adjudicataria_nif = ?", [nif])
        if filas:
            nombre = Counter(f["adjudicataria"] for f in filas).most_common(1)[0][0]
            return [{"nombre": nombre, "nif": nif, "n": len(filas), "orden": orden_para(nif, nombre)}]
        return []
    clave = clave_nombre(q)
    if len(clave) < 3:
        return []
    grupos: dict[str, dict] = {}
    for f in _filas(con, "(norm(adjudicataria) LIKE ? OR (categoria = 'autorizacion' AND norm(solicitante) LIKE ?))",
                    [f"%{clave}%"] * 2):
        for nombre, nif in empresas_de(f):
            if clave not in clave_nombre(nombre):
                continue
            k = nif or "n:" + clave_nombre(nombre)
            g = grupos.setdefault(k, {"nombres": Counter(), "nif": nif, "n": 0})
            g["nombres"][nombre] += 1
            g["n"] += 1
    # La misma empresa escrita sin NIF ('FERROVIAL CONSTRUCCION SA' en un boletín) se suma a la de su NIF
    con_nif = {clave_nombre(n): k for k, g in grupos.items() if g["nif"] for n in g["nombres"]}
    for k in [k for k in grupos if k.startswith("n:") and k[2:] in con_nif]:
        g = grupos.pop(k)
        grupos[con_nif[k[2:]]]["n"] += g["n"]
    salida = []
    for g in sorted(grupos.values(), key=lambda g: -g["n"])[:maximo]:
        nombre = g["nombres"].most_common(1)[0][0]
        salida.append({"nombre": nombre, "nif": g["nif"], "n": g["n"], "orden": orden_para(g["nif"], nombre)})
    return salida


def empresas_de(f) -> list[tuple[str, str | None]]:
    """(nombre, NIF) de las empresas de una obra: las adjudicatarias (si son empresas) y el promotor."""
    salida = []
    if f["adjudicataria"]:
        nombres = [x.strip() for x in f["adjudicataria"].split(";")]
        nifs = [x.strip() for x in (f["adjudicataria_nif"] or "").split(";") if x.strip()]
        for i, n in enumerate(nombres):
            nif = nifs[i] if len(nifs) == len(nombres) else None
            if nif or es_empresa(n):  # sin NIF de empresa ni forma de sociedad puede ser un autónomo
                salida.append((n, nif))
    if f["categoria"] == "autorizacion" and es_empresa(f["solicitante"]):
        salida.append((f["solicitante"], None))
    return salida


def resolver(con: sqlite3.Connection, orden: str) -> dict | None:
    """'/e_a28019206' o '/e_n3fa9c2d1' -> {'nombre', 'nif'} (None si no se encuentra)."""
    cod = orden.lower().removeprefix("/e_")
    if not cod.startswith("n"):
        c = candidatas(con, cod.upper())
        return c[0] if c else None
    for f in _filas(con, "(adjudicataria IS NOT NULL AND adjudicataria_nif IS NULL) OR "
                         "(categoria = 'autorizacion' AND solicitante IS NOT NULL)", []):
        for nombre, nif in empresas_de(f):
            if orden_para(None, nombre) == "/e_" + cod:
                # si la misma empresa sale en otras obras con su NIF, la ficha completa es la del NIF
                clave = clave_nombre(nombre)
                for c in candidatas(con, nombre):
                    if c["nif"] and clave_nombre(c["nombre"]) == clave:
                        return c
                return {"nombre": nombre, "nif": None}
    return None


def _ganadas(con, emp: dict) -> list:
    clave = clave_nombre(emp["nombre"])
    con_nif = []
    if emp.get("nif"):
        con_nif = _filas(con, "(adjudicataria_nif = ? OR adjudicataria_nif LIKE ?)", [emp["nif"], f"%{emp['nif']}%"])
    if not clave:
        return con_nif
    # y las que la nombran sin NIF (el mismo nombre)
    filas = _filas(con, "adjudicataria IS NOT NULL AND norm(adjudicataria) LIKE ?", [f"%{clave.split()[0]}%"])
    ids = {f["id"] for f in con_nif}
    return con_nif + [f for f in filas if f["id"] not in ids
                      and any(clave_nombre(n) == clave and not nif for n, nif in empresas_de(f))]


def _promovidas(con, emp: dict) -> list:
    clave = clave_nombre(emp["nombre"])
    if not clave:
        return []
    filas = _filas(con, "categoria = 'autorizacion' AND norm(solicitante) LIKE ?", [f"%{clave.split()[0]}%"])
    return [f for f in filas if clave_nombre(f["solicitante"]) == clave]


def datos(con: sqlite3.Connection, emp: dict, hoy: date | None = None) -> dict:
    """Resumen de una empresa ({'nombre','nif'}) para la ficha del bot y de la web."""
    hoy = hoy or date.today()
    ganadas, promovidas = _ganadas(con, emp), _promovidas(con, emp)
    todas = ganadas + promovidas
    hace_un_ano = (hoy - timedelta(days=365)).isoformat()
    # importe de lo que ha ganado ella: en contratos con varias adjudicatarias no se sabe su parte
    solas = [f for f in ganadas if ";" not in (f["adjudicataria"] or "")]
    importe = sum(f["importe_adjudicacion"] or f["importe"] or 0 for f in solas)
    recientes = [f for f in solas if (f["fecha_adjudicacion"] or f["fecha_publicacion"] or "") >= hace_un_ano]
    sedes = Counter(f["adjudicataria_sede"] for f in solas if f["adjudicataria_sede"])
    fechas = sorted(x for x in ((f["fecha_adjudicacion"] or f["fecha_publicacion"]) for f in todas) if x)
    en_marcha = Counter(fases.de_fila(f, hoy) for f in todas)
    zonas = Counter(f["municipio"] or f["provincia"] for f in todas if f["municipio"] or f["provincia"])
    organos = Counter(f["organo"] for f in ganadas if f["organo"])
    contacto_org = {}
    for f in ganadas:  # el contacto publicado de cada organismo (el más reciente)
        if f["organo"] and (f["organo_email"] or f["organo_telefono"]) and f["organo"] not in contacto_org:
            contacto_org[f["organo"]] = " · ".join(x for x in (f["organo_telefono"], f["organo_email"]) if x)
    ultimas = sorted(todas, key=lambda f: f["fecha_adjudicacion"] or f["fecha_publicacion"] or "", reverse=True)
    return {
        "nombre": emp["nombre"], "nif": emp.get("nif"),
        "sede": sedes.most_common(1)[0][0] if sedes else None,
        "ganadas": len(ganadas), "importe": importe, "en_ute": len(ganadas) - len(solas),
        "ultimo_ano": len(recientes),
        "importe_ultimo_ano": sum(f["importe_adjudicacion"] or f["importe"] or 0 for f in recientes),
        "promovidas": len(promovidas),
        "desde": fechas[0][:4] if fechas else None,
        "en_marcha": en_marcha.get("ejecucion", 0), "por_empezar": en_marcha.get("inicio", 0),
        "en_tramite": en_marcha.get("proyecto", 0),
        "zonas": zonas.most_common(6), "organos": organos.most_common(5), "contacto_org": contacto_org,
        "ultimas": ultimas[:6],
    }


def enlaces(nombre: str, nif: str | None) -> dict:
    """Búsquedas para encontrar su web, teléfono y email corporativos y sus datos del Registro Mercantil."""
    q = urllib.parse.quote_plus
    limpio = re.sub(r"\s*\(.*?\)", "", nombre).strip()
    return {
        "web": "https://www.google.com/search?q=" + q(f'"{limpio}" contacto'),
        "borme": "https://www.google.com/search?q=" + q(f'"{limpio}" BORME site:boe.es'),
    }


def ficha(con: sqlite3.Connection, emp: dict, hoy: date | None = None) -> str:
    """Texto HTML de la ficha de empresa para Telegram."""
    d = datos(con, emp, hoy)
    lineas = [f"🏢 <b>{esc(d['nombre'])}</b>"]
    ident = " · ".join(x for x in [f"NIF {d['nif']}" if d["nif"] else "",
                                   f"sede en {esc(d['sede'])}" if d["sede"] else ""] if x)
    if ident:
        lineas.append(ident)
    if d["ganadas"]:
        txt = f"🏆 Ha ganado <b>{d['ganadas']}</b> " + ("contrato público" if d["ganadas"] == 1 else "contratos públicos")
        if d["importe"]:
            txt += f" por {euros(d['importe'])} sin IVA"
        if d["desde"]:
            txt += f" (desde {d['desde']})"
        if d["en_ute"]:
            txt += f"; {d['en_ute']} de ellos junto a otras empresas"
        lineas.append(txt)
        if d["ultimo_ano"]:
            lineas.append(f"     En el último año: {d['ultimo_ano']}"
                          + (f" por {euros(d['importe_ultimo_ano'])}" if d["importe_ultimo_ano"] else ""))
    if d["promovidas"]:
        lineas.append(f"⚡ Promueve <b>{d['promovidas']}</b> " + ("proyecto privado" if d["promovidas"] == 1 else "proyectos privados")
                      + " en trámite o autorizados")
    ahora = [f"{d['en_marcha']} en ejecución" if d["en_marcha"] else "",
             f"{d['por_empezar']} a punto de empezar" if d["por_empezar"] else "",
             f"{d['en_tramite']} en trámite" if d["en_tramite"] else ""]
    if any(ahora):
        lineas.append("🧭 Ahora (estimado): " + ", ".join(x for x in ahora if x))
    if d["zonas"]:
        lineas.append("📍 Dónde trabaja: " + ", ".join(f"{esc(z)} ({n})" for z, n in d["zonas"]))
    if d["organos"]:
        lineas.append("🏛️ Quién la contrata:")
        for o, n in d["organos"]:
            c = d["contacto_org"].get(o)
            lineas.append(f"     • {esc(o)} ({n})" + (f"\n        {esc(c)}" if c else ""))
    if d["ultimas"]:
        lineas.append("📋 Últimas:")
        for f in d["ultimas"]:
            fecha = (f["fecha_adjudicacion"] or f["fecha_publicacion"] or "")[:10]
            fecha = "/".join(reversed(fecha.split("-"))) if fecha else ""
            tit = f["titulo"] or ""
            tit = tit[:90] + "…" if len(tit) > 90 else tit
            imp = f" · {euros(f['importe_adjudicacion'] or f['importe'])}" if (f["importe_adjudicacion"] or f["importe"]) else ""
            sitio = f" · {esc(f['municipio'] or f['provincia'])}" if (f["municipio"] or f["provincia"]) else ""
            lineas.append(f"     • {fecha} {esc(tit)}{imp}{sitio}")
    if not (d["ganadas"] or d["promovidas"]):
        lineas.append("No hay obras suyas en la base.")
    e = enlaces(d["nombre"], d["nif"])
    lineas.append(f'🔎 <a href="{e["web"]}">Buscar su web, teléfono y email</a> · '
                  f'<a href="{e["borme"]}">Registro Mercantil (BORME)</a>')
    return "\n".join(lineas)
