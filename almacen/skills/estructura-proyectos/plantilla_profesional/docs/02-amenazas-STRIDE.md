# Amenazas STRIDE · {{proyecto}}

<!-- Solo para tamaño M y L. Basada en la skill gemini-stride-security (y su ampliación gemini-owasp-sentinel, que es la
lista principal). Rellénala ANTES de escribir código: cada amenaza con estado "pendiente" debe acabar en "hecha" (con
su test) o "aceptada por el usuario". -->

- Fecha: {{AAAA-MM-DD}} · Estado: borrador / aprobado por el usuario

## Activos, actores y límites de confianza
- Activos: {{datos personales, credenciales, pagos, disponibilidad del servicio}}
- Actores: {{visitante anónimo, usuario, admin, atacante externo, servicio de terceros}}
- Límites de confianza: {{navegador | API | base de datos | servicio externo}} (todo lo que cruza un límite se valida)

## Amenazas por componente o flujo
S suplantación · T manipulación · R repudio · I fuga de información · D denegación de servicio · E elevación de privilegios.

### {{Login / API de reservas}}
| | Amenaza | Mitigación | Estado | Test que lo comprueba |
|---|---|---|---|---|
| S | {{token robado o falsificado}} | {{firma validada, expiración corta, cookie HttpOnly+Secure+SameSite}} | pendiente | `{{test_token_invalido}}` |
| T | {{inyección SQL, payload alterado}} | {{esquemas de validación, consultas parametrizadas}} | pendiente | `{{test_entrada_maliciosa}}` |
| R | {{niega haber borrado algo}} | {{log de auditoría: quién, qué, cuándo, IP}} | pendiente | `{{test_auditoria}}` |
| I | {{traza o .env en una respuesta de error}} | {{manejador global de errores genérico; cero secretos en repo}} | pendiente | `{{test_500_sin_traza}}` |
| D | {{ráfaga de peticiones}} | {{rate limit, tamaño máximo de payload, paginación obligatoria}} | pendiente | `{{test_429}}` |
| E | {{cambiar un id para ver lo de otro}} | {{permiso comprobado en servidor por rol y dueño}} | pendiente | `{{test_idor}}` |

<!-- Estado: pendiente / hecha / aceptada por el usuario. Copia la tabla para cada componente o flujo relevante. -->

## Riesgos aceptados
| Riesgo | Por qué se acepta | Quién lo acepta | Fecha |
|---|---|---|---|
| {{...}} | {{coste vs. impacto}} | El usuario | {{AAAA-MM-DD}} |
