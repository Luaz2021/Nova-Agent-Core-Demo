# CARRIL PANELES / DASHBOARDS (kit corto)

Activo cuando el usuario pide un **panel de administración, dashboard, admin, backoffice, CRM interno o cuadro de mando**. Aquí manda la densidad controlada, el escaneo rápido y la consistencia diaria, no el diseño de web de marketing. Nivel **top fijo** (funcional, limpio y legible; nada de `premium`).

## 1. Qué leer antes de tocar código (obligatorio)
- **Guía mandante:** `<NOVA_HOME>/antigravity/herramientas/diseno/GUIA_PANELES.md` (patrones, 15 reglas comprobables y checklist visual de 20 puntos). Se pueden consultar otras guías de diseño como apoyo, pero en paneles manda esta.
- **Si el panel va en Flet:** `<NOVA_HOME>/antigravity/herramientas/diseno/RECETAS_FLET_PANELES.md`. **Antes de escribir una sola línea**, comprueba la versión de Flet del proyecto (`requirements.txt` o `pip show flet`) y usa la receta de esa versión (0.28.x frente a 1.x).
- **Para el gusto:** `<NOVA_HOME>/antigravity/almacen/diseno/gusto_usuario.md` (vacío hasta que el usuario lo rellena).
- **Si es panel HTML:** base de partida `<NOVA_HOME>/antigravity/herramientas/diseno/datos/paneles/panel_base.html` (identidad adaptada a la marca o al oficio, respetando `marca/identidad.json` si existe).
- **QA y seguridad:** sección 0 de `<NOVA_HOME>/antigravity/herramientas/diseno/GUIA_UX_UI_QA.md` (roles, estados y capturas) y, si gestiona datos o usuarios reales, `<NOVA_HOME>/antigravity/herramientas/construccion/ESTANDAR_CONSTRUCCION.md` (arquitectura antes de programar).

## 2. Qué NO usar de la guía web (`carril_web.md`)
- **Nada de portadas / hero de marketing** ni bloques de relleno para "lucir marca".
- **Nada de efectos visuales, scroll-telling, parallax, 3D decorativo ni momento de firma.**
- **No lanzar el estudio de diseño de webs (`web.py diseno` con 3 conceptos y láminas):** eso es para webs de marketing.
- **No usar Google Flow para fotos de marca**, salvo que el propio panel lo pida expresamente (por ejemplo, fichas de catálogo o avatares necesarios).
- **Nada de pinta del 2000:** sin degradados en fondos de datos ni en tarjetas KPI, sin sombras duras, sin tartas de muchas porciones, sin gauges y sin gráficas 3D.

## 3. Cómo revisar antes de decir "hecho"
1. **Arranca el panel de verdad** (sin errores en consola ni en el log del servidor). En Flet, levántalo en modo web (`flet run --web` o `ft.app(main, port=...)`) para poder capturarlo.
2. **Capturas reales de escritorio y móvil** con:
   `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/diseno/revisar_interfaz.py" --url http://127.0.0.1:8550 --rutas / ... --anchos 390 768 1440 --salida "<proyecto>/capturas_qa"`
   (por rol si hay login, y probando estados vacío, carga, error y datos largos).
3. **Si es panel HTML:** pasa también `antigravity/herramientas/revision_visual/revisar.py "<carpeta>" --sin-vista` y el juez `detector_ia.py <carpeta|index.html> --perfil panel` con 0 fallas.
4. **Mira las capturas de verdad** (nunca InternVL ni modelos locales en proyectos reales) y comprueba punto por punto la **checklist visual de 20 puntos** de `GUIA_PANELES.md`.

## 4. Definición de hecho
- Cumple las **15 reglas comprobables** y pasa la **checklist visual de 20 puntos** de `GUIA_PANELES.md`.
- Capturas reales a escritorio (1440 px) y móvil (390 px) revisadas sin desbordes, sin texto cortado y con estados vacío, carga y error verificados.
- Si es código con datos/usuarios, `revisor_construccion.py` sin bloqueos y tests en verde.
- En la respuesta final: ruta del proyecto, rutas de las capturas / informe QA y qué queda abierto si hay algo pendiente.
