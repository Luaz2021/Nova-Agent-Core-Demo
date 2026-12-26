---
name: karpathy-ponytail-craft
description: "Disciplina de codigo minimo y cambios quirurgicos (destilado de Karpathy Skills y Ponytail): pensar antes de picar, simplicidad extrema, diffs minimos y ejecucion guiada por criterios verificables."
---

# Karpathy + Ponytail Craft (Codigo Minimo y Quirurgico)

Usar antes de escribir o refactorizar codigo en cualquier lenguaje para evitar sobre-ingenieria, diffs inflados y abstracciones especulativas.

## 1. Pensar Antes de Picar (Karpathy)
- Hacer explicitas las asunciones antes de tocar archivos; si hay ambiguedad real, nombrar las interpretaciones y preguntar en vez de elegir en silencio.
- Si existe una solucion mas simple que la pedida, proponerla directo antes de construir capas innecesarias.
- Nunca ocultar confusion: frenar, senalar que falta y resolverlo antes de escribir codigo.

## 2. Simplicidad Extrema (Ponytail + Karpathy)
- Escribir el minimo codigo que resuelve el problema actual; nada especulativo ni "por si acaso".
- Cero abstracciones para logica usada una sola vez; cero configurabilidad o flags que nadie pidio.
- Cero manejo de errores para escenarios imposibles dentro de invariantes ya garantizadas.
- Regla de recorte: si una implementacion ocupa 200 lineas y puede resolverse clara en 50, reescribirla.
- Pregunta del senior vago (Ponytail): "Que puedo borrar o resolver en 1 linea sin perder claridad ni seguridad?"

## 3. Cambios Quirurgicos
- Tocar unicamente lo necesario para el pedido actual; cada linea del diff debe rastrearse directo a la tarea.
- No "mejorar" formato, comentarios ni codigo adyacente que no esta roto; respetar el estilo existente del archivo.
- Limpiar solo los huerfanos (imports, variables, helpers) creados por tus propios cambios; si ves codigo muerto previo, mencionalo sin borrarlo por tu cuenta.

## 4. Ejecucion Guiada por Criterios Verificables
- Transformar pedidos vagos en metas comprobables antes de empezar:
  - "Arregla el bug" -> reproducir con test/comando que falle -> corregir -> pasar en verde.
  - "Anade validacion" -> definir casos validos e invalidos -> verificar ambos.
  - "Refactoriza X" -> pruebas en verde antes y despues del cambio.
- En logica riesgosa (pagos, permisos, estado critico, parsers), priorizar siempre un test pequeno y real frente a capas de defensa teoricas.

## Checklist de Cierre
- Diff minimo y trazable al pedido.
- Cero abstracciones de un solo uso o helpers especulativos.
- Criterio verificable ejecutado y en verde.
