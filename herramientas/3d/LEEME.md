# Herramientas 3D (Blender 5.2 + Poly Haven) - 12/12/2026

Kit de Nova promovido y arreglado por Claude. Solo libreria estandar de Python, 0 tokens.

## Que hay
| Archivo | Para que |
|---|---|
| `polyhaven_cli.py` | Buscar y descargar assets CC0 de Poly Haven (`categorias`, `buscar`, `info`, `descargar`). Descarga por bloques (`.part` y renombre), errores claros, rutas blindadas |
| `blender_gn_builder.py` | JSON -> script `bpy` de Geometry Nodes (Blender 5.x); `--verificar-blender` lo ejecuta de verdad |
| `ejemplos/gn_pedestal_parametrico.json` | Grafo de ejemplo (cilindro 48 vertices, 2 tapas = `verts=96`) |
| `mcp_blender/` | Propuesta para conectar Blender por MCP (`mcp-for-blender==2.5.2`, de terceros). No viene activado: necesita el OK del usuario |
| `test_3d.py` | Tests (sin red por defecto) |

## Comandos (Windows, macOS y Linux; en macOS y Linux, sin probar)
Dentro de `<NOVA_HOME>/antigravity/herramientas/3d`:
```
<PYTHON> polyhaven_cli.py buscar --tipo hdris --query studio --limite 5
<PYTHON> polyhaven_cli.py info studio_small_09
<PYTHON> polyhaven_cli.py descargar studio_small_09 --tipo hdris --res 1k --formato hdr --salida ./assets [--incluir-dependencias] [--saltar-existentes]
<PYTHON> blender_gn_builder.py --donde      # donde esta Blender en este equipo
<PYTHON> blender_gn_builder.py --entrada grafo.json --salida gn.py --verificar-blender   # ruta de Blender opcional tras el flag
<PYTHON> -I test_3d.py      # tests; NOVA_TEST_RED=1 busca de verdad en Poly Haven, NOVA_TEST_BLENDER=1 abre Blender sin ventana
```
Blender se busca en la variable `NOVA_BLENDER`, en el PATH y en la carpeta normal de cada sistema.
`descargar` crea `<salida>/<asset_id>\...`. Tipos: `hdris` (hdr/exr), `textures` (blend), `models` (gltf/fbx/blend).
`--incluir-dependencias` baja tambien las texturas del `.blend`/`.gltf` (rutas relativas validadas).

## Flujo
1. `polyhaven_cli.py` baja el HDRI/modelo/textura (CC0).
2. Segun el caso:
   - **Escena de producto o web con 3D:** `herramientas/diseno/kit_premium_3d/estudio_blender.py` (render 4K, recorrido y `.glb`).
     HDRI de entorno opcional con `--hdri` (ver abajo).
   - **Geometria procedural:** `blender_gn_builder.py` genera el script `bpy`; con `--verificar-blender` se comprueba en Blender
     sin ventana (`[verificado] nodos=N enlaces=M verts=V`, codigo de salida != 0 si falla).
3. Blender 5.x (`<BLENDER>`, la ruta que da `--donde`) ejecuta el resultado.

### Encadenar con estudio_blender.py
```
<PYTHON> polyhaven_cli.py descargar studio_small_09 --tipo hdris --res 1k --formato hdr --salida ./assets
"<BLENDER>" --background --python ../diseno/kit_premium_3d/estudio_blender.py -- modelo.glb salida --nombre pieza --hdri ./assets/studio_small_09/studio_small_09_1k.hdr [--hdri-fuerza 1.0]
```
(en PowerShell, `&` delante de la ruta de Blender entre comillas)
`--hdri` es opcional: sin el, `estudio_blender.py` funciona exactamente igual que antes (fondo de color). Con el, el HDRI sustituye
al color del mundo (ilumina y se ve de fondo); la mesa de piedra y las 3 luces de area siguen. Si el archivo no existe, sale con codigo 2.

## Validacion y verificacion (no confundir)
La validacion previa del builder solo comprueba la estructura (ids unicos, tipo presente, enlaces a ids existentes). Que un tipo de
nodo o un socket existan en Blender solo lo comprueba `--verificar-blender`. El script generado ya da mensajes claros
(`[gn] Nodo 'x' ...: no existe la entrada 'y'. Disponibles: [...]`).

## Seguridad de `polyhaven_cli.py`
`asset_id` solo `[A-Za-z0-9_-]`; toda ruta de `include` debe quedar dentro de `<salida>/<asset_id>` (se rechazan `..`, absolutas y unidades,
y se valida todo antes de bajar nada); solo URLs https; User-Agent `Nova-PolyHaven-CLI/1.1 (herramienta local; +https://polyhaven.com)`.

## Avisos
- **Licencia:** los assets de Poly Haven son CC0 (uso libre). Si una app publica usa su API en vivo, mostrar el credito "Powered by Poly Haven".
- **MCP de Blender (opcional):** `mcp_blender/instalar_blender_mcp.py` solo mira; con `--aplicar` instala el addon, y eso lo decide el
  usuario. Es GPL-3.0 y de terceros: Nova no trae su codigo, lo baja `uvx`. El socket 9876 no tiene autenticacion: solo localhost,
  con `BLENDER_MCP_SAFE_MODE=1` y el servidor encendido solo mientras se trabaje.
