# Clonador: rehace en local una web de referencia

**Es para ESTUDIAR una referencia propia o con permiso. No se publican copias de webs ajenas.**

## Uso
- Nova: `nova_tarea.py --referencia <url> --carpeta <carpeta>` (solo se ejecuta; no se retoca su codigo).
- A mano: `motor/CLONAR.bat` (Windows), `motor/CLONAR.command` (macOS) o `motor/CLONAR.sh` (Linux). Tambien
  `<PYTHON> motor/clonar.py <url>`. Hace analizar -> crear -> verificar y da la nota.
- Antes de elegir una referencia: `<PYTHON> motor/radar.py <url>` dice si se deja clonar bien (estimacion, sin IA).
- Mirarlo a ojo: `herramientas/revision/` (careo, diferencias, mosaico). A React: `herramientas/exportar_react.py`.

## Donde quedan tus clones
1. En la carpeta de la variable `NOVA_CLONES`, si la pones.
2. En `clonador/workspace`, si ya tenias clones ahi: se siguen leyendo y guardando donde estan. No se mueve nada.
3. En `~/clones_web/workspace`, en instalaciones nuevas.

`<PYTHON> motor/rutas_clon.py` dice cual se esta usando.

## Que necesita
Playwright con Chromium, Pillow y numpy. La IA local (Ollama) es opcional y va apagada: los modelos se leen de
`~/.gemini/antigravity/scripts/nova_modelos.json` (claves `coder` y `vl`).

Comprobar que esta entero: `<PYTHON> test_clonador_web.py`.
