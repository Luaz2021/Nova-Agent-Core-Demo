# Referencias de cafetería que el usuario eligió (28/11/2026): qué sacamos

Las vio Claude fotograma a fotograma. La vara premium completa está en `NIVEL_PREMIUM.md`.

| # | Web (vídeo de TikTok) | Tipo | Lo que hay que robarle |
|---|---|---|---|
| 1 | **POUR / PLAY** (bridgeweb.ca) | Juguetona y cálida | Fondo crema, serif retro ondulada en terracota **gigante detrás del objeto** y un objeto real que actúa en cada paso del ritual: grano → molinillo que se despieza → hervidor vertiendo en la V60 → gotea en la taza ("SIP") → tienda alrededor de la taza. |
| 2 | **Made to move** (elypt) | Cinemática cálida | Vaso negro con una línea dorada sobre caramelo. Al bajar salta la tapa, el café sale en cinta y la **cámara entra en el vaso** hasta un remolino dorado a sangre. |
| 3 | **Aroma · Palermo Soho** (Capa Zero) | Producto + escena | **Mesa cenital fija** (mosaico hidráulico) donde **el producto cambia con el scroll**: flat white → cortado → cold brew → submarino. Serif con la 2.ª palabra en cursiva de color. Fotos propias en **serie coherente** y un prompt con nombres reales. Enseña lo prohibido: portada centrada con foto de stock, "Bienvenidos a…", 3 tarjetas. |
| 4 | **Lounge Coffee** (ayzz) | Marca joven | Precarga con un grano; el grano **se parte y se abre como papel rasgado**. Vasos con la marca impresa, condensada enorme detrás del producto y **fotos-píldora dentro del texto**. |
| 5 | **RÖSTWERK** (docmo.agency) | **Cinemático: la vara del usuario** | La historia del grano por capítulos (RAW. ROASTED. GROUND. POURED.), cada uno un vídeo a sangre con el mismo etalonaje negro y naranja. Letras 3D que se separan y se juntan, explosión de granos, glitch en el producto estrella, cinta de texto, barra de progreso y bolsas y caja con la marca. |
| 6 | **Coffee Meets Creativity** (Daniyal Alam) | **Sereno: "la elegancia de Francia"** | Papel beige y marrón café, serif clásica con la palabra clave en cursiva, una frase partida alrededor de la foto, comida recortada flotando, carta en collage, fichas "COSINESS: 10/10", secciones que suben como hojas y todo lento. |

## Lo que comparten las 6 (las reglas de verdad)
1. **Una sola idea que manda** en toda la web: el viaje del grano, el ritual, el producto que cambia, la calma.
2. **Fotos y vídeos en serie coherente**, con la misma luz, el mismo fondo y el mismo ángulo. Parece una sesión de fotos, no un banco de imágenes.
3. **La tipografía es protagonista**: gigante y detrás del objeto, o elegante con cursiva. Nunca neutra.
4. **El objeto hace algo**: cae, se abre, se despieza, cambia o flota. Girar no basta.
5. **Nada de cajas genéricas.** Nada de portada centrada con foto de stock, de "Bienvenidos a…" ni de 3 tarjetas iguales.
6. **Detalles con intención**: barra de progreso, cinta de texto, etiquetas numeradas, fichas con humor, flecha fina.
7. **La marca existe**: vasos, bolsas, caja y nombre del producto estrella.
8. **Ritmo propio**: rápido y contundente (cinemático) o lento y suave (sereno). Nunca a medias.

## Técnicas que hay que tener en el kit (de más a menos importante)
- [ ] Vídeo de Veo → fotogramas WebP → `<canvas>` ligado al scroll (vale para RÖSTWERK, Made to move y POUR/PLAY).
- [ ] Serie coherente en Flow: un mismo final de prompt para todas las fotos + imagen de referencia; solo cambia el producto (vale para Aroma y Daniyal).
- [ ] Recortar productos (rembg en local) → PNG flotando con sombra suave (vale para Daniyal, RÖSTWERK y POUR/PLAY).
- [ ] Texto gigante detrás del objeto (capas con z-index; el objeto es un PNG o un vídeo con alfa).
- [ ] Escenario fijo + producto que cambia con el scroll (cenital, en arco).
- [ ] Secciones que suben como hojas (`position: sticky` apiladas).
- [ ] Letras 3D que se separan y se juntan (Three.js TextGeometry o CSS 3D por letra).
- [ ] Revelados: palabra por máscara, papel rasgado (SVG `clip-path`) y fotos-píldora dentro del texto.
- [ ] Glitch corto, cinta de texto y barra de progreso.
