# Letras 3D que se rompen con el scroll (letras cinéticas)

## Qué cuenta
La marca no se «anima»: existe como objeto y al bajar se rompe. Cada letra tiene su propia trayectoria y giro; el contraluz de color da vida.

## Cuándo queda PREMIUM
- Palabra corta (3-7 letras), fondo liso y un solo color de luz.
- Reposo limpio con una oscilación mínima (±0,06) y ratón sutil; la rotura solo ocurre con el scroll.
- Después de romperse, la siguiente sección arranca limpia, sin competir.

## Cuándo queda CUTRE
- Letras que vuelan HACIA la cámara y una tapa la pantalla (ya corregido: se alejan).
- Fuente helvetiker por defecto si la marca tiene tipografía propia: convierte la tuya.
- Frases largas en 3D, o demasiados materiales/reflejos.

## Cómo adaptarla
1. Estudio de arquitectura: el nombre se rompe y deja sitio al manifiesto (la demo).
2. Tostador de café: letras crema con contraluz naranja sobre vídeo del tambor (el original).
3. Tienda de muebles: el nombre en madera (cambia `colorLetra` y el contraluz) que se descompone en listones.

## Parámetros clave
| Variable | Valor | Efecto |
|---|---|---|
| `texto` | 'VANO' | la palabra |
| `tam`, `profundidad`, `separacion` | 2.4, 0.9, 0.28 | tamaño, grosor, hueco entre letras |
| `colorLetra`, `colorContraluz`, `intensidadContraluz` | tiza, rojo, 260 | look del material y la luz |
| `.portada { height }` | 230vh | lo lento que se rompe |
| `m.userData.fin` (en el código) | x,y,z,rx,ry,rz | destino de cada letra |
| `dprMax` | 1.5 (1.25 móvil) | resolución |

## Recursos que necesita
Una fuente en formato typeface.json (`three/examples/fonts` o facetype.js desde un TTF). Ninguna imagen. Si se quiere fondo de vídeo (como el original): Flow/Veo «primer plano de granos de café tostándose en un tambor, luz cálida, cámara fija, 6 s, bucle».

## Peso y rendimiento
`demo.html` + módulo: 13 KB (Three y la fuente salen del CDN, ~600 KB). GPU medio-bajo: 4 mallas con bisel y un PMREM de RoomEnvironment. En móvil: pixel ratio 1.25, sin ratón.

## Móvil
Misma palabra con la cámara más lejos para que quepa; el pie se apila en columna; sin seguimiento de ratón.

## Reduced motion
Sin Lenis ni rotura: las letras se pintan una vez, juntas y quietas; el contador muestra directamente la cifra final. `?rm=1` lo fuerza.

## Fallback
Sin WebGL o con `?nowebgl=1`: palabra gigante en DOM (Clash Display) con subrayado rojo; el resto de la página es idéntico.
