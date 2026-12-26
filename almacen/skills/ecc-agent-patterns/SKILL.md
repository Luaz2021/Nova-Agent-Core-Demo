---
name: ecc-agent-patterns
description: "Patrones de optimizacion de harness y agentes (destilado de ECC): instincts de baja friccion, evaluacion en solo lectura, analisis de impacto de cambios, benchmarks y sanitizacion open-source."
---

# ECC Agent Harness & Optimization Patterns

Usar al disenar flujos agenticos, evaluar calidad de herramientas/skills de Nova, medir mejoras con benchmarks o preparar repos para publicacion open-source.

## 1. Instincts y Memoria de Baja Friccion
- Convertir correcciones repetidas en reglas atomicas de 1 linea (condicion -> accion concreta) en lugar de documentos largos que nadie relee.
- Separar conocimiento operativo diario (indice corto) de protocolos profundos bajo demanda (almacen) para no contaminar el contexto base.

## 2. Evaluacion en Solo Lectura (Agent Evaluator)
- Al auditar el trabajo de otro agente o un cambio grande, ejecutar el evaluador con permisos estrictamente de solo lectura (`grep`, `find`, lectura de diffs, ejecucion de tests sin mutar estado).
- Evaluar contra criterios binarios y verificables (pasa/falla con evidencia de linea o comando), nunca con valoraciones subjetivas.

## 3. Analisis de Impacto y Benchmarks
- Antes de modificar utilidades compartidas o contratos base, mapear dependencias entrantes y salientes (`radiografia.py impacto` o busqueda de referencias) para medir el radio de explosion.
- Al optimizar un flujo o prompt, definir linea base (tiempo, tokens, tasa de acierto) y comparar antes vs despues con el mismo conjunto de pruebas; descartar cambios que no mejoren mediblemente.

## 4. Sanitizacion Open-Source
- Antes de publicar cualquier herramienta, plantilla o skill en un repositorio publico:
  - Eliminar `.env*`, tokens, correos personales, rutas absolutas de usuario (`C:\Users\...`), IPs internas y datos de clientes.
  - Revisar historial/staging y asegurar `.gitignore` completo + archivo `.env.example` limpio con placeholders.
  - Confirmar licencia explicita y dependencias reales documentadas.

## Checklist de Cierre
- Evaluacion respaldada por comandos o diffs concretos.
- Mejoras de rendimiento medidas contra linea base.
- Cero secretos ni rutas locales privadas en artefactos publicables.
