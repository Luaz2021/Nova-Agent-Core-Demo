# Plantilla · proyecto profesional (cliente o trabajo)

Plantilla del usuario para proyectos de **CLIENTE** (alguien le paga) o de **TRABAJO** (la empresa que le contrata).
NO para universidad (manda el enunciado) ni pruebas/personales (KISS, despliegue 0 €).
Basada en la investigacion 'Organizar proyectos con IA - como trabajan las big tech' (29/11/2026).

La monta NOVA (skill `estructura-proyectos`, sección 6). Claude entra como jefe / segunda opinión.
**Ojo:** `AGENTS.md`, `CLAUDE.md` y `GEMINI.md` llevan aquí `.plantilla` al final para que ningún agente los cargue
como reglas propias: al copiarlos al proyecto se les QUITA el `.plantilla`.
- CLIENTE: todo va dentro del repo (menos `LEEME_PLANTILLA.md` y los `desktop.ini`).
- TRABAJO: en el repo solo `AGENTS.md`/`CLAUDE.md`/`GEMINI.md` locales (en `.git/info/exclude`); `docs/` va a la ficha
  de Nova `proyectos/<nombre>/docs/`. Sin `COSTES.md` (paga la empresa).

## Qué es cada cosa

| Archivo / carpeta | Para qué | Quién lo mantiene |
|---|---|---|
| `AGENTS.md` | Reglas para CUALQUIER IA (Nova/Gemini, Copilot...): cómo arrancar, probar, qué no tocar | Claude, con OK del usuario |
| `CLAUDE.md` / `GEMINI.md` | Solo importan `AGENTS.md` (una sola fuente de verdad) | nadie (no se tocan) |
| `README.md` | Para humanos: qué es, cómo arrancarlo | Claude |
| `docs/MAPA.md` | **Qué hace cada zona** del proyecto, quién la hizo, cómo se prueba | se actualiza con cada zona nueva |
| `docs/ENTREGAS.md` | Fechas de entrega e hitos (espejo de Trello) | Claude, al planificar |
| `docs/specs/` | Qué se va a construir, ANTES de pedir código | El usuario + Claude |
| `docs/adr/` | Decisiones (stack, base de datos, hosting...) con lo descartado | Claude, con OK del usuario |
| `docs/despliegue/` | Cómo se despliega, paso a paso, y glosario DevOps básico | Claude |
| `docs/COSTES.md` | Solo CLIENTE: presupuesto, hosting/dominio/Cloudflare, parte de las suscripciones (Google, Tripo, Katana...), gastado vs presupuestado | Claude / Nova, al gastar algo |
| `docs/incidentes/` | **Cada fallo**: dónde, quién lo metió (el usuario / Nova / Claude / externo), por qué, qué regla lo evita | Claude, siempre que algo se rompa |
| `extras/` | CI de ejemplo, `.gitignore`, `.env.example`: copiar solo lo que aplique al stack | — |

## Proyecto real con varios agentes (19/12/2026)
`PLANO.md.plantilla` (para IAs: reparto y zonas delicadas), `ESTADO.md.plantilla` (para IAs: qué está hecho y probado) y
`DOCUMENTACION.md.plantilla` (para humanos) se copian a la raíz del proyecto quitando `.plantilla`. Guardia del repo:
`.github/workflows/guardia-nova.yml.plantilla`, `CODEOWNERS.plantilla`, `pre-commit.plantilla` (ver SKILL.md, sección 8).
