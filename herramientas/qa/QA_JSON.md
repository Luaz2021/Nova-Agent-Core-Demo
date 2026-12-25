# qa.json: como le dices a Nova que probar tu proyecto (QA nivel 1)

`qa.py nivel1` busca `qa.json` en la raiz del repo; si no, en `<proyectos de Nova>\<nombre>\qa.json` (para repos
ajenos donde no se escribe). Plantilla vacia: `qa.plantilla.json`. Sin qa.json, el QA hace lo que puede (lint,
secretos, tests, web por deteccion), da `INCOMPLETO` y, si detecta algo concreto del proyecto (vistas Flet reales,
`qa_vistas.py`, API http.server/FastAPI/Flask con su arranque, tests, html), deja `qa.sugerido.json` con eso en la
carpeta del informe; lo que no puede deducir va en `_notas`. Si no detecta nada concreto NO lo escribe (nunca rutas
inventadas).

## Nivel 1 ligero (14/12, "el chef prueba su plato")
- Prueba **lo del encargo** (lo sin commitear, o `--archivos`), no el proyecto entero. Si va bien imprime **1 linea**
  (`QA NIVEL 1: OK · N archivos · tests ... · humo ... (S s)`); el detalle solo cuando falla.
- **Una pasada al cerrar**, no en cada cambio: la puerta del hook solo la exige cuando Nova dice "hecho/listo/...".
  Si no cambiaste nada desde el ultimo sello OK, no se repite (`--forzar` para repetir).
- **Tiempo maximo** por pasada: `--max-segundos` > `"max_segundos"` del qa.json > `NOVA_QA_MAX_S` > 90 s. Si se pasa,
  corta y lo dice en 1 linea (`CORTADO`, cuenta como INCOMPLETO, no como OK).
- **Candado** (proyecto real): Nova no puede editar `herramientas/qa/` ni los sellos, ni **debilitar** su qa.json
  (bajar clics, quitar vistas/roles/endpoints/flujos/comprobaciones, apagar booleanos, ampliar listas de "ignorar")
  sin el OK del usuario en su mensaje. Endurecerlo si puede. Auditorias y QA nivel 2/3: al cerrar, no mientras construye.

## Reglas de oro
- **Nunca valores secretos.** Las cuentas son SOLO nombres de variables de entorno (`*_env`). Si una clave con pinta
  de secreto (password, token, secret, clave, api_key...) lleva un valor escrito, o un valor parece un secreto real
  (AKIA..., sk-..., ghp_..., JWT, clave privada, `://usuario:clave@`), el QA da `FALLA` (sin imprimir el valor).
- `entorno` son variables no secretas; admite `{proyecto}`, `{fixtures}`, `{tmp}`.
- El backend usa la config del propio proyecto: el QA no puede bloquear hosts de produccion. Apunta `entorno` a una BD de pruebas.

## Campos
| Campo | Para que |
|---|---|
| `nombre` | Nombre del proyecto |
| `tamano` | `"S"` (CRUD, web simple), `"M"` (producto con usuarios y roles) o `"L"` (grande, produccion real). Sin clave = sin decidir: no se aplica ninguna puerta de las 7 capas. Nova lo PROPONE al empezar y lo fija el hook cuando el usuario escribe "tamano M" (Nova no cambia esta clave en un proyecto real; bajarla debilita el qa.json). Lo leen `nova_core/nova_tamano.py` y las puertas (ver abajo) |
| `plataformas` | `flet`, `backend`, `web`, `flutter` (se suman a las detectadas por archivos) |
| `python` | Python del proyecto (relativo a la raiz): su entorno virtual (`.venv`; vale en los tres sistemas) o la ruta del ejecutable. Orden: `NOVA_QA_PYTHON` > este > `.venv` > `venv` |
| `rutas_codigo` | Carpetas con codigo del proyecto (un .py tocado ahi y no reclamado por una vista/endpoint prueba todo) |
| `entorno` | Variables de entorno para tests, humo y backend |
| `cuentas` | `{rol: {usuario_env, clave_env, token_env}}`: nombres de variables de entorno. `token_env` lo usa el humo de backend (`Authorization: Bearer`) |
| `roles` | `{rol: {sesion: {...}, red: [...]}}` que usa `humo_flet.py` |
| `fixtures` | Carpeta de datos de prueba (se pasa a `humo_flet.py --fixtures`) |
| `flet.vistas` | `{nombre, modulo, funcion, args, roles, archivos}`: vistas que abre el humo. Se prueban si se toca su modulo o alguno de sus `archivos`. Si falta o esta vacia y existe `<raiz>/qa_vistas.py`, se autodescubren (ver abajo). Sin `args`, se pasan `page` y `sesion` segun los parametros que acepte la funcion |
| `flet.red_falsa`, `explorar_clics`, `max_clics`, `textos_error` | Los lee `humo_flet.py` |
| `backend.arranque` | Comando con `{python}` y `{puerto}` (puerto libre) |
| `backend.cwd`, `backend.health` | Carpeta de arranque (relativa) y ruta de salud (30 s de espera) |
| `backend.endpoints` | `{metodo, ruta, roles, espera, archivos, cuerpo?}`. Solo se llaman los de `archivos` tocados. `roles` incluye `anonimo` (sin token). Un rol sin token en su variable va a "no cubierto" |
| `web.rutas`, `web.url` | Paginas; con `url` se revisa esa URL en vez de los .html |
| `tests.comando` | Lista (o texto) con el comando de tests; `null` = tests `test_*.py` que importen (directa o transitivamente) lo tocado, o lo nombren |
| `listas` | Listas de comprobacion que aplican (`listas/<tipo>.md` sin .md): `web`, `panel_admin`, `app_flet`, `movil`, `escritorio`, `api_backend`, `datos_ia`. Las usa `qa.py nivel3`. Si falta se deducen de `plataformas` (con aviso) |

## Que hace cada paso y que cuenta como error
1. **Lint** (`orquestador.py revisar-sin-fix`, nunca reescribe): error = sintaxis / nombres sin definir; el resto son avisos.
   Al final, **tipos** (`tipos.py`, con `ty`): solo informa, 5 lineas por archivo como mucho; sin `ty` se salta.
2. **Secretos** (`entropy_secret_scanner.py` por archivo tocado): cualquier hallazgo = FALLA.
3. **Tests**: pytest si esta en el Python del proyecto; si no, unittest; tests estilo pytest sin pytest = "no cubierto".
4. **Humo**: flet (`humo_flet.py`), web (`revisar.py`: un REVISAR cuenta como error), backend (arranca, llama endpoints, apaga siempre), flutter (`flutter analyze`).

## Resultado
`OK` (0) sin errores · `FALLA` (1) algun error · `INCOMPLETO` (2) sin errores pero falta qa.json o no se pudo hacer el humo
de una plataforma tocada. El informe `INFORME_QA_N1_<fecha>.md/.json` y el sello `.qa_sello.json` van a
`<raiz>\2_versiones\pruebas\qa\` (proyecto propio) o `<proyectos de Nova>\<nombre>\pruebas\qa\` (repo ajeno).
El informe acaba siempre con `## No cubierto`.

## Humo de Flet: que puede devolver una vista
- **Devuelve `ft.View`** (o un control, que se envuelve en una View): lo habitual.
- **Patron `main(page)`**: la funcion anade controles a `page` (`page.add`, `page.controls`, `page.views`, `page.appbar`...)
  y devuelve `None`. Es valido: la pagina entera se serializa y explora como vista (incluida la exploracion de clics,
  que rehace `main(page)` con una pagina nueva por camino). Solo es error si devuelve `None` **y** no anadio nada a la
  pagina. Ejemplo: `{"nombre": "app", "modulo": "ui_flet.app", "funcion": "main"}` (sin `args`: se pasa solo `page`).
  `main(page)` suele leer de la capa de datos: aplica la regla de datos de abajo.

## Adaptador oficial `qa_vistas.py` (vistas con parametros propios)
Muchas vistas no son `f(page, sesion)`: reciben paleta, listas, callbacks. Para eso se escribe `<raiz>/qa_vistas.py`
con una funcion publica `vista_<nombre>(page)` por vista. Si `qa.json` no tiene `flet.vistas` (o esta vacia), el humo
descubre solas todas las `vista_*` (con `page` como primer parametro; sin importar el modulo para listarlas) y las
prueba con todos los roles. Las que empiezan por `_` o no se llaman `vista_*` se ignoran. Si `flet.vistas` si esta
rellena, manda `qa.json` y `qa_vistas.py` solo se usa si alguna vista lo nombra como `modulo`.

**REGLA: los datos salen de la capa de datos del propio proyecto (sembrar una BD/almacen temporal con sus funciones de
repositorio), nunca inventados a mano: los inventados dan falsos `KeyError` o errores de formato.**

```python
# <raiz>/qa_vistas.py
import os, tempfile
import flet as ft
import config
config.DB_RUTA = os.path.join(tempfile.mkdtemp(prefix="qa_"), "qa.db")   # BD temporal, antes de importar datos

from datos import admin_repositorio, repositorio
from ui_flet.admin import tema
from ui_flet.admin.vista_reservas import construir_vista_reservas

repositorio.crear_tablas()                                   # sembrado con las funciones REALES del proyecto
uid = repositorio.crear_usuario("ana@x.test", "Ana", "600000001", "clave-de-prueba-qa")
admin_repositorio.crear_pista("Pista 1", 12.0)
repositorio.crear_reserva(uid, admin_repositorio.listar_pistas_admin()[0]["id"], "2026-12-14", 10)

def _nada(*_a, **_k):
    return None

def vista_reservas(page):
    reservas = admin_repositorio.listar_reservas_admin()     # lee lo sembrado, no una lista escrita a mano
    ctl = construir_vista_reservas(page, tema.obtener_paleta(False), reservas, {}, False, _nada, _nada)
    return ft.View("/reservas", [ctl])
```

## Donde senala el humo un error
`donde` apunta siempre a codigo del proyecto. Excepciones normales: el marco mas profundo dentro del proyecto (la vista,
no `qa_vistas.py` si hay uno mas hondo). Fallos del serializador de flet (p. ej. `TextField(multiline=True, min_lines=3,
max_lines=1)`, un `Dropdown` con `options` de `str`): la linea del proyecto que creo el control, aunque la excepcion
nazca dentro de `flet/core/` sin marcos del proyecto; el humo serializa cada control por separado para listar todos
los invalidos, no solo el primero. La pila completa (de dentro a fuera) va en `pila`.

## Ejemplo completo
Ver `qa.plantilla.json` (misma carpeta).

## Nivel 3: informe por listas (`qa.py nivel3`)
- `qa.py nivel3 --proyecto <ruta>` genera `QA_N3_<fecha>.md` en la carpeta del informe con TODOS los ids de las
  listas del proyecto en `PENDIENTE`.
- Se rellena cada id: `OK` + prueba (archivo de HOY: captura .png/.jpg/.webp, salida o archivo; o `ver abajo` con
  `### <id>` y la salida pegada en un bloque), `FALLA` + que falla, `NO APLICA` + motivo.
- `qa.py nivel3 --proyecto <ruta> --validar` -> `QA NIVEL 3: OK | CON_FALLOS | INCOMPLETO` (codigos 0/1/2; 3 = config
  invalida). El hook del Stop no deja decir "QA final OK" si esto no da OK (`qa_puerta_n3: false` lo apaga).
- Formato de las listas y como anadir puntos: `listas/LEEME.md`.

## Nivel 2: por partes (`qa.py nivel2`)
`qa.py nivel2 --proyecto <ruta> [--parte <nombre>] [--json] [--sin-flujos]` comprueba cada PARTE del proyecto al cerrarla
(sin `--parte`, todas). 1a linea `QA NIVEL 2: OK|FALLA|INCOMPLETO` y una linea por parte. Codigos: 0 OK, 1 FALLA,
2 INCOMPLETO, 3 config invalida (sin qa.json, sin `partes`, parte inexistente, secretos, estructura mala).

### Campos nuevos
```json
"partes": [
  {"nombre": "datos", "tipo": "capa", "carpetas": ["datos"]},
  {"nombre": "api", "tipo": "servicio", "carpetas": ["api", "servicios"]},
  {"nombre": "panel", "tipo": "pantalla", "carpetas": ["ui_flet/admin"], "flujos": ["admin_reservas"], "listas": ["app_flet", "panel_admin"]}
],
"contrato": {"openapi": "openapi.json | null", "openapi_url": "/openapi.json", "app": "paquete.modulo:app"},
"llamadas": [{"metodo": "GET", "ruta": "/api/reservas", "campos": ["id", "fecha"], "parte": "panel", "roles": ["admin"]}],
"flujos": [{"nombre": "admin_reservas", "rol": "admin", "tipo": "flet|web", "vista": "login", "url": "/login",
            "pasos": [{"rellenar": "Correo", "valor_env": "QA_ADMIN_USUARIO"}, {"rellenar": "Clave", "valor_env": "QA_ADMIN_CLAVE"},
                      {"clic": "Entrar"}, {"espera_texto": "Reservas"}, {"clic": "Nueva reserva"}, {"espera_texto": "Guardada"}]}]
```
| Campo | Para que |
|---|---|
| `partes[].tipo` | `capa` (datos, dominio), `servicio` (API, logica) o `pantalla` (UI). Una `pantalla` sin flujos da INCOMPLETO |
| `partes[].carpetas` | Carpetas relativas a la raiz (sin `..`). Un archivo en varias partes cuenta en todas. `"."` = todo el proyecto |
| `partes[].flujos` | Nombres de `flujos` que se ejecutan para esa parte |
| `partes[].listas` | Listas de la parte (`listas/<tipo>.md`); si falta, las de `listas` del proyecto |
| `contrato.openapi` | Archivo OpenAPI (JSON) en el repo. Orden de busqueda: archivo, `contrato.app`, `openapi_url` pedido al backend arrancado (por defecto `/openapi.json`) y por ultimo `backend.endpoints` (contrato sin esquema de respuesta) |
| `contrato.app` | `paquete.modulo:app` (FastAPI): se importa con el Python del proyecto y se lee `app.openapi()` |
| `llamadas` | Llamadas del front que Nova no puede deducir del codigo. `parte` (sin ella: las partes `pantalla`), `campos` (campos de la respuesta que la vista usa; admite `a.b`), `roles` (para la respuesta real; por defecto los del endpoint o `anonimo`) |
| `flujos` | Flujo corto por rol. `tipo: flet`: `vista` = nombre de una vista de `flet.vistas` o `vista_*` de `qa_vistas.py`; pasos `rellenar`, `clic`, `espera_texto`. `tipo: web`: `url` (ruta sobre `web.url` o sobre el backend arrancado) y pasos `ir`, `rellenar`, `clic`, `espera_texto`, `espera_url` |

**Credenciales:** `rellenar` lleva `valor_env` (NOMBRE de una variable de entorno) o `valor` (solo datos no secretos). Un
`valor` en un campo que parece contrasena/secreto (Clave, Contrasena, Token...) es FALLA de configuracion (codigo 3).
Variable ausente = ese flujo no se ejecuta ("no cubierto", parte INCOMPLETO, nunca error). El valor nunca va a los informes.

### Que hace por cada parte
1. **Conexiones.** Llamadas del front (las de `llamadas` + las detectadas en los `.py/.js/.ts` de las carpetas: `requests`/`httpx`
   `.get/.post/...`, `.request(metodo, url)`, `urllib` `Request`/`urlopen`, `fetch`, `axios.<m>`; rutas de literales y f-strings,
   quitando host/base; `{x}` casa con `{param}`). Error = metodo+ruta que no existe en el contrato (con `archivo:linea`) o campo
   declarado que no esta en el esquema de la respuesta (resuelve `$ref`, `allOf`, arrays). Si el backend esta arrancado y la
   llamada declarada es GET sin parametros de ruta, se llama con el token de cada rol (`token_env`, como el humo de backend) y se
   comprueba que la respuesta real trae los `campos` y no es 5xx. Ruta no deducible = aviso. El backend se apaga siempre.
   **Capas:** con `.importlinter`, el comprobador de `construccion/revisor_construccion.py`; violacion NUEVA en la parte = error,
   deuda conocida (`ignore_imports`) = aviso. Sin contrato: "no cubierto".
2. **Flujos.** `flet` -> `humo_flet.py --flujo` (la vista inicial con la sesion del rol; `page.go` ejecuta `on_route_change`);
   `web` -> `flujo_web.py` (Playwright, Chromium headless; capturas a 390/768/1440 en `capturas_n2\`; consola con error o 4xx/5xx
   del propio origen = error; recursos externos que fallan = aviso). `--sin-flujos` los omite (INCOMPLETO).
3. **Listas.** Los puntos de nivel 2: `auto: qa.py nivel2` -> OK/FALLA segun lo ejecutado; `auto: qa.py nivel1` -> segun el sello
   de nivel 1 vigente (si no, PENDIENTE "pasa qa.py nivel1"); otros `auto:` -> PENDIENTE "auto no integrado"; `manual:` ->
   PENDIENTE "prueba manual". Los PENDIENTE no cambian el resultado (se cuentan en el sello).

### Resultado, informe y sello
Por parte: FALLA si hay errores; INCOMPLETO si falta algo que debia hacerse (flujo de pantalla, backend que no arranca cuando
hacia falta, variable ausente, `--sin-flujos`); si no, OK. Global = el peor. Informe `INFORME_QA_N2_<parte>_<fecha>.md/.json` y
sello `.qa_sello_n2.json` (`{"proyecto", "partes": {<nombre>: {resultado, hora, ts, archivos{rel: sha1}, pendientes, informe}}}`)
en la misma carpeta que el nivel 1; ejecutar una parte solo actualiza su entrada. Funciones para el hook (sin efectos
secundarios): `nivel2.ruta_sello_n2`, `leer_partes`, `partes_de_archivos`, `partes_sin_sello`.

### Reparto entre subagentes (una parte = un encargo corto)
El reparto no necesita codigo: cada parte se prueba por separado con `--parte`, y su sello se fusiona sin pisar el de
las demas (se pueden lanzar a la vez). Como lo hace Nova al cerrar varias partes o antes de un push:
1. **Lista de partes tocadas:** `nivel2.partes_de_archivos` o, a mano, el mensaje de la puerta del hook (dice que partes
   no tienen sello). Si el `qa.json` no declara `partes`, primero se declaran (las revisa Claude).
2. **Un encargo por parte** a un subagente barato (el modelo mas barato que pueda ejecutar comandos; para solo leer
   informes o logs, `openrouter.py` con `--proyecto`). Plantilla, sin nada mas:
   ```
   QA nivel 2 de la parte <parte> de <proyecto>. Ejecuta SOLO:
     & "<python Nova>" "<qa.py>" nivel2 --proyecto "<raiz>" --parte <parte> --json
   No arregles nada. Devuelve en <= 10 lineas: resultado (OK/FALLA/INCOMPLETO), cada error con archivo:linea,
   lo de "no cubierto" y la ruta del informe. Si el comando no termina o da codigo 3, dilo tal cual.
   ```
   No se le pasan credenciales: los flujos leen las variables de entorno (`valor_env`); si faltan, sale "no cubierto".
3. **Juntar:** Nova hace una tabla `parte | resultado | errores | pendientes | informe`. Resultado global = el peor. Los
   arreglos los hace Nova (no el subagente) y se vuelve a pasar SOLO la parte arreglada. Nunca "nivel 2 OK" sin que
   `.qa_sello_n2.json` lo diga para cada parte tocada.
4. **Pendientes manuales** (puntos `manual:` de las listas): se recorren a mano o se dejan escritos como pendientes en
   el resumen al usuario; no se dan por hechos.

### Puerta del hook (apagada por defecto)
Con `"qa_puerta_n2": true` en `nova_core/nova_hooks_config.json`, en un PROYECTO REAL un `git push` a una rama
compartida (`main`, `master`, `develop`, `dev`, `staging`, `produccion`, `production`, `release/*`; se cambia con
`qa_ramas_compartidas`) o un `gh pr create` con partes tocadas sin sello OK de nivel 2 se para y lo pregunta al usuario
(force_ask), diciendo que partes faltan y el comando para cada una. Apagada (`false`, por defecto) no hace nada.

## Tamano y puerta de las capas 01-02 (15/12, F1 del plan de las 7 capas)
- **`"tamano"`**: lo propone Nova al empezar (S/M/L y por que, en una linea) y lo fija el hook de turno cuando el usuario escribe
  "tamano M" (tambien "tamano: L", "tamano pequeno/mediano/grande"; una negacion o una pregunta no cuentan). El hook lo
  escribe en el qa.json que encuentra el QA (si no hay, crea `<raiz>/qa.json` con `nombre` y `tamano`) sin tocar lo demas.
  En un proyecto real Nova no cambia la clave con sus herramientas (ni subirla ni bajarla) sin permiso del usuario, y bajarla
  (L > M > S > sin decidir) es debilitar el qa.json para el candado.
- **Puerta (proyecto real, tamano M o L):** el hook no deja crear ni editar codigo de la aplicacion (extensiones de codigo
  fuera de `docs/`) mientras falten `docs/01-PRD.md` APROBADO y `ARQUITECTURA.md` (raiz o `docs/`; en proyectos de trabajo,
  tambien `<proyectos de Nova>\<nombre>\docs\`). Aprobado = sello `.prd_aprobado.json` junto al PRD con su huella sha256;
  solo lo escribe el hook cuando el usuario dice "apruebo el PRD". Si el PRD cambia, hay que volver a aprobarlo. S, sin decidir o
  proyecto no real: nada cambia. Logica en `nova_core/nova_capas.py`.
- **Proyecto ya empezado** (ya tiene >= 3 archivos de codigo de la app): no se empieza por la 01 desde cero. Primero
  `herramientas/proyecto/diagnostico_capas.py <raiz>` (tamano propuesto, capa en la que esta y lo que falta) y se
  reconstruyen PRD corto y `ARQUITECTURA.md` desde el codigo (`arquitectura.py --existente`). Mientras faltan, la puerta
  deja editar por trozos archivos de codigo que ya existen (el MODO ARREGLO limita cada edicion al `LIMITE_CAMBIO` del
  orquestador, 35 %) y para los archivos de codigo nuevos y las reescrituras enteras.

## Flujos desde Gherkin (`gherkin_a_flujos.py`)
Los escenarios de `docs/01-aceptacion.md` (plantilla en `estructura-proyectos/plantilla_profesional/docs/`) se pasan a
`flujos` con `python gherkin_a_flujos.py <raiz> [--aceptacion <md>] [--qa-json <ruta>] [--tipo web|flet] [--seco]`.
Gramatica: etiquetas `@web|@flet`, `@rol:x`, `@parte:x`, `@id:x`; `Dado que soy "rol"`, `Dado que estoy en "/ruta"` (web)
o `en la vista "v"` (flet); `Cuando relleno "Campo" con la variable NOMBRE_ENV` / `con "dato"`; `Cuando pulso "Boton"`;
`Cuando voy a "/ruta"`; `Entonces veo "texto"`; `Entonces estoy en "/ruta"`; `Y`/`Pero` (y Given/When/Then en ingles).
Nunca quita ni reemplaza: un flujo con el mismo nombre no se toca, y `@parte:x` solo enlaza una parte que ya exista. Un
escenario que no se entiende (sin rol, sin punto de partida, clave escrita a mano...) se salta con su motivo y linea, sin
inventar. Codigos: 0 bien, 1 hubo saltados, 3 configuracion (sin archivo, qa.json ilegible, tipo indeterminado).

- **Seguridad automatica (F2, 15/12):** las listas que piden `auto: semgrep|gitleaks|osv-scanner` las ejecuta `nivel3.py --auto` (`qa/seguridad_auto.py`); no hay que declarar nada en el qa.json. En M/L la puerta de nivel 2 exige sello por parte antes de push/PR a rama compartida y, al cerrar, el hook recuerda el nivel 3.

## Front con Expo / React Native (24/12)
- Plataforma `expo` (ya no sale como `web`). Al tocar algo del front, nivel 1 pasa tipos, lint y los tests relacionados con lo tocado,
  tambien si el front esta en una subcarpeta (`mobile/`). Sin `node_modules` o sin tests: INCOMPLETO, nunca OK.
- El front entero y la cobertura: `movil_expo.py <proyecto> --cobertura 60`.
- El APK para las pruebas en Android se busca tambien en `android/app/build/outputs/apk` (y dentro de `mobile/`).
