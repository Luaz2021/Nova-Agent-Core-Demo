# CARRIL PROYECTO GRANDE (kit corto: léelo entero) · 26/11/2026

Activo cuando el usuario pide algo GRANDE: una app completa, un full stack, un sistema con varios módulos, "de cero",
front + back. Para algo así **por defecto NO lo construyes tú a mano**: lo hace el DIRECTOR (Neon especifica y planea,
Hydrogen construye por fases con caché, la máquina comprueba, Neon inspecciona la seguridad). Probado el 26/11: más
barato que el Orchestrator de Antigravity y con inspección de seguridad.

`<DIR>` = `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/director/nova_director.py"`

## Cuándo SÍ y cuándo NO
- SÍ: app/sistema completo, full stack, 3+ módulos o pantallas, API + front, proyecto "de cero".
- NO: 1-2 archivos o un cambio en algo hecho (lo haces tú) · web de NEGOCIO (estudio web) · copiar una web (clonador) ·
  **prácticas de clase NUNCA** (las hace el usuario) · si el usuario dice "hazlo tú".

## Proyecto PEQUEÑO (tamaño S): camino corto (22/12) · si es S, sáltate los apartados de capas y ve a «Pasos»
Es S si lo usan pocas personas en su equipo, sin cuentas ni cobros, hasta ~6 pantallas (reservas, inventario, agenda...).
- **UN solo mensaje al usuario**, y solo si falta algo que cambie el proyecto: el tamaño que ves y todas las dudas juntas, cada una
  con tu propuesta («si no dices nada, hago X»). Sin dudas de verdad, no preguntes: avisa en una línea y lanza.
- El director ya escribe la spec con criterios, el modelo de datos y el contrato: NO hagas antes PRD, Gherkin, anteproyecto ni
  ARQUITECTURA.md, ni le pidas sellos. Al acabar pasa solo la inspección y la **auditoría**, y deja un lanzador de doble clic (`levantar.bat`, `.command` o `.sh`).

## Antes del código en M y L: tamaño y capas 01-02 (15/12, plan de las 7 capas)
Plantillas: `antigravity/almacen/skills/estructura-proyectos/plantilla_profesional/docs/` (cópialas a `<proyecto>/docs/`).
0. **¿El proyecto YA EXISTE (tiene código)?** Entonces NO empieces por la capa 01 como si fuera nuevo. Primer paso, el
   diagnóstico de entrada: `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/proyecto/diagnostico_capas.py" <raíz>`.
   Dice el tamaño propuesto, en qué capa está y lo que falta, en orden: sigue por la PRIMERA capa que falte (pasos de
   abajo desde ahí). Si faltan 01/02, se RECONSTRUYEN DESDE EL CÓDIGO (es el "caso B" de la cadena de construcción):
   `arquitectura.py --existente <raíz>` (describe lo que hay, sin reorganizar) y un PRD corto de lo que la app ya hace
   (`01-PRD-S.md` como base); el usuario los aprueba y se sigue. Mientras tanto, en M/L el hook solo deja arreglos
   pequeños: editar por trozos archivos de código que ya existen (el MODO ARREGLO limita cada edición al 35 %); nada
   de archivos de código nuevos ni reescrituras enteras hasta tener PRD aprobado y `ARQUITECTURA.md`.
1. **Tamaño.** Al arrancar un proyecto de software, propónselo al usuario en UNA línea: "Lo veo tamaño M (usuarios y
   roles): ¿vale?". S = CRUD o web simple · M = producto con usuarios y roles · L = grande, con producción real. Queda
   fijado SOLO cuando él escribe "tamaño M" (o S / L): el hook lo guarda en `"tamano"` del qa.json. Tú no escribes esa
   clave (el hook te lo para en proyecto real). Sin tamaño, todo sigue como antes.
2. **Capa 01 (requisitos).** `docs/01-PRD.md` (S: `01-PRD-S.md`, media página, copiada como `01-PRD.md`; M/L:
   `01-PRD.md` con RF numerados, RNF con número y fuera de alcance) y `docs/01-aceptacion.md` (Gherkin Dado/Cuando/
   Entonces, uno o más por RF, también los errores). Enséñale el PRD al usuario: queda aprobado cuando escribe
   "apruebo el PRD" (el hook pone el sello `.prd_aprobado.json`; tú nunca). Si cambias el PRD, hay que volver a aprobarlo.
   En M y L, además, el anteproyecto (`docs/ANTEPROYECTO.md`, skill `nova-anteproyecto`): queda validado cuando escribe
   "apruebo el anteproyecto" (el hook pone el sello `.anteproyecto_aprobado.json`; tú nunca) y, si lo cambias, hay que
   volver a validarlo.
   Escenarios al QA: `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/qa/gherkin_a_flujos.py" <raíz> --seco`
   y, si sale bien, sin `--seco` (solo añade flujos; los saltados te dicen qué línea no entiende).
3. **Capa 02 (arquitectura)**, guía en `docs/02-LEEME.md`:
   - S: `02-modelo-datos.md` (esquema de datos) y listo.
   - M y L: `ARQUITECTURA.md` con `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/construccion/arquitectura.py" <raíz>`
     (`--existente <raíz>` si ya hay código), `02-modelo-datos.md`, `02-contrato-api.md` (con la tabla de errores 4xx/5xx),
     `02-amenazas-STRIDE.md` (skill `gemini-stride-security`) y un ADR por decisión importante en `docs/adr/` (skill
     `architecture-decision-records`, plantilla `adr/0000-plantilla.md`). En L, enséñale la 02 al usuario antes del código.
   - **Quién:** la capa 02 de M y L la haces tú en Neon, en tu ventana (no un subagente ni el director). Solo si te
     trabas (2 vueltas sin salir), consulta a Carbon con un plan:
     `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/consultas/nova_consulta.py" nueva --titulo "..." --pregunta "..." --tipo plan --nivel carbon`
4. **La puerta (hook).** En un proyecto real M o L no puedes crear ni editar código de la aplicación mientras falten el
   PRD aprobado, `ARQUITECTURA.md` y el anteproyecto validado; los documentos, el qa.json y la config sí. Si te frena, el mensaje dice qué falta:
   complétalo y pide la aprobación, no busques rodeos (escribir código por terminal también cuenta como saltártela).
   Lanza el director (pasos de abajo) cuando la puerta esté abierta, con el PRD como enunciado.

## Capa 03: tests largos y QA nivel 2 EN SEGUNDO PLANO (15/12, A6)
- **Cuándo:** los tests que tardan más de ~1 minuto (la suite entera del proyecto, pytest de todo, los e2e) y el QA
  nivel 2 al cerrar una parte (`qa.py nivel2 --proyecto <raíz> [--parte <p>]`). El nivel 1 y un test suelto se esperan
  como siempre.
- **Cómo (herramienta de Antigravity):** `run_command` con `WaitMsBeforeAsync` 5000-10000. Si no acaba en ese tiempo,
  pasa solo a segundo plano y te da un `task id` y su log. Pon `NotificationTimeoutSeconds` (por ejemplo, 600) para que
  te despierte si sigue corriendo. Ejemplo: `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/qa/qa.py" nivel2 --proyecto "<raíz>"`.
  En pytest usa `-q --tb=line`, para que el aviso de fin no traiga páginas de log.
- **Mientras corre:** sigue con otra cosa que no toque esa parte. NO hagas polling con `manage_task status` (cada
  consulta gasta un turno): al acabar te llega solo un aviso del sistema (`Task id ... finished`) con el código de
  salida. `manage_task list` solo si se reinició la sesión; `kill` si se ha colgado.
- **No digas "hecho", "listo" ni "QA nivel 2 OK" hasta tener el resultado.** Si quieres terminar el turno antes,
  dilo así: `QA nivel 2 EN CURSO, te aviso al acabar`. El hook frena cualquier cierre mientras el QA de nivel 2 sigue
  corriendo, y también un push o PR a una rama compartida.
- **Resultado:** lee solo la 1.ª línea del aviso (`QA NIVEL 2: OK|FALLA|INCOMPLETO` y una línea por parte), no el log
  entero. Si no te ha llegado el aviso: `qa.py nivel2 --proyecto "<raíz>" --estado` (1 línea; `EN CURSO` = sigue).
- **Si falla:** abre solo el `INFORME_QA_N2_<parte>_<fecha>.md` de la parte que falla, arréglalo y relanza el QA nivel 2
  de ESA parte (`--parte`), también en segundo plano. Si da `INCOMPLETO`, completa el qa.json (QA_JSON.md). No lo
  cierres con el sello viejo. Código 4 = ya hay otra pasada corriendo: espera su aviso, no lances otra.

## Capa 04: QA nivel 3 POR PLATAFORMA (15/12, A5; solo cuando el usuario pide "QA final")
- Una orden: `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/qa/nivel3.py" --proyecto <raíz> --auto`. Elige el
  ejecutor por las `listas` del qa.json: `web` -> Playwright (flujos y capturas a 390 y 1440); `app_flet` -> la app en
  modo web (`flet.web.main` en el qa.json); `movil` -> adb + Maestro sobre el MÓVIL REAL del usuario por USB (un AVD solo si
  el qa.json pone `movil.permitir_avd: true`; flujos con `gherkin_a_flujos.py <raíz> --maestro qa_maestro`); `escritorio` -> pywinauto (`escritorio.exe`); iOS solo por la CI
  con macOS (plantilla `qa/plantillas/ios_maestro_github.yml`). Todo es script: tú solo MIRAS las capturas que deja.
- Nunca arranques un emulador en un equipo con poca RAM (16 GB o menos). Sin móvil, el informe dice "no cubierto: conecta el móvil por USB con
  depuración USB activada" (trae cómo activarla): díselo tal cual al usuario, no lo des por probado. Esto es SOLO del
  nivel 3, nunca de los niveles 1 y 2. Cada informe acaba en "No cubierto": cópialo en tu resumen.
- Web: después del script, pasada exploratoria opcional con tu navegador aislado (lo que el script no mira).

## Pasos (en este orden)
1. **Carpeta y enunciado.** Proyecto en `antigravity/proyectos/<nombre>` (o la carpeta que diga el usuario; ruta exacta: `<PYTHON> "<NOVA_HOME>/antigravity/scripts/nova_rutas.py"`). Escribe
   `TAREA.md` con SUS palabras + lo que sepas (para quién, pantallas, datos, tecnología si la dijo). No inventes requisitos:
   lo que falte lo preguntará el director.
2. **Avísale en UNA línea y lánzalo**: "Esto va por el director: especifica, construye por fases y revisa la seguridad
   (~5-8 % del cupo de 5 h). ¿Dale?" Si en su mensaje ya dijo "hazlo", "dale", "lánzalo" o "encárgate", no preguntes.
   `<DIR> lanzar "<carpeta>" --idea "<carpeta>/TAREA.md"`  (añade `--inspeccion ligera` si dice que no hace falta tanta revisión)
   - **«¿Cómo va?»** → `<DIR> estado`: una sola orden y le lees las tres primeras líneas (%, qué hace, qué falta). También
     queda escrito en `<carpeta>/.director/PROGRESO.md`.
   - **Antes de entregar** algo que no hizo el director, o si lo has retocado después: `<DIR> auditoria "<carpeta>"` (0 tokens,
     ~1-3 min). Junta seguridad, construcción, radiografía, pantallas y tests en un mensaje: díselo entero de una vez.
3. **Después de lanzar: NADA.** No esperes, no mires su estado, no abras sus archivos (gastarías por nada). Dile:
   "Lanzado; Marina te avisa cuando acabe o si necesita que decidas algo."
4. **Un mensaje que empieza por `[director]` lo escribe el DIRECTOR, no el usuario** (llega solo al chat cuando se pausa,
   termina o se para). Haz lo que dice: `resumen` y háblale al usuario (las preguntas, el vale o cómo fue). Igual
   **cuando pregunte "¿cómo fue?"** o te diga que sonó Marina: `<DIR> resumen` (sin carpeta = el último). Explícaselo
   corto: qué se hizo, si pasa las pruebas, lo crítico en palabras sencillas, lo que tiene que decidir él y el gasto.
   No releas el código.
5. **Si el resumen dice EN PAUSA:**
   - *Preguntas*: házselas al usuario tal cual, escribe sus respuestas numeradas en `<carpeta>/.director/respuestas.md`
     y `<DIR> lanzar "<carpeta>" --continuar`.
   - *Fase de diseño u otra con herramienta*: haz lo que dice `instrucciones_nova` con esa herramienta (normalmente el
     estudio web: ficha -> validar -> **vale del usuario**) y después `<DIR> lanzar "<carpeta>" --continuar`.
   - *"El hook frenó algo que la fase necesita"*: explícale al usuario QUÉ se frenó y POR QUÉ en palabras sencillas.
     Si dice que sí (su "dale, sigue"), añade la regla que indica `PAUSA.md` a `<carpeta>/.director/permisos.json`
     (solo vale para ese proyecto; nunca claves, cofre ni zona blindada) y `--continuar`. Si dice que no, pregúntale
     qué prefiere.
6. **Hallazgos que "contradicen el enunciado"**: no los arregles tú; explícale el riesgo y que decida él.

- **Proyecto con `package.json`:** `node_modules` y las compilaciones, nunca dentro de una carpeta sincronizada (Google Drive, OneDrive, iCloud).

## Errores que no debes cometer
- Construir tú un proyecto grande "porque es rápido": salen 15 archivos sin revisar (prueba B del 26/11: clave fija).
- Lanzar dos directores en el mismo proyecto (el director lo impide y te lo dirá).
- Decir "listo" antes del aviso: el director tarda 15-40 min.
