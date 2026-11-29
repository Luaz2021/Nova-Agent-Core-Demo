# Entregas · {{NOMBRE_PROYECTO}}

Espejo de Trello (tablero **{{NOMBRE_TABLERO}}**). Las fechas son las que el usuario se pone a sí mismo para llegar a la
entrega real con margen. Si una fecha se mueve: cambiarla en Trello y aquí, con el motivo.

**Entrega final al cliente:** {{AAAA-MM-DD}} · **Margen de seguridad:** {{p. ej. 3 días}}

| Hito | Fecha objetivo | Tarjetas | Estado | Notas |
|---|---|---|---|---|
| H1 · Spec y decisiones (specs + ADR de stack) | {{...}} | {{...}} | {{pendiente}} | |
| H2 · Esqueleto que arranca y se despliega (aunque esté vacío) | {{...}} | | | Desplegar PRONTO: lo difícil sale aquí |
| H3 · {{funcionalidad principal}} | {{...}} | | | |
| H4 · {{...}} | {{...}} | | | |
| H5 · Pruebas, seguridad y repaso de docs | {{...}} | | | |
| Entrega | {{...}} | | | |

## Tablero de Trello (estructura)
- **Listas:** Por hacer · Esta semana · En curso · Revisión · Hecho
- **Etiquetas:** una por zona del `docs/MAPA.md` + `bug` + `despliegue` + `bloqueado`
- **Cada tarjeta:** fecha de vencimiento, enlace a su spec (`docs/specs/NNNN-...`) y checklist con "tests pasados" y
  "MAPA actualizado".
- Los fallos que lleguen a ficha de `docs/incidentes/` también llevan tarjeta con etiqueta `bug`.

## Historial de cambios de fecha
| Fecha del cambio | Hito | Antes -> Después | Motivo |
|---|---|---|---|
