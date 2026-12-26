# Lista: api_backend (API)
Para servidores y APIs (FastAPI, Flask, http.server, funciones serverless) que usan un front o terceros. Sale de PLAN_QA_3_NIVELES (Schemathesis, httpx, k6), gemini-chaos-qa y del incidente de Cerca (campos que faltan en datos reales). Las pruebas van contra emuladores o BD temporales, nunca contra produccion.

| id | nivel | punto | como | prueba |
|---|---|---|---|---|
| API-01 | 1 | El servidor arranca sin errores y /health responde 200 | auto: qa.py nivel1 | salida |
| API-02 | 1 | Cada endpoint tocado responde con un usuario de cada rol y devuelve la forma esperada | auto: qa.py nivel1 | salida |
| API-03 | 1 | Tests unitarios del modulo tocado en verde | auto: qa.py nivel1 | salida |
| API-04 | 1 | Lint del codigo tocado sin errores | auto: qa.py nivel1 | salida |
| API-05 | 1 | Sin secretos ni claves en el diff | auto: qa.py nivel1 | salida |
| API-06 | 2 | Las respuestas cumplen el contrato OpenAPI (esquema, tipos y campos obligatorios) | auto: n3/contrato.py | salida |
| API-07 | 2 | El front llama solo a endpoints que existen y con la forma que devuelven | auto: n3/endpoints.py (endpoints declarados en qa.json) | salida |
| API-08 | 2 | Codigos de error correctos: 400 entrada mala, 401 sin sesion, 403 sin permiso, 404 no existe, 409 conflicto; nunca 500 por entrada del usuario | auto: n3/contrato.py y n3/endpoints.py | salida |
| API-09 | 2 | Autenticacion: sin token o con token caducado o manipulado se rechaza en cada ruta privada | auto: n3/endpoints.py | salida |
| API-10 | 2 | Autorizacion por rol: cada rol solo accede a lo suyo y no puede leer ni cambiar datos de otro usuario | auto: n3/endpoints.py | salida |
| API-11 | 2 | Validacion de entrada: vacio, nulo, texto de 100000 caracteres, emoji, negativos, decimales y tipos cambiados se rechazan con mensaje claro | auto: n3/contrato.py y n3/endpoints.py | salida |
| API-12 | 2 | Datos con campos opcionales ausentes no provocan 500 ni KeyError | auto: n3/endpoints.py | salida |
| API-13 | 2 | Doble envio de la misma accion (pagar, crear) no duplica el registro; operaciones criticas son idempotentes o transaccionales | auto: n3/endpoints.py (aviso, confirmar a mano) | salida |
| API-14 | 2 | Reglas de base de datos probadas contra emulador o BD temporal, nunca contra la real | auto: pytest | salida |
| API-15 | 2 | Capas e imports respetan la arquitectura definida | auto: arquitectura.py | salida |
| API-16 | 3 | Inyecciones (SQL, comandos, rutas) en parametros y cabeceras no tienen efecto | auto: semgrep | salida |
| API-17 | 3 | Rate limit en login y rutas costosas: pasado el limite responde 429 | auto: n3/carga.py --rate-limit | salida |
| API-18 | 3 | CORS permite solo los origenes propios, sin comodin con credenciales | auto: n3/endpoints.py | salida |
| API-19 | 3 | Secretos y claves solo en variables de entorno o gestor de secretos, nunca en el repositorio ni en el historial | auto: gitleaks | salida |
| API-20 | 3 | Los logs no contienen contrasenas, tokens ni datos personales | auto: n3/endpoints.py | salida |
| API-21 | 3 | Tiempos: el percentil 95 de los endpoints principales por debajo del objetivo (p. ej. 500 ms) | auto: n3/carga.py | salida |
| API-22 | 3 | Carga ligera proporcional al uso previsto sin errores ni fugas de conexiones | auto: n3/carga.py | salida |
| API-23 | 3 | Dependencias sin vulnerabilidades conocidas | auto: osv-scanner | salida |
| API-24 | 3 | Si la BD o un servicio externo tarda o cae, hay timeout y mensaje claro; no quedan registros a medias | manual: probar a mano | salida |
| API-25 | 3 | Listas grandes paginadas; ningun endpoint carga miles de registros en memoria | auto: pytest | salida |
| API-26 | 3 | Copia de seguridad y restauracion de la base de datos probadas al menos una vez | manual: probar a mano | archivo |
| API-27 | 2 | Endurecimiento: 20 intentos de login en un minuto contra el servicio LOCAL acaban en 429 con Retry-After; registro y recuperacion igual (E-§5) | auto: n3/carga.py --rate-limit | salida |
| API-28 | 2 | Endurecimiento: con dos usuarios de prueba A y B, A no ve ni edita ni borra lo de B y la respuesta es 404 (E-§3) | manual: probar a mano | salida |
| API-29 | 2 | Endurecimiento: respuesta con las cabeceras CSP, nosniff, Referrer-Policy y frame-ancestors, y sin Server ni X-Powered-By; HSTS si es https (E-§8) | manual: probar a mano | salida |
| API-30 | 2 | Endurecimiento: las rutas privadas devuelven Cache-Control private, no-store (E-§7) | manual: probar a mano | salida |
| API-31 | 2 | Endurecimiento: una peticion con un Origin no permitido no recibe Access-Control-Allow-Origin (E-§8) | manual: probar a mano | salida |
| API-32 | 2 | Endurecimiento: un error forzado (entrada rota o fallo interno) devuelve mensaje generico con id y sin traza, ruta ni version (E-§2) | manual: probar a mano | salida |
| API-33 | 2 | Endurecimiento: un cuerpo enorme devuelve 413 y page_size=100000 se limita al maximo del servidor (E-§1) | manual: probar a mano | salida |
| API-34 | 2 | Endurecimiento: subir un .png que en realidad es texto se rechaza; el archivo valido se guarda fuera de la carpeta publica (E-§1) | manual: probar a mano | archivo |
| API-35 | 2 | Endurecimiento: un X-Forwarded-For falso no cambia la IP que la app registra ni la que usa para limitar (E-§6) | manual: probar a mano | salida |
| API-36 | 3 | Endurecimiento: tras cerrar sesion el refresh token se revoca y reusar el viejo falla; reusar uno ya rotado revoca la familia (E-§4) | manual: probar a mano | salida |
| API-37 | 3 | Endurecimiento: login y recuperacion responden igual y en tiempo parecido exista o no el usuario (E-§4) | manual: probar a mano | salida |
| API-38 | 3 | Endurecimiento: JWT manipulado, con algoritmo none o caducado se rechaza (E-§4) | manual: probar a mano | salida |
| API-39 | 3 | Endurecimiento: las URLs salientes rechazan hosts fuera de la lista y direcciones privadas o de metadatos (SSRF) (E-§9) | manual: probar a mano | salida |
| API-40 | 3 | Endurecimiento: pool, timeouts, indices y N+1 revisados con carga ligera sin agotar conexiones (E-§11) | auto: n3/carga.py | salida |
| API-41 | 3 | Endurecimiento: los eventos de seguridad (login fallido, cambio de rol, borrados, exportaciones) quedan en el log con IP anonimizada y sin secretos (E-§12) | manual: probar a mano | archivo |
