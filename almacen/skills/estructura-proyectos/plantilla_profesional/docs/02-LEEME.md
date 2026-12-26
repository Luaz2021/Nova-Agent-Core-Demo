# Capa 02 · Arquitectura (qué lleva cada tamaño)

<!-- La capa 02 se escribe DESPUÉS de que el usuario apruebe el PRD (capa 01) y ANTES de escribir código. -->

| Tamaño | Qué hay que tener |
|---|---|
| S | `02-modelo-datos.md` (basta como capa 02) |
| M | `ARQUITECTURA.md` (lo genera arquitectura.py) + ADR en `adr/` + `02-modelo-datos.md` + `02-contrato-api.md` + `02-amenazas-STRIDE.md` |
| L | Lo mismo que M, y **El usuario aprueba la capa 02 antes de empezar el código** |

## ADR
Una decisión importante = un ADR. Plantilla: `adr/0000-plantilla.md`. Skill de apoyo: `architecture-decision-records`.
Los ADR aceptados no se editan: si cambia la decisión, ADR nuevo que sustituya al anterior.

## Cómo se genera ARQUITECTURA.md
```
python "<NOVA_HOME>/antigravity/herramientas/construccion/arquitectura.py" <raiz> [--respuestas r.json]
```
Elige la arquitectura de forma determinista (simple por capas, monolito modular por defecto o servicios, solo con
equipos separados y escalado muy distinto) a partir de unas preguntas, y escribe `ARQUITECTURA.md` (formato ADR de
Nygard) más el contrato `.importlinter` (Python) o `.dependency-cruiser.cjs` (JS/TS). Si ya existe no lo pisa: añade
un ADR nuevo al final. Para un proyecto ya empezado: `arquitectura.py --existente <raiz>`.
