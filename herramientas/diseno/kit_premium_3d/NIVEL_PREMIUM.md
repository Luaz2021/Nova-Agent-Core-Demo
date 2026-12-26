# NIVEL PREMIUM: la vara del usuario (28/11/2026)

> **ANTES DE NADA:** "premium" es el NIVEL DE ACABADO (movimiento, fotos en serie, tipografía, detalles), **no una
> estructura** ni un molde: «repetir mucho mata la proeza» (HALTER y VETA copiaron el esqueleto de ASCUA). Desde el 05/12 el
> proceso se EJECUTA con el estudio de diseño (`web.py diseno`, skill `nova-diseno-estudio`). Esta nota es CONSULTA: cómo se
> consigue cada efecto; el orden de secciones de RÖSTWERK/ASCUA es solo un ejemplo para un tostador.
>
> **01/12:** más técnicas (16, con receta) y referencias premium nuevas por sector (Delta Cafés, King River Wagyu, Miu Miu,
> Max Mara, Cartier…) en `TECNICAS_AWWWARDS_01-12.md`.

Referencia de acabado premium: la web de cafetería **RÖSTWERK** (vídeo de docmo.agency en TikTok). Claude la desglosó fotograma a fotograma.
Altura (Claude) sacó un 8/10 y Silo Tostadores (Nova) un 4/10. RÖSTWERK es el 10.

## Qué hace RÖSTWERK, en orden de scroll
1. **Portada:** vídeo a pantalla completa de granos tostándose en el tambor, con brillo de fuego. Encima va la marca **RÖSTWERK** en letras blancas gigantes en 3D (palo seco condensado, con volumen). Al bajar, **cada letra sale volando y girando por su cuenta**.
2. **Humo:** el humo descubre los **ingredientes recortados flotando**: cereza de café, grano verde, grano tostado, vaso de leche y sal ahumada.
3. **THE BLEND:** los ingredientes se colocan en 5 tarjetas con borde naranja que brilla y una etiqueta pequeña ("01 · COFFEE CHERRY" + una línea).
4. **THE MIX:** las letras 3D se vuelven a montar formando "THE MIX", con los ingredientes delante. Al seguir bajando, todo **estalla**: granos y polvo de café a cámara lenta.
5. **Capítulos del grano**, cada uno con un vídeo a pantalla completa y una palabra gigante con punto final:
   - **RAW.**: cerezas y grano verde en macro.
   - **ROASTED.**: el tambor girando con los granos.
   - **GROUND.**: el molino soltando el café molido con luz naranja.
   - **POURED.**: el espresso cayendo en un vaso, con vapor.

   La palabra entra **revelándose por partes**.
6. **Cinta de texto en movimiento**, naranja sobre negro: "NEW • EMBER — COFFEE YOU CAN SEE THROUGH •".
7. **Producto estrella "EMBER":** vaso de cristal tallado con café en llamas. El título y el vaso hacen **glitch** (los colores se separan y aparecen líneas). Al lado van los detalles, el precio y un botón naranja.
8. **THE MENU** con letra gigante, y debajo "MORE ON THE BAR": una rejilla de 8 bebidas, todas fotografiadas con la misma luz oscura y un borde naranja. Precio en naranja.
9. **TAKE IT HOME:** bolsas de café con la marca RÖSTWERK y la caja de envío (merchandising).
10. **COME & GET IT:** el local de noche con luces naranjas, el texto apilado y el botón para venir.

Durante toda la web hay una **barra fina naranja de progreso arriba**, y el menú es mínimo: el logo a la izquierda y "MENU · ORDER" a la derecha.

## Por qué es premium (las 8 reglas)
1. **Una historia, no secciones.** El viaje del grano: crudo → tostado → molido → servido → producto estrella → menú → para llevar → ven. Cada pantalla es un capítulo.
2. **Cada capítulo es un plano de cine a pantalla completa**, no una foto dentro de una caja. OJO (29/11, HALTER = 6/10): el plano de cine es el FONDO del capítulo, **el efecto es lo que pasa ENCIMA**: objetos recortados que caen, se posan o se despiezan, texto gigante detrás del objeto, letras que se separan, explosión. "Vídeo + palabra + panel" en cada capítulo NO es un efecto: es vídeo de fondo.
3. **Todos los medios tienen el MISMO etalonaje:** fondo negro, luz de borde naranja, macro y cámara lenta. Parece rodado en un solo día.
4. **Tipografía cinética:** letras 3D que se separan y se vuelven a juntar, palabras que se revelan y glitch en el producto estrella. Siempre palo seco condensado, blanco y en mayúsculas, con punto final.
5. **Transiciones con física:** humo, explosión de partículas. Nunca un fundido simple.
6. **Un solo acento** (naranja brasa) sobre negro, repetido en la barra de progreso, los precios, los bordes y los botones.
7. **Marca propia en todo:** el logo en las letras 3D, las bolsas, la caja y el nombre del producto estrella.
8. **Detalles de agencia:** barra de progreso, cinta de texto, etiquetas numeradas ("01 ·") y un menú mínimo.

## Cómo se hace con nuestras herramientas
| Efecto | Herramienta |
|---|---|
| Planos de cine (tambor, molino, vertido, explosión) | **Veo en Flow** (`GUIA_FLOW.md`). Siempre con el mismo final de prompt: *"black background, warm orange rim light, cinematic macro, slow motion, shallow depth of field"*. Se encadenan con el modo "Fotogramas": el último fotograma de un clip es el primero del siguiente. |
| Vídeo que avanza con el scroll sin tirones | Partir el clip en fotogramas WebP (ffmpeg, 24-30 por segundo, 1600 px) y dibujarlos en un `<canvas>` según el scroll (como hace Apple). Con `video.currentTime` va a saltos. **Úsalo como mucho en UN momento de la web y solo con objetos o movimientos de cámara** (granos cayendo, la cámara entrando en el local). Con personas haciendo algo queda a cámara lenta de banco de imágenes (HALTER, 29/11). En el resto de capítulos el vídeo va en bucle de fondo (`<video muted loop>`) y el efecto lo hacen las capas de encima. |
| **Efectos que SÍ cuentan** (lo que hizo ASCUA, 8/10) | Objetos recortados (PNG de rembg) que **caen y se posan** en su sitio con el scroll; **texto gigante DETRÁS** del objeto (capas: texto z-index bajo, objeto encima); **letras 3D** de la marca que se separan (`letras.js`); **explosión** o polvo que tapa y descubre; **brasas o partículas** por toda la página; **glitch** solo en el producto estrella. Mínimo 3 de estos en una web cinemática, y **cada capítulo con una coreografía distinta** (nunca la misma maqueta 3 veces seguidas). |
| Ingredientes recortados flotando | Fotos de Flow sobre fondo negro liso → quitar el fondo en local (rembg) → PNG con transparencia → capas con parallax. |
| Letras 3D que se separan | Three.js `TextGeometry` (letras con volumen, una malla por letra) con GSAP. Opción ligera: CSS 3D (`rotateX/Y`, `translateZ` por letra) con sombras apiladas. |
| Palabra que se revela | Máscara con `clip-path` o la letra recortada por un contenedor `overflow:hidden` que sube. |
| Glitch del producto estrella | Filtro SVG `feDisplacementMap` y separación de colores con 3 capas desplazadas. Solo al entrar o al pasar el ratón; muy corto. |
| Cinta de texto | CSS `@keyframes` con `translateX` y el texto duplicado. |
| Barra de progreso | `scaleX` ligado al scroll (GSAP ScrollTrigger o `animation-timeline: scroll()`). |
| Bolsas y caja con la marca | Flow, siempre con la misma descripción del logo y los colores, como serie. |

## Fotos con vida (no "foto trucha"): la receta (28/11, el usuario: «pura foto trucha pides, no tiene viveza»)
Una foto de IA parece falsa por **luz plana, fondo de catálogo, superficies perfectas, falta de sombra de contacto y adjetivos vagos**. Cada serie fija un final de prompt **en inglés** con:
1. **Cámara y objetivo:** *"shot on a medium-format camera with a 100mm macro lens at f/4"*.
2. **Luz con dirección, calidad y temperatura:** *"soft directional morning window light from the left, gentle long shadows, warm 5000K"*, o en comercial *"large softbox key from upper left, white bounce fill from the right, thin backlight rim"*.
3. **Superficie real** del color de la web y **sombra de contacto**. Nunca "isolated on plain background".
4. **Imperfecciones y textura:** migas, azúcar glas, gotas de condensación, hielo con textura, aceite brillante en el grano, humo.
5. **Referencia de estilo:** *"Kinfolk magazine style"*, *"global coffee chain campaign"*, *"still from a luxury commercial"*.
6. Pocas palabras concretas: el producto se describe con 1 o 2 frases y lo demás va en el final de prompt fijo.
- Siempre en **16:9**: Flow solo entrega a tamaño completo (1376×768) en 16:9. Las demás proporciones llegan a 512 px.
- Coletilla propia: `flow.generar(..., cierre="No text, no letters, no logos, no watermark.")`. La de por defecto es sobria, para pequeños negocios.
- Producto que flota → `herramientas/diseno/recortar.py <assets> nombre…` (rembg isnet, local) → PNG sin fondo y recortado.
- Ejemplo completo con las 3 series: `antigravity/_archivo_2026-11-08/retirados_2026-12-02/flow/_tres_cafes.py` (archivado).

## Presupuesto orientativo
De 8 a 10 clips de Veo, unos 24 puntos cada uno (unos 240 puntos), y unas 20 imágenes de Flow (gratis). El usuario aprobó gastar créditos: "si se gasta créditos no importa". Todo lo que se genere va al banco de medios para reutilizarlo.

## El otro premium: SERENO y ELEGANTE (referencia de Daniyal Alam, "Coffee Meets Creativity")
El usuario: «súper suave, estético, te transmite tranquilidad… qué elegancia la de Francia». No usa vídeo ni 3D: el lujo está en la calma. Úsalo cuando el negocio sea de pastelería, brunch, hotel, moda o cosmética, o cuando el cliente diga "elegante", "tranquilo" o "acogedor".
1. **Paleta de papel:** fondo beige o greige (#E9E5DC), una segunda sección en crema más clara y el texto en marrón café oscuro. Ningún color chillón: el color lo ponen las fotos (croissant dorado, grosellas rojas, crema amarilla).
2. **Serif clásica y grande** (Cormorant, EB Garamond o Fraunces en peso ligero). En esa referencia la palabra clave va en **cursiva, no en color** (solo en premium sereno y en UN titular de toda la web: repetido es tic de IA): "Coffee *Meets* Creativity.", "Almond *Bliss* Croissant", "Need some fresh bakery? *We've got you covered.*". Encima, el menú también en serif cursiva y pequeño, repartido a lo ancho.
3. **Una frase partida alrededor de la foto:** "We believe in the power" arriba a la izquierda, "of great *coffee*" arriba a la derecha y "and fresh pastries." abajo a la derecha. La vista hace zigzag y la foto queda en medio. Mucho aire.
4. **Comida recortada flotando**, sin caja, con una sombra suave sobre el mismo fondo de la página, o una foto cenital que se sale por el borde (la rejilla de croissants cortada arriba y a la derecha). En la carta, los platos se colocan **sueltos como un collage**, con nombre en serif y cursiva y 2 líneas de ingredientes en letra diminuta al lado.
5. **Detalles con encanto:** fichas diminutas en mayúsculas ("REVIEWS: 10/10", "HOSPITALITY: 10/10", "COSINESS: 10/10"), una flecha fina dentro de un círculo para "baja" y un botón de contorno fino ("See more").
6. **Movimiento lento:** entradas con fundido y desplazamiento corto (0,8–1,2 s, `ease-out` suave). La sección siguiente **sube tapando a la anterior**, como hojas apiladas. Algunos elementos (grosellas) flotan con parallax lento. Nada rebota, nada parpadea, nada hace glitch.
- **Cómo se hace:** fotos de Flow de cada producto **sobre fondo liso del color de la página** → quitar el fondo (rembg) → PNG con sombra suave en CSS. Secciones `position: sticky` apiladas para el efecto de hojas. GSAP con duraciones largas y `power2.out`. Lenis con `lerp` bajo (0,07) para un scroll de mantequilla.

## Elegir el premium según el negocio
| Premium CINEMÁTICO (RÖSTWERK) | Premium SERENO (Coffee Meets Creativity) |
|---|---|
| Tostadero, bar de cócteles, marca joven, energía | Pastelería, brunch, té, hotel boutique, calma |
| Negro + un acento de fuego | Papel beige + marrón café |
| Palo seco condensado, mayúsculas, con punto final | Serif clásica, redonda + cursiva |
| Vídeo de Veo a sangre con scroll, partículas, glitch | Fotos recortadas flotando, collage, hojas apiladas |
| Rápido, contundente | Lento, suave |
Los dos comparten lo esencial: **una sola idea, fotos en serie coherente, nada de cajas genéricas y tipografía protagonista.**

## Lo que NO es premium (aunque lleve 3D)
- Un objeto 3D sencillo que solo gira, aunque tenga buenos materiales. Fue el fallo de Altura.
- Fotos sueltas, cada una con su propia luz.
- Secciones con "título + caja" una tras otra.
- Paleta oscura genérica sin un color de marca que mande.


## Premium de PRODUCTO DE LUJO (02/12/2026, reloj v2: el usuario le puso 9/10)
Sale de la web de prueba de un reloj, mirando cómo piensan Rolex, Richard Mille y
Jacob & Co (capturas no incluidas: son de sus marcas). La plantilla está en `plantilla_capitulos_a_sangre/`; `web.py nueva ...` la monta sola para reloj, joya y coche de lujo
(o con `--molde capitulos`). Los medios premium (despiece en fotogramas) siguen siendo a mano.
Cada regla viene de un fallo que cazó el usuario:
1. **Nada de texto encima del producto ni del despiece.** El título va en SU pantalla, antes ("cómo vas a poner letra
   encima del diseño"). En el despiece solo el producto y, como mucho, una línea de progreso fina.
2. **Un despiece NUNCA con "cover".** En pantallas más apaisadas que el vídeo corta las piezas de arriba y de abajo, que
   son justo las que se quieren ver. Contain al ~94 % y fundir solo los bordes de la imagen con el fondo.
   Antes de poner una foto o un vídeo sobre un fondo liso, **mide el color de sus bordes** (Veo trae mesas grises,
   el estudio trae gris claro): si no coincide con el fondo, se ve el rectángulo.
3. **Barra de arriba sólida** (sin `mix-blend-mode` ni transparente sobre fotos: se pierde la marca encima de una macro)
   y todo el contenido empieza debajo: `--cab`, `body { padding-top }` y escenas sticky con `top: var(--cab)`.
4. **Una pantalla con solo un título es una pantalla vacía.** Acompáñala con una ficha (piezas numeradas con su dato,
   estilo Richard Mille), una cifra o la imagen del producto. Lo mismo el cierre: que vuelva el producto.
5. **Scroll premium, nunca "seco":** scroll suave (Lenis, lerp 0.08), entradas al bajar (sube 48 px + aparece, fotos con
   zoom de 1,08 a 1, listas escalonadas), el manifiesto se enciende palabra a palabra, y las fotos a sangre se oscurecen
   y crecen un poco fuera del centro: **resalta lo que se está viendo**. `prefers-reduced-motion` lo apaga todo.
6. **Lujo de producto = capítulos a pantalla completa, una idea por pantalla.** Nada de bento ni tarjetas. Para estas
   marcas `concepto.py` y `composicion.py` NO sirven (dan rejillas y tics de IA): se copia la identidad de las
   referencias reales (tipografía condensada sobria, negro + un claro a mitad de página, macros a sangre).
Y del vídeo: fotogramas a 24 fps + inercia + fundido entre fotogramas (a 15 fps saltando parecía "película de 1880").
El detector avisa de 1, 2 y 3 (`texto_sobre_lienzo`, `lienzo_cover`, `barra_mezclada`).


## Premium de ESCAPARATE (02/12/2026, web de Navidad "Cacao & Nieve": de 4/10 a 10/10)
Plantilla: `plantilla_escaparate_capas/`. Cada regla viene de una corrección del usuario:
1. **"Diseño de IA tapado con imágenes y colores" (4/10).** Una foto plana en el centro, una ola de SVG y tarjetas
   redondeadas con márgenes es plantilla aunque las fotos sean buenas. El producto va RECORTADO en capas (la pieza
   principal y cada pieza suelta por separado), flotando a distintas profundidades, con orbes de luz y el nombre gigante
   en contorno detrás. El cambio de variante es una cortina de textura real (líquido, seda) que cruza de lado.
2. **Mirar la referencia fotograma a fotograma, y en DETALLE** (recortes a 8-15 fps del trozo que importa), no solo
   qué secciones tiene: los efectos (cómo flota, por dónde entra la transición) son lo que la hace premium.
3. **Lo que sale de un objeto sale HACIA DELANTE**, por encima de todo, creciendo hacia el que mira; nunca por detrás de
   la tapa. Y con fiesta: destellos, halo, rayos. Un objeto hecho con cajitas de CSS "está feíto": fotografíalo
   (en dos piezas si se abre).
4. **Scroll nunca "tosco":** lo que se mueve con el scroll llega con INERCIA (lerp ~0.075 por fotograma), cada panel
   se queda quieto un tramo y el cambio usa una curva suave; el último panel se queda quieto antes de soltar la página.
5. **El titular de una sección fijada** se desvanece durante cada cambio y vuelve en cada panel quieto, con el color
   de ese panel (claro sobre crema no se lee). No lo quites del todo para "arreglar" un solape: arregla el solape.
6. **Nada se mezcla con el titular:** reserva el hueco por donde vuela el efecto; en escritorio, texto a un lado y
   objeto al otro. Comprueba en una pantalla BAJA (~850 px) y estrecha (~800 px): la escena se ajusta con `zoom`.
7. **Revisa como el cliente:** capturas en 1440, ~800 y 390, en pantalla baja, y Ctrl+F5 (la caché engaña).
