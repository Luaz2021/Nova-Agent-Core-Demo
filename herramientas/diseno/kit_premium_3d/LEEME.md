# KIT PREMIUM 3D (28/11/2026)

Sale de la comparativa de la cafetería. La web **Altura** (Claude) sacó 8 en 3D y composición; la de Nova, **Silo Tostadores**, sacó 3 y 4.
**Premium NO es 3D** (05/12): el proceso lo lleva el estudio de diseño (`web.py diseno`, skill `nova-diseno-estudio`). Este kit es CONSULTA para cuando el concepto elegido lleva 3D (Three.js/Blender); si la web tiene 3D, el detector revisa en modo premium.

> **Empieza leyendo `NIVEL_PREMIUM.md`**: es la vara del usuario para "premium" (la web RÖSTWERK desglosada, sus 8 reglas y cómo se hace cada efecto con nuestras herramientas). Este kit es la base técnica; la vara está allí.
> **Y después `TECNICAS_AWWWARDS_01-12.md`** (01/12, ampliado el 24/12): 16 técnicas sacadas de 39 webs premiadas (tema por producto, romper el marco con un recorte, órbita y texto en curva, máscaras de forma, quiz, configurador, producto iluminado como joya, boceto → foto, collage editorial…), con receta, nivel y qué negocio encaja con cada una. Elige 2-4 por web.

## Las 4 leyes (lo que separa premium de plantilla)
1. **El 3D es la pantalla.** `<canvas id="lienzo">` va fijo a sangre (`position:fixed; inset:0`) detrás de todo. Nada de caja, borde ni tarjeta alrededor. El texto va en las esquinas.
2. **La cámara cuenta una historia con el scroll.** Usa 2 o 3 planos, por ejemplo: 3/4 con ambiente → los elementos vuelan hacia el objeto → cenital o detalle. No vale que el objeto solo gire.
3. **Modelo propio, no primitivas.** Se modela en Blender por código (`ejemplo_taza.py`: torno, bmesh, modificadores) o se usa un modelo CC0 (Poly Haven o Sketchfab CC0). Una esfera haciendo de grano no es premium.
4. **Ritmo.** Al menos una sección a sangre y una cifra o palabra gigante (8vw o más). Máximo 3 antetítulos. Nunca la misma maqueta en 3 secciones.

## Paso a paso
`<BLENDER>` = el programa de Blender: en Windows `C:/Program Files/Blender Foundation/Blender 5.2/blender.exe` (con `&` delante en PowerShell),
en macOS `/Applications/Blender.app/Contents/MacOS/Blender`, en Linux `blender`.
```
# 1) Modelo (si no hay uno CC0): copia ejemplo_taza.py, cambia los perfiles del torno y exporta el .glb
"<BLENDER>" --background --python mi_modelo.py -- <carpeta>/assets/3d
# 2) Estudio: render 4K 3/4, vista cenital 4K, video del recorrido 1080p y .glb normalizado
"<BLENDER>" --background --python estudio_blender.py -- <modelo.glb> <carpeta>/assets/3d --nombre taza
# 3) Web: copia escena.js a <carpeta>/js/ y configura el bloque JSON del HTML (ejemplo completo en la cabecera de escena.js)
# 4) Revisa: el detector entra solo en modo premium si ve WebGL
<PYTHON> ../detector_ia.py <carpeta> --premium
```

## Cómo escribirla sin chocar con el límite de 150 líneas (regla del usuario: ahorra tokens de la nube)
El hook bloquea cualquier archivo de web de más de 150 líneas escrito de una vez. No lo esquives apretando el código en líneas largas. Hazlo así:
- **HTML:** monta la web con el ESTUDIO (`<NOVA_HOME>/antigravity/herramientas/estudio_web/estudio.py`). Cada sección va en su archivo `estudio/secciones/<id>.html` (150 líneas como máximo) y `estudio.py montar <carpeta>` las une en `index.html`. Las secciones repetitivas (carta, horarios) las escribe Qwen en local con `estudio.py picar`.
- **CSS:** va en `estudio/estilos/NN_*.css` (o `css/*.css`), un archivo por tema: base, escena, secciones.
- **JS:** `escena.js` del kit NO se reescribe. Se copia tal cual (copiar no cuenta como escribir) y se configura con el bloque JSON. El resto del movimiento (GSAP, Lenis) va en archivos pequeños.

## Trucos aprendidos (fallos reales de Altura)
- **Escala de instancias:** el `.glb` guarda la escala en el NODO. `InstancedMesh` usa solo la geometría, así que hay que aplicar `matrixWorld` a la geometría antes de instanciar. `escena.js` ya lo hace; sin eso, los granos salen gigantes.
- **Nada pegado a la lente:** si un objeto pasa a menos de 1 de la cámara, tapa la pantalla con una mancha borrosa.
- **Materiales procedurales** (ruido o rampa de Blender) no viajan en el `.glb`. Recorta el render cenital 4K como textura y pásala en `"texturas"`.
- **Caché:** el navegador cachea los módulos. Sube `?v=` en `<script src="js/escena.js?v=N">` cada vez que lo cambies.
- **Vídeo de Blender:** su fondo sale más claro que la web. Aplica `filter: brightness(.62) contrast(1.15) sepia(.25)` y un degradado oscuro abajo para que se lea el título.
- **Blender 5.x:** el vídeo necesita `image_settings.media_type = "VIDEO"` antes de `FFMPEG`.
- **Fotos y vídeos:** van por Flow/Veo (`GUIA_FLOW.md`, `generar.py kit`), nunca por subagentes.


> **Producto de lujo (02/12):** reloj, joya, perfume, coche... → `plantilla_capitulos_a_sangre/` (desde el 03/12 la monta `web.py nueva ...` sola para reloj, joya y coche de lujo, o con
> `--molde capitulos`; los medios premium, como el despiece, siguen a mano)
> + las 6 reglas al final de `NIVEL_PREMIUM.md` (estudia las webs de Rolex, Richard Mille y Jacob & Co). Sin 3D: el
> despiece es un vídeo de Veo partido en fotogramas.
>
> **Escaparate de producto con variantes (02/12, 10/10 del usuario):** chocolatería, bombonería, perfumería, cosmética,
> licores, joyería con colección... → `plantilla_escaparate_capas/` (LEEME): carrusel con el producto RECORTADO en capas
> que flotan + cortina líquida lateral, colección por pasos con inercia, configurador, objeto que se abre, tienda clara.
> Recortes con `herramientas/diseno/recortar_capas.py` (0 puntos). Fotos: `GUIA_FLOW.md` sección 7.
