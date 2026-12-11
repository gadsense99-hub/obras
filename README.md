# Buscador y avisador de obras en España

Cada mañana busca obras nuevas en fuentes públicas oficiales y te las manda por **Telegram**.
Además, puedes preguntarle al bot cuando quieras, con tus palabras: *«obras en Zaragoza por menos de 200k»*,
*«hoteles en Málaga este año»*, *«ganadas por Ferrovial»*...

Funciona solo, gratis y sin ordenador encendido: todo ocurre en GitHub.

> Ahora está en **modo solo web**: el bot de Telegram está apagado y la novedad diaria se ve en la web privada.
> Para encender el bot, ver [GUIA.md](GUIA.md) (recuadro del principio).

También tiene una **web privada** (con contraseña) con mapa, filtros por lugar y kilómetros alrededor, fase,
tipo e importe, y una lista de obras guardadas con notas.

Cada obra dice en qué **fase** está (💡 planificación, 📐 proyecto, 📣 licitación, 🚦 a punto de empezar,
🏗️ en ejecución, ✅ terminada) y, cuando la fuente lo publica, **quién la contrata** (organismo, teléfono y correo)
y **qué empresa** la ganó o la promueve, con su **ficha de empresa**: obras ganadas y promovidas, importes,
zonas, organismos con los que trabaja y enlaces para buscar su contacto y su BORME. Nunca se guardan nombres
ni datos de personas: solo empresas y organismos.

## Qué busca

| | Qué es | De dónde sale |
|---|---|---|
| 🏗️ Obras | Licitaciones públicas de obra de toda España (con presupuesto, plazo, organismo y contacto) | Plataforma de Contratación del Sector Público |
| 🔧 Menores | Contratos menores de obra pública (menos de 40.000 €) | Plataforma de Contratación |
| 📐 Proyectos | Redacción de proyectos y direcciones de obra: anuncian obras que vendrán | Plataforma de Contratación |
| 🏢 Licencias | Licencias de obra privada concedidas (de momento, solo Madrid capital) | Ayuntamiento de Madrid (datos abiertos) |
| 🔨 Reformas | Reformas privadas declaradas (solo Madrid capital) | Ayuntamiento de Madrid (datos abiertos) |
| ⚡ Autorizaciones | Proyectos privados en trámite: plantas solares, eólicos, baterías, líneas eléctricas, industria, granjas, planes urbanísticos... con el nombre del promotor. En Castilla y León y Castilla-La Mancha, además, naves, hoteles rurales, campings, antenas...; en la Comunidad de Madrid y en Aragón, licencias de actividad de talleres, naves, gimnasios, gasolineras, apartamentos turísticos... | BOE, boletines de Castilla y León, Castilla-La Mancha, Andalucía, Extremadura, Galicia, Aragón (con los de Huesca, Teruel y Zaragoza), la Comunidad de Madrid, Illes Balears, Cantabria, Asturias y Navarra (con los ayuntamientos), la Comunitat Valenciana, Cataluña, Canarias y el País Vasco, y registros de renovables de Cataluña, Aragón y Navarra |
| 🏛️ Ayto. de Zaragoza | Todos sus contratos de obra desde 2018 (con adjudicataria e importes) | Sede electrónica del Ayuntamiento de Zaragoza |
| 📰 Noticias | Proyectos privados que salen en prensa (hoteles, residencias, promociones, naves...). Son **pistas**: hay que confirmarlas | Google Noticias |

Lo que **no** puede encontrar: las reformas privadas pequeñas fuera de Madrid capital (salvo los locales que piden
licencia de actividad en la Comunidad de Madrid y en Aragón, y lo que en Castilla y León y Castilla-La Mancha necesita permiso en suelo rústico),
porque casi ningún ayuntamiento las publica en internet.

## Puesta en marcha (una sola vez, unos 30 minutos)

Sigue la **[guía paso a paso](GUIA.md)**. En resumen: crear una cuenta de GitHub y aceptar el proyecto,
crear tu bot de Telegram con @BotFather, guardar su clave en GitHub como secreto `TELEGRAM_TOKEN`,
y autorizar tu número de chat en el secreto `TELEGRAM_PERMITIDOS`.

## Cómo se usa

Escríbele al bot con normalidad:

- *obras en Zaragoza por menos de 200k*
- *hoteles en Málaga este año*
- *las más grandes en Andalucía*
- *abiertas en Murcia de más de 500 mil* (en plazo para presentar ofertas)
- *adjudicadas en Cádiz el mes pasado*
- *ganadas por Ferrovial* · *autorizaciones en Burgos* · *granjas en Soria* · *noticias de residencias en Galicia*
- *asfaltado en Talavera desde marzo* (también entiende pueblos y ciudades, no solo provincias)
- *las que cierran esta semana en Valencia* · *las más baratas en Huesca*
- *de medio millón para arriba en Galicia los últimos tres meses* · *colegios entre 100 y 300 mil*

No hace falta escribirlo perfecto: entiende cifras en letra («dos millones»), faltas en los nombres de
provincia («Zaragosa») y palabras parecidas (si buscas *asfaltado* también encuentra *pavimentación* y *bacheo*).
Cuando corrige algo, te dice cómo lo ha entendido.

Para los avisos de cada mañana:

- `/zonas Málaga, Sevilla` — provincias o comunidades (`/zonas todas` = toda España)
- `/minimo 100000` — presupuesto mínimo (también vale `200k` o `1,5 millones`; `0` = sin mínimo)
- `/tipos obras proyectos autorizaciones` — qué tipos quieres recibir
- `/adjudicaciones si` / `no` — avisarte cuando una obra se adjudica (y a qué empresa)
- `/filtros` — ver cómo lo tienes · `/pausa` y `/reanudar` — parar o volver a recibir avisos
- `/nuevas` — lo último que encaja · `/empresa Nombre o NIF` — ficha de una empresa · `/ayuda`
- Por fase: *obras en ejecución en Zaragoza*, *naves en proyecto en Huesca*, *a punto de empezar en Teruel*

Las respuestas tardan **unos minutos** (el bot mira los mensajes cada 10 minutos; a primera hora,
mientras hace la recogida del día, puede tardar más).

## Si algo pasa

Mira el apartado **[Si algo falla](GUIA.md#11-si-algo-falla)** de la guía: bot que no contesta, correos de
GitHub, fuentes paradas, token perdido, peticiones de borrado de datos...

## Fuentes y licencias

Todos los datos son información pública reutilizable, y cada ficha enlaza a su origen:

- Plataforma de Contratación del Sector Público (Ministerio de Hacienda), datos abiertos.
- Agencia Estatal Boletín Oficial del Estado, API de datos abiertos del BOE.
- Junta de Castilla y León, «Boletín Oficial de Castilla y León», datos abiertos (licencia CC BY 4.0).
- Junta de Andalucía, «Boletín Oficial de la Junta de Andalucía», API de datos abiertos.
- Comunidad de Madrid, «Boletín Oficial de la Comunidad de Madrid», sumarios y anuncios en XML.
- Junta de Extremadura, «Diario Oficial de Extremadura», sumarios y anuncios en HTML.
- Junta de Comunidades de Castilla-La Mancha, «Diario Oficial de Castilla-La Mancha», sumarios y disposiciones en HTML.
- Xunta de Galicia, «Diario Oficial de Galicia», sumarios y anuncios en HTML (en castellano).
- Gobierno de Aragón, «Boletín Oficial de Aragón» (con los boletines oficiales de las provincias de Huesca, Teruel
  y Zaragoza), API de datos abiertos en JSON.
- Govern de les Illes Balears, «Butlletí Oficial de les Illes Balears / Boletín Oficial de las Illes Balears»,
  sumarios y anuncios en HTML.
- Gobierno de Canarias, «Boletín Oficial de Canarias», sumarios y anuncios en HTML.
- Gobierno Vasco, «Boletín Oficial del País Vasco», sumarios y anuncios en HTML.
- Gobierno de Cantabria, «Boletín Oficial de Cantabria», sumarios en HTML.
- Principado de Asturias, «Boletín Oficial del Principado de Asturias», sumarios y anuncios en HTML.
- Gobierno de Navarra, «Boletín Oficial de Navarra», sumarios y anuncios en HTML.
- Generalitat Valenciana, «Diari Oficial de la Generalitat Valenciana», servicio de datos del portal del DOGV.
- Generalitat de Catalunya, «Diari Oficial de la Generalitat de Catalunya», servicio de datos del portal del DOGC.
- Diputaciones de Barcelona, Girona, Tarragona y Sevilla y Cabildos/Diputaciones de Las Palmas y Santa Cruz de Tenerife,
  «Boletín Oficial de la Provincia», sumarios y anuncios en HTML (anuncios de los ayuntamientos).
- Generalitat de Catalunya, Departament de Territori, Habitatge i Transició Ecològica: «Plantes solars
  fotovoltaiques» y «Parcs eòlics de Catalunya» (portal de dades obertes).
- Gobierno de Aragón, «Energías renovables en Aragón» (Aragón Open Data / ICEARAGON, CC BY 4.0).
- Gobierno de Navarra, «Plantas solares fotovoltaicas en tramitación» y «Parques eólicos en tramitación» (IDENA, CC BY 4.0).
- Instituto Geográfico Nacional, servicio de unidades administrativas (para saber en qué municipio cae un proyecto).
- Ayuntamiento de Madrid, portal de datos abiertos (licencias urbanísticas y declaraciones responsables).
- Google Noticias (titulares y enlaces a los medios; el contenido es de cada medio).
- Instituto Nacional de Estadística, relación de municipios.
- Ayuntamiento de Zaragoza, sede electrónica: API de contratación pública.
- Wikidata (CC0): coordenadas de los municipios para el mapa.
- Mapa: © colaboradores de OpenStreetMap (ODbL), con la librería Leaflet (BSD-2) y Leaflet.markercluster (MIT).

## Importante

- **El proyecto debe seguir siendo público.** Así GitHub no cobra nada. Los datos que guarda son públicos; tus filtros
  y tu número de chat van cifrados. Los datos de la web solo se abren con tu contraseña (`WEB_CLAVE`).
- **No borres** la publicación llamada *datos* (en *Releases*): ahí se guarda la base de obras.
- Los datos vienen de fuentes oficiales y se muestran tal cual se publican. Las noticias son pistas, no datos oficiales.
  Antes de una decisión importante, abre el enlace de la ficha y compruébalo.
- Los contactos que aparecen son los que publica el propio organismo o empresa. Úsalos solo para fines profesionales.
