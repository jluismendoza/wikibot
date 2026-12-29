# Baquiano (versión beta)

Propone cada día aportes sobre Venezuela en Wikipedia en español: artículos sin foto y frases sin cita. **Solo lee datos públicos: no edita, no redacta y no pide contraseñas.** Cada edición la hace una persona.

## Puesta en marcha

En **Actions**, abrir «Baquiano diario» y pulsar **Run workflow**. Las tarjetas del día quedan en [HOY.md](HOY.md).

Si el repositorio pasa a ser público, el panel web se activa en **Settings › Pages**, con la rama `main` y la carpeta `/docs`.

Después corre solo cada día hacia las 5:17 a. m., hora de Caracas. Con `?ejemplo` al final de la dirección, el panel web muestra datos ficticios.

## Cómo elige

- **Foto:** toma de Wikidata los lugares de cada zona con artículo y sin foto. Busca primero en Digitaliza Tu Ciudad, luego en Wikidata, en la categoría del lugar y a menos de 150 m. Si la foto se tomó a más de 10 km, la descarta.
- **Cita:** busca el aviso «cita requerida» en artículos sobre Venezuela y extrae la frase. Solo sugiere una fuente si su título nombra el tema.
- **Comprobación:** al día siguiente mira en el historial público si el aporte quedó.

Omite las biografías de personas vivas, la política venezolana reciente (`omitir_temas`) y lo indicado en `excluir_titulos`.

## Adaptarlo

Todo lo variable está en `config.json`: usuario, país, zonas, categorías, cantidad de tarjetas y exclusiones. Hay que sustituir también el logo (ver `AVISO.md`).

## Límites de la beta

- En `HOY.md` no se puede descartar: cada día avanza en la cola.
- En el panel web, «Descartar» y «Después» se guardan en el navegador, no en el repositorio: si se cambia de teléfono, se pierden.
- Una tarjeta pasa 21 días en cola y descansa 90.
- Las métricas de uso de fotos se calculan los lunes.

Pruebas: `python -m unittest discover pruebas`
