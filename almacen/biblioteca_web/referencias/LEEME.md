# Referencias web para estudiar (biblioteca_web)

Catalogo de webs de referencia para que Nova las **estudie antes de disenar**. Se estudian, no se copian.

- `indice.json`: lista (array) con una entrada por referencia: 41 webs públicas de marcas (enlace y notas propias de lo que se aprende).
- `panorama_awwwards_2026-12-01.md`: 39 de esas webs contadas por nivel y por sector, y lo que se repite en las buenas.
- `_herramientas/capturar_referencias.py` (Playwright; `--solo id1,id2`): saca TUS capturas en `capturas/`: `<id>.jpg` (1440x900,
  primera pantalla) y `<id>_2.jpg` (tras bajar un 40 %). Nova no trae capturas: son imágenes de otras marcas.
  Si `captura` es null, mira `estado_captura`.

## Filtrar

Python (por tecnica o por sector):

    python -c "import json;print([r['id'] for r in json.load(open('indice.json',encoding='utf-8')) if 'galeria_webgl_inercia' in r['tecnicas']])"
    python -c "import json;print([r['id'] for r in json.load(open('indice.json',encoding='utf-8')) if 'jamon' in r['sectores_vecinos']])"

Campos: `tecnicas` usa ids fijos (`scroll_secuencia_canvas`, `letras_cineticas`, `escena_fija_capitulos`,
`shader_velocidad`, `piezas_flotantes_profundidad`, `revelado_mascara`, `galeria_webgl_inercia`, `texto_detras_objeto`,
`transicion_view_transitions`, `particulas_producto`); lo que no encaja va en `tecnicas_otras`. Cada id enlaza con su
receta en `../recetario/<id>/`. `fuente_datos` dice si el dato sale de una descripcion escrita (no verificada) o de
haber visto la web.

## Reglas

1. **Se estudian, no se copian.** Robar el principio (`que_robar`), nunca la composicion, la paleta ni los textos
   (`que_no_copiar`). Si el resultado se parece a la referencia, se cambia el concepto.
2. Las capturas son para estudiar en tu equipo: nunca se publican ni se usan en la web de un cliente.
3. Nada inventado: lo que no se pudo comprobar esta en null y la captura fallida se explica en `estado_captura`
   (`no_carga: ...` o `bloqueada: ...`). Las capturas son de un navegador sin GPU y sin sesion: algunas webs pesadas
   pueden verse a medio cargar; mira el estado y repite con `capturar_referencias.py --solo <id>`.
4. Niveles revisados el 24/12/2026: `nivel_revision` dice el porqué y si se comprobó.

Para estudiar una referencia con medidas (fotogramas, tiempos, hex) y guardarla como ficha: `herramientas/diseno/GUIA_VER_REFERENCIAS.md` y `../fichas/`.
