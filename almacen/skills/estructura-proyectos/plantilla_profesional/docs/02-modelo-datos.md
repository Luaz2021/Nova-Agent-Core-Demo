# Modelo de datos · {{proyecto}}

<!-- Capa 02. Para tamaño S basta esta plantilla como capa 02 completa. En M y L va junto a ARQUITECTURA.md.
Se actualiza en el MISMO commit que la migración que cambia el modelo. -->

- Fecha: {{AAAA-MM-DD}} · Estado: borrador / aprobado por el usuario

## Entidades
### {{Usuario}}
| Campo | Tipo | Nulo | Único | Notas |
|---|---|---|---|---|
| id | uuid | no | sí | clave primaria |
| correo | texto(254) | no | sí | {{minúsculas}} |
| rol | enum | no | no | {{admin / cliente}} |
| creado_en | fecha-hora UTC | no | no | |

## Relaciones
- {{Usuario}} 1 — N {{Reserva}} ({{borrado: restringir / en cascada / anular}})

```mermaid
erDiagram
  USUARIO ||--o{ RESERVA : hace
  USUARIO {
    uuid id PK
    string correo UK
    string rol
  }
  RESERVA {
    uuid id PK
    uuid usuario_id FK
    date fecha
  }
```

## Índices
| Tabla | Columnas | Para qué consulta |
|---|---|---|
| {{reserva}} | {{usuario_id, fecha}} | {{listar las reservas de un usuario}} |

## Datos sensibles y personales
<!-- Si no se necesita, no se guarda. Cada dato personal lleva plazo de borrado (enlaza con el RNF de RGPD del PRD). -->
| Dato | Dónde | Por qué se guarda | Plazo de borrado | Protección |
|---|---|---|---|---|
| {{correo}} | {{usuario.correo}} | {{acceso}} | {{30 días tras la baja}} | {{cifrado en reposo / acceso por rol}} |

## Migraciones
- Herramienta: {{Alembic / Flyway / Prisma Migrate}} · Carpeta: `{{migraciones/}}`
- Cómo se vuelve atrás: {{comando de downgrade; copia de la BD antes de migrar en producción}}
- Regla: una migración = un cambio, con su vuelta atrás probada en local.
