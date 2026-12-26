# Matriz OWASP / CWE de la suite (22/12/2026)

Para citar en los informes. Las columnas: WSTG **v4.2** (ultima version estable publicada; lo de `latest` no tiene ids
fijos), capitulo de ASVS **5.0.0**, CWE y, en movil, MASVS **v2.1.0** / MASTG **v2.0.0**.

- **Verificado** el 22/12/2026 que cada codigo existe en su fuente oficial (GitHub OWASP/wstg, OWASP/ASVS, OWASP/masvs,
  OWASP/mastg y cwe.mitre.org). **La asignacion** de cada punto a un codigo es criterio de la suite, no de OWASP.
- `-` = esa fuente no tiene prueba o capitulo propio para el punto. No se rellena a ojo.
- Referencia completa: `WSTG-v42-<codigo>`, `v5.0.0-V8`, `CWE-639`.
- No usar en informes CWE-613 (retirada), ni las "discouraged" CWE-20, 200, 284, 285, 287, 400, 693.

## Puntos de la skill

| Punto | WSTG v4.2 | ASVS 5.0 | CWE |
|---|---|---|---|
| N0.1 / L1 Cuentas criticas con passkey | - | V6 | CWE-308 |
| N0.2 Robo de cookies en el equipo del dueno | - | - | - |
| N0.3 / L2 Claves: cofre, limite, rotacion, minimo privilegio | - | V13 | CWE-798, CWE-250 |
| N0.4 Navegador separado del agente | - | - | - |
| L6 Riesgos del agente (inyeccion de prompt) | - | - | CWE-1427 |
| L3 Copias de seguridad probadas | - | - | - |
| L4 Alertas y registros | - | V16 | CWE-778 |
| L5 Parchear rapido | - | V15 | CWE-1395 |
| N1 Secretos en codigo e historial | WSTG-CONF-04 | V13 | CWE-798, CWE-540 |
| N1 Dependencias con CVE | - | V15 | CWE-1395 |
| N1 Cabeceras (HSTS) | WSTG-CONF-07 | V3 | CWE-319 |
| N1 Modo debug / trazas | WSTG-ERRH-02 | V13 | CWE-489, CWE-209 |
| N1 SRI en scripts de terceros | - | V3 | CWE-353 |
| Inyeccion SQL | WSTG-INPV-05 | V1 | CWE-89 |
| Inyeccion de comandos | WSTG-INPV-12 | V1 | CWE-78 |
| Inyeccion NoSQL | WSTG-INPV-05 | V1 | CWE-943 |
| Inyeccion CRLF en cabeceras | WSTG-INPV-15 | V1 | CWE-113 |
| Inyeccion IMAP/SMTP en correos | WSTG-INPV-10 | V1 | CWE-77 |
| T6 / SSTI | WSTG-INPV-18 | V1 | CWE-1336 |
| B1 Cookies de sesion | WSTG-SESS-02 | V3 | CWE-614, CWE-1004, CWE-1275 |
| B2 Token en localStorage | WSTG-CLNT-12 | V14 | CWE-922 |
| B6 JWT | - | V9 | CWE-347 |
| D1 / T2 SSRF | WSTG-INPV-19 | V1 | CWE-918 |
| D2 Redireccion abierta | WSTG-CLNT-04 | V3 | CWE-601 |
| D3 Path traversal | WSTG-ATHZ-01 | V5 | CWE-22 |
| E Subidas de archivos | WSTG-BUSL-08, WSTG-BUSL-09 | V5 | CWE-434 |
| T10 WebSocket | WSTG-CLNT-10 | V4 | CWE-1385, CWE-862 |
| T11 Subidas: ZIP, URL firmadas, buckets | WSTG-BUSL-08, WSTG-BUSL-09 | V5 | CWE-409, CWE-22, CWE-732 |
| T12 GraphQL: alias, coste, permiso por campo | WSTG-APIT-01 | V4 | CWE-770, CWE-862, CWE-352 |
| T13 Usuarios que se adivinan | WSTG-IDNT-04 | V6 | CWE-204, CWE-208 |
| T13 Credenciales de fabrica y politica de contrasenas | WSTG-ATHN-02, WSTG-ATHN-07 | V6 | CWE-1392, CWE-521 |
| T13 XML con entidades externas | WSTG-INPV-07 | V1 | CWE-611 |
| F1 XSS (DOM, reflejado, almacenado) | WSTG-CLNT-01, WSTG-INPV-01, WSTG-INPV-02 | V1, V3 | CWE-79 |
| F2 postMessage sin origin | WSTG-CLNT-11 | V3 | CWE-346 |
| F3 CSP | - | V3 | CWE-1021 |
| F4 Source maps y secretos en el bundle | WSTG-INFO-05 | V13 | CWE-540, CWE-798 |
| A1 IDOR | WSTG-ATHZ-04 | V8 | CWE-639 |
| A2 Funciones de admin | WSTG-ATHZ-02, WSTG-ATHZ-03, WSTG-CONF-05 | V8 | CWE-862 |
| A3 Multi-tenant | WSTG-ATHZ-02 | V8 | CWE-863, CWE-639 |
| A4 Asignacion masiva | - | V15 | CWE-915 |
| A5 Supabase RLS | WSTG-ATHZ-02 | V8 | CWE-862, CWE-863 |
| B3 Sesion: fijacion | WSTG-SESS-03 | V7 | CWE-384 |
| B3 Sesion: caducidad y logout | WSTG-SESS-06, WSTG-SESS-07 | V7 | CWE-1463, CWE-1465, CWE-1466 |
| B4 Reautenticacion en acciones sensibles | - | V7 | CWE-306 |
| B5 Robo de cookies y AiTM / cookie robada | WSTG-SESS-09 | V7 | CWE-294 |
| B7 OAuth | - | V10 | CWE-601, CWE-352 |
| B8 Recuperacion de contrasena / Toma de cuentas | WSTG-ATHN-09, WSTG-INPV-17 | V6 | CWE-640 |
| B9 Limites de intentos y MFA | WSTG-ATHN-03, WSTG-ATHN-04 | V6 | CWE-307 |
| C Condiciones de carrera | WSTG-BUSL-04 | V15 | CWE-362, CWE-367 |
| G APIs y GraphQL | WSTG-APIT-01, WSTG-CONF-06, WSTG-INPV-03 | V4 | CWE-770, CWE-862 |
| H Logica de negocio | WSTG-BUSL-01, WSTG-BUSL-03, WSTG-BUSL-05, WSTG-BUSL-06 | V2 | CWE-841 |
| Rutas publicas que cambian estado | WSTG-BUSL-02, WSTG-SESS-05 | V8 | CWE-306, CWE-352 |
| Matriz de acceso | WSTG-INFO-06, WSTG-ATHZ-02 | V8 | CWE-862 |
| I Lockfile, scripts de instalacion, paquetes inventados | - | V15 | CWE-829, CWE-494, CWE-1357 |
| I GitHub Actions | - | V15 | CWE-829, CWE-250 |
| I / T9 Docker (root, secretos en capas, dockerd expuesto) | WSTG-CONF-02 | V13 | CWE-250, CWE-306 |
| T1 ORM leaks | - | V8 | CWE-943 |
| T3 Parsers y Unicode | - | V2 | CWE-180 |
| T4 Cache y proxy | WSTG-ATHN-06, WSTG-INPV-15 | V14, V4 | CWE-524, CWE-444 |
| T5 XS-Leaks | - | V3 | CWE-203 |
| T7 Passkeys y SAML a mano | - | V6 | CWE-347 |
| T8 Datos que no son texto | - | V2 | CWE-843 |
| J1 Inyeccion de prompt | - | - | CWE-1427 |
| J2 Salida del modelo a sumideros | - | V1 | CWE-94, CWE-79, CWE-89 |
| J3 Herramientas con demasiado poder | - | - | CWE-250 |
| J4 Exfiltracion por Markdown | - | V3 | CWE-1427 |
| J5 Fuga de prompt y claves | - | V13 | CWE-798 |
| J6 / N5.1 Agotamiento de saldo y DoS de aplicacion | - | V2 | CWE-770, CWE-1333 |
| K Archivos expuestos y backups | WSTG-CONF-03, WSTG-CONF-04 | V13 | CWE-538, CWE-552 |
| K Subdominios huerfanos | WSTG-CONF-10 | - | - |
| K CORS | WSTG-CLNT-07 | V3 | CWE-942 |
| K TLS | WSTG-CRYP-01 | V12 | CWE-319, CWE-295 |
| N5.2 Peor caso de cada clave / N5.3 Simulacro | - | - | - |
| Errores sin fallar en abierto | WSTG-ERRH-01 | V16 | CWE-636, CWE-209 |

## Comprobaciones automaticas

Las reglas propias ya escriben su CWE en `candidatos.json`, `PAQUETE.md`, `INFORME.md` y la ficha de `VERIFICACION.md`.
Las de `nova_auditoria.py` y los escaneres externos no lo escriben: tomarlo de aqui.

| Comprobacion | Origen | WSTG v4.2 | ASVS 5.0 | CWE |
|---|---|---|---|---|
| Regla de Firebase abierta / sin usuario | reglas propias | WSTG-ATHZ-02 | V8 | CWE-862 |
| Firebase: solo `request.auth != null` | reglas propias | WSTG-ATHZ-04 | V8 | CWE-863 |
| Datos personales en logs | reglas propias | - | V16 | CWE-532 |
| Ruta con parametro sin autenticacion (IDOR) | reglas propias | WSTG-ATHZ-04 | V8 | CWE-639 |
| Tabla de rutas y quien entra (`RUTAS.md`) | permisos_rutas | WSTG-INFO-06, WSTG-ATHZ-02 | V8 | CWE-862 |
| Coge un id y no mira de quien es | permisos_rutas | WSTG-ATHZ-04 | V8 | CWE-639 |
| Otro usuario o un visitante ve o cambia un dato ajeno (en vivo) | permisos_dos_usuarios | WSTG-ATHZ-02, WSTG-ATHZ-04 | V8 | CWE-639, CWE-862 |
| Administracion sin rol o sin sesion | permisos_rutas, mirar_fuera | WSTG-ATHZ-02, WSTG-CONF-05 | V8 | CWE-862 |
| Ruta que cambia datos sin comprobar quien llama | permisos_rutas | WSTG-ATHZ-02 | V8 | CWE-306 |
| El codigo pide permiso pero desde fuera se abre | mirar_fuera | WSTG-ATHZ-02 | V8 | CWE-862 |
| Versiones a la vista (Server, X-Powered-By) | mirar_fuera | WSTG-INFO-02, WSTG-INFO-08 | V13 | CWE-497 |
| robots.txt que senala rutas delicadas | mirar_fuera | WSTG-INFO-03 | V13 | CWE-497 |
| Mapa de codigo publicado | mirar_fuera | WSTG-INFO-05 | V13 | CWE-540 |
| Archivos expuestos (.git, .env, copias) | mirar_fuera | WSTG-CONF-04 | V13 | CWE-538, CWE-552 |
| Metodos permitidos (TRACE) | mirar_fuera | WSTG-CONF-06 | V13 | CWE-497 |
| Paginas de error que cuentan de mas | mirar_fuera | WSTG-ERRH-01, WSTG-ERRH-02 | V13, V16 | CWE-209, CWE-489 |
| Faltan cabeceras (CSP, marcos, nosniff) | mirar_fuera | WSTG-CLNT-09 | V3 | CWE-1021 |
| CORS que acepta cualquier origen | mirar_fuera | WSTG-CLNT-07 | V3 | CWE-942 |
| Cookies de sesion vistas en marcha | mirar_fuera | WSTG-SESS-02 | V3 | CWE-614, CWE-1004, CWE-1275 |
| CORS `*` con credenciales | reglas propias | WSTG-CLNT-07 | V3 | CWE-942 |
| pull_request_target / issue_comment / workflow_run | reglas propias | - | V15 | CWE-829 |
| id-token: write global | reglas propias | - | V13 | CWE-250 |
| Action sin fijar por SHA | reglas propias | - | V15 | CWE-829 |
| Clave de cuenta de servicio | reglas propias | WSTG-CONF-04 | V13 | CWE-798 |
| SQL con datos de la peticion | nova_auditoria, Semgrep | WSTG-INPV-05 | V1 | CWE-89 |
| eval / new Function | nova_auditoria, Semgrep | WSTG-INPV-11 | V1 | CWE-94 |
| HTML sin escapar | nova_auditoria | WSTG-CLNT-01 | V1 | CWE-79 |
| Comando con shell | nova_auditoria, Semgrep | WSTG-INPV-12 | V1 | CWE-78 |
| Deserializacion insegura | nova_auditoria, Semgrep | - | V1 | CWE-502 |
| Secreto o contrasena en el codigo, .env versionado | nova_auditoria, gitleaks | WSTG-CONF-04 | V13 | CWE-798, CWE-540 |
| JWT sin caducidad / sin verificar / `none` | nova_auditoria, Semgrep | - | V9 | CWE-347 (firma) |
| Hash debil de contrasenas | nova_auditoria, Semgrep | WSTG-CRYP-04 | V11 | CWE-916, CWE-328 |
| Contrasena en texto plano en la BD | nova_auditoria | - | V6 | CWE-256 |
| Conexion a la BD como root | nova_auditoria | - | V13 | CWE-250 |
| service_role en el cliente | nova_auditoria | - | V13 | CWE-798 |
| Tabla sin RLS | nova_auditoria | WSTG-ATHZ-02 | V8 | CWE-862 |
| Express sin helmet | nova_auditoria | - | V3 | CWE-1021 |
| Login sin limite de intentos | nova_auditoria | WSTG-ATHN-03 | V6 | CWE-307 |
| Cookies sin flags | nova_auditoria, Semgrep | WSTG-SESS-02 | V3 | CWE-614, CWE-1004, CWE-1275 |
| Token en localStorage | nova_auditoria | WSTG-CLNT-12 | V14 | CWE-922 |
| Asignacion masiva | nova_auditoria, Semgrep | - | V15 | CWE-915 |
| Contaminacion de prototipo | nova_auditoria | - | V15 | CWE-1321 |
| SSRF | nova_auditoria, Semgrep | WSTG-INPV-19 | V1 | CWE-918 |
| Redireccion abierta | nova_auditoria | WSTG-CLNT-04 | V3 | CWE-601 |
| Path traversal | nova_auditoria, Semgrep | WSTG-ATHZ-01 | V5 | CWE-22 |
| Source maps activados | nova_auditoria | WSTG-INFO-05 | V13 | CWE-540 |
| TLS sin verificar | nova_auditoria | WSTG-CRYP-01 | V12 | CWE-295 |
| Dependencia vulnerable | npm audit, pip-audit, OSV, composer | - | V15 | CWE-1395 |

## Movil (MASVS / MASTG)

| Punto | MASVS | MASTG | CWE |
|---|---|---|---|
| App Android sin `debuggable` | MASVS-RESILIENCE-4 | MASTG-TEST-0226 | CWE-489 |
| Sin trafico en claro | MASVS-NETWORK-1 | MASTG-TEST-0235, MASTG-TEST-0233 | CWE-319 |
| Tokens en Keystore / EncryptedSharedPreferences | MASVS-STORAGE-1 | MASTG-TEST-0287 | CWE-312, CWE-922 |
| Claves criptograficas en el codigo | MASVS-CRYPTO-2 | MASTG-TEST-0212 | CWE-798 |
| Datos personales en logs de la app | MASVS-STORAGE-2 | MASTG-TEST-0231 | CWE-532 |
| Componente Android exportado | MASVS-PLATFORM-1 | - | CWE-926 |
| Sin autorizacion en el cliente | MASVS-AUTH-1 | - | CWE-602 |

Electron, Flet y Swing: MASVS no los cubre (es solo movil); usar CWE-602 y CWE-798.

## Huecos

Pruebas de WSTG v4.2 que **ningun punto de la suite** cubre de forma expresa:

| Categoria | Sin cubrir |
|---|---|
| INFO (reconocimiento) | 01 buscadores, 04 otras apps en el servidor, 07 caminos de ejecucion, 09, 10 arquitectura. 02, 03, 05, 06 y 08: cubiertos el 22/12 por `mirar_fuera.py` y `permisos_rutas.py`, solo en local |
| CONF | 01 red, 08 politica RIA, 09 permisos de archivos, 11 almacenamiento en la nube (buckets fuera de Firebase/Supabase) |
| IDNT | 01 definicion de roles, 02 registro, 03 alta de cuentas, 05 politica de nombres |
| ATHN | 01 credenciales en claro, 05 recordar contrasena, 08 preguntas de seguridad, 10 canales alternativos |
| SESS | 01 esquema de sesion, 04 variables de sesion expuestas, 08 session puzzling |
| INPV | 04 **contaminacion de parametros**, 06 LDAP, 08 SSI, 09 XPath, 13 formato/desbordamiento, 14 incubada, 16 peticiones entrantes |
| CRYP | 02 padding oracle, 03 datos sensibles sin cifrar (solo de pasada) |
| BUSL | 07 defensas contra el mal uso (deteccion y respuesta automatica) |
| CLNT | 02 ejecucion de JS, 03 inyeccion HTML, 05 CSS, 06 manipulacion de recursos, 08 Flash, 09 clickjacking (solo `frame-ancestors`), 13 XSSI |

WebSocket, subidas, GraphQL, usuarios que se adivinan, credenciales y XML: cubiertos desde el 22/12 en T10 a T13.
ASVS: sin punto propio para V17 (WebRTC) y apenas V11 (criptografia). MASVS: fuera CODE, PRIVACY y casi todo PLATFORM.
