# texto_detras_objeto · Palabra gigante detrás del objeto, con capas

## Qué cuenta
El producto se ve "dentro" del cartel: la palabra de la marca está detrás del vaso, el hielo pasa delante y detrás, y al bajar la palabra se desplaza mientras el vaso casi no se mueve. Al cambiar de bebida cambian palabra, color y ficha.

## Cuándo queda PREMIUM
- Recorte limpio con alfa y sombra de contacto bajo el objeto.
- Tres velocidades distintas: palabra (media), hielo detrás (lenta), hielo delante (rápida). El objeto solo flota.
- Palabra mucho más grande que el objeto, recortada por los bordes; una en contorno y otra rellena.
- Cambio de objeto con salida y entrada cortas (0,45 s / 0,8 s), nunca dos a la vez.

## Cuándo queda CUTRE
- Recorte con halo o bordes blancos; objeto sin sombra: parece pegado.
- Palabra legible entera sobre el objeto (se pierde el efecto) o con poco contraste contra el fondo.
- Mover el objeto con el scroll: marea. Todo a la misma velocidad: sin profundidad.
- Mezclar CSS `translate` con transformaciones de GSAP: el objeto se descentra (me pasó, ver comentario del código).

## Cómo adaptarla (3 sectores)
- Zapatillas: modelo recortado, nombre del modelo gigante detrás, cambia de color de zapatilla y de fondo.
- Perfumería: frasco, palabra con la nota olfativa y pétalos/ingredientes en capas delante y detrás.
- Bicicletas urbanas: la bici recorre la palabra (la palabra va al revés) y cambia de modelo.

## Parámetros clave
| Variable | Valor | Efecto |
|---|---|---|
| `V.detras` / `V.delante` | `-90` / `-520` px | velocidad del hielo detrás y delante |
| `V.largo` | `420` svh | cuánto scroll dura la escena |
| `BEBIDAS[i].fondo` | colores | fondo de cada objeto |
| `x` de `#palabras` | ancho del track - 80 % | recorrido de la palabra |
| z-index | 0-6 | capas: fondo, palabra, hielo, sombra, objeto, hielo, ficha |

## Recursos que necesita
Objeto recortado PNG/webp con alfa (misma altura y base), 2-3 elementos sueltos (hielo, granos, hojas) en SVG o recortes. Prompt Flow: "vaso de cold brew con hielo, fondo blanco liso, luz de estudio frontal, sin logos, recorte limpio".

## Peso y rendimiento
~95 KB de imágenes + 3 CDN. Coste bajo (solo transform/opacity). El drop-shadow en el objeto es lo más caro: en móvil de gama baja, cámbialo por la sombra de contacto.

## Móvil
Objeto al 58 % del alto, palabra a 62 vw, ficha abajo a todo el ancho, hielo reducido. Sin efectos de ratón.

## Reduced motion
Sin pin ni Lenis: se ve la primera escena completa (vaso, palabra, ficha). `?rm=1` lo fuerza.

## Fallback
No usa WebGL, no hace falta.
