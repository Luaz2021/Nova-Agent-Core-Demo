# Fichas de referencia (biblioteca_web/fichas)

Memoria visual de Nova: una ficha JSON por web de referencia **medida** (rejilla, capas, hex, tipografías, tiempos a 30 fps).
Método para hacerlas: `herramientas/diseno/GUIA_VER_REFERENCIAS.md`. Vocabulario: `herramientas/diseno/datos/glosario_efectos.json`.

- `_plantilla.json`: campos de una ficha. No la copies a mano: usa `biblioteca_refs.py nueva <id>`.
- `_indice.json`: índice generado automáticamente (incluye las fichas medidas y las webs de `referencias/indice.json` en solo lectura). **Nunca editar a mano.**
- `notas.jsonl`: registro histórico de valoraciones del usuario (solo crece).
- Vienen 4 de ejemplo (flores, bolsos, batidos y zapatillas), medidas sobre vídeos públicos: enlace y descripción, sin capturas. Las tuyas se
  quedan en tu equipo.

Reglas:
- Una ficha = un archivo (`fichas/<id>.json`). Nunca se edita un índice a mano.
- `efectos[]` y `tiempos[].efecto` usan SOLO ids del glosario efectivo (`glosario_efectos.json` + `glosario_efectos.d/<id>.json`). Para añadir un efecto nuevo: `biblioteca_refs.py efecto-nuevo <id>`.
- Con `interna_no_publicar: true` la ficha no se publica ni se enseña a clientes. Sirven para combinar principios, nunca
  para copiar la web de otra marca (nombre, textos, imágenes, composición y paleta exactas).
- `nota_usuario` y `comentario_usuario` los rellena el usuario con `biblioteca_refs.py nota <id> <1-10> "comentario"`; hasta entonces, `null`.

Flujo con `herramientas/diseno/biblioteca_refs.py`:
- Alta: `nueva <id>` -> rellenar `fichas/<id>.json` -> `validar <id>` (o `validar --todas`) -> `indice`.
- Buscar fichas parecidas: `biblioteca_refs.py buscar --sector X --tono Y --efecto Z [--top 5]`.
