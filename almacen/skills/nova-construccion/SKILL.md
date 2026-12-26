---
name: nova-construccion
description: "Cadena de construcción segura OBLIGATORIA para cualquier software con datos o usuarios (API, backend, bot, script, servicio, panel administrativo, app móvil o de escritorio; Python + Flet primero). Orden fijo: encargo con SECCION TECNICA → ARQUITECTURA.md (arquitectura.py) → construir por capas → revisor_construccion.py al commit/entrega → revisión cruzada Nova/Claude y OK del usuario. Usar ANTES de programar algo que guarde datos o tenga usuarios, y al arreglar fallos (solo el trozo afectado)."
---

# Construcción segura (13/12/2026)

## Léelo entero primero
El criterio está en **`<NOVA_HOME>/antigravity/herramientas/construccion/ESTANDAR_CONSTRUCCION.md`** (corto). El hook te lo exige
cuando el encargo trae `SECCION TECNICA (construccion segura)`: sin leerlo entero no editas archivos de trabajo.

## Laravel / PHP (17/12/2026)
Si el proyecto es Laravel o PHP, lee ademas `almacen/skills/laravel-php/SKILL.md`: versiones, checklist de seguridad con
codigo bueno y malo, despliegue en Plesk compartido y chat sin procesos fijos. `revisor_construccion.py` lee `.php` y `.blade.php`;
`nova_seguridad.py` corre `composer audit --locked --no-dev` (sin Composer = PARCIAL, nunca limpio). Los principios de abajo valen igual aunque los ejemplos sean de Python.

## Otros lenguajes (19/12)
Si el proyecto NO es Python/PHP (Node/TypeScript, Electron, Tauri, Expo, Go, Rust, Java/Kotlin, .NET, Android, Flet), lee
`almacen/skills/seguridad-multilenguaje/SKILL.md` y pasa `orquestador_seguridad.py` antes de entregar.

## Por qué existe
Hasta ahora el modo encargo solo pensaba en el diseño: nadie decidía la arquitectura ni miraba datos, permisos y claves mientras se
construía, y esos fallos salían al final (auditoría o pentest), que es lo caro. Además, al arreglar un fallo se reescribía el archivo
entero y se colaban cambios que nadie había pedido.

## Cómo se usa (comandos, no teoría)
0. **Anteproyecto (19/12):** en M y L, tras el PRD y antes del código, `almacen/skills/nova-anteproyecto/SKILL.md`
   (`docs/ANTEPROYECTO.md` completo y validado por el usuario con "apruebo el anteproyecto"; el hook no deja código sin él).
0. **Tamaño y capas 01-02 (15/12):** antes de todo esto va la sección "Antes del código" de `carril_proyecto.md`: tamaño
   S/M/L (lo fija el usuario), PRD aprobado y, en M/L, `ARQUITECTURA.md` (el hook no deja código sin ellos). Proyecto YA
   empezado: primero `antigravity/herramientas/proyecto/diagnostico_capas.py <raíz>` y se sigue por la capa que falte.
1. **Preguntas** (una sola vez, todas juntas): las que el encargo marque en PREGUNTA. No inventes respuestas.
2. **Arquitectura** (antes de la primera línea de código):
   ```
   <PYTHON> "<NOVA_HOME>/antigravity/herramientas/construccion/arquitectura.py" "<carpeta>" --respuestas "<carpeta>/respuestas.json"
   ```
   Escribe `ARQUITECTURA.md` (ADR) y `.importlinter` (Python) o `.dependency-cruiser.cjs` (JS/TS). Por defecto monolito modular.
   En Flet: `ui` → `servicios` → `datos`; `config` lee el entorno. La UI nunca importa `datos`.
3. **Construir** por capas, credenciales en variables de entorno, `.env` en `.gitignore`, permisos en el servidor para cada objeto.
4. **Revisar** al hacer commit o al entregar (NO en cada escritura):
   ```
   <PYTHON> "<NOVA_HOME>/antigravity/herramientas/construccion/revisor_construccion.py" "<carpeta>"
   ```
   BLOQUEA = se arregla ya. AVISA = va en la entrega. NOTA = informativo. Un falso positivo se anota en `.revisor_excepciones`
   con `<REGLA> <ruta_glob> # motivo` (sin motivo no vale).
5. **Cuatro ojos**: el informe trae la parte [M] (revisión humana). Si programaste tú, la revisa otra persona o una conversación nueva; el usuario da el OK.

## Endurecimiento (16/12)
Si lo que construyes o revisas tiene **servidor, login, datos de usuarios o API**, lee tambien `<NOVA_HOME>/antigravity/herramientas/construccion/ESTANDAR_ENDURECIMIENTO.md` (reglas E-§1 a E-§14, por tipo en §15, checklist de PR en §16).
El revisor ya saca los IDs nuevos (`DESERIALIZACION_INSEGURA`, `XFF_SIN_PROXY`, `CACHE_PRIVADA`, `IDOR_SIN_PROPIETARIO`, `SECRETO_DEBIL`...) y trae reglas semgrep propias en `construccion/semgrep/endurecimiento.yml`; los puntos de QA niveles 2-3 las citan como `(E-§N)`.

## Pentest (16/12)
En proyecto real, el pentest **1-8 en lab local es nuestro y va ANTES de decir «entregado»**; el 9-10 es del cliente, en el entorno desplegado y con autorización firmada. El atacante siempre va **a ciegas** (conversación NUEVA, nunca un subagente) y defiende otra conversación distinta. Reglas completas: `<NOVA_HOME>/antigravity/herramientas/seguridad/REGLAS_PENTEST.md`.

## Al arreglar un fallo
Solo el trozo afectado con `edit_file`. El hook deniega reescribir entero un archivo existente y las ediciones de más del 35 % (`LIMITE_CAMBIO` del orquestador)
("MODO ARREGLO: arregla solo el fallo"), salvo archivo nuevo, archivo pequeño o que el usuario pida "reescribe el archivo entero".

## Prohibido
- Programar sin `ARQUITECTURA.md`.
- Claves en el código, en el cliente o con prefijo público (`VITE_`, `NEXT_PUBLIC_`, `PUBLIC_`).
- Dar por buena una revisión de dependencias que no se pudo ejecutar.
- Aprobar tu propio trabajo.
