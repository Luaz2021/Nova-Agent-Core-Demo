# Plantilla ESCAPARATE EN CAPAS (02/12/2026, Claude: 10/10)

Tienda premium de producto con colección de variantes (sabores, aromas, colores). Sale de una web de prueba
("Cacao & Nieve", bombones de Navidad), inspirada en un reel de referencia y corregida
por el usuario paso a paso (empezó en 4/10 "diseño de IA tapado con imágenes"). Sirve para: chocolatería, bombonería,
perfumería, cosmética, joyería, licores, té, café de especialidad, pastelería de regalo... cualquier producto con
VARIANTES que se puedan fotografiar "explotadas" sobre un color.

El código viene con los textos y datos del ejemplo (Cacao & Nieve), pero SIN sus fotos (solo la textura líquida): recién abierta se ven
huecos hasta que pongas las tuyas (apartado «Medios»). TODO se cambia.
Ábrela con `python -m http.server 8764 --bind 127.0.0.1` en esta carpeta y http://127.0.0.1:8764 (en Windows, doble clic en `ABRIR_WEB.cmd`).

## Los 7 bloques (index.html, en este orden)
1. **Portada carrusel** (`js/portada.js`, `css/portada.css`): cada variante con su color de fondo; el producto RECORTADO
   en capas que flotan por separado (profundidad + ratón), orbes de luz desenfocados, nombre gigante en contorno detrás,
   letras que entran una a una. Cambio de variante = **cortina líquida** (textura `assets/flow/ola_chocolate.webp`
   teñida con el color de la siguiente) que cruza de DERECHA a IZQUIERDA. Flechas, puntos, teclado y deslizar.
2. **Colección por pasos** (`main.js` coleccion): paneles a sangre pegados; cada panel se queda QUIETO un tramo y se
   desliza con INERCIA al siguiente; el titular se desvanece en el cambio y vuelve con el color del panel; el último
   ocupa toda la pantalla y se queda quieto antes de seguir.
3. **Arma tu caja**: configurador de N huecos (sobre verde: contraste con la portada y la tienda).
4. **Objeto que se abre** (caja regalo): cuerpo + tapa FOTOGRAFIADOS (dos fotos, recorte por silueta); al bajar se
   levanta la tapa, sale un haz de luz, halo, rayos, destellos y el producto sale HACIA DELANTE (por encima de todo).
   En escritorio va en dos columnas (texto a la izquierda, objeto a la derecha); la escena se ajusta al alto con `zoom`.
5. **Tienda clara** (el "claro a mitad de página"): recortes sobre crema; al pasar el ratón la tarjeta se tiñe del color
   de la variante y aparece su nombre gigante.
6. **Cierre de temporada** (opcional): árbol SVG que se dibuja y enciende, productos flotando alrededor, marca en dorado
   gigante. Fuera de Navidad, cámbialo por el objeto de la temporada o quítalo.
7. **Pie** con boletín y adornos (piezas recortadas) flotando.

## Qué cambiar
- `js/datos.js`: las variantes (id, nombre, sub, desc, `fondo` = color MEDIDO del borde de su foto, `tinta`, `acento`,
  `foto`) y `PRECIOS`.
- `index.html`: marca, textos de cada sección, contacto (`.example` hasta tener el real), horario (`data-assumed`).
- `css/base.css` `:root`: fuentes (libres de Google: nada de Playfair/Inter/Poppins/Montserrat/DM Sans/Cormorant).
- Bloque 6: quítalo o cámbialo si no es Navidad.

## Medios (receta completa en `herramientas/diseno/GUIA_FLOW.md`, sección 7)
1. Una foto por variante en Flow (16:9): producto "explotado" CENTRADO en la mitad del encuadre, fondo LISO del color de
   la variante, nada recortado. Guárdala en `assets/flow/<id>.webp`.
2. Textura líquida (`assets/flow/ola_chocolate.webp`): seda de chocolate blanco/crema a pantalla completa (sirve la de
   ejemplo; para perfume, seda o agua).
3. Objeto del bloque 4 en DOS fotos (cuerpo sin tapa y tapa sola) sobre el color de esa sección.
4. Recortes (0 puntos):
   `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/diseno/recortar_capas.py" "<web>" medianoche turron ...`
   `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/diseno/recortar_capas.py" "<web>" regalo_cuerpo regalo_tapa --silueta`
5. Mide el color del borde de cada foto y ponlo en `fondo` (si no, se ve el rectángulo).

## Antes de entregar (lo que cazó el usuario)
- Capturas en 1440, ~800 y 390 de ancho y en una pantalla BAJA (850 px de alto): nada cortado ni mezclado.
- La portada en móvil: el producto debajo del texto, nunca encima.
- La cortina y la colección se prueban con la rueda real: suave, nunca a tirones.
- Ctrl+F5 al revisar (la caché enseña la versión vieja).
