"""Códigos NUTS de España -> comunidad autónoma y provincia (nombres normalizados)."""

COMUNIDADES = {
    "ES11": "Galicia", "ES12": "Asturias", "ES13": "Cantabria", "ES21": "País Vasco",
    "ES22": "Navarra", "ES23": "La Rioja", "ES24": "Aragón", "ES30": "Madrid",
    "ES41": "Castilla y León", "ES42": "Castilla-La Mancha", "ES43": "Extremadura",
    "ES51": "Cataluña", "ES52": "Comunidad Valenciana", "ES53": "Illes Balears",
    "ES61": "Andalucía", "ES62": "Murcia", "ES63": "Ceuta", "ES64": "Melilla", "ES70": "Canarias",
}

PROVINCIAS = {
    "ES111": "A Coruña", "ES112": "Lugo", "ES113": "Ourense", "ES114": "Pontevedra",
    "ES120": "Asturias", "ES130": "Cantabria",
    "ES211": "Álava", "ES212": "Gipuzkoa", "ES213": "Bizkaia",
    "ES220": "Navarra", "ES230": "La Rioja",
    "ES241": "Huesca", "ES242": "Teruel", "ES243": "Zaragoza",
    "ES300": "Madrid",
    "ES411": "Ávila", "ES412": "Burgos", "ES413": "León", "ES414": "Palencia", "ES415": "Salamanca",
    "ES416": "Segovia", "ES417": "Soria", "ES418": "Valladolid", "ES419": "Zamora",
    "ES421": "Albacete", "ES422": "Ciudad Real", "ES423": "Cuenca", "ES424": "Guadalajara", "ES425": "Toledo",
    "ES431": "Badajoz", "ES432": "Cáceres",
    "ES511": "Barcelona", "ES512": "Girona", "ES513": "Lleida", "ES514": "Tarragona",
    "ES521": "Alicante", "ES522": "Castellón", "ES523": "Valencia",
    "ES531": "Illes Balears", "ES532": "Illes Balears", "ES533": "Illes Balears",
    "ES611": "Almería", "ES612": "Cádiz", "ES613": "Córdoba", "ES614": "Granada", "ES615": "Huelva",
    "ES616": "Jaén", "ES617": "Málaga", "ES618": "Sevilla",
    "ES620": "Murcia", "ES630": "Ceuta", "ES640": "Melilla",
    "ES703": "Santa Cruz de Tenerife", "ES704": "Las Palmas", "ES705": "Las Palmas",
    "ES706": "Santa Cruz de Tenerife", "ES707": "Santa Cruz de Tenerife", "ES708": "Las Palmas",
    "ES709": "Santa Cruz de Tenerife",
}

# Comunidades de una sola provincia: si solo viene el código de región, la provincia es segura.
_UNIPROVINCIALES = {"ES12": "Asturias", "ES13": "Cantabria", "ES22": "Navarra", "ES23": "La Rioja",
                    "ES30": "Madrid", "ES53": "Illes Balears", "ES62": "Murcia", "ES63": "Ceuta", "ES64": "Melilla"}


def ubicar(nuts: str | None) -> tuple[str | None, str | None]:
    """Devuelve (comunidad, provincia) a partir de un código NUTS (ES, ES5, ES51 o ES511)."""
    if not nuts:
        return None, None
    n = nuts.strip().upper()
    return COMUNIDADES.get(n[:4]), PROVINCIAS.get(n[:5]) or _UNIPROVINCIALES.get(n[:4])
