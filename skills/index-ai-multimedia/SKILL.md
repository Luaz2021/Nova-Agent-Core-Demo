---
name: index-ai-multimedia
description: "Indice Macro IA, Video & Automatizacion: Qwen/Unsloth, enrutamiento multi-agente, Remotion, Hyperframes, FFmpeg, transcripcion de clases y scrapers 0-token."
---

# Index 04 · AI Engineering, Video Programatico & Scrapers (1-Hop Router)

## 1. Reglas Operativas & Gatillo de Salto Obligatorio
- **Salto Obligatorio al Almacen:** En tareas de video en codigo, scrapers o automatizacion agentica, abrir primero la skill correspondiente del apartado 2 (`canvas-video-engine`, `zero-token-scraper-forge`, etc.) antes de armar el contrato para `qwen3.5:9b`.
- **Cuadernos Colab (`.ipynb`) y Datasets (`.jsonl`):** Prohibido leer o escribir archivos `.ipynb` completos con herramientas directas del chat (inyectan >15.000 tokens JSON al contexto). Inspeccionar o construir notebooks siempre mediante un micro-script generador en Python (`nbformat` o `json.dump`).
- **Fine-Tuning Unsloth (Coder y Vision VL):** En Google Colab instalar siempre `unsloth` junto con `unsloth_zoo` (`pip install --upgrade --no-cache-dir --no-deps unsloth unsloth_zoo`). Para modelos de vision (`Qwen2.5-VL` / `InternVL`) usar `FastVisionModel` y `UnslothVisionDataCollator`.
- **Principio API/CLI First (Cero Navegador Inutil):** Prohibido levantar Playwright para extraer datos si existe API REST, JSON oculto, `yt-dlp`, `curl`, `gh` o `ffmpeg`. Construir extractores reutilizables en `scripts/scrapers/` a 0 tokens.
- **FFmpeg & Video Programatico (Arquitectura 5 Capas):** Para cortes sin perdida usar `-c copy`; para compresion web usar `-c:v libx264 -crf 23 -preset fast -pix_fmt yuv420p -c:a aac -b:a 128k`. En generacion de video en codigo (`skills/canvas-video-engine/SKILL.md` y plantillas en `herramientas/video/`): usar **Motor 1 (HTML5 Canvas 2.5D + WebCodecs `Mp4Mux` + WSOLA + `edge-tts` Base64)** para explicadores largos/IT-OT (16:9, 4:5, 9:16), **Motor 2 (Python NumPy Shaders + Audio Synth BPM + pipe `rawvideo` FFmpeg)** para intros cyberpunk/logos/particulas, **Motor 3 (`hyperframes-director`)** para Reels 3D/B-Roll, y validar siempre antes de entregar generando una **Hoja de Contacto 3x2 a 720p (`auditar_hoja_vl.py`)** auditada por `blaifa/InternVL3_5:8b` local a 0 tokens.

## Trampas de Nova (errores reales ya cometidos)
- Flujo con `qwen3.5:9b` (2026): Nova planifica y genera el contrato/diff estructurado, `qwen3.5:9b` pica los bloques, Playwright/script saca las capturas, `blaifa/InternVL3_5:8b` las compara y Nova corrige **solo las lineas necesarias (`edit_file <= 35%`)**, jamas reemplazando todo el archivo.
- Prohibido dejar que Qwen "complete" listas: nombres, productos e imagenes vienen en el JSON de entrada.
- Clones: pipeline local primero (`analizar.py` -> `interacciones.py` -> `crear.py` -> `verificar.py`); Nova solo audita al final.
- Nunca inventar URLs o IDs de contenido (video de YouTube inexistente): sacarlos del DOM o de la API.
- Exito en medios solo con telemetria real (`duration > 0` y titulo correcto).
- Salida de OpenRouter: pintar solo lo esencial y sin mensajes de estado intermedios ("Consultando a la cantera...").
- Modelos Qwen 2026 en un equipo nuevo: `<PYTHON> "<NOVA_HOME>/antigravity/scripts/nova_instalar_ia_local.py"` (Windows, macOS y Linux; mira la GPU/RAM antes).

## Definicion de hecho
- Video: hoja de contacto 3x2 a 720p auditada (`auditar_hoja_vl.py`) antes de entregar.
- Scraper o extractor: ejecutado una vez mostrando la salida real (filas, archivos o bytes obtenidos).

## 2. Mapa de Salto al Almacen (`<NOVA_HOME>/antigravity/almacen/` + la ruta `skills/...` de cada entrada; copia local, nunca leer de la carpeta de Drive)
Abrir con `read_file` al ejecutar pipelines de video, scrapers o ingenieria agentica:
- **Video en Codigo & Multimedia:** `skills/canvas-video-engine/SKILL.md` (Doble Motor Zero-NPM: Canvas 2.5D WebCodecs + Python NumPy Shaders/Synth + QA Local VL) | `skills/remotion-video-agent/SKILL.md` | `skills/hyperframes-director/SKILL.md` | `skills/ffmpeg-toolkit/SKILL.md` | `skills/gemini-video-intelligence/SKILL.md` | `skills/gemini-lecture-transcriber/SKILL.md` | `skills/generative-media-director/SKILL.md` | `skills/video-script-storyteller/SKILL.md` | `skills/video-to-superprompt/SKILL.md`
- **Google Flow (fotos y videos generados):** abrir ANTES `herramientas/diseno/GUIA_FLOW.md` (con la extension de Brave y la cuenta del usuario; una peticion cada vez).
- **Quitar el fondo / recortar una foto de producto:** `herramientas/diseno/GUIA_RECORTE_PRODUCTO.md` (`recortar_producto.py`; mirar la hoja de bordes antes de usarlo).
- **Edicion de video (cortes, subtitulos, reels, Kdenlive):** `herramientas/video/edicion/LEEME.md`
- **Trabajador OpenRouter (opcional, clave del usuario):** encargos acotados y baratos a un modelo externo. PRIVACIDAD: en proyectos de cliente/trabajo NO se usa el tier gratis; ver `herramientas/openrouter/LEEME.md`.
- **Google Flow (fotos y videos generados):** abrir ANTES `herramientas/diseno/GUIA_FLOW.md` (con la extension de Brave y la cuenta del usuario; una peticion cada vez).
- **Quitar el fondo / recortar una foto de producto:** `herramientas/diseno/GUIA_RECORTE_PRODUCTO.md` (`recortar_producto.py`; mirar la hoja de bordes antes de usarlo).
- **Edicion de video (cortes, subtitulos, reels, Kdenlive):** `herramientas/video/edicion/LEEME.md`
- **Trabajador OpenRouter (opcional, clave del usuario):** encargos acotados y baratos a un modelo externo. PRIVACIDAD: en proyectos de cliente/trabajo NO se usa el tier gratis; ver `herramientas/openrouter/LEEME.md`.
- **Scrapers, Excel & Automatizacion:** `skills/zero-token-scraper-forge/SKILL.md` | `skills/social-research-radar/SKILL.md` | `skills/gemini-xlsx-mastery/SKILL.md` | `skills/gemini-brave-sentinel/SKILL.md`
- **Ingenieria Agentica & Optimizacion:** `skills/agentic-engineering/SKILL.md` | `skills/autonomous-loops/SKILL.md` | `skills/benchmark-optimization-loop/SKILL.md` | `skills/agent-introspection-debugging/SKILL.md` | `skills/gemini-superpowers-engine/SKILL.md` | `skills/council/SKILL.md`
- **Presentaciones (alta 08/11):** `skills/frontend-slides/SKILL.md` (deck web en un solo HTML 16:9) | `skills/guizang-ppt/SKILL.md` (estilo suizo y editorial) | `skills/ppt-master/SKILL.md` (PPTX nativo con plantillas) | `skills/mcp-server-ppt/SKILL.md` (controlar PowerPoint en Windows)
- **Voz y video en herramientas (08/11):** `herramientas/voz/nova_voz.py` (manos libres) | `herramientas/video/` (narracion, intro, destilador de reels, router de escenas)
- **Clonador de voz (15/11, Qwen3-TTS local en GPU):** `<NOVA_HOME>/antigravity/herramientas/voz_clon/clonador.py` -> `decir --voz nova --texto "..."` (Ayla, voz oficial de Nova; `--estilo agresiva`) · `decir --voz videos --texto "..." --mp3` (Marina locutora para los videos; `--estilo crudo`). Solo voces con permiso (`registrar ... --permiso`). Entorno pesado fuera de Drive en ~/nova_voz_clon (otro equipo: `instalar.ps1`). 16/11 motor faster-qwen3-tts (mismo Qwen, CUDA graphs): mas rapido que el tiempo real; `hablar --voz nova --texto "..."` lo dice por altavoces en streaming (primer sonido ~1,3 s). Nova Voz habla con Ayla (frases fijas al instante; respuestas via POST /hablar de `clonador.py servidor`, 127.0.0.1:5010, suelta la GPU tras 15 min) y `video/generar_voz.py` narra con Marina (`lote --voz videos`). Si no estan montados, vuelven a Edge.
