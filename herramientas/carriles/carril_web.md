# CARRIL WEB (puntero corto)

Webs y paneles pasan por el CEREBRO DE DISEÑO (`<NOVA_HOME>\antigravity\herramientas\diseno\LEEME.md`). No improvises.
- **"Quiero una web" (cualquier usuario, sepa o no de diseño):** `& $env:NOVA_PYTHON <NOVA_HOME>\antigravity\herramientas\diseno\web.py nueva <carpeta> "<pedido>"`. Si sale con código 3, hazle al usuario las preguntas que imprime (con sus opciones numeradas) y pasa las respuestas con `entrevista.py responder ...`; si dice "tú decides", repite con `--auto`. Sale la web 100 % hecha (fotos de muestra del banco o generadas con IA, textos de ejemplo) + `CAMBIAR_ANTES_DE_PUBLICAR.md`.
- **Web a medida de nivel alto:** ESTUDIO WEB: `estudio.py ficha <carpeta> "<pedido>"` (pide antes brief + `adn.py`; `validar` lo exige) y sigue sus pasos. Fotos: `generar.py kit <carpeta>`.
- **ANTES de cualquier web a medida o premium: `herramientas\diseno\GUIA_ESTRUCTURA_Y_MARCA.md`** (29/11). Primero la marca (`<proyecto>\marca\`: estrategia, voz, identidad, logo) y luego el esqueleto sacado de las preguntas del visitante y de la FORMA del relato del negocio. Las webs de ejemplo (ASCUA, Kōra, Belle Saison) enseñan técnica, NUNCA el orden de secciones.
- **Web premium / con 3D / "muy vistosa":** sigue `diseno\kit_premium_3d\LEEME.md` (3D a pantalla completa sin caja, camara con scroll, modelo de Blender, ritmo). El detector la revisa en modo premium y bloquea 3D en caja, antetitulos de mas y maqueta repetida.
- **Fotos y videos = Google Flow / Veo (gratis por el Brave del usuario), NUNCA subagentes generadores** (gastan tu cupo; el hook los deniega). Kit completo: `generar.py kit <carpeta>` (Flow → agy → API solo). Suelto: `flow.py foto|video "<prompt>" --carpeta <carpeta> --nombre <nombre>`; antes `flow.py estado`. Mira primero el banco de medios: lo ya generado se reusa.
- **Dashboards y paneles:** parte de `herramientas\diseno\datos\paneles\panel_base.html` (KPI sin icono en círculo, gráficas 1 acento + grises, números tabulares). Nada de paneles "de 2010".
- **Juez obligatorio:** `detector_ia.py <carpeta|index.html> --perfil web|panel` con 0 FALLAS antes de enseñar nada.
- Detalle: `config\skills\index-ui-frontend` apartado 2.
- **Antes de decir listo (lo frena el hook):** `& $env:NOVA_PYTHON <NOVA_HOME>\antigravity\herramientas\revision_visual\revisar.py "<carpeta>"` (+ `--marco .phone-frame` en mockups de móvil). Capturas sin caché en 1366x768, 1920x1080 y móvil + InternVL.
- Definición de hecho: revisar.py con VEREDICTO OK (y el revisor del estudio sin avisos graves si es web de negocio); en la respuesta, el veredicto y la ruta del informe.

<!-- ERRORES_YA_COMETIDOS:INICIO -->
## Errores que ya cometiste (no los repitas)
_Lo genera `nova_aprendido.py kits` desde `memory/aprendido.jsonl` (tus propios errores): no lo edites a mano. Aun no hay ninguno._
<!-- ERRORES_YA_COMETIDOS:FIN -->
