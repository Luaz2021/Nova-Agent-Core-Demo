# CARRIL EDICIÓN DE VÍDEO (kit corto)

Cuándo: el usuario pide montar, cortar, subtitular, sonorizar o exportar un vídeo. Herramientas: `herramientas/video/edicion/LEEME.md` (léelo).

## Empieza por aquí: `reel_rapido.py`
Si te dan **clips, fotos o una carpeta** y quieren un reel o vídeo corto, NO montes a mano: una orden lo hace entero.
- **Fácil** ("hazme un reel de 20 s con esto"): `<PYTHON> antigravity/herramientas/video/edicion/reel_rapido.py "CARPETA" --dur 20`.
  No pidas guion ni preguntes detalles: hazlo, mira `hoja.jpg` y enséñalo.
- **Exacto** (te dan tiempos, cortes, color, transiciones o una referencia): las mismas herramientas con SUS valores (`--clip a.mp4@2-5.5`,
  `--fundido`, `--color`, `--musica-desde`...; tabla en el LEEME). No cambies un valor que te han dado; si algo no cuadra, dilo.
- **Piden algo que no existe:** búscalo en el LEEME; si no está, créalo en tu scratch, pruébalo con 2-3 s y míralo. No lo metas en
  `herramientas/` por tu cuenta: entra fijo solo con tests y el vale del usuario.
Lee las líneas `AVISO:` y cuéntalas (sobre todo el encuadre elegido y las posibles preguntas sin signos). Para retocar a mano se abre
`reel.kdenlive`: lleva dentro subtítulos, color, música y encuadres. Luego vale la "Regla de hecho" de abajo (el revisor ya lo pasa la orden).

## Qué camino (elige UNO)
1. **Código (Remotion / HyperFrames / motion-design):** vídeos explicativos o animados que se *generan* (texto, gráficos, escenas diseñadas). No hay grabación real.
2. **Generativa (Veo / Flow):** SOLO B-roll puntual que no se puede grabar ni programar. Nunca como cuerpo del vídeo. No tocar sin que el usuario lo pida.
3. **FFmpeg + Kdenlive/melt:** hay material real (grabaciones, clips) que cortar, unir, subtitular, mezclar. Recetas en 3 niveles (1 básico, 2 intermedio, 3 avanzado). Para que el usuario retoque: `kdenlive_mlt.py` (proyecto `.mlt` + `.edl`), renderizado con `melt` y `proyecto_kdenlive.py` para sacar el `.kdenlive` que abre el usuario.
Mezcla habitual: (1) o (3) para el cuerpo, (2) solo huecos.

## Regla de hecho (obligatoria)
Antes de decir "listo": `revisor_video.py <video> --carpeta <fotos> --dur-esperada N --res WxH [--lufs -14]` con rc 0, y mira
con view_file al menos los fotogramas de inicio, un corte y el final. FALLA = arreglar y repetir; nunca "ya está" sin informe.

## Reglas
- Nada de pago ni modelos locales (InternVL/Ollama). El revisor es solo ffmpeg.
- Salida siempre en una carpeta de proyecto, nunca sobrescribir el original.
- Dónde generas: en tu `scratch` (`scratch/<nombre>`; ruta exacta: `<PYTHON> "<NOVA_HOME>/antigravity/scripts/nova_rutas.py"`), salvo que el usuario te dé una carpeta concreta; nunca en Temp ni suelto. `prueba_extremo.py` ya guarda ahí por defecto (`scratch/video_edicion/prueba_<fecha>`).
- Si `melt` no está instalado, dilo y usa ffmpeg; no inventes un render.

## Método de edición
Para vídeos con guion o explicativos. Para un reel con clips ya grabados usa `reel_rapido.py` y sáltate el paso 1.
Orden fijo, no te saltes pasos.
1. **Guion antes que nada.** Primero el problema, luego la solución. Escenas cortas (una idea cada una), tono cercano con un toque de humor. Enseña el guion al usuario y que lo apruebe antes de animar o cortar. Tabla: escena -> texto -> duración base -> formato.
2. **Escenas con piezas reutilizables.** Un vídeo es una lista de escenas sobre un mismo estilo (paleta, 2 tipografías, figuras originales; nunca marcas ni personajes de terceros). Se parte de una plantilla y se cambia solo la lista de escenas. En Nova: Remotion/HyperFrames para escenas dibujadas; FFmpeg/Kdenlive si hay material real.
3. **Texto en pantalla y subtítulos.** Subtítulos siempre (se ve sin sonido); grandes en vertical, nunca tapando lo importante. Formato España: euros `15,00 €`, `+34`, "factura".
4. **Voz primero, imagen después.** Genera la voz de cada escena (`herramientas/video/generar_voz.py`) y ajusta cada escena a la duración de SU audio: entrada ~0,5 s + cola ~1,4 s. Así la narración nunca se desborda. "Pausado" = vocalizar con pausas, no hablar lento. Mide con ffprobe y cuadra escena-audio 1:1.
5. **Varios formatos desde la misma fuente:** 16:9 (1920x1080), 4:5 (1080x1350), 9:16 (1080x1920). En vertical: escena centrada, título arriba, subtítulos grandes debajo. Receta `unir` normaliza resolución/fps.
6. **Cómo se comprueba (siempre):** (a) fotogramas de los 3-4 momentos más cargados en 16:9 y en 9:16, buscando solapes con subtítulos y textos cortados; (b) `revisor_video.py` con duración, resolución y LUFS (-14); (c) ver que la duración total = suma de audios. Si algo falla, arreglar y repetir.
7. **Entrega:** guarda los archivos en la carpeta del proyecto (no solo en el chat) y deja al usuario elegir formato; el MP4 final con ffmpeg/melt, y el `.kdenlive` si quiere retocarlo.
