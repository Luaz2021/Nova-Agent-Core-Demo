# particulas_producto · Partículas que representan el producto (harina, hogaza y brasas)

## Qué cuenta
Un campo de chispas que sube por toda la página y se acelera cuando el usuario baja rápido: la marca "arde" y el scroll es el fuelle.

## Cuándo queda PREMIUM
- Pocas partículas (40-90), de tamaños muy distintos, con halo suave y fusión `screen`: se ven como luz, no como puntos.
- La velocidad del scroll las empuja y vuelven a la calma sola (amortiguación 0,92).
- Color coherente con el producto (brasa sobre fondo carbón) y contraste de texto intacto.

## Cuándo queda CUTRE
- Cientos de puntos del mismo tamaño y velocidad, o con colores arcoíris.
- Partículas que tapan el texto o el botón (pon `pointer-events:none` y baja opacidad cerca del texto).
- Canvas a devicePixelRatio 3 en móvil: frena el scroll.
- Un `requestAnimationFrame` propio además del de Lenis: dos relojes y tirones.

## Cómo adaptarla (3 sectores)
- Panadería de leña: harina blanca que cae lentamente (invierte el signo de `s.y`) y brasas bajo el horno.
- Spa/termas: vapor y gotas finas azuladas que suben despacio, sin empuje de scroll.
- Estudio de música/club: polvo de luz con color de neón y empuje alto con el scroll.

## Parámetros clave
De `demo.html`: `N_PC` / `N_MOVIL` (con menos de 20 000 en PC la hogaza se ve floja), `TAM` 2,3 px, `TIEMBLO`, `GIRO` y `COLORES`. De `codigo/brasas_canvas.html`:

| Variable | Valor | Efecto |
|---|---|---|
| `B.N_PC` / `B.N_MOVIL` | `90` / `40` | nº de chispas |
| `B.VEL` | `[0.4, 1.4]` | velocidad base y rango (px/frame) |
| `B.RADIO` / `B.HALO` | `[0.6, 2.2]` / `4` | tamaño del núcleo y del halo |
| `B.COLOR_NUCLEO/BORDE` | `255,170,80` / `255,106,26` | color de la brasa |
| `B.EMPUJE` / `EMPUJE_MAX` | `0.15` / `6` | efecto de la velocidad del scroll |
| `B.AMORTIGUA` | `0.92` | cuánto tarda en calmarse |

## Recursos que necesita
Ninguno: todo es código. Si prefieres una silueta real, un recorte PNG con alfa de la pieza. Prompt Flow: "hogaza de pan de leña recortada sobre fondo blanco liso, vista cenital, sin marca".

## Peso y rendimiento
~4 KB de código. Coste bajo: canvas 2D con gradientes, ~90 arcos por frame. En móvil 40 partículas y pixelRatio <= 1,5. Pausa si la pestaña está oculta.

## Móvil
40 chispas, sin efectos de ratón; la empuja el scroll táctil igual.

## Reduced motion
En la demo queda la hogaza de puntos, quieta. En `brasas_canvas.html` el canvas se elimina. `?rm=1` lo fuerza.

## Fallback
La demo sin WebGL (o `?nowebgl=1`) pinta la hogaza quieta en canvas 2D. Las brasas sueltas en canvas 2D funcionan sin WebGL; si no hay canvas, no se ve nada (es decoración pura).
