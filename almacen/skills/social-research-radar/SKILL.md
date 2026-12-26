---
name: social-research-radar
description: "Radar de investigacion social y tendencias recientes (destilado de Last 30 Days y Agent Reach): cruzar senales reales de Reddit, HN, X, YouTube y GitHub en ventana de 30 dias priorizando API/CLI."
---

# Social Research Radar (Senales Reales en 30 Dias)

Usar cuando se necesite saber que esta funcionando o debatiendose de verdad ahora mismo (tecnologia, herramientas, contenido, tendencias de nicho) mas alla de articulos SEO genericos.

## 1. Principio Central: Personas, No Editores
- Los buscadores tradicionales agregan articulos SEO; el radar social cruza donde la gente vota con atencion, codigo o dinero real (upvotes en Reddit/HN, stars y commits recientes en GitHub, transcripciones de YouTube, discusiones en X).
- Acotar siempre la ventana temporal (por defecto ultimos 30 dias) y anotar la fecha exacta de consulta en cada hallazgo.

## 2. Captura API/CLI First (Cero Navegador Inutil)
- Priorizar fuentes abiertas y rapidas sin levantar navegador pesado:
  - **GitHub:** API REST (`/repos/`, `/search/repositories`) o `gh`.
  - **Hacker News:** API Algolia HN (`hn.algolia.com/api/v1/search_by_date`).
  - **Reddit:** JSON publico o busqueda web filtrada por `site:reddit.com`.
  - **YouTube:** `yt-dlp` / transcripcion local (`destilar.py`) para extraer contenido real de videos clave.
- Si una plataforma requiere sesion o esta bloqueada, declararlo claro ("no encontrado / requiere acceso") y nunca inventar metricas ni citas.

## 3. Filtrado de Senal vs Ruido
- Descartar posts patrocinados, hilos de autopromocion sin traccion y afirmaciones sin evidencia.
- Contrastar cualquier dato clave con al menos 2 fuentes independientes.
- Separar explicitamente en la entrega: **HECHO (con URL y fecha)**, **CONSENSOS REPETIDOS**, **CONTRAPUNTOS** y **NO ENCONTRADO**.

## 4. Formato de Brief Accionable
- Arriba: sintesis ejecutiva en 5-8 lineas con lo que cambio en los ultimos 30 dias.
- Medio: tabla comparativa de hallazgos (tema, fuente, fecha, evidencia de traccion, aplicacion practica).
- Abajo: lista de URLs verificadas y recomendacion concreta de accion.

## Checklist de Cierre
- Cada cifra y afirmacion lleva URL real y fecha.
- Ventana temporal respetada (sin mezclar datos viejos como si fueran actuales).
- Separacion clara entre hechos verificados y opinion.
