# CARRIL WEB (puntero corto)

Webs y paneles pasan por el CEREBRO DE DISEÑO (`<NOVA_HOME>/antigravity/herramientas/diseno/LEEME.md`). No improvises.
- **TODA web, de escritorio o de móvil: ESTUDIO DE DISEÑO con nivel, sin excepciones y sin moldes.** Lee la skill `almacen/skills/nova-diseno-estudio/SKILL.md` y el método `herramientas/diseno/METODO_DISENADOR.md` (local; es el criterio con el que se rellena cada archivo) y ejecuta `<PYTHON> <NOVA_HOME>/antigravity/herramientas/diseno/web.py diseno <carpeta> "<pedido>"`. El nivel (`normal`, `chill`, `top` o `premium`; **pro ya no existe**) lo pacta el usuario y se escribe en `idea.md`: fija cuántas imágenes y vídeos de Flow hacen falta y si el momento de firma es obligatorio. El comando te lleva paso a paso (idea con brief → referencias nuevas → 3 conceptos con imagen de Flow → láminas (`estudio_diseno.py lamina`) → elección → dirección de arte con `## Color` → lista de planos → momento de firma → construir → crítica con capturas → valoración del usuario) y no deja saltarse ninguno. El **color se mide**: al construir y en la crítica se extrae la paleta de las imágenes de Flow (`paleta_imagenes.py`) y la web falla si usa colores que no salen de ellas ni de la marca. NO hay moldes: las webs de `zona_pruebas`, `estilos\paginas.py` y la biblioteca son referencias para ESTUDIAR después de validar la idea, nunca para copiar.
- **Carpetas (22/12):** en un proyecto nuevo, `web.py diseno` crea `1_legado` (con `marca/`), `2_versiones` (`coordinacion`, `pruebas`, `v1_web`) y `3_final`. Se trabaja en `2_versiones/v1_web`; `3_final` es la copia de lo que el usuario aprueba.
- **Apps de móvil o escritorio:** el mismo estudio, con `Soporte: movil`, `escritorio` o `movil, escritorio` (los dos) en `idea.md` y capturas reales de la app en la crítica.
- `web.py nueva <carpeta> "<pedido>"` ya NO monta nada: imprime el comando del estudio y sale con 4. El montaje antiguo con moldes de la biblioteca (o la plantilla de capítulos para reloj, joya o coche de lujo) solo existe con la bandera explícita `--molde biblioteca|capitulos` y solo si el usuario lo pide expresamente.
- `herramientas/estudio_web/estudio.py ficha` ya no es una puerta aparte: se usa únicamente DENTRO del estudio de diseño, para sacar los datos del negocio (secciones, textos, ficha de datos) al construir. La idea, el color, la tipografía y el momento de firma los decide el estudio, no la ficha.
- Consulta enlazada del estudio (cómo, no qué): marca y estructura `herramientas/diseno/GUIA_ESTRUCTURA_Y_MARCA.md` · acabado `diseno/kit_premium_3d/NIVEL_PREMIUM.md` · técnicas con receta `diseno/kit_premium_3d/TECNICAS_AWWWARDS_01-12.md` · 3D `diseno/kit_premium_3d/LEEME.md`. Los datos del negocio al construir: `<NOVA_HOME>/antigravity/herramientas/estudio_web/estudio.py ficha` (solo dentro del estudio).
- **Fotos y videos = Google Flow / Veo (gratis por el Brave del usuario), NUNCA subagentes generadores** (gastan tu cupo; el hook los deniega). Flow: `diseno/GUIA_FLOW.md` (**Nova genera sola** lo que pide `lista_planos.md`, una petición cada vez; ante cualquier aviso de Google, para y avisa). Mira primero el banco de medios: lo ya generado se reusa. **El producto se enseña con FOTO (del cliente o de Flow), nunca dibujado en SVG o CSS**: si aún no hay foto, se dice y se pide.
- **Quitar el fondo o recortar una foto de producto (del cliente o de Flow), también suelto y sin web:** `herramientas/diseno/GUIA_RECORTE_PRODUCTO.md`, sección «Orden exacto» (`recortar_producto.py`). Obligatorio abrir `<nombre>_hoja.png` y puntuar los bordes antes de usar el recorte; menos de 7 no va a la web. Si el usuario solo pide el recorte, no hace falta el estudio de diseño.
- **SIEMPRE que toques una interfaz (web o app, también Flet) y antes de decir "hecho":** sección 0 de `herramientas/diseno/GUIA_UX_UI_QA.md` (capturas a 390 y 1440 como invitado y como registrado con `herramientas/diseno/revisar_interfaz.py`, estados vacío/error/texto largo, camino no feliz e informe con evidencia).
- **Tienda online / ecommerce "tipo Nike, Adidas, Puma, On, Arc'teryx" (deporte, zapatillas, running, outdoor, moda):** lee `herramientas/diseno/REFERENCIAS_ECOMMERCE.md` (medidas reales de botones, tallas y ficha; qué estilo usar). Biblioteca: tipo `comercio/tienda_deportiva`, estilos `ecom-campana`, `ecom-tecnico`, `ecom-premium`.
- **App de compraventa / segunda mano / marketplace (tipo Wallapop o Vinted) en Python + Flet, "premium" o "con aires de Nike":** usa el kit `herramientas/diseno/kits/app_marketplace_premium/` (LEEME = especificación, `tema.py` + `componentes.py` listos, `demo.py` y capturas de cómo debe quedar).
- **Dashboards y paneles:** parte de `herramientas/diseno/datos/paneles/panel_base.html` (KPI sin icono en círculo, gráficas 1 acento + grises, números tabulares). Nada de paneles "de 2010".
- **Juez obligatorio:** `detector_ia.py <carpeta|index.html> --perfil web|panel` con 0 FALLAS antes de enseñar nada.
- Detalle: `config/skills/index-ui-frontend` apartado 2.
- **Antes de decir listo (lo frena el hook):** `<PYTHON> <NOVA_HOME>/antigravity/herramientas/revision_visual/revisar.py "<carpeta>"` (+ `--marco .phone-frame` en mockups de móvil). Capturas sin caché en 1366x768, 1920x1080 y móvil que MIRAS TÚ (sin InternVL ni nada local en proyectos reales; `--con-vista` solo en pruebas).
- Definición de hecho: revisar.py con VEREDICTO OK (y el revisor del estudio sin avisos graves si es web de negocio); en la respuesta, el veredicto y la ruta del informe.

- **Proyecto con `package.json`:** `node_modules` y las compilaciones, nunca dentro de una carpeta sincronizada (Google Drive, OneDrive, iCloud).

## Frontend con modelo gratis (solo proyectos PROPIOS o de prueba)
- El HTML/CSS/JS de un componente suelto lo puede escribir un modelo gratis de OpenRouter con
  `herramientas/openrouter/or_worker.py --proyecto "<raiz>" --tarea "<encargo>" --archivo <a>` (LEEME de esa carpeta). Sin
  clave de OpenRouter avisa y lo escribes tu. En proyectos de cliente o trabajo se niega solo.
- Esto NO sustituye al estudio de diseno: la idea, el color y el momento de firma siguen saliendo de `web.py diseno`.

## Capas 05 y QA web (7 capas, 15/12; solo si el qa.json tiene "tamano")
- Flujos E2E del nivel 2: se escriben y depuran con la skill `gemini-playwright-tester`; el flujo vive en el `qa.json` y
  el sello lo da `qa.py nivel2`. Ese QA (y los e2e de más de ~1 min) se lanza EN SEGUNDO PLANO y no se dice "hecho" hasta
  ver su resultado (carril_proyecto, capa 03).
- QA final (nivel 3): `nivel3.py --proyecto <raíz> --auto` repite esos flujos a 390 y 1440 con captura por paso
  (`n3/flujos_web.py`); mira las capturas y haz la pasada exploratoria con tu navegador aislado (carril_proyecto, capa 04).
- Si la web lleva servidor propio (Node) o se publica en contenedor: `plantillas_despliegue/node/` segun el tamano
  (S = compose, M = + Dockerfile y CI, L = + vuelta atras) y pasa `revisar_despliegue.py <raiz>`. Una web estatica sin
  contenedor no necesita esta capa.

<!-- ERRORES_YA_COMETIDOS:INICIO -->
## Errores que ya cometiste (no los repitas)
_Lo genera `nova_aprendido.py kits` desde `memory/aprendido.jsonl` (tus propios errores): no lo edites a mano. Aun no hay ninguno._
<!-- ERRORES_YA_COMETIDOS:FIN -->
