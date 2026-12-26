# PRD · {{proyecto}}

- Proyecto: {{nombre}} · Fecha: {{AAAA-MM-DD}} · Tamaño: M / L
- Estado: borrador / aprobado por el usuario
- Decide: El usuario

<!-- Capa 01 (requisitos) para tamaño M y L. Sin este archivo aprobado el hook de Nova no deja escribir código.
APROBACIÓN: el PRD queda aprobado cuando el usuario escribe en el chat "apruebo el PRD". Entonces el hook guarda un sello
`.prd_aprobado.json` junto a este archivo, con su huella. Si el PRD cambia después, hay que volver a aprobarlo.
Nova NO escribe ese sello (ni lo edita ni lo copia). Los escenarios de cada RF van en 01-aceptacion.md. -->

## Problema
{{Qué pasa hoy y a quién le duele, en las palabras del cliente. Sin tecnología.}}

## Usuarios y roles
| Rol | Qué necesita | Qué puede hacer |
|---|---|---|
| {{admin}} | {{ver y gestionar todo}} | {{crear, editar y borrar; ver informes}} |
| {{cliente}} | {{reservar sin llamar}} | {{ver y cancelar lo suyo}} |

## Requisitos funcionales
<!-- Una frase por RF: "El sistema permite a <rol> <acción>". Cada RF tiene al menos un escenario en 01-aceptacion.md,
y también los errores (sin permiso, dato inválido). -->
- RF-01: El sistema permite a {{rol}} {{acción}}.
- RF-02: El sistema permite a {{rol}} {{acción}}.

## Requisitos no funcionales (medibles)
<!-- Un RNF sin número no vale: "rápido" o "seguro" no se pueden comprobar. Cada fila debe poder fallar en un test. -->
| Id | Requisito | Métrica | Umbral | Cómo se mide |
|---|---|---|---|---|
| RNF-01 | Rendimiento | p95 de respuesta de la API | < 300 ms con 50 usuarios simultáneos | {{prueba de carga, herramienta}} |
| RNF-02 | Disponibilidad | % de tiempo en servicio al mes | ≥ {{99,5}} % | {{monitor externo}} |
| RNF-03 | RGPD | Plazo de borrado de datos personales tras la baja | ≤ {{30}} días | {{tarea programada + test}} |
| RNF-04 | Accesibilidad | Conformidad WCAG 2.2 | Nivel AA, 0 fallos críticos | {{axe / revisión manual}} |
| RNF-05 | Compatibilidad | Navegadores soportados | {{últimas 2 versiones de Chrome, Firefox, Safari, Edge}} | {{QA en cada uno}} |

## Fuera de alcance
- {{Lo que NO se hace en esta versión, explícito.}}
- {{...}}

## Riesgos y dudas abiertas
| Riesgo / duda | Impacto | Quién lo resuelve | Estado |
|---|---|---|---|
| {{...}} | {{alto / medio / bajo}} | {{el usuario / cliente}} | {{abierta}} |
