# Actualizaciones y dependencias

Objetivo: que lo vulnerable o fuera de soporte no llegue a ser un incidente. Marco: C9 de `PRODUCCION.md`.

## Calendario

| Cadencia | Qué | Cómo |
|---|---|---|
| Semanal (cada 7 días) | Parches de seguridad | Solo lo vulnerable. Rama, tests, publicar con la puerta. |
| Mensual (cada 30 días) | Actualizaciones menores | Propuesta de la automatización A7 `revision_mensual` (no actualiza; propone). |
| Trimestral (cada 90 días) | Versiones mayores | En rama aparte, con tests y prueba de vuelta atrás. Nunca directo a producción. |
| Semestral (cada 180 días) | Stack: PHP, Python, Node, MariaDB, framework | Mirar fin de soporte y planificar el salto. |

- Antes de actualizar: copia fresca y probada (`COPIAS_PROBADAS.md`).
- Tras actualizar: `NC golive` del perfil, humo y C8.
- Todo cambio en producción sigue la puerta de `PRODUCCION.md` y necesita el OK del usuario.

## `NC dependencias`
```
NC dependencias [--hoy AAAA-MM-DD] [--registrar seguridad|menores|mayores|stack]
```
- Lee `mantenimiento.json` -> `revisiones` (fechas de la última revisión de cada tipo) y lista lo vencido y lo próximo.
- Detecta versiones en `composer.json` (`php`, `laravel/framework`), `pyproject.toml` (`requires-python`), `package.json`
  (`engines.node`) y en `mantenimiento.json` -> `stack` (si hay conflicto, gana el json).
- Fin de soporte con tabla interna fechada a 19/12/2026 (comprobar en https://endoflife.date). Vencido = FALLA; menos de 90 días = aviso.
- `--registrar seguridad` (o el tipo que toque) anota la fecha de hoy al terminar la revisión.

Tabla interna (a 19/12/2026, comprobar):
- PHP: 8.1 2025-12-31, 8.2 2026-12-31, 8.3 2027-12-31, 8.4 2028-12-31.
- Python: 3.10 2026-10-31, 3.11 2027-10-31, 3.12 2028-10-31, 3.13 2029-10-31.
- Node: 20 2026-04-30, 22 2027-04-30, 24 2028-04-30.
- MariaDB: 10.6 2026-07-06, 10.11 2028-02-16, 11.4 2029-05-29.
- Laravel: 10 2025-02-04, 11 2026-03-12, 12 2027-02-24.

Consecuencia práctica: PHP 8.2 caduca el 31/12/2026. Un Laravel en PHP 8.2 debe planificar el salto a 8.3.

## Enganche (auditoría de dependencias)
- La auditoría de CVE (pip-audit, npm audit, composer audit...) la hace otra herramienta. Aquí NO se duplica.
- `NC dependencias` busca el auditor en la constante `AUDITOR_DEPENDENCIAS` (rutas candidatas relativas a `nova_core`,
  p. ej. `nova_auditoria_dependencias.py`) o en `mantenimiento.json` -> `"auditor": "comando"`.
- Si existe, lo ejecuta con `--proyecto RAIZ --json` y resume su código de salida.
- Si no: `C9 auditoría: NO PROBADO: enganche sin instalar`. Eso impide marcar C9 como OK.
- Hasta que exista, C9 se marca a mano tras ejecutar `composer audit`, `npm audit` o `pip-audit` donde se pueda.

## Procedimiento de una revisión
1. `NC dependencias` -> ver qué está vencido.
2. Copia fresca. Rama nueva.
3. Actualizar solo lo que toca a ese tipo de revisión.
4. Tests y `NC golive --perfil ...`.
5. OK del usuario, publicar, C8.
6. `NC dependencias --registrar <tipo>`.
7. Anotar en el informe mensual (sección Actualizaciones).

## Casos con cuidado
- Laravel en Plesk sin SSH: el `composer install --no-dev` se hace en local y se sube el paquete (`RECETA_PLESK_SIN_SSH.md`). Plesk cambia la versión de PHP desde el panel: probar antes en local con esa versión.
- Migraciones en una actualización mayor: expand/contract y vuelta atrás probada (C2).
- Salto de PHP en el hosting: avisar al cliente, ventana tranquila (C7), humo completo.
