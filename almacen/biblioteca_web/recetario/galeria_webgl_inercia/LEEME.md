# galeria_webgl_inercia · Galería WebGL arrastrable con inercia

## Qué cuenta
Un catálogo que se maneja como un objeto: se agarra, se lanza, frena solo y se coloca en el elemento más cercano. La cinta es un arco 3D; al ir rápido los planos se curvan y se estiran. El nombre y el precio del activo cambian en DOM (texto real, accesible).

## Cuándo queda PREMIUM
- Muelle con ligero rebote (K=60, C=11), no una curva ease fija: responde igual a un empujón pequeño o a un lanzamiento.
- Arco suave (giro de 0,26 rad por elemento) y activo ligeramente más grande; los lejanos se funden con el fondo.
- Efecto de velocidad medido: se nota y desaparece al parar.
- El texto del activo entra con máscara (clip-path), no con fade.

## Cuándo queda CUTRE
- Inercia lineal que se corta de golpe o que nunca termina de colocarse en un elemento.
- Atrapar la rueda y no dejar bajar la página; o `touch-action: none` en táctil (el usuario no puede hacer scroll vertical).
- Texturas enormes (cada plano a 1376 px) o `pixelRatio` 3 en móvil.
- Deformar tanto que no se reconoce el producto.

## Cómo adaptarla (3 sectores)
- Floristería: ramos en 3:4, nombre de la flor y precio por ramo; fondo del color de la flor activa.
- Joyería: anillos sobre fondo liso, curvatura mínima, ficha con peso y quilates.
- Galería de arte/cerámica: obras en portrait con el título en serif grande y año.

## Parámetros clave (objeto `P` en demo.html)
| Variable | Valor | Efecto |
|---|---|---|
| `K`, `C` | `60`, `11` | rigidez y amortiguación del muelle (C menor = más rebote) |
| `LANZA` | `0.22` s | cuánto lanza la velocidad al soltar antes de ajustar |
| `ARCO_Z / ARCO_Y / ARCO_ROT` | `0.55 / 0.05 / 0.26` | curvatura de la cinta |
| `ESCALA_LEJOS` | `0.86` | tamaño de los no activos |
| `HUECO` | `0.09` | hueco que se ve entre planos; desde el 24/12/2026 no se pisan en los extremos |
| `CURVA` | `0.1` | efecto de la velocidad en curvatura y estiramiento |
| `RUEDA` | `0.0016` | sensibilidad de la rueda |
| `ALTO_PC / ALTO_MOVIL` | `0.66 / 0.62` | alto del plano respecto a la vista |

## Recursos que necesita
Imágenes 3:4 (480x640 webp, ~30-60 KB cada una). Prompt Flow: "bollería sobre papel kraft, luz lateral suave, plano cenital, formato vertical 3:4, sin texto ni marcas".

## Peso y rendimiento
331 KB en total (8 texturas + código); Three.js por CDN (~700 KB sin comprimir). Coste GPU medio-bajo: 8 planos de 20x20 vértices, se renderiza solo cuando el carrusel está en pantalla; `pixelRatio` <= 1,5.

## Móvil
Plano a todo el alto disponible, nombre en una línea grande y precio/nota debajo. Arrastre con pointer events y `touch-action: pan-y` (el gesto vertical sigue moviendo la página). Sin hover.

## Reduced motion
Con `prefers-reduced-motion` o `?rm=1` no se carga WebGL: se muestra la cinta DOM con scroll-snap (mismas piezas, nombre y precio visibles).

## Fallback
Sin WebGL (o `?nowebgl=1`): cinta horizontal en `<ol>` con `scroll-snap-type: x mandatory` dentro de su contenedor; la página no tiene scroll horizontal. También cae ahí si falla la carga de Three.js.
