# Referencias de ecommerce: deporte, sneakers, outdoor y moda (03/12/2026, Claude)

Para cuando el usuario pida una **tienda online** "tipo Nike / Adidas / Puma / On / Arc'teryx", o una web de
**tienda deportiva**, de zapatillas, ropa deportiva, running u outdoor. También vale para cualquier ecommerce de
moda o producto que quiera ese nivel de diseño.

Regla de oro: se copian **principios** (formas, medidas, ritmo, jerarquía), **nunca** marcas, logos, textos ni fotos.

Las medidas de este documento se sacaron el 03/12/2026 del CSS real de las fichas de producto de nike.com, on.com y
arcteryx.com (escritorio a 1440x900).

---------------------------------------------------------------------------------------------------------------------
## 1. Qué usar según lo que pida el usuario

| Pide / su marca es... | Estilo de la biblioteca | Formas | Letra |
|---|---|---|---|
| Deportiva de masas, campaña, "como Nike/Puma/Adidas", zapatillas, energía | `ecom-campana` | Fotos y tarjetas **rectas**, botones **pastilla** | Condensada enorme en MAYÚSCULAS (Barlow Condensed 800) + sans limpia (Hanken Grotesk) |
| Running, rendimiento, técnica, "como On", minimal suizo | `ecom-tecnico` | Todo recto salvo botones **pastilla finos** (40 px) | Una sola sans en negrita, sin mayúsculas (Schibsted Grotesk); mono pequeña para datos (JetBrains Mono) |
| Outdoor, montaña, premium, "como Arc'teryx", caro y serio | `ecom-premium` | **Todo recto**: botones, tallas, fotos (0 px) | Serifa en MAYÚSCULAS para títulos (Young Serif) + sans (Instrument Sans) |
| Streetwear, drops, "como Kith/Palace" | `streetwear` (ya existía) | Recto | Condensada (Oswald) |

Tipo de negocio en la biblioteca: `comercio/tienda_deportiva` (se detecta con "tienda deportiva", "zapatillas",
"sneakers", "ropa deportiva", "running", "outdoor"...). Paletas: `ecom-campana-1..3`, `ecom-tecnico-1..3`,
`ecom-premium-1..3` en `almacen/biblioteca_web/general/paletas.json`.

**La regla de las formas:** se elige UNA familia y se aplica a todo. O redondo (pastilla, deportivo y cercano) o recto
(premium y técnico). Nunca botones pastilla con tarjetas de 12 px y fotos de 24 px a la vez.

---------------------------------------------------------------------------------------------------------------------
## 2. Medidas reales (copiar estas, no inventar)

### Nike (redondo y suave)
- Botón principal "Añadir a la cesta": **pastilla** (radio 30 px = mitad del alto), **60 px de alto**, ancho completo
  de la columna (400 px), fondo **#111111**, texto blanco 16 px peso 500.
- Botón secundario "Favorito": misma pastilla de 60 px, fondo transparente con borde fino.
- Tallas: rejilla de recuadros **88 x 46 px**, borde gris fino, esquinas casi rectas. Agotadas: texto tachado en gris
  claro y fondo gris. "Guía de tallas" con icono a la derecha del título "Selecciona tu talla".
- Buscador: pastilla de 36 px, fondo **#F5F5F5**, sin borde.
- Letra: Helvetica Now (Text para cuerpo, Display Medium para el nombre). El nombre del producto va **pequeño**
  (20 px, peso 500): manda la foto, no el titular. Precio 16 px peso 500.
- Colores: blanco, **#111111** (nunca #000) y **#F5F5F5** para fondos de foto. Gris de texto secundario ~#707072.
- Ficha: 2 fotos grandes en columna izquierda sobre gris claro (galería con flechas redondas abajo a la derecha y
  puntitos abajo a la izquierda), columna derecha estrecha y fija: nombre, tipo, precio, miniaturas de color
  (cuadradas), tallas, botón, favorito, recogida en tienda, descripción, viñetas (color, modelo), "Ver detalles".
- Etiqueta flotante blanca tipo pastilla sobre la foto ("★ Buenas valoraciones").

### On (técnico y minimal)
- Botones: **pastilla** (radio 40 px) de solo **40 px de alto**, negro puro **#000** o blanco con borde 1 px negro.
  Texto 16 px peso 700.
- Talla: NO es una rejilla. Es un botón pastilla "Selecciona una talla ⌄" que abre una **lista desplegable** limpia de
  números (40, 40.5, 41...) con "Guía de tallas" y "Se ajusta a tu talla" en el pie.
- Selector Mujer / Hombre como **interruptor de dos pastillas**.
- Colores como miniaturas de la zapatilla sin caja (la elegida subrayada).
- **Truco de letra**: una sans en negrita (On, 30 px, tracking -0.3 px) y una **monoespaciada en MAYÚSCULAS** con
  letras separadas (14 px, tracking 1.68 px = 0.12em) para miga de pan, género y títulos de acordeón
  ("TALLA Y AJUSTE", "ENVÍO Y DEVOLUCIÓN"). Da aire de laboratorio.
- Datos técnicos en 3 columnas con **icono de línea fina** + etiqueta mono pequeña + valor grande
  ("Drop talón-puntera **8 mm**", "Peso **307 g**"), separados por líneas de 1 px.
- Acordeones con "+" y líneas divisorias de 1 px, sin cajas ni sombras. Contador de fotos "1/6" con flechas.

### Arc'teryx (recto y premium)
- **Todo a 0 px de radio**: botón, tallas, fotos.
- Botón "Añadir a la cesta": rectángulo **54 px de alto**, ancho completo (482 px), fondo **#1A1A1A**.
- Tallas: **cuadrados de 54 x 54** con fondo gris claro y texto 16 px; agotada con aspa diagonal.
- Colores: **círculos** de ~22 px con anillo al elegido (lo único redondo de la página).
- Título: **serifa en MAYÚSCULAS** (ITC Elan, 26 px, peso 400). Resto: Helvetica Now Display 16 px.
- Fotos: rejilla **2 x 2** de modelo de cuerpo entero sobre **beige liso de estudio**, con un texto pequeño en pastilla
  blanca sobre la foto ("mide 185 cm y lleva la talla M"). Una de las 4 es un vídeo con botón de play.
- Encima del precio: etiqueta pequeña con borde redondo ("Mejorado"), estrellas + número de opiniones.
- Listado: arriba **4 tarjetas grandes de categoría** con foto de acción a sangre y título + frase en blanco abajo a la
  izquierda; debajo, barra de filtros en línea (Colección, Propiedades, Actividades, Colores, Talla) con "Ordenar" a la
  derecha y el número de artículos a la izquierda.

### Puma y Adidas
- Puma: barra de envío gratis arriba, mega menús (Regalos, Hombre, Mujer, Niños, Lifestyle, Deporte, SALE), atajos por
  precio ("Zapatillas por menos de 90"), fondos de foto **#FAFAFA**.
- Adidas: bloquea los accesos automáticos (403). Mismo esquema de gran marca: blanco/negro, mayúsculas, rejilla.

---------------------------------------------------------------------------------------------------------------------
## 3. Anatomía de una tienda así (lo que hay que montar)

1. **Barra superior** fina: envío/devoluciones gratis (rotativa) + ayuda, tiendas, iniciar sesión.
2. **Cabecera**: logo a la izquierda, menú centrado (Novedades, Hombre, Mujer, Niños, Deporte, Rebajas), buscador en
   pastilla gris + favoritos + cesta a la derecha. Cada entrada abre un **mega menú** en columnas (categorías,
   deportes, colecciones) con imagen por sección.
3. **Portada**: bloques a pantalla completa, uno por campaña. Cada bloque: foto/vídeo a sangre, titular corto y grande
   y **un** botón. Portada distinta para escritorio (16:9) y móvil (9:16). Después: tiras de categoría, novedades en
   carrusel horizontal con flechas, colecciones por temporada, guía de regalos.
4. **Listado (PLP)**: título con número de artículos, filtros laterales (o en barra) por talla, color, precio,
   deporte, colección; "Ocultar filtros" y "Ordenar por". Tarjeta: foto cuadrada sobre gris claro sin borde ni
   sombra, etiqueta de color ("Superventas", "Nuevo", "Últimas unidades"), nombre, tipo, precio; miniaturas de color al
   pasar el ratón. Rejilla de 3 columnas en escritorio, 2 en móvil, huecos pequeños (8-12 px).
5. **Ficha (PDP)**: galería grande a la izquierda (60-65 % del ancho) y columna de compra **fija** a la derecha (~400-480
   px): nombre, precio, colores, tallas + guía, botón principal a todo lo ancho, favorito, envío, descripción,
   acordeones (talla y ajuste, envío y devoluciones, materiales), datos técnicos, opiniones, "completa el look".
6. **Cesta**: cajón lateral desde la derecha con miniatura, talla, cantidad, **barra de progreso de envío gratis**,
   subtotal y botón de pagar a todo lo ancho. Estado vacío con sugerencias.

## 4. Los patrones que se repiten en todas

1. Paleta casi monocroma: blanco, negro casi puro (#111 / #1A1A1A) y un gris muy claro (#F5F5F5 / #FAFAFA) para fondos
   de foto. **El color lo ponen las fotos**; como mucho un acento (rojo de rebajas).
2. Dos fuentes como máximo. El carácter está en la de titulares (condensada, serifa o mono); el resto, sans neutra.
3. Botón principal negro, a todo lo ancho de la columna, alto (40-60 px). Uno solo por bloque.
4. Líneas de 1 px para separar; nada de cajas con sombra ni degradados.
5. Fotos de producto sobre fondo liso, todas con el mismo encuadre y la misma luz.
6. Mucho aire alrededor de la foto; texto pequeño y bien alineado a la izquierda.
7. Etiquetas pequeñas sobre la tarjeta o la foto (estado del producto), nunca emojis.
8. Una sola familia de formas en toda la página (ver regla de las formas).

## 5. Ojo con el detector de "cara de IA" (`detector_ia.py`)

Algunas cosas que hacen estas marcas el detector las marca (etiqueta en mayúsculas encima del título, carrusel, dos
botones en portada). Manda el detector: si hace falta una etiqueta, que vaya en la foto o al lado del precio, no
encima del titular; carrusel solo para "novedades" con flechas, nunca de portada automática.

## 6. Webs de referencia (para mirar con el navegador, nunca copiar)

| Web | Qué mirar |
|---|---|
| https://www.nike.com/es | Portada por bloques, mega menú, listado con filtros, ficha (pastillas de 60 px) |
| https://www.on.com/es-es | Ficha técnica: tallas en desplegable, mono en mayúsculas, datos con iconos |
| https://arcteryx.com/es/es | Todo recto, serifa en mayúsculas, tarjetas de categoría, fotos de estudio beige |
| https://us.puma.com | Barra de envío, atajos por precio, guías de regalo |
| https://www.awwwards.com/sites/norda | Site of the Day 26/08/2021: solo blanco y negro, transiciones entre páginas |
| https://www.awwwards.com/sites/mammut-digital-flagship-store | Site of the Day 16/12/2021: galería de producto a pantalla completa |
| https://satisfyrunning.com | Running premium: portada distinta escritorio/móvil, etiquetas "Final Few" |
| https://www.kith.com | Streetwear: mega menú en cuadrícula con colecciones destacadas |
| https://www.veja-store.com/en_us/ | Carruseles horizontales, lookbooks con personas |
| https://www.allbirds.com | Cesta lateral con barra de envío gratis, "añadir" rápido en la tarjeta |

Galerías para buscar más:
- Awwwards ecommerce premiadas: https://www.awwwards.com/inspiration_search/winner_category_ecommerce/
- Awwwards moda: https://www.awwwards.com/inspiration_search/fashion/
- Awwwards deporte: https://www.awwwards.com/websites/sport/
- Siteinspire ecommerce: https://www.siteinspire.com/websites/category/e-commerce
- Siteinspire moda: https://www.siteinspire.com/websites/category/fashion

## 7. Herramientas para colores y letras

- Probar paleta sobre una web: https://www.realtimecolors.com · Paletas con IA aplicadas: https://huemint.com
- Sacar paleta de una foto: https://color.adobe.com · Gama completa de un color: https://uicolors.app
- Parejas de fuentes: https://fontjoy.com · Qué fuentes usan las marcas: https://www.typewolf.com y https://fontsinuse.com
- Fuentes vetadas por cliché de IA (lección del 30/11): Cormorant Garamond, Playfair Display, DM Sans, Inter, Poppins,
  Montserrat.

## 8. Qué NO hace la biblioteca (y cómo hacerlo)

`montar.py` hace la web de la tienda (portada, destacados, catálogo, opiniones, contacto) con estos estilos. Una tienda
con **ficha de producto, filtros, cesta y pago** es una app: se hace como proyecto (`estructura-proyectos`) usando las
medidas de la sección 2 y la anatomía de la sección 3, y se revisa con capturas a 1440, ~800 y 390 de ancho. Pago:
pasarela real (Stripe, Shopify, WooCommerce), nunca un formulario de tarjeta propio.

## Kit aplicado: app marketplace en Flet
Estos principios ya están montados para apps de compraventa en Python + Flet en `herramientas/diseno/kits/app_marketplace_premium/` (tokens, piezas y demo).
