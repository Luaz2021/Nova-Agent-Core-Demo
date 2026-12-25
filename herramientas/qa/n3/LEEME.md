# QA nivel 3 (n3)

## Entorno (IMPORTANTE: estas herramientas NO van con el Python de Nova)

- **Python:** `<entornos>\qa-n3` (fuera de git). Lleva pytest, httpx, schemathesis, locust, fastapi, uvicorn,
  pillow, numpy y playwright. **Con el Python de Nova fallan** (falta `httpx`, `playwright`...): no las lances con el.
- **Instalarlo** (una vez, o para repararlo): `<PYTHON> <NOVA_HOME>/antigravity/herramientas/qa/n3/instalar_entorno.py`
  (pip y npm oficiales; crea el venv, instala `requirements.txt` y `node_modules` con axe-core y lighthouse).
- **Node:** `n3/node_modules` (lo instala el mismo script). Nada se descarga en tiempo de ejecucion.
- Para usar a mano una herramienta: `<PYTHON_QA_N3> n3/a11y.py ...`
  (`comun.python_n3()` elige `QA_N3_PYTHON` > ese entorno > el actual, pero ese ultimo caso solo vale para depurar).

## Como las llama `qa.py nivel3` (`integracion.py`)

```
python qa.py nivel3 --proyecto <ruta> --auto [--solo a11y,contrato] [--saltar carga] [--tope 1800] [--json]
```
- Segun las listas del `qa.json` (`listas`, o deducidas de `plataformas`): `web` -> `a11y`, `rendimiento`, `capturas comparar`, `recorrido`;
  `api_backend` -> `contrato`, `endpoints`, `carga`. Las lanza con el Python del entorno qa-n3 (nunca el de Nova) y deja los informes en
  `<carpeta QA del proyecto>\n3_<fecha>\<herramienta>\` y el resumen en `n3_auto_<fecha>.json`.
- Objetivo web: `web.url` si existe; si no `web.carpeta` (relativa al proyecto) o la raiz; `web.rutas`. Regresion visual: capturas aprobadas en
  `web.capturas_base` (def. `<carpeta QA>\capturas_aprobadas`); sin ellas `capturas` queda NO EJECUTADA.
- Estados por herramienta: `OK`, `FALLA`, `INCOMPLETO` (no pudo probarlo todo), `NO EJECUTADA` (no se lanzo o no acabo: entorno ausente,
  falta una dependencia, sin base de capturas, tope de tiempo, config invalida, `--saltar`). Salida de `--auto`: 0 todo OK, 1 alguna FALLA, 2 el resto.
- **Entorno ausente:** no revienta; una linea: "falta el entorno qa-n3 (...); se instala con `qa/n3/instalar_entorno.py`" y todas
  salen NO EJECUTADA. Nunca se marca OK algo que no se ejecuto.
- **Puerta "QA final OK":** `qa.py nivel3 --validar` (lo que mira el hook) suma el `n3_auto_<fecha>.json` **de hoy**: una herramienta en FALLA
  -> `CON_FALLOS`; INCOMPLETO o NO EJECUTADA -> `INCOMPLETO`. **Sin `--auto` de hoy (o con el de otro dia) BLOQUEA** (INCOMPLETO) si al proyecto le toca alguna herramienta n3 (listas `web` o `api_backend`); si no le toca ninguna (p. ej. `panel_admin`, `app_flet`) no se exige nada. Si hay informe
  `QA_N3_<fecha>.md`, `--auto` le anade (o reemplaza) al final la seccion "Herramientas n3 (automaticas)" con vinetas (nunca toca la tabla de ids).
- **Seguridad automatica (15/12, F2; `qa/seguridad_auto.py`):** las listas que piden `auto: semgrep | gitleaks | osv-scanner` (`api_backend`,
  `web`, `movil`, `escritorio`) suman al `--auto` una herramienta por cada una (`semgrep`, `gitleaks`, `osv-scanner`). Reutiliza los escaneres de
  `herramientas/seguridad/nova_seguridad.py` y corre con el Python de Nova (no necesita qa-n3). Estados: hallazgo ALTA/CRITICA -> `FALLA` (los
  medios/bajos se anotan y no fallan); la herramienta no esta instalada -> `NO EJECUTADA` con la linea de como instalarla (winget); el escaner
  falla (red, codigo raro) -> `INCOMPLETO`; solo limpio -> `OK`. Resultado en `n3_<fecha>\<herramienta>\<herramienta>.json/.md` y en `n3_auto_<fecha>.json`.
  A mano: `python qa/seguridad_auto.py --proyecto <ruta> [--herramienta gitleaks]`. Esas filas son de nivel 3 en las listas, por eso se enganchan aqui
  (y no en `nivel2.py`) y cuentan para la puerta "QA final OK".
- Tests: `python test_n3_integracion.py` y `python test_seguridad_auto.py` (en `qa/`; lanzador y ejecutables falsos, sin navegadores ni servidores).

### `estres.py` - cuanto aguanta, por escalones (24/12)

```
<PYTHON_QA_N3> n3/estres.py --proyecto <ruta> [--hasta 120] [--escalones 10,20,40,80]
... n3/estres.py --url http://127.0.0.1:8000 --rutas "/,/reservas" --salida <dir>
```
- **Solo localhost, sin excepcion** (codigo 3), sin seguir redirecciones. En una copia con datos falsos y con el si del usuario.
- Sube usuarios por pasos (def. hasta el doble del pico del plan de pruebas del anteproyecto, o 100; tope 500) y para sola: tiempo
  de respuesta > `--p95-ms` (500), errores > `--errores-max` (5 %) o RAM libre < `--ram-min-mb` (2048; nunca por debajo de 1024).
- Da una frase para el usuario («Va bien hasta 80 usuarios a la vez; con 120 empieza a ir lenta») y la tabla. Dile la frase tal cual, y que
  el numero es de este ordenador, no del servidor real. Antes, cierra lo que gaste memoria.
- No entra en `--auto`: gasta memoria y se lanza a proposito. `carga.py` sigue siendo la ligera (20 usuarios, 60 s).
- Tests: `test_estres.py` (con el Python de qa-n3; `TestPuro` no arranca nada).

## Web

Cuatro herramientas de la lista `web` (nivel 3). Todas siguen el convenio de n3: `--salida DIR` escribe
`<nombre>.json` + `.md`; la primera linea impresa es `QA-N3 <NOMBRE>: OK|FALLA|INCOMPLETO`; codigos de salida
0 OK, 1 FALLA, 2 INCOMPLETO, 3 config invalida. El JSON lleva `ids` (ids de la lista) y `no_cubierto`.
Objetivo: `--carpeta DIR` (se sirve en local con `comun.ServidorEstatico`) o `--url URL`; `--rutas "/,/otra.html"` (def. `/`).

**Regla de estabilidad:** un fallo de red de un recurso EXTERNO (otro host: Google Fonts, CDN...) es siempre un aviso,
nunca una FALLA. Piezas compartidas en `comun_web.py` (parser de objetivo, `Navegador`, nombres de ruta).

> **Cierre del navegador:** en esta maquina `browser.close()` de Playwright tarda 40-100 s. Las herramientas usan
> `comun_web.Navegador`, que lanza Chromium con un perfil temporal y, al terminar, mata el arbol del driver y borra el
> perfil (con un cierre normal si no puede). Lighthouse y qa_cliente se cortan igual unos segundos despues de escribir su
> resultado.

### `a11y.py` - accesibilidad con axe-core (WEB-16, WEB-17)

```
python a11y.py --carpeta ..\..\mi_web --rutas "/,/contacto.html" --anchos 390,1440 --salida salidas/a11y
python a11y.py --url http://localhost:8000 --sin-externos --salida salidas/a11y
```
Playwright + `axe.min.js` local (`comun.ruta_axe()`; si no hay axe -> INCOMPLETO, nunca se descarga). Por ruta y ancho
(def. 390 y 1440) ejecuta `axe.run` (solo violaciones). Reglas `critical`/`serious` -> FALLA en WEB-16; `color-contrast`
(serious/critical) -> FALLA en WEB-17 (no se cuenta tambien en WEB-16); `moderate`/`minor` -> aviso. Agrupa por regla+ruta
(dice en que anchos sale, hasta 3 selectores y el texto de ayuda). Ruta que no carga (no 2xx) -> FALLA WEB-16.
`--sin-externos` bloquea las peticiones a otros hosts.

### `rendimiento.py` - Lighthouse movil + SEO (WEB-20, WEB-21, WEB-22)

```
python rendimiento.py --carpeta ..\..\mi_web --rutas "/" --pasadas 3 --salida salidas/rend
```
Ejecuta `node n3/node_modules/lighthouse/cli/index.js` (local, sin npx) con el Chromium de Playwright (`CHROME_PATH`), una
pasada por ruta (con `--pasadas N>1` usa la mediana). Si falta lighthouse, node o Chromium, o Lighthouse falla -> INCOMPLETO.
- WEB-21: rendimiento >= 90, LCP < 2.5 s, CLS < 0.1 -> si no, aviso; FALLA solo si es grave (rendimiento < 50, LCP > 4 s,
  CLS > 0.25). Si Lighthouse avisa de que la CPU es mas lenta de lo que espera (benchmarkIndex < 1000) las cifras de
  rendimiento y LCP quedan en aviso (marcado como poco fiable).
- WEB-20: `image-alt` fallida = FALLA; `modern-image-formats`, `uses-responsive-images`, `offscreen-images`,
  `unsized-images` = aviso.
- WEB-22: auditorias SEO de Lighthouse (document-title, meta-description, is-crawlable, canonical, hreflang, robots-txt...) = aviso,
  mas comprobaciones propias: `/robots.txt` y `/sitemap.xml` existen, `<link rel=canonical>`, `og:title/description/image`
  (faltas = aviso) y JSON-LD parseable (roto = FALLA).
- Guarda el JSON completo `lighthouse_<ruta>.json` en la salida (prueba tipo "archivo") y las cifras (score, LCP, CLS, TBT,
  FCP) en `rendimiento.json` y en las notas.
- Tarda 1-2 min por ruta y pasada en una maquina cargada.

### `capturas.py` - regresion visual (WEB-25)

```
python capturas.py base     --carpeta ..\..\mi_web --rutas "/,/contacto.html" --base capturas_aprobadas
python capturas.py comparar --carpeta ..\..\mi_web --base capturas_aprobadas --salida salidas/cap --ocultar ".reloj,#visitas"
```
Captura pagina completa a 390, 768 y 1440 (`--anchos`) como `<ruta_saneada>__<ancho>.png` + `manifiesto.json` (fecha, url, anchos,
rutas, version). Para ser determinista: peticiones externas bloqueadas (`--con-externos` las permite), `reduced_motion`, CSS que
anula animaciones/transiciones/caret, scroll hasta abajo y arriba (lazy-load), `document.fonts.ready`, videos parados en 0 y
`--ocultar "sel1,sel2"` para enmascarar zonas dinamicas. `comparar` usa numpy: un pixel es distinto si algun canal difiere mas de
`--tolerancia` (def. 24); FALLA si un porcentaje supera `--umbral` (def. 0.5 %) o si cambia el alto/ancho (se dan los dos);
guarda `actual/diff__*.png` (la actual atenuada con los pixeles distintos en rojo). Falta la base de una ruta/ancho -> INCOMPLETO.
`base` sale con 0 si guarda todo. Las capturas actuales (`<salida>\actual\`) sirven de prueba de WEB-06/07/08 (solo notas:
el id puntuado es WEB-25).

### `recorrido.py` - recorrido por roles con `qa_cliente.py` (WEB-09 y RECORRIDO)

```
python recorrido.py --proyecto C:\proyectos\mi_app --salida salidas/rec
python recorrido.py --carpeta ..\..\mi_web --rutas "/" --sin-formularios --salida salidas/rec
python recorrido.py --url http://localhost:8000 --rol-estado admin=sesion_admin.json --rutas-privadas /admin
```
Lanza `..\qa_cliente.py` (sin modificarlo; mismo Python, con `QA_AXE_PATH` apuntando al axe local, `--anchos 390,768,1440`) una
vez como `anonimo` y una por rol con su `--estado`, cada una en `<salida>\recorrido_<rol>\`. Fallos de red sobre un recurso
EXTERNO se rebajan a aviso; el resto es FALLA (enlaces rotos -> `WEB-09`, lo demas -> `RECORRIDO`). Un rol con sesion que no
llega a alguna de sus rutas -> FALLA. Rol sin archivo de estado -> INCOMPLETO para ese rol (queda en `no_cubierto`).
**qa_cliente envia formularios de verdad:** `recorrido.py` se niega (codigo 3) si la URL no es local (`comun.es_local`) salvo
`--permitir-remoto`, y entonces fuerza `--sin-formularios`. Tope por pasada: `--tope` (900 s).

### Campos nuevos de `qa.json` (bloque `web`, todos opcionales; los lee `recorrido.py --proyecto`)

```json
"web": {
  "url": "http://localhost:8000",
  "rutas": ["index.html", "/tienda"],
  "rutas_privadas": ["/cuenta", "/admin"],
  "roles": {"cliente": {"estado": "qa_estados/cliente.json"}, "admin": {"estado": "qa_estados/admin.json"}}
}
```
- `rutas_privadas`: rutas que NO deben verse sin sesion (qa_cliente comprueba que redirigen a login); los roles deben llegar a ellas.
- `roles.<rol>.estado`: `storage_state` de Playwright (JSON con cookies/localStorage), ruta relativa al proyecto.
- Sin `url`, se sirve la carpeta del proyecto en local.

### Trampas y tests

`trampa_web\limpia` (pagina correcta: lang, title, description, h1, contraste, alt, canonical, OG, JSON-LD, robots, sitemap) y
`trampa_web\sucia` (imagen sin alt, boton sin nombre, texto gris claro, input sin label, enlace roto, fuentes externas).
`python test_web_n3.py` (con `QA_N3_RAPIDO=1` se salta el test de Lighthouse).

### Lo que NO cubre la parte web

- Navegacion por teclado, foco visible, objetivos tactiles, lector de pantalla real (WEB-18, WEB-19: manual).
- axe solo detecta lo automatizable (~30-40 % de WCAG) y no mira estados que piden interaccion.
- Lighthouse es una simulacion movil, no datos de campo; en maquinas lentas las cifras varian.
- Regresion visual: solo Chromium, sin estados interactivos; el contenido dinamico hay que enmascararlo con `--ocultar`.
- Aviso legal, cookies, 404 propia, cabeceras de seguridad y dependencias (WEB-23, 24, 26, 27, 28): otras herramientas o manual.
- `recorrido.py` no valida flujos de negocio ni que la sesion siga viva si el sitio redirige a login sin error.

## Backend

Tres herramientas para APIs HTTP (ids de `listas/api_backend.md`) y una API de prueba. Mismo convenio que el resto de n3:
`--salida DIR` deja `<herramienta>.json` y `.md`; la primera linea es `QA-N3 <NOMBRE>: OK|FALLA|INCOMPLETO`; codigos 0 OK, 1 FALLA,
2 INCOMPLETO, 3 config invalida o accion negada. El JSON lleva `ids` y `no_cubierto`. Piezas comunes: `comun_api.py`.

```
python contrato.py  --url http://127.0.0.1:8000 | --proyecto DIR  --salida DIR [--openapi /openapi.json] [--max-ejemplos 30] [--seed 12345] [--rol-auth ROL] [--permitir-remoto]
python endpoints.py --url URL [--proyecto DIR | --endpoints archivo.json] | --proyecto DIR  --salida DIR [--permitir-remoto]
python carga.py     --url URL [--proyecto DIR] | --proyecto DIR  --salida DIR [--usuarios 5] [--segundos 15] [--p95-ms 500] [--con-escritura]
                    [--rate-limit [RUTA]] [--exigir-rate-limit] [--motor locust|propio]
```
- Con `--proyecto DIR` (sin `--url`) la herramienta lee `qa.json`, **prepara** la BD, arranca el backend en un puerto libre, espera el
  `health` (hasta 30 s) y lo apaga SIEMPRE al acabar (arbol de procesos). Con `--url` el servidor ya esta arrancado y los endpoints
  salen de `--proyecto`/`--endpoints` (sin arrancar nada).
- Los tokens se sacan de `cuentas.<rol>.token_env` o, si no hay, del `backend.login`. Solo se guardan **nombres** de variables de entorno;
  los valores nunca se imprimen ni van a ningun informe (se usan para buscarlos en el log del servidor).
- `espera` y `roles` de cada endpoint se interpretan igual que en `qa.py nivel1` (`espera` entero o lista; `roles` con `anonimo` = sin token).

### Campos nuevos (opcionales) de `qa.json` -> `backend`
| Campo | Para que |
|---|---|
| `openapi` | Ruta del esquema (def. `/openapi.json`) |
| `preparar` | Comando (lista o texto, con `{python}` `{puerto}` `{proyecto}` `{tmp}`) que siembra la BD de pruebas **antes** de arrancar; si falla, INCOMPLETO |
| `login` | `{ruta, cuerpo, campo_token}`: `cuerpo` con plantillas `{usuario}` `{clave}` (valores de `usuario_env`/`clave_env`); `campo_token` admite ruta con puntos (`data.token`) |
| `privadas` | Rutas que exigen sesion aunque sus `roles` incluyan `anonimo` |
| `carga` | `{usuarios, segundos, p95_ms}` por defecto de `carga.py` |
| `entorno` | Variables extra solo del backend (se suman al `entorno` de qa.json; ambos admiten `{puerto}`, `{tmp}`, `{proyecto}`) |
| endpoint `autorizacion: false` | Ese endpoint no entra en la prueba API-10 (p. ej. si otro rol SI puede usarlo) |

### Que hace cada una
- **contrato.py**: Schemathesis (`python -m schemathesis.cli run`, checks `all`, 30 ejemplos por operacion, `--seed` fija, 1 worker, `--report junit`).
  Clasifica: 500 (`not_a_server_error`) -> FALLA API-08 y API-11; `response_schema_conformance`/content-type -> API-06; codigo no documentado -> API-08;
  `negative_data_rejection` -> API-11 (FALLA); `positive_data_acceptance` -> aviso API-11; `ignored_auth` -> API-09; `object_level_authorization` -> API-10;
  el resto aviso. Cada fallo lleva operacion, check y el `curl` reproducible sin secretos. Sin OpenAPI: API-06/08/11 `NO APLICA`, INCOMPLETO,
  nota "sin OpenAPI: usar endpoints.py". Contra una URL no local exige `--permitir-remoto` y nunca envia POST/PUT/PATCH/DELETE.
- **endpoints.py**: `suite_endpoints.py` (pytest + httpx, parametrizada por un JSON y por variables `QA_N3_TOK_<ROL>`; no se usa suelta). Por endpoint y rol:
  respuesta = `espera`, nunca 5xx, JSON legible (API-02/07); sin token y con token manipulado/basura -> 401/403 (API-09); autorizacion cruzada entre roles
  (API-10); entradas malas en POST/PUT/PATCH con `cuerpo`: vacio, null, JSON roto, lista, 100000 caracteres, emoji y ñ, negativos, decimales, tipo cambiado,
  null y cada campo quitado (API-11/12: 5xx = FALLA; JSON roto aceptado = FALLA; el resto aceptado = aviso); CORS con `Origin: http://otro-origen.invalid`
  (`*` con credenciales o reflejar el origen con credenciales = FALLA; reflejarlo sin credenciales = aviso; API-18); doble envio identico de un POST
  (2xx y 2xx = aviso API-13, a revisar a mano); si la herramienta arranco el servidor, busca en su log los tokens/claves usados y patrones de contraseña o `Bearer`
  (FALLA API-20, sin mostrar el valor). Tiempos por endpoint en `tiempos_ms` (dato informativo). Un 429 hace la prueba "no concluyente" (INCOMPLETO). Lo que escribe solo corre contra local.
- **carga.py**: locust headless (`--csv`, `--only-summary`). Por defecto 5 usuarios, 15 s; tope duro 20 usuarios y 60 s (se recorta con aviso). Hace 2 pasadas de
  calentamiento sin medir. **Solo localhost**: con otra URL sale con 3 siempre (no hay opcion). Solo GET de los endpoints declarados (`--con-escritura` anade POST/PUT/PATCH).
  p95 por endpoint: > objetivo = aviso, > 4x = FALLA (API-21); tasa de error > 1 % o algun 5xx = FALLA (API-22); 429 durante la carga = no concluyente (INCOMPLETO).
  `--rate-limit [RUTA]` (o `backend.login`): rafaga de 40 logins con credenciales malas; sin ningun 429 = aviso "sin rate limit" (API-17; FALLA con `--exigir-rate-limit`).
  Si locust no arranca (gevent), usa un generador propio httpx+hilos y lo dice en `notas`; `--motor propio` lo fuerza.

### API trampa y tabla de fallos plantados
`trampa_api\app.py` (FastAPI) + `qa.json` de ejemplo. Limpio por defecto; con `TRAMPA_FALLOS=1` planta F1..F9. Variables de prueba (solo en memoria):
`TRAMPA_TOKEN_USUARIO/ADMIN`, `TRAMPA_USUARIO_USUARIO/ADMIN`, `TRAMPA_CLAVE_USUARIO/ADMIN` (ver cabecera de `app.py`). Arranque a mano:
`<python qa-n3> -m uvicorn app:app --port 8000` dentro de `trampa_api\`.

| Fallo | Donde | Lo caza | Id |
|---|---|---|---|
| F1 500 con emoji/ñ en `nota` | POST /reservas | endpoints (`nota=emoji`), contrato (`not_a_server_error`) | API-11, API-08 |
| F2 respuesta que no cumple su esquema | GET /pistas/{id} | contrato (`response_schema_conformance`) | API-06 |
| F3 ruta privada sin comprobar token | GET /perfil | endpoints (sin token/manipulado/basura), contrato (`ignored_auth`) | API-09 |
| F4 usuario normal entra en ruta admin | GET /admin/usuarios | endpoints (autorizacion cruzada) | API-10 |
| F5 KeyError (500) sin campo opcional | PUT /perfil | endpoints (`sin telefono`), contrato | API-12, API-08 |
| F6 CORS `*` con credenciales | toda la API | endpoints | API-18 |
| F7 endpoint lento (~0,8 s) | GET /informes/resumen | carga (p95) | API-21 |
| F8 login sin limite de intentos | POST /login | carga `--rate-limit` (aviso) | API-17 |
| F9 token escrito en el log | middleware de auth | endpoints (si arranca el servidor) | API-20 |

### Tests
`python test_api_n3.py` (unittest, ~3 min: la trampa se arranca varias veces): limpio -> las tres OK; con fallos -> cada herramienta FALLA con sus ids;
carga contra URL no local -> 3; contrato sin OpenAPI -> INCOMPLETO; config invalida -> 3; `--url` con servidor externo; login sin `token_env`.

### Lo que NO cubre el backend
- Inyecciones (API-16), dependencias (API-19, API-23), arquitectura (API-15), caidas de BD/servicios (API-24), paginacion (API-25) y copias de seguridad (API-26): otras herramientas o a mano.
- API-14 (BD temporal) solo se cumple si `backend.preparar`/`entorno` apuntan a una BD de pruebas: la herramienta no lo puede comprobar.
- Sin OpenAPI solo vale `endpoints.py` y solo prueba los endpoints declarados; el doble envio (API-13) es un aviso, no una prueba: puede haber duplicados que no se vean.
- La carga es ligera y local: no mide fugas de conexiones ni memoria, ni el comportamiento real en produccion. Un rate limit propio del servidor
  (p. ej. 60 peticiones/minuto por IP) satura las pruebas: salen como "no concluyente"; hay que subirlo solo para QA en `backend.arranque`/`entorno`.
- Schemathesis con tokens fijos de un solo rol: `ignored_auth` y la autorizacion por rol real los cubre `endpoints.py`.

## Plataformas (A5, 15/12): web flujos y Flet web

Dos herramientas nuevas de nivel 3 por plataforma, con el mismo convenio que el resto de n3 (`--salida DIR` -> `<nombre>.json` + `.md`;
1a linea `QA-N3 <NOMBRE>: OK|FALLA|INCOMPLETO`; codigos 0/1/2/3). **El `.md` termina SIEMPRE con la seccion `## No cubierto`** (con
vinetas; si no hay nada, `- nada`). Comparten `comun_plat.py` (informe con secciones extra antes de "No cubierto", lectura de `flujos`,
rechazo de `valor` en campos que parecen secretos, matar el arbol de procesos). Los `flujos` del `qa.json` tienen el formato de
`QA\QA_JSON.md`; `gherkin_a_flujos.py` los genera desde `docs/01-aceptacion.md`.

### `flujos_web.py` - flujos de punta a punta, movil y escritorio (WEB-12)

```
python flujos_web.py --proyecto DIR --salida SALIDA [--url URL] [--solo flujo1,flujo2] [--tope 300] [--permitir-remoto]
```
Toma los `flujos` con `tipo: web` del `qa.json`. Objetivo: `--url` > `web.url` > se sirve `web.carpeta` (o la raiz) con `ServidorEstatico`.
Por cada flujo x {movil, escritorio} lanza `..\flujo_web.py` (subproceso, mismo Python) con `--viewport` y `--captura-por-paso`:
movil = 390x844 con `is_mobile`, `has_touch` y escala 2 (las capturas salen de 780 px de ancho); escritorio = 1440x900. Una PNG por paso en
`<salida>\capturas\<flujo>__<viewport>__pNN.png`, tambien del paso que falla. El informe lista cada flujo x viewport con sus capturas
(Nova las mira en el nivel 3) y una seccion "Pasada exploratoria (opcional, Nova con su navegador aislado)" con puntos a mirar a mano.
- **Id:** `WEB-12` (tras enviar un formulario se ve confirmacion clara o error). Es el punto de `listas/web.md` que un flujo rellenar+clic+espera
  comprueba de verdad (WEB-10/11 son campo vacio y camino no feliz: manuales). OK si pasa algun flujo con formulario y confirmacion; FALLA si un
  flujo falla en algun viewport; `NO APLICA` si ningun flujo tiene formulario. Las capturas sirven a Nova para WEB-06/WEB-08 (solo notas, no puntuan).
- Sin flujos web en el `qa.json` -> INCOMPLETO. Flujo con `valor_env` ausente -> INCOMPLETO (no se ejecuta). Tope `--tope` por flujo y viewport.
- **Seguridad:** los flujos rellenan formularios de verdad: URL no local (`comun.es_local`) -> codigo 3 salvo `--permitir-remoto`.
- `flujo_web.py` (nivel 2) gana `--viewport movil|escritorio` y `--captura-por-paso`; sin ellas sale exactamente como antes (`nivel2.py` no cambia).
  Con `--captura-por-paso` no se sacan las capturas finales a 390/768/1440.

### `flet_web.py` - app Flet en modo web (FLT-15)

```
python flet_web.py --proyecto DIR --salida SALIDA [--tope 600]
python humo_flet.py --modo-web --proyecto DIR --salida SALIDA      # delega en esta herramienta (Python de qa-n3; sin el entorno: codigo 2)
```
Config nueva en `qa.json`: `"flet": {"web": {"main": "src/main.py", "espera_s": 40}}` (`main` relativo a la raiz y sin `..`; sin `main` -> codigo 3
"falta flet.web.main"; `espera_s` = segundos para que el puerto responda, def. 40). Python de la app: `NOVA_QA_PYTHON` > `python` del `qa.json` >
`.venv\Scripts\python.exe` > el actual. **Ese Python necesita `flet` y `flet-web` (misma version)**; si falta, INCOMPLETO con el motivo (la herramienta no instala nada).
- **Arranque** (verificado en `flet/app.py` de flet 0.28.3): `python <main>` con `FLET_FORCE_WEB_SERVER=1` (fuerza `AppView.WEB_BROWSER` y evita
  abrir el navegador), `FLET_SERVER_PORT=<puerto libre>` y `FLET_SERVER_IP=127.0.0.1`. El `main` debe llamar a `ft.app(...)`. No se usa
  `flet run --web` porque pide ademas `flet-cli`. Log de la app en `<salida>\flet_web_app.log`; un `Traceback` en el log = FALLA.
- Abre Chromium (`comun_web.Navegador`), **activa la semantica de Flutter** (pulsa `flt-semantics-placeholder`, como `qa_cliente.py`) y ejecuta los
  `flujos` con `tipo: flet`: `rellenar` por etiqueta (label/textbox), `clic` por rol button o texto, `espera_texto`. Si la semantica no se activa ->
  INCOMPLETO (nunca OK). `vista` del flujo: no se puede abrir en la web; el flujo empieza en la pantalla inicial (aviso).
- Capturas a 390 y 1440 px: pantalla inicial (`inicio__<viewport>.png`) y una por paso (`<flujo>__<viewport>__pNN.png`). Sin flujos flet -> solo
  pantalla inicial y capturas, INCOMPLETO. El proceso de la app se mata SIEMPRE (arbol entero, `taskkill /T`).
- **Id:** `FLT-15` (flujo de punta a punta en modo web con semantica activada). FLT-17/18/19 se dejan para que Nova mire las capturas (no puntuan).

### Trampas y tests

`trampa_flet_web\` (campo "Nombre", boton "Saludar" y "Hola <nombre>"; `qa.json` con `flet.web.main` y un flujo). `python test_plataformas_web.py`
(unitarios sin navegador + reales con el Python de qa-n3; el test real de Flet web se SALTA si no hay un Python con `flet` y `flet-web`:
`QA_FLET_PYTHON=<python>` o `<entornos>\flet-*`).

### Lo que NO cubre (A5)

- La pasada exploratoria con el navegador aislado del agente: manual (el informe trae los puntos a mirar).
- Las capturas no se juzgan solas: maquetacion, adaptativo, texto cortado, tema claro/oscuro, estados vacio/error y recarga a mitad de flujo (WEB-06/08, FLT-17..26).
- Flet en web no es la app movil ni la de escritorio: gestos, permisos, almacenamiento y ventanas nativas no se prueban. Una `vista` concreta no se abre.
- El movil de `flet_web` es solo un viewport de 390 px (sin emulacion tactil); en `flujos_web` si hay emulacion movil (tactil y escala 2).
- `flet_web` solo ve lo que la semantica de Flutter expone; un control sin etiqueta accesible no se puede rellenar ni pulsar por nombre.
