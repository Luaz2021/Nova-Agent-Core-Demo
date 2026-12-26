# Guía UX/UI + QA: pensar como un profesional y no entregar errores tontos (03/12/2026, Claude)

Para **cualquier interfaz**: web, app Flet, app móvil, panel. Sale de investigar NN/g, Laws of UX, Baymard, Material 3,
IBM Carbon, Every Layout, WCAG 2.2, web.dev, Fowler, Ministry of Testing, Rapid Software Testing (Bach/Bolton),
Playwright y las guías de Anthropic para agentes (fuentes al final).

Nació en una app real. En un mismo día se escaparon estos errores:
- La barra de navegación del móvil salía en escritorio.
- Un invitado veía "Guardados" y "Mensajes" sin tener cuenta.
- La fila de categorías no se podía desplazar con el ratón.
- Pantallas reescritas enteras sin commit.

Ninguno era difícil: todos se habrían visto **mirando la pantalla como invitado y en escritorio**. Esta guía existe
para que eso se mire siempre.

**Lo más importante de la guía es la sección 0.** Las demás explican el porqué y sirven de consulta.

-------------------------------------------------------------------------------------------------------------------
## 0. Antes de decir "hecho" (obligatorio en todo encargo con interfaz)

Un agente para cuando *parece* hecho. "Hecho" es **evidencia**: capturas y salida de comandos, no "debería funcionar".

**A. Antes de tocar código (2 minutos)**
1. Escribe en 3-5 líneas qué es "hecho" para ESTE encargo: qué pantallas, qué roles, qué tamaños, qué debe pasar.
2. Lista los **roles** que ven esa pantalla: invitado, registrado, dueño del anuncio, admin… Para cada uno, decide qué
   ve y qué no. Un invitado **nunca** ve pantallas o enlaces de cuenta (favoritos, mensajes, compras, perfil); ve
   "Entrar" y como mucho la acción que le hace registrarse ("Subir", "Comprar").
3. Si hay git: `git status`. ¿Hay cambios sin commit? Pregunta al usuario antes de empezar (una vez).

**B. Mientras cambias**
4. Edita **solo los trozos** que cambian. Si vas a rehacer más de la mitad de un archivo, avisa antes y di por qué.
5. Antes de usar una función o un parámetro de una librería, compruébalo en el código instalado o en la doc **de esa
   versión**. No inventes APIs (en Flet cambian entre versiones).

**C. Al terminar: recorrido de verificación (no te lo saltes)**
6. **Arranca la app de verdad**: sin errores en consola ni en el log del servidor.
7. **Capturas en la matriz mínima**: **390 px (móvil)** y **1440 px (escritorio)** como **invitado** y como
   **registrado**. Son 4 capturas por pantalla tocada; añade **768** y **1024** si hay rejilla o navegación adaptativa.
   Herramientas:
   - **Webs HTML**: `revision_visual/revisar.py` (la que ya exige el hook: 1366, 1920 y 390 + revisión con visión).
   - **Apps con rutas y roles (Flet, paneles con login)**: `revisar_interfaz.py` (sección 9).

   Una web con login usa las dos.
8. **Mira cada captura con la lista E** de abajo, en ese orden. Escribe qué has mirado; no basta con "está bien".
9. **Pasa por los estados** de lo que tocaste: vacío, cargando, error, 1 elemento, muchos elementos y texto muy largo.
10. **Prueba con el ratón en escritorio** todo lo que en móvil se hace con el dedo: filas que se deslizan, carruseles,
    gestos. Si en escritorio no se puede mover con la rueda o un clic, **faltan flechas o hay que envolver en varias
    filas**.
11. **Camino no feliz** de cada formulario o acción: vacío, solo espacios, muy largo, emoji/acentos/ñ, 0, negativo,
    decimales con coma, doble clic en enviar, volver atrás, recargar a mitad, sesión caducada, sin red.
12. **Lo que había antes sigue funcionando**: repite el flujo principal de la app (entrar → ver → acción principal).

**D. Informe final (siempre con este formato)**
- Archivos tocados, con las líneas cambiadas en cada uno. Si moviste lógica a otro archivo, di cuál y adónde.
- Rutas de las capturas (pantalla × tamaño × rol).
- Comandos ejecutados y su salida (resumida).
- Qué **no** pudiste comprobar y por qué. Nunca escondas un hueco.

**E. Orden para mirar una captura (como un revisor experto)**
1. **Entrecierra los ojos** (squint test): ¿qué se ve primero? ¿Es la acción principal? Si todo pesa igual, falla la
   jerarquía.
2. **¿Es la versión correcta para este tamaño?** Nada de móvil en escritorio (barra inferior, botones a todo el
   ancho, una columna estirada a 1440) ni de escritorio en móvil (cabecera con 6 enlaces, scroll lateral de la página).
3. **¿Es la versión correcta para este rol?** El invitado no ve cosas de cuenta; el registrado no ve "Entrar".
4. Rejilla y alineaciones: ¿hay más de 2 ejes verticales distintos? ¿Son iguales los márgenes en todas las pantallas?
5. Espaciados en la escala (4/8). Dentro de un grupo hay menos espacio que entre grupos.
6. Tipografía y colores **solo** de los tokens. Iconos de una sola familia, tamaño y peso.
7. Recortes, desbordes, texto cortado, imágenes deformadas o vacías, elementos fijos que tapan contenido.
8. Contraste: texto 4.5:1 y texto grande e iconos 3:1. Objetivos táctiles de 44-48 px en móvil.

-------------------------------------------------------------------------------------------------------------------
## 1. Cómo piensa un diseñador UX antes de dibujar

Preguntas antes de cada pantalla:
- ¿Quién la usa y en qué situación? ¿Con prisa, con el pulgar, en el sofá, en el trabajo?
- ¿Qué tarea quiere completar? ¿Cuál es **la** acción principal? Solo puede haber una destacada.
- ¿Qué información necesita para decidir? Por ejemplo: precio, estado, fotos, quién vende.
- ¿Qué pasa si no hay datos, si falla o si tarda?
- ¿De dónde viene y adónde va después (el flujo)? Dibuja el flujo antes que la pantalla.
- ¿Qué cambia según el rol y según el tamaño?

Proceso: investigar → definir (alcance, flujo, prioridades) → boceto → prototipo → probar → construir. En un agente
esto se traduce en: entender el encargo → escribir "hecho" → construir → verificar (sección 0).

### Las 10 heurísticas de Nielsen, con su fallo típico
| # | Heurística | Fallo típico |
|---|---|---|
| 1 | Visibilidad del estado | al pulsar no pasa nada visible, así que el usuario repite (doble pedido) |
| 2 | Hablar como el usuario | "Entidad no válida", "Error 500" |
| 3 | Control y libertad | no hay atrás, cancelar ni deshacer |
| 4 | Consistencia | el mismo icono hace cosas distintas, o el mismo botón cambia de sitio |
| 5 | Prevenir errores | borrar sin confirmar; campos sin formato guiado |
| 6 | Reconocer mejor que recordar | obligar a recordar un dato de la pantalla anterior |
| 7 | Flexibilidad | sin atajos para expertos, o atajos que estorban al nuevo |
| 8 | Minimalismo | diez cosas compitiendo con la acción principal |
| 9 | Recuperarse de errores | código de error sin explicación ni salida |
| 10 | Ayuda | manual largo en vez de una interfaz que se explique sola |

### Leyes de UX en una línea
- **Fitts**: lo frecuente, grande y cerca (del pulgar o del cursor).
- **Hick**: más opciones, decisión más lenta. Agrupa y destaca una.
- **Jakob**: la gente espera que funcione como las apps que ya usa. No reinventes el login, la cesta ni la búsqueda.
- **Miller**: agrupa en bloques. No es un límite duro de 7.
- **Proximidad / región común**: agrupa con espacio y contenedores, no con colores.
- **Tesler**: la complejidad no desaparece. Si la interfaz es simple, la lógica la absorbe el sistema.
- **Doherty**: responde en menos de 400 ms o enseña que estás trabajando.
- **Von Restorff**: solo destaca lo que importa (el acento, para una cosa).
- **Pico-final**: cuida el final del flujo (confirmación de compra, anuncio publicado).

### Estados que un profesional diseña SIEMPRE (y un novato olvida)
- **Vacío**, que tiene 3 casos distintos:
  - Primera vez: explica y da una acción ("Guarda tu primer favorito").
  - Sin resultados: dilo y ofrece quitar un filtro.
  - Terminado sin datos: mensaje claro.

  Nunca un hueco en blanco.
- **Cargando**: un indicador o esqueleto. **Nunca "No hay resultados" mientras carga.**
- **Error**: en lenguaje normal, qué ha pasado y un botón "Reintentar". Un error de una acción no borra lo que ya se ve:
  sale como aviso.
- **Sin conexión**: modo limitado y cuándo se sincronizó por última vez.
- **Invitado y registrado**: decide qué ve cada uno. Un invitado no ve pantallas de cuenta vacías.
- **Permisos** (cámara, ubicación): explica antes de pedirlos y ten alternativa si dice que no.
- **Datos extremos**: 0, 1 y 100+ elementos; textos muy largos (elipsis + "ver más"); números grandes (1.250.000 €).

-------------------------------------------------------------------------------------------------------------------
## 2. Cómo maquetan los diseñadores UI

**Espaciado.** Escala de 8 con ajustes de 4: 4, 8, 12, 16, 24, 32, 48, 64. Ningún valor fuera de la escala.
Proximidad: etiqueta–campo a 8 px y entre grupos a 24 px. Si algo no se entiende, sube el espacio entre grupos antes
de añadir líneas o cajas.

**Rejilla y anchos.**

| Pantalla | Columnas | Margen |
|---|---|---|
| Móvil | 4 | 16 px |
| Tablet | 8 | 24-32 px |
| Escritorio | 12 | gutter 24 px |

- Ancho máximo del contenido: 1200-1280 px en listados; 720-960 px en formularios y lectura.
- Línea de texto: 45-75 caracteres (lo ideal son unos 66). Nunca a todo el ancho de 1920.
- Puntos de corte de referencia (Material): 600, 840, 1200 y 1600.

**Tipografía.**
- Entre 6 y 8 tamaños y 2 pesos como mucho.
- Interlineado de 1.5-1.65 en el cuerpo, más apretado en titulares.
- Mayúsculas solo en etiquetas pequeñas, con tracking de +0.05 a +0.1 em.
- La jerarquía se hace con tamaño + peso + color + espacio. Si todo parece igual de importante, suele fallar el peso
  o el color.

**Tokens.** Se nombran por su función (`tinta`, `acento`, `linea`, `esp_16`), no por su valor. Ni un color ni una
medida suelta en las pantallas.

**Estados de cada componente:** normal, hover, foco visible, pulsado, desactivado, cargando, error y seleccionado.
Desactivado puede bajar el contraste, pero se tiene que seguir distinguiendo.

**Anatomía de los componentes.**
- **Botón**: área táctil de 44-48 px en móvil (WCAG pide 24 como mínimo absoluto).
- **Campo**: etiqueta visible, no solo el placeholder; error debajo.
- **Tarjeta**: como mucho 3 niveles de texto.
- **Barra de navegación**: de 3 a 5 destinos.

**Accesibilidad mínima (WCAG 2.2 AA).**
- Contraste: texto 4.5:1 (4.49 no vale); texto grande (24 px, o 18.66 px en negrita) e iconos o bordes 3:1.
- Objetivos táctiles de 24×24 px como mínimo.
- Foco visible de 2-3 px.
- Nunca solo el color para dar información: añade icono o texto.

-------------------------------------------------------------------------------------------------------------------
## 3. Escritorio y móvil: no es estirar, es cambiar la estructura

| Cosa | Móvil (<600) | Tablet (600-1199) | Escritorio (≥1200) |
|---|---|---|---|
| Navegación | barra inferior, 3-5 iconos | rail lateral o cabecera | cabecera con enlaces / menú lateral |
| Acción principal | botón a todo el ancho, abajo | junto al contenido | junto al contenido, ancho natural |
| Rejilla de productos | 2 columnas | 3 | 4-5, con ancho máximo |
| Filtros | panel aparte con "Ver X resultados" | panel o lateral | lateral fijo a la izquierda |
| Filas que se deslizan | con el dedo | dedo + flechas | **flechas siempre visibles** o envolver en varias filas |
| Hover | no existe | a veces | sí, pero nada importante solo en hover |

Reglas que salieron de errores reales:
- **La rueda del ratón mueve en vertical.** Si una fila se desplaza en horizontal, en escritorio necesita flechas
  visibles (no solo al pasar el ratón) o envolverse en varias filas. Si no, en PC es contenido inaccesible (NN/g).
- **No dejes elementos de móvil en escritorio**: ni la barra inferior, ni botones a todo el ancho, ni el "+" flotante.
- **Comprueba el punto de corte**: entre 760 y 1024 suelen salir zonas muertas. Captura también a 1024.
- En escritorio, **nada pegado a los bordes** a 1920: centra con un ancho máximo.

### Marketplaces y tiendas (Baymard)
- **Invitado**: puede ver y buscar todo. Para comprar o guardar, "Entrar" o comprar como invitado (que sea una opción
  destacada). Mucha gente abandona la cesta si la obligas a crear cuenta.
- **Filtros**:
  - Los aplicados se ven como chips que se pueden quitar.
  - Se puede elegir varias opciones del mismo tipo.
  - Cada opción dice cuántos resultados tiene.
  - Nunca acaban en una página vacía sin salida.
  - Entre 5 y 10 filtros como mucho; precio y talla, los primeros.
- **Segunda mano** (Wallapop, Vinted): se compra **anuncio a anuncio** desde la ficha. La cesta tiene sentido solo
  si el negocio la pide de verdad (lo decide el cliente, no el agente).
- **Jakob**: login, búsqueda, ficha y pago, como en las apps que el usuario ya conoce.

-------------------------------------------------------------------------------------------------------------------
## 4. QA funcional: cómo encuentran bugs los profesionales

**Tipos de prueba y para qué sirve cada una.**

| Tipo | Para qué |
|---|---|
| Unitaria | lógica pura (precios, validaciones, formatos) |
| Integración | servicios y base de datos |
| E2E | solo los flujos críticos (registro, publicar, comprar) |
| Smoke | tras cada cambio: arranca y lo principal va |
| Regresión | lo de antes sigue igual |
| Exploratoria | lo que nadie había pensado |

La pirámide: muchas pruebas pequeñas y pocas E2E. Las E2E son lentas y frágiles.

**Técnicas para diseñar casos** (temario ISTQB).
- **Clases de equivalencia**: un valor por cada clase válida e inválida.
- **Valores límite**: justo dentro, justo fuera, cero y vacío. Si el título permite de 3 a 80 caracteres, prueba 2,
  3, 80 y 81.
- **Tabla de decisión** cuando se combinan condiciones (rol × estado del anuncio × sesión).
- **Transición de estados**: disponible → reservado → vendido. ¿Se puede volver? ¿Qué ve cada rol en cada estado?

**Exploratoria con método.** Una misión en una frase ("explorar publicar con fotos raras para descubrir fallos de
subida"), entre 30 y 60 minutos, con notas de lo probado, los bugs y las dudas. Heurísticas:
- **SFDPOT** (Bach). Qué variar: estructura, función, datos, plataforma, operaciones, tiempo.
- **Ricitos de oro.** Demasiado grande, demasiado pequeño, justo bien (datos, tamaños, tiempos).
- **Tours de Whittaker.**
  - *Guía*: lo que promete la app, ¿funciona?
  - *FedEx*: sigue un dato desde que se crea hasta que se borra.
  - *Barrio malo*: vuelve donde ya hubo bugs.
- **FEW HICCUPPS** (Bolton) es con qué comparar para saber si algo es un bug: historia, imagen de marca, productos
  parecidos (¿cómo lo hace Wallapop?), lo prometido, las expectativas del usuario, el propio producto (es
  inconsistente consigo mismo), el propósito y los estándares.

**Casos límite de siempre.**
- **Entrada**: vacío, solo espacios, `null`, muy largo (límite ±1), emoji, acentos y ñ, `<script>`, `' OR 1=1`,
  0, negativo, decimales con coma o con punto, 1.000 frente a 1000, 29/02 y fuera de rango.
- **Interacción**: doble clic o doble envío, Enter + clic, atrás y adelante del navegador, recargar a mitad, dos
  pestañas a la vez.
- **Sesión y rol**:
  - Sesión caducada a mitad de un formulario.
  - Invitado entrando por URL directa a una ruta protegida.
  - Usuario sin permiso tocando lo de otro (editar el anuncio ajeno).
- **Entorno**: sin red, red lenta, corte a mitad de una subida, archivo enorme, archivo con extensión falsa, cambio
  de día o de zona horaria.
- **Concurrencia**: dos compradores a por el mismo anuncio.

**Informe de bug.**
- **Título**: el comportamiento concreto ("Al publicar sin precio sale 'None €' en la ficha").
- **Pasos** numerados, con datos y rol.
- **Esperado y obtenido**, literal.
- **Entorno**: tamaño, navegador, commit y rol.
- **Captura**.
- **Gravedad** (impacto) frente a **prioridad** (orden de arreglo).

**Por qué se escapan los errores tontos:** se prueba lo que ya sabes que funciona (sesgo de confirmación), solo el
camino feliz, siempre en el mismo tamaño y con el mismo rol, y "en mi máquina va". La cura es la sección 0 escrita
**antes** de empezar, y probar para **romper**, no para confirmar.

-------------------------------------------------------------------------------------------------------------------
## 5. QA visual (design QA)

**Contra qué se compara.** Contra el diseño aprobado: el kit, las capturas de referencia o el Figma. Cada diferencia es
un defecto aunque "no esté roto" (por ejemplo, 16 px que salen como 20).

**Matriz responsive.**
- **Mínima**: 390 y 1440.
- **Completa**: 360, 390, 768, 1024, 1280, 1440 y 1920.
- **Extras**: móvil en horizontal, zoom 200 % y fuente grande del sistema.

**Bugs visuales típicos (lista para repasar).**
- Texto cortado, solapado o que se sale del botón; títulos que saltan a dos líneas.
- Márgenes distintos entre pantallas; iconos desalineados o de otra familia o tamaño.
- Fuente equivocada: no ha cargado y sale la del sistema.
- Imágenes deformadas, sin hueco gris si faltan, cortadas por el centro o de baja resolución.
- Estados que faltan: sin hover ni foco, cargando sin esqueleto, vacío sin mensaje, error sin estilo.
- Bordes dobles; capas que tapan menús o diálogos; elementos fijos que tapan contenido o el teclado.
- Scroll horizontal no deseado; scroll que no se puede mover en escritorio; scroll bloqueado tras un diálogo.
- Modo oscuro con fondos blancos, bordes invisibles o texto gris sin contraste.
- Saltos de diseño al cargar fuentes o imágenes.
- **Cosas de móvil en escritorio y al revés.**

**Regresión visual automática** (cuando el diseño ya está aprobado).
1. Se hace una captura **base** aprobada.
2. Tras cada cambio se captura de nuevo y se compara con un umbral (`max_diff_pixel_ratio` ≈ 0.01).
3. Para evitar falsos positivos:
   - datos fijos o simulados;
   - esperar a `document.fonts.ready`;
   - `animations="disabled"` y `caret="hide"`;
   - sacar el ratón de la pantalla;
   - tapar fechas y fotos variables con `mask`;
   - capturar siempre en la misma máquina y con el mismo navegador.
4. Si el cambio era intencionado, se aprueba como nueva base.

**Accesibilidad.** axe o Lighthouse en webs HTML (no lo cubren todo). A mano: Tab por toda la pantalla, foco
visible, Enter y Espacio, zoom 200 %.

-------------------------------------------------------------------------------------------------------------------
## 6. Errores típicos de agentes de IA (y cómo se evitan)

| Error | Prevención |
|---|---|
| Decir "hecho" sin ejecutar | sección 0-C y 0-D: capturas y salida de comandos |
| Reescribir archivos enteros o tocar lo que no se pidió | ediciones puntuales; avisar si es más del 50 %; revisar `git diff` |
| Inventar APIs o parámetros | leer el código instalado o la doc de esa versión antes de usarlo |
| Solo el camino feliz | sección 0-C, puntos 9 y 11, escritos antes de empezar |
| No mirar el resultado visual | capturas de la matriz × roles y mirarlas con la lista 0-E |
| Exceso de confianza al final | el informe dice siempre qué **no** se comprobó |
| Arreglar todo lo que señala una revisión | arreglar lo que rompe la especificación; el estilo, solo si lo pide el kit |

-------------------------------------------------------------------------------------------------------------------
## 7. Flet en concreto (0.28)

- **Escritorio o móvil**: `page.width` (en web es el ancho del navegador) + `page.on_resized` para reconstruir la vista
  si se cruza el punto de corte. Ejemplo bueno: `componentes/barra_navegacion.py` de esa app (`es_escritorio`, umbral
  760). `ResponsiveRow` con `col={"xs":12,"md":6,"lg":3}` para rejillas; puntos de corte por defecto: 576, 768,
  992, 1200 y 1400.
- **Fila que se desliza en escritorio**:
  - `ft.Row(scroll=ft.ScrollMode.HIDDEN, auto_scroll=False)` y dos flechas en círculo que llaman a
    `fila.scroll_to(delta=±300, duration=250)` (`scroll_to` **necesita `auto_scroll=False`**).
  - Con `on_scroll` se ocultan las flechas en los extremos (`pixels <= 0` / `pixels >= max_scroll_extent`).
  - Alternativa: `wrap=True` solo en escritorio.
- **Probar**:
  - La lógica (precios, validaciones, servicios) con pytest, separada de la interfaz.
  - La interfaz en modo web (`flet run --web` o `ft.app(main, port=…)`) + Playwright para capturas.
  - Flet pinta en un canvas, así que los selectores de Playwright no sirven: navega por URL (`/#/ruta` o la ruta) y
    con clics por coordenadas, y juzga por capturas.
- **Flet web con fastapi reciente falla**: fija `fastapi<0.110`.
- **Rol registrado en las capturas**: entra una vez con una cuenta de prueba del proyecto (nunca la del usuario) y
  reutiliza la sesión. Si la app guarda la sesión en memoria, haz el login dentro del mismo script antes de capturar.

-------------------------------------------------------------------------------------------------------------------
## 8. Juez rápido (si solo tienes 1 minuto)

¿Lo he visto funcionando **en móvil y en escritorio**, **como invitado y como registrado**, con **vacío, error y texto
largo**, y he dejado **capturas y comandos** en el informe? Si alguna respuesta es "no", no está hecho.

-------------------------------------------------------------------------------------------------------------------
## 9. Herramienta: `revisar_interfaz.py` (apps con rutas y roles)

Complementa a `herramientas/revision_visual/revisar.py`, que sigue siendo **la obligatoria para webs HTML** (la exige
el hook). Esta sirve para lo que esa no cubre:
- apps que se recorren por rutas (Flet en modo web, paneles, SPA);
- capturas como invitado y como registrado;
- los anchos que elijas.

```powershell
<PYTHON> "<NOVA_HOME>/antigravity/herramientas/diseno/revisar_interfaz.py" --url http://127.0.0.1:8550 `
   --rutas / /anuncio/abc /perfil --salida "<proyecto>/capturas_qa" [--anchos 390 768 1024 1440] [--espera 6]
```

Hace capturas de cada ruta a cada ancho. Por defecto: 390 y 1440, más 1024 si pasas `--anchos`.

Apunta los errores de consola del navegador. En webs HTML también detecta el **scroll lateral de la página** y los
**elementos que se salen** del ancho; en Flet (canvas) eso se juzga mirando la captura.

Para el rol registrado: `--estado sesion.json`. Es el `storage_state` de Playwright, que se guarda la primera vez con
`--guardar-estado sesion.json --login-url <url>`, haciendo el login a mano en la ventana que se abre.

Al final escribe `informe_qa.md` con la tabla de capturas y avisos, que va directo al informe del encargo.

-------------------------------------------------------------------------------------------------------------------
## Fuentes
NN/g (heurísticas, scroll horizontal, estados vacíos) · lawsofux.com · Baymard (invitado, filtros) · WCAG 2.2
(contraste 1.4.3/1.4.11, objetivo 2.5.8, foco 2.4.13, reflow 1.4.10) · IBM Carbon (espaciado) · Every Layout ·
web.dev/learn/design/typography · Android window size classes · Fowler (pirámide de tests) · Kent C. Dodds (trofeo) ·
Google Testing Blog (tamaños de test) · Ministry of Testing (Test Heuristics Cheat Sheet) · Session-based testing
(Bach) · ISTQB · playwright.dev (snapshots, auth, projects) · Percy/BrowserStack (falsos positivos) · Polypane ·
code.claude.com/docs best-practices · anthropic.com/engineering/building-effective-agents · flet.dev (ResponsiveRow,
ScrollableControl). Algunas cifras de Baymard y los tamaños de Apple HIG no se pudieron leer de la fuente original:
tomarlos como orientativos.
