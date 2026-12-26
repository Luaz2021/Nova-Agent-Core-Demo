# REGLAS KISS & EXPRESIVIDAD 2026 (Nova-Core)
# Solo en PROYECTOS PROPIOS del usuario (0 tokens en charla normal)
# 26/11: en PRACTICAS y proyectos de clase NO se aplica la seccion de sintaxis moderna: manda el nivel del curso
# (index-java, index-mobile-dev, modo practicas del hook). Ante la duda, imita el estilo que ya tiene el proyecto.
# ==============================================================================

## 1. Regla Base Nova-Core (Edicion Quirurgica y Versiones)
- **Definicion KISS:** El cambio minimo que resuelve la tarea, usando sintaxis moderna y expresiva del lenguaje.
- **Quien escribe (Ley 14 de GEMINI.md, la vigila el hook):** hasta 150 lineas en 1-2 archivos las escribe Nova con `edit_file`/`write_file`; una web pasa por el estudio (`estudio.py`) y otra pieza grande por `nova_secciones.py` (Qwen pica en local). Reparar siempre con `edit_file` en fragmentos (<= 35% del archivo).
- **Prohibido reescribir archivos:** Usar siempre edicion por reemplazo con fragmentos exactos (freno maximo del 35% del archivo).
- **Versiones Objetivo 2026:** Python 3.14, JS ES2025 (Node 24), TypeScript 5.9, React 19, Next.js 16, Tailwind CSS v4, Java 21, C# 14, PHP 8.5, Dart 3.13.
- **Contrato Estricto:** Si el linter (`nova_core\orquestador.py`) avisa de sintaxis antigua o condicionales anidados, corregirlo en el fragmento exacto (maximo 3 vueltas). Prohibido inventar APIs que no existan en esas versiones, anadir dependencias sin permiso o cambiar nombres publicos salvo que la tarea lo pida.

---

## 2. Transformacion Declarativa (Prohibido el Codigo Imperativo Neutro de IA)
- **Prohibido el bucle clasico con indice y acumuladores manuales:** Nunca escribir `for (let i = 0; i < arr.length; i++)` ni declarar un array/lista vacia arriba para llenarla con `.push()` o `.append()` dentro de un bucle con `if`.
- **Obligatorio usar tuberias declarativas en 1 linea:**
  - **JS / TS (ES2025 / TS 5.9):** Transformar y filtrar con `.map()`, `.filter()`, `.find()`, `.some()`, `.every()`, `.flatMap()`, `Object.groupBy()`, `Array.from()`. Para efectos secundarios sin retorno usar `for (const item of items)` (alineado con Biome `useForOf` / `noForEach`).
  - **Python 3.14:** Comprensiones de listas/diccionarios/sets (`[x for x in items if condicion]`), expresiones generadoras con `any()`, `all()`, `next()`, desempaquetado moderno y `match / case`.
  - **Java 21:** `Stream API` declarativa (`.stream().filter(...).map(...).toList()`), `Optional.map().orElse()`, `record` inmutables y `switch ->` expresivo con pattern matching.
  - **C# 14:** LINQ fluido (`.Where(...).Select(...).ToList()`), collection expressions (`[..items]`), primary constructors y `switch` expressions.
  - **Dart 3.13:** Encadenamiento de iterables (`.where(...).map(...).toList()`), records, pattern matching y null-aware elements (`?elemento`).
  - **PHP 8.5:** `array_map()`, `array_filter()` con arrow functions cortas (`fn($x) => ...`), expresiones `match ()` y property hooks.

---

## 3. Metodo Frankenstein (Micro-Metodos y Cero Espagueti)
- **Micro-funciones componibles:** Metodos cortos (maximo 15 a 20 lineas) con una sola responsabilidad. Cada funcion recibe datos, los transforma y retorna directo sin variables temporales intermedias innecesarias.
- **Guard Clauses (Early Return obligatorio):** Prohibido usar `else` despues de `return`, `throw`, `raise`, `continue` o `break`. Validar casos vacios o errores en las primeras lineas de la funcion y salir de inmediato.
- **Tablas de Despacho (Lookup Tables) en vez de Escaleras `if/else`:** Prohibido encadenar mas de 2 bloques `if / else if`. Sustituir por un diccionario/mapa clave-funcion (`acciones[tipo]()`) o `match` / `switch ->` directo.

---

## 4. Anti-Fosiles de Frameworks (Lo que el Linter Estatico No Ve)
- **React 19 & Next.js 16:**
  - Prohibido: `React.FC`, `forwardRef`, `defaultProps`, `<Context.Provider>`, y `useEffect` para fetch de datos o estado derivado.
  - Obligatorio: Pasar `ref` como prop normal, usar `<Context value={...}>`, calcular estado derivado en el render y pedir datos con Server Components, `use()` o Server Actions (`useActionState`).
- **Tailwind CSS v4:**
  - Prohibido: Crear `tailwind.config.js` / `tailwind.config.ts` o usar directivas `@tailwind base; @tailwind utilities;`.
  - Obligatorio: Usar `@import "tailwindcss";` y declarar tokens en CSS nativo con `@theme { ... }`.
- **FastAPI & Pydantic v2:**
  - Prohibido: `.dict()`, `.json()`, `parse_obj()`, `@validator`, `@root_validator`, `class Config:` y `@app.on_event("startup")`.
  - Obligatorio: `.model_dump()`, `.model_dump_json()`, `model_validate()`, `@field_validator`, `@model_validator`, `model_config = ConfigDict(...)` y `lifespan` async context manager.
- **Google Gemini SDK:**
  - Prohibido: `import google.generativeai` o `from google import generativeai` (SDK legacy deprecado).
  - Obligatorio: `from google import genai` e instanciar con `client = genai.Client()`.
- **Python 3.14 Moderno:**
  - Prohibido: `os.path`, `typing.List`, `typing.Dict`, `typing.Optional`, `typing.Union`, `TypeVar` antiguo y formateo con `%` o `.format()`.
  - Obligatorio: `pathlib.Path`, tipos nativos `list[str]`, `dict[str, Any]`, `str | None`, genericos `def fn[T](x: T):` / `type Alias = ...` y `f-strings`.
