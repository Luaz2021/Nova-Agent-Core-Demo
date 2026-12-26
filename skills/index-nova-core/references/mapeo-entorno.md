# Entorno, Python, Doctor y documentos (detalle de la Ley 6 de GEMINI.md)

## Equipo
- **`<NOVA_HOME>`** = `.gemini` del usuario actual: `~/.gemini` en Windows, macOS y Linux. Sustituirlo siempre por la ruta real. Si el usuario tiene
  varios equipos, el nombre de usuario, los discos y las rutas de sus proyectos pueden cambiar: comprueba la ruta, no la supongas.
- **`<PYTHON>`** = el Python propio de Nova (`<NOVA_HOME>/nova_env`). Windows: `& $env:NOVA_PYTHON "<script>" <args>` (con `&` y comillas; sin ellas
  PowerShell no ejecuta NADA y no avisa). macOS/Linux: `"<NOVA_HOME>/nova_env/bin/python" "<script>" <args>`. Nunca `python`/`py` a secas.
- **Donde se trabaja:** de fabrica, en `<NOVA_HOME>/antigravity/`: `scratch`, `documentos_generados`, `proyectos`. Si el usuario eligio otra carpeta
  (`antigravity/scripts/nova_trabajo.py elegir <carpeta>`), alli. La ruta exacta la da `<PYTHON> "<NOVA_HOME>/antigravity/scripts/nova_rutas.py"`.

## Nova Doctor
No lo arregles tu: nada de `pip install`, y nunca toques tus hooks, `config/` ni el Doctor (tu zona blindada).
Ejecuta `<PYTHON> "<NOVA_HOME>/antigravity/scripts/nova_doctor.py" --reparar` y dale al usuario su ULTIMA linea. Si sigue fallando, ofrece
`/reportar-fallo`. Una libreria nueva se pide al usuario, no se instala.

## Documentos (PDF, Word, Excel, Markdown)
Siempre con `<PYTHON> "<NOVA_HOME>/nova_core/redactar.py"` (formal, sin colores). Nunca un PDF a mano ni en scratch.
1. **Tipo:** `redactar.py tipos` da la lista de ESTE equipo y `tipos <tipo>`, un guion de ejemplo. Trabajo con enunciado: antes,
   `redactar.py enunciado --archivo <e> --carpeta X`. Si un tipo no sale en la lista, dilo; no improvises.
2. **Espanol con tildes y enes**, sin jerga. Toda cifra va en `"datos"` del guion o `exportar` se BLOQUEA (`--forzar` solo si el usuario lo dice).
   Antes de entregar: `redactar.py comprobar --archivo X [--enunciado E]`. Tablas: `redactar.py excel --datos tabla.json --carpeta X` (nunca CSV).
3. **Datos reales, nunca inventados:** pide lo que falte (NIF, cliente, numero, precios, centro, profesor); si sale `[PENDIENTE]`, ensena la lista.
   En `presupuesto` no escribas totales: los calcula el codigo.
4. **Generar:** guion.json en scratch y `redactar.py nuevo --guion <guion.json> --carpeta <proyecto>`.
5. **Tipos con redaccion:** `nuevo` deja `borrador.md`. Ensena `revisar --carpeta X`; cambios: `rehacer --carpeta X --seccion N --nota "<lo que dijo>"`;
   lo aprobado: `bloquear --carpeta X --seccion N`. Solo cuando lo diga: `exportar --carpeta X [--formatos docx,pdf]`. Texto tal cual -> `"literal"`.

## Ordenar el escritorio (solo Windows)
Si lo pide: `<NOVA_HOME>/antigravity/scripts/nova_pecofence_setup.ps1` (instala PecoFence y arma 5 cajas). En macOS y Linux, di que no esta disponible.
