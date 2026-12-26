# 06 · Runbooks y alertas mínimas (solo proyectos L)

> Sustituye cada hueco RELLENAR. Cada alerta dice **qué mide, cuándo salta y qué hacer**. Alerta sin runbook no vale.
> Todas deben avisar a una persona concreta.

**Canal de aviso y responsable de guardia:** RELLENAR

| # | Alerta | Salta cuando | Gravedad |
|---|---|---|---|
| 1 | Errores 5xx | más del 1 % de peticiones con 5xx durante 5 min (RELLENAR umbral) | alta |
| 2 | Latencia | p95 > 800 ms durante 10 min (RELLENAR umbral) | media |
| 3 | Base de datos caída | la comprobación de `/health` a la base falla 2 veces seguidas | crítica |
| 4 | Disco | disco > 80 % (aviso) / > 90 % (urgente) | media / alta |

## 1 · Errores 5xx
1. Busca en los logs por `"level":"ERROR"` y mira el `correlation_id` de una petición fallida: sigue ese id por todos los logs.
2. ¿Empezó tras un despliegue? Si sí, **vuelve a la versión anterior** antes de investigar.
3. Si es una dependencia externa (pago, correo), activa el modo degradado y avisa. 4. Abre postmortem si afectó a usuarios.

## 2 · Latencia
1. Mira qué rutas son lentas (`duration_ms` en los logs agrupado por `path`). 2. ¿Consultas lentas en Postgres
(`pg_stat_activity`, índices)? 3. ¿CPU o memoria al límite? Escala o reinicia el servicio. 4. Si es carga puntual, anótalo.

## 3 · Base de datos caída
1. ¿Responde el servidor/contenedor? Reinícialo y mira sus logs (disco lleno, memoria, conexiones máximas).
2. Si los datos están dañados: **no escribas más**; restaura desde el último backup (`06-backups.md`) en una base nueva.
3. La app debe devolver 503 claro, no colgarse. 4. Postmortem siempre.

## 4 · Disco
1. `df -h` y `du -sh * | sort -h` para ver qué ocupa. 2. Suele ser logs sin rotar, backups locales o WAL: rota/borra lo seguro.
3. Nunca borres datos de la base a mano para ganar espacio. 4. Si crece sin control, amplía el volumen y abre una tarjeta.

## Métricas y trazas (OpenTelemetry): cuándo merecen la pena
- **Con logs JSON + `correlation_id` + las 4 alertas de arriba** un proyecto L pequeño ya está bien cubierto.
- **Métricas** (contadores y percentiles de latencia, p. ej. Prometheus/OTel metrics): empieza a necesitarlas cuando tengas
  SLOs con presupuesto de errores (`07-slo.md`) o dashboards que mirar. Sin SLO, las alertas simples bastan.
- **Trazas distribuidas** (OpenTelemetry tracing): solo merecen la pena cuando una petición cruza **varios servicios**
  o colas, y los logs con `correlation_id` ya no bastan para ver dónde se pierde el tiempo. En un monolito con una base
  de datos, es coste sin beneficio.
- Si las añades: instrumentación automática de OTel para FastAPI/Express, exportador a un colector, y reutiliza el
  `correlation_id` como atributo del span para no perder el hilo con los logs.
