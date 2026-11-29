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

## 5. Tipo de proyecto (decidir ANTES de crear nada; 29/11, el usuario)
| Tipo | Detonante | Que lleva |
|---|---|---|
| `uni` | `practica_*`, `entregable_*`, hay enunciado | Lo que pida el enunciado + AGENTS.md corto (punto 4). Trello solo con la fecha del profe |
| `prueba` | Para el usuario, un amigo o un experimento; carpeta en `scratch\` | KISS (puntos 1-4). Despliegue a 0 EUR (`index-security-deploy`) |
| `cliente` | Le PAGAN al usuario: presupuesto, pago, cliente con nombre | Seccion 6 completa, con `docs\COSTES.md` |
| `trabajo` | La empresa que le contrata: repo de una organizacion ajena, "me han mandado en el curro" | Seccion 6 en modo trabajo (manda la empresa) |
- Manda lo que diga el usuario: `Modo encargo [cliente|trabajo|uni|prueba]: ...`. Sin etiqueta, por las pistas; si no
  cuadran, UNA pregunta con los 4 tipos antes de crear nada.
- El tipo se escribe en la 1a linea del AGENTS.md (`**Tipo:** ...`) y en la ficha `proyectos\<nombre>\README.md`.
- Puede subir de tipo (la web del amigo pasa a ser de pago -> `cliente`): se anade lo que falte, no se rehace.

## 6. Proyecto profesional (`cliente` o `trabajo`)
Plantilla: `<NOVA_HOME>\antigravity\almacen\skills\estructura-proyectos\plantilla_profesional\` (lee su `LEEME_PLANTILLA.md`).
Objetivo: cumplir fechas, saber que hace cada zona, desplegar sin ser experto y, si algo falla, saber DONDE y QUIEN
lo metio (el usuario, Nova, Claude o externo). El usuario pide segunda opinion de todo: Claude entra como jefe/revisor.
1. **Preguntas (una sola tanda):** cliente/empresa, que hace en 2 frases, FECHA DE ENTREGA REAL, stack, donde se
   despliega, tablero de Trello. En `trabajo` ademas: rama asignada, ticket/spec, si la empresa permite IA con su
   codigo (si NO: Nova solo ayuda con dudas generales, nunca con su codigo).
2. **Montar la plantilla** (`AGENTS.md.plantilla`, `CLAUDE.md.plantilla`, `GEMINI.md.plantilla`: al copiarlos se
   les quita el `.plantilla`):
   - `cliente`: todo dentro del repo (sin `LEEME_PLANTILLA.md`). Rellenar los `{{...}}` que se sepan.
   - `trabajo`: NO se sube nada al repo de la empresa. `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` locales y anadidos a
     `.git\info\exclude`; `docs\` (MAPA, ENTREGAS, specs, adr, incidentes, despliegue) en `proyectos\<nombre>\docs\`.
     Sin `COSTES.md`. Si la empresa ya tiene sus docs/ADR, se usan los suyos.
3. **Primeros documentos:** ADR del stack (monolito modular salvo motivo real), ADR de donde se despliega, la spec de
   lo primero que se construye, MAPA con las zonas previstas. `cliente`: `COSTES.md` con el presupuesto aprobado
   (el presupuesto en si sale de `redactar.py`, tipo `presupuesto`).
4. **Fechas:** desde la entrega real hacia atras, con margen (~20 %, lo decide el usuario). Hito temprano obligatorio:
   esqueleto DESPLEGADO aunque este vacio. Tarjetas con `herramientas\trello\trello.py crear-tarjeta ... --vence`
   SOLO tras el OK del usuario; copia de los hitos en `ENTREGAS.md`.
5. **Mientras se trabaja:** spec antes que codigo; ADR por decision; MAPA en el mismo cambio (columna "Hecha por");
   gasto nuevo -> `COSTES.md` (avisar al 80 % del presupuesto); cambio de fecha -> Trello + `ENTREGAS.md` con motivo.
6. **`trabajo` con rama asignada:** Nova programa en una rama LOCAL `nova/<tarea>` que no se sube; el usuario revisa
   diff y tests y lo pasa a su rama. Nunca push a main/master/develop ni a otra rama (el hook lo frena si el AGENTS.md
   dice `**Tipo:** trabajo`). Sus tests y linter en local antes de subir; integrar con la principal como diga la
   empresa; sin `--force`; entrega por pull request; solo archivos de la spec.
7. **Incidentes (lo mas importante para el usuario):** fallo que cueste mas de unos minutos o llegue al cliente ->
   ficha en `docs\incidentes\` con la plantilla. **Quien lo metio, sin maquillar: si fue Nova, pone Nova.** Por que
   no lo pillo nada antes y la regla nueva (a `AGENTS.md` + indice y recuento del README de incidentes).
8. **Cierre de cada sesion:** 2-3 lineas: zonas que cambiaron, incidentes nuevos, fechas frente a `ENTREGAS.md`.

## Definicion de hecho
- La estructura cabe en una frase, cada archivo tiene un sitio obvio, compila, y el cambio fue el minimo.
