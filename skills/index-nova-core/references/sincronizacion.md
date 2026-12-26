# Sincronizar varios equipos (detalle de la Ley 8 de GEMINI.md)

- **Siempre en local:** reglas en `<NOVA_HOME>/config/`, indices en `config/skills/`, almacen en `antigravity/almacen/skills/`, scripts en
  `antigravity/scripts/`, memoria en `antigravity/memory/`. Sincronizar es opcional y solo cuando el usuario lo pide.
- **Con que:** un repositorio Git **privado** del usuario. UNA llamada, esperando a que termine:
  `<PYTHON> "<NOVA_HOME>/antigravity/scripts/nova_sync_pedir.py" configurar|bajar|subir|estado|resolver`. Los modos, que viaja y que no: skill
  `almacen/skills/gemini-cloud-sync/SKILL.md`.
- **Respuesta:** lo que devuelve, tal cual, sin explicar el mecanismo ni decir "al dia" por tu cuenta. Si es un conflicto, decide el usuario. No
  reintentes ni uses `git` a mano, `--no-verify` o `--force`.
- **Los proyectos** van cada uno en su propio repositorio (ver `proyectos-github.md`).
- **Las claves no se sincronizan.** Que nombres faltan en este equipo, sin ver valores: skill `almacen/skills/env-drift-sentinel/SKILL.md`.
