# Lista: escritorio (ESC)
Para aplicaciones de escritorio (Windows sobre todo) empaquetadas como ejecutable o instalador: Flet, Flutter, Electron o Python. Sale de PLAN_QA_3_NIVELES (pywinauto o windows-mcp) y de GUIA_UX_UI_QA. Suma app_flet si esta hecha en Flet.

| id | nivel | punto | como | prueba |
|---|---|---|---|---|
| ESC-01 | 1 | El codigo tocado pasa lint y las vistas se construyen sin excepcion | auto: qa.py nivel1 | salida |
| ESC-02 | 1 | Tests del modulo tocado en verde | auto: qa.py nivel1 | salida |
| ESC-03 | 1 | Sin secretos ni claves en el diff | auto: qa.py nivel1 | salida |
| ESC-04 | 2 | El ejecutable generado abre hasta la pantalla principal sin errores | auto: qa.py nivel2 | captura |
| ESC-05 | 2 | Sin ventana de consola visible al arrancar la version empaquetada | manual: mirar captura | captura |
| ESC-06 | 2 | Recorrer las pantallas principales en el ejecutable real y comprobar que cada boton responde | auto: pywinauto | salida |
| ESC-07 | 2 | Cerrar la ventana termina el proceso: no queda ningun proceso colgado en el administrador de tareas | auto: tasklist | salida |
| ESC-08 | 2 | Abrir una segunda copia avisa o enfoca la primera, sin corromper datos | manual: probar a mano | captura |
| ESC-09 | 3 | Ventana al minimo, maximizada, redimensionada y a 1280 y 1920 px de ancho sin controles cortados | manual: mirar captura | captura |
| ESC-10 | 3 | Escalado de pantalla al 125 y 150 por ciento sin textos cortados ni borrosos | manual: mirar captura | captura |
| ESC-11 | 3 | Ruta de instalacion y de datos con espacios y tildes (C:/Users/Alejandro Muñoz) funciona | manual: probar a mano | captura |
| ESC-12 | 3 | El instalador instala, crea acceso directo y la app abre desde el menu de inicio | manual: probar a mano | captura |
| ESC-13 | 3 | El desinstalador quita la app y los accesos; los datos del usuario se conservan o se pregunta | manual: probar a mano | captura |
| ESC-14 | 3 | Actualizar sobre una version anterior mantiene configuracion y datos | manual: probar a mano | captura |
| ESC-15 | 3 | Los datos se guardan en la carpeta del usuario, no en la carpeta de instalacion con permisos de admin | manual: probar a mano | salida |
| ESC-16 | 3 | Sin red: la app avisa y no se cuelga; al volver la red se recupera | manual: probar a mano | captura |
| ESC-17 | 3 | Un fallo inesperado muestra mensaje legible y deja un log; no cierra la app en silencio | manual: probar a mano | archivo |
| ESC-18 | 3 | Navegacion por teclado: tabulador, intro y escape funcionan; foco visible | manual: probar a mano | captura |
| ESC-19 | 3 | Contraste 4.5:1 y tamano de fuente legible en tema claro y oscuro | manual: mirar captura | captura |
| ESC-20 | 3 | Ejecutable firmado o con aviso conocido de SmartScreen documentado; sin antivirus que lo marque | manual: probar a mano | salida |
| ESC-21 | 3 | Dependencias sin vulnerabilidades conocidas | auto: osv-scanner | salida |
| ESC-22 | 3 | El rendimiento es aceptable: arranque en menos de 5 s y memoria estable tras 10 minutos de uso | manual: probar a mano | salida |
| ESC-23 | 2 | Endurecimiento: sin secretos ni claves en el binario o paquete (se revisa descomprimido) (E-§10, E-§15) | auto: gitleaks | salida |
| ESC-24 | 3 | Endurecimiento: la autorizacion vive en el servidor; con otro usuario de prueba la app no muestra ni cambia datos ajenos (E-§3) | manual: probar a mano | salida |
| ESC-25 | 3 | Endurecimiento: Electron con contextIsolation activo y nodeIntegration apagado; las actualizaciones se verifican firmadas antes de aplicarse (E-§15) | manual: probar a mano | archivo |
