# Registro de decisiones (ADR)

Formato: contexto → decisión → consecuencias. Una decisión nueva se agrega al final. Una que cambia se marca como *Reemplazada por ADR-NNN* o *Actualizada por ADR-NNN*; no se borra.

Las ADR-001 a ADR-018 se tomaron entre el 2026-10-27 y el 2026-11-01, cuando JobBot era una herramienta de uso personal. La ADR-019 define la versión pública.

---

## ADR-001 — Python + Playwright

- **Fecha:** 2026-10-27. *Actualizada por ADR-019.*
- **Contexto:** los formularios de los ATS modernos son aplicaciones de una sola página, y el ecosistema reutilizable para buscar empleo está sobre todo en Python.
- **Decisión:** Python ≥ 3.11 con `uv`. HTTP con `httpx`. Playwright se planeó para el envío de postulaciones.
- **Consecuencias:** un solo lenguaje. Con la ADR-019 no hay envío: Playwright queda solo para generar los CV en PDF, como extra opcional (`resumes`).

## ADR-002 — SQLite como estado

- **Fecha:** 2026-10-27.
- **Contexto:** un usuario y un proceso a la vez.
- **Decisión:** SQLite (modo WAL) con `sqlite3` de la biblioteca estándar y migraciones por `PRAGMA user_version`. Sin ORM.
- **Consecuencias:** cero infraestructura. Cada usuario tiene su propia base en `JOBBOT_HOME/data/jobbot.db` y el respaldo es copiar un archivo.

## ADR-003 — Sin evasión anti-bot

- **Fecha:** 2026-10-27.
- **Contexto:** saltarse CAPTCHAs y fingerprinting viola los términos de uso de los sitios, arriesga las cuentas del usuario y es técnicamente frágil.
- **Decisión:** `User-Agent` honesto, sin stealth, sin resolvedores de CAPTCHA, sin fingerprint spoofing ni proxies rotativos. Si un sitio bloquea o muestra un challenge, esa fuente se detiene y se avisa al usuario.
- **Consecuencias:** menos cobertura en sitios que bloquean bots, compensada con fuentes que tienen API pública y con las alertas por correo.
- **Actualización 2026-11-17:**
  - Desde el 2026-11-16, Cloudflare pide una verificación de navegador a parte de las empresas de Workday (`docs/platforms/workday.md`).
  - Antes, `HttpClient` trataba esa respuesta como un 429 cualquiera y reintentaba tres veces. Ahora la reconoce (`cf-mitigated: challenge` o el texto de la página) y lanza `ChallengeError` sin reintentar: esa fuente se detiene en la corrida.
  - El informe la explica como «Bloqueo anti-bots». Todos los errores de fuente se explican igual: primero qué pasó en palabras simples y al final el detalle técnico corto (`pipeline.describe_error`).
- **Actualización 2026-11-18:** un bloqueo detiene toda la plataforma en esa corrida, y Workday se consulta una vez al día (ADR-032).

## ADR-004 — Adapters deterministas por fuente

- **Fecha:** 2026-10-27. *Parte de envío reemplazada por ADR-019.*
- **Contexto:** pocos ATS concentran la mayoría de vacantes.
- **Decisión original:** un adapter por ATS, probado con fixtures. Para el envío en ATS desconocidos se planeó un modelo de lenguaje que navegara el sitio, siempre en modo de prueba.
- **Decisión vigente:** un adapter determinista por fuente de descubrimiento, probado con fixtures y sin red. No hay envío (ADR-019).
- **Consecuencias:** tests reproducibles y costo cero por consulta.

## ADR-005 — LinkedIn, Indeed y Wellfound sin automatización

- **Fecha:** 2026-10-27.
- **Contexto:** sus términos prohíben la automatización, y la cuenta de LinkedIn suele ser el activo profesional más valioso de quien busca empleo.
- **Decisión:** LinkedIn solo en modo asistido: sus alertas llegan al correo del usuario, JobBot las lee y el usuario postula. Indeed solo por sus alertas de correo (ADR-013). Wellfound se descarta (ADR-007).
- **Consecuencias:** JobBot nunca toca esas cuentas.

## ADR-006 — Envío autónomo con umbral de confianza

- **Fecha:** 2026-10-27. *Reemplazada por ADR-019.*
- **Contexto:** se buscaba reducir la intervención manual, pero un modelo de lenguaje puede inventar experiencia.
- **Decisión original:** enviar solo si todas las respuestas salían de `profile/` o eran texto validado contra `facts.yaml`, con confianza ≥ 0,85; si no, estado `NEEDS_INPUT` y una pregunta al usuario.
- **Consecuencias:** el envío se descartó en la ADR-019. Sigue vigente el principio: **nunca inventar datos del usuario**; si falta algo, se pregunta (grill-me) y la respuesta queda en `profile/`.

## ADR-007 — Prioridad de plataformas por valor × facilidad

- **Fecha:** 2026-10-27.
- **Contexto:** ordenar las fuentes por facilidad técnica ponía primero a Greenhouse, Lever y RemoteOK, que publican sobre todo roles de startups de EE. UU. con seniority o permiso de trabajo que un perfil junior en Latinoamérica no suele tener.
- **Decisión:** orden para el preset de Costa Rica: multinacionales con sitio de empleo propio (Workday y otros) → agencias de staffing → LinkedIn (asistido) → CompuTrabajo → BPO de soporte bilingüe → elempleo → bolsas remotas (Get on Board, Remotive, Jobicy, Himalayas) → Greenhouse / Lever / Ashby → Indeed (solo correo). Se descartan Wellfound y Encuentra24. Detalle en [`job-search.md`](job-search.md).
- **Consecuencias:** el descubrimiento empezó por Workday. Greenhouse y Lever se mantienen porque su API es simple y sirve para empresas que el usuario agregue.

## ADR-008 — Documentación mínima

- **Fecha:** 2026-10-27. *Actualizada por ADR-019.*
- **Contexto:** muchos documentos vacíos o solapados por adelantado hacen que nadie sepa cuál leer.
- **Decisión:** en la raíz, `README.md` (inglés) y `README.es.md` (qué es y cómo usarlo), `CONTRIBUTING.md` (reglas), `SECURITY.md` y `ROADMAP.md` (planes). En `docs/`, solo documentos con contenido real. Los valores que lee el bot viven en los YAML de configuración y nunca se copian en Markdown.
- **Consecuencias:** cada pregunta tiene un solo archivo que la responde.

## ADR-009 — Familias de roles

- **Fecha:** 2026-10-27.
- **Contexto:** una misma persona puede buscar en más de un área, por ejemplo soporte TI como búsqueda principal y datos como secundaria, con un CV distinto para cada una.
- **Decisión:** los filtros de título se agrupan en familias en `search.yaml: role_families`. Cada familia tiene `priority` (`primary` o `secondary`), su variante de CV (`cv:`) y un nombre opcional para mostrar (`label`). Cada vacante guarda su `role_family` (migración 2). Las exclusiones globales (seniority, ventas) aplican a todas.
- **Consecuencias:** `jobbot jobs --family <familia>` separa las búsquedas. Si un título encaja en dos familias, gana la principal.

## ADR-010 — CV generados desde el perfil

- **Fecha:** 2026-10-27. *Actualizada por ADR-019.*
- **Contexto:** cuando cada CV se edita a mano por separado, terminan contradiciéndose en niveles, certificaciones y fechas.
- **Decisión:** el contenido de cada variante vive en `profile/resumes/<variante>.yaml` (español e inglés) y `jobbot resumes` genera los PDF con una plantilla HTML y Chromium (Playwright). El contacto sale de `profile/private/contact.yaml`. Las afirmaciones prohibidas u obligatorias de cada usuario (por ejemplo, una certificación no aprobada que no puede aparecer como obtenida) se declaran en `profile/resumes/checks.yaml`, como listas `forbidden` y `required` de reglas `{pattern, reason}`. Si algún CV rompe una regla, el comando no genera ningún PDF.
- **Consecuencias:** un cambio de perfil se refleja en todos los CV con un comando. Los PDF quedan en `JOBBOT_HOME`, fuera del repositorio.

## ADR-011 — Sitios que bloquean bots y APIs con límite de uso

- **Fecha:** 2026-10.
- **Contexto:** CompuTrabajo responde 403 a cualquier cliente automatizado, incluso al pedir `robots.txt`. Remotive pide en sus términos un máximo de unas 4 consultas al día.
- **Decisión:** un sitio que bloquea al bot no se fuerza (ADR-003): CompuTrabajo entra por sus alertas de correo. Las fuentes con límite declaran `min_hours_between_runs` y el pipeline las omite si se consultaron hace menos, usando `last_seen_at` de la base (desde ADR-032, la última consulta de su plataforma). Para reaplicar filtros sin volver a consultar los sitios existe `jobbot rescreen`, que permite la transición `SKIPPED → DISCOVERED`.
- **Consecuencias:** se respetan los términos de cada fuente, y ajustar `search.yaml` no obliga a borrar la base.

## ADR-012 — Alertas por correo con Gmail de solo lectura

- **Fecha:** 2026-10.
- **Contexto:** LinkedIn prohíbe automatizar (ADR-005) y CompuTrabajo bloquea bots (ADR-011), pero ambos envían alertas de empleo al correo del usuario.
- **Decisión:** leer esas alertas desde Gmail con OAuth de app de escritorio y el permiso `gmail.readonly`, en vez de IMAP con contraseña. Cada usuario crea su propio cliente OAuth. La búsqueda se limita a los remitentes configurados y a los últimos `lookback_days`. Las vacantes entran como `email:<sitio>`. Si falta la configuración, la fuente se reporta como "sin configurar", no como error. `jobbot alerts-sample` guarda un correo real para ajustar los lectores.
- **Consecuencias:** cero contacto con LinkedIn y CompuTrabajo; el acceso se revoca desde la cuenta de Google. En estado de Prueba, Google vence la autorización más o menos cada 7 días. Las vacantes de correo no traen descripción, así que los filtros de descripción no aplican.

## ADR-013 — elempleo y Jibe directos; Indeed solo por correo

- **Fecha:** 2026-10-27.
- **Contexto:** el `robots.txt` de elempleo permite sus listados de búsqueda, y sus alertas por correo no siempre traen vacantes. Algunas empresas publican en Jibe, que tiene API pública y pide `crawl-delay: 5`. Indeed usa Cloudflare y enlaces de rastreo opacos.
- **Decisión:**
  - **elempleo:** se lee el listado público (`/cr/ofertas-empleo/<búsqueda>`) como máximo cada 12 h y con 5 s entre páginas. Además existe `email:elempleo`, que usa el mismo ID (`ats=elempleo`) para no duplicar.
  - **Jibe:** fuente `jibe`, filtrada por país en el código, con 5 s entre consultas.
  - **Indeed:** solo por alertas de correo. Si un enlace trae el ID de la vacante (`jk`), se usa la URL canónica; los enlaces de rastreo nunca se abren, porque implicaría visitar Indeed. Sin ID, la vacante se identifica por título, empresa y ubicación.
  - **`jobbot alerts-status`:** cuenta por sitio cuántas alertas llegaron, leyendo solo encabezados.
- **Consecuencias:** elempleo aporta vacantes aunque las alertas no lleguen. Sus listados no traen descripción, así que los filtros de descripción no aplican.

## ADR-014 — Corrida diaria programada

- **Fecha:** 2026-10. *Actualizada por ADR-019.*
- **Contexto:** buscar a mano cada día se olvida; el usuario quiere que JobBot busque solo y avise si hay algo nuevo.
- **Decisión:**
  - `jobbot daily` corre todas las fuentes, escribe `data/reports/<fecha>.html` y `latest.html`, y en Windows muestra una notificación solo si hay vacantes nuevas o una fuente necesita atención (por ejemplo, token de Gmail vencido). Al hacer clic se abre el informe.
  - En Windows lo programa `scripts/windows/install_schedule.ps1` (tarea "JobBot - busqueda diaria", que corre `scripts/windows/run_daily.ps1`), con *StartWhenAvailable*: si la computadora estaba apagada, corre al encenderla. En Linux y macOS, cron con `scripts/run_daily.sh` (ADR-019).
  - El registro queda en `data/logs/daily-<fecha>.log`.
  - Se descartaron Telegram y correo como canal de aviso porque piden credenciales nuevas.
- **Consecuencias:** cero costo y sin servicios externos. El aviso solo llega a la computadora. La tarea corre con la sesión del usuario iniciada.

## ADR-015 — CV recomendado por vacante y postulaciones manuales registradas

- **Fecha:** 2026-10.
- **Contexto:** el usuario postula a mano desde el informe y necesita ver, junto a cada vacante, qué CV subir. Además, las vacantes a las que ya postuló seguían apareciendo como pendientes.
- **Decisión:**
  - **CV recomendado:** la variante sale de la familia de roles (`cv:` en `search.yaml`) y el idioma, del anuncio. `matching/language.py` cuenta palabras frecuentes y tildes en español e inglés; el título pesa el triple y, si hay empate, gana el inglés, porque así publican las multinacionales. Se muestra en el informe, en el panel y en `jobbot jobs`.
  - **`jobbot applied <#…>`:** marca una vacante como `SUBMITTED` con motivo `applied_manually`, desde `DISCOVERED`, `SCORED`, `QUEUED` o `SKIPPED`. `--undo` revierte solo una marca manual.
  - **`jobbot report`:** regenera `latest.html` sin consultar fuentes. "Nuevas" son las de las últimas 24 h; las demás pendientes van en una sección plegable.
- **Consecuencias:** la detección de idioma es una heurística sin red y puede fallar en anuncios mixtos; si pasa, se ajustan las listas de palabras.

## ADR-016 — Panel local en el navegador

- **Fecha:** 2026-10.
- **Contexto:** pegar comandos en la consola para cada acción es incómodo para quien no programa.
- **Decisión:**
  - `jobbot panel` levanta un servidor HTTP de la biblioteca estándar en `127.0.0.1` (puerto en `settings.yaml: panel.port`) y abre la página en el navegador.
  - **La página** (`src/jobbot/panel/index.html`, sin frameworks ni CDN): pestañas Pendientes, Postuladas, Entrevistas, Cerradas y Descartadas (y Decisiones, ADR-019), con filtros por familia y búsqueda; botones "Ya postulé", "No me interesa", "Me llamaron", "Rechazo", "Volver a pendientes" y "Deshacer"; CV recomendado con enlace al PDF y botón para copiar su ruta; "Buscar ahora" con barra de avance, que usa lo mismo que la corrida diaria.
  - **Acceso directo (Windows):** `scripts/windows/install_shortcut.ps1` crea un acceso directo a `.venv\Scripts\jobbot-panel.exe` (`[project.gui-scripts]`), que corre sin ventana de consola y guarda su registro en `data/logs/panel.log`. Si el panel ya está abierto, solo abre la página. Se apaga solo tras 10 minutos sin uso.
  - **Seguridad:** solo escucha en `127.0.0.1` y exige su propio `Host` (contra DNS rebinding); las acciones solo se aceptan como POST JSON desde su propio `Origin` (contra CSRF) y nunca envía cabeceras CORS; los datos de las vacantes se insertan como texto, nunca como HTML; solo sirve PDF de CV con nombre válido.
  - **Decisiones del usuario:** "No me interesa" (`not_interested`) y "Volver a pendientes" (`reopened_manually`) quedan fuera de `rescreen`, para que cambiar los filtros no las revierta.
- **Alternativas descartadas:** Tkinter o Qt (aspecto anticuado o dependencias pesadas); interfaz de consola con Textual (seguía siendo una consola); hacer interactivo el informe HTML estático (no puede escribir en la base sin un servidor).
- **Consecuencias:** cero dependencias nuevas. El informe y los comandos siguen funcionando igual.

## ADR-017 — Trabajo remoto: bolsas remotas y filtro "100 % remoto"

- **Fecha:** 2026-10-28.
- **Contexto:** muchas personas buscan trabajo 100 % desde casa, idealmente con planilla local o en empresas abiertas a Latinoamérica. Get on Board y Remotive traían pocas vacantes elegibles: la mayoría de las de Latinoamérica exigían vivir en un país específico.
- **Decisión:**
  - **Fuentes nuevas** con API pública y términos que permiten este uso (detalle en [`platforms/job-boards.md`](platforms/job-boards.md)):
    - **Jobicy:** su filtro `geo` trae lo abierto al país, a Latinoamérica y a "Anywhere". Máximo una consulta por hora; se conserva su enlace.
    - **Himalayas:** búsqueda filtrada por país; JobBot además descarta lo que no admite el país ni su desfase horario. Se postula por su `applicationLink` sin cambios y no se republica.
    - Empresas en Workday con planilla local y vacantes remotas.
  - **Seniority:** las bolsas anotan la seniority al inicio de la descripción (`Seniority: Senior.`), para que `description.exclude` la filtre con su motivo. La ubicación queda como `Remote - <región>` para que la evalúen las reglas de `location`.
  - **`remote` significa 100 % remoto.** Los híbridos quedan en `False`. El panel etiqueta cada vacante como "100 % remoto", "Nacional" (presencial o híbrido en el país del usuario, según `location.local`) u "Otro país", y filtra por las dos primeras.
  - **Idiomas:** `title.exclude` puede descartar títulos que piden un idioma que el usuario no habla.
- **Revisadas y no automatizadas:** Concentrix (Phenom sin endpoint público), TELUS Digital (responde 403 al bot, ADR-003) y Movate (títulos genéricos; el puesto real solo aparece en la descripción).
- **Consecuencias:** entran más vacantes remotas, con más ruido de soporte al cliente no técnico, que el usuario descarta con "No me interesa". Muchas son por contrato; la diferencia con planilla se explica en [`job-search.md`](job-search.md).

## ADR-018 — Postulaciones confirmadas por correo

- **Fecha:** 2026-11-01.
- **Contexto:** el usuario postula en los sitios y luego marca "Ya postulé" en el panel. Si lo olvida, la vacante sigue en pendientes y puede postular dos veces. Los sitios ya envían un correo al confirmar cada postulación.
- **Decisión:**
  - **Fuente nueva:** `email:postulaciones` (`discovery/applications.py`). Lee esos correos con el mismo Gmail de solo lectura (ADR-012). Las consultas están en `targets.yaml: email_alerts.confirmations` y la fuente corre después de las alertas.
  - **Qué identifica cada sitio:**
    - **LinkedIn:** la vacante exacta, por su ID. Las "similares" del mismo correo no se tocan.
    - **Indeed:** título, empresa y lugar, sin ID. Se marcan las pendientes con la misma empresa y título, de cualquier fuente.
    - **CompuTrabajo:** solo el título. Se marca únicamente si hay una sola pendiente de CompuTrabajo con ese título; las vacantes dentro del correo son recomendaciones.
    - **elempleo:** su confirmación no dice a qué vacante se postuló; no se usa.
  - **Marca:** `SUBMITTED` con motivo `applied_by_email`. Si JobBot nunca había listado la vacante, la guarda ya postulada, para que el aviso "Ya postulaste" funcione con otras fuentes.
  - **Deshacer:** desde el panel o con `jobbot applied --undo`. La vacante vuelve a pendientes con `reopened_manually` y JobBot no la vuelve a marcar.
- **Consecuencias:** releer los mismos correos no cambia nada. El valor está en las postulaciones futuras.

## ADR-019 — Versión pública local-first

- **Fecha:** 2026-11-03.
- **Contexto:** JobBot nació como una herramienta personal, con los datos de su usuario dentro del repositorio y la configuración pensada para un solo país. Para publicarlo como código abierto hay que separar código y datos, permitir otros países y dejar claro que cada persona lo corre en su propia computadora.
- **Decisión:**
  - **Carpeta de datos `JOBBOT_HOME`:** por defecto la carpeta visible `JobBot` en el directorio del usuario. Contiene `config/`, `profile/`, `data/` y `.env`. Nada de eso vive en el repositorio.
  - **Plantillas y presets** dentro del paquete (`src/jobbot/templates/`): la configuración de cada preset, un perfil de ejemplo ficticio y la plantilla de `.env`. `jobbot init --preset <nombre>` los copia sin sobrescribir. Presets iniciales: `costa-rica-it` (por defecto) y `remote-latam`.
  - **Bloque `region`** en `settings.yaml` (`country`, `country_code`, `country_slug`, `utc_offset`, `timezone`), que las fuentes usan salvo que su entrada diga otra cosa. Sin país, una fuente se reporta como "sin configurar" en vez de adivinar. Las reglas de ubicación usan nombres genéricos: `location.local` y `location.local_exclude`.
  - **`disabled_sources`** en `settings.yaml`: fuentes que las búsquedas saltan sin borrarlas de `targets.yaml`.
  - **Extras opcionales:** `gmail` (alertas y confirmaciones; además, `email_alerts.enabled` viene en `false`) y `resumes` (PDF con Playwright + Chromium). Lo específico de Windows va en `scripts/windows/`, sin extra; en Linux y macOS, cron con `scripts/run_daily.sh`.
  - **grill-me:** `jobbot grill setup-profile` entrevista al usuario por rondas (preguntas numeradas, opciones cortas, recomendada solo en preferencias, confirmación antes de escribir). Los cambios se escriben con `ruamel.yaml` para conservar los comentarios de los archivos del usuario. Después de cada `jobbot daily`, tres detectores deterministas proponen hasta 3 preguntas nuevas por día, que se responden en la pestaña Decisiones o con `jobbot grill pendientes`. La versión 1 no usa ningún modelo de lenguaje.
  - **Nunca postular:** JobBot solo descubre y asiste. Reemplaza las partes de envío de las ADR-004 y ADR-006.
  - **Revisiones de CV por usuario:** las frases prohibidas y obligatorias pasan a `profile/resumes/checks.yaml`, en vez de estar en los tests.
  - **Historial público nuevo:** el repositorio público empieza con un historial limpio, sin commits del desarrollo personal.
  - **Privacidad verificable:** CI corre tests y lint en Windows, Linux y macOS, más `scripts/privacy_scan.py` sobre los archivos versionados. Cada colaborador puede sumar su propia lista de términos personales (`--denylist`), guardada fuera del repositorio.
- **Consecuencias:**
  - Cualquier persona puede usarlo eligiendo un preset, y agregar su país con un preset nuevo.
  - Actualizar (`git pull` + `uv sync`) no toca los datos del usuario, y el respaldo es copiar una carpeta.
  - Las opciones nuevas de las plantillas no llegan solas a archivos que el usuario ya tiene: `init` solo agrega los que faltan.

## ADR-020 — Vacantes recientes primero

- **Fecha:** 2026-11-09.
- **Contexto:** postular en las primeras horas de una vacante aumenta las chances, pero JobBot no mostraba la fecha de publicación. «Nueva» significaba «JobBot la vio hace menos de 24 h», así que una vacante de hace meses podía salir como nueva. Además, los correos de LinkedIn mezclan dos cosas: las alertas guardadas, que traen solo vacantes publicadas desde la alerta anterior (su enlace «ver todos» lleva `f_TPR=a<hora de la alerta anterior>`), y las recomendaciones («Nuevos empleos similares a…», las sugerencias bajo una confirmación de postulación, o una alerta sin resultados que manda similares), que pueden ser viejas.
- **Decisión:**
  - **Fecha de publicación en todo:** el panel y el informe muestran «publicada hace X». Si el sitio solo da una edad relativa, la fecha lleva «~»: Workday («Posted 3 Days Ago»), y LinkedIn, donde se usa la fecha del correo de la alerta guardada. Sin fecha: «fecha de publicación desconocida». Columnas nuevas `posted_approx` y `recommended` (migración 4).
  - **`fresh_hours`** en `search.yaml` (24 por defecto) define qué cuenta como reciente:
    - «Nueva» pasa a significar publicada en ese plazo; si la fecha es desconocida, vista por primera vez en las últimas 24 h.
    - el panel suma el filtro «Últimas 24 h», y las pendientes se ordenan por fecha de publicación;
    - el informe abre con «Publicadas en las últimas 24 h»;
    - el aviso de Windows dice cuántas hay.
  - **Recomendaciones de LinkedIn:** se siguen leyendo, con la marca «Recomendada por LinkedIn, puede ser vieja», y van al final de las pendientes. Si una alerta guardada lista la misma vacante, pierde la marca y toma la fecha de la alerta.
  - **Etiqueta de seniority de las bolsas:** pasa de `description.exclude` a `description.seniority`. Una vacante publicada menos de `fresh_hours` antes de verla pasa igual, con motivo `fresh_seniority` y la marca «La bolsa la marca senior». Los títulos con Senior, Lead o L3 siguen fuera. `rescreen` mide la frescura contra la primera vez que se vio la vacante.
  - **Búsquedas de LinkedIn de las últimas 24 h:** `targets.yaml: linkedin_searches` (palabras clave y `geo_id`) arma enlaces a la búsqueda de LinkedIn con `f_TPR=r<segundos>` y `sortBy=DD`, sin filtro de nivel. Aparecen como botones en el panel y como enlaces en el informe. JobBot nunca los abre: los abre el candidato en su navegador (ADR-005).
- **Consecuencias:**
  - Con fecha confiable quedan las bolsas remotas, Amazon, elempleo, SuccessFactors y Recruitee; con fecha aproximada, Workday y las alertas de LinkedIn. Indeed y CompuTrabajo por correo siguen sin fecha.
  - Una instalación anterior conserva su `search.yaml` y su `targets.yaml`: para tener el filtro aflojado y los botones, hay que copiar `fresh_hours`, `description.seniority` y `linkedin_searches` desde el preset.

## ADR-021 — Empresas remotas: Ashby, Deel y `remote_scope`

- **Fecha:** 2026-11-10.
- **Contexto:** varias empresas 100 % remotas contratan en Latinoamérica, pero no publican en las bolsas que JobBot ya lee. Revisión del 2026-11-10 de GitLab, Automattic, Deel, Remote.com, Hubstaff, Buffer, Civo y Loka:
  - **Greenhouse:** GitLab (`gitlab`), Automattic (`automatticcareers`) y Loka (`lokainc`). Según su handbook, GitLab contrata en Costa Rica por PEO y solo para ciertos puestos. Ya publicó soporte AMER con «Remote, Costa Rica».
  - **Ashby:** Hubstaff y Buffer.
  - **Teamtailor (RSS público):** Civo. Su soporte es presencial y vende en India, así que no se agrega.
  - **Página propia:** Deel (`deel.com/careers`, con el país de cada vacante dentro de la página) y Remote.com (`remote.com/openings`, solo títulos). Sus tableros en Ashby y Greenhouse están vacíos.
  - Automattic publica «Remote» sin país aunque contrata en cualquiera; para los filtros eso es `remote_region_unknown`.
- **Decisión:**
  - **Fuente nueva `ashby`** (`discovery/ashby.py`): API pública `posting-api/job-board/{board}`, sin clave, una consulta por empresa.
  - **`remote_scope`** por empresa en Greenhouse y Ashby: qué significa un «Remote» sin lugar (p. ej. `Worldwide`). Solo cambia esa ubicación exacta; las que nombran un lugar quedan igual.
  - «IT Engineer» y «Happiness Engineer» (soporte de Automattic) entran a la familia de soporte TI. Senior, Lead y nivel 3 siguen fuera.
  - **Fuente nueva `deel`** (`discovery/deel.py`): lee las vacantes que trae su propia página de empleos, con los países de cada una. `robots.txt` lo permite; corre cada 12 h.
  - Remote.com no se agrega: su lista no dice el país, así que no se puede saber cuáles son para Costa Rica.
  - Civo no se agrega.
- **Consecuencias:** las tres APIs son gratuitas y públicas. Con empresas remotas grandes (GitLab tiene más de 250 vacantes), casi todo se descarta por título o ubicación. El valor es enterarse el día que abren algo para el perfil y el país.

## ADR-022 — Portales iCIMS y empresas donde sirve cualquier puesto

- **Fecha:** 2026-11-11.
- **Contexto:** varias empresas con oficinas en Costa Rica publican solo en su portal iCIMS (`jobs-<empresa>.icims.com`), que no tiene API pública, pero sí una búsqueda pública que el `robots.txt` permite. Además, a veces lo que interesa es entrar a una empresa concreta, en el puesto que sea, y los filtros por familia de roles descartaban todo lo que no fuera de TI o datos.
- **Decisión:**
  - **Fuente nueva `icims`** (`discovery/icims.py`): lee la búsqueda del portal con `in_iframe=1`, página por página, filtrada por lo que el usuario copia de la URL (`search`). La ficha de cada vacante, con su JSON-LD (`datePosted`, `description`), se pide solo para las que pasan título y ubicación.
  - **`any_role_companies`** en `search.yaml`: las vacantes de esas empresas pasan sin familia de roles. `title.exclude` (seniority), la ubicación y la descripción siguen aplicando. Quedan sin familia: el informe las agrupa en "Otras" y reciben el CV de la primera familia.
  - Las empresas concretas viven en la configuración de cada usuario. Los presets traen las dos claves vacías.
- **Consecuencias:** cuando cambie el formato del portal, la fuente deja de encontrar tarjetas sin dar error, así que conviene revisar la línea de la fuente en la salida de la búsqueda. El sitemap del portal (`/sitemap.xml`) es una alternativa si hace falta.

## ADR-023 — Vacantes en español de la región y límite de un mes

- **Fecha:** 2026-11-11.
- **Contexto:** el candidato quiere vacantes en español de otros países de Latinoamérica que pueda hacer desde Costa Rica, y que nada de lo que puede postular tenga más de un mes. En 30 días JobBot vio 729 vacantes en español. Las 65 de sus familias descartadas por ubicación eran casi todas presenciales o "remoto, debes vivir en el país" en Chile, Colombia o Perú, así que estaba bien descartarlas. Pero había huecos:
  - Los filtros no reconocían las regiones escritas en español.
  - Una vacante en español que decía solo "Remoto" se descartaba.
  - Las búsquedas de LinkedIn eran solo del país.
  - Además, Descartadas mezclaba vacantes de meses atrás y no había forma de sacar de la lista las ya revisadas.
- **Decisión:**
  - **Regiones en español** en `location.remote_ok` de los presets: Latinoamérica, América Latina, cualquier país, todo el mundo.
  - **"Remoto" sin lugar:** si el anuncio está en español, pasa con la nota `remote_no_country` ("Remoto sin país: confirma que acepten <país>"). En inglés sigue siendo `remote_region_unknown`.
  - **`max_age_days`** en `search.yaml` (30 en los presets; 0 = sin límite):
    - lo publicado antes se descarta al llegar (`too_old: N días`);
    - en cada corrida, `expire_old` manda a Descartadas las pendientes que pasan el límite, contando desde que JobBot la vio si no tiene fecha;
    - las reabiertas a mano no se tocan;
    - `rescreen` aplica la misma regla;
    - el "Posted 30+ Days Ago" de Workday cuenta como 31 días.
  - **`linkedin_searches`** pasa a ser una lista de grupos, cada uno con `label` y opcionalmente `remote_only` (filtro "En remoto"). El preset de Costa Rica suma "Latinoamérica remoto" (`location: Latinoamérica`, palabras en español). Un bloque único sigue funcionando como un grupo.
  - **Panel:**
    - "Ordenar por" (fecha de publicación, cuándo la vio JobBot o empresa) en todas las pestañas;
    - filtro "En español", con el idioma detectado del anuncio;
    - en Descartadas, solo lo del último `max_age_days` y el botón "Quitar de la lista". Columna `hidden`, migración 5; `rescreen` no toca las ocultas.
  - **Torre.ai no se lee:** sus términos prohíben recorrer y extraer el sitio, y su `robots.txt` bloquea la búsqueda. Las vías legítimas son su API para profesionales, con clave del usuario, o sus correos de alertas.
  - **Actualización 2026-11-12:** se eligió el correo. El feed `email:torre` lee los correos de vacantes de Torre (`emma@torre.ai` y las alertas de `torre@torre.ai`). La opción `remote_scope` del feed, la misma de Greenhouse y Ashby, hace que su "Remote" sin país cuente como elegible, porque Torre ya filtró por el país del candidato.
- **Consecuencias:** la nota de "Remoto sin país" puede dejar pasar vacantes que en realidad son de otro país; por eso se marca. Las vacantes de correo sin fecha duran como máximo `max_age_days` desde que llegaron.

## ADR-024 — Primer empleo: filtro Entrada, nota de matrícula y búsquedas por nivel

- **Fecha:** 2026-11-14.
- **Contexto:** el candidato quiere un apartado de pasantías y de primer empleo, y ver también puestos de software y de IA y automatización aunque todavía le queden grandes. Ya es egresado, y la mayoría de las pasantías piden estar matriculado. En la base había 72 títulos de pasantía o trainee, casi todos de otras áreas.
- **Decisión:**
  - **Filtro "Entrada"** en el panel: marca pasantías, trainee, aprendiz, programas de graduados, new grad, early career y junior (`matching.rules.entry_level`, sobre el título). No es una familia: atraviesa todas.
  - **Nota `enrollment_required`:** si la descripción pide estar matriculado ("currently enrolled", "estudiante activo", "estar cursando"…), la vacante pasa con la marca «Pide estar matriculado: revisa si aceptan egresados». Cuando el anuncio acepta a la vez estudiantes y recién graduados no se marca. Las vacantes sin descripción, como las que llegan por correo, no reciben la nota.
  - **`linkedin_searches`:** cada grupo acepta `experience`, el filtro de nivel de LinkedIn (`f_E`): `internship`, `entry` o `associate`. También acepta `hours`, su propio rango hacia atrás, porque una semana sirve mejor para las pasantías. El panel y el informe dicen el rango de cada grupo («últimos 7 días»).
  - **Familias nuevas sin código nuevo:** "Software / automatización" (solo con marca de entrada) e "IA y automatización · aspiracional" son configuración en `search.yaml`. La palabra "aspiracional" en la etiqueta basta para distinguirlas en el panel y el informe. La automatización industrial (PLC, equipos) queda fuera con su `exclude`.
- **Consecuencias:** la nota de matrícula depende de la redacción del anuncio, así que puede faltar o sobrar: es un aviso, no un filtro. El filtro "Entrada" no incluye los niveles 1 (L1, "Analyst I"), que ya son el foco de las familias de soporte.

## ADR-025 — Limpiar Descartadas en bloque: Senior, Otro país y búsqueda

- **Fecha:** 2026-11-15.
- **Contexto:** Descartadas tenía más de 3.000 vacantes del último mes y solo se podían quitar de una en una. Cerca de la mitad pedían un nivel más alto (senior, líder, gerente, nivel 3) y más de un tercio eran presenciales en otro país. El candidato no va a postular a ninguna de esas, pero entre el resto aparecen algunas que sí le sirven, así que no basta con esconderlas sin mirarlas. Además, la búsqueda no tenía cómo borrarse de un clic.
- **Decisión:**
  - **`title.seniority`** en `search.yaml`: las reglas de nivel salen de `title.exclude` a su propia lista. Siguen descartando igual (`title_excluded: <palabra>`), pero ahora el panel puede saber cuáles son de nivel y cuáles de ventas o idiomas. `grill setup-profile` edita esta lista con su pregunta de nivel máximo.
  - **Panel, solo en Descartadas:**
    - filtro "Senior", con `title.seniority` sobre el título (`RuleSet.senior`);
    - filtro "Otro país", con la misma clasificación que ya da la etiqueta de cada vacante (`place == "abroad"`);
    - botón "Quitar estas N de la lista", que saca todo lo que muestran los filtros y la búsqueda. Pide confirmación, ofrece **Deshacer** durante 15 segundos y solo aparece con algún filtro o búsqueda activa, para que un clic no vacíe la lista entera. Usa `POST /api/jobs/hide` (`{"ids": [...], "hidden": true|false}`), que solo toca vacantes descartadas.
  - **Una ✕ en la búsqueda**, en todas las pestañas, y la tecla Esc, para borrarla.
- **Consecuencias:** una configuración anterior que tenga las reglas de nivel en `title.exclude` sigue filtrando igual, pero el filtro "Senior" queda vacío hasta mover esas reglas a `title.seniority`. Las remotas que en realidad son de otro país quedan como "100 % remoto": para esas sirve la búsqueda (el nombre del país) y el mismo botón.

## ADR-026 — Más puestos de tecnología de entrada y vacantes que ya no están en el sitio

- **Fecha:** 2026-11-15.
- **Contexto:**
  - El candidato reabrió a mano 16 vacantes descartadas. Todas eran de tecnología y todas se habían descartado por el título: IT Associate, IT Operations, técnico de redes o telecomunicaciones, soportista, auxiliar técnico, ingeniero junior de TI, QA, data scientist, pasantías de datos, seguridad nivel I. Prefiere postular aunque no cumpla todo.
  - Un enlace de Workday que daba "no existe" no era una falla: Workday corría bien y la empresa había quitado la vacante dos días después de publicarla. JobBot ya guardaba cuándo vio cada vacante por última vez (`last_seen_at`), pero no lo usaba: en Descartadas había cientos que ya no estaban en su sitio.
- **Decisión:**
  - **Reglas de título más amplias** en `role_families` de las plantillas, siempre sin senior ni nivel 3 (`title.seniority`):
    - IT Associate, Co-op u Operations, técnico de TI, asistente o auxiliar de TI, técnico de redes o telecomunicaciones, soportista y plataformas tecnológicas;
    - ingenieros de soporte, redes, infraestructura o cloud, y los de TI con marca de entrada ("Ingeniero junior TI", "Associate DevOps Engineer");
    - seguridad con marca de entrada (Infosec Analyst I) y analista SOC;
    - pasantías de cualquier área de tecnología, y de datos con una palabra en medio ("Data Engineering Intern").
  - Las plantillas no traen una familia de software, así que QA y desarrollo quedan para quien la agregue, como en ADR-024. En la configuración del candidato van a esa familia, con el CV de software, junto con los ingenieros de TI sin área. También se agregaron allí data scientist y data engineer sin marca de nivel.
  - **"Ya no aparece en el sitio":**
    - una fuente marca `listing_complete` cuando su `fetch` listó todas las vacantes abiertas. Lo hacen Workday (solo con la faceta de país), Greenhouse, Lever, Ashby, Recruitee, Deel, iCIMS, Jibe y Amazon, y solo si la paginación terminó sola, sin llegar al tope de páginas;
    - el pipeline guarda entonces la hora en que empezó esa corrida (`source_listings`, migración 6). Una vacante de esa fuente que no se vio desde entonces ya no está en el sitio (`db.taken_down`);
    - Jobicy, Himalayas, Get on Board y Remotive no lo marcan, porque solo dan las más nuevas. Tampoco elempleo, que es una búsqueda, ni los correos. SuccessFactors lo marca desde ADR-028;
    - el panel muestra la etiqueta en todas las pestañas y, en Descartadas, el filtro "Ya no en el sitio" para quitarlas con el botón de ADR-025.
- **Consecuencias:**
  - Una corrida que falla a medias no registra el listado, así que no marca nada.
  - La marca aparece desde la primera corrida completa después de esta versión.
  - Una vacante que el sitio quita y vuelve a publicar con el mismo id pierde la marca en la siguiente corrida.

## ADR-027 — Más multinacionales con sede en Costa Rica y el `robots.txt` de cada ATS

- **Fecha:** 2026-11-17.
- **Contexto:**
  - El candidato quiere cubrir las multinacionales con operaciones en Costa Rica, no solo las que ya conocía.
  - La lista de empresas de la feria de CINDE Jobs y una búsqueda por ATS dieron unas 140 candidatas. Para cada una se revisó en qué sistema publica, cuántas vacantes tiene en Costa Rica y qué dice el `robots.txt` de ese sistema.
- **Decisión:**
  - **Se agregan** las que publican en un ATS que JobBot ya lee y cuyo `robots.txt` lo permite. La lista vive en `targets.yaml` del usuario. Las plantillas no cambian, porque cada usuario elige sus empresas.
  - **SmartRecruiters no se lee.** Su API de vacantes es pública, pero `api.smartrecruiters.com/robots.txt` tiene `Disallow: /` para todo cliente salvo el de LinkedIn. Se sigue el mismo criterio que con Torre (ADR-023): las empresas que publican ahí se siguen con alertas de LinkedIn.
  - **CINDE Jobs no se lee:** sus términos prohíben descargar o copiar su contenido. Se usa a mano (`job-search.md`).
  - **Ubicación con el código del país:** algunos sitios escriben «…, CR» o «CR - …». La plantilla de Costa Rica lo acepta en `location.local` (`\bcr$|^cr\b`).
  - **San José de California:** «San Jose, CA, USA» coincidía con la San José de `location.local`, y se coló una pasantía de Estados Unidos. La plantilla la excluye en `location.local_exclude`. El comentario va sobre la clave y no dentro de la lista, porque `ruamel.yaml` rompe el archivo si grill vacía una lista que empieza con un comentario.
  - `scripts/probe_workday.py` explica los errores con `pipeline.describe_error`, igual que el informe. Antes se caía cuando Workday pedía la verificación anti-bots.
- **Consecuencias:**
  - Las empresas de Workday que no se pudieron verificar (Cloudflare, ADR-003) y las de sitio propio quedan anotadas en `targets.yaml` para probarlas más adelante.
  - El `robots.txt` típico de SuccessFactors Career Site Builder prohíbe `/services/`, que es donde está el feed RSS que leía `discovery/successfactors.py`. Se resolvió en ADR-028.

## ADR-028 — SuccessFactors: página de búsqueda en vez del feed RSS

- **Fecha:** 2026-11-17.
- **Contexto:**
  - Desde 2026-10-27 JobBot leía el feed RSS de SuccessFactors Career Site Builder (`/services/rss/job/`).
  - Al revisar el `robots.txt` de cada ATS (ADR-027) se vio que estos sitios prohíben `/services/` y permiten `/search/` y `/job/`.
- **Decisión:**
  - `discovery/successfactors.py` lee la página de búsqueda (`/search/?locationsearch=<país>`) y pagina con `startrow`. El detalle (`/job/...`) se pide solo para las vacantes que pasan los filtros, como en iCIMS.
  - El id de la vacante sigue siendo el número final de la ruta, así que las vacantes que ya estaban en la base no se duplican.
  - La fuente marca `listing_complete` cuando leyó todas las páginas que anuncia el sitio, igual que iCIMS (ADR-026).
  - Los sitios con el diseño nuevo, que cargan la lista con JavaScript desde `/services/`, no se leen. La fuente lo explica en el informe en vez de devolver cero vacantes.
- **Consecuencias:**
  - Foundever y Boston Scientific se leen sin pasar por rutas prohibidas.
  - Wipro sale de la plantilla y se sigue con alertas de LinkedIn. Las 5 vacantes de Costa Rica que JobBot vio desde octubre (QA, desarrollo y un analista por contrato) quedaron todas descartadas por los filtros.
  - La lista no trae la descripción, así que los filtros de descripción se aplican después del detalle, como en Workday e iCIMS.

## ADR-029 — Empresa y lugar de las alertas de Indeed, y duplicados entre sitios

- **Fecha:** 2026-11-17.
- **Contexto:**
  - Desde noviembre de 2026 las alertas de Indeed enlazan cada vacante a `cr.indeed.com/rc/clk/dl?jk=<id>`. Como el enlace trae el ID, el lector tomaba el camino de los enlaces con ID, que no lee el texto: guardaba la empresa como «(Indeed)» y la ubicación como el país.
  - Así no se detectaban duplicados. Dos vacantes de Veeam llegaron por Indeed y por Greenhouse. Tampoco se filtraba el lugar: un «Systems Analyst» en Liberia pasó como si fuera del GAM.
  - Además, Indeed escribe «Veeam Software» y el sitio de la empresa, «Veeam».
- **Decisión:**
  - `parse_indeed` toma el ID del enlace, y el título, la empresa y la ubicación del bloque de texto con ese enlace (o con el mismo título). Si no hay texto, sigue con «(Indeed)» y el país.
  - `normalize_company` quita al final del nombre palabras genéricas (software, technologies, solutions, services, systems, group, international…), sin quitar nunca la primera palabra. Lo usan `dedupe_key` y las confirmaciones de postulación.
  - Una vacante conocida que vuelve a llegar con la empresa (`db.name_company`) se completa con empresa, ubicación y `dedupe_key`. Si sigue en Pendientes y el candidato no la reabrió a mano, se filtra otra vez. Si la misma vacante está abierta desde otra fuente, la copia de la alerta queda como duplicada y se mantiene la del sitio de la empresa.
- **Consecuencias:**
  - Las vacantes de Indeed de los últimos 14 días (`lookback_days`) se completan en la siguiente corrida. Las más viejas se quedan como «(Indeed)».
  - Las claves guardadas de empresas que terminan en esas palabras no se recalculan, así que esas vacantes viejas no se reconocen como duplicadas de las nuevas.
  - Las decisiones del candidato no cambian: una vacante postulada solo recibe el nombre de la empresa.

## ADR-030 — Microsoft por su buscador, y más multinacionales en Workday

- **Fecha:** 2026-11-17.
- **Contexto:**
  - El candidato pidió revisar por qué no se leen Experian, Expeditors, Accenture, Emerson y otras multinacionales con sede en Costa Rica, y sumar las importantes que falten.
  - Microsoft movió su sitio de empleos a Eightfold (`apply.careers.microsoft.com`). Su `robots.txt` prohíbe todo salvo algunas rutas, entre ellas el buscador `/api/pcsx` y las páginas `/careers`.
- **Decisión:**
  - Nueva fuente `discovery/eightfold.py`. Busca por país, pagina de 10 en 10 y pide el detalle solo de las vacantes que pasan los filtros. La plantilla de Costa Rica trae Microsoft.
  - **Experian y Expeditors siguen sin leerse.** Su página pública en `careers.smartrecruiters.com` no tiene reglas en `robots.txt`, pero los términos de SmartRecruiters prohíben «usar medios automáticos para acceder a contenido o datos de otros usuarios», y las vacantes las publican las empresas, que son sus usuarios. Se sigue el criterio de CINDE Jobs (ADR-027): alertas de LinkedIn. El sitio propio de Experian responde 403 a programas.
  - **Workday:** las direcciones se confirmaron con vacantes de Costa Rica publicadas e indexadas en buscadores. El `robots.txt` de cada sitio permite sus rutas. No se pudieron verificar con `probe_workday.py` porque Cloudflare pedía la verificación (ADR-003), así que JobBot las reintenta en cada corrida.
  - No se agregan Emerson Electric, cuyo `emerson.wd5` es de Emerson College; Akamai, que no aparece en ningún Workday público; ni McKinsey, cuyo sitio no responde a programas.
- **Consecuencias:**
  - Si una dirección de Workday estuviera mal, el informe lo dirá cuando Cloudflare deje pasar la consulta.
  - IBM y Oracle quedan pendientes: tienen sitio propio y cada una necesitaría su propio lector.

## ADR-031 — IBM, Oracle Recruiting Cloud y sitios leídos por su sitemap

- **Fecha:** 2026-11-18.
- **Contexto:**
  - El candidato pidió investigar IBM y Oracle, que tienen sitio de empleos propio.
  - Al investigarlos aparecieron dos más: Emerson Electric publica en Oracle Recruiting Cloud, no en Workday, y Experian tiene un sitio propio (`jobs.experian.com`) además de SmartRecruiters.
- **Decisión:**
  - **IBM** (`discovery/ibm.py`):
    - se lee la API de su buscador (`www-api.ibm.com/search/api/v2`), que no tiene reglas en `robots.txt`;
    - sus términos permiten programas que respeten el `robots.txt`. Su cláusula contra «robots» trata de lo que uno publica o transmite en sus sitios, no de leerlos;
    - la página de cada vacante (Avature) pide la verificación anti-bots de AWS, así que JobBot no la abre (ADR-003) y filtra con el resumen.
  - **Oracle Recruiting Cloud** (`discovery/oracle_hcm.py`):
    - API REST pública del sitio, en servidores sin `robots.txt`;
    - el lugar se busca por el nombre del país en la faceta de ubicaciones. Se agregan Oracle y Emerson.
  - **Sitemap** (`discovery/sitemap.py`):
    - para sitios cuyo `robots.txt` prohíbe la búsqueda pero permite las vacantes y publica un sitemap. Es el caso de Experian, cuyos términos no mencionan programas automáticos;
    - Experian sale de los botones de LinkedIn. Su página en SmartRecruiters sigue sin leerse (ADR-030).
  - `job_posting` (el JSON-LD `JobPosting`) pasa a `discovery/base.py`, porque lo usan iCIMS y los sitemaps.
  - No se agregan empresas nacionales (Banco Nacional, Coopenae, Dos Pinos): el candidato pidió transnacionales. Quedan anotadas en `job-boards.md`.
- **Consecuencias:**
  - Las vacantes de IBM se juzgan sin la descripción completa. Un requisito que solo esté ahí (por ejemplo, ciudadanía) no se detecta.
  - El sitemap de Experian lista unas 400 vacantes del mundo y se descarga entero en cada corrida (unos 90 KB).
  - Si Oracle Recruiting Cloud deja de nombrar el país en sus facetas, la fuente lo dice en el informe.

## ADR-032 — Workday: una consulta al día y un solo intento bloqueado

- **Fecha:** 2026-11-18. *Actualizada por ADR-037.*
- **Contexto:**
  - Workday respondió bien en todas las corridas hasta el 2026-11-13. Desde el 14 Cloudflare empezó a pedir la verificación de navegador (HTTP 429 con `cf-mitigated: challenge`) a parte de las empresas, y el 18 a las 27, en las dos corridas del día.
  - Esa tarde, tras media hora sin consultas, la primera consulta pasó y las siguientes, segundos después, volvieron a ser bloqueadas: además de que JobBot se identifica como programa, el ritmo cuenta.
  - Todas las empresas están en `*.myworkdayjobs.com`, detrás del mismo Cloudflare. JobBot esperaba 2 s solo entre consultas al mismo subdominio, seguía con las otras 26 empresas después del primer bloqueo y volvía a consultarlas en cada búsqueda manual o del panel.
- **Decisión** (no se evade nada, ADR-003; se consulta menos):
  - **Plataforma:** las fuentes que comparten la protección de un sitio declaran la misma `platform` (Workday: `workday`). `pipeline.run_sources` recorre las fuentes; cuando una de esas fuentes recibe un bloqueo, las demás de su plataforma se omiten en esa corrida («omitida: workday:intel recibió un bloqueo anti-bots»).
  - **Una vez al día:** cada plataforma guarda cuándo se consultó por última vez, también si fue bloqueada (`db.record_query`, tabla `platform_queries`), y `min_hours_between_runs` se cuenta desde ahí. Workday declara `once_a_day`: una consulta por día del calendario. La primera corrida del día lo consulta, normalmente la de las 08:30, y las búsquedas de después lo saltan. Se eligió el día del calendario y no un número de horas para que una búsqueda en la tarde no le quite su turno a la corrida de la mañana siguiente. Las vacantes de estas empresas duran semanas.
  - **Pausa compartida:** `http.host_min_interval_s` acepta un dominio, y sus subdominios comparten la pausa. `myworkdayjobs.com: 5` deja 5 s entre cualquier consulta a Workday.
  - **Decisiones:** si una fuente queda bloqueada tres corridas seguidas, la pregunta recomienda «Seguir intentando»: estos bloqueos suelen pasar solos y cada intento rechazado cuesta una sola consulta. El candidato ya lo había elegido así tres veces.
- **Consecuencias:**
  - Un día bloqueado cuesta una consulta rechazada en vez de 27.
  - Si la primera corrida del día sale bloqueada, Workday no se vuelve a probar hasta el día siguiente. Una búsqueda después de medianoche y antes de las 08:30 le quita el turno a la corrida de las 08:30.
  - La parte de Workday de cada corrida tarda unos minutos más.
  - Mientras dure el bloqueo, las alertas de LinkedIn por empresa cubren esas vacantes por correo.

## ADR-033 — Contrato o planilla, alias de empresa y monitoreo de red

- **Fecha:** 2026-11-27.
- **Contexto:**
  - El candidato busca planilla de tiempo completo. Algunas vacantes son por contrato (contractor, servicios profesionales, temporales) y solo se nota al leerlas.
  - La misma vacante llega como «HPE» desde Workday y como «Hewlett Packard Enterprise» desde Indeed o LinkedIn: dos pendientes y ningún aviso de «Ya postulaste».
  - «Front Office Monitoring Specialist» (Ericsson) es monitoreo de red, como un NOC, y quedaba fuera de las familias.
- **Decisión:**
  - **Nota de contrato o planilla:** `rules.engagement_note` marca las vacantes que pasan con `contract_role` («Por contrato o temporal: confirma si es en planilla») o `payroll_role` («En planilla»). El título basta con una palabra («Contract», «Temporal»); la descripción necesita una frase («this is a contract role», «servicios profesionales», «en planilla»), porque «contractors» y «contracts» también nombran a proveedores y acuerdos que el puesto maneja. Si dice las dos cosas gana contrato: «contract to hire» todavía no es planilla. No descarta nada.
  - **Alias de empresa:** `search.yaml: company_aliases` lista grupos de nombres de una misma empresa; cada nombre se compara como el primero del grupo (`normalize.set_company_aliases`, que fija `load_search_rules`). Lo usan la clave de duplicados, «Ya postulaste» y las confirmaciones. `jobbot rescreen` recalcula las claves guardadas (`pipeline.rekey`) y pasa a duplicada la copia abierta más nueva, o la que repite una postulación.
  - **Monitoreo de red:** la familia `it_support` incluye «monitoring specialist/analyst/associate/agent/engineer» y «monitoreo de redes/infraestructura/servicios». Excluye el monitoreo ambiental, de calidad, clínico, de medios o de cumplimiento, y a docentes.
- **Consecuencias:**
  - Las vacantes de correo no traen descripción: solo reciben la nota si el título lo dice.
  - Un alias nuevo no junta duplicados guardados hasta correr `jobbot rescreen`.

## ADR-034 — Respuestas de las empresas desde Gmail

- **Fecha:** 2026-11-27.
- **Contexto:**
  - El embudo (postulaciones, entrevistas, rechazos) no se podía medir: los rechazos llegaban al correo y nadie los anotaba.
  - En un mes de correos, los rechazos y las invitaciones a entrevista venían mezclados con cientos de acuses de recibo y alertas. Los acuses usan las mismas palabras en condicional («si no eres seleccionado…», «te invitaremos a una entrevista si…»).
- **Decisión:**
  - **Fuente `email:respuestas`** (`discovery/replies.py`), con la consulta de `targets.yaml: email_alerts.replies`. Solo lee, como las alertas (ADR-012). La consulta junta candidatos (frases de rechazo e invitación, sin alertas ni los correos enviados por el candidato); cada correo se clasifica leyéndolo.
  - **Rechazo:** una frase que dice la decisión, no una condición. «Sin completar el video no podremos seguir con tu solicitud» es un recordatorio. LinkedIn lo dice solo en sus enlaces (`application_rejected`) y en el asunto («Tu solicitud para el puesto de <título> en <empresa>»).
  - **A qué postulación corresponde:** la empresa debe estar en el remitente o el asunto (el cuerpo nombra también la bolsa, el ATS y lo que escribió el candidato), y el título en cualquier parte del correo. Si dos títulos coinciden, gana el más largo: «Support Engineer» también está dentro de «Support Engineer I».
  - **Cierra sola** la postulación que el rechazo nombra por empresa y título (`REJECTED`, motivo `rejected_by_email`), y responde la pregunta de «¿la cierro como sin respuesta?» que hubiera.
  - **Pregunta en Decisiones**, sin respuesta recomendada, cuando el rechazo no dice el puesto y la empresa tiene una sola postulación abierta. Toda invitación a entrevista también pregunta: una «Entrevista» equivocada escondería una postulación abierta. Si la empresa no aparece, se busca por el título exacto en el asunto (de tres palabras o más).
  - Primero se cierran los rechazos que nombran el puesto y después se pregunta por los vagos, para no preguntar por algo que otro correo ya cerró.
- **Consecuencias:**
  - El embudo se mide solo: Postuladas, Entrevistas y Cerradas reflejan lo que respondieron las empresas.
  - Un rechazo de una postulación hecha fuera de JobBot no cierra nada: no hay con qué emparejarlo.
  - Las novedades de CompuTrabajo («Nuevo estado en …») no dicen cuál es el estado: no se leen.
  - Se leen hasta 200 correos por corrida: los de los últimos `lookback_days`, otra vez cada día, sin cambiar nada la segunda vez.

## ADR-035 — Revisión de fallas: copias por lugar, enlaces y una búsqueda a la vez

- **Fecha:** 2026-11-27.
- **Contexto:** una revisión de la base, los registros y los enlaces de las pendientes encontró:
  - La misma vacante dos o tres veces en Pendientes cuando cada sitio nombra otro lugar («Sabana», «San José», «Tibás»; «Heredia» y «Flores»; «Costa Rica» y «San José»). La clave de duplicados lleva el lugar.
  - Los enlaces de Deel (`deel.com/careers/position/?ashby_jid=…`, el `slug` de su página) responden 404 sin la vacante, aunque siga publicada.
  - Parte de los enlaces de Indeed son el rastreador `cts.indeed.com`, que puede vencer y no deja reconocer la vacante por su ID.
  - La corrida programada y «Buscar ahora» del panel son procesos distintos: si coinciden, las dos guardan la misma vacante nueva y la segunda falla como si el sitio hubiera cambiado.
- **Decisión:**
  - **Copias por lugar:** una vacante nueva, o una pendiente en `rescreen`, con la misma empresa (con sus alias) y el mismo título que otra abierta o postulada vista en los últimos `max_age_days`, ambas dentro del área local, es duplicada de la primera (`pipeline.same_opening_elsewhere`). Las remotas y las de fuera del área no se juntan así.
  - **Deel:** el enlace es `jobs.deel.com/deel/job-details/<ashby_id>`, su bolsa de empleo, que sí abre la vacante.
  - **Indeed:** el rastreador `cts.indeed.com` lleva su destino comprimido (gzip y base64) en la ruta. JobBot lo descomprime sin abrirlo (ADR-013) y, si trae `jk=`, guarda el enlace canónico `viewjob?jk=…`. Los anuncios pagados (`pagead/clk`) no traen ID y quedan con el rastreador.
  - **Una búsqueda a la vez:** `run_sources` toma un candado de archivo junto a la base (`jobbot.db.search-lock`, `core/runlock.py`). La segunda búsqueda espera a la primera hasta 30 minutos y después sigue igual. El sistema operativo suelta el candado si el proceso termina, también si se cae.
- **Consecuencias:**
  - Dos puestos iguales de una empresa en ciudades distintas del área se ven como uno; el otro queda en Descartadas como duplicado.
  - Mientras corre la búsqueda programada, «Buscar ahora» espera sin avanzar hasta que termine.

## ADR-036 — Gmail se pone al día desde la última lectura

- **Fecha:** 2026-11-30.
- **Contexto:** las fuentes de Gmail (alertas, confirmaciones y respuestas, ADR-012 y ADR-034) leen los últimos `lookback_days` (14). Si la computadora pasa más días apagada, los correos de en medio no se leen nunca: un rechazo o una invitación a entrevista se pierden.
- **Decisión:** cada fuente de Gmail lee desde su última lectura sin error (`platform_queries`, la misma marca de ADR-032) cuando fue hace más de `lookback_days`, con un día de margen y un máximo de 90 días (`discovery/base.py: MailWindow`, aplicado en `pipeline.run_sources`). Si nunca leyó, o leyó hace poco, usa `lookback_days`. Una lectura con error no mueve la marca, así que la siguiente vuelve a cubrir ese tramo.
- **Consecuencias:**
  - Tras días sin corridas, la primera lee el tramo que faltó; las siguientes vuelven a 14 días.
  - Cada consulta sigue limitada por `max_messages` (50 para alertas y confirmaciones, 200 para respuestas): tras muchos días sin leer, los correos más viejos del tramo pueden quedar fuera.
  - La revisión del correo sigue en cada corrida programada (08:30 y 13:00): las respuestas ya registradas no cambian nada la segunda vez.

## ADR-037 — Workday por otros caminos: sitemap y sitio propio de la empresa

- **Fecha:** 2026-11-30. *Actualiza ADR-032.*
- **Contexto:**
  - Desde el 2026-11-19 Cloudflare pide la verificación anti-bots al buscador de Workday casi siempre en la primera consulta del día; solo pasó el 25 y el 27. Con ADR-032 eso deja Workday sin leer: las empresas que no se leían desde el 17 podían publicar y cerrar vacantes sin que el usuario las viera.
  - Sin saltarse nada, con el `User-Agent` honesto de siempre, hubo dos caminos que respondieron:
    - El `siteMap.xml` que el `robots.txt` de cada sitio de Workday anuncia a los buscadores respondió en 25 de 28 empresas. Pero solo J&J y Thermo Fisher lo publican completo: las demás lo cortan en 100 vacantes que no son las más nuevas. Pedir la página de cada vacante activó la verificación a la cuarta.
    - El sitio de empleo propio de varias empresas, fuera de Workday: Phenom en HPE, Abbott y P&G, y Eightfold en HP. Su `robots.txt` permite la búsqueda, ninguno pidió verificación, y el número de cada vacante es la requisición de Workday.
  - Los sitios propios de J&J y Equifax piden la misma verificación. Intel y Kyndryl solo tienen Workday.
- **Decisión** (nada se evade, ADR-003: si uno de estos caminos pide la verificación, se detiene igual que hoy):
  - **`listing: sitemap`** en una entrada de Workday: la lista sale del sitemap, filtrada por el país en la URL, sin pedir la página de cada vacante (título de la URL, sin descripción). Sigue en la plataforma `workday` (una vez al día; un bloqueo detiene el resto) y se consulta antes que el buscador. Un sitemap de exactamente 100 vacantes no se toma como lista completa.
  - **Fuente `phenom`** (`discovery/phenom.py`): la búsqueda del sitio filtrada por país. Detalle en `platforms/phenom.md`.
  - **`workday_tenant`** en las entradas de Phenom y Eightfold: el ID de cada vacante es `tenant:requisición`, el mismo que le daba Workday. Una vacante ya vista se reconoce, y una postulada no vuelve a Pendientes.
  - **Una lista completa adopta lo que vio:** al terminar una fuente con lista completa, las vacantes que vio pasan a ser suyas (`db.adopt_listed`), aunque las haya guardado otra fuente. Así, cuando una empresa pasa de Workday a su sitio propio, su lista también da por cerradas las que ya no están (ADR-026).
- **Consecuencias:**
  - J&J, Thermo Fisher, HPE, Abbott, P&G y HP se leen todos los días, aunque el buscador de Workday esté bloqueado.
  - Las vacantes del sitemap llegan sin descripción ni fecha, y con el título sin letras con tilde («Lder de Produccin»). Los filtros de descripción no aplican, y la antigüedad cuenta desde que JobBot las vio.
  - Las empresas que solo tienen el buscador de Workday (Intel, Kyndryl, Equifax y otras) siguen dependiendo de él. Sus vacantes pueden llegar por las alertas de LinkedIn.

## ADR-038 — Empresas y lugares que se muestran siempre

- **Fecha:** 2026-11-30.
- **Contexto:** a veces un usuario quiere ver todas las vacantes de una empresa en cierto lugar, sea cual sea el puesto. Pasa, por ejemplo, con una planta nueva cerca de su casa, para considerar un primer empleo fuera de su área. `any_role_companies` (ADR-022) deja pasar cualquier puesto, pero en todos los lugares y con los filtros de seniority, descripción y antigüedad.
- **Decisión:** `always_show` en `search.yaml`, una lista de `{ company, places }`. Una vacante de esa empresa (con sus alias, ADR-033) cuya ubicación trae una de esas palabras pasa sin más filtros: ni título, ni seniority, ni descripción, ni antigüedad. `expire_old` y `rescreen` tampoco la descartan por vieja. Si el puesto no es de ninguna familia, el panel y el informe lo marcan: «Fuera de tus áreas: pediste ver todo de esta empresa en este lugar».
- **Consecuencias:** esas vacantes salen en Pendientes aunque sean de jefatura o lleven meses publicadas. Para dejar de verlas, se quita la entrada y se corre `jobbot rescreen`.
