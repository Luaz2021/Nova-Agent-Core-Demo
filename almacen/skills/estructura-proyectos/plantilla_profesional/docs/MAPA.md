# Mapa del proyecto · qué hace cada zona

Una fila por zona (módulo del backend, slice del front, script, infraestructura). Se actualiza en el MISMO commit
que crea o cambia la zona. Si una zona no está aquí, no existe para nadie.

| Zona (carpeta) | Qué hace | Habla con | Cómo se prueba | Hecha por | Estado |
|---|---|---|---|---|---|
| `{{backend/.../users}}` | {{alta, login y perfil de usuarios}} | {{billing (eventos)}} | `{{mvn test -pl ...}}` | {{el usuario / Nova / Claude}} | {{en curso / lista / revisar}} |

## Cómo encaja todo
```mermaid
flowchart LR
  Navegador --> Front[Frontend]
  Front -->|HTTP/JSON| API[Backend]
  API --> BD[(Base de datos)]
```
{{Actualizar el diagrama cuando aparezca una pieza nueva (cola, servicio externo, almacenamiento...).}}

## Servicios externos
| Servicio | Para qué | Dónde está la clave (nombre de la variable, nunca el valor) |
|---|---|---|
| {{...}} | {{...}} | `{{NOMBRE_VARIABLE}}` |
