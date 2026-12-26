---
name: pocock-ts-engineering
description: "Ingenieria practica en TypeScript y arquitectura de codigo (destilado de Matt Pocock Skills): modelado de dominio con tipos estrictos, modulos profundos, specs por slices, diagnostico de bugs y code review real."
---

# Pocock TypeScript & Practical Engineering

Usar al disenar, modelar, depurar o revisar proyectos TypeScript/JavaScript y arquitecturas de aplicacion donde importa mantener el control humano sin frameworks pesados.

## 1. Modelado de Dominio con Tipos Estrictos
- Hacer imposibles los estados invalidos mediante uniones discriminadas (`type State = { status: 'loading' } | { status: 'ok'; data: T } | { status: 'error'; error: Error }`) en lugar de multiples booleanos sueltos (`isLoading`, `isError`).
- Derivar tipos de una sola fuente de verdad (esquemas Zod/Valibot, constantes `as const` o tipos de DB) para no duplicar interfaces manualmente.
- Evitar `any` y aserciones `as` silenciosas; validar siempre en las fronteras de entrada (API, formularios, almacenamiento externo) y confiar en los tipos dentro del dominio.

## 2. Arquitectura de Modulos Profundos
- Preferir modulos profundos (interfaz publica pequena, complejidad encapsulada dentro) frente a decenas de archivos pequenos que solo re-exportan y fragmentan el flujo.
- Antes de extraer una capa nueva, comprobar si realmente reduce carga cognitiva o solo esconde un salto extra al leer.
- Aislar efectos secundarios (red, reloj, filesystem, DB) en los bordes para que la logica de negocio sea pura y facil de probar.

## 3. Flujo Spec -> Slice -> Verificacion
- Cuestionar requisitos ambiguos con la documentacion real del repo antes de codificar (grill-with-docs).
- Implementar una spec en cortes verticales pequenos y funcionales (un slice completo y probado a la vez), no media capa de todo el sistema sin conectar.
- Al diagnosticar bugs: reproducir primero el fallo de forma determinista, aislar la causa raiz (no parchear el sintoma) y dejar un test que impida la regresion.

## 4. Code Review Real
- Priorizar en revision: invariantes rotas, condiciones de carrera, manejo de errores silencioso, acoplamiento oculto y contratos de tipos rotos.
- No perder tiempo en nitpicks cosmeticos que pertenecen al linter/formatter.

## Checklist de Cierre
- Tipos estrictos sin `any` injustificados ni booleanos contradictorios.
- Logica de negocio desacoplada de I/O y verificada por slice.
- Typecheck (`tsc --noEmit`) y tests en verde.
