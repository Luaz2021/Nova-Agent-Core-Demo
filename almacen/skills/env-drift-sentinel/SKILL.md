---
name: env-drift-sentinel
description: "Saber que variables de entorno le faltan a un proyecto en este equipo comparando solo los NOMBRES de .env y .env.example. Nunca lee en voz alta, guarda ni sube un valor."
---

# Env Drift Sentinel (que variables faltan, solo por nombre)

## Para que
Un proyecto funciona en un equipo y falla en otro porque a su `.env` le falta una variable. Esto dice **cual**, no cuanto vale.

## Como funciona
La lista que viaja entre equipos es `.env.example`: va en el Git del proyecto y solo lleva nombres, sin valores.

```
<PYTHON> "<NOVA_HOME>/antigravity/almacen/skills/env-drift-sentinel/scripts/nombres_env.py" comparar <proyecto>
<PYTHON> "<NOVA_HOME>/antigravity/almacen/skills/env-drift-sentinel/scripts/nombres_env.py" apuntar <proyecto>
```

- `comparar`: que nombres faltan en este equipo, cuales estan vacios y cuales no estan apuntados. No cambia nada. Sale con 1 si falta algo.
- `apuntar`: anade a `.env.example` los nombres que solo estan en `.env`, siempre **sin valor**. No toca `.env`.
- Otros archivos: `--env .env.local --ejemplo .env.sample`.

## Protocolo
1. Equipo donde funciona: `apuntar`, y el usuario sube `.env.example` con su proyecto.
2. El otro equipo: `comparar`. Dile al usuario los nombres que faltan y donde se consigue cada clave.
3. El valor lo pone **el usuario** en su equipo. No se lo pidas por el chat ni lo escribas tu.

## Reglas
- No abras `.env` para mirar: usa el script, que solo ensena nombres.
- Los valores no se copian a una nube, al repositorio, al chat ni a la memoria. Para llevarlos de un equipo a otro, un gestor de contrasenas.
- `.env` tiene que estar en `.gitignore`; el script avisa si no lo esta.
