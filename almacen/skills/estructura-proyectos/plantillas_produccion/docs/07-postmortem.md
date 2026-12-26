# Postmortem sin culpa · INC-{{NNNN}} · {{título corto}}

> Se busca **qué falló en el sistema**, no quién. Copiar a `docs/incidentes/INC-NNNN-titulo.md` (junto a la ficha
> del incidente) y completar en las 48 h siguientes. Un postmortem sin la última línea rellena no está terminado.

- Fecha y duración: {{AAAA-MM-DD, de hh:mm a hh:mm}} · Gravedad: baja / media / alta
- Impacto: {{usuarios o datos afectados; presupuesto de errores gastado}}
- Detectado por: {{alerta / usuario / test / a ojo}} · `correlation_id` de ejemplo: {{id}}

## Línea de tiempo
| Hora | Qué pasó / qué se hizo |
|---|---|
| {{hh:mm}} | {{...}} |

## Qué falló (causa raíz)
{{Pregunta "¿por qué?" hasta llegar a algo que se pueda cambiar. Sin nombres de personas: "el despliegue no validaba X".}}

## Qué fue bien y qué nos dio suerte
{{...}}

## Acciones
| Acción | Quién | Fecha |
|---|---|---|
| {{...}} | {{...}} | {{...}} |

## Lección para Nova
{{Una frase: "cuando ... -> hacer ...". Se apunta en el inbox de lecciones y se destila con `nova_aprendido.py`.}}

test que lo evita: <ruta>
