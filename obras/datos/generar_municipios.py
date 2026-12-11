"""Genera obras/datos/municipios.csv a partir del diccionario del INE y del corpus de títulos de data/obras.db.

uso: python gen_municipios.py ine_municipios.csv   (desde la raíz del proyecto)
"""
import collections
import csv
import re
import sqlite3
import sys
import unicodedata

sys.path.insert(0, ".")
from obras.texto import PROVINCIAS_LISTA, norm  # noqa: E402

PROV = dict(zip([f"{i:02d}" for i in range(1, 53)], [
    "Álava", "Albacete", "Alicante", "Almería", "Ávila", "Badajoz", "Illes Balears", "Barcelona", "Burgos", "Cáceres",
    "Cádiz", "Castellón", "Ciudad Real", "Córdoba", "A Coruña", "Cuenca", "Girona", "Granada", "Guadalajara",
    "Gipuzkoa", "Huelva", "Huesca", "Jaén", "León", "Lleida", "La Rioja", "Lugo", "Madrid", "Málaga", "Murcia",
    "Navarra", "Ourense", "Asturias", "Palencia", "Las Palmas", "Pontevedra", "Salamanca", "Santa Cruz de Tenerife",
    "Cantabria", "Segovia", "Sevilla", "Soria", "Tarragona", "Teruel", "Toledo", "Valencia", "Valladolid", "Bizkaia",
    "Zamora", "Zaragoza", "Ceuta", "Melilla"]))

# Ciudades importantes que nunca se descartan aunque su nombre sea también una palabra
GRANDES = [
    "Vigo", "Gijón", "Elche", "Cartagena", "Jerez de la Frontera", "Marbella", "Ronda", "Algeciras", "Santander",
    "Getafe", "Móstoles", "Alcalá de Henares", "Fuenlabrada", "Leganés", "Alcorcón", "Torrejón de Ardoz", "Parla",
    "Sabadell", "Terrassa", "Badalona", "Mataró", "Reus", "Dos Hermanas", "Torrevieja", "Orihuela", "Benidorm",
    "Estepona", "Fuengirola", "Mijas", "Vélez-Málaga", "Torremolinos", "Benalmádena", "Motril", "Linares", "Ferrol",
    "Santiago de Compostela", "Ponferrada", "Avilés", "Getxo", "Barakaldo", "Irun", "Talavera de la Reina", "Mérida",
    "Puertollano", "Manresa", "Granollers", "Sagunto", "Gandia", "Paterna", "Torrent", "Elda", "Alcoy", "Lorca",
    "Molina de Segura", "Telde", "Arona", "Adeje", "Gáldar", "Arrecife", "Manacor", "Calvià", "Llucmajor", "Inca",
    "Utrera", "Écija", "Sanlúcar de Barrameda", "Chiclana de la Frontera", "El Puerto de Santa María",
    "Roquetas de Mar", "El Ejido", "Benahavís", "Nerja", "Antequera", "Lucena", "Úbeda", "Andújar", "Aranjuez",
    "Majadahonda", "Pozuelo de Alarcón", "Boadilla del Monte", "Collado Villalba", "Arganda del Rey", "Coslada",
    "Alcobendas", "Valdemoro", "Ourense", "Lugo", "Pontevedra", "Oviedo", "Bilbao", "Vitoria-Gasteiz", "Donostia",
    "Pamplona", "Logroño", "Badajoz", "Cáceres", "Plasencia", "Albacete", "Guadalajara", "Toledo", "Cuenca",
    "Ciudad Real", "Murcia", "Alicante", "Castellón de la Plana", "Valencia", "Tarragona", "Lleida", "Girona",
    "Palma", "Huelva", "Cádiz", "Almería", "Jaén", "Córdoba", "Granada", "Málaga", "Sevilla", "Salamanca", "Zamora",
    "Valladolid", "Palencia", "Burgos", "León", "Soria", "Segovia", "Ávila", "Teruel", "Huesca", "Zaragoza",
    "Ceuta", "Melilla", "San Cristóbal de La Laguna", "Jaca", "Haro", "Lepe", "Olot", "Rota", "Calp", "Rubí",
    "Loja", "Salt", "Gavà", "Onda", "Noia", "Coín", "Aspe", "Bueu", "Poio", "Mula", "Adra", "Baza", "Marmolejo",
    "Los Barrios", "Jete", "Teba", "Ojén", "Laxe", "Muros", "Santa Cruz de Tenerife", "Las Palmas de Gran Canaria",
    "L'Eliana", "Roses", "Silla", "Teulada", "Piloña", "Mejorada del Campo", "Quart de Poblet", "A Coruña",
]
OTROS_NOMBRES = {"vitoria": ("Vitoria-Gasteiz", "Álava"), "gasteiz": ("Vitoria-Gasteiz", "Álava")}
SIEMPRE = {norm(x) for x in PROVINCIAS_LISTA + GRANDES} | set(OTROS_NOMBRES)


def variantes(nombre: str) -> list[str]:
    out = []
    for parte in nombre.split("/"):
        parte = parte.strip()
        if ", " in parte:  # "Coruña, A" -> "A Coruña" (y "Coruña")
            base, art = parte.rsplit(", ", 1)
            out.append(f"{art}{base}" if art.endswith("'") else f"{art} {base}")
            out.append(base)
        else:
            out.append(parte)
    return out


def palabras_comunes() -> collections.Counter:
    """Cuántas veces aparece cada palabra (o par) en minúscula en títulos bien escritos."""
    con = sqlite3.connect("data/obras.db", timeout=300)
    c = collections.Counter()
    for (t,) in con.execute("SELECT titulo FROM obras WHERE titulo IS NOT NULL AND categoria IN ('obra','menor','proyecto')"):
        t = unicodedata.normalize("NFC", t)
        ps = re.findall(r"[\wáéíóúñüàèòçï·'-]+", t)
        if len(ps) < 5:
            continue
        mayus = sum(1 for p in ps[1:] if p[:1].isupper())
        if not (0 < mayus / (len(ps) - 1) < 0.5):
            continue  # títulos todo en minúsculas o todo en mayúsculas: no sirven
        for i, p in enumerate(ps):
            if p[:1].islower():
                c[norm(p)] += 1
                if i + 1 < len(ps) and ps[i + 1][:1].islower():
                    c[norm(p + " " + ps[i + 1])] += 1
    return c


def main():
    filas = list(csv.reader(open(sys.argv[1], encoding="utf-8")))[2:]
    mapa, oficial = collections.defaultdict(set), {}
    exactos = collections.defaultdict(set)  # nombres tal cual (sin quitar artículos)
    for _cauto, cpro, _cmun, _dc, nombre in filas:
        vs = variantes(nombre)
        for i, v in enumerate(vs):
            k = norm(v)
            if len(k) >= 4:
                mapa[k].add(PROV[cpro])
                oficial.setdefault((k, PROV[cpro]), nombre)
                if i == 0 or ", " not in nombre:
                    exactos[k].add(PROV[cpro])
    # "Granada" (Granada) no debe chocar con "La Granada" (Barcelona) sin artículo: en las ciudades importantes
    # gana el nombre exacto (en el resto se deja como dudoso: "Rubio", "Herrera"... son también apellidos)
    for k, provs in exactos.items():
        if k in SIEMPRE and len(provs) == 1 and len(mapa[k]) > 1:
            mapa[k] = set(provs)
    # Nombres de uso corriente que no coinciden con el oficial
    for k, (nombre, prov) in OTROS_NOMBRES.items():
        mapa[k] = {prov}
        oficial[(k, prov)] = nombre
    comunes = palabras_comunes()
    salida, ambiguas, descartadas = [], 0, []
    for k in sorted(mapa):
        if len(mapa[k]) > 1:
            ambiguas += 1
            continue
        if k not in SIEMPRE and (comunes[k] >= 2 or len(k) < 5):
            descartadas.append(k)
            continue
        p = next(iter(mapa[k]))
        salida.append([k, oficial[(k, p)], p])
    with open("obras/datos/municipios.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["clave", "municipio", "provincia"])
        w.writerows(salida)
    print(f"municipios INE: {len(filas)} · claves guardadas: {len(salida)} · ambiguas: {ambiguas} · "
          f"descartadas por palabra común o muy corta: {len(descartadas)}")
    print("descartadas:", descartadas)


if __name__ == "__main__":
    main()
