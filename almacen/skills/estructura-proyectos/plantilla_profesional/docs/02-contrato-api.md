# Contrato de la API · {{proyecto}}

<!-- Capa 02. Si hay OpenAPI ({{openapi.yaml}}), este documento lo resume y lo enlaza: el contrato manda sobre el
código (si no coinciden, se arregla el código o se cambia el contrato con aprobación del usuario, nunca en silencio). -->

## Convenciones
- Base: `{{https://host/api}}` · Versión: `/v1` en la ruta (un cambio que rompe = `/v2`)
- Auth: {{cabecera Authorization: Bearer <token> / cookie de sesión HttpOnly}}; sin credenciales = 401
- Formato: JSON UTF-8, fechas ISO 8601 en UTC, listas paginadas (`limite`, `desde`)
- Errores: un único formato JSON tipo RFC 9457, `Content-Type: application/problem+json`:
  `{"type": "...", "title": "...", "status": 409, "detail": "...", "instance": "/v1/reservas/42"}`

## Endpoints
| Método | Ruta | Rol | Entrada | Salida | Errores |
|---|---|---|---|---|---|
| GET | `/v1/reservas` | {{admin, cliente}} | `limite`, `desde` | 200 lista | 401, 403, 429 |
| POST | `/v1/reservas` | {{cliente}} | `{fecha, sala_id}` | 201 reserva | 400, 401, 403, 409, 422 |

## Ejemplo completo
`POST /v1/reservas` · rol {{cliente}}
```json
{"fecha": "2027-01-15", "sala_id": "a1b2"}
```
201 → `{"id": "r-42", "fecha": "2027-01-15", "sala_id": "a1b2", "estado": "confirmada"}`
409 (sala ocupada) → `{"type": "/errores/sala-ocupada", "title": "Sala ocupada", "status": 409, "detail": "La sala ya está reservada ese día.", "instance": "/v1/reservas"}`

## Errores (obligatorio, todos)
| Código | Cuándo se devuelve | Qué ve el usuario |
|---|---|---|
| 400 | Petición mal formada (JSON roto, parámetro ausente) | {{"No hemos entendido la petición"}} |
| 401 | Sin credenciales o caducadas | {{pantalla de login}} |
| 403 | Autenticado pero sin permiso para eso | {{"No tienes permiso"}} |
| 404 | El recurso no existe (o no es suyo, para no revelar que existe) | {{"No encontrado"}} |
| 409 | Conflicto con el estado actual (duplicado, sala ocupada) | {{mensaje de qué choca}} |
| 422 | Formato correcto pero dato inválido (fecha pasada, campo fuera de rango) | {{error junto al campo}} |
| 429 | Demasiadas peticiones (rate limit); cabecera `Retry-After` | {{"Espera un momento"}} |
| 500 | Fallo inesperado del servidor | {{mensaje genérico; NUNCA trazas ni datos internos}} |
| 503 | Servicio no disponible (mantenimiento, BD caída) | {{"Volvemos enseguida"}} |

En 5xx el detalle va al log del servidor con un id de incidencia; al cliente solo ese id.
