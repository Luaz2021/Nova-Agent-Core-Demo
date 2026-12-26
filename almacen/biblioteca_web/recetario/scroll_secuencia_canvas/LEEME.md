# Secuencia de fotogramas en canvas ligada al scroll

## Qué cuenta
Un objeto que se desmonta mientras bajas. El scroll no mueve nada: solo elige el fotograma. Es la técnica «el sitio donde el scroll reproduce un vídeo».

## Cuándo queda PREMIUM
- Producto con fondo oscuro uniforme y buena luz; el fotograma se funde con el fondo de la página (sin rectángulo).
- Fotogramas con inercia (lerp) y fundido entre vecinos; precarga progresiva sin huecos.
- Texto mínimo sobre la secuencia, con paradas claras (ficha de 3 datos).

## Cuándo queda CUTRE
- Saltos entre fotogramas (muy pocos) o scroll pegado sin lerp.
- Precargar 190 imágenes de golpe: pantalla vacía y móvil que se arrastra.
- Fondo del vídeo distinto al de la página: se ve la caja. Texto encima del objeto.
- `cover` que corta el producto en pantallas apaisadas (por eso el original usa `contain` al 94 %).

## Cómo adaptarla
1. Joyería/relojería: despiece de una pulsera o anillo con ficha de quilates y peso.
2. Maquinaria de obrador: una cafetera de palanca que se abre mostrando caldera y grupo.
3. Mobiliario a medida: una silla que se monta pieza a pieza con la ficha de maderas.

## Parámetros clave
| Variable | Valor | Efecto |
|---|---|---|
| `seccion.dataset.fotogramas` | 188 | nº de fotogramas |
| `.secuencia { height }` | 460vh | duración del scroll (más = más lento) |
| `P.suavizado` | 0.16 | lerp del fotograma |
| `P.contain` | 0.94 | tamaño del fotograma dentro del lienzo |
| `P.pasosPrecarga` | [12,6,3,1] | orden de la carga progresiva |
| `P.dprMax` | 2 (1.5 móvil) | resolución del canvas |
| `P.umbralMovil` | 760 | ancho que cambia a la carpeta móvil |

## Recursos que necesita
Un vídeo de 6-8 s del objeto girando o desmontándose, cámara fija, fondo liso, exportado a webp (`ffmpeg -i v.mp4 -vf fps=24,scale=1600:-1 f_%03d.webp`) en dos tamaños. Prompt Flow/Veo: «cámara fija, producto en el centro sobre fondo negro mate, las piezas se separan en el aire una a una, iluminación de estudio, 8 segundos».

## Peso y rendimiento
`demo.html`: 2,6 MB (94 fotogramas 1120x630 q42 = 2,2 MB; móvil 63 de 640x360 = 0,5 MB). El original usa 188 fotogramas de ~79 KB (15 MB): hay que reducir. Coste GPU bajo (2D canvas), CPU medio por la descodificación.

## Móvil
Carpeta propia de fotogramas pequeños y canvas en un recuadro superior con la ficha debajo (composición vertical); el fotograma se ajusta al alto y los laterales se recortan.

## Reduced motion
`demo.html`: sin pin ni Lenis; fotograma clave del despiece y la ficha completa en tres columnas. `?rm=1` lo fuerza.

## Fallback
Sin canvas o si no carga ninguna imagen: la misma versión estática con el fotograma clave. En `codigo/` no hay fallback: añade `<img>` clave.
