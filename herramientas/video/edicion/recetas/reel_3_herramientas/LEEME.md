# Receta: reel vertical "3 herramientas" con personajes 3D (41 s)

Ejemplo completo de un reel hecho por programa: escena de Blender, voz, rótulos animados y montaje. Los personajes (Pompi y Tico), el guion
y los rótulos son propios; el **formato** (duración y orden de los planos) se estudió de un reel de otra persona. Úsalo para aprender cómo
encajan las piezas y haz tu propio guion y tu propio ritmo.

Las rutas internas usan `Path(__file__).parents[1]` como carpeta del proyecto: copia estos archivos a un proyecto con `blender/`
(`escena_v2.py`, `render_v2.sh`, `tiempos_v2.json`), `montaje/` (el resto), `audio/ayla_v2/`, `render/`, `assets/` y, si quieres comparar, `referencia/`.

| Archivo | Qué hace |
|---|---|
| `escena_v2.py` | Blender 5.2 sin ventana: dos personajes, set nocturno con ciudad (nodos), cambio de material animado, expresiones, `--still T` |
| `render_v2.sh` | Renderiza todos los planos y los pasa a mp4. En Windows, desde Git Bash. Blender: variable `NOVA_BLENDER` |
| `tiempos_v2.json` | Tiempos del reel (materiales, cámara cerca) |
| `alinear_v2.py` | faster-whisper en local: tiempos por palabra de las frases de la voz |
| `rotulos_v2.py` | Rótulos animados fotograma a fotograma con PIL. Lleva el guion y las coordenadas de ESTE reel: cámbialos por los tuyos |
| `montar_v2.py` | Base con kdenlive_mlt + melt, rótulos, voz + música, normalizar a -14 y revisor. `--provisional`, `--probar t1,t2`, `--reusar-base` |
| `comparar_v2.py` | Hoja con tu referencia y tu versión en los mismos segundos (las capturas de la referencia las pones tú y no se publican) |

**No viene incluido:** los materiales (Poly Haven, CC0: `herramientas/3d/polyhaven_cli.py`, los nombres están en `tiempos_v2.json`), la voz
(`herramientas/voz_clon/clonador.py lote`) y los vídeos.
Hecho y usado en Windows. En macOS y Linux las rutas y las letras tienen su alternativa, pero está **sin probar** (los emojis de los
rótulos pueden fallar: allí esa letra solo admite algunos tamaños).
