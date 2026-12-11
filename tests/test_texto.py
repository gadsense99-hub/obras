"""Pruebas del intérprete de preguntas del bot.   python -m unittest discover -s tests

Fecha fija: miércoles 9 de diciembre de 2026.
"""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from obras.texto import interpretar, leer_importe  # noqa: E402

HOY = date(2026, 12, 9)


def ver(frase):
    return interpretar(frase, hoy=HOY)


def municipios(f):
    return [(m["nombre"], m["provincia"]) for m in f["municipios"]]


class Importes(unittest.TestCase):
    def test_formas(self):
        casos = {
            "obras en zaragoza por menos de 200k": (None, 200_000),
            "más de 1M": (1_000_000, None),
            "más de un millón": (1_000_000, None),
            "más de dos millones": (2_000_000, None),
            "de medio millón para arriba": (500_000, None),
            "un millón y medio o más": (1_500_000, None),
            "por encima de 1,5 millones": (1_500_000, None),
            "obras de cien mil euros o más": (100_000, None),
            "menos de 500 000 euros": (None, 500_000),
            "hasta 300k": (None, 300_000),
            "como mucho 80.000": (None, 80_000),
            "300k o menos": (None, 300_000),
            "entre 100 y 300 mil": (100_000, 300_000),
            "de 200.000€ a 400.000€": (200_000, 400_000),
            "más de 1.500.000,00 €": (1_500_000, None),
            "de más de 2000 euros": (2000, None),
        }
        for frase, (minimo, maximo) in casos.items():
            f = ver(frase)
            with self.subTest(frase=frase):
                self.assertEqual(f.get("importe_min"), minimo)
                self.assertEqual(f.get("importe_max"), maximo)
                self.assertEqual(f["palabras"], [])

    def test_leer_importe(self):
        for texto, valor in {"200.000": 200_000, "200k": 200_000, "1,5 millones": 1_500_000,
                             "medio millón": 500_000, "0": 0, "sin minimo": 0, "100 000": 100_000}.items():
            with self.subTest(texto=texto):
                self.assertEqual(leer_importe(texto), valor)


class Fechas(unittest.TestCase):
    def test_formas(self):
        casos = {
            "obras desde 2025": ("2025-01-01", None),
            "a partir de 2025 en Murcia": ("2025-01-01", None),
            "obras desde marzo": ("2026-03-01", None),
            "obras desde el 15 de noviembre": ("2026-11-15", None),
            "antes de junio": (None, "2026-05-31"),
            "hasta 2024 en Huelva": (None, "2024-12-31"),
            "obras de enero a marzo": ("2026-01-01", "2026-03-31"),
            "entre enero y marzo en Sevilla": ("2026-01-01", "2026-03-31"),
            "obras en marzo de 2025": ("2025-03-01", "2025-03-31"),
            "en mayo": ("2026-05-01", "2026-05-31"),
            "del 2025": ("2025-01-01", "2025-12-31"),
            "obras de 2024 a 2025": ("2024-01-01", "2025-12-31"),
            "desde hace dos semanas": ("2026-11-25", None),
            "hace 3 días": ("2026-12-06", None),
            "últimos tres meses": ("2026-09-10", None),
            "últimos 15 días": ("2026-11-24", None),
            "esta semana": ("2026-12-07", None),
            "la semana pasada": ("2026-11-30", "2026-12-06"),
            "este mes": ("2026-12-01", None),
            "el mes pasado": ("2026-11-01", "2026-11-30"),
            "este año": ("2026-01-01", None),
            "el año pasado": ("2025-01-01", "2025-12-31"),
            "este trimestre": ("2026-10-01", None),
            "el trimestre pasado": ("2026-07-01", "2026-09-30"),
            "ayer": ("2026-12-08", "2026-12-08"),
            "hoy": ("2026-12-09", None),
        }
        for frase, (desde, hasta) in casos.items():
            f = ver(frase)
            with self.subTest(frase=frase):
                self.assertEqual((f.get("desde"), f.get("hasta")), (desde, hasta))
                self.assertIsNone(f.get("importe_min"))  # 'desde 2025' no son 2.025 €
                self.assertEqual(f["palabras"], [])


class Lugares(unittest.TestCase):
    def test_islas(self):
        """Una isla son sus municipios, no toda la provincia."""
        f = interpretar("hoteles en Fuerteventura")
        self.assertEqual(f["provincias"], [])
        self.assertEqual({m["isla"] for m in f["municipios"]}, {"Fuerteventura"})
        self.assertIn("Puerto del Rosario", [m["nombre"] for m in f["municipios"]])
        self.assertEqual(len(interpretar("licitaciones en Gran Canaria")["municipios"]), 21)
        self.assertEqual(interpretar("obras en Santa Cruz de Tenerife")["provincias"], ["Santa Cruz de Tenerife"])

    def test_provincias_y_comunidades(self):
        casos = {
            "obras en Málaga": (["Málaga"], []), "obras en malaga": (["Málaga"], []),
            "obras en la coruña": (["A Coruña"], []), "obras en Vizcaya": (["Bizkaia"], []),
            "obras en bcn": (["Barcelona"], []), "obras en la costa del sol": (["Málaga"], []),
            "obras en Madrid, Sevilla y Málaga": (["Madrid", "Sevilla", "Málaga"], []),
            "obras en Castilla y León": ([], ["Castilla y León"]),
            "obras en Castilla Leon": ([], ["Castilla y León"]),
            "obras en CLM": ([], ["Castilla-La Mancha"]),
            "obras en Castilla-La Mancha": ([], ["Castilla-La Mancha"]),
            "obras en el País Vasco": ([], ["País Vasco"]),
            "obras en Euskadi": ([], ["País Vasco"]),
            "obras en la Comunidad Valenciana": ([], ["Comunidad Valenciana"]),
            "obras en Comunidad de Madrid de más de 1 millón": ([], ["Madrid"]),
            "obras cerca de Valencia": (["Valencia"], []),
            "obras en los alrededores de Zaragoza": (["Zaragoza"], []),
        }
        for frase, (provs, ccaa) in casos.items():
            f = ver(frase)
            with self.subTest(frase=frase):
                self.assertEqual(f["provincias"], provs)
                self.assertEqual(f["comunidades"], ccaa)
                self.assertEqual(f["palabras"], [])

    def test_faltas_de_ortografia(self):
        for frase, prov in {"obras en Zaragosa": "Zaragoza", "obras en Sevila": "Sevilla",
                            "obras en Gipuzcoa": "Gipuzkoa", "obras en Valladoli": "Valladolid"}.items():
            f = ver(frase)
            with self.subTest(frase=frase):
                self.assertEqual(f["provincias"], [prov])
                self.assertTrue(f.get("corregido"))

    def test_municipios(self):
        casos = {
            "obras en Marbella": ("Marbella", "Málaga"), "obras en Vigo": ("Vigo", "Pontevedra"),
            "reformas en Gijón": ("Gijón", "Asturias"),
            "colegios en Alcalá de Henares": ("Alcalá de Henares", "Madrid"),
            "piscina en Santiago": ("Santiago de Compostela", "A Coruña"),
            "obras en Talavera": ("Talavera de la Reina", "Toledo"),
            "obras en Jerez": ("Jerez de la Frontera", "Cádiz"),
            "obras en Elche": ("Elche", "Alicante"), "obras en Palma": ("Palma", "Illes Balears"),
            "colegio de Getafe": ("Getafe", "Madrid"), "en la zona de Benidorm": ("Benidorm", "Alicante"),
            "obras en Madrid capital": ("Madrid", "Madrid"), "obras en Asturias capital": ("Oviedo", "Asturias"),
        }
        for frase, esperado in casos.items():
            f = ver(frase)
            with self.subTest(frase=frase):
                self.assertEqual(municipios(f), [esperado])
                self.assertEqual(f["provincias"], [])

    def test_no_confunde_palabras_con_lugares(self):
        for frase, palabras in {"colegio de primaria": ["colegio", "primaria"],
                                "reforma de la iglesia": ["reforma", "iglesia"],
                                "residencias de mayores": ["residencia", "mayor"],
                                "obras en marcha": [], "obras en curso en Toledo": []}.items():
            f = ver(frase)
            with self.subTest(frase=frase):
                self.assertEqual(f["palabras"], palabras)
                self.assertEqual(f["municipios"], [])


class EstadoYOrden(unittest.TestCase):
    def test_estado(self):
        self.assertTrue(ver("abiertas en Murcia")["abiertas"])
        self.assertTrue(ver("sin adjudicar en Córdoba")["sin_adjudicar"])
        self.assertTrue(ver("pendientes en Almería")["sin_adjudicar"])
        f = ver("adjudicaciones en Cádiz")
        self.assertTrue(f["adjudicadas"])
        self.assertEqual(f["palabras"], [])

    def test_orden(self):
        self.assertEqual(ver("las más grandes en Andalucía")["orden"], "importe")
        self.assertEqual(ver("las grandes en Galicia")["orden"], "importe")
        self.assertEqual(ver("las más baratas en Huesca")["orden"], "importe_asc")
        self.assertNotIn("orden", ver("residencias de mayores"))  # 'mayores' no es 'las mayores'

    def test_plazo(self):
        casos = {"las que cierran pronto": None, "que acaban esta semana": "2026-12-13",
                 "las que acaban hoy": "2026-12-09", "plazo que termina mañana": "2026-12-10",
                 "que cierran en 5 días": "2026-12-14"}
        for frase, limite in casos.items():
            f = ver(frase)
            with self.subTest(frase=frase):
                self.assertTrue(f["abiertas"])
                self.assertEqual(f["orden"], "plazo")
                self.assertEqual(f.get("plazo_hasta"), limite)
                self.assertNotIn("desde", f)  # 'esta semana' es el plazo, no la fecha de publicación
        self.assertNotIn("orden", ver("obras con acabados de lujo"))  # 'acabados' no es 'acaban'


class TiposYEmpresas(unittest.TestCase):
    def test_tipos(self):
        casos = {"proyectos de colegios": ["proyecto"], "contratos menores de asfaltado": ["menor"],
                 "noticias de hoteles": ["noticia"], "autorizaciones en Burgos": ["autorizacion"],
                 "licitaciones en Lugo": ["obra", "menor", "proyecto"],
                 "concursos en Lugo": ["obra", "menor", "proyecto"]}
        for frase, cats in casos.items():
            with self.subTest(frase=frase):
                self.assertEqual(ver(frase)["categorias"], cats)

    def test_empresas(self):
        casos = {"ganadas por ferrovial": ("ferrovial", None),
                 "ganadas por Ferrovial en Murcia en 2025": ("ferrovial", "2025-01-01"),
                 "ganadas por Construcciones Paco SL desde 2025": ("construcciones paco sl", "2025-01-01"),
                 "adjudicadas a Sacyr el año pasado": ("sacyr", "2025-01-01"),
                 "ha ganado Ferrovial": ("ferrovial", None),
                 "promovidas por Iberdrola": ("iberdrola", None)}
        for frase, (empresa, desde) in casos.items():
            f = ver(frase)
            with self.subTest(frase=frase):
                self.assertEqual(f["empresa"], empresa)
                self.assertEqual(f.get("desde"), desde)
        # "proyectos promovidos por X" son sus proyectos (no contratos de redacción); "proyectos ganados por X", sí
        self.assertNotIn("categorias", ver("proyectos promovidos por Naturgy"))
        self.assertEqual(ver("lo que promueve Naturgy en Toledo")["empresa"], "naturgy")
        self.assertEqual(ver("la promotora Metrovacesa en Madrid")["empresa"], "metrovacesa")
        self.assertEqual(ver("proyectos ganados por Ineco")["categorias"], ["proyecto"])



class Potencia(unittest.TestCase):
    def test_megavatios_no_son_euros(self):
        f = ver("fotovoltaicas de más de 50 MW")
        self.assertEqual((f.get("potencia_min"), f.get("importe_min")), (50.0, None))
        self.assertEqual(ver("eólicos de menos de 10 megavatios").get("potencia_max"), 10.0)
        f = ver("plantas solares entre 5 y 50 MW en Toledo")
        self.assertEqual((f["potencia_min"], f["potencia_max"], f["provincias"]), (5.0, 50.0, ["Toledo"]))
        self.assertEqual(ver("solares de más de 500 kW").get("potencia_min"), 0.5)
        f = ver("parques de 100 MW o más de más de un millón")
        self.assertEqual((f["potencia_min"], f["importe_min"]), (100.0, 1_000_000))

    def test_potencia_del_titulo(self):
        from obras.consultas import potencia
        self.assertEqual(potencia("Planta «Recova» de 52,16 MWp/40 MW"), 52.16)
        self.assertEqual(potencia("autoconsumo de 1.250 kW"), 1.25)
        self.assertIsNone(potencia("Nave agrícola de 1.200 m²"))

    def test_licencias_incluyen_boletines(self):
        self.assertEqual(ver("licencias de actividad en Torrejón de Ardoz")["categorias"], ["licencia", "autorizacion"])


if __name__ == "__main__":
    unittest.main()
