# Recetario de momentos de firma

Diez técnicas para que una web tenga algo que recordar. Casi todas salen de webs de prueba propias
que ya funcionaban, limpias de marca y textos. Tres se han programado de cero: `shader_velocidad`, `transicion_view_transitions` y la capa WebGL de `galeria_webgl_inercia`.

- `indice.json`: id, nombre, qué cuenta, sectores, coste de rendimiento, dificultad, origen, demo y código.
- `<id>/LEEME.md`: cuándo queda premium y cuándo cutre, cómo adaptarla a otro negocio, parámetros, recursos (con prompt
  de Flow), peso, móvil, reduced-motion y fallback.
- `<id>/codigo/`: el trozo limpio, sin marca. `<id>/demo.html`: la técnica aislada.
- Imágenes y vídeo de las demos: generados con Google Flow por el autor de Nova. `scroll_secuencia_canvas` viene SIN fotogramas:
  pon los tuyos en `assets/f` y `assets/m` (su LEEME dice cómo sacarlos de un vídeo); hasta entonces la demo sale sin imagen.
- Para sacar capturas de una demo (quedan en `<id>/capturas/`): `python _herramientas/capturar.py <id>`.

Reglas:
1. **Una técnica no es una web.** Elige UNA como momento de firma, adáptala al negocio (recursos hechos para ella en
   Flow) y deja el resto calmado. No repitas el momento de firma de las últimas webs (`almacen/diseno/registro_firmas.json`).
2. Los negocios de las demos (Orbe & Hijo, Vano, Miga Alta…) son ficticios: no copies sus textos, paleta ni composición.
3. Un solo reloj (Lenis en el ticker de GSAP, y el render también ahí), `pixelRatio` ≤ 1,5 en móvil y pausar lo que no
   se ve.
