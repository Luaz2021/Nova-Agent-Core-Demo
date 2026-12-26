# INC-{{NNNN}} · {{título corto}}

- Fecha: {{AAAA-MM-DD}} · Zona: {{carpeta del MAPA}} · Gravedad: baja / media / alta · Tarjeta: {{enlace}}
- **Lo metió:** El usuario / Nova / Claude / externo / desconocido · **Lo pilló:** {{quién y cómo: test, cliente, a ojo...}}
- Commit que lo metió: `{{hash}}` · Commit que lo arregla: `{{hash}}`

## Qué pasó
{{Qué se vio (error, captura, comportamiento) y desde cuándo.}}

## Por qué pasó (causa real, no el síntoma)
{{Preguntar "¿por qué?" hasta llegar a algo que se pueda cambiar.}}

## Por qué no lo pilló nada antes
{{Faltaba un test / la spec no lo decía / nadie revisó lo de Nova / no se probó en el entorno real...}}

## Arreglo
{{Qué se cambió.}}

## Regla nueva para que no vuelva a pasar
{{Una frase. Añadirla también a AGENTS.md, sección "Reglas que salieron de incidentes", y al índice del README.}}

## Test que lo evita
{{Ruta del test que falla sin el arreglo y pasa con el. Obligatorio en proyectos M y L.}}

test que lo evita: <ruta>
