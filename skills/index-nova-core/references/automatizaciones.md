# Automatizaciones de Nova

Plantillas y como se ponen: `<NOVA_HOME>/antigravity/automatizaciones/LEEME.md`.

## Cuando proponer una
- Hay una tarea que se repite (cada noche, cada lunes...) y su salida es siempre del mismo tipo.
- No esta ya cubierta: nocturno (`nova_core/nova_nocturno.py`), Doctor, informe semanal, revision mensual e informe mensual de cliente.
- Si no sabes si compensa, pregunta al usuario antes de escribir nada.

## Script programado o automatizacion de Antigravity
| | Script (Programador de Windows, launchd o systemd/cron) | Automatizacion de Antigravity (`sidecar.json`) |
|---|---|---|
| Coste | 0 tokens de Gemini | una conversacion nueva por ejecucion (cuota) |
| Sirve para | comprobar, escanear, copiar, registrar | leer varias fuentes y redactar/decidir |
| Ejemplo | nocturno, Doctor | informe semanal, revision mensual |
| Quien la pone | el usuario: `antigravity/scripts/registrar_nocturno.py` (`--simular` lo cuenta, `--quitar` deshace) | el usuario: `antigravity/scripts/nova_automatizaciones.py poner <id>` y activarla en el panel (`/automation`) |

Regla: si basta un script, es script. Un agente solo si hace falta que Nova piense.

## Quien hace que
- Nova solo PROPONE: escribe `antigravity/automatizaciones/propuestas/<id>/sidecar.json` + `LEEME.md` (cuando se activa, a que hora, cuanto
  cuesta, como quitarla).
- El usuario crea y activa. Nova no escribe en `config/sidecars/` ni registra tareas del sistema (candado del hook).
- Siempre contexto NUEVO en cada ejecucion; si hay que recordar algo entre ejecuciones, va en un .md.
- El prompt debe ser autocontenido (rutas absolutas, salida esperada concreta, "no modifiques nada salvo el informe").
