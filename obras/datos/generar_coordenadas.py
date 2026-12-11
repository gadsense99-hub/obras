"""Genera obras/datos/coordenadas.csv (provincia, municipio, lat, lon) para el mapa de la web.

Coordenadas de Wikidata (CC0), unidas por el código INE del municipio:
    consulta SPARQL: SELECT ?ine (SAMPLE(?coord) AS ?c) WHERE { ?m wdt:P772 ?ine ; wdt:P625 ?coord .
                     FILTER(STRLEN(?ine)=5) } GROUP BY ?ine     (descargada como CSV)
Uso: python -m obras.datos.generar_coordenadas wikidata_ine.csv
"""
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from obras.texto import norm

AQUI = Path(__file__).resolve().parent


def natural(nombre: str) -> str:
    """'Puebla de Alfindén, La' -> 'La Puebla de Alfindén'."""
    m = re.fullmatch(r"(.+), (El|La|Los|Las|L'|Les|Els|Es|Sa|Ses|O|A|Os|As)", nombre.strip(), re.I)
    if not m:
        return nombre.strip()
    art = m.group(2)
    return f"{art}{m.group(1)}" if art.endswith("'") else f"{art} {m.group(1)}"


def main(ruta_wikidata: str) -> None:
    coords = {}
    for fila in csv.DictReader(open(ruta_wikidata, encoding="utf-8")):
        m = re.search(r"Point\(([-\d.]+) ([-\d.]+)\)", fila["c"])
        if m:
            coords[fila["ine"]] = (round(float(m.group(2)), 4), round(float(m.group(1)), 4))
    # provincia de cada código de provincia: la más frecuente entre sus municipios de municipios.csv
    provincia_de = {norm(f["municipio"]): f["provincia"] for f in csv.DictReader(open(AQUI / "municipios.csv",
                                                                                       encoding="utf-8"))}
    filas = list(csv.reader(open(AQUI / "ine_municipios_2026.csv", encoding="utf-8")))[2:]
    votos = defaultdict(Counter)
    for _, cpro, _, _, nombre in filas:
        p = provincia_de.get(norm(nombre))
        if p:
            votos[cpro][p] += 1
    nombre_prov = {cpro: c.most_common(1)[0][0] for cpro, c in votos.items()}
    salida, sin = [], 0
    for _, cpro, cmun, _, nombre in filas:
        c = coords.get(cpro + cmun)
        if not c or cpro not in nombre_prov:
            sin += 1
            continue
        # 'Alicante/Alacant', 'Donostia/San Sebastián': cada nombre por separado (y el oficial completo)
        nombres = {natural(nombre)} | {natural(p) for p in nombre.split("/") if p.strip()}
        for n in sorted(nombres):
            salida.append((nombre_prov[cpro], n, c[0], c[1]))
    with open(AQUI / "coordenadas.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["provincia", "municipio", "lat", "lon"])
        w.writerows(sorted(salida))
    print(f"{len(salida)} municipios con coordenadas; {sin} sin ellas")


if __name__ == "__main__":
    main(sys.argv[1])
