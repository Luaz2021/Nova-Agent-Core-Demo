# Técnicas nuevas sacadas de Awwwards (01/12/2026, Claude)

Salen de mirar 39 webs de marcas y negocios premiadas (portada, clips de efectos y algunas en vivo). El panorama completo,
con enlaces y niveles, está en `almacen/biblioteca_web/referencias/indice.json`.
Aquí va solo **lo que nos faltaba** y **cómo se hace con nuestras herramientas**. Lo que ya teníamos (texto gigante detrás
del objeto, recortes flotando, fotos-píldora, hojas apiladas, letras 3D, cinta, barra de progreso) sigue en
`NIVEL_PREMIUM.md` y `REFERENCIAS_28-11.md`.

**Reglas de uso**
1. Son **técnicas**, no estructuras. La estructura sale de `../GUIA_ESTRUCTURA_Y_MARCA.md` (preguntas del visitante + forma del relato).
2. **De 2 a 4 técnicas por web**, elegidas por lo que cuenta el negocio. Meterlas todas es el fallo de "demo de efectos".
3. Cada una dice su **nivel** (`normal`, `chill`, `top` o `premium`; `pro` ya no existe: ver `../METODO_DISENADOR.md`). Una web normal puede llevar una técnica sencilla; las de
   premium piden fotos en serie y movimiento cuidado.
4. Todo funciona a **390 px** y respeta `prefers-reduced-motion` (sin movimiento: se ve el estado final).

*24/12/2026: añadidas T13 a T16 al revisar las webs en vivo (Claude).*

---

## T1 · Tema por producto ("universos de sabor") · chill → top
**Visto en:** Dialed Coffee (el fondo pasa a rojo con Original Black), Agrumea Farm, la demo Cocoa Wonderland.
**Qué es:** cada producto estrella trae su paleta; al pasar de uno a otro cambian fondo, acento y a veces la tipografía.
**Cómo:**
- Saca 2-3 colores de la **foto del propio producto** (paleta medida de `adn.py`, no inventada): fondo, acento y texto.
- Variables CSS por producto: `[data-tema="caramelo"]{--fondo:#3b1d0e;--acento:#e8a33d;--texto:#f6ead8}`; el `<body>`
  usa `background:var(--fondo)` con `transition: background-color .6s ease`.
- Un `IntersectionObserver` (o ScrollTrigger) pone `document.body.dataset.tema` según la sección del producto que está a la vista.
- **Comprueba el contraste en CADA tema** (el detector mide la página entera: revisa cada sección). Fallo típico: sabor claro + texto claro.

## T2 · Romper el marco con un recorte · chill → top
**Visto en:** Era Residence (buganvillas que se salen de la foto), Hozon (rodajas alrededor del tarro), MyFrida.
**Qué es:** una foto en su marco y, encima, un elemento recortado (flor, hoja, ingrediente) que **sobresale del borde**. Da
profundidad sin 3D.
**Cómo:**
- Contenedor `position:relative; overflow:visible`; la foto con su forma (`border-radius`, máscara de T4); el recorte PNG en
  `position:absolute` con valores negativos (`top:-12%; right:-8%`), `z-index` por encima y parallax lento (0,1-0,2).
- El recorte sale de Flow (**sobre fondo liso**) → `recortar.py`. Misma luz que la foto de debajo o se nota pegado.
- Máximo 1-2 por pantalla. En móvil, que no tape el titular.

## T3 · Producto en órbita y texto en curva · top
**Visto en:** Agrumea Farm (tarros girando en arco con "PRESERVE · WE…" curvado detrás), Delta Cafés (paquetes orbitando).
**Cómo:**
- Texto en curva: SVG `<path>` circular + `<textPath>`; el `<svg>` gira con el scroll (`rotate` ligado al progreso).
- Productos en círculo: cada uno con `transform: rotate(θ) translateX(R) rotate(-θ)`; al hacer scroll sube θ; el que queda
  delante, más grande y nítido, y los de atrás con `scale(.8)` y algo de desenfoque.
- En móvil: arco más cerrado o carrusel horizontal con `scroll-snap`.
- Con modelos 3D de **Tripo** (pendiente) el giro queda como Agrumea; con PNG de Flow también funciona.

## T4 · Máscaras de forma (óvalo, arco, mosaico roto) · chill → top
**Visto en:** Delta (fotos en óvalo), Belgrade Arbor (arco + mosaico de cristales), Era (planos).
**Cómo:**
- Óvalo: `clip-path: ellipse(48% 50%)`. Arco: `border-radius: 50% 50% 0 0 / 35% 35% 0 0` + `overflow:hidden`.
- Mosaico roto: la MISMA foto en 5-7 piezas (`clip-path: polygon(...)` distinto en cada una, `background-position` igual) que
  se separan un poco y se juntan con el scroll.
- La forma sale de un **objeto del negocio** (la etiqueta, la herramienta, el corte del producto): apúntala en `marca/identidad.json`. El arco solo si
  el local lo tiene de verdad: ya salió por defecto en dos webs seguidas (22/12).

## T5 · Quiz que recomienda producto · chill → premium
**Visto en:** Delta Cafés ("¿Cómo empiezas el día?" con los paquetes orbitando alrededor).
**Qué es:** 2-3 preguntas con botones grandes → la web recomienda UN producto (foto + por qué + botón de compra o reserva).
Convierte el catálogo en una conversación.
**Cómo:** sin servidor; las respuestas suman puntos a cada producto (`datos.json`: `{"producto":"…","encaja":["mañana","suave"]}`)
y gana el de más puntos. Animación corta entre preguntas. Siempre un "ver todos" por si no acierta.
**Encaja con:** cafeterías, vinos, cosmética, gimnasio (qué plan te va), floristería (qué ramo).

## T6 · Configurador "monta tu caja / tu pedido" · top → premium
**Visto en:** Vero New York (configura la escultura), Max Mara (mesa de taller), la demo Cocoa Wonderland (cestas de regalo).
**Cómo:**
- Lista de piezas a la izquierda (foto pequeña, nombre, precio) y la **caja o bandeja a la derecha** que se llena con los
  PNG recortados (cada pieza cae a su hueco con una animación corta). Precio total en vivo.
- Botón final a **WhatsApp con el pedido ya escrito**: `https://wa.me/<num>?text=` + `encodeURIComponent(resumen)`. Sin pasarela
  de pago salvo que el cliente la tenga.
- En móvil: la bandeja va fija abajo (`position:sticky; bottom:0`) y la lista encima.
**Encaja con:** chocolatería, pastelería (caja de 6), jamonería (tabla), floristería (ramo), regalos de empresa.

## T7 · Producto que vuela entre capas · top
**Visto en:** Dialed (la lata entre papeles y granos), Aardvark (libros cayendo por los bordes).
**Cómo:** el producto PNG en el centro con `rotate` y `translateY` ligados al scroll; alrededor, 3 capas de elementos
(papeles, granos, hojas) a velocidades distintas (0,3 / 0,6 / 1,1) para dar profundidad. Texto gigante en la capa de atrás.
Recortes: de Flow → `recortar.py`.

## T8 · Producto iluminado como una joya · top → premium
**Visto en:** King River Wagyu (la caja con luz roja en la oscuridad), Zeroz (brillo verde), Cartier (gemas sobre seda).
**Cómo:** foto de Flow con final de prompt *"on pure black, single rim light in <color de marca>, soft glow, luxury commercial
still"* (o sobre seda o mármol si es sereno). En CSS, un `radial-gradient` del acento detrás del producto que respira
(opacidad 0,6 ↔ 0,9 en 4 s). Nada más en pantalla: el producto, una línea de texto y el precio.
**Referencia directa para VETA (jamón)** y cualquier producto de origen caro.

## T9 · Del boceto a la foto · top
**Visto en:** Belgrade Arbor (dibujo de arquitecto que pasa a render), Era Residence (planos como gráfico).
**Cómo:** dos imágenes apiladas: el boceto (Flow: *"architectural pencil sketch of the same …, white paper"* o líneas SVG) y la
foto. Con el scroll, `clip-path: inset(0 X% 0 0)` descubre la foto sobre el boceto.
**Encaja con:** inmobiliaria, reformas, arquitectura, talleres de restauración (antes/después), pastelería (boceto de la tarta).

## T10 · Collage editorial · chill
**Visto en:** Tengile MalaMala (fotos pequeñas sueltas sobre crema), Le Delizie del Tartufo (ficha de compra encima del paisaje).
**Cómo:** 4-7 fotos pequeñas en `position:absolute` con tamaños distintos sobre el fondo de papel, parallax muy lento y una
frase en serif en el hueco. Variante de compra: paisaje a sangre + **ficha del producto** (foto, nombre, precio, botón)
flotando en una esquina.

## T11 · Detalles de marca · todos los niveles (fácil y se nota)
- **404 con personalidad** (Forge: el tubo de escape; YAAS: la mascota): una foto de la serie + una frase con la voz de la marca + botón a inicio.
- **Pantalla de carga con el sello** (Santioni): solo si la web carga vídeo pesado; máximo 1,5 s y no vuelve a salir en la misma visita.
- **Mini-carrito o CTA fijo** (Dialed): una cápsula abajo a la derecha con el producto del momento y "Pedir". Solo si no pisa texto ni
  botones al bajar: en móvil va como barra de lado a lado y en escritorio mejor en la cabecera (la crítica lo mide).

## T12 · El material del producto como gráfico · normal → top
**Visto en:** Sweet Tape (trozos de cinta real sujetando los textos).
**Cómo:** fotografiar o generar en Flow el material del negocio (cinta, papel de horno, hilo, cuerda, pegatina de precio,
papel de envolver) → recortar → usarlo como adorno de los textos (rotado, encima del borde). Marca joven, cercana.

## T13 · Pie de página vivo · chill → top
**Visto en:** Le Delizie del Tartufo (el perro sigue olfateando el prado bajo los enlaces), Sweet Tape (los rollos caen y se amontonan).
**Qué es:** el final de la web no es una caja de enlaces: es la última escena, con algo del oficio que sigue ocurriendo.
**Cómo:**
- Tranquilo: vídeo corto en bucle (6-8 s, plano fijo, sin corte visible) con póster; los enlaces en una zona lisa de la imagen.
- Juguetón: 5-8 recortes del producto con física 2D sencilla (gravedad, suelo y paredes) que se apartan con el puntero.
- Arranca solo cuando el pie se ve (`IntersectionObserver`) y se para al salir.
- Los enlaces legales, el teléfono y el horario se leen siempre: ninguna pieza se queda encima. En móvil, la mitad de piezas.
- Sin movimiento: el póster, o las piezas ya colocadas.
**Encaja con:** panadería (harina que cae), jamonería, floristería, tiendas de producto pequeño.

## T14 · Índice de nombres que cambia la foto · normal → chill
**Visto en:** ESR Bespoke (lista de marcas de coche: la activa en negro y su detalle al lado).
**Qué es:** en vez de una rejilla de tarjetas, una lista de nombres muy grandes y UNA sola foto que cambia con el nombre activo.
**Cómo:**
- Dos columnas: la lista con el activo a plena tinta y el resto al 20-25 %; la foto en `position:sticky`, siempre en el mismo hueco.
- El activo lo decide el scroll (el nombre que cruza el centro), y también el ratón y el foco del teclado.
- Todas las fotos con el mismo encuadre y la misma luz; se precargan, y el cambio es un corte o un revelado de 0,2-0,3 s.
- El 20 % es solo para el nombre inactivo: si la lista son enlaces, sube el contraste hasta que se lea.
- En móvil: la foto fija arriba y la lista pasando debajo.
**Encaja con:** talleres (marcas), panadería (panes), clínica (tratamientos), carta corta, servicios de una reforma.

## T15 · El nombre gigante se convierte en la cabecera · normal → top
**Visto en:** Likova (el bloque blanco del nombre se encoge y deja ver el edificio), Santal (el nombre a sangre se va por arriba).
**Qué es:** la portada abre con la marca enorme y, al bajar, ese mismo nombre se recoge hasta ser el logo del menú.
**Cómo:**
- Un único elemento fijo con `transform-origin: top left`; la escala va de la grande a 1 en los primeros 60-80 vh de scroll.
- Se anima solo `transform`, nunca `font-size`. El logo mejor en SVG, para que no se vea borroso a ningún tamaño.
- El hueco que deja lo ocupa la foto, que ya estaba detrás: no aparece nada de golpe.
- El menú entra cuando el nombre ya está recogido. En las páginas interiores, el nombre sale pequeño desde el principio.
- Sin movimiento: logo pequeño arriba y nombre grande quieto en la portada.

## T16 · Paisaje de marca a una tinta · chill → top
**Visto en:** Lët'z Kola (la ciudad y la fábrica en siluetas rojas; un círculo se abre y lleva a la receta y a cada sabor).
**Qué es:** el origen del producto contado con siluetas planas del color de la marca, en vez de con más fotos. Lo podemos hacer
sin ilustrador: son formas sencillas en SVG, y pesa muy poco.
**Cómo:**
- Una escena fija y 3-5 paradas. Cada lugar son 2-3 capas de silueta (fondo al 20 %, medio al 50 %, primer plano a plena tinta)
  que se mueven a distinta velocidad.
- Un detalle vivo por parada: humo, pájaros, un cartel. Solo uno.
- Paso de una parada a otra con un círculo que crece desde el objeto (`clip-path: circle()`; receta en `revelado_mascara`).
- Los edificios y sitios son los REALES del negocio (su calle, su horno, su finca). Si son genéricos, parece un banco de iconos.
- La foto del producto aparece al final, recortada y a plena luz: se nota más porque lo anterior era plano.
**Encaja con:** bebida, queso, aceite, vino, cerveza artesana y cualquier producto con un pueblo detrás.

---

## Qué técnica para qué negocio (punto de partida, no obligación)
| Negocio | Técnicas que mejor encajan | Referencias |
|---|---|---|
| Cafetería / bebida | T1, T5, T7, T16 | Delta, Dialed, Lët'z Kola |
| Panadería, pastelería, heladería | T2, T6, T10, T13 | MyFrida, Candy Vault |
| Jamón, aceite, vino (origen) | T8, T10, T6, T13, T16 | King River, Le Delizie |
| Inmobiliaria / arquitectura / reformas | T9, T4, T2, T15 | Era, Belgrade, Sobha, Likova |
| Taller de coches | T8, T11, T14 | Forge, Spyker, ESR |
| Clínica / estética | T8 sereno (macro B/N), T10 | Odyssée |
| Hotel / viajes | T10, T4 | Tengile, White Desert |
| Moda / tienda | T6, T4 | Vero, Serotoninn |
| Marca joven | T12, T7, T11 | Sweet Tape, YAAS |
| Gimnasio | T5 (qué plan te va) | (falta buscar referencias buenas) |
