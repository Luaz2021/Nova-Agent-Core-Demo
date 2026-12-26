# revelado_mascara · Revelado con máscara (clip-path)

## Qué cuenta
Algo nace pequeño o escondido y se abre con una máscara: una palabra que se descubre de izquierda a derecha, una foto que sube desde abajo, una cortina líquida que cambia de escena, un vídeo que sale de una ranura vertical (demo.html). Enseña que la forma de entrada ya es parte del mensaje.

## Cuándo queda PREMIUM
- Una sola dirección por elemento y direcciones distintas entre elementos (izquierda, arriba, abajo).
- Imagen que además hace zoom-out suave (scale 1.3 a 1) mientras la máscara se abre.
- Duración 1-1,5 s con salida fuerte (`expo.out`, `power4.out`); o scrub si el usuario "abre" con el dedo.
- Texto a los lados que se separa a la vez que se abre la ranura (demo.html).

## Cuándo queda CUTRE
- Todo con la misma dirección y el mismo tiempo; fade-up disfrazado.
- Revelar cosas que ya están en pantalla (el clip se ve como parpadeo).
- Máscara sin `overflow:hidden`/`aspect-ratio` en el contenedor: la imagen salta de tamaño.
- Cortina que tapa texto importante sin cambiar nada detrás.

## Cómo adaptarla (3 sectores)
- Hotel boutique: la foto de la habitación se abre desde una ventana arqueada (`inset(.. round 999px 999px 0 0)`).
- Bodega/cerveza artesana: etiqueta de la botella revelada de abajo arriba y la cortina cambia de añada.
- Estudio de arquitectura: proyecto a pantalla completa abierto desde una rendija fina; el titular se parte a los lados.

## Parámetros clave
| Variable | Valor | Efecto |
|---|---|---|
| `RV.palabra.start/end` (revelado_inset) | `top 68%` / `top 18%` | tramo de scroll en que se abre |
| `RV.foto.dur / ease` | `1.1 / power4.out` | velocidad del revelado "once" |
| `CFG.pillPc / pillMovil` (demo.html) | `inset(25% 46.5% ...)` | forma de la ranura inicial |
| `CFG.pinLen` (demo.html) | `240` | % de pantalla que dura el scroll anclado |
| `CFG.zoom` (demo.html) | `1.5` | escala inicial del vídeo dentro de la máscara |
| `P.amp / P.dur / P.retraso` (cortina) | `3,5 % ancho / 1300 ms / 90 ms` | ondulación, duración, desfase de láminas |

## Recursos que necesita
Un vídeo de 4-8 s en bucle (H.264 1280 px, sin audio, <1 MB) y poster webp; fotos a sangre; para la cortina una textura "ola" (líquido, tela, papel). Prompt Flow: "primer plano de chocolate fundido formando olas suaves, luz cálida lateral, sin objetos, 16:9"; Veo: "granos de café girando en el tambor de un tostador, plano cerrado, luz cálida, bucle perfecto, 4 s".

## Peso y rendimiento
demo.html: ~985 KB (vídeo 744 KB recomprimido de 2,2 MB, webp de 30-90 KB). Coste GPU bajo: clip-path y transform sobre capas compuestas. La cortina poligonal repinta la pantalla entera: limítala a un momento puntual (1,3 s).

## Móvil
La ranura pasa a píldora vertical más ancha y las palabras se separan arriba y abajo (no a los lados). Menos zoom. Sin hover.

## Reduced motion
Sin pin ni Lenis: el héroe es un vídeo en póster con el titular completo y las imágenes aparecen abiertas. `?rm=1` lo fuerza. La cortina se oculta (`display:none`) y el contenido cambia sin transición.

## Fallback
No usa WebGL, así que no hay fallback aparte. Sin JS/GSAP el estado por defecto del CSS ya es la escena completa.
