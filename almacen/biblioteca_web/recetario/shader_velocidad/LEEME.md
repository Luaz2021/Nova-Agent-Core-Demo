# Distorsión de imagen por velocidad de scroll (shader)

## Qué cuenta
La imagen reacciona a CÓMO haces scroll, no a dónde estás. Con scroll lento todo está quieto; con un golpe de rueda el cristal se curva, se estira y los canales se separan. Es una sensación física de peso.

## Cuándo queda PREMIUM
- En reposo la imagen sale 100 % limpia (uVel = 0): se puede leer la carta.
- Velocidad suavizada con lerp: sube rápido, baja con inercia, sin parpadeo.
- Pocas imágenes grandes con buena luz y un reparto asimétrico; texto fuera de los planos.

## Cuándo queda CUTRE
- Distorsión permanente o demasiado fuerte (el RGB al máximo parece un glitch barato).
- Planos desincronizados del DOM al hacer scroll (leer `getBoundingClientRect` DESPUÉS de `lenis.raf`, en el mismo ticker).
- Texto dentro de la distorsión, o 20 imágenes pesadas.

## Cómo adaptarla
1. Galería de fotografía: columna de retratos con pie de foto; la separación RGB se baja a 0.01.
2. Tienda de moda: fichas de prendas que se curvan al bajar el catálogo.
3. Restaurante: platos del menú de degustación, una distorsión más suave (curva 0.3).

## Parámetros clave
| Variable (CONFIG) | Valor | Efecto |
|---|---|---|
| `velDiv` | 40 | px/frame de scroll que dan distorsión máxima |
| `lerpVel` | 0.09 | suavizado de la velocidad |
| `curva` | 0.55 | cuánto se adelanta el centro (curvatura) |
| `estirar` | 0.10 | estiramiento vertical |
| `separaRGB` | 0.02 | separación de canales |
| `dprMax` | 1.5 | resolución; 1 en CPU de 4 hilos o menos |
| `skewGrados` | 7 | inclinación del fallback DOM |

## Recursos que necesita
Imágenes verticales u horizontales con subjeto claro y fondo oscuro. OGL 1.0.11 (CDN). Prompt Flow: «café servido en vaso de cristal sobre mesa de madera oscura, humo, luz cálida lateral, fondo negro, fotografía de producto 4:5».

## Peso y rendimiento
208 KB en total (5 webp). Coste GPU medio: 5 planos de 24x24 segmentos, un shader de 3 lecturas de textura. El render se pausa cuando la columna no está en pantalla y solo corre dentro de `gsap.ticker`. Móvil: dpr ≤ 1.5, mismas imágenes.

## Móvil
Columna de planos a 74-86 % de ancho alternando lado, ficha debajo de cada uno. En táctil la velocidad se calcula con la diferencia de scroll por frame (lenis no sincroniza el táctil).

## Reduced motion
Sin Lenis ni WebGL: imágenes DOM quietas, sin distorsión, sin el contador de velocidad. `?rm=1` lo fuerza.

## Fallback
Sin WebGL o `?nowebgl=1`: las imágenes DOM con `skewY` proporcional a la velocidad (GSAP `quickSetter`). Misma maquetación.
