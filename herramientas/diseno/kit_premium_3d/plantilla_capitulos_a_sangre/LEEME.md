# Plantilla CAPÍTULOS A SANGRE (02/12/2026, Claude)

Web de producto de lujo en capítulos a pantalla completa. Sale de una web de prueba de un reloj (9/10 del usuario). Es el código, sin
los medios: cada cliente pone los suyos.

## Capítulos
1. Portada: el producto empieza en detalle (zoom 1,75) y se aleja al bajar; nombre gigante condensado abajo.
2. "Por dentro": título + ficha numerada de piezas (pantalla propia, nada encima del despiece).
3. Despiece: fotogramas en `<canvas>` ligados al scroll (24 fps, inercia, fundido, contain + bordes fundidos).
4. Manifiesto: dos frases que se encienden palabra a palabra.
5. En claro: el producto sobre gris de estudio (el fondo = gris MEDIDO de la foto).
6. Macros a sangre (una por pantalla), resaltan en el centro.
7. Vídeo de ambiente a sangre (solo se reproduce cuando se ve).
8. En uso (foto + texto en columnas) y cierre con el producto pequeño + botón.

## Medios que hacen falta (carpeta `medios/` y `fotogramas/`)
- `montado_1.webp` producto de frente sobre negro · `estudio_claro.webp` producto sobre gris claro
- `macro_1..3.webp` · `video_agua_1.mp4` (o el ambiente que toque) · `muneca_1.webp` (en uso)
- Despiece: vídeo de Veo (misma cámara al empezar y al acabar, una sola acción) partido con ffmpeg:
  `ffmpeg -i despiece.mp4 -vf "fps=24,scale=1600:-1" -c:v libwebp -quality 80 fotogramas/f_%03d.webp`
  y otra tanda a 900 px en `fotogramas_movil/`. Pon el total en `<body data-fotogramas="...">`.

## Antes de entregar
- Mide el color de los bordes de cada foto/vídeo y ajusta los fondos (regla 2).
- `detector_ia.py <carpeta> --perfil web` → 0 avisos. Película con `pelicula_scroll.py` en PC y móvil.
- Si la marca no es real o no es del cliente: nota "No es una web oficial" y `noindex` (ya vienen puestas).

## Cómo se monta (03/12/2026)
`web.py nueva <carpeta> "<pedido>"` la monta sola si el pedido es reloj, joya o coche de lujo (o con `--molde capitulos`).
El `index.html` lo genera `estilos/capitulos.py` (`render`/`montar`) con textos de muestra de una marca ficticia o los del
cliente (`datos.json` > `capitulos`) y copia `css/`, `js/`, `servir.py` y los `.cmd` desde esta carpeta. Si no hay
`fotogramas/f_*.webp` no sale el capítulo del despiece (el despiece con Veo + ffmpeg sigue siendo a mano). Este
`index.html` es la salida de `render(MUESTRAS["reloj"])`; no lo edites a mano (`python estilos/test_capitulos.py` lo comprueba).

## Verla en tu equipo
Windows: doble clic en `ABRIR_WEB.cmd` (y `CERRAR_WEB.cmd` al acabar). macOS y Linux: `python3 servir.py` en esta carpeta, abre
http://127.0.0.1:8763 y ciérrala con Ctrl+C.
