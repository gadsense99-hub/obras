# Guía de puesta en marcha

Esta guía explica, paso a paso y sin tecnicismos, cómo dejar funcionando el **avisador de obras** en tu cuenta.
Se hace **una sola vez** y lleva unos **30 minutos**. Después funciona solo: no tienes que tener el ordenador
encendido ni pagar nada.

> **Qué necesitas**
> - Un **ordenador** con navegador (para la configuración; después basta con el móvil).
> - **Telegram** instalado (en el móvil, en el ordenador o en los dos).
> - Una dirección de **correo electrónico**.
> - **No** hace falta tarjeta de crédito ni saber programar.

> **Ahora mismo está en modo «solo web».** Solo hace falta la web privada: sigue los apartados
> [1](#1-crear-tu-cuenta-de-github), [2](#2-aceptar-el-proyecto), [5](#5-encender-las-tareas-automáticas) y
> [9](#9-tu-web-privada-mapa-y-buscador), y sáltate los del bot (3, 4, 6, 7 y 8). Telegram no hace falta.
> Si más adelante quieres también los avisos por Telegram y preguntar al bot: haz los apartados 3, 4, 6, 7 y 8 y,
> en el archivo `.github/workflows/bot.yml`, quita el `#` de las líneas `schedule:` y `- cron:` (lápiz ✏️ para
> editar → **Commit changes**).

## Índice

1. [Crear tu cuenta de GitHub](#1-crear-tu-cuenta-de-github)
2. [Aceptar el proyecto](#2-aceptar-el-proyecto)
3. [Crear tu bot de Telegram](#3-crear-tu-bot-de-telegram)
4. [Guardar la clave del bot en GitHub](#4-guardar-la-clave-del-bot-en-github)
5. [Encender las tareas automáticas](#5-encender-las-tareas-automáticas)
6. [Darte permiso para usar el bot](#6-darte-permiso-para-usar-el-bot)
7. [Comprobar que funciona](#7-comprobar-que-funciona)
8. [Elegir qué avisos quieres recibir](#8-elegir-qué-avisos-quieres-recibir)
9. [Tu web privada: mapa y buscador](#9-tu-web-privada-mapa-y-buscador)
10. [El día a día](#10-el-día-a-día)
11. [Si algo falla](#11-si-algo-falla)
12. [Lo que no hay que tocar](#12-lo-que-no-hay-que-tocar)
13. [Palabras que verás en GitHub](#13-palabras-que-verás-en-github)

---

## 1. Crear tu cuenta de GitHub

GitHub es la web donde vive el proyecto. Ahí se guardan el programa y las obras, y es GitHub quien lo pone en
marcha cada día, gratis.

1. Entra en <https://github.com/signup>.
2. Escribe tu **correo**, una **contraseña** y un **nombre de usuario** (por ejemplo `obras-tunombre`; solo letras,
   números y guiones). Apúntalo: lo vas a necesitar.
3. Resuelve la comprobación de que no eres un robot y escribe el **código** que te llega al correo.
4. Si te pregunta por un plan, elige el **gratuito** (*Free*). Las preguntas sobre para qué lo vas a usar se pueden
   saltar (*Skip*).
5. GitHub puede pedirte que actives la **verificación en dos pasos** (*two-factor authentication*). Hazlo: protege
   tu cuenta. Lo más sencillo es con una app de códigos en el móvil (Google Authenticator o Microsoft
   Authenticator). Al terminar te da unos **códigos de recuperación**: guárdalos en un sitio seguro (o imprímelos),
   porque son la única forma de entrar si pierdes el móvil.

> GitHub está en inglés. En esta guía los botones aparecen **en negrita** con el mismo nombre que verás en
> pantalla.

## 2. Aceptar el proyecto

1. Pasa tu **nombre de usuario** de GitHub a la persona que te entrega el proyecto.
2. Te llegará un **correo de GitHub** sobre la transferencia de un repositorio (*repository transfer*). Ábrelo y
   pulsa el enlace para **aceptarla**.
   - Si no lo ves, mira en la carpeta de *spam* o *promociones*.
3. Ya está: el proyecto aparece en tu cuenta. Para abrirlo, entra en <https://github.com>, pulsa tu foto (arriba
   a la derecha) → **Your repositories** y elige el proyecto.

> Guarda la dirección del proyecto en favoritos (será algo como `https://github.com/tu-usuario/nombre-del-proyecto`):
> es donde harás todos los pasos siguientes.

## 3. Crear tu bot de Telegram

El bot es el "contacto" de Telegram que te mandará los avisos y responderá a tus preguntas. Es tuyo y solo
tú decides quién puede usarlo.

1. En Telegram, busca **@BotFather**. Es el oficial de Telegram para crear bots: tiene una **marca azul de
   verificado** junto al nombre. Ábrelo y pulsa **Iniciar** (o escribe `/start`).
2. Escríbele `/newbot`.
3. Te pide un **nombre**: es el que verás en el chat. Por ejemplo: `Avisos de obras`.
4. Te pide un **usuario**: tiene que ser único en todo Telegram y **terminar en `bot`**. Por ejemplo:
   `avisos_obras_tunombre_bot`. Si ya existe, prueba otro.
5. BotFather te contesta con un mensaje que incluye:
   - un **enlace** a tu bot (`t.me/...`): ábrelo, lo necesitarás en el paso 6;
   - el **token**: una clave larga del estilo `123456789:AAH4k...`. **Cópiala entera.**

> ⚠️ **El token es como la contraseña del bot.** Quien lo tenga puede hacerse pasar por él. No se lo mandes a
> nadie, no lo publiques y no lo pegues en ningún sitio que no sea el paso 4.

*Opcional:* en BotFather puedes ponerle foto (`/setuserpic`) y una descripción (`/setdescription`).

## 4. Guardar la clave del bot en GitHub

GitHub guarda el token en una caja fuerte (*secret*): el programa puede usarlo, pero nadie puede verlo, ni
siquiera tú una vez guardado.

1. Abre el proyecto en GitHub y pulsa la pestaña **Settings** (arriba, con un engranaje ⚙️).
   - Si no la ves, pulsa los tres puntos `···` de esa fila.
2. En el menú de la izquierda, busca **Secrets and variables** y pulsa **Actions**.
3. Pulsa el botón verde **New repository secret**.
4. Rellena:
   - **Name:** `TELEGRAM_TOKEN` (exactamente así, en mayúsculas y con la barra baja).
   - **Secret:** pega el token del paso 3.
5. Pulsa **Add secret**.

> Si en la lista ya aparece un `TELEGRAM_TOKEN`, no crees otro: pulsa el lápiz ✏️ que hay a su lado
> (**Update**), pega tu token y guarda.

## 5. Encender las tareas automáticas

Las "tareas automáticas" (*workflows*) son las que cada día buscan obras y contestan al bot.

1. Pulsa la pestaña **Actions** del proyecto.
2. Si aparece un aviso con un botón verde del estilo **I understand my workflows, go ahead and enable them**,
   púlsalo.
3. En la columna de la izquierda verás cuatro tareas:

   | Tarea | Qué hace | Cuándo |
   |---|---|---|
   | **Recoger obras y avisar** | Busca obras nuevas y te manda el resumen | Cada mañana (sola) |
   | **Contestar al bot** | Lee tus mensajes y te responde | Cada 10 minutos (sola); en modo solo web, apagada |
   | **Cargar histórico** | Añade meses antiguos | Solo si la lanzas tú (no hace falta) |
   | **Pruebas** | Comprueba que el programa está bien | Sola, cuando cambia el programa |

4. Pulsa en **Recoger obras y avisar** y en **Contestar al bot**. Si en alguna sale un aviso amarillo diciendo que
   está desactivada (*This scheduled workflow is disabled*), pulsa **Enable workflow**.

## 6. Darte permiso para usar el bot

El bot es **privado**: solo contesta a los números de chat que tú autorices. Primero hay que averiguar el tuyo.

1. En Telegram, abre tu bot (con el enlace que te dio BotFather), pulsa **Iniciar** y escríbele `hola`.
2. En GitHub, pestaña **Actions** → a la izquierda **Contestar al bot** → a la derecha botón **Run workflow** →
   en el cuadrito que sale, otra vez el botón verde **Run workflow**.
   - (Si no quieres hacerlo, basta con esperar: se lanza solo cada 10 minutos.)
3. En uno a tres minutos el bot te contesta en Telegram: *🔒 Este bot es privado. Tu número de chat es
   `123456789`*. Copia ese número.
4. Vuelve a **Settings → Secrets and variables → Actions → New repository secret** y crea otro:
   - **Name:** `TELEGRAM_PERMITIDOS`
   - **Secret:** tu número de chat (solo el número).
5. Pulsa **Add secret**.

> **¿Quieres que lo use alguien más** (un socio, un compañero)? Que escriba `hola` al bot; el bot le dirá su
> número. Luego edita `TELEGRAM_PERMITIDOS` (lápiz ✏️ → **Update**) y escribe **todos** los números separados por
> comas, por ejemplo `123456789, 987654321`. Como GitHub no deja ver los secretos guardados, **apunta los números
> en algún sitio**: al actualizar hay que escribirlos todos otra vez.

## 7. Comprobar que funciona

1. Escríbele otra vez `hola` al bot y lanza **Contestar al bot** como en el paso 6 (o espera 10 minutos).
2. Ahora te tiene que dar la bienvenida. Pruébalo con una pregunta, por ejemplo:
   - `obras en Madrid`
   - `autorizaciones en Toledo este año`
3. Si te contesta con fichas de obras, **todo está bien**. 🎉

Desde ese momento, cada mañana te llegará el resumen de obras nuevas que encajen con tus filtros.

## 8. Elegir qué avisos quieres recibir

Al principio el bot te avisa de **toda España**, y eso son muchas obras (como mucho 40 fichas al día). Lo normal es
quedarte con tu zona. Escríbele al bot:

| Escribe | Para |
|---|---|
| `/zonas Málaga, Granada` | Solo esas provincias (también comunidades: `/zonas Andalucía`). `/zonas todas` = toda España |
| `/minimo 100000` | Solo obras de 100.000 € o más (vale `200k`, `1,5 millones`; `0` = sin mínimo) |
| `/tipos obras proyectos autorizaciones` | Qué tipos quieres (escribe `/tipos` para ver la lista) |
| `/adjudicaciones si` | Que te avise cuando una obra se adjudica y a qué empresa |
| `/filtros` | Ver cómo lo tienes |
| `/pausa` · `/reanudar` | Dejar de recibir avisos un tiempo y volver |
| `/ayuda` | Todo lo que sabe hacer |

Cada persona autorizada tiene sus propios filtros.

## 9. Tu web privada: mapa y buscador

Además del bot tienes una **página web** con un mapa, filtros (lugar y kilómetros alrededor, fase, tipo, importe,
fecha), la ficha de cada obra con sus contactos públicos y una lista de **obras guardadas** con notas. Se
actualiza sola cada mañana. Es **privada**: los datos van cifrados y solo se abren con una contraseña que eliges tú.

**Encenderla (una vez):**

1. En GitHub, **Settings → Secrets and variables → Actions → New repository secret**:
   - **Name:** `WEB_CLAVE`
   - **Secret:** la contraseña de la web. Que sea **larga** (12 letras o más) y **solo con letras sin tilde y
     números** (sin ñ, tildes ni espacios). Por ejemplo, tres palabras y un número: `ladrillo7tejado4grua`.
   - **Apúntala** en sitio seguro: GitHub no deja verla después.
2. **Settings → Pages** (menú de la izquierda) → en **Source** elige **GitHub Actions**.
3. **Actions → Recoger obras y avisar → Run workflow**. Cuando termine (puede tardar hasta una hora), en
   **Settings → Pages** sale la dirección de tu web, del estilo `https://tu-usuario.github.io/obras/`.
4. Ábrela en el móvil, escribe la contraseña y marca **Recordar en este dispositivo**. En el móvil puedes
   añadirla a la pantalla de inicio (menú del navegador → *Añadir a pantalla de inicio*) y queda como una app.

**Bueno saber:**
- Las **obras guardadas y las notas se quedan en ese dispositivo** (no se suben a ningún sitio). Si guardas en el
  móvil, no aparecen en el ordenador.
- La web muestra las obras **vivas** (en planificación, en proyecto, en licitación, a punto de empezar) y, al
  marcar *En ejecución*, las que están en obras.
- En el mapa, cada obra se sitúa en el **centro de su municipio**: las fuentes no dan la dirección exacta.
- Si cambias la contraseña (editando `WEB_CLAVE`), vale desde la siguiente recogida; en cada dispositivo te la
  volverá a pedir.
- Sin el secreto `WEB_CLAVE` la web no se publica (el bot funciona igual).
- Sin bot de Telegram (modo solo web), en la tarea «Recoger obras y avisar» el paso «Mandar avisos por Telegram»
  dice *Sin bot de Telegram: no se mandan avisos*: es normal. Las obras nuevas desde tu última visita se marcan
  en la web.

## 10. El día a día

**No hay que hacer nada.** Cada mañana el programa busca obras nuevas y te manda el resumen (suele llegar entre
las 7 y las 9; GitHub a veces se retrasa un poco).

Para buscar, escríbele al bot con tus palabras:

- *obras en Zaragoza por menos de 200k*
- *hoteles en Málaga este año*
- *las más grandes en Andalucía*
- *abiertas en Murcia de más de 500 mil* (en plazo para presentar ofertas)
- *ganadas por Ferrovial* · *granjas en Soria* · *naves en Pontevedra*
- *las que cierran esta semana en Valencia*

Entiende faltas de ortografía, cifras en letra y nombres de pueblos. En el archivo [README](README.md) tienes más
ejemplos y qué fuentes consulta.

> **Las respuestas tardan unos minutos**: el bot mira los mensajes cada 10 minutos. A primera hora, mientras hace
> la recogida del día, puede tardar más (hasta que termine).

> **Las fichas son un punto de partida.** Cada una trae el enlace a su origen oficial: ábrelo antes de tomar una
> decisión importante. Las **noticias** (📰) son pistas de prensa, no datos oficiales.

## 11. Si algo falla

**El bot no contesta.**
- Espera 15 minutos (y más a primera hora de la mañana, mientras recoge las obras).
- Mira la pestaña **Actions**: cada ejecución sale con ✅ si fue bien o ❌ si falló. Si **Contestar al bot** sale en
  rojo varias veces seguidas, revisa que los secretos se llaman exactamente `TELEGRAM_TOKEN` y
  `TELEGRAM_PERMITIDOS` y que el token es el de tu bot.
- Si el bot te contesta "Este bot es privado", tu número no está en `TELEGRAM_PERMITIDOS` (paso 6).

**La web no abre o dice "Contraseña incorrecta".**
- Escribe la contraseña tal cual la guardaste en `WEB_CLAVE` (distingue mayúsculas). Si la has olvidado, crea otra
  (lápiz ✏️ junto a `WEB_CLAVE` → **Update secret**) y lanza **Recoger obras y avisar**.
- Si la dirección da error 404, revisa que en **Settings → Pages** está elegido **GitHub Actions** y que la última
  **Recoger obras y avisar** salió con ✅.

**Me ha llegado un correo de GitHub diciendo que algo ha fallado** (*Run failed*).
- Casi siempre es un fallo puntual de una web oficial o de GitHub. Hay dos intentos de respaldo cada día (a media
  mañana y por la tarde) y lo que falte se recupera solo al día siguiente.
- Solo si se repite **varios días seguidos**, pide ayuda a alguien que sepa de programación y enséñale el correo.

**El resumen dice "La fuente ... no publica nada nuevo desde ...".**
- La web oficial ha dejado de publicar o no responde. No es un fallo tuyo ni del programa, y no hay que hacer nada:
  cuando vuelva, se recupera lo que falte. Este aviso llega como mucho una vez por semana.

**He perdido el token o creo que alguien lo tiene.**
1. En @BotFather escribe `/revoke`, elige tu bot y te dará un token nuevo (el viejo deja de valer).
2. En GitHub: **Settings → Secrets and variables → Actions** → lápiz ✏️ junto a `TELEGRAM_TOKEN` → pega el nuevo →
   **Update secret**.
3. Vuelve a poner tus filtros (`/zonas`, `/minimo`...): al cambiar el token se empiezan de cero.

**Alguien me pide que borre sus datos** (una persona o empresa que no quiere aparecer).
1. En el proyecto, abre el archivo `excluir.txt` y pulsa el lápiz ✏️ (**Edit this file**).
2. Añade una línea al final con su **nombre**, su **NIF** o el **identificador de la ficha** (dentro del archivo se
   explica cada caso).
3. Pulsa **Commit changes...** y otra vez **Commit changes**. Se aplica en la recogida de la mañana siguiente.

**Quiero comprobar que todo va bien.**
- Abre el archivo `data/estado.json` del proyecto: dice cuándo fue la última recogida (`ultima_ejecucion`, en hora
  universal: en invierno súmale una hora y en verano dos) y cuántas obras hay de cada tipo.

**GitHub dice que ha desactivado una tarea por inactividad.**
- No debería pasar (el programa guarda algo cada día para evitarlo), pero si pasa: pestaña **Actions** → la tarea →
  **Enable workflow**.

## 12. Lo que no hay que tocar

- **El proyecto tiene que seguir siendo público** (*Public*). Así GitHub no cobra nada. Los datos que guarda son
  públicos; tus filtros y tus números de chat van **cifrados**.
- **No borres** la publicación llamada **Datos** (en el lateral derecho del proyecto, apartado *Releases*): ahí se
  guarda la base de obras. Si se borra, se pierde el histórico.
- **No cambies el nombre** de los secretos ni borres el archivo `data/bot.db.enc` (son tus filtros, cifrados).
- **No toques** las carpetas `obras`, `scripts`, `tests` ni `.github` salvo que sepas lo que haces: es el programa.
  Si algún día alguien lo cambia, la tarea **Pruebas** comprueba que sigue funcionando (✅ = bien).
- Puedes cambiar el nombre, la foto y la descripción del bot en BotFather cuando quieras; eso no afecta a nada.

## 13. Palabras que verás en GitHub

| Palabra | Qué es |
|---|---|
| **Repository** (repositorio) | El proyecto: la "carpeta" con el programa |
| **Actions** | Las tareas automáticas que GitHub ejecuta por ti |
| **Workflow** | Cada una de esas tareas (recoger obras, contestar al bot...) |
| **Run workflow** | Lanzar una tarea a mano, sin esperar a su hora |
| **Secret** | Una clave guardada en una caja fuerte: se usa pero no se puede ver |
| **Release** | Un "paquete" de archivos; el llamado *Datos* guarda la base de obras |
| **Commit** | Guardar un cambio en un archivo del proyecto |
| **Settings** | Los ajustes del proyecto |
