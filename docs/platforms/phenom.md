# Phenom

**Última verificación:** 2026-11-30 · **Estado:** descubrimiento disponible (`discovery/phenom.py`). La postulación la hace el usuario en el sitio de la empresa.

Phenom es la plataforma del sitio de empleo propio de varias multinacionales: HPE (`careers.hpe.com`), Abbott (`jobs.abbott`) y P&G (`pgcareers.com`), entre otras. Muchas usan Workday por dentro: el botón «Apply» lleva a su Workday.

## Descubrimiento (sin login)

- **Ajustes del sitio:** `GET {base_url}/search-results`. La página trae `refNum`, `locale` y el país del sitio, que la búsqueda necesita.
- **Listado:** `POST https://{host}/widgets` con `"ddoKey": "refineSearch"`, `"selected_fields": {"country": ["Costa Rica"]}`, `"from"` y `"size"` (50 por página). Es la misma consulta que hace la página al filtrar por país, y trae `totalHits` y las vacantes con título, lugar, fecha y número de requisición (`jobId`).
- **Detalle:** `GET {base_url}/job/{jobSeqNo}`. La descripción está en los datos de la página (`phApp.ddo.jobDetail`) y en su JobPosting (JSON-LD). Solo se pide para las vacantes que pasan los filtros de título y ubicación.
- **robots.txt** (igual en los tres sitios, 2026-11-30): prohíbe `*/apply`, `*/jobcart`, `*/chatbot`, `*/phenomtrack.min.js` y páginas de seguimiento, pero no la búsqueda ni las vacantes.

## Configuración

En `targets.yaml`:

```yaml
phenom:
  - { company: "Acme", base_url: "https://careers.acme.com/us/en", workday_tenant: acme }
```

- `base_url` lleva la ruta de idioma que muestra el sitio (`/us/en`, `/cr/en`).
- `country` es opcional: por defecto se usa `region.country`. Debe escribirse como lo nombra el filtro de país del sitio.
- `workday_tenant` es opcional. Si el sitio muestra las vacantes de un Workday, el ID de cada vacante es `tenant:requisición`, el mismo que le da la fuente de Workday. Así una empresa que pasa de Workday a su sitio propio no repite vacantes ni olvida las postuladas (ADR-037).

## Particularidades

- **El lugar puede no decir el país:** HPE pone «Heredia, Heredia, 400803». Como el filtro de país ya lo garantiza, se agrega `| Costa Rica`.
- **Una respuesta vacía no cierra vacantes:** si el sitio nombra el país de otra forma, la búsqueda devuelve 0. JobBot no toma eso como lista completa.
- **El 2026-11-30:** HPE tenía 45 vacantes en Costa Rica, Abbott 14 y P&G 3, con los mismos números que Workday. Ninguno de los tres pidió verificación anti-bots.
