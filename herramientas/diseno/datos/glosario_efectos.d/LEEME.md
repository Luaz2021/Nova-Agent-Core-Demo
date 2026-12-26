# Efectos adicionales del glosario (glosario_efectos.d)

Aqui van los efectos nuevos, uno por archivo (`<id>.json`), con el mismo formato que un elemento de `terminos[]` en `../glosario_efectos.json`.

- No edites `glosario_efectos.json` para anadir efectos nuevos: usa `biblioteca_refs.py efecto-nuevo <id>`.
- El glosario efectivo es la union de `glosario_efectos.json` + todos los `*.json` de esta carpeta.
- Si un `id` se repite, la validacion falla (nunca se sobrescribe un efecto existente).
