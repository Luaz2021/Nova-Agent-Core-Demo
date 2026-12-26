# Listas de comprobacion de QA por tipo de software

El QA no es solo scripts: es una lista de lo que hay que probar segun el tipo de software. Los scripts (`qa.py`) cubren la parte automatica; el resto se recorre a mano o mirando capturas. Un proyecto suma varias listas (Cerca = app_flet + panel_admin + api_backend).

## Listas

| Archivo | Prefijo | Para que tipo de proyecto |
|---|---|---|
| web.md | WEB | webs publicas HTML/CSS/JS, landing, tienda, blog |
| panel_admin.md | PAN | paneles, backoffice y dashboards con login y roles |
| app_flet.md | FLT | cualquier app hecha con Flet (vistas, layout, montaje) |
| movil.md | MOV | APK/AAB de Android e iOS, con seguridad MASVS y requisitos de tienda |
| escritorio.md | ESC | ejecutables e instaladores de escritorio (Windows) |
| api_backend.md | API | servidores y APIs: contrato, auth, validacion, carga |
| datos_ia.md | IAD | apps con datos personales o IA (opcional, se suma a las demas) |

## Como se usan
- Nivel 1: lo hace `qa.py nivel1` en cada cambio; sus puntos son todos `auto`.
- Niveles 2 y 3: Nova o Claude recorren los puntos de ese nivel (y los inferiores) y rellenan un `QA_N3_<fecha>.md` con cada id: `OK` + prueba (ruta de captura, salida pegada o archivo), `FALLA` + que, o `NO APLICA` + motivo. `nivel3.py` parsea las listas y comprueba que estan todos los ids y que cada prueba existe.
- El `qa.json` del proyecto declara sus listas: `"listas": ["app_flet", "panel_admin", "api_backend"]` (nombres de archivo sin `.md`).

## Skills de apoyo (enganchadas el 15/12, F2; sin tocar las filas: los ids no se renumeran)
- Puntos de nivel 2 de flujos web (`WEB-*` y `PAN-*` con `auto: qa.py nivel2`): para escribir o depurar el flujo E2E del `qa.json` (tipo `web`), usa la skill `gemini-playwright-tester` (playwright-cli: abrir, inspeccionar, grabar pasos). El flujo se queda en el `qa.json`; el sello lo da `qa.py nivel2`, no el skill.
- Puntos de dependencias (`API-23`, `WEB-28`, `MOV-22`, `ESC-21`, `auto: osv-scanner`) y antes de picar codigo con un framework o libreria: skill `dependency-time-traveler` (leer el `package.json` y los `.d.ts` locales para no inventar metodos de otra version). OSV dice que version esta rota; la skill dice que API existe en la que hay instalada.
- Seguridad `auto` (semgrep, gitleaks, osv-scanner): los lanza `qa/seguridad_auto.py` desde `nivel3.py --auto`; ver `n3/LEEME.md`.

## Formato (fijo: lo lee un script)
```
# Lista: panel_admin (PAN)
Descripcion de 2-3 lineas y fuentes.

| id | nivel | punto | como | prueba |
|---|---|---|---|---|
| PAN-01 | 1 | Entrar con cada rol y llegar a su pantalla sin errores | auto: qa.py nivel1 | salida |
```
- **id**: `PREFIJO-NN` (regex `^[A-Z]{2,4}-\d{2}$`), correlativo desde 01 y sin huecos. Un id nunca se reutiliza ni se renumera, aunque el punto se quede obsoleto (se marca en el texto, no se borra).
- **nivel**: `1` (automatico en cada cambio), `2` (al cerrar una parte, antes de push) o `3` (QA final).
- **punto**: frase corta y comprobable: que se hace y que debe pasar. Nada vago tipo "que se vea bien".
- **como**: exactamente uno de `auto: <comando concreto>`, `manual: mirar captura` o `manual: probar a mano`. Los puntos de nivel 1 deben ser `auto`.
- **prueba**: exactamente una de `captura`, `salida` o `archivo`.
- Sin barras verticales `|` dentro de las celdas. Una fila por punto, 5 columnas.
- Nuevo tipo de software: archivo nuevo con prefijo nuevo de 2-4 letras mayusculas, no usado ya.

## Endurecimiento (16/12)
Los puntos que empiezan por "Endurecimiento:" citan su regla de `construccion/ESTANDAR_ENDURECIMIENTO.md` como `(E-§N)` y se prueban solo contra el servicio LOCAL, nunca contra produccion ni terceros.

## Regla de oro: cada fallo que se escapo anade un punto
Si un fallo llega a produccion o lo caza el cliente, se anade un punto a la lista de su tipo, con id nuevo al final (el siguiente numero libre), con el nivel mas bajo en el que se podia haber cazado y, si se puede, `auto`. Se anota en el punto el incidente de origen solo si cabe en la frase. Ejemplo: tras Cerca, `PAN-01` y `PAN-02` (entrar con cada rol y pulsar cada boton con datos reales) y los `FLT-05` a `FLT-12`.
