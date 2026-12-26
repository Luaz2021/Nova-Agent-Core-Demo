# Piezas flotantes con profundidad (ratón + montaje por scroll)

## Qué cuenta
El producto no está quieto en una foto: está hecho de piezas que flotan a distintas profundidades. Al bajar, se juntan y el producto se «monta» delante de ti.

## Cuándo queda PREMIUM
- Piezas bien recortadas y pocas (6-9), con diferencia clara entre planos: las cercanas, grandes y borrosas; las lejanas, pequeñas y lentas.
- Inercia en el ratón (no pegado) y flotación casi imperceptible en reposo.
- El montaje termina antes que el scroll, y la ficha aparece cuando el producto ya está completo.

## Cuándo queda CUTRE
- Recortes con halo blanco, o piezas todas del mismo tamaño y velocidad (no hay profundidad).
- Parallax exagerado que marea; desenfoque en todo.
- Piezas que tapan el texto. Más de 12 elementos con `filter` en móvil.

## Cómo adaptarla
1. Cosmética: un frasco con hojas, gotas y frutas flotando que se juntan a su alrededor.
2. Cafetería: una taza con granos, vapor recortado y una cucharada de leche que se montan.
3. Joyería: un anillo con sus gemas sueltas y cadenas, que se «engastan» al bajar.

## Parámetros clave
| Variable | Valor | Efecto |
|---|---|---|
| `planos[i].z` | 280 / 40 / -260 | profundidad CSS 3D de cada plano (px) |
| `planos[i].blur` | 2.6 / 0.6 / 1.4 | desenfoque mientras flotan (se quita al montarse) |
| `planos[i].par` | 34 / 16 / 7 | parallax con el ratón (px) |
| `planos[i].ini` / `fin` | 0-0.7, 0.08-0.84, 0.16-1 | tramo del scroll en que se monta cada plano |
| `planos[i].dist` | 0.34 / 0.27 / 0.20 | lo lejos que empiezan (fracción del ancho) |
| `inercia`, `inclinar` | 5, 4 | suavidad del ratón y grados de inclinación |
| `.escena { height }` | 320svh | duración del montaje |
| `DEMO.piezasMovil` | [0,1,2,3,5] | piezas que se conservan en móvil |

## Recursos que necesita
Producto principal recortado y piezas sueltas con alfa, más sus cajas en % sobre un marco 16:9 (el script `recortar_capas.py` de la web original las genera a partir de una foto de «explosión»). Prompt Flow: «tableta de chocolate blanco con pistachos y frambuesas flotando alrededor, fondo liso, ingredientes separados en el aire, fotografía de producto» y recortar las piezas.

## Peso y rendimiento
113 KB (9 webp con alfa). Sin WebGL: solo `transform` y `filter` en 8 elementos; coste GPU bajo. El bucle corre en `gsap.ticker` y se pausa fuera de pantalla.

## Móvil
Sin ratón ni inclinación; 5 piezas en lugar de 8; marco más pequeño y centrado; el texto arriba y la ficha abajo. El montaje por scroll es lo único que hace falta.

## Reduced motion
Todo montado y quieto: sin Lenis, sin pin, sin parpadeo; ficha visible y contador en 8/8. `?rm=1` lo fuerza.

## Fallback
No usa WebGL, así que el fallback es el de reduced motion (producto completo y quieto).
