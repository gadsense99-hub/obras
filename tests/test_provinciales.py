"""Pruebas de los boletines provinciales (Girona, Sevilla, Canarias, Tarragona, Barcelona) sin conexión."""
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from obras import bopbcn, bopcan, bopgi, bopse, boptgn  # noqa: E402
from obras.db import _es_persona, _sin_particular_final  # noqa: E402
from obras.lugares import municipio_ine  # noqa: E402
from obras.texto import norm, quitar_catastro  # noqa: E402


class Girona(unittest.TestCase):
    def test_limpia_finca(self):
        t = bopgi.limpiar("Informació pública del projecte d'actuació específica per a una nau agrícola al polígon 5, "
                          "parcel·la 12 (exp. 2026/123)")
        self.assertNotIn("parcel", t)
        self.assertNotIn("exp.", t)
        self.assertIn("nau agrícola", t)

    def test_filtros(self):
        self.assertTrue(bopgi._SI.search(norm("Aprovació inicial del projecte d'urbanització del sector Hostalnou")))
        self.assertTrue(bopgi._NO.search(norm("Correcció d'errades de l'anunci d'aprovació del projecte")))
        self.assertTrue(bopgi._NO.search(norm("Aprovació definitiva del Projecte de reparcel·lació del polígon P-76")))

    def test_ayuntamientos_de_nombre_compuesto(self):
        self.assertEqual(bopgi._municipio("Ajuntament de Cruïlles, Monells i Sant Sadurní de l'Heura", ""),
                         ("Cruïlles, Monells i Sant Sadurní de l'Heura", "Girona"))
        self.assertEqual(municipio_ine("Castell d'Aro, Platja d'Aro i s'Agaró", "Girona"),
                         ("Castell d'Aro, Platja d'Aro i s'Agaró", "Girona"))
        self.assertEqual(municipio_ine("Coruña", "A Coruña"), ("A Coruña", "A Coruña"))


class Sevilla(unittest.TestCase):
    def test_titulo(self):
        self.assertTrue(bopse.titulo("Información pública del proyecto de nave (Expte. 12/2026)").startswith(
            "Información pública: "))
        self.assertTrue(bopse._NO.search("Corrección de error del anuncio de aprobación"))


class Canarias(unittest.TestCase):
    def test_fuera(self):
        for t in ("Información pública: Expediente de nueva redistribución de los números de gobierno de la vía",
                  "Información pública: Relativa a la propuesta de adopción de la bandera municipal de Pájara",
                  "Delegar en la Consejería Insular de Cooperación Municipal la aprobación de proyectos"):
            self.assertTrue(bopcan._NO.search(t), t)
        self.assertFalse(bopcan._NO.search("Subdelegación del Gobierno: parque eólico marino"))

    def test_pulir(self):
        self.assertFalse(bopcan.pulir("Anuncio: Información pública del proyecto de nave").startswith("Anuncio"))


class Tarragona(unittest.TestCase):
    def test_organismo_con_articulo(self):
        self.assertEqual(boptgn._organismo("AJUNTAMENT LLOAR, EL"), "Ajuntament del Lloar")
        self.assertEqual(boptgn._municipio("AJUNTAMENT LLOAR, EL"), ("El Lloar", "Tarragona"))


    def test_parcelas_abreviadas_e_iniciales(self):
        self.assertEqual(bopgi.limpiar("L.C.S. sol·licita comunicació prèvia per a l'activitat de granja de caragols al "
                                       "pol. 29, parc. 112"),
                         "Un particular sol·licita comunicació prèvia per a l'activitat de granja de caragols")
        self.assertNotIn("parc.", bopgi.limpiar("Pla especial per càmping a les parc. 18, 21b i 21c del pol. 155. "
                                                "Aprovació inicial"))

    def test_expropiaciones(self):
        self.assertTrue(bopgi.descartado(norm("Projecte d'expropiació per taxació conjunta. Aprovació definitiva")))
        self.assertFalse(bopgi.descartado(norm("Projecte de sanejament de Bítem + relació de béns i drets afectats "
                                               "per l'expropiació. Aprovació inicial")))
        self.assertTrue(bopgi.descartado(norm("Atorgament de subvencions per a activitats")))


class Barcelona(unittest.TestCase):
    def test_sin_direccion_privada(self):
        self.assertEqual(bopgi.sin_adreca("Sol·licitud de llicència ambiental per a bugaderia industrial en el local "
                                          "situat al carrer Torroella, 19"),
                         "Sol·licitud de llicència ambiental per a bugaderia industrial en el local")
        self.assertEqual(bopgi.sin_adreca("Llicència per a clínica en el local situat a C. Ausiàs Marc 25, bx"),
                         "Llicència per a clínica en el local")
        poum = "Modificació puntual del POUM de Vilanova del Camí i del PGOU d'Òdena, sectors PMUr1 i PMUr2"
        self.assertEqual(bopgi.sin_adreca(poum), poum)

    PAGINA = """<div class="card-body"><h3 class="card-title h6">
        <a href="/anunci/4023334/aprovacio" class="stretched-link">Ajuntament de Barcelona. Barcelona de Serveis Municipals, SA</a>
        </h3>
        <p>Aprovació definitiva del projecte executiu d&#039;enderroc dels banys de la cota 100 de l&#039;Estadi Olímpic.</p>
        <ul><li><span class="font-weight-medium">Registre</span>: 202610190410</li>
        <li><span class="font-weight-medium">Data de publicació</span>: 09/12/2026</li></ul></div></main>"""

    def test_sumario(self):
        a = bopbcn.anuncios(self.PAGINA)
        self.assertEqual(len(a), 1)
        self.assertEqual(a[0]["registro"], "202610190410")
        self.assertEqual(a[0]["fecha"], "2026-12-09")
        o = bopbcn.a_obra(a[0])
        self.assertEqual(o["categoria"], "proyecto")
        self.assertEqual(o["municipio"], "Barcelona")
        self.assertIn("enderroc", o["titulo"])


class Particulares(unittest.TestCase):
    def test_promotor_persona(self):
        self.assertTrue(_es_persona("Henrik Feldmann"))
        for empresa in ("Cobra Concesiones", "Red Eléctrica de España", "Sea Side Hotels, S.L", "un particular"):
            self.assertFalse(_es_persona(empresa), empresa)

    def test_titulo_acabado_en_persona(self):
        self.assertEqual(_sin_particular_final("Licencia de actividad para bar (Costa Teguise) por Andrés David "
                                               "Castellanos Romero"),
                         "Licencia de actividad para bar (Costa Teguise) (promovido por un particular)")
        for t in ("Planta solar promovida por Cobra Concesiones",
                  "Reparación de la carretera de León a Santander por Cangas de Onís"):
            self.assertEqual(_sin_particular_final(t), t)

    def test_poligono_abreviado(self):
        self.assertNotIn("Polig", quitar_catastro("Nave agrícola en Polig. 3 Parcela 45, de Teba"))


if __name__ == "__main__":
    unittest.main()


class Normalizacion(unittest.TestCase):
    def test_municipio_oficial(self):
        from obras.lugares import nombre_oficial
        self.assertEqual(nombre_oficial("Jaen", "Jaén"), "Jaén")
        self.assertEqual(nombre_oficial("Mahón. Baleares", "Illes Balears"), "Maó")
        self.assertEqual(nombre_oficial("Concello de Ferrol", "A Coruña"), "Ferrol")
        self.assertEqual(nombre_oficial("Zaratán, Valladolid", "Valladolid"), "Zaratán")
        self.assertIsNone(nombre_oficial("Valladolid, Zaratán", "Valladolid"))  # dos municipios: no se toca

    def test_tipo_de_obra_no_mira_empresas(self):
        import tempfile
        from obras import consultas, db
        from obras.texto import interpretar
        with tempfile.TemporaryDirectory() as d:
            con = db.conectar(Path(d) / "x.db")
            base = {"fuente": "estatal", "categoria": "obra", "estado": "PUB", "provincia": "Las Palmas",
                    "comunidad": "Canarias", "fecha_publicacion": "2026-12-01"}
            db.guardar_obra(con, {**base, "id": "1", "titulo": "Pintura del colegio", "municipio": "Pájara",
                                  "adjudicataria": "Decoraciones Hoteleras, S.L."})
            db.guardar_obra(con, {**base, "id": "2", "titulo": "Reforma del hotel municipal", "municipio": "Pájara"})
            filas, total = consultas.buscar(con, interpretar("hoteles en Las Palmas"))
            self.assertEqual([r["id"] for r in filas], ["2"])
            filas, total = consultas.buscar(con, interpretar("decoraciones hoteleras"))
            self.assertEqual(total, 1)
            con.close()


class NuevosBoletines(unittest.TestCase):
    def test_granada_titulos(self):
        self.assertEqual(bopse.titulo("Información pública de AE PROMOVIDA POR M. JOSÉ X Y"),
                         "Información pública: Actuación extraordinaria (promovido por un particular)")
        self.assertIn("un particular", bopse.titulo("Actuación extraordinaria promovida dª. ana belén x y"))
        self.assertNotIn("particular", bopse.titulo("Licencia ambiental promovida por Áridos del Sur, S.L."))
        self.assertTrue(bopse._NO.search("Información pública: Cuenta General Ejercicio 2024"))

    def test_botha(self):
        from obras import botha
        pagina = ("<div class='titulo_bloque_resultados' id='TitSeccion3'>AYUNTAMIENTO DE AGURAIN</div>"
                  '<a id="grdAnuncios__ctl14_Hyperlink1" href="../Busquedas/Resultado.aspx?File=Boletines/2026/140/'
                  '2026_140_03419_C.xml&amp;hl=" target="_blank">Información pública de licencia de actividad para '
                  'taller de carpintería</a>')
        c = botha.candidatos(pagina, date(2026, 12, 4))
        self.assertEqual(len(c), 1)
        self.assertEqual(c[0]["organismo"], "AYUNTAMIENTO DE AGURAIN")
        self.assertTrue(c[0]["url"].endswith("2026_140_03419_C.xml"))
        for t, esperado in [
                ("Anuncio: Promovido por Iván X Y de Z consistente en la construcción de una perrera",
                 "Construcción de una perrera (promovido por un particular)"),
                ("Aprobación: Urbanización de la UE-3 promovido por Aurelio y Joaquín X",
                 "Aprobación: Urbanización de la UE-3 promovido por un particular"),
                ("Anuncio: Proyecto redactado por el Ingeniero Técnico Agrícola, Javier X Y",
                 "Anuncio: Proyecto redactado por el Ingeniero Técnico Agrícola")]:
            o = {"titulo": t, "solicitante": None, "municipio": None}
            botha.pulir(o)
            self.assertEqual(o["titulo"], esperado)
        o = {"titulo": "Parque eólico promovido por Ferosca Wind, SL", "solicitante": "Jambo Renovables, SLU. * Proyecto",
             "municipio": None}
        botha.pulir(o)
        self.assertIn("Ferosca Wind, SL", o["titulo"])
        self.assertEqual(o["solicitante"], "Jambo Renovables, SLU")

    def test_bog(self):
        from obras import bog
        pagina = ('<li class="seccion"><p>3.&nbsp; ADMINISTRACIÓN LOCAL</p><ul class="organismos">'
                  '<li class="organismo"><a name="26"> AYUNTAMIENTO DE OIARTZUN </a><ul class="anuncios"><li>'
                  '<div class="titulo_anuncio"> Licencia de actividad clasificada de gasolinera. </div>'
                  '<div class="enlace_html"><a class="descarga_html" href="../../../../../castell/bog/2026/12/09/'
                  'c2607876.htm" target="_blank">HTML</a></div></li></ul></li></ul></li>')
        c = bog.candidatos(pagina, date(2026, 12, 9))
        self.assertEqual(len(c), 1)
        self.assertEqual(c[0]["url"], "https://egoitza.gipuzkoa.eus/gao-bog/castell/bog/2026/12/09/c2607876.htm")
        self.assertEqual(c[0]["cod"], "2026-2607876")

    def test_sumarios(self):
        from obras import bopsum
        cr = ('<h3 class="admons">AYUNTAMIENTOS</h3><div><p class="clasificaciones">CAMPO DE CRIPTANA</p>'
              '<ul class="anuncios"><li id="3960"><p><a href="https://se1.dipucr.es:4443/x?doc=1" target="_blank">'
              'Solicitud de licencia para actividad calificada y obras consistente en nave industrial</a>')
        c = bopsum.ciudad_real(cr, date(2026, 12, 9))
        self.assertEqual(c[0]["organismo"], "Ayuntamiento de CAMPO DE CRIPTANA")
        o = bopse.a_obra(c[0], "bopcr")
        self.assertEqual((o["municipio"], o["provincia"], o["fuente"]), ("Campo de Criptana", "Ciudad Real", "bopcr"))
        ba = ('<p class="nivel3" >Ayuntamiento de Aceuchal</p><article><dl><dt>[ 04877]</dt><dd><span>'
              '<a href="ventana_anuncio.php?id_anuncio=1&amp;FechaSolicitada=20261209000000" title="x">Solicitud de '
              'licencia para el ejercicio de la actividad de "Imprenta/taller"</a></span>')
        c = bopsum.badajoz(ba, date(2026, 12, 9))
        self.assertEqual((c[0]["organismo"], c[0]["cve"]), ("Ayuntamiento de Aceuchal", "2026-4877"))
        co = ('[\\"$\\",\\"h2\\",null,{\\"children\\":\\"Ayuntamiento de Rute\\"}],[\\"$\\",\\"li\\",\\"1\\",'
              '{\\"className\\":\\"announcement \\",\\"children\\":[[\\"$\\",\\"p\\",null,{\\"children\\":[\\" \\",'
              '\\"Aprobación definitiva Estudio de Detalle para construcción de planta ático\\"]}],[\\"$\\",\\"p\\",null,'
              '{\\"className\\":\\"ps-2\\",\\"children\\":[\\"$\\",\\"$L11\\",null,{\\"href\\":'
              '\\"/visor-pdf/09-12-2026/BOP-A-2026-4282.pdf\\"')
        c = bopsum.cordoba(co, date(2026, 12, 9))
        self.assertEqual((c[0]["organismo"], c[0]["cve"]), ("Ayuntamiento de Rute", "BOP-A-2026-4282"))

    def test_organismo_e_islas(self):
        from obras.texto import nombre_organismo
        self.assertEqual(nombre_organismo("Departamento de economía, competitividad y empleo"),
                         "Departamento de Economía, Competitividad y Empleo")
        self.assertEqual(nombre_organismo("AYUNTAMIENTO DE IRURAIZ-GAUNA"), "Ayuntamiento de Iruraiz-Gauna")
        self.assertEqual(nombre_organismo("ADIF - Presidencia"), "ADIF - Presidencia")


class Auditoria20261211(unittest.TestCase):
    """Privacidad y lectores añadidos en la auditoría del 2026-12-11."""

    def test_pontevedra_y_castellon(self):
        from obras import bopsum
        po = ('<p class="Org">Municipal</p><li><span class="pub">Guarda, A</span><p class="sumario">'
              '<a href="/web/boppo/detalle/-/boppo/2026/12/09/2026083355">APROBACIÓN DEFINITIVA DO PLAN ESPECIAL DE '
              'INFRAESTRUTURAS NA SANGRIÑA</a></p></li><li><span class="pub">Tui</span><p class="sumario">'
              '<a href="/web/boppo/detalle/-/boppo/2026/12/09/2026083446">APROBACIÓN DO PADRÓN E LISTA COBRATORIA'
              '</a></p></li>')
        c = bopsum.pontevedra(po, date(2026, 12, 9))
        self.assertEqual([x["organismo"] for x in c], ["Concello de A Guarda"])
        o = bopse.a_obra(c[0], "bopo")
        self.assertEqual((o["municipio"], o["provincia"]), ("A Guarda", "Pontevedra"))
        self.assertEqual(bopse._lugar("Xerencia Municipal de Urbanismo do Concello de Vigo", "Pontevedra"),
                         ("Vigo", "Pontevedra"))
        self.assertEqual(bopse._lugar("Concello de Cangas De Morrazo", "Pontevedra"), ("Cangas", "Pontevedra"))

    def test_firmantes_catalan_factura_solicitante(self):
        from obras.texto import quitar_firmantes as q
        self.assertEqual(q("Projecte redactat per l’enginyer industrial Sr. Bartolomé Campos Ruiz, visat pel COEIB"),
                         "Projecte redactat per l’enginyer industrial, visat pel COEIB")
        self.assertEqual(q("redactat pel Sr. Victor Pujol i la sra. Vanessa Trique Soler, arquitectes"), "redactat pel tècnic, arquitectes")
        self.assertEqual(q("redactat pels Enginyers Sr. Claudi Quera Costa i Sr. Jordi Quera Miró."), "redactat pels Enginyers.")
        self.assertEqual(q("Obres a la Ntra. Sra. De Guadalupe"), "Obres a la Ntra. Sra. De Guadalupe")
        self.assertEqual(q("a la Llar Na Sra. Misericòrdia de Girona"), "a la Llar Na Sra. Misericòrdia de Girona")
        self.assertEqual(q("Factura Manuel Cuadros Moreno mano de obra comedor"), "Factura de un autónomo mano de obra comedor")
        self.assertEqual(q("Factura Construcciones Pérez SL"), "Factura Construcciones Pérez SL")
        self.assertEqual(q("jira-4969 - solicitante luis gomez"), "jira-4969 - solicitante")
        self.assertEqual(q("Obras según proyecto de D. Miguel Ángel Zorrilla Gascón de Gemeplus consultoría SL"),
                         "Obras según proyecto de un técnico de Gemeplus consultoría SL")
        self.assertEqual(q("Adjudicar mediante contrato menor a D. Antonio Domingo Moreno Negrete, la ejecución"),
                         "Adjudicar mediante contrato menor a un autónomo, la ejecución")
        for igual in ("Reurbanización Plaza de Don Juan Calvo", "e da Rúa de D. Manuel Duarte Tronceda en Meira",
                      "Área de salud de Don Benito Villanueva de la Serena",
                      "panteón erigido a la memoria de D. Manuel Agustín Heredia del Cementerio"):
            self.assertEqual(q(igual), igual)

    def test_dni_con_puntos_y_rega(self):
        from obras.texto import quitar_dni
        self.assertEqual(quitar_dni("contrato menor a D. Antonio Domingo Moreno Negrete, con DNI 52.584.357-D, la ejecución"),
                         "contrato menor a un autónomo, la ejecución")
        self.assertEqual(quitar_dni("para José Yeste Molina con N.I.F 2751142-K por importe"), "para un autónomo por importe")
        self.assertEqual(quitar_dni("Expediente 2026/AR46U/00000377E"), "Expediente 2026/AR46U/00000377E")
        self.assertEqual(quitar_catastro("Ampliación de explotación equina REGA: ES450690000074"),
                         "Ampliación de explotación equina")

    def test_promotor_y_solicitante(self):
        from obras.db import _sin_promotor_persona, es_prueba, limpiar_solicitante, sin_personas
        self.assertEqual(_sin_promotor_persona("Explotación porcina, promovida por Javier González Hernández, en Coria"),
                         "Explotación porcina, promovida por un particular, en Coria")
        self.assertEqual(_sin_promotor_persona("Presupuesto presentado por Juan Felipe Sahuquillo Alarcón, por importe", "menor"),
                         "Presupuesto presentado por un autónomo, por importe")
        self.assertEqual(_sin_promotor_persona("Planta promovida por Industrias López Soriano, SL. (Número"),
                         "Planta promovida por Industrias López Soriano, SL. (Número")
        self.assertEqual(limpiar_solicitante("AGROPECUARIA DEL ISABENA SL, representado por Jesús Javier Bonet Sanz"),
                         "AGROPECUARIA DEL ISABENA SL")
        self.assertEqual(limpiar_solicitante("Bernardo Llull Seguí como presidente de la Junta de Compensación"),
                         "un particular")
        self.assertEqual(limpiar_solicitante("González Costa Santiago y Perez Valle María Ángeles Comunidad de Bienes"),
                         "un particular")
        self.assertEqual(limpiar_solicitante("Áridos Pajuelo e Hijos, SL, Juan Gallardo Horrillo y Hermanos X, SL"),
                         "Áridos Pajuelo e Hijos, SL, un particular y Hermanos X, SL")
        self.assertEqual(limpiar_solicitante("Nedgia Castilla y León, S.A."), "Nedgia Castilla y León, S.A.")
        self.assertEqual(limpiar_solicitante("Edistribución Redes Digitales, SLU, calle Aznar Molina 2, 50002 Zaragoza"),
                         "Edistribución Redes Digitales, SLU")
        self.assertEqual(sin_personas("ProELECTROSONIC SL; 08891611-H"), "ProELECTROSONIC SL; un autónomo")
        self.assertTrue(es_prueba({"fuente": "autonomicas", "importe": 2.0, "titulo": "20250528 lots"}))
        self.assertTrue(es_prueba({"fuente": "autonomicas", "importe": 100.0, "titulo": "test"}))
        self.assertFalse(es_prueba({"fuente": "menores", "importe": 31.5, "titulo": "Desatasco wc consultorio"}))
        self.assertFalse(es_prueba({"fuente": "estatal", "importe": 90000.0, "titulo": "Test"}))

    def test_direccion_de_particulares(self):
        from obras.texto import quitar_direccion as q
        self.assertEqual(q("Licencia de actividad: Cafetería-panadería, en Avenida Tenor Fleta, núm 32"),
                         "Licencia de actividad: Cafetería-panadería")
        self.assertEqual(q("ampliación de edificio plurifamiliar aislado, calle Rector Joanillo, 16-18, término municipal de Andratx"),
                         "ampliación de edificio plurifamiliar aislado, término municipal de Andratx")
        self.assertEqual(q("Bar, en Calle Ludwig Van Beethoven, núm 46, local puerta 23"), "Bar")
        self.assertEqual(q("Bercianos del Real Camino (León)"), "Bercianos del Real Camino (León)")
        self.assertEqual(q("(tramo final calle Navalmoral hasta carretera)"), "(tramo final calle Navalmoral hasta carretera)")

    def test_don_suelto_y_pisos(self):
        from obras.texto import quitar_firmantes as q, quitar_piso
        self.assertEqual(q("Proyecto elaborado por Los Arquitectos D. David Benito Martín y D. Carlos Martín Calderón"),
                         "Proyecto elaborado por Los Arquitectos")
        self.assertEqual(q("proyecto técnico redactado por doña Lydia Crespo González en marzo de 2026"),
                         "proyecto técnico redactado por un técnico en marzo de 2026")
        self.assertEqual(q("Runitek Ingenieros S.L (lotes 2 a 10) y D. Miguel Ángel Untoria Agustín (lote 11) incluidos"),
                         "Runitek Ingenieros S.L (lotes 2 a 10) y un autónomo (lote 11) incluidos")
        self.assertEqual(q("redactado por el arquitecto d. alvaro salas cardero"), "redactado por el arquitecto")
        self.assertEqual(q("Adaptación vivienda d. José Manuel Castro Santana"), "Adaptación vivienda un particular")
        for igual in ("eficiencia energética en C.E.I.P. Maestro Don Camilo Hernández, de Coria",
                      "Hospital Universitario D. José Molina Orosa.", "Bar-cafetería, en Don Juan de Aragón, núm 21",
                      "cubierta de nave en el C.D. Mar de Plata.", "técnico. d. Plazo de ejecución del contrato: 5 meses",
                      "Redacción de proyecto, ejecución de obra y, operación y mantenimiento",
                      "trabajos en el campo Doña Julita de Villaverde."):
            self.assertEqual(q(igual), igual)
        self.assertEqual(quitar_piso("Reforma de la vivienda en calle Sierra Elvira 29, planta 3, letra E. Distrito"),
                         "Reforma de la vivienda en calle Sierra Elvira 29. Distrito")
        self.assertEqual(quitar_piso("Reparación de vivienda sita en C/ Venezuela 10, 1º A, de Don Benito."),
                         "Reparación de vivienda sita en C/ Venezuela 10, de Don Benito.")
        self.assertEqual(quitar_piso("Aulario para 1º y 2º ciclo de infantil"), "Aulario para 1º y 2º ciclo de infantil")
