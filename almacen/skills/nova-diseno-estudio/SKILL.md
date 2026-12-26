---
name: nova-diseno-estudio
description: "Estudio de diseño OBLIGATORIO para CUALQUIER web (escritorio o móvil, normal o premium): toda web va al estudio, con un nivel normal|chill|top|premium. Obliga a pensar como un estudio premiado (brief, idea, referencias nuevas, 3 conceptos con lámina visual, color medido contra las imágenes de Flow, crítica con capturas, gusto del usuario) para que la web NO tenga cara de IA. Usar ANTES de escribir HTML/CSS de una web."
---

# Estudio de diseño (05/12/2026)

## Léelo todo en local
El criterio del estudio está en **`<NOVA_HOME>/antigravity/herramientas/diseno/METODO_DISENADOR.md`** (ruta local; léelo ENTERO antes de
empezar: niveles, preguntas del diseñador, color, láminas, autocrítica y entrega). El script te lo recuerda al iniciar y en el paso `idea`.

## Por qué existe
Las webs hechas con IA salen todas iguales porque el modelo, si nadie le obliga a decidir, elige lo más común: Inter,
hero + 3 tarjetas, fade-up en todo, degradado morado y copy genérico. El resultado se nota a la legua, y a menudo con
colores que no casan con ninguna de sus fotos. Los estudios premiados
no empiezan por el efecto: empiezan por **una idea de una frase**, buscan **referencias fuera de la web**, deciden el **color junto con
las imágenes**, fijan la **dirección de arte** y solo entonces deciden qué **UN momento** merece moverse. El resto va en silencio.

No hay moldes: «pedirlo desde un molde sería usar lo mismo para 100 webs». `web.py nueva` ya no monta nada (manda aquí). Las webs de
`zona_pruebas`, `estilos/paginas.py` y la biblioteca se ESTUDIAN después de validar la idea, nunca se copian.

## Situación real (no la olvides)
No hay material del cliente: todas las imágenes y vídeos los generas TÚ en Google Flow (`herramientas/diseno/GUIA_FLOW.md`), con la misma
luz y la paleta del concepto en el prompt, en palabras de materia («warm tungsten light, oak wood, muted ruby»), no en hex.

## Cómo se usa (no es una guía: es un comando)
```
<PYTHON> "<NOVA_HOME>/antigravity/herramientas/diseno/web.py" diseno "<carpeta>" "<pedido>"
<PYTHON> "<NOVA_HOME>/antigravity/herramientas/diseno/estudio_diseno.py" estado "<carpeta>"
<PYTHON> "<NOVA_HOME>/antigravity/herramientas/diseno/estudio_diseno.py" comprobar "<carpeta>"
<PYTHON> "<NOVA_HOME>/antigravity/herramientas/diseno/estudio_diseno.py" lamina "<carpeta>"
```
Cada paso deja su archivo en `<carpeta>/diseno/` con una plantilla de preguntas. Rellénalo **pensando, no copiando**.
Luego `comprobar`: si está incompleto o es genérico, sale con 5; fuera de orden, con 6; si repite algo de una web
anterior, con 7. Arregla lo que dice y repite. Al validar, te dice el siguiente paso.

Proyecto nuevo: se crean `1_legado`, `2_versiones` y `3_final`, y la web se hace en `2_versiones/v1_web` (los comandos aceptan la raíz
o esa carpeta). Un proyecto que ya tenía web o estudio no se reordena.

1. `idea.md`: **`Nivel: normal|chill|top|premium`** (lo pacta el usuario; `pro` ya no existe), el negocio, qué tiene de REAL su oficio, la idea
   en una frase y la sección `## Brief` (qué vende, a quién, qué debe sentir, qué acción). El nivel fija los mínimos de Flow (normal 4
   imágenes; chill 6 y 1 vídeo; top 8 y 2; premium 10 y 3) y si el momento de firma es obligatorio (chill, top y premium).
2. `referencias.md` + `refs/*.png`: al menos 6 referencias nuevas buscadas para ESTA web y al menos 2 de fuera de la web (cine, foto,
   arquitectura, el propio oficio), con captura, «qué robo» y «qué NO copio». La biblioteca se abre aquí, ya con la idea validada:
   si tomas algo de ella, sección `## Biblioteca` con `Tomo:` y `Transformo:` por elemento.
3. `conceptos.md`: 3 conceptos de verdad distintos (tipografía, paleta, mecánica y momento de firma), cada uno con su `Imagen:` de Flow.
   El código compara con el registro de webs anteriores y rechaza lo repetido. Además, en cada concepto: `Composición:` de portada (las 3 distintas;
   «titular a un lado y foto al otro» es la salida fácil), `Recordará:` (lo que contará a un amigo quien la vea: qué le pasa al producto o qué hace
   el visitante con él) y `La foto enseña:` (el producto que se vende, no algo parecido). Cambiar color y letra no hace otro concepto.
4. `lamina`: genera `diseno/laminas/concepto_N.png` (portada con la paleta aplicada a la imagen, tipografía, efecto, paleta). **Míralas.**
   `eleccion.md`: **eliges TÚ** mirando las láminas (`Decide: Nova`, decisión del usuario 06/12; sigues sola sin parar, el usuario valora al final; `Decide: El usuario` solo si él eligió); puede ser un concepto entero o `Color del concepto: N` y `Efecto del concepto: M` por
   separado. `## Criterios`: 3+ líneas ligadas a la idea, al gusto del usuario, al registro_firmas.json y al nivel, más `- Riesgo:` (cuál era el concepto seguro y por qué no lo eliges). El paso no valida sin las láminas. La crítica detecta además texto tapado por un canvas/vídeo/imagen fija opaca y rechaza el aviso de cookies antes de capturar; también un elemento fijo que pisa texto o botones al bajar, el texto sin margen en móvil una portada que no es la del concepto, una foto de portada apagada y, desde chill, una web que no se mueve al bajar o que repite el esqueleto de otra.
5. **Lee `GUIA_ESTRUCTURA_Y_MARCA.md` (partes A y B).** Con ella rellenas `## Estructura` (forma del relato y, por sección, la pregunta que
   responde y su maqueta) y la carpeta de marca, que ya tiene plantillas: estrategia, voz, identidad, `logo.svg`, `logo_negativo.svg` y
   aplicaciones. Todo se comprueba junto con `direccion_arte.md` con su sección **`## Color`**: un `- #HEX | Sale de: ... | Papel: ... | Por qué: ...` por color · 6. `lista_planos.md`
   (luz común y prompts de Flow con esa luz y esa paleta) · 7. `momento_firma.md` (con `Cambia en la imagen:`, su versión móvil y sin movimiento) y sus
   `## Técnicas`: 2-4 del catálogo que trae la plantilla (1 en nivel normal), cada una con su porqué, dónde va y un dato copiado de su
   receta. En la web, su elemento lleva `data-tecnica="T4"`.
8. Construye la web (a mano; `herramientas/estudio_web/estudio.py ficha` solo para los datos del negocio) sin salirte de la dirección de
   arte. Las imágenes y vídeos de Flow van a la carpeta de medios (`public/media` o `media`). **El color se mide:** `construir` y
   `critica` extraen la paleta de esas imágenes (`paleta_imagenes.py`, OKLab) y FALLAN si un color declarado no casa con ninguna imagen ni con
   `marca/identidad.json`, o si la web usa colores que no salen de ellas. Informe en `diseno/color_informe.md`. Arreglo: regenerar en Flow con la
   luz y la paleta corregidas, o ajustar la paleta a lo que las imágenes de verdad tienen.
9. `critica`: capturas a 1440, 800 y 390, detector, prohibidos, mínimos del nivel y color medido. Rellena la tabla de señales de IA con los
   ojos, corrige y repite: hasta 3 rondas antes de enseñar.
10. Enseña al usuario (METODO sección 5): en 3-4 líneas, qué concepto elegiste, por qué, y qué técnicas lleva. Su nota y lo que diga se guardan con `valorar`: eso es lo que aprendes para la próxima web.

## Apps de móvil y de escritorio
Mismo comando y mismos pasos, con `Soporte: movil`, `Soporte: escritorio` o, si la misma app va en los dos, `Soporte: movil, escritorio` en `idea.md`. En `conceptos`, cada uno lleva `Pantalla: título | fila | fila | botón` y la lámina la
dibuja en móvil y escritorio; sin imágenes, `lista_planos` se cierra con `Sin planos: <por qué>`; las técnicas de scroll son opcionales. Cambia el final: en `construir` se mira el código de
la app y en `critica`, capturas REALES de la app en marcha en `diseno/capturas_app/` (5 pantallas o más, una de vacío o error; en
escritorio, dos con la ventana estrecha). No hay mínimo de vídeos.

## Prohibido por defecto
Fade-up en cada bloque, parallax en cada foto, tarjetas iguales, hero + 3 tarjetas, degradado morado o aurora,
tipografía cliché (Inter, Poppins, Montserrat, DM Sans, Playfair, Cormorant...), superlativos, cifras o testimonios inventados y
**colores que no salen de las imágenes**. **Obligatorio en top y premium:** un momento de firma ligado al negocio, con su versión móvil y con
`prefers-reduced-motion` (este último, en todos los niveles).

**Excepción: componentes funcionales equivalentes** (equipos, servicios, productos de un catálogo, tarjetas de un panel, accesos rápidos): columnas iguales, mismo alto de imagen, mismo `object-fit` y mismo pie. La regla de no repetir tarjetas es solo para portadas y secciones narrativas de webs de marca; no se aplica en paneles, guías internas, webs propias sin marca ni cuando el encargo dice "respeta la estructura". El detector, en perfil panel, solo avisa de tarjetas gemelas y marca como falla las hermanas desiguales (anchos > 15 % o `object-fit` distinto).

## Recursos
- Imágenes y vídeos: los generas TÚ en Flow, según `lista_planos.md` y `GUIA_FLOW.md`. Misma luz en todo, una petición cada vez y, ante
  cualquier aviso de Google, paras y avisas. Cada imagen se MIRA al generarla. Si Flow no deja bajar un mp4, se lo pides al usuario.
- Producto recortado (sin fondo): `GUIA_RECORTE_PRODUCTO.md` («Orden exacto»). Mira la hoja de bordes antes de ponerlo en la web; menos de 7, no va.
- Material real del cliente (la persona, sus manos, su producto): va como PROPUESTA en `CAMBIAR_ANTES_DE_PUBLICAR.md`, según
  acuerdo. Nunca bloquea ni se exige. Vídeo IA realista: aviso de etiquetado (art. 50 del Reglamento de IA de la UE).

## Consulta (cómo, no qué; todo local)
`herramientas/diseno/GUIA_FLOW.md` · `GUIA_UX_UI_QA.md` · `GUIA_ESTRUCTURA_Y_MARCA.md` · `kit_premium_3d/NIVEL_PREMIUM.md` y
`TECNICAS_AWWWARDS_01-12.md` · `almacen/biblioteca_web/referencias/Panorama Awwwards 01-12 - referencias por nivel.md` (solo tras validar la idea).
