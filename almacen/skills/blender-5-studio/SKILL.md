---
name: blender-5-studio
description: "Blender 5.x desde Nova y Claude: render sin ventana con estudio_blender.py, Geometry Nodes con blender_gn_builder.py (verificado en Blender real) y, cuando el usuario lo active, mcp-for-blender con bucle visual del viewport."
---

# Blender 5 Studio

Blender NO viene con Nova. Comprobado con Blender 5.2 LTS en Windows; en macOS y Linux, sin probar.
`<PYTHON> herramientas/3d/blender_gn_builder.py --donde` dice su ruta (variable `NOVA_BLENDER`, PATH y las carpetas normales de cada
sistema); con esa ruta se lanza `estudio_blender.py`. Si no aparece: NO rastrees el disco. Para y dile al usuario en una linea que Blender no esta en este equipo y si quiere instalarlo
(unos 400 MB, con su OK): Windows `winget install --id BlenderFoundation.Blender -e`; macOS `brew install --cask blender`; Linux
`flatpak install flathub org.blender.Blender` o el paquete de su distribucion. O desde https://www.blender.org/download/.

## 1. Que usar primero (de mas seguro a menos)
1. **Sin ventana, por script (lo normal):** `herramientas/diseno/kit_premium_3d/estudio_blender.py`
   (modelo -> render 4K, cenital, video y .glb). Para HDRIs y texturas CC0 baja antes con
   `herramientas/3d/polyhaven_cli.py` (ver skill `polyhaven-assets`).
2. **Geometry Nodes:** describe el grafo en JSON y compilalo con
   `herramientas/3d/blender_gn_builder.py --entrada grafo.json --salida gn.py --verificar-blender`.
   La validacion previa solo mira ids y enlaces; **la prueba de verdad es `--verificar-blender`**
   (ejecuta el script en Blender sin ventana y saca nodos, enlaces y vertices). Sin `[verificado]` no esta hecho.
3. **MCP de Blender en directo (`mcp-for-blender`, OPCIONAL: lo instala el usuario y no viene con Nova):** servidor `blender` en `mcp_config.json`,
   en MODO SEGURO (solo bpy, bmesh, mathutils y stdlib pura; nada de os, subprocess, red, open ni eval) y sin telemetria.
   Para usarlo, el usuario abre Blender y en el panel N -> pestana BlenderMCP pulsa **Start MCP Server** (y Stop al acabar).
   Herramientas reales: `get_scene_info`, `look` (captura del viewport), `execute_blender_code`, `search_assets` /
   `import_asset` (Poly Haven y otros), `get_addon_status`. Las de pago (`generate_3d`, `generate_image`,
   `generate_video`, `generate_gaussian_world`) NO se usan sin preguntar al usuario (cuestan creditos o claves).
   Si el modo seguro rechaza algo, no busques rodeos: usa la via 1 (script por estudio_blender) o pide [ATASCO].
   Licencia GPL-3.0 desde la 2.4.0 (por eso no se reparte con Nova).

## 1b. Trampas del MCP (probado con la 2.5.2)
1. **Poly Haven viene APAGADO en cada escena.** Lo primero, con `execute_blender_code`:
   `bpy.context.scene.blendermcp_use_polyhaven = True`. Si una respuesta dice "switched off" NO es un "ok":
   el MCP no lo marca como error, asi que LEE el texto de cada respuesta.
2. **Comprueba cada paso** con `get_scene_info` antes del siguiente (un import que no entra hace petar el codigo de despues).
3. **NUNCA el render final por MCP:** Blender se queda "No responde" minutos y el MCP corta a los 180 s.
   Para mirar: `look` (render rapido, ~20 s). Para el final: guarda el `.blend` (`bpy.ops.wm.save_as_mainfile`,
   permitido) y renderiza sin ventana con `estudio_blender.py` o `blender -b archivo.blend -f 1`.
4. **Modo seguro:** ni `os` ni `pathlib`; rutas como texto con `/`. Guardar, renderizar e importar/exportar SI.
5. `look` con `mode='angles'` encuadra todo: pasa `target=['NombreObjeto']` para ver el producto.
6. Los modelos de Poly Haven llegan a tamano real: no hace falta `target_size` (si en Sketchfab/Poly Pizza).

## 2. Reglas duras de Blender 5.x
1. **Motores:** `CYCLES`, `BLENDER_EEVEE` (en 5.x vuelve a llamarse asi; comprobado en 5.2) o `BLENDER_WORKBENCH`.
2. **Escala real:** 1 unidad = 1 metro. Comprueba `obj.dimensions` antes de colocar.
3. **Guardar antes de operar** si trabajas con MCP o scripts destructivos (`bpy.ops.wm.save_mainfile()`).
4. **Camara calculada, no a ojo:** distancia desde el bounding box, 35-50 mm en producto. Que mire a la cara frontal.
5. **Colecciones limpias:** `01_Entorno`, `02_Hero`, `03_Props`, `04_Luces_Camaras`. Nada de `Cube.004` sin nombre.
6. **Sockets de grupos:** API de interfaz (`ng.interface.new_socket`); nada de `ng.inputs.new` (eliminado en 4.0).

## 3. Bucle de trabajo
1. Inspecciona la escena (script que liste objetos, o `get_scene_info` con el MCP).
2. Base CC0 primero (HDRI y materiales de Poly Haven) en vez de modelar props comunes.
3. Bloques pequenos y deterministas (cada arbol de nodos se borra y se recrea igual).
4. **Mira el resultado:** render de prueba o `look` (MCP); busca objetos flotando, clipping, escala
   rota o luz quemada. Maximo 2-3 iteraciones; si no sale, [ATASCO] al usuario.

## 4. Donde si y donde no
- **Si:** blocking de escenas, scatter de assets, piezas parametricas, Geometry Nodes, materiales PBR, HDRI,
  exportar `.glb`, renders por lotes.
- **No:** modelado organico con topologia limpia, UVs artisticas, rigging facial. Para un hero organico, malla base
  generada (Tripo, Rodin, Hunyuan3D: ojo, coste y licencia) y retopologia fuera del LLM.

## 5. Definicion de hecho
- `.blend` guardado, colecciones ordenadas, escala comprobada.
- Una captura o render que MIRAS antes de entregar (0 clipping, 0 flotando, luz legible).
- Para web: `.glb` con texturas empaquetadas y orientacion comprobada.
