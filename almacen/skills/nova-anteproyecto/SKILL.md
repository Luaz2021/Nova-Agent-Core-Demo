---
name: nova-anteproyecto
description: "Paso de ANTEPROYECTO antes de programar: lógica de negocio (actores, procesos, reglas, casos límite), requisitos, stack y arquitectura con su porqué, modelo de datos (ER), diagramas UML y C4 en Mermaid, data analytics y RGPD, riesgos y estimación PERT, escalado por tamaño S/M/L. Usar DESPUÉS de que el usuario apruebe el PRD y ANTES de ARQUITECTURA.md y de la primera línea de código, en cualquier app o web con datos, usuarios o lógica de negocio; también cuando el usuario pida 'anteproyecto', 'diagramas', 'modelo de datos', 'UML', 'C4' o 'arquitectura de datos/analítica'."
trigger: model_decision
---

# Anteproyecto (19/12/2026)

## Dónde va en el orden de trabajo
Encargo (`nova_traductor`) → tamaño S/M/L (lo fija el usuario) → **PRD + Gherkin aprobados** (capa 01) → **ANTEPROYECTO
validado por el usuario** → `arquitectura.py` (ARQUITECTURA.md con los ADR y el contrato de capas) → código
(`nova-construccion`). El anteproyecto es donde se piensa; ARQUITECTURA.md es donde se registran las decisiones ya
tomadas.

## Por qué existe
Hasta ahora pasábamos del PRD al código y la lógica de negocio, los datos y los casos límite se descubrían programando
(lo caro). El anteproyecto obliga a pensarlos antes y le da al usuario (y al cliente) un documento con diagramas que se
puede revisar y firmar.

## Qué lleva según el tamaño
| | S | M | L |
|---|---|---|---|
| Resumen, lógica de negocio, requisitos, stack, arquitectura, datos, analítica, riesgos, plan de pruebas, estimación, decisiones | sí | sí | sí |
| Glosario, RNF, EIPD/transferencias, cuadro de mando | no | sí | sí |
| Diagramas | C4 contexto, ER, actividad | + C4 contenedores, casos de uso, clases, secuencia, estados, despliegue | + C4 componentes y ≥ 2 secuencias |
| Estimación | rango de horas | PERT (optimista/probable/pesimista) | PERT + contingencia |

En S el anteproyecto se recomienda pero no bloquea; en M y L sin él validado no se programa.

## Cómo se hace (comandos)
`<H>` = `<NOVA_HOME>/antigravity/herramientas/construccion`

1. **Esqueleto** desde el PRD aprobado (rellena actores, RF, RNF, fuera de alcance y riesgos del PRD):
   ```
   <PYTHON> "<H>/anteproyecto.py" nuevo "<raiz>" --tamano M --nombre "App de reservas" [--encargo "texto o ruta"]
   ```
   Escribe `<raiz>/docs/ANTEPROYECTO.md`. No pisa uno que ya exista (con `--forzar` mueve el viejo a `_backups`).
2. **Rellénalo.** Cada `{{...}}`, cada `[PENDIENTE]` y cada diagrama con `%% EJEMPLO` es trabajo por hacer. Reglas:
   - Lógica de negocio con las palabras del cliente: actores, el proceso principal de principio a fin, reglas
     comprobables ("RN-01: una reserva no puede solaparse...") y casos límite (doble clic, cupo lleno, sin conexión,
     fechas pasadas, pago fallido). Si no sabes una regla, **pregúntala** (todas juntas, una vez): no la inventes.
   - Stack: cada pieza con su **porqué** (según requisitos, tamaño y quién lo mantiene) y la alternativa descartada.
     Por defecto lo de `ESTANDAR_CONSTRUCCION.md` (monolito modular).
   - Diagramas en Mermaid dentro del documento. La segunda línea de cada bloque dice qué es:
     `%% diagrama: casos_uso | clases | secuencia | actividad | estados | despliegue | er | c4_contexto |
     c4_contenedores | c4_componentes`. Casos de uso con `flowchart` (actores `[/x/]`, casos `([x])`), C4 con
     `C4Context`/`C4Container`/`C4Component`, ER con `erDiagram`. Para el dominio, `gemini-clean-architecture` y `gemini-system-architect`; para el
     modelo de datos, `gemini-database-mastery`.
   - Data analytics: qué preguntas responde, qué datos y de dónde, dónde se guardan (OLTP, réplica, almacén), KPIs con
     fórmula/fuente/frecuencia/responsable y RGPD (base jurídica, cookies, plazos).
   - **Plan de pruebas (24/12):** qué pruebas grandes necesita esta app. Rellena los 8 datos (usuarios normal y pico, qué
     guarda, login, varios clientes, si se compra o reserva, internet, fechas fuertes). **El que no sepas, pregúntaselo
     al usuario; no lo inventes** (todos juntos, una vez). Luego `anteproyecto.py plan "<raiz>" --escribir` pone la tabla: carga,
     revisión de seguridad, pentest y estrés, con SÍ / BÁSICA / NO, por qué, capa y cuándo se repite. Si no puedes ejecutar
     Python, usa el criterio de abajo y dilo. Obligatorio en M y L; en S, recomendado.
   - Riesgos con probabilidad × impacto (1-5) y mitigación; estimación PERT E = (O + 4M + P) / 6 en M/L.
3. **Compruébalo** hasta que dé 0:
   ```
   <PYTHON> "<H>/anteproyecto.py" comprobar "<raiz>"
   ```
   Dice **todo** lo que falta de una vez (sección, diagrama o pendiente, con su línea): arréglalo de una pasada. Cada
   bloque Mermaid se dibuja de verdad con mermaid-cli; tarda (hasta 1-2 min la primera vez; lo ya validado se
   recuerda), no lo interrumpas. Si pone **«NO validados»** / «NO VALIDADO», solo se ha hecho una revisión básica:
   no digas que los diagramas están bien; di el motivo del aviso. Ejecuta `comprobar` antes de pedir la validación:
   así el sellado del hook es inmediato.
4. **Exporta** para el usuario o el cliente (Word/PDF):
   ```
   <PYTHON> "<H>/anteproyecto.py" diagramas "<raiz>/docs/ANTEPROYECTO.md"
   <PYTHON> "<NOVA_HOME>/nova_core/redactar.py" exportar --carpeta "<carpeta del guion>"
   ```
   Guion del redactor: `{"tipo": "anteproyecto", "titulo": "...", "archivo": "docs/ANTEPROYECTO.md"}`
   (`redactar.py tipos anteproyecto` da el ejemplo). Sin mermaid-cli los diagramas salen como código Mermaid con una
   nota; con él, como imagen.
   **Antes de entregar:** cada estado y campo que uses en reglas, casos límite y KPI debe existir en el modelo de
   datos y en el diagrama de estados; `comprobar` avisa («Coherencia:») si no. Los avisos no bloquean, pero arréglalos.
5. **Pide la validación al usuario** con el resumen (alcance, stack, diagramas clave, riesgos altos, estimación) y las
   decisiones abiertas. Queda validado cuando el usuario escribe **«apruebo el anteproyecto»**. El sello
   (`docs/.anteproyecto_aprobado.json`) lo pone el hook, **nunca tú**: no lo escribas, no lo copies, no lo edites. Si
   cambias el documento después, hay que volver a validarlo.
6. **Antes de la primera línea de código:**
   ```
   <PYTHON> "<H>/anteproyecto.py" estado "<raiz>"
   ```
   Si no da 0 (PRD y anteproyecto validados y sin cambios), no programes. Luego `arquitectura.py` pasa las decisiones
   a ADR.

## Criterio del plan de pruebas (lo aplica `plan_pruebas.py`)
| App | Revisión de seguridad | Pentest | Estrés |
|---|---|---|---|
| Web de presentación (sin datos ni login) | básica | no | no |
| App interna pequeña | sí | si guarda datos personales | casi nunca (solo si pasan de 20 a la vez) |
| Tienda o reservas | sí | sí | sí |
| Login con facturas o varios clientes | sí | siempre: que uno no vea lo de otro | si pasan de 20 a la vez |
| Pagos, salud o menores | sí | sí, mejor externo | sí |

Orden, en una copia con datos falsos y antes de publicar: seguridad, pentest, arreglar, estrés, publicar. Se repite el pentest
al tocar login, permisos, pagos, subida de archivos o una API nueva; el estrés, antes de campañas o si crecen los usuarios.
Al validar el QA final (`qa.py nivel3 --validar`), avisa de lo decidido que esté sin hacer; no bloquea.
Sin anteproyecto: `plan_pruebas.py --normal 5 --pico 40 --datos personales --login si ...` da la misma tabla.
El tipo `plan_pruebas` del redactor es el documento formal con los casos (CP-01...) para entregar; se escribe a partir de esto.

## Lo que NO es
- No es el PRD (qué y para quién): el anteproyecto es el cómo, y enlaza los RF y escenarios del PRD sin reescribirlos.
- No es documentación para rellenar por rellenar: si en un S un diagrama no aporta nada, el S ya no lo pide.
- No es un permiso para inventar: lo que no esté claro va a "Decisiones abiertas" y se pregunta.
