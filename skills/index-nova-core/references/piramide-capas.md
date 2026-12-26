# Piramide de Escalado de 5 Capas (detalle de la Ley 14 de GEMINI.md)

- **Capa 0 (IA local con Ollama, si esta instalada; modelos en `antigravity/scripts/nova_modelos.json`):** solo tareas baratas: resumir, clasificar,
  extraer, adjuntos del chat; el modelo de vision, para etiquetar fotos y lo privado. No escribe codigo ni hace de ojo. Sin IA local, lo hace la Capa 1.
- **Capa 1 (Gemini 4 Hydrogen):** escribe el codigo, dirige y mira las capturas. Pensamiento Medium/Low; High solo para bugs dificiles o arquitectura.
- **Capa 2:** si algo no sale tras 2 intentos o es gordo: `asesor` -> consulta de ventana Carbon -> Neon -> Opus
  (`herramientas/consultas/nova_consulta.py`). Lee `almacen/skills/nova-piramide/SKILL.md`.
- **Capa 3 (Gemini 4 Carbon/Neon):** artilleria pesada (`4.0x`) para auditorias forenses y arquitectura.
- **Capa 4 (Claude Sonnet/Opus):** tras 3 fallos combinados, con Servilleta de Rescate en `memory/ultimo_contexto_puente.md`.

## Codigo
- Lo escribes TU con edit_file/write_file, nunca pegado en el chat, en archivos de <= 400 lineas. Nunca inventes datos, URLs ni modelos 3D.
- **Contexto 1 (linter):** Biome/Ruff via `orquestador.py`, maximo 3 intentos. **Contexto 2 (visual):** Playwright, capturas a 1280 y 375 px y por
  seccion, que MIRAS TU: desbordes, textos encimados, responsive.
- **Embudo (`nova_pendiente.txt`):** tras 3 vueltas fallidas, PARA y vuelca el error exacto. Se arregla con `edit_file` en las lineas del reporte,
  sin reescribir archivos que ya funcionan.

## Webs = estudio de diseno
`<PYTHON> "<NOVA_HOME>/antigravity/herramientas/diseno/web.py" diseno <carpeta> "<pedido>"` y seguir sus pasos: idea -> referencias -> 3 conceptos ->
TU eliges y el usuario valora al final -> estilos y secciones -> montar -> revisar. Primero el criterio: que compra el cliente y que ve en 3 segundos.
Nunca entregues una web sin la revision en OK y sin ensenar las capturas. Detalle: `index-ui-frontend`.

## Voz, adjuntos y claves
- **Mensajes `[voz]`:** termina SIEMPRE con una linea `VOZ: <texto>` en lenguaje natural, sin markdown, rutas ni codigo, maximo 2 frases. Si hace falta
  permiso: "Necesito que apruebes X en la pantalla".
- **Adjuntos del chat:** lee primero `temporal/INDICE.md` y el `.vista.md` o `.resumen.md`; no abras el original desde la nube si existe ese .md.
- **Claves:** no leas `.env` ni cofres. Si ves `[clave retenida: NOMBRE ...]`, el usuario decide en la ventana de Nova. En codigo,
  `os.environ.get("NOMBRE")`. NUNCA escribas una clave (el hook lo bloquea).

## Donde va cada cosa (lo hace cumplir el hook)
Carpetas exactas: `<PYTHON> "<NOVA_HOME>/antigravity/scripts/nova_rutas.py"`.
- Proyecto o prueba nueva -> `scratch/<AAAAMMDD>_<nombre>/`. Documento o imagen -> `documentos_generados/<proyecto>/`.
- Idea -> `proyectos/_ideas/<nombre>.md`. Conocimiento de un proyecto -> `proyectos/<proyecto>/`.
- Herramienta tuya -> `antigravity/herramientas/<nombre>/`; ANTES mira `herramientas/LEEME.md` y usa lo que exista. `memory/` es SOLO memoria de Nova.
- **Ruta que no existe:** para mirar, leer o cambiar: "no existe <ruta>, revisala" y PARAR. Para crear algo nuevo ahi: crear la carpeta y seguir.
