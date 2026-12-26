---
name: gemini-cloud-sync
description: "Tener la misma Nova en varios equipos (Windows, macOS o Linux) con un repositorio Git privado del usuario: configurar, 'sincroniza', 'sube los cambios' y resolver conflictos."
trigger: model_decision
---

# La misma Nova en varios equipos (repositorio Git privado)

Es **opcional**: sin activarlo, Nova vive entera en el equipo. No depende de ninguna nube de archivos.

## 1. Cuando se activa
"configura el sync", "sincroniza", "sube los cambios", "como va el sync", "quiero lo mismo en el portatil".

## 2. Una sola llamada
`<PYTHON> "<NOVA_HOME>/antigravity/scripts/nova_sync_pedir.py" <modo>`

| Dice el usuario | Modo | Que pasa |
|---|---|---|
| "configura el sync" | `configurar` | Explica las dos formas. `--guiame`: lo hace el, paso a paso. `--hazlo`: lo haces tu; primero explica que crea y que sube, y solo con su permiso `--hazlo --si` |
| pega la direccion de un repositorio (o es el segundo equipo) | `configurar --url DIRECCION` | Con su permiso, `--si` |
| "sincroniza" | `bajar` | Trae lo de sus otros equipos |
| "sube los cambios" | `subir` | Guarda lo de este |
| "como va el sync" | `estado` | Lo cuenta sin cambiar nada |

Cuenta la respuesta tal cual, sin explicar el mecanismo. No uses `git` a mano en ese repositorio.

## 3. Que viaja y que no
- **Viaja:** la memoria (`memory/*.md` y `aprendido.jsonl`), los datos personales del perfil, las reglas si las ha cambiado y las skills que ha
  puesto el.
- **No viaja nunca:** claves, `.env`, hooks, el Python de Nova ni los proyectos. Cada proyecto va en su propio repositorio.
- Para saber que claves faltan en el otro equipo, sin mover ningun valor: skill `env-drift-sentinel`.

## 4. Conflictos
Si sale PREGUNTA, dos equipos cambiaron lo mismo: ensenale las diferencias y, con lo que decida, `resolver ARCHIVO --la-mia` o `--la-otra`.
Nunca decidas tu ni fuerces una subida.

## 5. Seguridad
- El repositorio tiene que ser **privado**. Si es publico, o no se puede saber, no se sube nada.
- Nunca pidas ni aceptes contrasenas o tokens: la sesion la inicia el usuario en la pagina oficial.

## 6. Equipo nuevo
1. Instalar Nova con su instalador. 2. `configurar --url DIRECCION` del repositorio que ya tiene. 3. `bajar`.
4. `<PYTHON> "<NOVA_HOME>/antigravity/scripts/nova_doctor.py"` y decirle su ultima linea. 5. Las claves las pone el en este equipo.
