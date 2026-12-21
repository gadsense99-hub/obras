import unittest

from obras.temas import temas


class Temas(unittest.TestCase):
    def comprobar(self, casos, categoria="obra"):
        for titulo, esperado in casos.items():
            with self.subTest(titulo):
                self.assertEqual(temas(titulo, categoria), esperado)

    def test_edificios(self):
        self.comprobar({
            "Reforma del Hotel Corso": ["hotel"],
            "Construcción de residencia para la tercera edad": ["mayores"],
            "Nueva residencia de estudiantes en el barrio El Carmen": ["estudiantes"],
            "Nueva residencia universitaria": ["estudiantes"],
            "Rehabilitación de vivienda en calle Hospital 6": ["vivienda"],
            "Marbella impulsa un proyecto de 321 viviendas y un hotel": ["hotel", "vivienda"],
            "Viviendas de uso turístico": ["hotel"],
            "Construcción de nave en carretera de Soria": ["industria"],
            "Pavimento de la pista del pabellón polideportivo": ["deporte"],
        })

    def test_calles(self):
        self.comprobar({t: ["via"] for t in (
            "Asfaltado de varias calles de Marinaleda", "Pavimentación de la calle Hospital",
            "Renovación del alumbrado público junto al colegio", "Millora de la pavimentació de carrers",
            "Red de abastecimiento y saneamiento en las proximidades del palacio de Los Velascos",
            "Mejora de caminos rurales", "Remodelación de la plaza Mayor")})

    def test_no_se_esconden(self):
        for t in ("Sustitución de cubierta del edificio en calle Mayor", "Obras en Villanueva del Río",
                  "Albergue insular de animales"):
            with self.subTest(t):
                self.assertEqual(temas(t, "obra"), ["otros"])
        # lo privado nunca cuenta como calle
        self.assertNotIn("via", temas("Muro en camino rural", "autorizacion"))

    def test_cpv(self):
        self.assertEqual(temas("Lote 2", "obra", "45000000,45233222"), ["via"])
        self.assertEqual(temas("Lote 2", "obra", "45214700"), ["estudiantes"])


if __name__ == "__main__":
    unittest.main()
