# Edición de vídeo de Nova - FASE 1 (gratis, local) · 07/12/2026

Todo en Python + FFmpeg (+ `melt` de Kdenlive). Sin modelos locales, sin pago. Carpeta:
`<NOVA_HOME>/antigravity/herramientas/video/edicion/`. Python: `<PYTHON> <ruta>/script.py ...`.

## Lo primero: `reel_rapido.py` (v2, 24/12/2026)
**Una carpeta con clips -> reel vertical listo para subir + proyecto de Kdenlive.** Es el camino por defecto para "hazme un reel/vídeo con esto".

**Modo fácil** (carpeta + una frase; tú decides el resto):
`<PYTHON> reel_rapido.py "CARPETA" --dur 20`
Decide solo: el mejor trozo de cada clip, vertical sin bandas negras, cortes al ritmo (detecta el BPM), subtítulos si alguien
habla (Whisper local), música que baja con la voz, final fundido, -14 LUFS y revisor. La locución es el audio con `voz`,
`locucion` o `narracion` en el nombre; cualquier otro audio es la música. Orden de los clips = orden de nombre.

**Modo exacto** (quien pide sabe de vídeo: lo que da, manda; no lo cambies por tu cuenta):
| Pide | Opción |
|---|---|
| Orden, trozos y tiempos | `--clip a.mp4@2-5.5 --clip "b.mp4@0-3#recorte=30"` (repetible; no se ajusta al ritmo) |
| Encuadre | `#recorte=30` (30 = % del ancho donde está lo importante), `#medio=50`, `#desenfoque`, `#bandas`, o `--relleno` para todos |
| Transición | `--fundido 0.4` (por defecto, corte seco) |
| Color | `--color calido`, `frio`, `contraste` o `mi.cube` |
| Música | `--musica X`, `--musica-desde 32`, `--musica-db -8`, `--bpm 124`, `--bajada -14` |
| Voz y sonido de los clips | `--voz X`, `--voz-desde 1.5`, `--audio-clips si`, `no` o `-18` |
| Subtítulos | `--subs no`, `--subs mio.srt`, `--subs-estilo caja` |
| Formato y final | `--res 1080x1350`, `--fps 25`, `--lufs -16`, `--final 2`, `--sin-negro` |

Ver antes el plan sin gastar un render: `--sin-render`. Salida: `CARPETA/reel` (o `reel_2`..., nunca pisa) con `reel.mp4`,
`reel.kdenlive` (para retocar a mano), `reel.mlt` (para `melt`), `subtitulos.srt`, `hoja.jpg`, `plan.json` y `revision/`. **Mira siempre `hoja.jpg`** y lee las líneas `AVISO:`: díselas al usuario.
- Subtítulo mal escrito (nombres, marcas): corrige el `.srt` y repite con `--subs ese.srt`.
- Encuadre que corta lo importante: repite con `--clip` copiando los tiempos de `plan.json` y cambiando el `#recorte=NN` de ese clip.
- `POCA RAM` al transcribir: hacen falta 3 GB libres. Dilo; no quites los subtítulos por tu cuenta.
- **Retocar: El usuario abre `reel.kdenlive`, NO el `.mlt`** (Kdenlive no lo admite como proyecto). Todo va dentro y separado: planos con su encuadre
  («Transformar»), música y voz en su pista con el volumen como efecto, color en los efectos maestros («Aplicar LUT») y subtítulos en su pista.
  No muevas ni borres `reel.kdenlive.ass`, `color.cube`, `trabajo/` ni los clips: el proyecto los lee de ahí. Solo los -14 LUFS se ponen al exportar.
- **Clips horizontales:** el programa elige y lo dice en un `AVISO: encuadre...` (`recorte` pierde los lados; `medio` y `desenfoque` ponen el propio
  clip desenfocado detrás). Cuéntaselo al usuario. Se cambia para todos con `--relleno recorte` o `--relleno desenfoque`, o clip a clip con `#`.
- **Signos ¿ ¡:** se le da a Whisper un ejemplo bien puntuado y `signos_es.py` abre lo que él cerró. Nunca se inventa una pregunta: si algo lo parece
  y no lleva signos, sale un `AVISO: puede ser una pregunta`; escucha la voz y corrige el `.srt` si lo es.
- La música se apaga sola al final (`--final 1.5`, en segundos; `kdenlive_mlt.py` usa `--musica-salida 2`).
- No hace todavía: seguir a la persona, plantillas, palabra a palabra, rampas de velocidad, quitar fondo de persona.

**Si piden algo que no existe:** 1) busca aquí y en los niveles 1-3; 2) si no está, créalo en tu carpeta de trabajo (scratch), no en esta;
3) pruébalo con un trozo de 2-3 s y mira el fotograma; 4) úsalo y dile al usuario que es nuevo. Solo entra fijo aquí con tests.

## Cuándo -> qué -> cómo se comprueba

| Nivel | Cuándo | Receta (script) | Se comprueba |
|---|---|---|---|
| 1 | Recortar un trozo | `nivel1_basico.py cortar IN OUT --desde 5 --hasta 12 [--copiar]` | duración = hasta-desde |
| 1 | Juntar clips | `nivel1_basico.py unir OUT A B ...` (iguala 1280x720/30fps/audio) | duración = suma |
| 1 | Audio a volumen de plataforma | `nivel1_basico.py normalizar IN OUT --lufs -14` (loudnorm 2 pasadas) | LUFS final ±1,5 |
| 1 | Subtítulos quemados | `nivel1_basico.py subtitulos IN SRT OUT` | revisor + mirar un fotograma con texto |
| 2 | Montaje al ritmo de la música | `nivel2_intermedio.py al_beat OUT A B --bpm 120 --beats 4 --cortes 8` (el BPM lo da la música) | duración = cortes·beats·60/bpm |
| 2 | Énfasis / zoom | `nivel2_intermedio.py punch_in IN OUT --desde 2 --hasta 4 --zoom 1.3` | misma duración y resolución |
| 2 | Transición entre dos clips | `nivel2_intermedio.py transicion OUT A B --tipo fade --dur 1` | duración = A+B-dur |
| 2 | Look de color | `nivel2_intermedio.py lut IN OUT --estilo calido` o `--cube mi.cube` | fotograma antes/después |
| 3 | Vídeo pequeño sobre otro (PiP) | `nivel3_avanzado.py composicion OUT BASE SUP --pos br` | revisor + fotograma |
| 3 | Voz + música + original | `nivel3_avanzado.py multipista OUT VIDEO --pista voz.wav:0:1.0 --pista musica.mp3:0:0.25` | LUFS y silencios |
| 3 | Fondo verde fuera | `nivel3_avanzado.py croma OUT FONDO CLIP --color 0x00FF00` | fotograma |
| 3 | Línea de tiempo para el usuario | `nivel3_avanzado.py linea_tiempo P.mlt A@2-8 B --edl P.edl` | `<playlist>` válido; abre en Kdenlive |

Los scripts también se importan como módulos (`from nivel1_basico import cortar`).

## Kdenlive / melt
- Instalar (con el OK del usuario): Windows `winget install --id KDE.Kdenlive -e --source winget`; macOS `brew install --cask kdenlive`; Linux el
  paquete `kdenlive` (y `melt`). Hace falta también FFmpeg. Probado en Windows; macOS y Linux, sin probar.
- `kdenlive_mlt.py P.mlt clipA clipB@2-8 --render final.mp4` escribe el proyecto MLT y renderiza sin ventana con `melt`.
  Sin melt solo escribe el proyecto. Para que el usuario lo retoque: `proyecto_kdenlive.py P.mlt P.kdenlive` y abre el `.kdenlive`.
- **Fotos y fundidos (09/12):** `kdenlive_mlt.py P.mlt f1.jpg f2.png f3.jpg --foto-dur 4 --fundido 1 --render out.mp4`. Admite jpg/jpeg/png/webp/bmp
  (`--foto-dur S`, 3 por defecto, o `foto.jpg@0-2.5`) y `--fundido S` (0 = corte; solapa los clips: total = suma - (n-1)*S). Probado con melt:
  3 fotos de 4 s con fundido de 1 s = 10 s. Un video solo de fotos no tiene audio: `revisor_video.py ... --max-silencio 99`. No escribas otro script.
- **Vertical y música (13/12):** `--res 1080x1920 --fps 30 --musica m.mp3 --musica-db -6`.
  La música va en su propia pista (`pista_musica`, editable en Kdenlive), se repite si es más corta que el vídeo. Al repetirse
  cruza 1 s (`--musica-cruce`) y se apaga al final (`--musica-salida`). En vertical ya no salen bandas negras (`--relleno auto`); lee sus `aviso:`.
- **`melt` a pelo NO**: siempre a través de `kdenlive_mlt.py --render`.
- **Kdenlive (24/12):** el `.mlt` es para `melt`; la app necesita el `.kdenlive`. Comprobado en 26.08.3: el `.kdenlive` abre en ventana y carga los
  subtítulos. El `.edl` lo abren DaVinci/Premiere. **No lances `kdenlive`** (ni con `--render`) si hay uno abierto: le pasa el archivo a esa
  ventana y la cierra de golpe. Y `kdenlive --render` se cae si el proyecto lleva subtítulos: para exportar por consola, `melt` con el `.mlt`.

## Revisor (sin IA local)
`revisor_video.py VIDEO --carpeta fotos --dur-esperada 30 --res 1080x1920 --lufs -14`
Informe: duración, resolución, FPS, audio, LUFS, tramos negros, silencios, cortes de escena y JPG en inicio/medio/final
y antes/después de cada corte (Nova los mira con view_file). Salida 0 = OK, 1 = FALLA. Nada se da por hecho sin esto.

## Ejemplo completo
`recetas/reel_3_herramientas/`: un reel vertical entero (Blender, voz, rótulos y montaje) para aprender cómo encajan las piezas.

## Pruebas
- Tests: `python -m unittest test_edicion test_reel_rapido test_storyboard` (los de `melt` se saltan si no está instalado).
- Punta a punta: `python prueba_extremo.py` (testsrc+tono -> recetas -> proyecto MLT -> melt -> revisor).

- **Storyboard por planos (12/12):** `storyboard_planos.py planificar --guion G.json --salida DIR` genera prompts por plano para Google Flow/Veo (`lista_planos.md`, `planos.json`, `clips_kdenlive.txt`); `storyboard_planos.py montar --guion G.json --clips DIR/clips --proyecto P.mlt [--fundido S] [--edl X.edl] [--render X.mp4]` monta los clips con `kdenlive_mlt` (avisa de clips cortos, sale con 2 si faltan). Ejemplo: `ejemplos/guion_planos_ejemplo.json`; tests: `test_storyboard.py`.
