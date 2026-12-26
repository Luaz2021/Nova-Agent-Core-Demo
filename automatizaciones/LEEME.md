# Automatizaciones de Nova

Conversaciones que Antigravity abre solo a una hora fija. Aquí solo hay **plantillas**: ninguna está activa. Las activas
viven en `~/.gemini/config/sidecars/`, y ahí Nova no escribe sin tu aprobación (cada una gasta cuota de Gemini).

| Plantilla | Cuándo | Qué deja |
|---|---|---|
| `informe_semanal` | lunes a las 9:00 | `semana_<fecha>.md`: modelos usados, último nocturno, cuota y lecciones |
| `revision_mensual` | día 1 a las 9:30 | `mes_<AAAA-MM>.md`: dependencias viejas o vulnerables y deuda técnica (solo propone) |
| `informe_mensual_cliente` | día 2 a las 9:30 | un informe de mantenimiento por proyecto y la lista en `mantenimiento_<AAAA-MM>.md` |
| `prueba_hooks` | nunca sola: a mano | comprueba si los vigilantes de Nova miran también las automatizaciones |

Los informes van a la misma carpeta que los del nocturno: `antigravity/memory/informes`, o `informes` dentro de tu
carpeta de trabajo si elegiste una (`nova_trabajo.py elegir`).

## Ponerla (Windows, macOS y Linux)

`<PYTHON>` es el Python de Nova (`~/.gemini/nova_env`):

```
<PYTHON> ~/.gemini/antigravity/scripts/nova_automatizaciones.py
<PYTHON> ~/.gemini/antigravity/scripts/nova_automatizaciones.py poner informe_semanal --zona Europe/Madrid
```

1. La copia con las rutas de tu equipo. Otra hora: `--cron "30 8 * * 1"` (minuto hora día mes día-semana).
2. En Antigravity abre el panel de Automatizaciones (`/automation`), búscala y **actívala**: llega en pausa.
3. Haz una **ejecución de prueba** desde el panel para aprobar los permisos: lo que no esté aprobado se deniega solo.

Quitarla: `nova_automatizaciones.py quitar informe_semanal` (la aparta a `antigravity/backups`, no la borra).

Nova puede proponerte otras en `automatizaciones/propuestas/<id>/sidecar.json`; las revisas y las pones tú.
