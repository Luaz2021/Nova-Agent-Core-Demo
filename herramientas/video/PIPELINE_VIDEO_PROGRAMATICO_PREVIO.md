# PIPELINE AGENTICO DE VIDEO PROGRAMATICO: MARCO MAESTRO DE PRODUCCION

Documento tecnico de referencia para la generacion automatizada de video de alta retencion (Reels, TikTok, Shorts y Demos SaaS) operada por agentes IA a coste minimo y con determinismo absoluto.

---

## 1. LOS 5 PRINCIPIOS SAGRADOS DE INGENIERIA

1. **Audio-First (El Audio Dicta el Tiempo):**
   - Prohibido asumir duraciones visuales antes de tener el audio locutado.
   - El audio se genera y alinea primero con marcas de tiempo por palabra (*word-level timestamps*).
   - Cada escena del guion se mapea a un rango de indices de palabras; la duracion de la escena la manda la voz.

2. **Subtitulos en el DOM (Cero Filtro de Subtitulos en FFmpeg):**
   - Los subtitulos se renderizan como elementos HTML estilizados dentro del motor de video (HyperFrames/Remotion).
   - Elimina al 100% los fallos de rutas con letras de unidad de Windows (`C:\`) en el filtro `subtitles` de FFmpeg.
   - Permite que el validador programatico de Safe Zones audite los subtitulos junto con el resto de la interfaz.

3. **QA Hibrido: Programatico Primero, Multimodal Despues:**
   - *Paso 1 (Programatico):* Comprobar mediante Playwright/Puppeteer que los `getBoundingClientRect()` de elementos y subtitulos respeten la mascara de Safe Zones.
   - *Paso 2 (ffprobe):* Validar resolucion exacta (1080x1920), 30 fps estables, formato `yuv420p` y duracion sincronizada con el audio (+/- 0.1s).
   - *Paso 3 (Multimodal):* Inspeccion visual con vision artificial en los limites de cada escena para auditar legibilidad y contraste.

4. **Dependencias Congeladas y Aislamiento (Prohibido `npx` en Caliente):**
   - Cero ejecuciones de `npx` en runtime para evitar roturas por actualizaciones de librerias de terceros.
   - Plantillas locales congeladas con `package-lock.json` y scripts de ejecucion fija (`npm run render:hyperframes`).
   - El agente solo escribe dentro de `projects/<id>/`.

5. **Unica Codificacion Lossy en Masterizado Final:**
   - Los motores exportan un archivo intermedio de alta calidad visual (H.264 CRF 12-16 o ProRes).
   - FFmpeg aplica un unico paso lossy a CRF 18 con espacio de color `bt709` y normalizacion de audio de dos pasos EBU R128 (-14 LUFS).

---

## 2. ENRUTADO DUAL DE MOTORES (HYPERFRAMES VS REMOTION)

| Parametro | Motor A: HyperFrames (HeyGen) | Motor B: Remotion |
| :--- | :--- | :--- |
| **Stack base** | HTML5 plano, CSS3 y GSAP timelines | React 19, TypeScript y Spring physics |
| **Consumo tokens** | Minimo (declarativo directo, DOM limpio) | Medio-Alto (componentes React y estado) |
| **Casos de uso** | Explicadores tecnicos, estilo boceto/Excalidraw, cineticas de texto, reels de 15 a 45s | Simuladores de apps (mockups moviles), escenas 3D (Three.js), graficas dinamicas |
| **Compilacion** | Chromium headless + GSAP `seek(t)` | Webpack/Vite + Puppeteer frame capture |

---

## 3. ARQUITECTURA DE CONTRATOS JSON ENTRE FASES

El pipeline se desacopla en 4 contratos JSON estrictos para garantizar reproducibilidad sin alucinaciones de contexto:

```
[0_brief.json] ➔ [1_script.json] ➔ [2_audio_words.json] ➔ [3_qa_report.json] ➔ [4_salida.mp4]
```

### Contrato 1: `0_brief.json` (Fase 0 · Especificacion Inicial)
```json
{
  "project_id": "reel-001",
  "platform": "tiktok",
  "aspect_ratio": "9:16",
  "resolution": {"width": 1080, "height": 1920},
  "fps": 30,
  "engine": "hyperframes",
  "target_duration_sec": 30,
  "brand": {
    "font_family": "Virgil",
    "primary_color": "#00F0FF",
    "background_color": "#0D1117"
  }
}
```

### Contrato 2: `1_script.json` (Fase 1 · Guion y Desglose de Escenas)
```json
{
  "project_id": "reel-001",
  "scenes": [
    {
      "scene_id": 1,
      "hook_type": "scroll_stopper",
      "spoken_text": "Claude Opus 5.5 hace las mejores animaciones que he visto de una IA.",
      "visual_directive": "draw_server_stressed",
      "sfx": "whoosh"
    },
    {
      "scene_id": 2,
      "spoken_text": "Y ya no necesitas abrir After Effects. Tres pasos y gratis.",
      "visual_directive": "icon_after_effects_strikethrough",
      "sfx": "pop"
    }
  ]
}
```

### Contrato 3: `2_audio_words.json` (Fase 2 · Marcas de Tiempo de Audio)
```json
{
  "audio_file": "voice.wav",
  "total_duration": 28.45,
  "scenes": [
    {"scene_id": 1, "start": 0.00, "end": 4.12, "word_indices": [0, 11]},
    {"scene_id": 2, "start": 4.13, "end": 8.50, "word_indices": [12, 22]}
  ],
  "words": [
    {"w": "Claude", "start": 0.12, "end": 0.48, "scene": 1},
    {"w": "Opus", "start": 0.50, "end": 0.85, "scene": 1},
    {"w": "5.5", "start": 0.88, "end": 1.20, "scene": 1}
  ]
}
```

### Contrato 4: `3_qa_report.json` (Fase 3 · Informe de Validacion Programatica)
```json
{
  "status": "PASSED",
  "checked_at": "2026-10-29T12:00:00Z",
  "ffprobe": {
    "resolution": "1080x1920",
    "fps": 30,
    "pix_fmt": "yuv420p",
    "duration_diff_sec": 0.02
  },
  "safe_zone_violations": []
}
```

---

## 4. MASCARA DE SAFE ZONES (ZONAS SEGURAS VERTICALES 1080x1920)

Para evitar que los elementos clave o subtitulos queden tapados por los botones de la interfaz nativa:

```json
{
  "platforms": {
    "universal_conservative": {
      "top_forbidden_px": 250,
      "bottom_forbidden_px": 440,
      "left_forbidden_px": 40,
      "right_forbidden_px": 120
    },
    "tiktok": {
      "top_forbidden_px": 220,
      "bottom_forbidden_px": 460,
      "left_forbidden_px": 35,
      "right_forbidden_px": 130
    },
    "instagram_reels": {
      "top_forbidden_px": 240,
      "bottom_forbidden_px": 400,
      "left_forbidden_px": 35,
      "right_forbidden_px": 110
    }
  }
}
```

---

## 5. RECETA CANONICA DE MASTERIZADO FFMPEG

### Paso 1: Medicion de Sonoridad en Dos Pasos (EBU R128 a -14 LUFS)
```bash
ffmpeg -i mix.wav -af loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json -f null NUL
```

### Paso 2: Compilacion Final Limpia (Single Lossy Encode)
Sustituyendo los valores medidos (`measured_*`) del Paso 1:

```bash
ffmpeg -y -i intermedio.mov -i mix.wav -map 0:v:0 -map 1:a:0 \
 -vf "fps=30,scale=1080:1920:flags=lanczos,format=yuv420p" \
 -c:v libx264 -preset slow -profile:v high -level 4.2 -crf 18 \
 -maxrate 12M -bufsize 24M -g 60 -bf 2 \
 -colorspace bt709 -color_primaries bt709 -color_trc bt709 \
 -af "loudnorm=I=-14:TP=-1.5:LRA=11:measured_I=-14.2:measured_TP=-1.6:measured_LRA=10.5:measured_thresh=-24.5:offset=0.2:linear=true,aresample=48000" \
 -c:a aac -b:a 192k -ar 48000 -ac 2 \
 -movflags +faststart -shortest salida_master.mp4
```

---

## 6. ESTRUCTURA DE REPOSITORIO Y AISLAMIENTO

```text
engines/video/
├── config/
│   └── safe_zones.json           # Coordenadas prohibidas por plataforma
├── templates/
│   ├── hyperframes/              # package.json cerrado + dependencias fijas
│   └── remotion/                 # Proyecto React base cerrado
├── tools/
│   ├── audio_aligner.py          # Extraccion de timestamps con stable-ts / faster-whisper
│   ├── dom_safe_zone_qa.py       # Validador Playwright de getBoundingClientRect()
│   └── master_encode.py          # Wrapper de FFmpeg canónico de 2 pasos
└── projects/                     # Entornos de trabajo aislados por proyecto (<id>)
```
