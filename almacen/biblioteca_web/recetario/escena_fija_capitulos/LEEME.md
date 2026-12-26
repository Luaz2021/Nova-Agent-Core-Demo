# Escena fija con capítulos (cambio real de contenido)

## Qué cuenta
Una sola pantalla que se queda quieta mientras el contenido cambia de verdad, como pasar capítulos de un libro: pieza, nombre, precio, horario y color.

## Cuándo queda PREMIUM
- Cada capítulo con su propio color pleno y contraste cuidado; la pieza recortada sobre una forma base.
- Entrada y salida distintas (pieza sube/baja, nombre por máscara) y cortar en seco lo pendiente.
- Datos concretos (precio, hora de horno). Barra de progreso numerada.

## Cuándo queda CUTRE
- Capítulos que se solapan al bajar rápido (por eso `killTweensOf`).
- Sólo cambia la foto y el resto es igual. Fundido de opacidad genérico en todo.
- Colores que se parecen entre capítulos; texto claro sobre fondo claro.

## Cómo adaptarla
1. Tostador de café: cuatro orígenes con sus tuestes y precio por bolsa.
2. Concesionario de bicicletas: cuatro modelos con peso, precio y color de cuadro como fondo.
3. Bodega: cuatro vinos con añada, precio y horario de cata.

## Parámetros clave
| Variable | Valor | Efecto |
|---|---|---|
| `.escena { height }` | 480svh (400 móvil) | duración total del pin |
| `--bg` / `--fg` en cada `.cap` | inline | color de fondo y texto del capítulo |
| `duracionFondo` | 0.8 | transición del color |
| `entrada` / `salida` | 0.9 / 0.4 | tiempos de cambio |
| `alCambiar(i)` | callback | engancha otras cosas al capítulo activo |

## Recursos que necesita
Una pieza recortada con fondo transparente por capítulo (webp con alfa). Prompt Flow: «éclair de pistacho, vista cenital ligera, fondo blanco liso, luz de estudio suave, sin sombra dura» y recortar.

## Peso y rendimiento
200 KB (4 webp con alfa). Sin WebGL; coste bajo (transform y opacidad). El pin es CSS sticky: sin saltos.

## Móvil
El pin se mantiene (400svh); la composición pasa a vertical: pieza en un disco arriba (46svh) y texto abajo; la barra de progreso queda solo con números.

## Reduced motion
Sin JS: cuatro bloques apilados de al menos una pantalla, cada uno con su color, sin barra. `?rm=1` lo fuerza.

## Fallback
No hay WebGL. Sin JS el marcado ya contiene los cuatro capítulos con su contenido, así que apila igual que en reduced motion si añades la clase `rm`.
