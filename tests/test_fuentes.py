"""Pruebas de las piezas delicadas de las fuentes y de la conversación del bot.
python -m unittest discover -s tests
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os  # noqa: E402
import tempfile  # noqa: E402
from datetime import date  # noqa: E402
from unittest import mock  # noqa: E402

from obras import (boa, boc, boe, bocm, bocyl, boib, boja, bopv, catalunya, db, docm, doe, dog, empresas, fases, geo,  # noqa: E402
                   placsp, recolectar, renovables, web, zaragoza)
from obras.bot import _ES_AYUDA, _ES_CORTESIA, _ES_NOVEDADES, _ES_SALUDO  # noqa: E402
from obras.texto import norm, texto_buscable  # noqa: E402


class Bocyl(unittest.TestCase):
    def test_promotor_empresa(self):
        t = ("INFORMACIÓN pública relativa a la solicitud de autorización de uso excepcional de suelo rústico, "
             "promovida por «Cantos Blancos Norte, S.L.», para la ampliación de una explotación avícola")
        titulo, promotor = bocyl._titulo_y_promotor(t)
        self.assertEqual(promotor, "Cantos Blancos Norte, S.L.")
        self.assertEqual(titulo, t)

    def test_particular_anonimizado(self):
        t = "INFORMACIÓN pública relativa a la solicitud de licencia, promovida por «Pavel Catuta», para una nave"
        titulo, promotor = bocyl._titulo_y_promotor(t)
        self.assertIsNone(promotor)
        self.assertNotIn("Pavel", titulo)
        self.assertIn("promovida por un particular", titulo)

    def test_tratamiento_de_persona_se_descarta(self):
        self.assertFalse(bocyl.interesa("INFORMACIÓN pública de licencia ambiental solicitada por D. Juan Pérez"))
        # 'Calzada de Don Diego' es un pueblo, no una persona
        self.assertTrue(bocyl.interesa("INFORMACIÓN pública relativa a la solicitud de autorización de uso "
                                       "excepcional de suelo rústico en Calzada de Don Diego (Salamanca)"))

    def test_filtro(self):
        self.assertTrue(bocyl.interesa("INFORMACIÓN pública relativa a la solicitud de licencia ambiental para una "
                                       "granja porcina en el término municipal de Cuéllar (Segovia)"))
        self.assertFalse(bocyl.interesa("INFORMACIÓN pública relativa a la revisión para su adaptación a las MTD de "
                                        "la autorización ambiental de una explotación porcina"))
        self.assertFalse(bocyl.interesa("CORRECCIÓN de errores del anuncio de información pública relativa a la "
                                        "solicitud de autorización de uso excepcional de suelo rústico"))
        self.assertFalse(bocyl.interesa("ORDEN de bases reguladoras de subvenciones para naves agrícolas"))
        self.assertFalse(bocyl.interesa("ORDEN MAV/953/2025, por la que se extingue la autorización ambiental concedida "
                                        "a «Nord Casting Industrial Projects, S.L.»"))


def _anuncio_boja(sumario, cuerpo, ident="disposiciones_boja-disposition.2026.230.68"):
    return {"_id": ident, "_source": {"data": {"d_date": "27/11/2026", "t_asumarioNoHtml": sumario,
                                               "t_bodyNoHtml": cuerpo, "t_organisation": "Consejería de Sostenibilidad"}}}


class Boja(unittest.TestCase):
    def test_autorizacion_con_ficha(self):
        o = boja.a_obra(_anuncio_boja(
            "Anuncio de 17 de noviembre de 2026, de la Delegación Territorial de Sostenibilidad y Medio Ambiente en "
            "Huelva, por el que se da publicidad a la nueva autorización ambiental unificada simplificada otorgada en "
            "esta provincia. (PP. 2215/2026).",
            "Núm. Expte.: AAUS/HU/015/26. Promotor: Polisur 2000, S.A. Ubicación: Término municipal de Lepe (Huelva). "
            "En aplicación del art. 32.6 de la Ley 7/2007 ... Informe de la Delegada Territorial por el que se otorga "
            "autorización ambiental unificada simplificada para ejecución de sistema de almacenamiento de energía "
            "5MWh/1,2MWn asociado a una instalación solar fotovoltaica existente, en el término municipal de Lepe "
            "(Huelva). Expte.: AAUS/HU/015/26."))
        self.assertEqual(o["id"], "boja:2026/230/68")
        self.assertEqual(o["solicitante"], "Polisur 2000, S.A.")
        self.assertEqual((o["municipio"], o["provincia"], o["comunidad"]), ("Lepe", "Huelva", "Andalucía"))
        self.assertEqual(o["expediente"], "AAUS/HU/015/26")
        self.assertEqual(o["estado"], "AUTORIZADA")
        self.assertIn("almacenamiento de energía", o["titulo"])
        self.assertEqual(o["enlace"], "https://www.juntadeandalucia.es/boja/2026/230/68")

    def test_promotor_en_el_texto(self):
        o = boja.a_obra(_anuncio_boja(
            "Acuerdo de 26 de octubre de 2026, de la Delegación Territorial de Sostenibilidad y Medio Ambiente en "
            "Málaga, por el que se da publicidad a la autorización ambiental unificada otorgada para el proyecto que "
            "se cita, en el término municipal de Yunquera (Málaga).",
            "se procede a dar publicidad a la Resolución ... por la que se otorga autorización ambiental unificada "
            "promovida por Verosa Proyectos y Servicios, S.L., para «Complejo turístico rural Landscape Resort», en el "
            "término municipal de Yunquera (Málaga) (AAU/MA/31/23)."))
        self.assertEqual(o["solicitante"], "Verosa Proyectos y Servicios, S.L.")
        self.assertTrue(o["titulo"].endswith("Complejo turístico rural Landscape Resort"))
        self.assertEqual(o["municipio"], "Yunquera")

    def test_particular_y_fuera(self):
        o = boja.a_obra(_anuncio_boja(
            "Anuncio de la Delegación Territorial en Córdoba, por el que se da publicidad a la autorización ambiental "
            "unificada otorgada al proyecto que se cita, en el término municipal de Córdoba.",
            "se otorga autorización ambiental unificada promovida por Juan Pérez Gómez, para el proyecto de "
            "instalación de campamento de turismo «Camp Bio», en el término municipal de Córdoba (Córdoba)."))
        self.assertIsNone(o["solicitante"])
        self.assertNotIn("Pérez", o["titulo"])
        self.assertIn("un particular", o["titulo"])
        # Prórrogas, notificaciones y permisos mineros no son obras nuevas
        for sumario in ["Resolución por la que se da publicidad a la prórroga de vigencia de la autorización ambiental "
                        "unificada otorgada al proyecto de planta solar fotovoltaica",
                        "Anuncio por el que se notifica acto administrativo referente al procedimiento de autorización "
                        "ambiental unificada que se cita",
                        "Anuncio de admisión definitiva de la solicitud de permiso de investigación minera"]:
            self.assertIsNone(boja.a_obra(_anuncio_boja(sumario, "planta solar fotovoltaica de 5 MW")), sumario)

    def test_sin_referencia_catastral(self):
        o = boja.a_obra(_anuncio_boja(
            "Resolución por la que se da publicidad a la autorización ambiental unificada otorgada en el término "
            "municipal de Cómpeta (Málaga).",
            "se otorga autorización ambiental unificada a Construcciones Sol, S.L., para la ejecución de nave agrícola "
            "en Olivilla, parcela núm. 1158, del polígono 2, con referencia catastral 29045A002011580000AS, en el "
            "término municipal de Cómpeta (Málaga)."))
        self.assertNotIn("29045A", o["titulo"])
        self.assertNotIn("polígono", o["titulo"])


class Catalunya(unittest.TestCase):
    def test_agrupa_municipios_y_estados(self):
        filas = [
            {"sol_licitud": "FUE-1", "nom": "Parc eòlic Tramuntana", "pot_ncia_mw": "112.2", "municipi": "Ascó",
             "codi_municipi": "430178", "sol_licitant": "Energía Eólica Tramontana S.L.U", "estat": "En tramitació",
             "n_m_aerogeneradors": "17"},
            {"sol_licitud": "FUE-1", "nom": "Parc eòlic Tramuntana", "pot_ncia_mw": "112.2",
             "municipi": "Bisbal de Falset, la", "codi_municipi": "430229", "sol_licitant": "Energía Eólica Tramontana S.L.U",
             "estat": "En tramitació", "n_m_aerogeneradors": "17"},
            {"sol_licitud": "FUE-2", "nom": "PSFV X", "pot_ncia_mw": "1", "municipi": "Reus", "codi_municipi": "431233",
             "sol_licitant": "Joan Simón Bonjoch", "estat": "Autoritzat", "data_pon_ncia": "2025-07-03T00:00:00.000"},
            {"sol_licitud": "FUE-3", "nom": "PSFV Y", "municipi": "Reus", "codi_municipi": "431233",
             "sol_licitant": "Solar, SL", "estat": "En servei"},
        ]
        obras = {o["expediente"]: o for o in catalunya.a_obras("eolica", filas, "2026-12-09")}
        o = obras["FUE-1"]
        self.assertEqual(o["titulo"], "Parque eólico «Parc eòlic Tramuntana» de 112,2 MW (17 aerogeneradores)")
        self.assertEqual(o["municipio"], "Ascó, la Bisbal de Falset")
        self.assertEqual((o["provincia"], o["comunidad"], o["estado"]), ("Tarragona", "Cataluña", "EN_TRAMITE"))
        self.assertEqual(o["fecha_publicacion"], "2026-12-09")
        p = obras["FUE-2"]  # una persona: no se guarda su nombre
        self.assertIsNone(p["solicitante"])
        self.assertIn("un particular", p["titulo"])
        self.assertEqual((p["estado"], p["fecha_publicacion"]), ("AUTORIZADA", "2025-07-03"))
        self.assertEqual(obras["FUE-3"]["estado"], "EN_SERVICIO")
        self.assertNotIn("EN_SERVICIO", catalunya.ACTIVOS)
        # al autorizarse, la ficha cambia de versión (para que se actualice en la base)
        self.assertGreater(p["actualizado"].replace("2025-07-03", ""), "T00:00:00Z")


class Plataforma(unittest.TestCase):
    def test_importe_adjudicado(self):
        self.assertEqual(placsp.importe_adjudicado([100, 100, 100], 120), 100)  # lotes que repiten el total
        self.assertEqual(placsp.importe_adjudicado([50, 60], 120), 110)
        self.assertIsNone(placsp.importe_adjudicado([2_357_531_666], 2_518_819))  # imposible: no se da
        self.assertEqual(placsp.importe_adjudicado([90], None), 90)
        self.assertIsNone(placsp.importe_adjudicado([], 100))

    def test_fechas_erroneas(self):
        self.assertIsNone(placsp._fecha("0026-05-18"))
        self.assertIsNone(placsp._fecha("2026-13-01"))
        self.assertEqual(placsp._fecha("2026-05-18"), "2026-05-18")
        self.assertEqual(placsp._fecha(" 2026-05-18Z"), "2026-05-18")

    def test_municipios(self):
        self.assertEqual(placsp.limpiar_municipio("Pino (O)"), "O Pino")
        self.assertEqual(placsp.limpiar_municipio("VILLANUEVA DE LA SERENA"), "Villanueva de la Serena")
        # islas, provincias y frases del pliego no son municipios; los nombres dobles se quedan en uno
        for entrada in ("Mallorca", "Cantabria", "Nacional", "Según lo establecido en el Pliego", "Tenerife"):
            self.assertIsNone(placsp.limpiar_municipio(entrada), entrada)
        self.assertEqual(placsp.limpiar_municipio("Alicante / Alacant"), "Alicante")
        self.assertEqual(placsp.limpiar_municipio("Madrid"), "Madrid")
        self.assertEqual(placsp.limpiar_municipio("Soria"), "Soria")
        # municipios con "y" en el nombre dentro de una lista del BOE
        self.assertEqual(boe._partir("Calera y Chozas y Alcolea de Tajo"), ["Calera y Chozas", "Alcolea de Tajo"])
        self.assertEqual(boe._partir("La Vid y Barrios, Aranda de Duero y Fuentespina"),
                         ["La Vid y Barrios", "Aranda de Duero", "Fuentespina"])


class Texto(unittest.TestCase):
    def test_texto_buscable(self):
        self.assertEqual(texto_buscable("Obras en Vigo (Pontevedra)."), " obras en vigo pontevedra ")
        self.assertEqual(texto_buscable("Baños, C/ Mayor"), " banos c mayor ")


class Conversacion(unittest.TestCase):
    def test_saludos_y_cortesia(self):
        for t in ["hola", "Hola bot", "buenos días", "buenas tardes jefe"]:
            self.assertTrue(_ES_SALUDO.fullmatch(norm(t)), t)
        for t in ["gracias", "muchas gracias!!", "ok gracias", "vale", "gracias majo", "gracias por todo", "👍"]:
            self.assertTrue(_ES_CORTESIA.fullmatch(norm(t)), t)
        for t in ["hola madrid", "vale, obras en Lugo", "hoteles"]:
            self.assertFalse(_ES_SALUDO.fullmatch(norm(t)) or _ES_CORTESIA.fullmatch(norm(t)), t)

    def test_ayuda_y_novedades(self):
        for t in ["ayuda", "¿qué puedes hacer?", "cómo funciona", "no sé qué poner", "menu"]:
            self.assertTrue(_ES_AYUDA.fullmatch(norm(t)), t)
        for t in ["¿qué hay nuevo?", "novedades", "lo último"]:
            self.assertTrue(_ES_NOVEDADES.fullmatch(norm(t)), t)
        self.assertFalse(_ES_AYUDA.fullmatch(norm("ayuda a domicilio en Lugo")))


class Personas(unittest.TestCase):
    def test_organizaciones_y_personas(self):
        for org in ["SUBESTACIÓ ELÈCTRICA GURB, A.I.E", "Ajuntament de Saldes", "COMUNITAT DE REGANTS GARRIGUES SUD",
                    "Javymotor, S.C.P.", "HAVING INTEREST SL"]:
            self.assertTrue(bocyl.es_organizacion(org), org)
        for nombre in ["ACCIONA", "MOLINOS DEL JALON", "RIGEL 860 ENERGÍAS", "ABRA FV",
                       "COBRA INSTALACIONES Y SERVICIOS", "Energías Renovables de Deimos, S.L."]:
            self.assertFalse(bocyl.parece_persona(nombre), nombre)
        for nombre in ["Juan Pérez Gómez", "Aurelio Cortada Jornet"]:
            self.assertTrue(bocyl.parece_persona(nombre), nombre)

    def test_dni_del_organo(self):
        # el DNI del alcalde puesto como NIF del ayuntamiento no se guarda; un CIF mal escrito, sí
        self.assertIsNone(placsp._sin_dni("17440349R"))
        self.assertIsNone(placsp._sin_dni("X1234567Z"))
        self.assertEqual(placsp._sin_dni("P1016500Y"), "P1016500Y")


class Geo(unittest.TestCase):
    def test_municipio_ine(self):
        from obras.lugares import municipio_ine
        self.assertEqual(municipio_ine("Pioz", "Guadalajara"), ("Pioz", "Guadalajara"))
        self.assertEqual(municipio_ine("Teo", comunidad="Galicia"), ("Teo", "A Coruña"))
        self.assertEqual(municipio_ine("La Puebla de Almoradiel", "Toledo"), ("La Puebla de Almoradiel", "Toledo"))
        self.assertIsNone(municipio_ine("Villanueva"))  # hay muchas: mejor nada

    def test_utm(self):
        lon, lat = geo.utm_a_grados(675950, 4613700)  # Zaragoza, junto al Pilar
        self.assertAlmostEqual(lon, -0.887, places=2)
        self.assertAlmostEqual(lat, 41.656, places=2)

    def test_respuesta_ign(self):
        raya = "-" * 44
        texto = "\n".join([
            "Results for FeatureType 'AU.AdministrativeUnit':", raya,
            "nationallevel = https://inspire.ec.europa.eu/codelist/AdministrativeHierarchyLevel/3rdOrder",
            "nationalcode = 34024400000", "nameunit = Teruel", raya,
            "nationallevel = https://inspire.ec.europa.eu/codelist/AdministrativeHierarchyLevel/4thOrder",
            "nationalcode = 34024444158", "nameunit = Mora de Rubielos", raya, ""])
        self.assertEqual(geo.leer_respuesta(texto), ("Mora de Rubielos", "44"))
        self.assertIsNone(geo.leer_respuesta("sin resultados"))

    def test_situar_varios_municipios(self):
        respuestas = iter([("Grisel", "50"), ("Tarazona", "50"), ("Grisel", "50"), None, ("Grisel", "50")])
        with mock.patch.object(geo, "_preguntar", lambda lon, lat: next(respuestas)):
            r = geo.situar([(600000, 4630000), (601000, 4631000), (602000, 4630500)], pausa=0)
        self.assertEqual(r, {"municipio": "Grisel, Tarazona", "provincia": "Zaragoza"})


class Renovables(unittest.TestCase):
    def test_ficha(self):
        o = renovables._ficha("Aragón", "eolica", "Cabigordo I", "Molinos del Ebro S.A.", 40, 9, "AUTORIZADA",
                              None, None, [], renovables.ARAGON_FICHA)
        self.assertEqual(o["titulo"], "Parque eólico «Cabigordo I» de 40 MW (9 aerogeneradores)")
        self.assertEqual((o["id"], o["comunidad"], o["solicitante"]),
                         ("aragon:eolica:cabigordo-i", "Aragón", "Molinos del Ebro S.A."))
        p = renovables._ficha("Navarra", "solar", "X", "Juan Pérez Gómez", 1, None, "EN_TRAMITE", None, None, [], "")
        self.assertIsNone(p["solicitante"])
        self.assertIn("un particular", p["titulo"])

    def test_nombres_y_errores(self):
        self.assertEqual(renovables._nombre_bonito("TUDELA II"), "Tudela II")
        self.assertEqual(renovables._nombre_bonito("PSFV CASCANTE 2"), "PSFV Cascante 2")
        self.assertEqual(renovables.leer_csv_aragon(b"<!DOCTYPE HTML><html>error</html>"), [])
        csv_texto = "\n".join(["objectid,parque,titular,potencia,shape", "1,A,B SL,3,POLYGON ((1 2))", ""])
        filas = renovables.leer_csv_aragon(csv_texto.encode("utf-8"))
        self.assertEqual(filas[0]["parque"], "A")


class Limpieza(unittest.TestCase):
    def test_catastro(self):
        from obras.texto import quitar_catastro
        self.assertEqual(quitar_catastro("solar en calle Zarzamora 30, referencia catastral 8034201VM4083S0001WX, de Burgos"),
                         "solar en calle Zarzamora 30, de Burgos")
        self.assertEqual(quitar_catastro("Subestación en la parcela 28026A002000200000DK del término de Brunete"),
                         "Subestación del término de Brunete")
        self.assertEqual(quitar_catastro("línea en el polígono 2, parcela 34 (junto a la M-208)"), "línea (junto a la M-208)")
        self.assertEqual(quitar_catastro("Planta de aglomerado, en las parcelas 265 y 348 - polígono 21"),
                         "Planta de aglomerado")
        self.assertEqual(quitar_catastro("FV Férez Solar, en las parcelas 166, 171, y 175 del polígono 17 y parcelas 9002 "
                                         "y 56 del polígono 12 del catastro de rústica"), "FV Férez Solar")
        self.assertEqual(quitar_catastro("calificación urbanística de la finca catastral polígono 14 parcela 177"),
                         "calificación urbanística")
        self.assertEqual(quitar_catastro("Nave en el polígono industrial El Henares"),
                         "Nave en el polígono industrial El Henares")
        self.assertEqual(quitar_catastro("nave en el polígono industrial Prado Marina, parcela M17"),
                         "nave en el polígono industrial Prado Marina, parcela M17")

    def test_direccion(self):
        from obras.texto import quitar_direccion
        self.assertEqual(quitar_direccion("vivienda en calle Real de Arriba, núm. 5, en Covaleda (Soria)"),
                         "vivienda, en Covaleda (Soria)")
        self.assertEqual(quitar_direccion("planta solar en el paraje Los Llanos"), "planta solar en el paraje Los Llanos")

    def test_municipio_plataforma(self):
        casos = {"PICASSENT, Valencia": "Picassent", "TM Formentera": "Formentera", "Lopera, Jaén23": "Lopera",
                 "C/ Dr Vicente Navarro Soler, 25, Benetússer": "Benetússer",
                 "Varias ubicaciones en Sedaví, Valencia, 46910": "Sedaví",
                 "Municipios incluidos en el apartado 8 del Anexo I del PCAP": None,
                 "Pobla de Vallbona, la": "La Pobla de Vallbona", "Pino (O)": "O Pino"}
        for entrada, esperado in casos.items():
            self.assertEqual(placsp.limpiar_municipio(entrada), esperado, entrada)


def _anuncio_bocm(titulo: str, texto: str) -> bytes:
    from xml.sax.saxutils import escape
    return ("<documento><metadatos><titulo>" + escape(titulo) + "</titulo><departamento></departamento></metadatos>"
            "<texto>" + escape(texto) + "</texto></documento>").encode("utf-8")


class Bocm(unittest.TestCase):
    LOCAL = {"id": "BOCM-20260623-58", "xml": "", "html": "https://www.bocm.es/bocm-20260623-58",
             "organismo": "TORREJÓN DE ARDOZ", "seccion": "III. ADMINISTRACIÓN LOCAL", "fecha": "2026-06-23"}

    def test_licencia_de_actividad_de_empresa(self):
        texto = ("III. ADMINISTRACIÓN LOCAL AYUNTAMIENTO DE TORREJÓN DE ARDOZ LICENCIAS "
                 "58Torrejón de Ardoz. Licencias. Licencia actividad Por Limpiezas Henares, S. L., se ha solicitado "
                 "licencia para el ejercicio de la actividad de almacén de productos de limpieza con oficinas en calle "
                 "Circunvalación, 80. Lo que se hace público para que quienes se consideren afectados formulen alegaciones.")
        o = bocm.a_obra(self.LOCAL, _anuncio_bocm("– Torrejón de Ardoz. Licencias. Licencia actividad", texto))
        self.assertIsNotNone(o)
        self.assertEqual((o["fuente"], o["municipio"], o["provincia"], o["comunidad"]),
                         ("bocm", "Torrejón de Ardoz", "Madrid", "Madrid"))
        self.assertIn("almacén de productos de limpieza", o["titulo"])
        self.assertEqual(o["organo"], "Ayuntamiento de Torrejón de Ardoz")

    def test_persona_en_representacion(self):
        texto = ("Licencia de actividad y registro industrial para taller de reparación de vehículos. "
                 "Solicitante: D.a Noelia Mateo García en representación de Neumáticos José Luis, S. L. "
                 "Emplazamiento: calle Romería.")
        promotor, particular = boja._promotor(texto)
        self.assertEqual((promotor, particular), ("Neumáticos José Luis, S. L.", False))
        self.assertEqual(boja._pulir("la Asociación Polígono Ganadero de Cáceres"), "Asociación Polígono Ganadero de Cáceres")
        self.assertEqual(boja._pulir("La Robla Nueva Energía, S.L."), "La Robla Nueva Energía, S.L.")
        self.assertEqual(boja._pulir("Agromarqueras, SL.."), "Agromarqueras, SL.")
        casos = {
            "cuya promotora es Doña Ana Ruiz Gil en representación de Naturgy Generacion, S.L.U.. La":
                ("Naturgy Generacion, S.L.U.", False),
            "promovido por José García Pérez, actuando en representación de la sociedad “Las Praderillas, S.L.”, para":
                ("Las Praderillas, S.L.", False),
            "promovido por Viride 2015 SL en el polígono 4, parcelas 172 y 225, paraje del Guijarral":
                ("Viride 2015 SL", False),
            "promovido por Mario Gil García, se encuentra contemplada en el anexo II": (None, True),
            "promovido por la Axencia Galega de Infraestruturas (AXI)": ("Axencia Galega de Infraestruturas", False),
            "promovido por Junta de Compensación del APE 10.23, para": ("Junta de Compensación del APE 10.23", False),
        }
        for texto, esperado in casos.items():
            self.assertEqual(boja._promotor(texto), esperado, texto)

    def test_particular_sin_direccion(self):
        texto = ("58Torrejón de Ardoz. Licencias. Licencia actividad Por D. Juan López se ha solicitado licencia para "
                 "el ejercicio de la actividad de gimnasio en la calle Mayor, número 21, planta 0, puerta 2.")
        o = bocm.a_obra(self.LOCAL, _anuncio_bocm("– Torrejón de Ardoz. Licencias. Licencia actividad", texto))
        self.assertIsNotNone(o)
        self.assertIsNone(o["solicitante"])
        self.assertNotIn("Juan", o["titulo"])
        self.assertNotIn("calle Mayor", o["titulo"])
        self.assertIn("gimnasio", o["titulo"])

    def test_eventos_fuera(self):
        texto = ("58Madrid. Licencias. Licencia actividad Solicitud de licencia de actividad para la celebración de "
                 "la actividad «Brunch» del 4 al 12 de septiembre.")
        o = bocm.a_obra(dict(self.LOCAL, organismo="MADRID"),
                        _anuncio_bocm("– Madrid. Licencias. Licencia actividad", texto))
        self.assertIsNone(o)


class Prensa(unittest.TestCase):
    def test_misma_noticia_en_varios_periodicos(self):
        from obras import noticias
        obras = [{"titulo": t} for t in (
            "Nuevo hotel en Valladolid: B&B construirá un dos estrellas con 141 habitaciones en Puente Jardín",
            "B&B Hotels desembarca por primera vez en Valladolid con un hotel de 141 habitaciones en Puente Jardín",
            "Así será el nuevo hotel de Arenales del Sol en Elche",
            "El PP rechaza por cuarta vez en Breña Baja una propuesta para una residencia de mayores",
            "Navarrete licitará por cuarta vez en dos años el proyecto de una residencia de mayores")]
        quedan = [o["titulo"] for o in noticias.quitar_repetidas(obras)]
        self.assertEqual(len(quedan), 4)
        self.assertNotIn(obras[1]["titulo"], quedan)
        # frente a lo ya guardado otros días
        self.assertEqual(noticias.quitar_repetidas(obras[2:3], ["Elche tendrá un nuevo hotel en Arenales del Sol"]), [])


class Docm(unittest.TestCase):
    SUMARIO = (
        '<h3 class = "cabeceraCategoria">III.- OTRAS DISPOSICIONES Y ACTOS</h3>'
        '<h4 class = "tituloOrganismo">Consejería de Desarrollo Sostenible</h4>'
        '<div><p class = "sumario"><a href="./descargarArchivo.do?ruta=2026/12/09/pdf/2026_8675.pdf">Medio Ambiente. '
        'Resoluci&#243;n de 26/11/2026</a>, de la Delegaci&#243;n Provincial de Desarrollo Sostenible de Cuenca, por la '
        'que se formula el informe de impacto ambiental del proyecto: Planta solar fotovoltaica h&#237;brida HFV '
        'Villanueva de la Jara 1 (expediente S478/2025/CU/00022), situado en el t&#233;rmino municipal de Villanueva de '
        'la Jara (Cuenca), cuya promotora es Energ&#237;a E&#243;lica Cefiro, SL. [NID 2026/8675]</p>'
        "<a onclick=\"javascript:abreVentanaHtml('verArchivoHtml.do?ruta=2026/12/09/html/2026_8675.html&amp;"
        "tipo=rutaDocm')\"></a></div>"
        '<div><p class = "sumario"><a href="x">Caza. Resoluci&#243;n de 07/10/2026</a>, por la que se anula el terreno '
        "cineg&#233;tico. [NID 2026/8679]</p><a onclick=\"javascript:abreVentanaHtml('verArchivoHtml.do?ruta=2026/12/"
        "09/html/2026_8679.html&amp;tipo=rutaDocm')\"></a></div>"
        '<h3 class = "cabeceraCategoria">V.- ANUNCIOS</h3>'
        '<h4 class = "tituloOrganismo">Ayuntamiento de Retuerta del Bullaque (Ciudad Real)</h4>'
        '<div><p class = "sumario"><a href="y">Anuncio de 27/11/2026</a>, del Ayuntamiento de Retuerta del Bullaque '
        '(Ciudad Real), sobre informaci&#243;n p&#250;blica del expediente de calificaci&#243;n y licencia '
        'urban&#237;stica para construcci&#243;n de una nave agr&#237;cola en pol&#237;gono 21, parcela 110. '
        "[NID 2026/8644]</p><a onclick=\"javascript:abreVentanaHtml('verArchivoHtml.do?ruta=2026/12/09/html/"
        "2026_8644.html&amp;tipo=rutaDocm')\"></a></div>")

    def test_candidatos_y_fichas(self):
        with mock.patch("obras.docm._leer", return_value=self.SUMARIO.encode("utf-8")):
            cands = docm.candidatos(date(2026, 12, 9))
        self.assertEqual([c["ruta"][-14:] for c in cands], ["2026_8675.html", "2026_8644.html"])  # la caza no
        texto = ("<html><body>DOCM [2026/8675] La Ley 2/2020 de Evaluación Ambiental concreta los proyectos que "
                 "deben ser sometidos a evaluación. Por tanto, el proyecto se debe someter a un procedimiento "
                 "simplificado.</body></html>").encode("utf-8")
        o = docm.a_obra(cands[0], texto)
        self.assertEqual(o["titulo"], "Evaluación de impacto ambiental: "
                                      "Planta solar fotovoltaica híbrida HFV Villanueva de la Jara 1")
        self.assertEqual((o["id"], o["municipio"], o["provincia"], o["comunidad"], o["solicitante"]),
                         ("docm:2026/8675", "Villanueva de la Jara", "Cuenca", "Castilla-La Mancha",
                          "Energía Eólica Cefiro, SL"))
        o = docm.a_obra(cands[1], b"<html>[2026/8644] Se somete a informacion publica.</html>")
        self.assertEqual((o["municipio"], o["provincia"]), ("Retuerta del Bullaque", "Ciudad Real"))
        self.assertIn("nave agrícola", o["titulo"])


class Dog(unittest.TestCase):
    SECCION = (
        '<p class="dog-toc-nivel-1">VI. Anuncios</p><p class="dog-toc-nivel-2">a) Administración autonómica</p>'
        '<p class="dog-toc-organismo">Consellería de Economía e Industria</p><ul><li class="dog-toc-sumario">'
        '<a href="/dog/Publicados/2026/20261110/AnuncioG0001-1_es.html" target="_self">RESOLUCIÓN de 12 de noviembre '
        'de 2026, del Departamento Territorial de Pontevedra, por la que se concede la autorización administrativa '
        'previa y de construcción de una instalación eléctrica en el ayuntamiento de Tui (expediente IN407A '
        '2026/1).</a></li></ul><ul><li class="dog-toc-sumario"><a href="/dog/Publicados/2026/20261110/'
        'AnuncioG0001-2_es.html">ANUNCIO de 3 de noviembre de 2026 por el que se notifica la resolución del '
        'expediente sancionador.</a></li></ul>'
        '<p class="dog-toc-nivel-2">c) Otros anuncios</p><ul><li class="dog-toc-sumario"><a href="/dog/Publicados/'
        '2026/20261110/AnuncioO1_es.html">ANUNCIO de información pública de la Comunidad de Montes.</a></li></ul>')

    def test_candidatos_y_ficha(self):
        paginas = [self.SECCION.encode("utf-8"), None]  # Secciones1 y fin (404)
        with mock.patch("obras.dog._leer", side_effect=paginas):
            cands = dog.candidatos(date(2026, 11, 10))
        self.assertEqual(len(cands), 1)  # ni la notificación ni "c) Otros anuncios"
        c = cands[0]
        texto = ("<html>VI. Anuncios a) Administración autonómica " + c["sumario"] + " Visto el expediente de "
                 "autorización de la instalación eléctrica promovida por Sociedad Electricista de Tui Distribuidora, "
                 "S.L., denominada LMTS y CT Teixugueira, el Departamento Territorial de Pontevedra resuelve conceder "
                 "la autorización. Ir al anterior Ir a la sección</html>").encode("utf-8")
        o = dog.a_obra(c, texto)
        self.assertEqual((o["id"], o["fuente"], o["municipio"], o["provincia"], o["comunidad"], o["solicitante"]),
                         ("dog:AnuncioG0001-1", "dog", "Tui", "Pontevedra", "Galicia",
                          "Sociedad Electricista de Tui Distribuidora, S.L."))
        self.assertEqual(dog._ayuntamientos("en los ayuntamientos de Cervo y de Xove (Lugo)"), ("Cervo, Xove", "Lugo"))
        self.assertIsNone(dog._ayuntamientos("en los ayuntamientos de Lalín y Antas de Ulla (Pontevedra y Lugo)"))
        self.assertEqual(dog._ayuntamientos("explotación porcina en O Pedrón, ayuntamiento de Vilar de Barrio (Ourense)."),
                         ("Vilar de Barrio", "Ourense"))
        self.assertEqual(dog._ayuntamientos("en el río Corzán, ayuntamiento de Negreira, A Coruña (clave 6/204/26)."),
                         ("Negreira", "A Coruña"))


class Doe(unittest.TestCase):
    SUMARIO = (
        '<p><span class="d4">IV. ANUNCIOS</span></p><p><span class="DOE2">CONSEJERÍA DE INDUSTRIA, ENERGÍA, CIENCIA Y '
        'TERRITORIO </span></p><div class="justificado"><p><span class="DOE2">Información pública.- </span><span '
        'class="DOE4">Anuncio de 20 de octubre de 2026 por el que se somete a información pública el estudio de impacto '
        'ambiental del proyecto de explotación avícola, en el término municipal de Mérida.</span> <a class="enlace_dis" '
        'href="/pdfs/doe/2026/2000o/26081858.pdf" title="PDF"></a> <a class="menu" href="../otrosFormatos/html.php?'
        'xml=2026081858&amp;anio=2026&amp;doe=2000o" title="Otros"></a></p></div><div class="justificado"><p><span '
        'class="DOE2">Notificaciones.- </span><span class="DOE4">Anuncio de notificación.</span> <a class="menu" '
        'href="../otrosFormatos/html.php?xml=2026081859&amp;anio=2026&amp;doe=2000o"></a></p></div>')
    ANUNCIO = (
        "<html><body>menú TEXTO ORIGINAL <p>Para dar cumplimiento al artículo 66.1 de la Ley 16/2015, se comunica al "
        "público en general que el estudio de impacto ambiental del proyecto de explotación avícola en régimen intensivo, "
        "promovido por Granja Cantos Blancos Sur, SL, en el término municipal de Mérida, podrá ser examinado durante 30 "
        "días. El proyecto consiste en una explotación avícola de cría y recría de gallinas ponedoras con capacidad de "
        "267.700 pollitas/ciclo. Mérida, 20 de octubre de 2026. El Director General, JUAN PÉREZ.</p> Nota: Este documento "
        "carece de valor jurídico. Subir ^ pie</body></html>").encode("utf-8")

    def test_candidatos_y_ficha(self):
        with mock.patch("obras.doe._leer", return_value=("<html>2026/ " + self.SUMARIO + "</html>").encode("utf-8")):
            cands = doe.candidatos(date(2026, 10, 28))
        self.assertEqual(len(cands), 1)  # la notificación no
        c = cands[0]
        self.assertEqual(c["q"], "xml=2026081858&anio=2026&doe=2000o")
        self.assertTrue(c["pdf"].endswith("26081858.pdf"))
        o = doe.a_obra(c, self.ANUNCIO)
        self.assertIsNotNone(o)
        self.assertEqual((o["id"], o["fuente"], o["municipio"], o["provincia"], o["comunidad"], o["solicitante"]),
                         ("doe:2026081858", "doe", "Mérida", "Badajoz", "Extremadura", "Granja Cantos Blancos Sur, SL"))
        self.assertNotIn("PÉREZ", o["titulo"])


class Boa(unittest.TestCase):
    @staticmethod
    def _doc(titulo, texto, emisor, seccion="V. Anuncios", docn="007962999"):
        return {"DOCN": docn, "FechaPublicacion": "20261201", "Seccion": seccion, "Emisor": emisor,
                "Titulo": titulo, "Texto": texto,
                "UrlPdf": "`https://www.boa.aragon.es/cgi-bin/EBOA/BRSCGI?CMD=VEROBJ&MLKOB=1477292991414´   "}

    def test_licencia_de_actividad(self):
        o = boa.a_obra(self._doc(
            "Solicitada por Shop And Roll España, S.L. licencia ambiental de actividades clasificadas...",
            "Solicitada por Shop And Roll España, S.L. licencia ambiental de actividades clasificadas para la "
            "instalación de un almacén logístico en una nave sita en el polígono industrial San Miguel, se tramita "
            "en este Ayuntamiento expediente. Se abre un periodo de información pública de quince días.",
            "AYUNTAMIENTO DE VILLANUEVA DE GÁLLEGO", seccion="VIII. Boletín Oficial de la Provincia de Zaragoza"))
        self.assertEqual((o["id"], o["fuente"], o["municipio"], o["provincia"], o["comunidad"], o["solicitante"]),
                         ("boa:007962999", "boa", "Villanueva de Gállego", "Zaragoza", "Aragón",
                          "Shop And Roll España, S.L."))
        self.assertEqual(o["organo"], "Ayuntamiento de Villanueva de Gállego")
        self.assertTrue(o["enlace"].endswith("MLKOB=1477292991414"))

    def test_descartes(self):
        # presupuestos, personal... no son proyectos; las secciones de personal tampoco se miran
        self.assertIsNone(boa.a_obra(self._doc("Aprobación inicial Presupuestos Generales 2027", "texto",
                                               "Ayuntamientos - Biscarrués - Secretaría")))
        self.assertIsNone(boa.a_obra(self._doc("Licencia ambiental de actividad para nave", "texto", "X",
                                               seccion="II. Autoridades y Personal")))
        # un particular con iniciales no aparece en el título
        o = boa.a_obra(self._doc(
            "Por este Ayuntamiento se está tramitando expediente, promovido por doña M.B.E, de...",
            "Por este Ayuntamiento se está tramitando expediente, promovido por doña M.B.E, de solicitud de "
            "licencia de actividad para ampliación de explotación avícola en el polígono 5. Información pública.",
            "AYUNTAMIENTO DE FIGUERUELAS"))
        self.assertTrue(o is None or ("doña" not in o["titulo"] and "M.B.E" not in o["titulo"]))

    def test_solicitudes_sin_personas(self):
        # la persona que firma en representación de la empresa nunca sale: se queda la empresa
        fichas = boa.a_obras(self._doc(
            "Hilario Oliva Gonzalo, en nombre y representación de Talleres Hiar, S.L., ha solicitado...",
            "Hilario Oliva Gonzalo, en nombre y representación de Talleres Hiar, S.L., ha solicitado licencia "
            "ambiental de actividad clasificada para la instalación de un taller de mecanizado, a ubicar en calle La "
            "Mora, núm. 4-8, de esta localidad. Lo que se hace público para que quienes se consideren afectados...",
            "AYUNTAMIENTO DE LA PUEBLA DE ALFINDÉN"))
        self.assertEqual(len(fichas), 1)
        o = fichas[0]
        self.assertEqual((o["titulo"], o["solicitante"], o["municipio"]),
                         ("Licencia de actividad: Taller de mecanizado, en calle La Mora, núm 4-8",
                          "Talleres Hiar, S.L.", "La Puebla de Alfindén"))
        # un particular: ni su nombre ni su dirección
        o = boa.a_obras(self._doc(
            "Licencia ambiental de actividades clasificadas ganaderas...",
            "Solicitada por Dª. ADORACIÓN CASTEL GASCON, lIcencia ambiental de actividades clasificadas ganaderas y "
            "licencia de obras para ampliación de explotación ganadera de extensivo para una capacidad de 130 vacas, "
            "con código de explotación es442360000414, SITA EN TM. TRONCHON (TERUEL), según proyecto redactado por "
            "el Ingeniero Agrónomo Dª Silvia Ferrer Roda.", "AYUNTAMIENTO DE TRONCHÓN"))[0]
        self.assertEqual(o["titulo"], "Licencia de actividad: Ampliación de explotación ganadera de extensivo para "
                                      "una capacidad de 130 vacas (promovido por un particular)")
        self.assertIsNone(o["solicitante"])

    def test_varias_solicitudes_en_un_anuncio(self):
        fichas = boa.a_obras(self._doc(
            "Anuncio relativo a solicitudes de licencias ambientales de actividad clasificada.",
            "Conforme a los datos que se expresan a continuación: Alier, S.A., ha solicitado licencia actividad "
            "clasificada para planta de reciclaje de placas de yeso laminado, con emplazamiento en Parque Tecnológico "
            "Pg. López Soriano, parcelas C1-9b. (Expediente número 65812/2024). P J. P. H. ha solicitado licencia "
            "urbanística y actividad clasificada para clínica dental, con emplazamiento en calle Alguero, 2. "
            "(Expediente número 8369/2025).", "EXCMO. AYUNTAMIENTO DE ZARAGOZA. ÁREA DE URBANISMO",
            seccion="VIII. Boletín Oficial de la Provincia de Zaragoza"))
        self.assertEqual([o["id"] for o in fichas], ["boa:007962999-1", "boa:007962999-2"])
        self.assertEqual(fichas[0]["solicitante"], "Alier, S.A.")
        self.assertEqual(fichas[1]["titulo"],
                         "Licencia urbanística y de actividad: Clínica dental (promovido por un particular)")
        self.assertNotIn("Alguero", fichas[1]["titulo"])  # la dirección de un particular no se guarda

    def test_nombres_y_formatos(self):
        self.assertTrue(boa._nombra_persona("Solicitada a esta Alcaldía por Rubén Castillo García licencia ambiental"))
        self.assertTrue(boa._nombra_persona("licencia para explotación porcina de cebo a Jesús Poza Mampel"))
        self.assertFalse(boa._nombra_persona("Solicitada por Transportes Alfredo Caballero S.L., licencia ambiental"))
        self.assertEqual(boa._acortar("ANUNCIO por el que se da publicidad a la Resolución de 14 de noviembre de 2025, "
                                      "del Instituto Aragonés de Gestión Ambiental, por la que se modifica la "
                                      "Autorización Ambiental Integrada de la granja"),
                         "modifica la Autorización Ambiental Integrada de la granja")
        o = boa.a_obras(self._doc(
            "Anuncio relativo a Servicio de Licencias de Actividad.",
            "Se abre un período de información pública. Número de expediente: 364/2026. Actividad: Bar-cafetería "
            "(III.1). Ubicación: Don Juan de Aragón, núm. 21. I. C. de Zaragoza, a 26 de enero de 2026.",
            "EXCMO. AYUNTAMIENTO DE ZARAGOZA. ÁREA DE URBANISMO"))
        self.assertEqual(o[0]["titulo"], "Licencia de actividad: Bar-cafetería, en Don Juan de Aragón, núm 21")
        from obras.lugares import municipio_ine
        self.assertEqual(municipio_ine("Villanueva de Sijena", comunidad="Aragón"), ("Villanueva de Sigena", "Huesca"))

    def test_ayuntamiento(self):
        self.assertEqual(boa._ayuntamiento("Ayuntamientos - Monzón - Secretaría"), "Monzón")
        self.assertEqual(boa._ayuntamiento("EXCMO. AYUNTAMIENTO DE ZARAGOZA. ÁREA DE URBANISMO"), "Zaragoza")
        self.assertEqual(boa._ayuntamiento("AYUNTAMIENTO DE LA PUEBLA DE ALFINDÉN"), "La Puebla de Alfindén")


class Zaragoza(unittest.TestCase):
    BASE = {"id": 8184, "title": "OBRAS DE CONSTRUCCIÓN DE UN PARQUE DE CALISTENIA EN VADORREY",
            "expediente": "DEP 11-2026", "type": {"id": 1, "title": "Obras"}, "contratoMenor": False,
            "entity": {"title": "Zaragoza Deporte"}, "status": {"title": "Adjudicación"},
            "pubDate": "2026-11-30T09:00:00", "fechaContrato": "2026-11-30T00:00:00", "lastUpdated": "2026-12-01T11:03:53",
            "importeSinIVA": 64195.68, "importeConIVA": 77676.77, "duracion": 70, "cpv": [{"id": 45212200}],
            "organoContratante": {"phone": "976 723838, 4996", "postal_code": "50013"},
            "url": "https://www.zaragoza.es/sede/servicio/contratacion-publica/8184",
            "ofertas": [{"ganador": True, "importeSinIVA": 59742.85, "fechaAdjudicacion": "2026-11-30T00:00:00",
                         "empresa": {"nombre": "INTEGRA AMBIENTAL S.L.", "nif": "B99322679", "autonomo": "N"}},
                        {"ganador": False, "empresa": {"nombre": "OTRA, S.L.", "nif": "B99376220"}}]}

    def test_ficha(self):
        o = zaragoza.a_obra(dict(self.BASE))
        self.assertEqual((o["id"], o["categoria"], o["estado"], o["municipio"], o["provincia"], o["comunidad"]),
                         ("zaragoza:8184", "obra", "ADJ", "Zaragoza", "Zaragoza", "Aragón"))
        self.assertEqual((o["adjudicataria"], o["adjudicataria_nif"], o["importe_adjudicacion"]),
                         ("INTEGRA AMBIENTAL S.L.", "B99322679", 59742.85))
        self.assertEqual((o["organo"], o["organo_telefono"], o["duracion"], o["fecha_publicacion"]),
                         ("Zaragoza Deporte", "976723838", "70 días", "2026-11-30"))

    def test_autonomo_sin_nif_y_fecha_de_plazo(self):
        c = dict(self.BASE, status={"title": "En Licitación"}, pubDate=None, fechaContrato="2026-12-21T13:00:00",
                 fechaPresentacion="2026-12-21T13:00:00", lastUpdated="2026-12-03T11:52:32", contratoMenor=True,
                 ofertas=[{"ganador": True, "empresa": {"nombre": "Autónomo", "nif": "12345678Z", "autonomo": "S"}}])
        o = zaragoza.a_obra(c)
        self.assertIsNone(o["adjudicataria_nif"])
        self.assertEqual((o["categoria"], o["estado"], o["plazo_ofertas"]), ("menor", "PUB", "2026-12-21 13:00"))
        self.assertEqual(o["fecha_publicacion"], "2026-12-03")  # no la del fin del plazo

    def test_proyectos_y_antiguos(self):
        sin_cpv = dict(self.BASE, cpv=[{"id": 79000000}])
        self.assertIsNone(zaragoza.a_obra(sin_cpv, "proyecto"))
        self.assertEqual(zaragoza.a_obra(dict(self.BASE, cpv=[{"id": 71242000}]), "proyecto")["categoria"], "proyecto")
        self.assertIsNone(zaragoza.a_obra(dict(self.BASE, pubDate="2012-03-01T00:00:00")))
        self.assertEqual(zaragoza.normalizar_expediente("0073525-23"), zaragoza.normalizar_expediente("73525-23"))
        # mismo expediente y mismo comienzo del título (en mayúsculas o no) = la misma obra
        self.assertEqual(zaragoza.clave("NR 31_2026", "REPOSICIÓN DE CÉSPED EN EL TERRENO DE JUEGO"),
                         zaragoza.clave("NR 31_2026", "Reposición de césped en el terreno"))
        self.assertNotEqual(zaragoza.clave("1/2025", "Pavimentación de la calle Mayor"),
                            zaragoza.clave("1/2025", "Reforma del pabellón"))


class Fases(unittest.TestCase):
    HOY = date(2026, 12, 10)

    def f(self, *a, **k):
        return fases.fase(*a, hoy=self.HOY, **k)

    def test_contratos(self):
        self.assertEqual(self.f("obra", "PUB", "2026-12-01"), "licitacion")
        self.assertIsNone(self.f("obra", "PUB", "2025-11-01"))  # la fuente nunca la cerró: no se sabe
        self.assertEqual(self.f("obra", "ADJ", "2026-10-01", "2026-11-20", "6 meses"), "inicio")
        self.assertEqual(self.f("obra", "ADJ", "2026-01-01", "2026-06-01", "12 meses"), "ejecucion")
        self.assertEqual(self.f("obra", "RES", "2024-01-01", "2024-02-01", "90 días"), "terminada")
        self.assertEqual(self.f("menor", "ADJ", "2026-11-01", "2026-11-20"), "inicio")
        self.assertEqual(self.f("obra", "ANUL", "2026-11-01"), "anulada")
        self.assertEqual(self.f("proyecto", "ADJ", "2026-01-01", "2026-02-01"), "proyecto")

    def test_privadas(self):
        self.assertEqual(self.f("autorizacion", "INFO_PUBLICA", "2026-11-01"), "proyecto")
        self.assertEqual(self.f("autorizacion", "AUTORIZADA", "2026-06-01"), "inicio")
        self.assertEqual(self.f("noticia", "NOTICIA", "2026-12-01"), "planificacion")
        self.assertEqual(fases.meses_de_obra("70 días"), 70 / 30.4)
        self.assertEqual(fases.meses_de_obra("2 años"), 24)

    def test_texto_libre(self):
        from obras.texto import interpretar
        self.assertEqual(interpretar("obras en ejecución en Zaragoza")["fases"], ["inicio", "ejecucion"])
        self.assertEqual(interpretar("naves en proyecto en Huesca")["fases"], ["planificacion", "proyecto"])
        self.assertEqual(interpretar("hoteles a punto de empezar")["palabras"], ["hotel"])
        self.assertNotIn("fases", interpretar("construcción de colegios en Madrid"))


class Empresas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = db.conectar(os.path.join(self.tmp.name, "o.db"))
        base = {"fuente": "estatal", "categoria": "obra", "estado": "ADJ", "provincia": "Zaragoza", "comunidad": "Aragón",
                "actualizado": "2026-11-01T00:00:00Z", "organo": "Ayuntamiento de Jaca", "organo_email": "a@jaca.es"}
        filas = [
            dict(base, id="1", titulo="Pavimento plaza", municipio="Jaca", adjudicataria="PEYCOP, S.L.",
                 adjudicataria_nif="B50991512", importe_adjudicacion=100000.0, fecha_adjudicacion="2026-11-01",
                 adjudicataria_sede="Zaragoza (50010)"),
            dict(base, id="2", titulo="Reparación calle", municipio="Sástago", adjudicataria="PEYCOP SL",
                 importe_adjudicacion=20000.0, fecha_adjudicacion="2026-10-01"),
            dict(base, id="3", titulo="Bacheo", municipio="Jaca", adjudicataria="Juan Pérez García",
                 importe_adjudicacion=5000.0, fecha_adjudicacion="2026-10-01"),
            dict(base, id="4", fuente="boa", categoria="autorizacion", estado="INFO_PUBLICA",
                 titulo="Licencia de actividad: nave", municipio="Utebo", solicitante="Peycop, S.L.",
                 fecha_publicacion="2026-11-15"),
        ]
        for f in filas:
            db.guardar_obra(self.con, f, avisar=False)

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_misma_empresa_con_y_sin_nif(self):
        c = empresas.candidatas(self.con, "peycop")
        self.assertEqual(len(c), 1)
        self.assertEqual((c[0]["nif"], c[0]["n"], c[0]["orden"]), ("B50991512", 3, "/e_b50991512"))
        d = empresas.datos(self.con, c[0], hoy=date(2026, 12, 10))
        self.assertEqual((d["ganadas"], d["importe"], d["promovidas"], d["sede"]), (2, 120000.0, 1, "Zaragoza (50010)"))
        # la orden sin NIF lleva a la ficha con NIF
        self.assertEqual(empresas.resolver(self.con, empresas.orden_para(None, "PEYCOP SL"))["nif"], "B50991512")

    def test_autonomos_sin_nombre(self):
        self.assertEqual(db.sin_personas("ACCIONA CONSTRUCCION SA; Juan Pérez Gómez"), "ACCIONA CONSTRUCCION SA; un autónomo")
        self.assertEqual(db.sin_personas("PEREZ CUEVAS ANGEL LUIS"), "un autónomo")
        self.assertEqual(db.sin_personas("JOSE RUBEN ROMERO VILLAR (JARDINERIA ROMERO)"), "un autónomo")
        for empresa in ("Excavaciones Paco", "Construcciones Hermanos Gil", "UTE ACCESOS PALENCIA", "ELECNOR",
                        "GOELIN ARQUITECTOS SLPU", "Relux Suministros para la Construcción"):
            self.assertEqual(db.sin_personas(empresa), empresa)
        # y se aplica al guardar (la ficha 3 era de un autónomo)
        self.assertEqual(self.con.execute("SELECT adjudicataria FROM obras WHERE id='3'").fetchone()[0], "un autónomo")

    def test_personas_no(self):
        # un autónomo sin forma de sociedad no tiene ficha de empresa
        self.assertEqual(empresas.candidatas(self.con, "Juan Pérez"), [])
        self.assertFalse(empresas.es_empresa("un particular"))


class Web(unittest.TestCase):
    def test_exportar(self):
        with tempfile.TemporaryDirectory() as tmp:
            con = db.conectar(os.path.join(tmp, "o.db"))
            base = {"fuente": "estatal", "categoria": "obra", "provincia": "Zaragoza", "comunidad": "Aragón",
                    "municipio": "Zaragoza", "actualizado": "2026-12-01T00:00:00Z"}
            db.guardar_obra(con, dict(base, id="a", estado="PUB", titulo="Abierta", fecha_publicacion="2026-12-01"))
            db.guardar_obra(con, dict(base, id="b", estado="RES", titulo="Vieja", fecha_publicacion="2020-01-01",
                                      fecha_adjudicacion="2020-02-01", duracion="3 meses"))
            db.guardar_obra(con, dict(base, id="c", estado="ADJ", titulo="En obras", fecha_publicacion="2026-03-01",
                                      fecha_adjudicacion="2026-05-01", duracion="12 meses"))
            partes = web.exportar(con, hoy=date(2026, 12, 10))
            con.close()
        i = {c: n for n, c in enumerate(web.CAMPOS)}
        self.assertEqual([f[i["id"]] for f in partes["vivas"]["obras"]], ["a"])
        self.assertEqual([f[i["id"]] for f in partes["ejecucion"]["obras"]], ["c"])  # la terminada no va
        f = partes["vivas"]["obras"][0]
        self.assertEqual((f[i["fase"]], round(f[i["lat"]], 1)), ("licitacion", 41.6))


class ApellidosYParcelas(unittest.TestCase):
    def test_apellidos_que_parecen_empresa(self):
        # "Company", "Solar"... son apellidos: con nombre delante es una persona
        for n in ("Jaime Company Ventura", "Inmaculada Solar Pérez", "Ana Grupo Ruiz"):
            self.assertFalse(bocyl.es_organizacion(n), n)
        for n in ("Company Ventura SL", "Planta Solar Los Llanos", "Grupo Lence", "Club Deportivo Huesca",
                  "Planta Solar Opde 5"):
            self.assertTrue(bocyl.es_organizacion(n), n)
        self.assertFalse(bocyl.parece_persona("Gunvor Biodiesel Berantevilla"))
        promotor, particular = boja._promotor("Promotor: Jaime Company Ventura Se hace público para que...")
        self.assertIsNone(promotor)
        self.assertTrue(particular)
        promotor, _ = boja._promotor("Promotor: EDISTRIBUCION REDES DIGITALES SLU Se hace público para que...")
        self.assertEqual(promotor, "EDISTRIBUCION REDES DIGITALES SLU")

    def test_varias_parcelas(self):
        from obras.texto import quitar_catastro
        self.assertEqual(quitar_catastro("Aparcamiento CIT, polígono 34, parcela 45 y 1065"), "Aparcamiento CIT")
        self.assertEqual(quitar_catastro("garaje, en el polígono 19, parcela 98 y 156, del término"),
                         "garaje, del término")
        self.assertEqual(quitar_catastro("nave en la parcela 12 a del polígono 4"), "nave")


class Boib(unittest.TestCase):
    BOLETIN = ('<span>Núm. 158 - 10 / Diciembre / 2026</span>'
               '<a rel="section" href="/eboibfront/es/2026/12372/seccion-v-anuncios/475">V</a>')
    SECCION = (
        '<h3 class="organisme">ADMINISTRACIÓN DE LA COMUNIDAD AUTÓNOMA<strong>CONSEJERÍA DEL MAR Y DEL CICLO DEL AGUA'
        '</strong></h3><ul class="resolucions"><li>\n<p>Información pública del expediente 2026/614021 relativa al '
        'proyecto de “Proyecto básico de vivienda unifamiliar aislada, piscina y garaje”, en el polígono 19, parcela '
        '98 y 156, del término municipal de Selva</p><a aria-label="HTML" rel="bookmark" '
        'href="https://www.caib.es/eboibfront/es/2026/12372/721719/informacion-publica">HTML</a></li>'
        '<li>\n<p>Aprobación inicial presupuesto municipal 2027</p><a rel="bookmark" '
        'href="https://www.caib.es/eboibfront/es/2026/12372/721720/presupuesto">HTML</a></li></ul>')
    ANUNCIO = ("<html>... de la disposición: Versión PDF Texto Promotor: Jaime Company Ventura Se hace público para "
               "que en un plazo de veinte días... Esta versión HTML se muestra sólo a efectos de consulta</html>")

    def test_candidatos_y_ficha_sin_persona(self):
        def leer(url):
            return (self.SECCION if "seccion" in url else self.BOLETIN).encode("utf-8")
        with mock.patch("obras.boib._leer", side_effect=leer):
            cands = boib.candidatos(2026, 12372, date(2026, 12, 1), date(2026, 12, 10))
        self.assertEqual(len(cands), 1)  # el presupuesto no
        self.assertEqual((cands[0]["fecha"], cands[0]["organismo"]), ("2026-12-10", "Consejería del Mar y del Ciclo del Agua"))
        [o] = boib.a_obras(cands[0], self.ANUNCIO.encode("utf-8"))
        self.assertNotIn("Jaime", str(o))
        self.assertNotIn("Company", str(o))
        self.assertIsNone(o["solicitante"])
        self.assertIn("(promovido por un particular)", o["titulo"])
        self.assertEqual((o["municipio"], o["provincia"], o["comunidad"]), ("Selva", "Illes Balears", "Illes Balears"))

    def test_acuerdos_con_varios_expedientes(self):
        c = {"organismo": "Departamento de Territorio", "fecha": "2026-12-01", "url": "https://x/es/2026/1/722856/a",
             "sumario": "Acuerdos de la Comisión Insular relativos a expedientes para la declaración de interés general"}
        texto = ("de la disposición: Versión PDF EXPEDIENTE: 1507763Q PROMOTOR: FORESIGHT ENERGY STORAGE SPAIN 4, SL "
                 "ASUNTO: proyecto de instalación de almacenaje de baterías «BESS Alcúdia I» EMPLAZAMIENTO: POLÍGONO 6, "
                 "PARCELA 407 MUNICIPIO: ALCÚDIA Con fecha de 27 de octubre... EXPEDIENTE: 99X PROMOTOR: Pere Pons "
                 "Pons ASUNTO: vivienda unifamiliar EMPLAZAMIENTO: POLÍGONO 2 MUNICIPIO: SÓLLER Visto el expediente")
        obras = boib.a_obras(c, texto.encode("utf-8"))
        self.assertEqual([(o["id"], o["municipio"]) for o in obras],
                         [("boib:2026/722856-1", "Alcúdia"), ("boib:2026/722856-2", "Sóller")])
        self.assertTrue(obras[0]["solicitante"].startswith("FORESIGHT ENERGY STORAGE SPAIN 4"))
        self.assertNotIn("Pere", str(obras[1]))


class Boc(unittest.TestCase):
    INDICE = (
        "<TITLE>BOC - 2026/240.\n    Lunes 30 de noviembre de 2026</TITLE>"
        '<h4>V. Anuncios</h4><h3 class="titboc">Otros anuncios</h3><h5>Consejería de Obras Públicas</h5>'
        '<ul><li class="justificado_boc"><a href="x.pdf"><b>4195</b></a> <a href="x.pdf">Dirección General de '
        "Energía.- Anuncio de 30 de octubre de 2026, por el que se somete a información pública la solicitud de "
        "autorización administrativa de la instalación denominada “PFV Hibridación del P.E. Doramas”, de 2,3 MW, en "
        'el término municipal de Agüimes, Gran Canaria.- Expte. ER250049.</a><a href="/boc/2026/240/4195.html">HTML'
        '</a></li></ul><ul><li class="justificado_boc"><a href="y.pdf"><b>4197</b></a> <a href="y.pdf">Servicio '
        "Canario de la Salud.- Anuncio por el que se da publicidad a las autorizaciones de compatibilidad de "
        'actividades.</a><a href="/boc/2026/240/4197.html">HTML</a></li></ul>')
    ANUNCIO = ("<html>Firma electrónica - Descargar Naturgy Renovables, S.L.U., con CIF B84160423, promueve un "
               "“PFV Hibridación del P.E. Doramas”, de 2,3 MW, en el término municipal de Agüimes, isla de Gran "
               "Canaria. © Gobierno de Canarias</html>")

    def test_indice_y_ficha(self):
        dia = date(2026, 11, 30)
        cands = boc.candidatos(self.INDICE, dia)
        self.assertEqual(len(cands), 1)  # las compatibilidades (listas de personal) no
        o = boc.a_obra(cands[0], self.ANUNCIO.encode("utf-8"))
        self.assertEqual(o["titulo"], "Información pública: PFV Hibridación del P.E. Doramas")
        self.assertEqual((o["id"], o["municipio"], o["provincia"], o["organo"]),
                         ("boc:2026/240/4195", "Agüimes", "Las Palmas", "Dirección General de Energía"))


class Bopv(unittest.TestCase):
    def test_autorizaciones_ambientales(self):
        c = {"organismo": "Departamento de Industria", "fecha": "2026-12-09", "url": "https://x/2026/12/2605247a.shtml",
             "sumario": "ANUNCIO del director de Administración Ambiental, por el que se da publicidad a resoluciones "
                        "de autorizaciones ambientales integradas y autorizaciones ambientales únicas."}
        pagina = ('<div class="colCentralinterior"> N.º 235 SOSTENIBILIDAD 5247 ANUNCIO del director... En '
                  "Vitoria-Gasteiz, a 30 de noviembre de 2026. El director. ANEXO Resolución del viceconsejero de "
                  "Medio Ambiente, por la que se revisa la Autorización Ambiental Integrada con código AAI00080 "
                  "concedida a la instalación Feralco Iberia, S.A., para la actividad de fabricación de coagulantes, "
                  "promovida por Feralco Iberia, S.A. en Alegia (Gipuzkoa). N.º Expediente: AAI00080_REV. Resolución "
                  "del viceconsejero de Medio Ambiente, por la que se formula Informe de Impacto Ambiental y se "
                  "concede Autorización Ambiental Única con código AAU01314 a la instalación Chatarrería X, para la "
                  "actividad de comercio al por mayor de chatarra, promovida por Ismael Rodrigo García Vera en "
                  "Laudio/Llodio (Araba/Álava). N.º Expediente AAU01314. Análisis documental</div>")
        a, b = bopv.a_obras(c, pagina)
        self.assertEqual((a["titulo"], a["solicitante"], a["municipio"], a["provincia"]),
                         ("Revisión de autorización ambiental: Actividad de fabricación de coagulantes",
                          "Feralco Iberia, S.A.", "Alegia", "Gipuzkoa"))
        self.assertIsNone(b["solicitante"])
        self.assertNotIn("Ismael", str(b))
        self.assertIn("un particular", b["titulo"])
        self.assertEqual(b["provincia"], "Álava")


class Recoleccion(unittest.TestCase):
    """Si la Plataforma vuelve tras semanas parada, el hueco se rellena con los ficheros mensuales."""

    def _leer(self, paginas, falla=False):
        tmp = tempfile.mkdtemp()
        con = db.conectar(os.path.join(tmp, "p.db"))
        db.guardar_marca(con, "estatal", "2026-10-20T00:00:00Z", None)
        con.commit()
        it = iter(paginas)
        meses = []

        def cargar_mes(con, fuente, mes, tmp, avisar=False):
            if falla:
                raise OSError("sin red")
            meses.append(mes)
            return {"nueva": 1, "actualizada": 0, "entradas": 1, "paginas": 1}

        with open(os.devnull, "w", encoding="utf-8") as nada, \
                mock.patch.object(placsp, "descargar", lambda *a, **k: None), \
                mock.patch.object(recolectar, "procesar_fichero", lambda *a: ("siguiente", next(it), None)), \
                mock.patch.object(recolectar, "cargar_mes", cargar_mes), \
                mock.patch("sys.stdout", new=nada):
            recolectar.recolectar_fuente(con, "estatal", 2, tmp)
        marca = db.leer_marca(con, "estatal")
        con.close()
        return meses, marca

    def test_enlaza_sin_hueco(self):
        meses, marca = self._leer([["2026-12-08T00:00:00Z"], ["2026-10-18T00:00:00Z"]])
        self.assertEqual((meses, marca), ([], "2026-12-08T00:00:00Z"))

    def test_hueco_se_rellena(self):
        meses, _ = self._leer([["2026-12-08T00:00:00Z"], ["2026-12-05T00:00:00Z"]])
        self.assertEqual(meses[:3], ["202610", "202611", "202612"])

    def test_hueco_sin_red_no_avanza(self):
        meses, marca = self._leer([["2026-12-08T00:00:00Z"], ["2026-12-05T00:00:00Z"]], falla=True)
        self.assertEqual(marca, "2026-10-20T00:00:00Z")


class Bocant(unittest.TestCase):
    PAGINA = """<span class="titulo2 margin-bottom-12">2.Autoridades y Personal</span>
<span class="spanH4">Ayuntamiento de Reoc&iacute;n</span><p>Bases de una plaza de Auxiliar Administrativo.</p>
<div><a href="verAnuncioAction.do?idAnuBlob=1" target="blank">PDF (BOC-2026-1 - 1 Kb)</a></div>
<span class="titulo2 margin-bottom-12">7.Otros Anuncios</span><span class="spanH5">7.1.Urbanismo</span>
<span class="spanH4">Consejer&iacute;a de Fomento</span><span class="spanH6">Direcci&oacute;n General de Urbanismo</span>
<p>Informaci&oacute;n p&uacute;blica del expediente de solicitud de autorizaci&oacute;n para rehabilitaci&oacute;n de
caba&ntilde;a a vivienda, en el municipio de San Roque de Riomiera. Expediente 315932.</p>
<div><a href="verAnuncioAction.do?idAnuBlob=444008" target="blank">PDF (BOC-2026-9576 - 255 Kb)</a></div>
<span class="spanH4">Ayuntamiento de Ampuero</span>
<p>Informaci&oacute;n p&uacute;blica de la aprobaci&oacute;n inicial del Acuerdo de desafectaci&oacute;n de dos locales.</p>
<div><a href="verAnuncioAction.do?idAnuBlob=3" target="blank">PDF (BOC-2026-3 - 1 Kb)</a></div>
<span class="spanH5">7.4.Particulares</span><span class="spanH4">Particulares</span>
<p>Informaci&oacute;n p&uacute;blica de licencia de actividad de bar.</p>
<div><a href="verAnuncioAction.do?idAnuBlob=4" target="blank">PDF (BOC-2026-4 - 1 Kb)</a></div>"""

    def test_candidatos_y_ficha(self):
        from obras import bocant
        cands = bocant.candidatos(self.PAGINA, date(2026, 12, 9))
        self.assertEqual([c["cve"] for c in cands], ["BOC-2026-9576"])  # ni personal, ni desafectación, ni particulares
        o = bocant.a_obra(cands[0])
        self.assertEqual(o["id"], "bocant:BOC-2026-9576")
        self.assertEqual(o["titulo"], "Autorización urbanística: Rehabilitación de cabaña a vivienda, en el "
                                      "municipio de San Roque de Riomiera")
        self.assertEqual((o["municipio"], o["provincia"], o["comunidad"]), ("San Roque de Riomiera", "Cantabria",
                                                                            "Cantabria"))
        self.assertIsNone(o["solicitante"])


class Bopa(unittest.TestCase):
    SUMARIO = """<h4>I. Principado de Asturias</h4><h5>AUTORIDADES Y PERSONAL</h5>
<h6>CONSEJERÍA DE SALUD</h6><dl><dt>Resolución por la que se convoca una plaza de licencia.&nbsp;<strong>[Cód. 2026-00001]</strong></dt></dl>
<h5>ANUNCIOS</h5><h6 style="text-transform: uppercase;">CONSEJERÍA DE CIENCIA, INDUSTRIA Y EMPLEO</h6>
<dl><dt>Información pública del almacenamiento temporal de catalizadores agotados en el Polígono Industrial de
Logrezana (Carreño), del titular AGR Catalysts Recovery, S. A. Expte. AUTO/2026/1.&nbsp;<strong>[Cód. 2026-09780]</strong></dt></dl>
<dl><dt>Anuncio público a personas interesadas desconocidas en el procedimiento de evaluación de impacto ambiental.
&nbsp;<strong>[Cód. 2026-09781]</strong></dt></dl>"""
    TEXTO = ("<html><body><p>Boletín Nº 230 del martes 01 de diciembre de 2026</p><p>Información pública del almacenamiento "
             "temporal de catalizadores agotados en el Polígono Industrial de Logrezana (Carreño), del titular AGR "
             "Catalysts Recovery, S. A. Expte. AUTO/2026/1.</p><p>Se somete a información pública la solicitud de "
             "autorización presentada por AGR Catalysts Recovery, S. A., para la instalación en el concejo de Carreño."
             "</p><p>Cód. 2026-09780. Regresar al sumario</p></body></html>").encode("utf-8")

    def test_candidatos_y_ficha(self):
        from obras import bopa
        cands = bopa.candidatos(self.SUMARIO, date(2026, 12, 1))
        self.assertEqual([c["cod"] for c in cands], ["2026-09780"])  # ni personal ni "interesados desconocidos"
        self.assertEqual(cands[0]["organismo"], "Consejería de Ciencia, Industria y Empleo")
        self.assertIn("p_r_p_dispositionDate=01%2F12%2F2026", cands[0]["url"])
        o = bopa.a_obra(cands[0], self.TEXTO)
        self.assertEqual(o["id"], "bopa:2026-09780")
        self.assertEqual(o["solicitante"], "AGR Catalysts Recovery, S. A.")
        self.assertEqual((o["municipio"], o["provincia"], o["comunidad"]), ("Carreño", "Asturias", "Asturias"))


class Bon(unittest.TestCase):
    SUMARIO = """<p>BOLETÍN Nº 240 - 1 de diciembre de 2026</p>
<p class="hd r-hn3 b-ambito">1. Comunidad Foral de Navarra</p><p class="hd r-hn4 b-seccion">1.7. Otros</p>
<p><a href="https://bon.navarra.es/es/anuncio/-/texto/2026/240/9" title="x">INFORMACIÓN PÚBLICA. Renovación de la línea
aérea a 13,2 kV "Acedo", en términos municipales de Los Arcos, Sorlada y Mues. Código de expediente: SAT11828.</a></p>
<p><a href="https://bon.navarra.es/es/anuncio/-/texto/2026/240/7" title="x">RESOLUCIÓN 207/2026, por la que se deniegan
las autorizaciones administrativas previas para las plantas solares</a></p>
<p class="hd r-hn3 b-ambito">2. Administración Local de Navarra</p>
<p class="hd r-hn4 b-seccion">2.2. Disposiciones y anuncios ordenados por localidad</p>
<p class="hd r-hn6 b-denominacion">AGOITZ / AOIZ</p>
<p><a href="https://bon.navarra.es/es/anuncio/-/texto/2026/240/20" title="x">Aprobación definitiva del Plan Especial de Actuación
Urbana para la ampliación de edificio en calle Nueva 20</a></p>"""

    def test_candidatos_y_fichas(self):
        from obras import bon
        dia = bon._fecha(self.SUMARIO)
        self.assertEqual(dia, date(2026, 12, 1))
        cands = bon.candidatos(self.SUMARIO, dia)
        self.assertEqual([c["id"] for c in cands], ["2026/240/9", "2026/240/20"])  # la denegación fuera
        self.assertEqual(cands[1]["organismo"], "Ayuntamiento de Agoitz")
        linea = bon.a_obra(cands[0], "<p>BOLETÍN Nº 240</p><p>–Solicitante: Berrueza SA.</p>".encode("utf-8"))
        self.assertEqual(linea["municipio"], "Los Arcos, Sorlada, Mues")
        self.assertEqual(linea["solicitante"], "Berrueza SA")
        casa = bon.a_obra(cands[1], "<p>El Ayuntamiento aprobó definitivamente el Plan Especial de Actuación Urbana promovido por Hermanos Moriones Esparza, "
                           "para la ampliación de altura de edificio en calle Nueva 20.</p>".encode("utf-8"))
        self.assertNotIn("Nueva 20", casa["titulo"])  # dirección de un particular fuera
        self.assertNotIn("Moriones", (casa["solicitante"] or "") + casa["titulo"])
        self.assertEqual(casa["provincia"], "Navarra")


class Dogv(unittest.TestCase):
    SUMARIO = {"fechaSumario": "10-12-2026", "disposiciones": [
        {"id": 1, "codigoInsercion": "2026/38001", "urlPdf": "/2026/12/10/pdf/2026_38001_es.pdf",
         "organismo": "Vicepresidencia Tercera", "seccion": {"descripcion": "III. ACTOS ADMINISTRATIVOS"},
         "subseccion": {"descripcion": "A) AUTORIZACIONES Y CONCESIONES"},
         "titulo": "RESOLUCIÓN de 27 de octubre de 2026, por la que se otorga a Isis Energía, SL, autorización "
                   "administrativa previa para una central fotovoltaica ubicada en Pilar de la Horadada de potencia "
                   "instalada 1,5 MW, denominada FV Los Llanos. ATALFE/2024/27/03."},
        {"id": 2, "codigoInsercion": "2026/38002", "organismo": "Conselleria de Educación",
         "seccion": {"descripcion": "III. ACTOS ADMINISTRATIVOS"}, "subseccion": {"descripcion": "B) SUBVENCIONES Y BECAS"},
         "titulo": "RESOLUCIÓN por la que se conceden ayudas para la instalación de placas"},
        {"id": 3, "codigoInsercion": "2026/38003", "organismo": "Conselleria", "seccion": {"descripcion": "II. AUTORIDADES"},
         "titulo": "RESOLUCIÓN por la que se convoca la provisión de un puesto de proyecto"}]}

    def test_candidatos_y_ficha(self):
        from obras import dogv
        cands = dogv.candidatos(self.SUMARIO, date(2026, 12, 10))
        self.assertEqual([c["id"] for c in cands], [1])  # ni subvenciones ni personal
        self.assertEqual(cands[0]["pdf"], "https://dogv.gva.es/datos/2026/12/10/pdf/2026_38001_es.pdf")
        o = dogv.a_obra(cands[0], {"texto": "<p>Isis Energía, SL, solicitó autorización para la central.</p>"})
        self.assertEqual(o["id"], "dogv:2026-38001")
        self.assertIn("Central fotovoltaica", o["titulo"])
        self.assertNotIn("ATALFE", o["titulo"])
        self.assertEqual(o["solicitante"], "Isis Energía, SL")
        self.assertEqual((o["municipio"], o["provincia"]), ("Pilar de la Horadada", "Alicante"))

    def test_sin_dogv_ese_dia(self):
        from obras import dogv
        import urllib.error
        from unittest import mock
        error = urllib.error.HTTPError("u", 440, "x", {}, None)
        with mock.patch("urllib.request.urlopen", side_effect=error):
            self.assertIsNone(dogv._json("https://dogv.gva.es/dogv-portal/dogv?date=2026-12-06&lang=es"))


class Dogc(unittest.TestCase):
    SUMARIO = {"dateDOGC": "01/12/2026", "section": [
        {"title": "Disposiciones generales", "header": [{"title": "Departamento de Territorio", "document": [
            {"title": "Edicto de 8 de septiembre de 2025, sobre un acuerdo de la Comisión Territorial de Urbanismo de "
                      "El Camp de Tarragona referente al municipio de Tarragona",
             "linkDownloadDocumentPDF": "https://x/PdfProviderServlet?documentId=11&type=01"},
            {"title": "Decreto 1/2026, de regulación del juego", "linkDownloadDocumentPDF": "x?documentId=12"}]}]},
        {"title": "Cargos y personal", "header": [{"title": "Departamento", "document": [
            {"title": "Resolución de nombramiento de proyecto", "linkDownloadDocumentPDF": "x?documentId=13"}]}]},
        {"title": "Anuncios", "header": [{"title": "Departamento de Territorio", "document": [
            {"title": "Resolución TER/1/2026, de 9 de noviembre, por la que se somete a información pública el proyecto "
                      "de la planta <i>FRV Rubí</i>, de 49 MW", "linkDownloadDocumentPDF": "x?documentId=14"},
            {"title": "Anuncio por el que se somete a información pública la relación de los bienes y los derechos "
                      "afectados por el proyecto", "linkDownloadDocumentPDF": "x?documentId=15"}]}]}]}

    def test_candidatos(self):
        from obras import dogc
        dia = dogc._fecha(self.SUMARIO)
        self.assertEqual(dia, date(2026, 12, 1))
        cands = dogc.candidatos(self.SUMARIO, dia)
        self.assertEqual([c["id"] for c in cands], ["11", "14"])  # ni decretos, ni personal, ni bienes
        self.assertEqual(cands[0]["municipio_ctu"], "Tarragona")
        self.assertNotIn("<i>", cands[1]["sumario"])

    def test_edicto_de_urbanismo(self):
        from obras import dogc
        c = dogc.candidatos(self.SUMARIO, date(2026, 12, 1))[0]
        texto = ("<p>La Comisión Territorial de Urbanismo adoptó el acuerdo siguiente:</p><p>Exp.: 2025 / 088453 / T</p>"
                 "<p>Plan especial centro de culto en el término municipal de Tarragona</p><p>Visto el expediente,"
                 " se acuerda aprobar definitivamente el Plan especial.</p>")
        o = dogc.a_obra(c, {"textDocument": texto})
        self.assertIn("Plan especial centro de culto", o["titulo"])
        self.assertEqual((o["municipio"], o["provincia"], o["comunidad"]), ("Tarragona", "Tarragona", "Cataluña"))


class Firmantes(unittest.TestCase):
    def test_quita_nombres_de_tecnicos(self):
        from obras.texto import quitar_firmantes as q
        self.assertEqual(q("Obras de la cubierta, conforme al proyecto redactado por D.LUIS GARCÍA LÓPEZ."),
                         "Obras de la cubierta, conforme al proyecto redactado por un técnico.")
        self.assertEqual(q("rehabilitación redactado por el arquitecto Álvaro Gómez Baños (Coal. nº 2.611)."),
                         "rehabilitación redactado por el arquitecto.")
        self.assertEqual(q("Proyecto firmado por Pablo Lozano Pérez con n.o de colegiado 3219 del Colegio Oficial de "
                           "Ingenieros Industriales de Madrid"), "Proyecto firmado por un técnico")
        self.assertEqual(q("redactado por el Ingeniero de Caminos, Canales y Puertos D. Juan Luis Torres Sánchez Obra "
                           "financiada"), "redactado por el Ingeniero de Caminos, Canales y Puertos Obra financiada")
        self.assertEqual(q("redactado por los arquitectos Ana Pérez Gil y Luis Mora Ruiz, en la calle"),
                         "redactado por los arquitectos, en la calle")

    def test_respeta_empresas_y_organismos(self):
        from obras.texto import quitar_firmantes as q
        for t in ("Proyecto redactado por Gestión de Planeamiento y Arquitectura, S. L",
                  "redactado por EPTISA SERVICIOS DE INGENIERIA", "proyecto redactado por Arquitectos Asociados SLP",
                  "redactado por la Oficina Técnica Municipal", "proyecto realizado por la Diputación Provincial de Soria"):
            self.assertEqual(q(t), t)


class AuditoriaDiciembre(unittest.TestCase):
    """Fallos encontrados en la auditoría del 2026-12-10 (tarde)."""

    def test_empresas_con_palabra_dudosa(self):
        for n in ("Atlántida Solar", "Vantage Towers", "Cerezo Wind", "American Tower España",
                  "Excavaciones y Transportes Hermanos Morillo"):
            self.assertTrue(bocyl.es_organizacion(n), n)
        for n in ("Jaime Company Ventura", "Inmaculada Solar Pérez"):
            self.assertFalse(bocyl.es_organizacion(n), n)

    def test_emplazamiento_no_es_notificacion(self):
        for mod in (boib, boc, bopv):
            self.assertFalse(mod._NO.search("Información pública de vivienda unifamiliar con emplazamiento en can Nadal"))
            self.assertTrue(mod._NO.search("Emplazamiento a los interesados en el recurso 12/2026"))

    def test_parcela_suelta(self):
        from obras.texto import quitar_catastro
        self.assertEqual(quitar_catastro("Vivienda y piscina con emplazamiento en sa Tallada parcela 167"),
                         "Vivienda y piscina con emplazamiento en sa Tallada")
        self.assertEqual(quitar_catastro("PFV Mallorca V Parcela 189, 190, 191, del municipio de Santa Margalida"),
                         "PFV Mallorca V, del municipio de Santa Margalida")
        plan = "Plan Especial de Ordenación Urbana de la parcela 2 del A.E. 10 Ibarreta"
        self.assertEqual(quitar_catastro(plan), plan)

    def test_titulo_final(self):
        self.assertIsNone(boja.titulo_final({"titulo": "Información pública: «"}))
        self.assertIsNone(boja.titulo_final({"titulo": "Información pública los"}))
        self.assertIsNone(boja.titulo_final({"titulo": "Y, por tanto, la aplicación del régimen previsto"}))
        self.assertEqual(boja.titulo_final({"titulo": "Modificación de autorización ambiental: Alucansa"})["titulo"],
                         "Modificación de autorización ambiental: Alucansa")
        o = boja.titulo_final({"titulo": "Anuncio de la Dirección General de Recursos Hídricos de información pública "
                                         "del «Proyecto básico de vivienda», en Llucmajor.(promovido por un particular)"})
        self.assertEqual(o["titulo"], "Información pública: Proyecto básico de vivienda, en Llucmajor (promovido por un "
                                      "particular)")
        largo = boja.titulo_final({"titulo": "Información pública: " + "nave industrial, " * 30})["titulo"]
        self.assertLessEqual(len(largo), 231)
        self.assertTrue(largo.endswith("…"))

    def test_promotor_tras_siglas(self):
        self.assertEqual(boja._cortar_nombre("Redexis GLP, SL de extensión de redes de gas"), "Redexis GLP, SL")
        self.assertEqual(boja._cortar_nombre("Comunidad de Propietarios, de conformidad con"), "Comunidad de Propietarios")
        self.assertEqual(boja._cortar_nombre("Desarrollos del Mosco, S.L, se está tramitando expediente"),
                         "Desarrollos del Mosco, S.L")

    def test_municipio_por_comienzo(self):
        from obras.lugares import municipio_ine
        self.assertEqual(municipio_ine("Ciutadella", None, "Illes Balears"), ("Ciutadella de Menorca", "Illes Balears"))


if __name__ == "__main__":
    unittest.main()
