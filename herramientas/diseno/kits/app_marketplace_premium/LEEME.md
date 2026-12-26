# Kit "Marketplace premium" para apps Flet (03/12/2026, Claude)

Para apps de **compraventa / segunda mano / marketplace** (tipo Wallapop o Vinted) hechas con **Python + Flet**, cuando
el usuario quiere que se vean **premium, de marca, "con aires de Nike"** y no como un tablón de anuncios.
«Plaza» es una app inventada para la muestra. Probado con Flet 0.28.3.

Base: la investigación de `herramientas/diseno/REFERENCIAS_ECOMMERCE.md` (medidas reales de Nike, On y Arc'teryx).
Se copian principios, nunca marcas ni logos.

```
app_marketplace_premium/
├── LEEME.md        este archivo: la especificación (manda sobre el código si no coinciden)
├── tema.py         tokens (colores claro/oscuro, letras, medidas) + aplicar_tema(page)
├── componentes.py  piezas listas: botones, chips, buscador, tarjeta, barra de compra, navegación...
├── demo.py         pantallas de muestra (móvil y escritorio) con datos falsos: flet run demo.py (o python demo.py)
├── fuentes/        Barlow Condensed + Hanken Grotesk (TTF, licencia OFL incluida)
└── test_kit_escritorio.py  pruebas sin ventana: python -m unittest test_kit_escritorio
```

-------------------------------------------------------------------------------------------------------------------
## 1. La idea en una frase
**"La foto manda; lo que se toca es redondo y lo que se mira es recto."** Blanco cálido, negro casi puro, UN acento
que casi no se ve, precios condensados y grandes como un dorsal.

## 2. Colores (tokens)

| Token | Claro | Oscuro | Para qué |
|---|---|---|---|
| `fondo` | `#FAFAF8` | `#0D0D0C` | fondo de pantalla (blanco cálido, nunca #FFF puro ni beige) |
| `superficie` | `#FFFFFF` | `#161615` | hojas, barra inferior, barra de compra |
| `foto` | `#F1F0EC` | `#1E1E1C` | fondo detrás de cada foto y del buscador |
| `tinta` | `#111111` | `#F5F4F0` | texto principal y botón principal |
| `tinta_suave` | `#6E6E6A` | `#9C9A94` | texto secundario, iconos apagados |
| `linea` | `#E6E4DF` | `#2A2927` | separadores de 1 px y bordes |
| `acento` | `#FF5A1F` | `#FF6A33` | SOLO: precio rebajado, "Reservado", punto de aviso, corazón activo |
| `sobre_tinta` | `#FFFFFF` | `#0D0D0C` | texto sobre el botón principal |

Prohibido: el turquesa de Wallapop, degradados, sombras gordas, verde/rojo de "estado" en cajitas de colores
(el estado va como etiqueta en mayúsculas, ver 4). El acento nunca en botones grandes.

## 3. Letras

| Estilo | Fuente | Tamaño / peso | Uso |
|---|---|---|---|
| `precio_xl` | Barlow Condensed | 44 / 700, tracking 0 | precio en la ficha |
| `titular` | Barlow Condensed | 34 / 700, MAYÚSCULAS, altura 0.95 | cabecera de pantalla ("CERCA DE TI") |
| `seccion` | Barlow Condensed | 22 / 700, MAYÚSCULAS | título de sección ("NOVEDADES") |
| `precio` | Barlow Condensed | 22 / 700 | precio en la tarjeta |
| `cuerpo` | Hanken Grotesk | 15 / 400, altura 1.45 | descripciones, chat |
| `titulo` | Hanken Grotesk | 14 / 500 | título del anuncio en la tarjeta (1 línea) |
| `titulo_ficha` | Hanken Grotesk | 18 / 500 | título en la ficha |
| `etiqueta` | Hanken Grotesk | 11 / 600, MAYÚSCULAS, letter-spacing 1.2 | estado, ubicación, metadatos ("COMO NUEVO · MADRID") |
| `boton` | Hanken Grotesk | 15 / 600 | texto de botones |

Dos familias y ya. Nada de Inter, Poppins, Montserrat, DM Sans (vetadas por cliché).

## 4. Formas (la regla)
- **Se toca = pastilla** (`ft.StadiumBorder()`): botones, chips de categoría, buscador, interruptores, barra de compra.
- **Se mira = recto** (radio 0): fotos, tarjetas, galería, hojas de detalle.
- **Personas = círculo**: avatares, botón central "+" de la barra, botón de favorito sobre la foto.
- Separación con **líneas de 1 px** (`linea`). Sin `ft.Card`, sin `elevation`, sin sombras.
- Estados del anuncio como **etiqueta** (texto en mayúsculas, ver 3), no como cajita de color. Solo "RESERVADO" lleva
  `acento`; "VENDIDO" pone la foto en gris al 50 % con la etiqueta encima en `tinta`.

## 5. Medidas
- Espaciado: 4, 8, 12, 16, 24, 32, 48. Márgenes laterales de pantalla: **16**.
- Botón principal: **56 de alto**, ancho completo, `tinta` con texto `sobre_tinta`. Secundario: igual, fondo
  transparente y borde 1 px `tinta`.
- Chip: 36 de alto, padding 16 horizontal. Elegido: fondo `tinta`, texto `sobre_tinta`. Sin elegir: borde 1 px `linea`.
- Buscador: 48 de alto, pastilla con fondo `foto`, icono de lupa a la izquierda, sin borde.
- Rejilla de anuncios: **2 columnas, 2 px de separación**, foto en proporción **4:5**, texto con padding 10/12.
- Barra inferior: 64 de alto + zona segura; 4 iconos de línea (24) y un **"+" central en círculo negro de 52**.
- Favorito sobre la foto: círculo de 32 blanco al 90 % con corazón de línea (activo: relleno `acento`).
- Iconos: SIEMPRE las variantes `_OUTLINED` / `_ROUNDED` de línea; nunca mezclar con rellenos salvo el activo.

## 6. Pantallas

1. **Inicio**: arriba a la izquierda la marca en `titular` pequeño (24) y a la derecha campana y avatar. Debajo,
   el **buscador** (pastilla). Fila de **chips** de categoría que se desliza en horizontal ("Todo" elegido).
   Titular de sección `CERCA DE TI` + "Ver todo" en `etiqueta` a la derecha. **Rejilla** 2 columnas a sangre (sin
   márgenes laterales, 2 px entre fotos). Bajo cada foto: precio (`precio`), título (`titulo`, 1 línea) y
   `etiqueta` con estado · ciudad en `tinta_suave`.
2. **Ficha**: foto a todo lo ancho (4:5) con flecha atrás y favorito en círculos blancos arriba y contador "1/6"
   abajo a la derecha. Debajo, con margen 16: `precio_xl`, `titulo_ficha`, `etiqueta` (estado · ciudad · hace 2 h).
   Línea. **Fila de vendedor**: avatar 44, nombre en 15/600, "★ 4,9 · 32 ventas · responde en 1 h" en
   `tinta_suave`, flecha. Línea. Descripción en `cuerpo`. **Ficha técnica** en filas con línea de 1 px
   (Estado / Categoría / Marca / Talla / Ubicación): etiqueta a la izquierda, valor a la derecha. **Barra de compra
   fija abajo** (`superficie`, línea superior de 1 px): "Chat" secundario + "Comprar" principal, mitad y mitad.
3. **Publicar**: barra de progreso fina (2 px) arriba en `tinta` sobre `linea`, paso "1 / 4" en `etiqueta`,
   titular "FOTOS" / "QUÉ VENDES" / "PRECIO" / "REVISA". En fotos: rejilla 3 columnas de huecos cuadrados con
   borde 1 px `linea` y un "+" fino; el primero dice "PORTADA". En precio: número enorme (`precio_xl` a 64) centrado
   con "€". Botón "Continuar" principal abajo.
4. **Mensajes / chat**: arriba, el anuncio fijado (miniatura cuadrada 48, título, precio). Burbujas: las mías en
   `tinta` con texto `sobre_tinta`, las del otro en `foto`; radio 20 (son "personas": redondas), máx. 78 % del
   ancho. Campo de texto en pastilla con botón de enviar en círculo `tinta`.
5. **Perfil**: avatar 72, nombre en `titular` (28), "★ 4,9 · Madrid · en Plaza desde 2025" en `tinta_suave`, fila de
   3 cifras (en venta / vendidos / opiniones) separadas por líneas verticales de 1 px, interruptor en pastillas
   "En venta | Vendidos" y la misma rejilla de inicio.

## 6b. Escritorio y web ancha (≥ 760 px) y roles: OBLIGATORIO
La demo y las capturas son de móvil (390). **En escritorio no se estira el móvil: cambia la estructura.**
- **Cabecera** en lugar de la barra inferior, con línea inferior de 1 px y contenido centrado a un **máximo de 1200**:
  marca a la izquierda; enlaces de texto en `boton` 14 en el centro; acciones a la derecha. Nada de barra inferior ni
  "+" flotante.
  - **Invitado**: solo la cesta (si el negocio la tiene) y "Entrar" (pastilla). Sin Guardados, Mensajes, Compras,
    campana ni avatar.
  - **Registrado**: Guardados, Mensajes, Compras y Mis anuncios, más la campana, "Subir" (pastilla `tinta`) y el
    avatar. "Explorar" sobra porque es el logo.
- **Rejilla**: 4 columnas a partir de 1024 y 3 entre 760 y 1023, con 2 px de separación, dentro del ancho máximo.
  Nunca 2 columnas gigantes a 1440.
- **Chips**: la fila deslizable lleva **flechas en círculo de 36** a la derecha (borde `linea`, chevron 20 en
  `tinta`). Usa `scroll_to(delta=±300)` con `auto_scroll=False` y oculta cada flecha en su extremo con `on_scroll`.
  En móvil no hay flechas.
- **Ficha**: foto a la izquierda (60 %, 4:5, recta) e info a la derecha (40 %), con las mismas piezas (`precio_xl`,
  `fila_vendedor`, `fila_dato`). Chat y Comprar van bajo el precio, a ancho natural, y no fijos abajo.
- **Publicar, acceso y mensajes**: columna centrada de 560 como máximo; el resto del fondo, `fondo`.
- **Comprobar siempre**: capturas a 390 y 1440 como invitado y como registrado
  (`herramientas/diseno/revisar_interfaz.py`, ver `GUIA_UX_UI_QA.md` sección 0).

**En el kit** (`componentes.py`, bloque final): `es_escritorio`, `cabecera_escritorio`, `rejilla_escritorio`,
`fila_chips_escritorio`, `botones_compra` y `centrado`. `demo.py` elige la estructura según `page.width` y la rehace en
`page.on_resized`; `--invitado` enseña la cabecera sin sesión. La cabecera lleva además el buscador, y por debajo de
1100 px los enlaces del registrado pasan a una segunda línea.

## 7. Movimiento (poco y bueno)
- Pulsar botón: escala 0.97 en 120 ms (`animate_scale`). Cambio de chip: 180 ms.
- Entrar en ficha: la foto aparece con opacidad 0→1 en 220 ms. Nada de rebotes ni carruseles automáticos.

## 8. Cómo usarlo en un proyecto
1. Copia `tema.py`, `componentes.py` y `fuentes/` al proyecto (p. ej. `src/estilo/` y `src/assets/fuentes/`).
2. En `main`: `aplicar_tema(page)` (carga fuentes, tema de Material y colores). Si el proyecto tenía colores en un
   `config.py`, se sustituyen por los tokens (no dejar los dos sistemas vivos).
3. Cambia pantalla a pantalla usando las piezas de `componentes.py`; la lógica (Firebase, servicios) NO se toca.
4. Abre `demo.py` al lado para comparar; capturas a 390 x 844 de cada pantalla antes de decir que está.

Juez: si una pantalla tiene una sombra, una esquina redondeada en una foto, un color fuera de la tabla 2 o una
tercera fuente, no está terminada.

## 9. Trampas conocidas
- Flet 0.28.3 en modo web con un fastapi reciente falla (`TypeError ... openapi_prefix`): fija `fastapi<0.110`.
- En 0.28 no hay `on_tap_cancel`: si arrastras el dedo fuera del botón, la escala 0.97 puede quedarse; el botón sigue funcionando.
- Las fotos de la demo son de picsum (paisajes al azar): en el proyecto van las fotos reales de cada anuncio.
