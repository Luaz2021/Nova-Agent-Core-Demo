---
name: polyhaven-assets
description: "Buscar y bajar HDRIs, texturas PBR y modelos 3D CC0 de Poly Haven con polyhaven_cli.py (0 tokens, sin API key), para Blender y para Three.js/WebGL."
---

# Poly Haven Assets (CC0, sin API key)

Poly Haven (`https://polyhaven.com`): HDRIs, texturas PBR y modelos 3D en **CC0** (uso comercial sin atribucion
obligatoria). API publica `https://api.polyhaven.com` sin clave. Guia para agentes: `https://polyhaven.com/llms.txt`.
No hace falta el addon de pago: usamos el CLI propio (y, con Blender abierto y el servidor del addon encendido,
`search_assets` / `import_asset` de `mcp-for-blender`, si el usuario lo ha instalado).

## 1. CLI (`herramientas/3d/polyhaven_cli.py`)
- Categorias: `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/3d/polyhaven_cli.py" categorias hdris`
- Buscar: `... buscar --tipo textures --query wood --limite 10`
- Formatos y resoluciones: `... info studio_small_09`
- Bajar: `... descargar studio_small_09 --tipo hdris --res 1k --formato hdr --salida "<carpeta>"`
  (texturas/modelos en gltf: anade `--incluir-dependencias`; `--saltar-existentes` para no repetir).
Baja por bloques a disco y rechaza rutas raras que intenten salirse de la carpeta.

## 2. Resoluciones recomendadas
| Destino | Tipo | Res | Formato |
| :--- | :--- | :--- | :--- |
| Web / Three.js | HDRI | 1k | hdr |
| Web / Three.js | Modelo o textura | 1k-2k | gltf + dependencias |
| Blender (Cycles/EEVEE) | HDRI | 2k-4k | exr o hdr |
| Blender | Textura PBR | 2k (4k solo hero) | blend o gltf |

## 3. Etiqueta de la API
- User-Agent propio (ya puesto en el CLI). Nada de descargas masivas ni 8K si basta 1-2K.
- Si una app PUBLICA usa la API en vivo: credito visible "Powered by Poly Haven".
- Los assets bajados van a la carpeta del proyecto (`1_legado` o la de trabajo).

## 4. Complementos (no instalados; evaluar antes)
- ambientCG (texturas CC0). Sketchfab (token, licencias variadas: comprobar cada modelo).
- Hero assets generados por IA (Tripo, Rodin, Meshy, Hunyuan3D): de pago o con limites; preguntar al usuario.
