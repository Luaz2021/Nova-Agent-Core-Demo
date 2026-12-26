# Receta: recortar fotos de producto para webs (13/12/2026)

Script: `recortar_producto.py` (esta carpeta). Tests: `test_recortar_producto.py`.
Probado con las 7 fotos de producto en Windows con GPU NVIDIA. macOS y Linux: sin probar.

## Orden exacto (Nova: síguelo tal cual)
1. **Mira la foto** con `view_file`: ¿opaco o transparente?, ¿el fondo contrasta?, ¿qué color tendrá la web detrás? Con eso elige la fila de la tabla del punto 1.
2. **Recorta** (nunca sobre el original; salida en la carpeta del proyecto):
(`<PY_FOTOS>` = `~/venvs/fotos/Scripts/python.exe` en Windows, `~/venvs/fotos/bin/python` en macOS y Linux, con la ruta completa; en PowerShell, `&` delante)
```
"<PY_FOTOS>" "<NOVA_HOME>/antigravity/herramientas/diseno/recortar_producto.py" "<foto>" --salida "<proyecto>/recortes" --web R,G,B
```
3. **Abre `<nombre>_hoja.png` con `view_file`** y sigue el punto 3. Sin haber mirado la hoja, el recorte NO se usa ni se dice «hecho».
4. Menos de 7: cambia UNA cosa (`--vidrio-caja`, máscara retocada, fondo de web parecido) y repite, 2 intentos como mucho. Si sigue por debajo, dilo y propone repetir la foto; no lo tapes con adornos.
5. **Úsalo en la web:** el PNG (o WebP con alfa) y `filter: drop-shadow()`. La capa `_sombra.png` solo encaja si NO usaste `--recorta`.
6. En la respuesta: tu nota, qué falla y la ruta de la hoja, para que la mire el usuario o Claude.

Si sale con código 3 («solo hay X GB de RAM»): para y dile al usuario que cierre programas. No lo cambies por `recortar.py` ni por un `mix-blend-mode`: dejan halo.
**Otras dos herramientas parecidas:** `recortar_capas.py` separa piezas sueltas de una foto «explotada» de Flow sobre fondo liso (GUIA_FLOW, punto 7); `recortar.py` (isnet) es la antigua: no usar en producto.

## 0. Entorno (una vez por equipo)
rembg no funciona con Python 3.14 (el de `nova_env`): va en un venv aparte con 3.12.
```
uv venv --python 3.12 "<carpeta del usuario>/venvs/fotos"
uv pip install --python "<PY_FOTOS>" rembg "onnxruntime-gpu[cuda,cudnn]==1.26.0" pymatting opencv-python-headless pillow numpy scipy pytest
```
Sin GPU NVIDIA (y siempre en macOS) cambia `onnxruntime-gpu[...]` por `onnxruntime`: va por CPU, más lento y con más RAM.
Si faltan el entorno o el modelo, pide el OK del usuario antes de instalar o descargar nada.
Comprueba la GPU: `python -c "import onnxruntime as o; print(o.get_available_providers())"` tiene que decir `CUDAExecutionProvider`. Si no sale, `onnxruntime` (CPU) está pisando a `onnxruntime-gpu`: quita los dos y reinstala solo el de GPU. **Versión probada: `onnxruntime-gpu` 1.26.0** (23/12): es la última para CUDA 12, y torch es cu128; la 1.32.0 pide CUDA 13. El script carga las DLL de CUDA con `preload_dlls()` y avisa si acaba en CPU. Tests: con `$env:NOVA_PYTHON -m pytest` si ese venv no tiene pytest.
La primera vez baja BiRefNet (~1 GB, a `~\.rembg`). Con GPU tarda ~1 s por foto en sacar la máscara y ~6 s en total con la hoja.
**En un portátil con RTX 5060 tarda más: ~50 s por foto, y hasta 4 min la primera vez** o tras actualizar el driver, porque CUDA compila sus núcleos para esa GPU (medido 23/12: 228, 114, 57 y 46 s). Parece colgado y no lo está: lánzalo en segundo plano y espera a la línea `[ok]`; no lo mates ni lances otro. El script amplía la caché de CUDA a 4 GB para no repetir la compilación.

## 1. Qué herramienta usar

| Caso | Qué hacer |
|---|---|
| Fruta, caja, bote, producto opaco | `recortar_producto.py foto.jpg` (sin opciones). |
| Vaso o botella transparente sobre un fondo que CONTRASTA (azul marino, marrón oscuro) | Añade `--vidrio-caja X0,Y0,X1,Y1` con una caja alrededor del aro o la pared transparente (píxeles de la foto original). `--vidrio` sin caja solo si el mapa verde de la hoja sale limpio. |
| Vaso transparente con producto del MISMO tono que el fondo (rosa sobre rosa, leche sobre crema) | Sin `--vidrio`: el plástico no se distingue del producto. Usar el recorte sobre un fondo de web parecido al de la foto, o repetir la foto en Flow sobre fondo contrastado (negro o croma). |
| Ya sabes el color de fondo de la web | `--web R,G,B`: añade luz de borde hacia ese color y lo pone en la hoja. Sin `--web` no hay luz de borde (sobre otro fondo deja un ribete). |
| Textura o fondo a sangre (sin producto) | La herramienta se niega («textura a sangre»): no se recorta, se usa tal cual. |
| El modelo se come o se deja algo | Retoca la máscara a mano y pásala con `--mascara mascara.png`. |

Opciones útiles: `--recorta` (PNG ajustado al objeto + margen), `--salida carpeta`. Crea `<nombre>.png`, `<nombre>_sombra.png` (capa de sombra para ponerla debajo, o usa `filter: drop-shadow()` en CSS) y `<nombre>_hoja.png`.

## 2. Qué hace por dentro (para no repetir errores ya vistos)
1. **BiRefNet** (rembg `birefnet-general`, MIT) para la máscara. isnet (el de `recortar.py`) dejaba un halo de 6-8 px: no usar para web premium.
2. **Alisado del alfa**: desenfoque de 0,6 px + niveles 0,08-0,92. El *guided filter* de la receta del 12/12 metía motas y engordaba el borde sobre fondo oscuro: descartado.
3. **Descontaminar color** del borde con pymatting (`estimate_foreground_ml`): quita el halo del color del fondo viejo.
4. **Transmisión** (solo con `--vidrio`): BiRefNet mete el plástico transparente como OPACO y con el color del fondo viejo dentro (el aro del vaso sale azul marino sobre una web blanca). El paso busca dentro del objeto los píxeles que se explican como «fondo + un gris» y les da alfa parcial con color gris, como un plástico de verdad. Guardas: solo el objeto principal (no la fruta suelta), solo zonas que tocan el contorno exterior (no los brillos del líquido) y se apaga solo si eso supera el 15 % del producto.
5. **Sombra** en capa aparte. **Luz de borde** solo con `--web`.

## 3. Cómo verificar (OBLIGATORIO antes de usar el PNG)
Abre `<nombre>_hoja.png` y mira, en este orden:
1. **Vista completa** sobre claro, oscuro y el color de la web: ¿falta algún trozo (gotas, hojas, salpicaduras)? ¿Hay fruta gris o desteñida? (Eso es un falso positivo de vidrio.)
2. **Mapa de vidrio** (solo si usaste `--vidrio`): el verde tiene que estar SOLO en el plástico. Verde en fruta, líquido o espuma = falso positivo → repite con `--vidrio-caja` acotando el aro.
3. **Ampliaciones ×4** («bruto» = BiRefNet sin tocar, «final» = resultado): busca halo de color (sobre todo sobre oscuro), escalones de píxel, motas, bordes engordados y agujeros.
4. Puntúa del 1 al 10 y apúntalo. Sé severo: con ribete gris fino en gotas y fruta, o aro moteado, es un 8 como mucho (23/12: Nova puso un 9 a un recorte de 8 porque no vio el ribete). Por debajo de 7, no va a la web: retoca la máscara o repite la foto.
La hoja la mira quien revisa (Claude o el usuario), no solo quien la genera.

## 4. Límites conocidos (13/12)
- **Producto del mismo tono que el fondo** (p1 fresa rosa sobre rosa, p5 coco sobre crema): el plástico transparente no se puede separar por color. En p1, incluso con caja, solo se recupera una media luna del aro, que sobre blanco queda rara. Solución real: foto nueva sobre fondo contrastado, o fondo de web parecido al de la foto.
- **Fotos blandas o pequeñas** (p6, 1600 px): el borde sale correcto pero blando; mejor pedir a Flow 2K o más.
- **Hojas verdes sobre rosa**: queda un ribete rosado finísimo sobre oscuro (se nota solo ampliado).
- Lo que «se ve pegado» no se arregla recortando: sombra de contacto + luz de borde + fondo de la web cercano al de la foto.
