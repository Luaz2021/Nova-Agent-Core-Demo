---
name: estructura-proyectos
description: "Como estructurar un proyecto KISS segun su tipo y tamano (Java consola, Java Swing MVC, Java+JDBC, Android XML, Spring Boot, web), como arreglar sin romper (AGENTS.md, cambio minimo, contrato) y, si es de CLIENTE o de TRABAJO, la organizacion profesional (plantilla, fechas en Trello, mapa de zonas, specs, ADR, despliegue, costes e incidentes con quien metio cada fallo). Usar al crear un proyecto, reorganizarlo o antes de arreglar codigo existente."
---

# Estructura de proyectos (KISS, como lo hacen los profesionales)

El usuario es anti codigo espagueti y usa KISS: **la estructura justa para el tamano del proyecto**, ni mas ni menos.
Capas y modulos se anaden cuando el proyecto crece, no "por si acaso" (lo mismo recomienda la guia de arquitectura de
Android: modulos solo cuando la app crece).

## 1. Antes de crear o mover nada
- Proyecto que YA existe: **respeta su estructura**. Solo se reorganiza si el usuario lo pide.
- Practica de clase (`practica_*`, `entregable_*`): la estructura la marca el enunciado / el profe. Propon, no impongas.
- Lee el `AGENTS.md` de la raiz del proyecto si existe (punto 4).

## 2. Plantillas por tipo (empezar por la mas pequena que sirva)
**Java consola (ejercicio):** `src/Main.java` + 1-2 clases. Paquetes solo si hay mas de ~5 clases.

**Java Swing MVC (Eclipse/WindowBuilder):**
```
src/main/java/
  db/Conexion.java            conexion
  controller/XController.java SQL + logica (sin javax.swing)
  model/X.java                solo si hace falta un objeto (p. ej. Usuario)
  view/ventana_x.java         WindowBuilder (sin java.sql)
```
**Java + JDBC sin interfaz:** `db/`, `dao/` (o `controller/`), `model/`, `Main.java`.

**Android con XML:** ver `android-views-xml` (Activities en el paquete raiz; `ui/`, `data/`, `util/` solo al crecer).

**Spring Boot:** `controller/`, `service/`, `repository/`, `dto/`, `entity/` (ver `spring-layered-architecture`).
Por funcionalidad (`usuarios/`, `pedidos/` con sus capas dentro) cuando hay varias areas grandes.

**Web estatica:** `index.html`, `css/`, `js/`, `img/` (o la estructura del estudio web).

Reglas comunes: un archivo = una responsabilidad; nombres que dicen lo que hacen; sin carpetas vacias "para el
futuro"; recursos (textos, colores, config) fuera del codigo.

## 3. Arreglar sin romper (codigo existente / "legacy")
1. **Localiza** el trozo danado (lee solo lo necesario: buscar, leer rango de lineas).
2. **Contrato**: escribe en 1-3 lineas que NO debe cambiar (comportamiento, nombres publicos, ids del XML, firmas
   que usa la vista...). Si hay tests o se puede probar a mano, comprueba antes como funciona.
3. **Cambio minimo** con `edit_file` sobre ese trozo. Nunca reescribir el archivo entero para cambiar unas lineas
   (el hook lo mide). Nada de "ya que estoy, lo modernizo".
4. **Verifica**: compila / ejecuta / prueba lo del contrato. Si algo mas se rompio, se arregla ANTES de decir listo.
5. Si el arreglo bueno exige reestructurar: **pregunta** al usuario con el porque, no lo hagas por tu cuenta.

## 4. AGENTS.md del proyecto (el estandar de la industria)
Archivo corto (< 40 lineas) en la raiz del proyecto, que lee cualquier agente. Proponlo al usuario si no existe;
no lo crees sin su visto bueno en practicas. Contenido practico, no filosofia:
```markdown
# <Proyecto>
## Que es
Una linea (p. ej. "Practica DAM: gestion de notas con Swing + MySQL").
## Como se ejecuta / compila
- Eclipse: Run sobre view/login_general.java   (o: gradlew assembleDebug / mvn spring-boot:run)
- BD: MySQL local, base notas_ue (script en sql/)
## Estructura
- db/ conexion · controller/ SQL y logica · view/ ventanas WindowBuilder
## Reglas
- La vista no importa java.sql; el controller no importa javax.swing.
- Cambios minimos; no modernizar el estilo del curso.
## No tocar
- (archivos generados, plantillas del profe, etc.)
```

## 5. Tipo de proyecto (decidir ANTES de crear nada)
| Tipo | Detonante | Que lleva |
|---|---|---|
| `uni` | `practica_*`, `entregable_*`, hay enunciado | Lo que pida el enunciado + AGENTS.md corto (punto 4). Trello solo con la fecha del profe |
| `prueba` | Para el usuario, un amigo o un experimento; carpeta en `scratch/` | KISS (puntos 1-4). Despliegue a 0 EUR (`index-security-deploy`) |
| `cliente` | Le PAGAN al usuario: presupuesto, pago, cliente con nombre | Seccion 6 completa, con `docs/COSTES.md` |
| `trabajo` | La empresa que le contrata: repo de una organizacion ajena, "me han mandado en el curro" | Seccion 6 en modo trabajo (manda la empresa) |
- Manda lo que diga el usuario: `Modo encargo [cliente|trabajo|uni|prueba]: ...`. Sin etiqueta, por las pistas; si no
  cuadran, UNA pregunta con los 4 tipos antes de crear nada.
- El tipo se escribe en la 1a linea del AGENTS.md (`**Tipo:** ...`) y en la ficha `proyectos/<nombre>/README.md`.
- Puede subir de tipo (la web del amigo pasa a ser de pago -> `cliente`): se anade lo que falte, no se rehace.

## 6. Proyecto profesional (`cliente` o `trabajo`)
Plantilla: `<NOVA_HOME>/antigravity/almacen/skills/estructura-proyectos/plantilla_profesional/` (lee su `LEEME_PLANTILLA.md`).
Plantillas de las 7 capas (15/12), segun el `tamano` del qa.json: capas 01/02 en `plantilla_profesional/docs/` (PRD, aceptacion Gherkin, modelo de datos, contrato API, STRIDE); capa 05 en `plantillas_despliegue/` (Python/Node: Dockerfile, compose, CI, vuelta atras); capas 06/07 en `plantillas_produccion/` (logs JSON, backups con restauracion, runbooks, SLO, postmortem). Proyecto ya empezado: primero `herramientas/proyecto/diagnostico_capas.py <raiz>`.
Objetivo: cumplir fechas, saber que hace cada zona, desplegar sin ser experto y, si algo falla, saber DONDE y QUIEN
lo metio (el usuario, Nova, Claude o externo). El usuario pide segunda opinion de todo: Claude entra como jefe/revisor.
1. **Preguntas (una sola tanda):** cliente/empresa, que hace en 2 frases, FECHA DE ENTREGA REAL, stack, donde se
   despliega, tablero de Trello. En `trabajo` ademas: rama asignada, ticket/spec, si la empresa permite IA con su
   codigo (si NO: Nova solo ayuda con dudas generales, nunca con su codigo).
2. **Montar la plantilla** (`AGENTS.md.plantilla`, `CLAUDE.md.plantilla`, `GEMINI.md.plantilla`: al copiarlos se
   les quita el `.plantilla`):
   - `cliente`: todo dentro del repo (sin `LEEME_PLANTILLA.md`). Rellenar los `{{...}}` que se sepan.
   - `trabajo`: NO se sube nada al repo de la empresa. `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` locales y anadidos a
     `.git/info/exclude`; `docs/` (MAPA, ENTREGAS, specs, adr, incidentes, despliegue) en `proyectos/<nombre>/docs/`.
     Sin `COSTES.md`. Si la empresa ya tiene sus docs/ADR, se usan los suyos.
3. **Primeros documentos:** ADR del stack (monolito modular salvo motivo real), ADR de donde se despliega, la spec de
   lo primero que se construye, MAPA con las zonas previstas. `cliente`: `COSTES.md` con el presupuesto aprobado
   (el presupuesto en si sale de `redactar.py`, tipo `presupuesto`).
4. **Fechas:** desde la entrega real hacia atras, con margen (~20 %, lo decide el usuario). Hito temprano obligatorio:
   esqueleto DESPLEGADO aunque este vacio. Tarjetas con `herramientas/trello/trello.py crear-tarjeta ... --vence`
   SOLO tras el OK del usuario; copia de los hitos en `ENTREGAS.md`.
5. **Mientras se trabaja:** spec antes que codigo; ADR por decision; MAPA en el mismo cambio (columna "Hecha por");
   gasto nuevo -> `COSTES.md` (avisar al 80 % del presupuesto); cambio de fecha -> Trello + `ENTREGAS.md` con motivo.
6. **`trabajo` con rama asignada:** Nova programa en una rama LOCAL `nova/<tarea>` que no se sube; el usuario revisa
   diff y tests y lo pasa a su rama. Nunca push a main/master/develop ni a otra rama (el hook lo frena si el AGENTS.md
   dice `**Tipo:** trabajo`). Sus tests y linter en local antes de subir; integrar con la principal como diga la
   empresa; sin `--force`; entrega por pull request; solo archivos de la spec.
7. **Incidentes (lo mas importante para el usuario):** fallo que cueste mas de unos minutos o llegue al cliente ->
   ficha en `docs/incidentes/` con la plantilla. **Quien lo metio, sin maquillar: si fue Nova, pone Nova.** Por que
   no lo pillo nada antes y la regla nueva (a `AGENTS.md` + indice y recuento del README de incidentes).
8. **Cierre de cada sesion:** 2-3 lineas: zonas que cambiaron, incidentes nuevos, fechas frente a `ENTREGAS.md`.

## 7. Proyectos reales: 3 carpetas en la raiz
- `1_legado/`: branding y material de partida: `marca/` (logo, tipografia, voz, identidad), `material_cliente/`
  (fotos y videos que da el cliente) y `referencias/` (especificacion, referencias, direccion de arte). Si el cliente
  no tiene material, se genera con IA y se deja aqui. Solo se anade; el material del cliente no se edita.
- `2_versiones/`: una carpeta por version (`v1_...`, `v2_...`). Aqui se trabaja. `coordinacion/` guarda los .md y
  .txt entre IAs y agentes (planes, encargos, traspasos), con fecha. `pruebas/` guarda SEO, legal, seguridad
  (pentest, solo en un laboratorio local aislado) y accesibilidad, con sus informes y capturas.
- **REGLA QA (12/12/2026):** las pruebas y el QA de un proyecto (capturas, informes, revisiones) se crean en
  `2_versiones/pruebas/<AAAAMMDD>_<tema>/` del PROPIO proyecto, **nunca en el scratch**. Cuando Claude lo ha
  verificado y el usuario lo APRUEBA, esa carpeta de pruebas se aparta (a `_backups/borrados/<fecha>/`): no se acumula.
  Solo queda el informe final corto si el usuario lo pide.
- `3_final/`: COPIA de la version que el usuario APRUEBA; es lo que se publica o despliega. **Nunca se edita
  directamente:** se cambia en `2_versiones/vX`, se aprueba y se vuelve a copiar (sin backups, capturas ni material
  que no se use). Despues de copiar, se abre en local y se comprueba que hay 0 recursos rotos.
- `AGENTS.md` en la raiz explica las 3 carpetas y cual es la version oficial.
- Mover, nunca borrar. Si hay git: `git mv`, o `mv` normal cuando hay cambios sin commit.

## Definicion de hecho
- La estructura cabe en una frase, cada archivo tiene un sitio obvio, compila, y el cambio fue el minimo.

## 8. Proyecto real con varios agentes (19/12/2026)
Problema: en un proyecto real trabajan la Nova del usuario, otras IA y la de un compañero sin estos hooks; un agente
sin contexto rompió trabajo ya probado. El AGENTS.md solo como documentación no basta: hacen falta plano,
estado, registro por sesión y una guardia en el repo.
- **3 archivos en la raíz** (plantillas `PLANO.md`, `ESTADO.md`, `DOCUMENTACION.md` en `plantilla_profesional/`; se copian sin `.plantilla`):
  `PLANO.md` (IAs: objetivo, fases, tabla rol→modelo→tarea→archivos→comprobación, zonas delicadas y bloque ```nova-zonas```),
  `ESTADO.md` (IAs: fases, qué está hecho, tests con fecha y número real), `DOCUMENTACION.md` (humanos).
  `AGENTS.md` queda CORTO e imperativo: manda leer PLANO, ESTADO y las últimas sesiones, no tocar lo delicado y dejar sesión.
- **Sesiones:** un archivo por sesión en `coordinacion/sesiones/` (`2_versiones/coordinacion` si hay 3 carpetas; si no, `coordinacion/`
  en la raíz del repo). Sin git notes ni metadatos en el commit: el commit queda limpio. Herramienta
  `antigravity/herramientas/proyectos/nova_sesion.py`: `iniciar <ruta>` (resumen + CAMBIOS SIN REGISTRAR, los delicados marcados),
  `cerrar <ruta> --agente --modelo --rol --resumen [--tests] [--pendiente]`, `fase <ruta> --nombre` (resume en ESTADO y archiva
  en `sesiones/_archivo/<fase>/`) y `revisar <ruta> [--base rama]` (exit 1 si hay delicadas tocadas sin sesión que las declare).
  Un commit que no sale en ninguna sesión es un "cambio sin registrar" (típico del compañero): se avisa.
- **Guardia del repo** (plantillas, no se instalan solas): copiar `nova_sesion.py` a `tools/nova_sesion.py` del repo y
  `.github/workflows/guardia-nova.yml.plantilla` a `.github/workflows/guardia-nova.yml` (tests + `revisar --base`);
  `CODEOWNERS.plantilla` a `.github/CODEOWNERS` (zonas delicadas y tests → el usuario); opcional `pre-commit.plantilla` a
  `.git/hooks/pre-commit` (mira solo lo preparado: la sesión se añade con `git add`). **Lo hace el usuario en la web de GitHub:** Settings → Branches → regla sobre la rama principal con
  "Require a pull request", "Require review from Code Owners" y "Require status checks" (`guardia-nova`); sin eso la guardia avisa pero no bloquea.
- **`cliente`:** PLANO, ESTADO, DOCUMENTACION y sesiones pueden ir al repo. **`trabajo`:** PLANO, ESTADO y sesiones solo en
  local (`.git/info/exclude` o la ficha de Nova); `DOCUMENTACION.md` sí puede ir al repo si la empresa lo acepta. Sin repo de la
  empresa que acepte `.github`, la guardia no se instala (queda `revisar` en local).
- **Regla para el ORQUESTADOR (Claude/Nova):** escribir el PLANO (rol → modelo → archivos) ANTES de repartir subagentes; ejecutar
  `nova_sesion.py iniciar` al empezar y `cerrar` al acabar (también los subagentes dejan su sesión); no dar una fase por hecha sin
  tests reales (comando y número en ESTADO.md); al cerrar una fase, `fase` y lo importante pasa a ESTADO.
- **Modelos por defecto al repartir (escalera 19/12/2026, a prueba; `invoke_subagent` con `Model` explicito):** orquestador Neon Medium;
  lector/tester Hydrogen Low (tester Medium si el fallo es de entorno); programador Helium Medium; revisor/zona delicada Helium High;
  muy delicado o ciberseguridad en proyecto real Neon High; Carbon solo para parcheo en vivo en pentest. Escribe esos modelos en la
  tabla "Reparto de trabajo" del PLANO. Python: solo el de Nova (`<PYTHON>`, el de `nova_env`) o `uv run --with <pkg>`; si falta un paquete, pide permiso al usuario.
