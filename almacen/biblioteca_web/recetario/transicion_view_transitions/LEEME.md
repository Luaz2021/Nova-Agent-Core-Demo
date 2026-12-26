# transicion_view_transitions · Transición lista -> detalle con View Transitions

## Qué cuenta
Al pulsar una bebida, su foto y su placa de color viajan hasta convertirse en la vista de detalle mientras el resto se funde y el texto entra escalonado. Volver hace el viaje a la inversa. Es una navegación que se siente continua aunque cambie toda la pantalla.

## Cuándo queda PREMIUM
- Solo viajan 2 cosas (imagen y placa) y con curva fuerte (`cubic-bezier(.76,0,.24,1)`, 0,85 s). El resto, fundido corto.
- El elemento compartido es el MISMO (misma imagen), no dos parecidos.
- Foco gestionado (título del detalle; al volver, la pieza de la lista), Esc y botón Atrás del navegador funcionan.
- Fallback con Flip que hace casi lo mismo.

## Cuándo queda CUTRE
- Nombrar muchos elementos: parpadeos y recortes. Texto con nombre propio en tamaños distintos: se deforma.
- Dos elementos con el mismo `view-transition-name` a la vez: la transición se cancela sin avisar (el navegador la salta).
- Olvidar `object-fit` en `::view-transition-old/new` de la placa: se estira o se corta.
- No restaurar el scroll al volver: la lista salta.
- Transición larga en cada clic: cansa; 0,6-0,9 s.

## Cómo adaptarla (3 sectores)
- Cerámica/menaje: pieza -> ficha con medidas, la placa es el color del esmalte.
- Inmobiliaria: foto de la vivienda en la lista -> galería a pantalla completa.
- Librería: portada del libro viaja a la página del libro con sinopsis y precio.

## Parámetros clave
| Variable | Valor | Efecto |
|---|---|---|
| `--dur` (CSS) | `.85s` | duración del viaje |
| `--curva` (CSS) | `cubic-bezier(.76,0,.24,1)` | easing del viaje |
| `PIEZAS` (JS) | 5 objetos | datos de cada pieza (id, nombre, precio, imagen, specs) |
| `FORZAR_FLIP` (`?novt=1`) | false | prueba el fallback con GSAP Flip |
| `.ent` `--i` y `animation-delay` | `70 ms` por elemento | entrada escalonada del texto |
| `?detalle=N` | 1 a 5 | abre el detalle de la pieza N al cargar (para capturas) |

## Recursos que necesita
Una imagen recortada (PNG/webp con alfa) por pieza, mismo encuadre vertical. Prompt Flow: "taza de cerámica artesanal esmaltada en verde menta, recortada sobre fondo blanco liso, luz suave lateral, sin logos".

## Peso y rendimiento
156 KB (5 webp + HTML). Coste bajo: la API anima instantáneas en la GPU. Evitar sombras `filter` enormes en la imagen compartida.

## Móvil
La rejilla de 5 columnas pasa a lista de filas (miniatura + nombre + precio); el detalle apila texto y foto. Sin hover.

## Reduced motion
Con `prefers-reduced-motion` (o `?rm=1`) el cambio de vista es instantáneo, sin Flip ni View Transition; el texto del detalle aparece sin animar.

## Fallback
Sin `document.startViewTransition`: se carga GSAP Flip en caliente (`https://cdn.jsdelivr.net/npm/gsap@3.13.0/dist/Flip.min.js`) y se anima la misma imagen y placa; si falla la carga, corte limpio.

## Nota sobre capturar.py
`capturar.py` NO hace clic: sus capturas `pc_*`, `movil_*`, `rm_*` muestran solo la lista. Para ver el detalle: `demo.html?detalle=1` (o 2-5). La transición a medias se captura aparte con Playwright.
