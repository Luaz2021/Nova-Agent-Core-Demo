---
name: nova-piramide
description: "Piramide de modelos de Nova (escalera vigente 19/12/2026) y cuadrilla de subagentes (arquitecto, programador, tester, lector, revisor): cuando delegar, con que Model y con que encargo; cuando y como escalar una duda o un fallo (asesor -> Neon -> Opus -> Claude), el orquestador casero (PLAN.md) y el Orchestrator de Google. Usar cuando algo no sale, cuando la tarea es gorda o cuando el usuario habla de modelos, cupo u orquestador."
---

# Piramide de Nova (medida con el usuario el 20/11; escalera al dia 19/12)

## Cuadrilla (22/12/2026, plan aprobado por el usuario)
| Perfil (`TypeName`) | `Model` | Hace |
|---|---|---|
| (tu, orquestador) | Neon Medium | habla, parte, reparte y revisa |
| `arquitecto` | Gemini Helium (High) | escribe el plano: piezas, archivos y aceptacion |
| `programador` | Gemini Helium (Medium) | una pieza y sus tests |
| `tester` | Gemini Hydrogen (Low) | pasa los tests; no arregla |
| `lector` | Gemini Hydrogen (Low) | lee mucho y responde poco |
| `revisor` | Gemini Helium (High) | lo delicado: accesos, pagos, datos, seguridad; no arregla |
- SIEMPRE pasa `Model` explicito en `invoke_subagent`. La tabla manda desde `<NOVA_HOME>/nova_core/perfiles_modelos.json`
  (`<PYTHON> "<NOVA_HOME>/nova_core/nova_perfiles.py" modelo <perfil>`).
- POR DEFECTO TRABAJAS SOLA, tambien en lo mediano (decision del usuario, 22/12). Medido dos veces en una funcion de 15-20
  archivos: mismo acierto (34/34), pero la cuadrilla gasto 3,6 veces mas tokens y tardo 1,8 veces mas.
- Cuadrilla SOLO si: (a) el trabajo es enorme y no cabe bien en una conversacion; (b) hay piezas independientes de verdad,
  sin archivos comunes; (c) hace falta una revision con ojos nuevos (accesos, pagos, datos, seguridad): basta `revisor`; o
  (d) el usuario la pide. Lanza solo los perfiles que hagan falta y di en una linea por que delegas.
- Encargo: copia `<NOVA_HOME>/nova_core/plantilla_encargo.md`, rellenalo con rutas absolutas y compruebalo con
  `nova_perfiles.py encargo <archivo>`.
- Dos programadores nunca tocan el mismo archivo a la vez. Si una pieza falla dos veces, vuelve a ti.
- Proyecto NUEVO: capas en orden segun tamano (S, M o L; las 7 en L). El tamano decide las capas, no la cuadrilla.
- Proyecto YA ARMADO: primero analiza; arma solo lo que pida el encargo. Lo que falte se dice, no se monta.
- Algo CONCRETO: solo esa rama o funcionalidad. Para tocar otra cosa, pregunta antes.

## ESCALERA 19/12/2026
Los subagentes ya admiten `Model` explicito en `invoke_subagent` ("Gemini Helium (Medium)", "Gemini Hydrogen (Low)"...) y los
tiers `inherit` / `flash_lite` (gemini-3.5-flash-lite) / `flash` (Hydrogen high) / `pro` (Hydrogen xhigh).
| Rol | Modelo por defecto |
|---|---|
| Orquestador (tu ventana) | Neon Medium |
| Lector / tester | Hydrogen Low (tester en Medium si el fallo es de ENTORNO) |
| Programador | Helium Medium |
| Revisor / zona delicada | Helium High |
| Muy delicado o ciberseguridad en proyecto real | Neon High |
| Carbon | solo parcheo en vivo en pentest |
Helium cuenta como bolsa Gemini, peso 1 PROVISIONAL (medido 19/12: ~5 % de las 5 h en una tarea dificil con 6 subagentes; recalibrar).
Hook de escalera: un `invoke_subagent` con Model Hydrogen/Helium cuenta como peldano bajo, Neon como ventana, Carbon como carbon.

## OpenRouter (opcional, con tu propia clave)
- Sirve para lectura y codigo pequeno en proyectos propios o de prueba. En proyectos REALES de cliente, nada a OpenRouter.
- Se lanza con `herramientas/openrouter/or_worker.py` (ver su `LEEME.md`). Si se queda sin cuota o falla, eso lo hace `programador`.
- 2 vueltas fallidas en la misma pieza -> sube un peldano; al acabar esa pieza vuelves abajo. Lo vigila un hook: una VUELTA =
  cambias codigo y pasas QA nivel 1 o tests; rojo = vuelta fallida (repetir sin cambios no cuenta).

## Las dos bolsas de cupo (visor View Usage)
- **Gemini Models**: TODOS los Gemini (Hydrogen, Neon, Carbon, el Orchestrator) gastan de la MISMA bolsa, segun el
  precio de cada modelo. Un pesado vacia la bolsa de Hydrogen mucho mas rapido.
- **Claude and GPT models**: Opus 5.5 y Sonnet 5.5 van aparte. Para una segunda opinion de OTRA familia sin tocar la
  bolsa Gemini, Claude es la opcion.
- Cada bolsa tiene limite semanal y de 5 horas.

## La escalera
| Nivel | Quien | Cuando | Como | Bolsa |
|---|---|---|---|---|
| 0 | **Neon Medium** (tu) | Siempre | Trabajar sola; cuadrilla solo en los casos de arriba | Gemini |
| 1 | **Asesor** (sub-agente `asesor`, nivel pro = Hydrogen xhigh, solo lectura) | El usuario lo pide o 2 fallos seguidos (el hook te avisa y te frena) | `invoke_subagent` TypeName `asesor` con pregunta concreta; la 2a vez `send_message` al MISMO. Max 2 por conversacion | Gemini |
| 2 | **Revisor / Helium High** | El asesor no lo saca o es delicado | `invoke_subagent` TypeName `revisor` con `Model` | Gemini |
| 3 | **Neon High** | Muy delicado, o lo anterior no lo saca | Consulta de ventana | Gemini (pesado x4) |
| 4 | **Claude Opus 5.5** | Salvavidas | UNA consulta de ventana | Claude/GPT (x10) |
| 5 | **Claude Code** (fuera de Antigravity) | Ultimo recurso | El usuario le lleva la carpeta de la consulta | Suscripcion de Claude |

**Ojo con los sub-agentes:** admiten `Model` explicito (ver Cuadrilla); pasalo siempre. El sub-agente NO ve la
conversacion: pasale el encargo completo con rutas absolutas. Claude no es un sub-agente: para eso es la consulta de
ventana. Carbon no es un peldano normal (solo pentest), aunque `nova_consulta.py` aun lo ofrezca.

**Atajo:** si el usuario dice "esto va directo a Neon/Opus" o es algo GORDO o urgente (SaaS, bug en sistema grande, REA,
video largo), salta directo al nivel que diga. Lo decide el.

## Consulta de ventana (niveles 2-5)
```
<PYTHON> "<NOVA_HOME>/antigravity/herramientas/consultas/nova_consulta.py" nueva --titulo "<tema>" --pregunta "<que necesitas decidir>" --intentado "<que probaste y el error exacto>" --archivos "<ruta1>,<ruta2>"
```
- El script elige el siguiente nivel que NO haya fallado en ese tema y te da la frase exacta para el usuario.
- Cuando vuelva: lee `respuesta.md` de la consulta, aplicalo y cierra:
  `nova_consulta.py cerrar <id> --resultado resuelto|no_resuelto [--nota "..."]` (apunta la leccion sola).
- `nova_consulta.py estado` = consultas abiertas.
- Si TE abren a ti en una ventana nueva con "responde la consulta <ruta>": lee SOLO esa consulta y sus archivos, escribe la respuesta donde dice y no toques nada mas.

## Orquestador casero (tareas medianas-gordas)
Primero `arquitecto` (Helium High). Alternativa por ventana: `nova_consulta.py nueva --tipo plan --titulo "..." --pregunta "<objetivo>" --archivos "..."` -> Neon escribe
`PLAN.md` (pasos pequenos con archivos y comprobacion) -> tu ejecutas paso a paso en TU ventana. Si te atascas,
escribe `ESTADO.md` en esa carpeta (hecho / falla / duda) y pide revisar SOLO eso.

## Orchestrator de Google (selector "Orchestrator", planificador Neon por defecto)
- Planificador: Neon, Carbon (u Opus). Ejecutor: SOLO Hydrogen o Claude Sonnet 5.5. Desde 2.35 los dos arrancan en
  esfuerzo High (gasta mas).
- Medido el 20/11: cada relevo reenviaba la conversacion ENTERA sin cache (hasta 183k de golpe). Para lo
  pequeno/mediano es mas caro que la ventana base.
- Solo para lo ENORME y en ventana nueva arrancando con un dosier corto (la consulta tipo plan sirve de dosier).
- Con orquestador el hook NO frena gasto ni seguidas: solo avisa (Marina cada 3 % de la bolsa Gemini) y escribe un
  informe en `memory/registros/orquestador/`.

## Coste (nova_core/nova_cupo.py)
Hydrogen x1 · Neon/Carbon/orquestador x4 (bolsa Gemini) · Sonnet x4 · Opus x10 (bolsa Claude/GPT). ~175k ponderados
= 1 % semanal de la bolsa Gemini (ESTIMACION heredada de Flash: se recalibra con el visor).
