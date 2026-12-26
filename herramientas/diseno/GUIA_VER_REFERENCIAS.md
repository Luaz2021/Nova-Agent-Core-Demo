# GUÍA: VER REFERENCIAS (07/12/2026, Claude)

Úsala cuando haya una web de referencia en vídeo o URL y tengas que diseñar algo con ese nivel. Es el método con el que
Claude clonó tres webs premium (flores «bloom.», ropa «BAGVERSE», zapatillas «STRATA») viendo solo un vídeo, y salieron
de 8,5 a 9 sobre 10 contra el original. Tú no diseñas desde plantillas ni desde memoria: **MIDES una referencia real,
le pones nombre a cada cosa y combinas**.

Datos que necesitas: `datos/glosario_efectos.json` (39 efectos con nombre), `almacen/biblioteca_web/fichas/` (las que
vayas haciendo + `_plantilla.json`), `almacen/biblioteca_web/recetario/` (código hecho de varias técnicas).
Cuando un efecto tenga campo `recetario`, parte del código de esa carpeta en vez de escribirlo de cero.

## Reglas de oro
1. **Un efecto sin nombre del glosario NO se usa** hasta que tenga nombre. Si ves algo nuevo, busca el más parecido en
   `glosario_efectos.json`; si no hay, descríbelo con medidas, añádelo al glosario (id, nombre_es, nombre_en,
   que_es, como_se_reconoce, como_se_hace, ejemplo) y SOLO entonces úsalo.
2. Las medidas salen del vídeo, no de tu memoria. Nada de «parece rápido»: fotogramas y números.
3. Inspirarse no es copiar. Para un cliente, jamás marca, textos ni imágenes de un tercero (sección 8).
4. Los vídeos de Instagram engañan (móvil inclinado, brillo, recortes): las px son aproximadas. Si existe la web real,
   mide sobre ella con Playwright; si no, compara lado a lado con tu resultado (sección 9).

## 1. Ver SIN apuntar (y decir qué se recuerda)
1. Mira el vídeo entero a velocidad normal, 2-3 veces, sin tomar notas. Si no puedes verlo, abre las hojas del paso 2.
2. Escribe 3 líneas, de memoria: ¿qué sensación da? ¿Qué es lo que recuerdas con los ojos cerrados (un efecto, un
   color, un gesto)? ¿Qué parte es la web y cuál es tutorial o ruido?
3. Eso que recuerdas es el **momento firma**. Todo lo demás de la ficha se mide para poder repetirlo.

## 2. Sacar fotogramas (ffmpeg)
Trabaja en una carpeta por referencia dentro de tu scratch, p. ej. `scratch/refs/<id>/` (o en la carpeta
que te dé el usuario). Ajusta el `crop` si el vídeo es un móvil grabando
una pantalla (deja solo la web; prueba con 1 fotograma antes).

**a) Hojas a 2 fps: la secuencia (qué pasa cada segundo).** 16 casillas por hoja = 8 s por hoja, de izquierda a derecha
y de arriba abajo:

    ffmpeg -i ref.mp4 -vf "fps=2,scale=480:-1,tile=4x4" hojas2fps_%02d.jpg

**b) Todos los fotogramas a 30 fps para medir** (cada uno es 1/30 s; empiezan en f_0001):

    ffmpeg -i ref.mp4 -vf "fps=30" fot30/f_%04d.jpg

**c) Hojas 4x4 SEGUIDAS para ver una animación** (16 fotogramas consecutivos desde el N, p. ej. N = 277 = 0,53 s):

    ffmpeg -start_number 277 -i fot30/f_%04d.jpg -frames:v 1 -vf "scale=360:-1,tile=4x4" hoja_f277.jpg

La casilla 1 es f277, la 2 f278... la 16 f292. Anota siempre el número del primer fotograma de la hoja.

**d) Localizar dónde están los cortes.** `herramientas/video/edicion/revisor_video.py` detecta los cortes de escena y
guarda un fotograma en cada uno (informe en texto):

    python herramientas/video/edicion/revisor_video.py ref.mp4 --carpeta diseno/refs/<id>/cortes

Úsalo para saber en qué segundos mirar; para medir, usa los fotogramas a 30 fps. Mira las imágenes de verdad
(`view_file`); no describas un fotograma que no has abierto.

## 3. Leer UN fotograma: siempre en este orden
Rejilla → jerarquía → capas → luz → color → tipografía → ritmo. Si cambias el orden te quedas en el color y la
tipografía y te pierdes la estructura, que es lo que hace «caro» a una web.

| Paso | Qué haces | Qué anotas |
|---|---|---|
| 1. Rejilla | Cuenta columnas y dónde empiezan y acaban (en % del ancho). | Ej.: texto 4-30 %, producto 35-70 %, ficha 84-96 %; cuánto hueco vacío hay. |
| 2. Jerarquía | ¿Qué se ve primero, segundo, tercero? | Ej.: producto, nombre gigante, titular, todo lo pequeño. |
| 3. Capas | Busca solapes: ¿qué pasa por detrás de qué? Si hay solape, hay capas. Cuenta mínimo 4. | Lista de capas de atrás adelante, con nitidez (nítida o borrosa). |
| 4. Luz | ¿De dónde viene? ¿Halo detrás del producto, sombra debajo, viñeteado en las esquinas, fondo más claro en el centro? | Una línea. |
| 5. Color | **Cuentagotas** (hex) en fondo, fondo2 (centro del degradado), texto y acento. Una fila por variante. | Hex medidos, nunca estimados. |
| 6. Tipografía | Serif o sans; fina o negra; recta o cursiva; mayúsculas; tamaño relativo; tracking. | Familia más probable + tamaños (¿hay solo dos escalas?). |
| 7. Ritmo | ¿Cuánto dura cada variante y qué se mueve cuando nadie toca nada? | Segundos + qué está en reposo animado. |

## 4. Medir una animación
1. En las hojas 4x4 seguidas, busca el **primer fotograma** donde algo empieza a moverse (f_ini) y el **último** donde
   ya está quieto (f_fin).
2. `duración (s) = (f_fin - f_ini) / 30`.
   Ejemplo, barrido de seda de ropa: f277 → f280 = 3/30 = **0,10 s**.
3. **La curva** sale de cuánto avanza entre fotogramas:
   - Pasos cada vez MÁS CORTOS (recorre mucho al principio y casi nada al final) = salida suave, ease-out, `expo.out`.
     Úsala en entradas.
   - Pasos cada vez MÁS LARGOS (arranca lento y acaba de golpe) = `power2.in`. Úsala en salidas.
   - Largos en el medio y cortos en los extremos = `power3.inOut`. Úsala en barridos.
   - Pasos iguales = lineal.
4. **Ejemplo, el precio de las zapatillas** (un valor por fotograma desde f11):
   `182,72 → 180,55 → 178,64 → 176,98 → 175,55 → 174,33 → 173,30 → 172,45 → 170,00`.
   Los saltos son 2,17 / 1,91 / 1,66 / 1,43 / 1,22 / 1,03 / 0,85 / 2,45 (el último es el remate): cada vez más cortos =
   ease-out. Y baja de forma continua (no números al azar) = `odometro`. Además empieza ANTES de que se mueva la
   zapatilla: anótalo, es la clave del efecto.
5. Resultado medido en las tres webs: el cambio entero de variante dura **0,3-0,55 s**, no 1 s. Lo que da el lujo no es
   la lentitud sino que el efecto sea físico, muy corto, y lo de alrededor siga moviéndose despacio. Si a ojo te sale
   1 s, has medido mal.

## 5. Decidir «qué es» cada cosa (reglas del informe)
Usa SOLO nombres de `glosario_efectos.json`. Reglas de decisión:

| Si ves... | Es... (id del glosario) |
|---|---|
| Se mueve con el ratón a distinta velocidad que lo de al lado | `parallax_capas` |
| Texto cortado por una línea invisible mientras sube o baja | `mascara_texto` |
| Las líneas o letras entran una detrás de otra | `escalonado` |
| Una forma geométrica perfecta (círculo, diagonal) descubre el color nuevo | `barrido_circular_clip_path` |
| Una banda de tela cruza en diagonal en 3-4 fotogramas | `barrido_tela` |
| Algo cubre media pantalla y debajo cambia todo de golpe | `transicion_tapado` |
| El nuevo entra semitransparente sobre el viejo | `entrada_superpuesta` |
| Muchas piezas iguales volando | `particulas` (en canvas) |
| Un número pasa por valores intermedios | `odometro` |
| Letras enormes y transparentes detrás del producto | `palabra_fantasma` |
| Sube y baja unos px sin que nadie toque nada | `flotacion_reposo` |
| Objetos del mismo tipo, grandes y borrosos junto a otros pequeños y nítidos | `profundidad_campo` |
| La rueda no baja la página y cada gesto es un cambio completo | `un_gesto_una_variante` |

Si no sabes qué es: busca en `como_se_reconoce` del glosario el que más se parece y compara fotograma a fotograma. Si
sigue sin encajar, aplica la regla de oro 1 (ponle nombre antes de usarlo).

## 6. Rellenar la ficha (flujo con `biblioteca_refs.py`)
Una ficha = un archivo (`almacen/biblioteca_web/fichas/<id>.json`). Nunca se edita `_indice.json` a mano.

1. **Crear**: `<PYTHON> "herramientas/diseno/biblioteca_refs.py" nueva <id>` (copia `_plantilla.json` a `fichas/<id>.json`; si ya existe, se niega).
2. **Si aparece un efecto nuevo**: `<PYTHON> "herramientas/diseno/biblioteca_refs.py" efecto-nuevo <id_efecto>` crea `datos/glosario_efectos.d/<id_efecto>.json` sin tocar el glosario base. Rellénalo antes de usarlo.
3. **Rellenar** con lo medido: `rejilla`, `jerarquia`, `capas[]`, `luz`, `paleta.por_variante` (hex medidos), `tipografias`, `efectos[]` (solo ids del glosario efectivo), `tiempos[]` (`efecto`, `f_ini`, `f_fin`, `duracion_s`, `curva`), `momento_firma`, `interaccion[]`.
4. `que_robar` es un principio («el cambio lo tapa algo físico del producto, en 0,10 s»), no una imagen. `que_no_copiar` siempre relleno: marca, textos, imágenes, composición y paleta exactas.
5. `nota_usuario` y `comentario_usuario` los pone el usuario con `biblioteca_refs.py nota <id> <1-10> "comentario"`. Déjalos en `null`.
6. **Validar**: `<PYTHON> "herramientas/diseno/biblioteca_refs.py" validar <id>` (o `validar --todas`). Comprueba campos obligatorios, ids en el glosario efectivo, `duracion_s == (f_fin - f_ini)/30` y recetario.
7. **Regenerar índice**: `<PYTHON> "herramientas/diseno/biblioteca_refs.py" indice` actualiza `fichas/_indice.json` (incluye las webs de `referencias/` en solo lectura).
8. Las fichas son internas (`interna_no_publicar: true`): no se publican ni se enseñan a clientes.

## 7. Sacar reglas comunes (con 2 o más referencias)
1. Pon las fichas en columnas y compara campo a campo: rejilla, nº de variantes, capas, nº de tipografías, `tiempos`,
   efecto de transición, `interaccion`.
2. Lo que **se repite en todas** es una regla fija (ej.: una pantalla, 6 variantes, un color por variante, dos voces
   tipográficas, producto girado y flotando, mínimo 4 capas, tapado de 0,3-0,55 s). Ve a `reglas_fijas[]`.
3. Lo que **cambia según el producto** es el disfraz (letra display, efecto de tapado, objetos flotantes, columna
   derecha, capa extra). Ve a `disfraz{}`. Para otro producto, el efecto de tapado sale **de su mundo**: gotas para
   bebidas, humo para perfume, hojas para té, chispas para tecnología.
4. Con 1 sola referencia no hay reglas, solo hipótesis: márcalas como tales.

## 8. Combinar en algo ORIGINAL
Ante un encargo («web para una marca de café»):
1. Busca las 3-5 fichas más parecidas con el script (incluye las fichas medidas y las webs de `referencias/indice.json`):
   `<PYTHON> "herramientas/diseno/biblioteca_refs.py" buscar --sector "cafe" --tono "editorial" --efecto "palabra_fantasma" --top 5`
   Lee sus reglas fijas, `que_robar` y `que_no_copiar`.
2. Monta la mezcla: **estructura de A** (rejilla, número de variantes, capa extra) + **transición de B adaptada al
   mundo del producto** (café: vapor y granos, no pétalos) + **paleta propia** salida del oficio y del color del
   producto (`gusto_usuario.md` y `METODO_DISENADOR.md` 2.d mandan sobre las tipografías y la paleta).
3. Escribe en una frase qué hereda de cada ficha y qué es nuevo. Si no puedes decir qué es nuevo, no es original.
4. **Nunca** copies marca, nombres, textos, fotos, composición exacta ni paleta de una web de un tercero para un cliente.
   Las fichas dan principios, tiempos y vocabulario; los medios (fotos, vídeos) se generan nuevos (`GUIA_FLOW.md`).
5. Reutiliza el código del `recetario` cuando el efecto lo tenga (`revelado_mascara`, `piezas_flotantes_profundidad`,
   `particulas_producto`, `texto_detras_objeto`, `escena_fija_capitulos`).
6. Siempre: `prefers-reduced-motion`, 390 px con su composición propia, consola limpia (Playwright).

## 9. Juzgar: lado a lado y con nota
1. Captura a 1440 px (y a la pantalla real del usuario, ~1890 px, y a 390 px) cada variante y **a mitad de transición**.
2. Pon tu captura y el fotograma de la referencia (o, si es una mezcla, el de la ficha de la que heredas) lado a lado.
   Recorre los mismos 7 pasos de la sección 3 sobre las dos.
3. Mide tu transición igual que la del original (sección 4). Si la tuya dura más de 0,6 s o es un fundido simple,
   no está bien.
4. Nota de 1 a 10 y **qué falta para el 10** (frases concretas; ej.: «la seda es más nítida que la original», «el cordón
   tapa la puntera en móvil»). Sin «falta para el 10» no hay nota.
5. Corrige y vuelve a comparar. En el reto se hicieron 3 pasadas (maqueta con dibujos → fotos reales y tiempos medidos →
   objetos fotográficos y pulido) y se subió de 7-8 a 8,5-9.
6. La nota del usuario manda: guárdala en `nota_usuario` y su frase en `comentario_usuario`.

## Por qué esto evita la cara de IA
- La cara de IA sale de diseñar **desde plantillas y desde memoria**: hero con titular + dos botones, tres tarjetas, azul
  SaaS, la misma estructura de siempre. Un modelo que no mide nada produce la media de todo lo que ha visto.
- Aquí se diseña desde una referencia real **MEDIDA**: la rejilla en %, el color en hex con cuentagotas, el tiempo
  en fotogramas. Lo medido no es la media: es una decisión concreta de un estudio, y eso es lo que se nota «caro».
- Las listas de prohibiciones (`gusto_usuario.md`, `detector_ia.py`) **solo filtran lo malo; no crean lo bueno**. Una web
  que pasa todos los filtros sigue pudiendo ser genérica. Lo que construye es el vocabulario (el glosario, para pedir
  y repetir con exactitud) y la memoria (las fichas, para combinar).
- El nombre manda: lo que no tiene nombre no se puede medir, comparar ni repetir, así que no se usa.

## Lista de comprobación rápida
- [ ] Anoté de memoria el momento firma antes de abrir hojas (sección 1).
- [ ] Tengo hojas 2 fps y fotogramas a 30 fps con la hoja 4x4 de cada animación (sección 2).
- [ ] Cada fotograma clave leído en el orden rejilla > jerarquía > capas > luz > color > tipografía > ritmo.
- [ ] Cada duración = (f_fin - f_ini)/30 y su curva; ningún «a ojo».
- [ ] Todos los efectos con id del glosario; ninguno inventado sin nombre.
- [ ] Ficha JSON completa (`que_no_copiar` incluido) y mezcla con algo propio.
- [ ] Comparado lado a lado, con nota y «qué falta para el 10».
