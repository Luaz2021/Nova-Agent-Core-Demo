# Guía de ESTRUCTURA y MARCA (29/11/2026, Claude)

El usuario: «repetir mucho mata la proeza de lo que armamos. La redacción, los efectos y el diseño son top, pero la estructura se repite».
Medido: HALTER (gym) y VETA (jamón) salieron con **el mismo esqueleto que ASCUA** (marca 3D → 5 tarjetas con objetos → capítulos
"PALABRA." + vídeo → cinta → producto → reservar). La piel cambia, el esqueleto no. Esta guía es para que el esqueleto salga
**del negocio**, como lo hace un diseñador profesional.

**Regla 0: las webs de ejemplo (ASCUA, Kōra, Belle Saison) enseñan TÉCNICA (cómo se programa un efecto), nunca ESTRUCTURA.**
Si tu orden de secciones se parece al de una web anterior en más de la mitad, está mal: empieza otra vez desde el paso 2.

---

## A. Primero la MARCA (sin marca no hay web: la web es una aplicación de la marca)

Los estudios hacen la identidad ANTES de lo visual: estrategia → posicionamiento → personalidad → voz → sistema visual →
guía de marca. Guárdalo en `<proyecto>\marca\`, porque luego se usa para todo lo demás (carta impresa, posts, tarjeta,
packaging, Canva):

1. **`marca\estrategia.md`** (máximo 15 líneas)
   - **Posicionamiento en 1 frase:** "Para [quién] que [necesidad], [marca] es el [qué] que [diferencia], a diferencia de [alternativa]".
   - **La verdad del negocio:** lo que este negocio tiene y los demás no (un oficio, un lugar, una persona, un método, una cifra real).
   - **3 adjetivos de personalidad** y 3 que NO es.
2. **`marca\voz.md`**
   - Cómo habla: tú o usted, frases cortas o largas, técnico o cercano. 5 frases SÍ y 5 frases NUNCA.
   - **Tagline** de 2 a 5 palabras, y el nombre explicado (por qué se llama así).
3. **`marca\identidad.json`** (el sistema visual, en tokens)
   - Paleta 60-30-10 con el **porqué** de cada color (sacado del negocio, no de la moda).
   - 2 fuentes (titulares y texto) y por qué.
   - **Estilo de imagen:** luz, set, encuadre y la coletilla del prompt de Flow para toda la serie.
   - **Logotipo:** al menos un *wordmark* tipográfico en SVG (`marca\logo.svg`) con su versión en negativo.
   - **Movimiento de marca:** 1 frase ("lento y preciso como un corte", "seco como un golpe de disco").
4. **`marca\aplicaciones.md`:** lista de piezas que se podrán sacar después con la misma identidad (carta, tarjeta, post,
   firma de correo, cartel). La web es la primera.

## B. Después la ESTRUCTURA (el esqueleto sale del negocio)

**Paso 1 · Las preguntas del visitante.** Escribe las 4-6 preguntas, dudas y tareas reales de quien entra en la web de ESTE
negocio, en el orden en que decide. Ejemplo para un cortador de jamón: ¿quién es y es bueno? ¿cómo trabaja? ¿lo ha hecho en
eventos como el mío? ¿qué incluye y cuánto cuesta? ¿cómo lo reservo? Cada sección responde UNA pregunta. La sección que no
responda a ninguna se quita (nada de "sobre nosotros" genérico, ni muros de testimonios inventados, ni franjas de cifras).

**Paso 2 · Elige la FORMA del relato** (una, la que mejor cuente la verdad del negocio, y **distinta de las últimas webs**:
mira `datos\memoria.json`):

| Forma | El hilo | Encaja con | Ejemplo de esqueleto |
|-------|---------|------------|----------------------|
| **Proceso** | del origen al producto | tostadores, bodegas, obradores, cerveza | ASCUA: crudo → tostado → molido → servido |
| **Ritual / experiencia** | un momento vivido de principio a fin | spas, gimnasios, restaurantes, hoteles | HALTER: una sesión de 75 min |
| **Oficio / persona** | el maestro: manos, herramienta, gesto, trayectoria | artesanos, cortadores, barberos, tatuadores, chefs | el gesto en macro → el maestro → la técnica de cerca → dónde actúa → reservar |
| **Lugar** | un recorrido por el espacio | casas rurales, tiendas con encanto, estudios | la puerta → la sala → los rincones → el barrio |
| **Colección** | escaparate de piezas | moda, joyería, cosmética, cadenas de producto | Kōra: el escenario que cambia de producto |
| **Un día / una estación** | el tiempo pasa | pastelerías, cafés, floristerías | Belle Saison: de la primera hornada a la última luz |
| **Transformación** | antes → después | reformas, estética, entrenadores, consultoras | el problema → el método → el resultado → el caso |
| **Prueba** | demostrar con casos y datos | B2B, despachos, servicios técnicos | el reto del cliente → 3 casos → el método → contacto |

**Paso 3 · Una maqueta distinta por sección, elegida por lo que dice.** Ninguna maqueta dos veces y como mucho 2 secciones de
tarjetas en toda la web. Antes de repetir "PALABRA. + vídeo a sangre", busca otra forma: retrato partido, cita gigante,
objeto que actúa, línea de tiempo, mapa, índice tipo Obys, galería horizontal, collage, comparativa antes/después, ficha
técnica, formulario como protagonista…

**Paso 4 · Ritmo.** Alterna secciones densas con secciones de respiro (Obys: "la libertad sin estructura es ruido"). Pesada →
ligera → respiro. Y el móvil es tan importante como el PC: cada sección tiene que funcionar a 390 px.

**Paso 5 · Comprobación antes de construir** (escríbelo en el storyboard):
- [ ] El orden de secciones no coincide en más del 50 % con ninguna web anterior (ASCUA, Kōra, Belle Saison, HALTER, VETA…).
- [ ] La forma del relato no es la misma que la de la web anterior del mismo estilo.
- [ ] Cada sección responde a una pregunta del paso 1.
- [ ] Ninguna maqueta se repite y hay como mucho 2 secciones de tarjetas.
- [ ] Hay `marca\` con estrategia, voz, identidad y logo.

## C. "Premium", "TOP", "CHILL", "PRO" no son estructuras

Son **acabados**: cuánto movimiento, qué densidad, qué tipografía y qué etalonaje. La estructura SIEMPRE sale de los pasos
anteriores. Un cortador de jamón premium puede ser cinematográfico (oscuro, vídeo, capas) o sereno (papel, serif, calma), pero
su esqueleto sale de **su oficio**, no de la web del tostador.

## Fuentes
- La estructura sigue al contenido y a lo que el usuario intenta hacer, no al inventario de la empresa: https://conversionxl.com/website-information-architecture-optimal-user-experience/ · https://uxdesign.cc/death-to-lorem-ipsum-or-ia-and-real-content-yes-it-really-is-important-a78e768f9f01
- Obys (Codrops, 03/2026): relato que alterna secciones densas y de calma: https://tympanus.net/codrops/2026/03/06/obys-the-small-studio-designing-big-digital-narratives/
- Exo Ape: componentes con varias maquetas en vez de plantillas cerradas: https://awwwards.com/exo-ape-wins-site-of-the-month-may-2022.html
- Tubik (Awwwards Annual): la estructura construida con el material del propio cliente: https://tubikstudio.com/blog/?p=11580
- Proceso de identidad (estrategia antes que lo visual, sistema visual y guía de marca): https://fabrikbrands.com/insights/visual-identity/brand-identity-process · https://www.ziflow.com/blog/brand-design-process
