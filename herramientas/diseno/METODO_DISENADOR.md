# MÉTODO DEL DISEÑADOR para Nova (06/12/2026)

Se lee y se CONTESTA POR ESCRITO antes de tocar código. No es una checklist: cada pregunta obliga a decidir y a
justificar. Una respuesta vacía, genérica o que valga para cualquier otra web cuenta como no respondida.

Encaja con `herramientas/diseno/estudio_diseno.py` (pasos: idea, referencias, conceptos, eleccion, direccion_arte,
lista_planos, momento_firma, construir, critica, valoracion). Cada pregunta dice en qué archivo de `<proyecto>/diseno/`
se contesta. Este documento no sustituye al script: es el criterio con el que se rellenan sus archivos.

## Índice
- 0. Para qué sirve y la regla de oro
- 1. Los 4 niveles (definición única)
- 2. Las preguntas del diseñador (a-h)
- 3. Conceptos que se ven (láminas)
- 4. Autocrítica de director de arte
- 5. Entrega al usuario
- Fuentes

---

## 0. Para qué sirve y la regla de oro

**Por qué existe.** Las webs de Nova salen con cara de IA: plantilla conocida, tipografía de catálogo, colores
elegidos a ojo (en la web de prueba del cortador salió un azul que no casaba con nada y nadie sabía por qué estaba ahí). Lo que
delata a una web de IA no es la técnica. Es la falta de decisiones propias: el modelo repite el patrón más común.

**La situación real.**
- Se parte SIEMPRE sin material del cliente. No hay fotos ni vídeos reales.
- Todo el material visual lo genera Nova con IA en Google Flow (`herramientas/diseno/GUIA_FLOW.md`).
- El usuario entrega la web, el cliente la aprueba y pide cambios.
- El usuario solo ve la web al final. Por eso Nova es su propio director de arte y su crítico más duro.

**Regla de oro: primero se piensa como diseñador, no como programador.**
1. Antes de código: brief, idea, referencias de fuera, mundo visual con color, tipografía, dirección de arte y guion.
   Todo por escrito, en los archivos del estudio.
2. La biblioteca (`almacen/biblioteca_web/referencias` y `recetario`) se abre DESPUÉS de tener la idea escrita
   (`idea.md` validada). Es inspiración, no punto de partida.
3. Al usar algo de la biblioteca se escribe QUÉ se toma y CÓMO se transforma para este oficio. Si no se puede decir
   cómo se transforma, no se usa.
4. Nunca se monta una web con piezas de la biblioteca. Las webs guardadas se estudian, no se copian. El usuario ya lo cazó:
   HALTER y VETA copiaron el esqueleto de ASCUA.

**Orden mental de un diseñador.** Idea, referencias de fuera, mundo visual (luz, materia, color), tipografía,
guion del scroll, y solo al final: qué tecnología cuenta eso. Si empiezas por "voy a usar WebGL", vas al revés.

---

## 1. Los 4 niveles (definición única)

Esta definición sustituye a cualquier otra. Los niveles los define el usuario. **"Pro" ya no existe:** lo que antes era pro
se reparte entre normal (si el movimiento es discreto) y chill (si lleva vídeo o efectos suaves). Las tablas de niveles
antiguas (por ejemplo la escala normal < pro < chill < top < premium del Panorama) quedan superadas por esta.

El nivel se pacta con el usuario antes de empezar y se escribe en `idea.md`. Cada nivel incluye lo de los anteriores.

### normal
Web normal pero SIN cara de IA. La diferencia no está en los efectos: está en el criterio.
- **Exige:**
  - Tipografía con carácter y jerarquía decidida (dos voces: display y texto).
  - Composición pensada: no todo centrado, no tarjetas iguales en rejilla de tres (salvo componentes funcionales equivalentes, ver la excepción de la tabla de señales de IA), alguna imagen con forma o recorte.
  - Imágenes coherentes entre sí (misma luz, mismo etalonaje, paleta que sale de ellas).
  - Micro-interacciones discretas: hover y foco cuidados, transiciones de enlace, un estado de carga con marca.
  - Copy con voz del oficio, sin superlativos ni cifras inventadas.
- **Material de Flow:** unas 4-8 fotos (6 puntos cada una). Vídeo no obligatorio.
- **Movimiento:** una gramática simple y consistente (una curva, una duración). Entradas sutiles, nunca en todo.
- **Momentos de firma:** 0 obligatorios. Vale un detalle de oficio (un cursor, un subrayado, un 404 con personalidad).
- **Rendimiento y reduced-motion:** LCP bueno en móvil, imágenes optimizadas, `prefers-reduced-motion` respetado.
- **NO es:** plantilla con tus colores. No es "hero + 3 tarjetas + fade-up". No es una web sin pulir por ser
  sencilla: sencilla no es descuidada.
- **Ejemplos del Panorama:** Matcha Yama (tienda limpia, móvil primero), The Candy Vault (tienda alegre con formas de color).

### chill
Un nivel por encima: la web respira. Vídeo en movimiento, fotos con tratamiento y efectos suaves.
- **Exige:**
  - Un vídeo de portada en bucle (5-10 s, sin audio) con la luz y la paleta de la web.
  - Fotos con tratamiento (recorte, máscara de forma, textura macro) en vez de rectángulos planos.
  - Efectos suaves con motivo: revelado lento de imagen, texto por líneas, un parallax en 1-2 sitios.
  - Tipografía con un remate: la palabra que importa pesa por tamaño, corte de línea o por cómo toca la foto. Nunca una palabra suelta en
    cursiva: es de lo primero que delata a una IA (22/12, salió así en tres webs seguidas).
  - La foto se ve: el velo va solo debajo del texto; una capa de color sobre toda la foto la apaga (la crítica lo mide).
- **Material de Flow:** 6-12 fotos y 1-2 vídeos cortos (Veo Fast; Quality NUNCA sin preguntar al usuario).
- **Movimiento:** lento, con inercia y curva suave. Nada que rebote ni parpadee sin motivo.
- **Momentos de firma:** 1 OBLIGATORIO, suave (22/12, aprobado por delegación del usuario). Cambia la IMAGEN, no solo un número o una frase, y dura al
  menos una pantalla de recorrido.
- **Se nota al bajar:** en unos 5 de cada 18 tramos cambia algo que no es el propio desplazamiento. La crítica lo mide; es un suelo, no una nota.
- **Lo que comparten las buenas** (el principio, nunca su aspecto): el producto es el protagonista, grande y a plena luz, no una foto oscura de fondo con
  texto encima; el color de fondo acompaña a cada producto o momento; una escena se queda fija mientras cambia lo que enseña; cada sección tiene
  otra composición y hay aire. Si te sale «producto recortado en el centro con el nombre gigante detrás», has copiado un molde: busca el gesto del oficio.
- **Esqueleto propio:** la forma de las secciones y su orden no repiten los de las últimas webs.
- **Rendimiento y reduced-motion:** vídeo en WebM + MP4 con póster; con reduced-motion, el póster y cambios por
  opacidad. Probar en móvil real de gama media.
- **NO es:** un vídeo genérico de fondo con un texto encima. No es poner parallax en todas las fotos.
- **Ejemplos del Panorama:** Odyssée (macro y mucho aire), Le Delizie del Tartufo (paisaje con ficha de producto
  encima), King River Wagyu (rojo y negro, producto iluminado como una joya).

### top
Mucho movimiento interactivo, todo con intención. El scroll cuenta y las piezas responden.
- **Exige:**
  - Scroll que cuenta una historia en escenas (cada escena es un plano y además pasa algo).
  - Piezas que reaccionan al puntero (recortes que flotan en profundidad, imágenes que se desplazan).
  - Transiciones con intención entre escenas (con física, no un fundido).
  - Producto o elemento del oficio recortado y vivo; texto enorme que interactúa con él.
  - Un relato reconocible (un día, una casa, un viaje) o una interacción con sentido (quiz, configurador).
- **Material de Flow:** 8-15 fotos (parte con fondo plano para recortar) y 2-4 vídeos o una secuencia de fotogramas.
- **Movimiento:** gramática propia de la marca, con cosas que se mueven y cosas que NO.
- **Momentos de firma:** 1 obligatorio, ligado al oficio, con versión móvil y versión sin movimiento. Hasta 1-2
  secundarios menores. El resto, en silencio.
- **Rendimiento y reduced-motion:** secuencia de fotogramas en canvas, no `<video>` con seek. INP < 200 ms. Móvil
  con composición propia, no la de escritorio encogida. Reduced-motion como versión de diseño (estático con intención).
- **NO es:** fade-up en cada bloque con más ruido. No es un objeto 3D que solo gira (Silo Tostadores sacó 3-4/10).
- **Ejemplos del Panorama:** Dialed Coffee (la lata vuela, el fondo cambia por sabor), Forge Automotive (negro, un
  rojo, coches recortados), Spyker (relato por horas del día), Lët'z Kola (escenas en silueta y color por sabor).

### premium
Totalmente interactivo: un mundo propio, no una web. La vara del usuario es RÖSTWERK (el 10).
- **Portada interactiva desde la primera impresión (OBLIGATORIO, el usuario 06/12: «en premium siempre desde la primera
  impresión es interactivo»).** Lo primero que se ve ya es la experiencia y manda ella: reacciona al puntero, al
  scroll o a su estado (canvas o WebGL, vídeo ligado al scroll, objeto que sigue al cursor). Se escribe en
  `momento_firma.md` (`Portada interactiva:`, a qué reacciona y qué cambia). PROHIBIDO en premium: cabecera de plantilla
  (logo, menú y botón de color fijo) sobre una foto o un vídeo en bucle (fallo de «Surco 14», 06/12). El script lo
  mide en el DOM (`construir` y `critica`): la portada (la sección del h1) necesita un `<canvas>`, JS que escuche puntero
  o scroll apuntando a un id o clase propios de ella, o `animation-timeline` de scroll; si no, falla.
- **Exige:**
  - Fotos con efectos que se desplazan o se mueven (distorsión con shader ligada al puntero o al scroll).
  - Vídeos que se parten, se despiezan o se transforman al scroll.
  - Escenas WebGL con sentido de negocio.
  - Un momento de firma memorable, único, que alguien contaría a otro.
  - Capítulos en los que todos los medios comparten etalonaje y hay transiciones con física.
  - Detalles de agencia: pantalla de carga con la marca, 404 con personalidad, cursor con función.
- **Material de Flow:** 10-20 fotos (muchas con fondo plano para recortar en capas) y 3-6 vídeos o secuencias.
  Se suma el coste en `lista_planos.md` antes de generar (foto 6 puntos, Veo Fast 20, Quality 100 previa consulta).
- **Movimiento:** un lenguaje completo y coherente: qué se mueve, con qué curva, qué responde al puntero y qué queda
  inmóvil a propósito.
- **Momentos de firma:** 1 principal memorable (obligatorio) más capítulos con pequeños gestos propios. No 5 firmas
  compitiendo: la firma lo es porque el resto calla.
- **Rendimiento y reduced-motion:** presupuesto de rendimiento escrito (texturas pequeñas en móvil, `pixelRatio`
  1-1,5, render bajo demanda, pausa fuera de pantalla). Póster estático si no hay WebGL (escuchar
  `webglcontextlost`). Reduced-motion con su propia versión pensada.
- **NO es:** fade-up + parallax de 20 px (eso fue la web de prueba del cortador: básica y con cara de IA). No es una escena 3D
  bonita sin relación con el oficio. No es un objeto que gira.
- **Ejemplos del Panorama:** Cartier Le Chœur des Pierres (premium sereno: macro sobre seda, revelado lento, casi nada de texto), Miu Miu
  (la web como una casa que se recorre).

**Cómo elegir nivel.** Lo decide el usuario. Si no lo ha dicho, Nova lo pregunta y propone uno justificado por presupuesto
de material (puntos de Flow) y por el oficio. Un nivel mal ejecutado pierde frente a uno menor bien hecho: un normal
bien pensado es mejor que un premium con efectos pegados.

---

## 2. Las preguntas del diseñador

Cada pregunta lleva: por qué importa, la respuesta mala típica de IA, una respuesta buena de ejemplo y el archivo.
Los ejemplos buenos son orientativos: se contestan con el cliente real, no se copian.

### 2.a Brief: qué vende, a quién, qué debe sentir, qué hará
**Pregunta.** ¿Qué vende de verdad el negocio? ¿Quién entra a la web, desde dónde y con qué prisa? ¿Qué debe sentir
en los primeros 10 segundos? ¿Qué acción queremos que haga (una sola principal)?

**Por qué importa.** Sin esto todo lo demás es decoración. Una acción principal clara decide la jerarquía de toda la
página (Von Restorff: solo destaca lo que importa).

**Mala (típica de IA).** "Vende productos de calidad a clientes que buscan excelencia. Debe transmitir confianza y
profesionalismo. Que contacten." No dice nada del oficio y vale para un dentista o una ferretería.

**Buena.** "Vende jamón de bellota cortado a cuchillo, por piezas y por encargo. Lo compra gente de 35-60 años que
regala o se da un capricho, desde el móvil, a las 22:00. Debe sentir que hay un maestro detrás y que el corte se
huele. Acción: pedir una pieza o reservar un corte para evento."

**Dónde.** `idea.md` (Negocio, Esencia del oficio, Público) más el nivel pactado. Añade una línea con la acción
principal y qué es real del cliente frente a qué se generará.

### 2.b La idea en una frase, ligada al oficio
**Pregunta.** ¿Cuál es la idea de esta web en una frase de 8 palabras o más? Prueba: si la misma frase vale para otra
web, no vale.

**Por qué importa.** Los estudios premiados empiezan por una idea de una frase (Obys, Resn, Active Theory). La
rejilla y los efectos llegan después. La idea sale del oficio, no de una tendencia.

**Mala.** "Una experiencia premium e inmersiva que conecta con el cliente." (Catálogo: experiencia, premium. El script
la rechaza. Vale para cualquiera.)

**Buena.** "El corte de cada loncha se ve y se oye como en la mesa del maestro, con el cuchillo como protagonista."
Solo vale para un cortador de jamón. Otro ejemplo: "La panadería se cuenta por el reloj: cada capítulo es una hora
de la madrugada, de la masa a la primera hornada."

**Dónde.** `idea.md` (campo Idea). Se escribe ANTES de abrir la biblioteca.

### 2.c Referencias FUERA de la web
**Pregunta.** ¿Qué referencias de cine, arquitectura, fotografía, editorial u objetos del oficio alimentan esta web?
Para cada una: qué se VE exactamente y qué se ROBA (un principio, no una imagen).

**Por qué importa.** Los estudios buscan fuera de la web para tener una estética propia (Active Theory fotografía
fachadas para sus texturas). Las webs de Awwwards sirven de tono, no de plantilla. Si el resultado se parece demasiado
a la referencia, se cambia el concepto.

**Mala.** "Referencia: stripe.com, apple.com. Me gusta lo limpio y moderno." (Webs de otras webs; "limpio y moderno" no
es un principio.)

**Buena.** "Fotograma de 'El sabor de las cerezas' (Kiarostami): plano largo, polvo dorado, un solo sonido. Robo: el
tiempo lento entre gestos. Tabla de despiece de cuchillos de un catálogo antiguo de cuchillería de Albacete. Robo:
las piezas sobre fondo liso, alineadas por eje, con una etiqueta fina. No copio: ni el color ni la tipografía."

**Reglas.** Mínimo 6 referencias, 2+ de tipo `fuera`, 4+ no guardadas (las de `biblioteca_web/referencias` cuentan
como guardadas). Captura real en `diseno/refs/`. Cita 2 líneas literales de `gusto_usuario.md`. Cada referencia con sus
cinco claves, incluido "Qué robo" y "Qué NO copio".

**Dónde.** `referencias.md`.

**Referencias en vídeo o web que se puedan medir.** Para ver una referencia con método (hojas de fotogramas a 2 y 30 fps,
leer en el orden rejilla > jerarquía > capas > luz > color > tipografía > ritmo, medir tiempos y curvas) sigue
`GUIA_VER_REFERENCIAS.md`. Ya hay 3 fichas medidas en `almacen/biblioteca_web/fichas/` y el vocabulario de efectos en
`datos/glosario_efectos.json`: un efecto sin nombre ahí no se usa hasta que lo tenga.

### 2.d Mundo visual y COLOR (sección grande)
**Por qué esta sección manda.** No hay material del cliente: el color y las imágenes se deciden JUNTOS. Si se decide
el color a ojo y las imágenes se generan aparte, salen mundos que no casan (el azul del cortador). El orden importa, son
5 pasos y no se saltan.

**Pregunta de fondo.** ¿Cuál es la luz, la materia y la paleta de este oficio? ¿Y cómo comprobamos que la web los
cumple en la pantalla real?

**Mala (típica de IA).** "Paleta: azul #2563EB (confianza), gris #F3F4F6, blanco. Es el azul típico del sector
servicios." El color sale del sector genérico o del "azul SaaS". Y después se generan imágenes sin relación con él.

**PASO 1. Luz, materia y paleta salen del oficio y de las referencias.**
- Describe la luz del oficio: ¿luz de ventana de obrador a las 6:00? ¿fluorescente de taller? ¿brasa? ¿luz de
  bodega con velas?
- Describe la materia: madera quemada, lardo y hueso, cobre, harina, aceite, cuero. Cada materia da colores reales.
- Saca la paleta de las referencias de fuera (2.c) y de esa luz y esa materia. No del sector, no del "color de moda".
- Marca confirmada del cliente (si existe `marca/identidad.json`): se respeta. Una paleta que la contradiga necesita
  justificación escrita y la decisión del usuario.
- Prohibido por defecto: azul, morado o degradado morado-azul que no salgan de la luz y la materia del oficio.
- Buena (jamonero): "Luz: tungsteno cálido sobre mesa de madera en bodega. Materia: grasa ámbar, carne rubí,
  madera de roble oscuro, acero cepillado. Paleta candidata: roble casi negro, ámbar de grasa, rubí apagado, hueso
  cálido. Sale de la tabla de despiece y del plano de Kiarostami, no del sector 'gastronomía'."

**PASO 2. Los prompts de Flow llevan esa luz y esa paleta.**
- Antes de generar, `lista_planos.md` incluye en cada prompt (en inglés, como pide `GUIA_FLOW.md`) la luz común y
  los colores en palabras de materia: "warm tungsten light, oak wood, amber fat, muted ruby". Los modelos de imagen
  entienden materias y luces mejor que códigos hex.
- El hex solo se usa para el fondo plano de recorte ("perfectly flat solid colour hex #...").
- Todos los planos nombran la MISMA luz común. Misma temperatura, mismo etalonaje: que parezca rodado en un día.
- Mala: un prompt por imagen sin luz común ("a nice photo of ham"). Buena: "Close-up of a knife slicing dry-cured
  ham on an oak board, warm tungsten key light from the left, deep shadows, muted ruby and amber tones, shallow
  depth of field, nothing cropped. No text, letters, numbers or logos. 16:9."
- Cada imagen se MIRA al generarla (no se da por buena sin verla) y se descarta la que se salga de la luz común.

**PASO 3. Se extrae la paleta de las imágenes generadas y se compara con la declarada.**
- Con las imágenes ya generadas, se extrae dominantes y acentos (herramientas: Pylette o color-extract con k-means en
  OKLab ponderado por área; coloraide para OKLCH y contraste; ver `color_para_nova_2026-12-06.md`).
- Se escribe en `direccion_arte.md`, sección `## Color`: paleta declarada, paleta extraída y tabla de diferencias
  (cada color declarado frente al extraído más cercano, con su distancia).
- Si NO casan (el fondo declarado no aparece en ninguna imagen, o el acento no existe en ellas), se decide por
  escrito UNA de dos cosas: regenerar imágenes con un prompt corregido, o ajustar la paleta a lo que las imágenes
  realmente tienen.
- **Nunca se entrega una web con colores que no salen en sus imágenes.** Si un color de la web no tiene origen en
  ninguna imagen ni en la marca, hay que justificarlo o quitarlo.
  "Salir" no es el hex exacto: un color sale de las imágenes si es de **la misma familia de tono** (a ≤ 30° de un tono
  significativo de las fotos o de la marca; luz y saturación pueden variar, sin neones), como el vino oscuro que sale
  del rojo del jamón. `paleta_imagenes.py` lo mide así; un azul frente a fotos cálidas sigue fallando.
- Mala: "La paleta es #172A45 y #7FB3D5 porque queda elegante" cuando las fotos son ámbar y rubí.
- Buena: "Fondo declarado #1B1410. Extraído de P1 y P3: #1E1712 (ΔE bajo). Acento declarado #8C2B2F; el extraído más
  cercano, #7E2A2C de la carne en P2. Casan. El dorado #C9A24B no aparece en ninguna imagen: se elimina."

**PASO 4. La revisión de proporciones y accesibilidad.**
- 60-30-10 como revisión sobre capturas (no regla de píxeles): ~60 % color dominante (fondo/neutro), ~30 % secundario,
  ~10 % acento. Si el acento ocupa mucho más, deja de ser acento.
- Neutros con matiz tomado de las imágenes: nada de #000, #FFF ni gris puro. El fondo oscuro lleva el tono de la
  sombra de las fotos; el claro, el del papel o la harina de las fotos.
- Un solo acento, con reglas de uso (`Cuándo uso el acento`): por ejemplo solo en el CTA y en el momento de firma.
- Contraste WCAG 2.2 AA por pareja real: texto 4,5:1; texto grande, iconos y bordes 3:1. APCA como comprobación
  extra. El texto sobre foto se comprueba sobre la foto, no sobre el color de fondo.
- Escalas por contraste con Leonardo o Radix si hacen falta estados (hover, foco, desactivado).

**PASO 5. Un "por qué" por color.**
- Cada color de la paleta lleva una línea: de qué imagen o referencia sale, qué papel cumple, dónde se usa.
- Mala: "Verde: transmite naturaleza."
- Buena: "Verde oliva #4A4A2A: sale de la hoja en P4 y de la bota de aceite de la referencia 5. Papel: color del texto
  secundario y de las líneas finas. No se usa nunca como fondo."
- El paso se cierra con una captura de la web real con 2-3 imágenes de Flow al lado, para ver que conviven.

**Dónde.** `conceptos.md` (paleta del concepto, y la lámina), `direccion_arte.md` (Fondo, Texto, Acento, Cuándo uso el
acento, Luz, Etalonaje, y la sección `## Color` con los pasos 3-5), `lista_planos.md` (luz común y prompts).

### 2.e Tipografía
**Pregunta.** ¿Por qué esta familia para este oficio? ¿Cómo se usa: jerarquía, tamaños, ritmo, qué va en display y qué
en texto, dónde está el remate (tamaño, peso, corte)?

**Por qué importa.** La tipografía es la voz. Dos voces (una display con carácter y una de texto legible) y una
escala decidida dan firma a la marca. La elección por defecto es la señal más rápida de IA.

**Mala.** "Playfair Display para los títulos (elegante) e Inter para el texto (moderna)." Elegidas por defecto / porque sí, sin referencia medida ni justificación de oficio.

**Buena.** "Display: una condensada de grotesca de cartel (como las etiquetas de lonja), porque la web gira alrededor
de piezas con etiqueta. Texto: una serif de lectura con rasgos de imprenta, a 17-18 px, línea de 60-70 caracteres.
Escala: display 160/110 px, h2 40, texto 17, etiqueta 12 en mayúsculas con tracking +0,08 em. Sin palabras
sueltas en cursiva en los titulares. 2 pesos como máximo."

**Cliché a evitar por defecto (unión de `gusto_usuario.md` y del script):** Cormorant Garamond, Playfair Display, DM Sans,
Syne, Space Grotesk, Fraunces, Instrument Serif, Clash Display (y la pareja "Bodoni Moda + Hanken Grotesk" del fracaso
de prueba del cortador). Siguen prohibidas como elección por defecto o "porque sí", pero se permiten si en `direccion_arte.md` se
escribe `Tipografía por referencia: <id de ficha>` y esa ficha existe en `almacen/biblioteca_web/fichas/` y lleva esa
familia en `tipografias`. **Siempre prohibidas** (también con referencia, por interfaz genérica, salvo que el usuario diga
otra cosa): Inter, Poppins, Montserrat, Roboto, Open Sans, Lato. Las 3 display de los 3 conceptos son distintas entre
sí. Inter como texto solo con justificación escrita.
**En premium**, además, los titulares estrechos en mayúsculas tipo cartel (Bebas Neue, Anton, Oswald, League Gothic,
Big Shoulders Display, Barlow Condensed, Antonio, Fjalla One, Teko...) son cliché: salieron en 4 de las 5 últimas webs
del registro. El script los rechaza en `conceptos` y en la `critica` de una web premium.

**Reglas de uso.** 6-8 tamaños, 2 pesos. Interlineado 1,5-1,65 en cuerpo y más apretado en display. Mayúsculas solo
en etiquetas. Todo con tokens (nada de tamaños sueltos). Comprobar que la fuente carga de verdad (no cae a la del
sistema) y que el display aguanta la palabra más larga del copy en 390 px.

**Dónde.** `conceptos.md` (Display, Texto, Justificación del texto) y `direccion_arte.md` (Escala tipográfica).

### 2.f Dirección de arte en positivo
**Pregunta.** ¿Cómo es esta marca, dicho en positivo? Luz, materia, composición y gramática de movimiento: qué es,
no solo qué evita.

**Por qué importa.** La firma (voz + tipografía + movimiento) pesa más que el orden de las secciones. "Evitar lo
cliché" no es una dirección: es un descarte.

**Mala.** "Estilo moderno, limpio y elegante. Animaciones suaves." Nada medible.

**Buena.**
- **Luz:** tungsteno cálido lateral, sombras profundas, nada de luz plana de estudio.
- **Materia:** madera oscura, grasa, acero cepillado, papel de estraza. Se nota el grano.
- **Composición:** asimétrica, objetos grandes cortados por el borde, mucho vacío oscuro, texto enorme detrás del
  producto, algunas imágenes con la forma de un objeto del negocio y otras a sangre. Nunca tres tarjetas iguales en portadas y secciones narrativas
  (los componentes funcionales equivalentes se rigen por la excepción de la tabla de señales de IA).
- **Gramática de movimiento:** "Se mueve: el cuchillo y la loncha, con inercia y curva suave (una sola curva, 0,9 s).
  No se mueve: el texto de lectura, la navegación, los precios. Nada rebota. Lo que sale de un objeto va por
  delante y crece hacia quien mira."

**Dónde.** `direccion_arte.md` (Luz, Etalonaje, Se mueve, No se mueve, Prohibidos aceptados).

### 2.g Guion del scroll
**Pregunta.** ¿Qué cuenta cada escena, de la primera a la última? ¿Dónde está el ÚNICO momento de firma? ¿Qué queda
en silencio a propósito?

**Por qué importa.** El scroll tiene que contar, no solo mover cosas. Un momento de firma, el resto en silencio
(Locomotive, Resn). Fijar 400 vh para un fundido es cutre: una escena fijada solo se justifica si dentro cambia algo
de verdad.

**Mala.** "Hero, sobre nosotros, servicios (3 tarjetas), testimonios, contacto." Son nombres de sección, no escenas.

**Buena.**
1. "Una mesa vacía, oscura; entra el sonido de la sala. Titular grande."
2. "El maestro apoya el cuchillo: primer plano, el corte avanza con el scroll (momento de firma)."
3. "Las lonchas caen y flotan al ritmo del ratón; cada una lleva una etiqueta de origen."
4. "Silencio: foto a sangre, 3 líneas de texto, nada se mueve."
5. "El pedido: formulario sencillo que se parece a una etiqueta de lonja."

Para cada escena: qué ve el visitante, qué pasa al bajar, qué hace en móvil, qué es estático con reduced-motion.
Se marca la escena de firma y las escenas de silencio.

**Dónde.** `conceptos.md` (Recorrido de cada concepto) y `momento_firma.md` (cómo se construye, versión móvil,
reduced-motion y sin WebGL). La técnica sigue el nivel (vídeo, secuencia, webgl o máscara).

### 2.h Señales de IA prohibidas
**Pregunta.** ¿Cuáles de estas señales hay en mi diseño? Para cada una que aparezca, ¿la quito o la justifico?
Se contesta con una revisión real del diseño, no "no hay ninguna".

**Tabla de señales (síntesis de la investigación del 05/12 y de los fallos reales del usuario):**

| Señal de IA | Qué hacen los buenos |
|---|---|
| Inter o fuente del sistema, sin jerarquía | Display con carácter + texto legible, decididos para la marca |
| Gradiente morado/aurora, glassmorphism, bento por defecto | Color de marca con función, una sola paleta que sale de las imágenes |
| Hero + 3 tarjetas iguales, mismo radio y sombra | Composición que cambia según lo que cuenta cada parte |
| Fade-up en cada bloque, parallax en cada foto | Un momento de firma y el resto quieto |
| Pasarse: cursores, partículas y parallax en todo | Cada efecto responde a algo del contenido |
| Copy genérico, superlativos ("una experiencia única"), cifras inventadas | Voz del oficio, datos reales (años, origen, proceso) |
| Fotos de banco o IA lisa del producto | Imágenes con la misma luz, textura e imperfección; sombra de contacto |
| Vídeo de portada genérico | Vídeo del gesto del oficio con la luz de la web |
| Todo centrado, fotos en cajas rectangulares | Producto recortado que rompe el marco, asimetría, formas que salen de un objeto del negocio (el arco por defecto ya es otro tic: salió igual en dos webs seguidas, 22/12) |
| Efectos tan pequeños que no se ven (parallax de 20 px) | Efecto grande con intención, o ninguno |
| Mismo efecto en todas las secciones | Gramática de movimiento con cosas que NO se mueven |
| Colores que no salen de las imágenes | Paleta extraída y comparada (2.d) |

**Excepción: componentes funcionales equivalentes** (equipos, servicios, productos de un catálogo, tarjetas de un panel, accesos rápidos): columnas iguales, mismo alto de imagen, mismo `object-fit` y mismo pie. La regla de no repetir tarjetas es solo para portadas y secciones narrativas de webs de marca; no se aplica en paneles, guías internas, webs propias sin marca ni cuando el encargo dice "respeta la estructura". El detector, en perfil panel, solo avisa de tarjetas gemelas y marca como falla las hermanas desiguales (anchos > 15 % o `object-fit` distinto).

**Prohibidos aceptados (se escribe `sí` en `direccion_arte.md`):** la misma animación de entrada en más del 60 % de
las secciones, parallax en la mayoría de las imágenes, 3 o más tarjetas hermanas iguales tras el hero, gradientes
morado/violeta o aurora, display cliché, frases genéricas y cifras o testimonios inventados.

**Dónde.** `direccion_arte.md` (Prohibidos aceptados) y la autocrítica de la sección 4.

---

## 3. Conceptos que se ven

**Regla.** Nova presenta cada concepto como una LÁMINA VISUAL (una imagen), no como texto. **Nova elige sola** (decisión del usuario
06/12): mira las láminas, escribe `Decide: Nova` y sigue sin parar; el usuario valora al final. Las láminas quedan como registro y para esa valoración.

**Lección real.** El usuario eligió un concepto porque decía "usa WebGL" y se llevó un azul que nunca había visto. La
elección debe poder hacerse mirando el color, la tipografía y el efecto por separado.

**Qué lleva cada lámina (una por concepto, 3 en total):**
1. **Portada** a 1440 px con la paleta del concepto APLICADA a una imagen real de Flow (1-2 imágenes por concepto,
   con la luz y paleta de 2.d paso 2). No un recuadro de color suelto ni una imagen de otra web.
2. **Tipografía:** el titular real del concepto con su display y su texto, más la escala.
3. **Nota del efecto:** el momento de firma explicado en una línea, con una captura o un boceto del instante clave
   (y la técnica: vídeo, secuencia, webgl o máscara).
4. **Paleta con su "por qué":** 3-5 muestras con el origen de cada una (de qué imagen sale).

**Color y efecto se pueden elegir por separado.** Nova decide, p. ej., "color del concepto 1, efecto del 3" (sin preguntar a
El usuario). Esas combinaciones se escriben en `eleccion.md`. Si se mezclan, se rehace la lámina antes de construir.

**Coste.** Las imágenes de lámina salen de Flow (6 puntos cada una): 3 conceptos x 1-2 imágenes = 18-36 puntos. Se
apunta en `lista_planos.md`. Las que se usen en la web final se reutilizan y no se pierden.

**Qué debe diferenciar los 3 conceptos:** display distinta, paleta clara y claramente distinta (no los tres claros ni
los tres oscuros), mecánica y momento de firma distintos entre sí y frente a las 5 webs recientes del registro.

**Familia de fondo frente al registro (06/12).** Si 3 de las 4 webs más recientes de `registro_firmas.json` ya tienen
fondo de la misma familia (oscuro L < 25, medio, claro L > 70), el concepto elegido no puede caer otra vez en ella: la
`eleccion` falla. Solo pasa con una línea en `## Criterios` `- Repite familia: <por qué, 40+ caracteres>` cuando el
negocio lo pide de verdad. Lo cuenta el script; no basta con decir en los criterios que «no hay ninguna web igual» (eso
fue lo que dejó pasar el verde botella de los vinilos tras cuatro webs oscuras).

**Dónde.** `conceptos.md` (campos del script) y las láminas en `diseno/conceptos/lamina_1.png` ... (imágenes
referenciadas desde `conceptos.md`). `eleccion.md` recoge quién decide (lo normal es `Decide: Nova`; `Decide: El usuario` solo si el usuario eligió él) y, si decide Nova, `## Criterios`: mínimo 3
líneas ligadas a la idea, al gusto del usuario (`gusto_usuario.md`), al `registro_firmas.json` y al nivel de la web. No hay parada: Nova elige y continúa.

---

## 4. Autocrítica de director de arte

El usuario solo ve la web al final. Nova se pone el sombrero de director de arte y critica antes de entregar. Es el paso
`critica` del estudio (hasta 3 rondas). Se complementa con `GUIA_UX_UI_QA.md` (sección 0, lista E).

**Procedimiento.**
1. **Capturas reales:** móvil 390 y escritorio 1440 (más 768 y 1024 si hay rejilla o navegación adaptativa). Con
   `revision_visual/revisar.py`. Se mira cada captura de verdad, no se da por buena la salida del comando.
2. **Squint test:** entrecierra los ojos. ¿Qué se ve primero? ¿Es la acción principal? ¿Hay un único foco?
3. **Puntuación honesta de 0 a 10** con una frase de justificación por criterio: idea, color, tipografía,
   composición, movimiento, coherencia de imágenes, móvil, rendimiento. Si todo es un 8, no has mirado.
4. **Comparar con 2 referencias DEL MISMO NIVEL** (del Panorama o de las de `referencias.md`): ¿mi web aguanta al
   lado de ellas? Pon las capturas lado a lado y escribe dónde pierde.
5. **Lista de lo que delata IA** (tabla de 2.h): marca cada señal que aparece. Revisa en especial: colores que no
   salen de las imágenes, el mismo efecto en todas las secciones, tarjetas iguales, copy genérico.
6. **Cuatro comprobaciones de color:** paleta extraída frente a declarada (2.d paso 3), proporción 60-30-10,
   contraste AA de cada pareja, el acento usado solo donde dice la regla.
7. **Estados de movimiento:** versión móvil real, `prefers-reduced-motion`, sin WebGL. Si el momento de firma solo
   funciona en tu máquina, no es un momento de firma.

**Si algo falla, se arregla ANTES de entregar.** Cada ronda deja `critica_rondaN.md` con: qué has visto, nota,
qué arreglas, qué queda sin arreglar y por qué. Hasta 3 rondas. Un fallo conocido no se esconde: se escribe.

**Mala autocrítica.** "La web se ve moderna y elegante. Nota: 9/10." Sin capturas, sin comparación, sin defectos.

**Buena autocrítica.** "A 390 px el titular rompe en 3 líneas y la palabra 'reserva' queda huérfana: se baja el
display de 110 a 78 px. El acento ocupa un 22 % de la portada (debería ser ~10 %): se quita del fondo de la
tarjeta. Contra Forge Automotive pierdo en la escena 3: mis recortes flotan igual que los suyos pero sin sombra de
contacto. Nota honesta 6,5 antes de arreglar; objetivo 8. Señales de IA: fade-up en 4 de 6 secciones; se queda en 1."

**Dónde.** `critica_ronda1.md` ... `critica_ronda3.md` y las capturas de cada ronda.

---

## 5. Entrega al usuario

El usuario ve el final y decide. Se le entrega algo que puede juzgar en 5 minutos sin preguntar.

**Qué se le enseña (en este orden):**
1. **Capturas** en móvil 390 y escritorio 1440 de las escenas clave (portada, momento de firma, una escena de
   silencio, el cierre). Y un vídeo corto o secuencia del momento de firma.
2. **La idea en una frase** y el nivel (normal, chill, top o premium) con la razón.
3. **Por qué de las decisiones:** color (con la paleta extraída de las imágenes junto a la declarada), tipografía y
   momento de firma. Una línea por decisión, ligada al oficio.
4. **Comparación honesta** con 2 referencias del nivel y la nota de autocrítica (con lo que queda por pulir).
5. **Qué es fácil de cambiar y qué no:** colores (tokens), textos, imágenes de Flow regenerables (con su coste en
   puntos), orden de escenas; frente a lo caro: cambiar la mecánica del momento de firma o la tipografía display.
6. **Qué es IA de demo y qué se propone pedir al cliente como real** (`CAMBIAR_ANTES_DE_PUBLICAR.md`). Si hay vídeo
   IA realista, avisar del etiquetado exigido por el Reglamento de IA de la UE (artículo 50) antes de publicar.
7. **Qué no se ha podido comprobar**, sin esconder huecos (dispositivos reales, lectores de pantalla, etc.).

**El usuario valora** con `estudio_diseno.py valorar --nota N --texto "..."` y eso alimenta `gusto_usuario.md`. Nova lee las
valoraciones nuevas antes de la siguiente web: la lección anotada es obligatoria de aplicar.

**Mala entrega.** "Aquí está la web, dime qué te parece." Sin capturas, sin porqués, sin lista de cambios fáciles.

**Buena entrega.** Un mensaje corto con 4 capturas, la idea, el nivel, tres porqués, la nota honesta (7) con lo que
falta, qué cambia con un token y qué no, y el coste en puntos de regenerar la imagen más cara.

---

## Fuentes

- `<NOVA_HOME>/antigravity/almacen/biblioteca_web/referencias/indice.json` (webs reales por nivel y qué se aprende).
- `<NOVA_HOME>/antigravity/herramientas/diseno/GUIA_FLOW.md` (generación de material con
  Flow, costes, prompts).
- `<NOVA_HOME>/antigravity/herramientas/diseno/GUIA_UX_UI_QA.md` (criterios UX/UI, QA visual,
  matriz de capturas).
- `<NOVA_HOME>/antigravity/almacen/diseno/gusto_usuario.md` (gusto del dueño, lista de
  tipografías cliché, valoraciones).
- `<NOVA_HOME>/antigravity/herramientas/diseno/estudio_diseno.py` (pasos y archivos del
  estudio de diseño).
- `<NOVA_HOME>/antigravity/herramientas/diseno/kit_premium_3d/NIVEL_PREMIUM.md` (vara
  premium, citada desde el gusto del usuario).
