# Baquiano (versión beta)

Propone cada día aportes sobre Venezuela en Wikipedia en español: artículos sin foto y frases sin cita. **Solo lee datos públicos: no edita, no redacta y no pide contraseñas.** Cada edición la hace una persona.

## Puesta en marcha

En **Actions**, abrir «Baquiano diario» y pulsar **Run workflow**. Las tarjetas del día quedan en [HOY.md](HOY.md).

Si el repositorio pasa a ser público, el panel web se activa en **Settings › Pages**, con la rama `main` y la carpeta `/docs`.

Después corre solo cada día. Está programado pasada la medianoche de Caracas, con un respaldo a las 4:43 a. m., porque GitHub suele retrasarlo varias horas. Corre una sola vez al día y el aviso llega sin sonido si es antes de las 7 a. m. Con `?ejemplo` al final de la dirección, el panel web muestra datos ficticios.

## Aviso por Telegram

En **Settings › Secrets and variables › Actions**, crear `TELEGRAM_TOKEN` (clave del bot) y `TELEGRAM_CHAT_ID` (número del destinatario). Sin ellos, el bot funciona igual y no avisa.

## Cómo elige

- **Foto propia:** cruza las fotos de Digitaliza Tu Ciudad con artículos de su estado, por categoría, descripción y coordenadas, y con especies nombradas en la descripción. Solo propone artículos con dos fotos o menos y sin otra foto propia. Nunca sugiere reemplazar una ajena.
- **¿Qué lugar es este?:** fotos propias sin datos. Al completar la descripción en Commons, entran en el cruce al día siguiente.
- **Foto:** lugares con artículo y sin foto. Busca en Wikidata, en la categoría del lugar y a menos de 150 m. Si la foto se tomó a más de 10 km, la descarta.
- **Cita:** busca el aviso «cita requerida» en artículos sobre Venezuela y extrae la frase. Busca fuentes por el tema y la fecha de la frase, además del título del artículo, y avisa si ya hay una referencia al lado.
- **Dato de Wikidata:** imagen (con foto propia), fecha de fundación o coordenadas que el artículo tiene y Wikidata no, y descripción en español compuesta con el tipo y el lugar ya registrados. Carga el dato en QuickStatements; lo ejecuta la persona.
- **Traducción corta:** temas solo de Venezuela que existen en otro idioma y no en español, de 120 a 600 palabras, con tres referencias de sitios distintos y sin borrados previos.
- **Artículo que falta:** tres publicaciones o más con el tema en el título, de dos medios como mínimo, y sin borrados previos. Da fuentes y secciones habituales; nunca redacta.
- **Frecuencia:** el `plan` de `config.json` reparte lo diario, lo semanal y lo mensual.
- **Acumuladas:** lo que no se atiende un día queda en el panel, en «Pendientes de otros días», hasta que se haga o se descarte (un año como máximo, `dias_acumulada`). Cada día salen tarjetas nuevas.
- **Comprobación:** al día siguiente mira en el historial público si el aporte quedó.

Omite las biografías de personas vivas, la política venezolana reciente (`omitir_temas`) y lo indicado en `excluir_titulos`.

## Adaptarlo

Todo lo variable está en `config.json`: usuario, país, zonas, categorías, cantidad de tarjetas y exclusiones. Hay que sustituir también el logo (ver `AVISO.md`).

## Límites de la beta

- En `HOY.md` no se puede descartar: cada día avanza en la cola.
- En el panel web, «Ya lo hice», «Descartar» y «Después» se guardan en el navegador, no en el repositorio: si se cambia de teléfono, se pierden.
- Al descartar se pide el motivo. Por ahora solo se cuenta: todavía no cambia lo que el bot sugiere.
- Las tarjetas acumuladas conservan los datos del día en que salieron: pueden estar resueltas por otra persona.
- El censo de fotos propias y las métricas de uso se calculan los lunes.

Pruebas: `python -m unittest discover pruebas`
