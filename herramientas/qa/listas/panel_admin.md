# Lista: panel_admin (PAN)
Para paneles de administracion, backoffice, dashboards y CRM internos (Flet, web o cualquier otro), con login y roles. Sale de GUIA_PANELES (reglas y checklist de 20 puntos), GUIA_UX_UI_QA y del incidente del panel de Cerca. Suma app_flet si esta hecho en Flet y api_backend si tiene servidor propio.

| id | nivel | punto | como | prueba |
|---|---|---|---|---|
| PAN-01 | 1 | Entrar con cada rol y llegar a su pantalla de inicio sin excepciones ni texto de error en pantalla | auto: qa.py nivel1 | salida |
| PAN-02 | 1 | Pulsar cada boton de cada pantalla con datos reales: ninguno lanza excepcion ni deja la vista rota | auto: qa.py nivel1 | salida |
| PAN-03 | 1 | Ninguna pantalla muestra texto tecnico al usuario (nombres de campo como doc_id, trazas, None, undefined) | auto: qa.py nivel1 | salida |
| PAN-04 | 1 | Los datos reales con campos que faltan o vienen nulos no provocan KeyError ni pantalla en blanco | auto: qa.py nivel1 | salida |
| PAN-05 | 1 | Tests del modulo tocado en verde | auto: qa.py nivel1 | salida |
| PAN-06 | 1 | Sin secretos ni claves en el diff | auto: qa.py nivel1 | salida |
| PAN-07 | 2 | Un rol sin permiso recibe 403 en el servidor al llamar a cada accion restringida, aunque la interfaz oculte el boton | auto: pytest | salida |
| PAN-08 | 2 | Una ruta privada abierta sin sesion redirige al login y no muestra datos | auto: qa_cliente.py | salida |
| PAN-09 | 2 | Con sesion caducada la accion pide entrar de nuevo y no pierde ni duplica datos | manual: probar a mano | captura |
| PAN-10 | 2 | Cada rol ve en el menu solo lo suyo; el rol con menos permisos no ve secciones de admin | manual: mirar captura | captura |
| PAN-11 | 2 | Cada accion de crear, editar o borrar deja un registro de auditoria con quien, que y cuando | auto: pytest | salida |
| PAN-12 | 2 | Borrar o accion irreversible pide confirmacion con texto que explica la consecuencia y botones con el nombre de la accion | manual: probar a mano | captura |
| PAN-13 | 2 | Toda tabla tiene busqueda, orden por cabecera, paginacion y estado vacio con explicacion y accion | manual: mirar captura | captura |
| PAN-14 | 2 | Los filtros dan resultados correctos y el filtro activo se ve con indicador; quitarlo devuelve la lista completa | manual: probar a mano | captura |
| PAN-15 | 2 | Lista con 0, 1 y 100 o mas registros se ve bien; texto muy largo se corta con elipsis y no rompe la fila | manual: mirar captura | captura |
| PAN-16 | 2 | Mientras carga se ve un indicador y nunca el mensaje "sin registros"; si falla sale error claro con Reintentar | manual: probar a mano | captura |
| PAN-17 | 2 | Los formularios de edicion validan campos y muestran el error junto al campo; doble clic en guardar no duplica | manual: probar a mano | captura |
| PAN-18 | 3 | Capturas a 390, 768 y 1440 por cada rol y pantalla sin desbordes ni recortes | auto: revisar_interfaz.py | captura |
| PAN-19 | 3 | Barra lateral con seccion activa marcada; cabecera con titulo, busqueda y como mucho 5 acciones visibles | manual: mirar captura | captura |
| PAN-20 | 3 | Tabla con numeros alineados a la derecha, cabecera clara, casillas de seleccion y barra de acciones en lote al marcar | manual: mirar captura | captura |
| PAN-21 | 3 | Exportar a CSV o Excel descarga el archivo con las columnas y filas del filtro aplicado, y con tildes bien | manual: probar a mano | archivo |
| PAN-22 | 3 | Graficas con titulo, unidad y etiqueta directa; sin 3D, sin tartas de mas de 5 porciones ni gauges en la vista principal | manual: mirar captura | captura |
| PAN-23 | 3 | Estados exito, aviso y error con texto o icono, no solo color | manual: mirar captura | captura |
| PAN-24 | 3 | Contraste 4.5:1 en texto y 3:1 en texto grande y componentes; modo oscuro del mismo sistema de color | manual: mirar captura | captura |
| PAN-25 | 3 | Una sola familia de letra, tamanos de una escala, espaciado en multiplos de 4 y sin degradados en datos | manual: mirar captura | captura |
| PAN-26 | 3 | Cambiar de rol o cerrar sesion limpia datos en pantalla; atras del navegador no muestra datos del usuario anterior | manual: probar a mano | captura |
| PAN-27 | 3 | Informe del recorrido completo por rol sin fallos graves abiertos | auto: qa.py nivel3 | archivo |
| PAN-28 | 2 | Endurecimiento: un usuario sin rol admin recibe 404 o 403 en cada ruta de administracion pidiendola directamente (E-§3) | manual: probar a mano | salida |
| PAN-29 | 2 | Endurecimiento: las rutas admin responden 429 tras unos 20 intentos de login en un minuto (E-§5) | manual: probar a mano | salida |
| PAN-30 | 3 | Endurecimiento: el MFA es obligatorio para entrar como admin (E-§4) | manual: probar a mano | captura |
| PAN-31 | 3 | Endurecimiento: las acciones de admin (cambios de rol, borrados, exportaciones) quedan auditadas con quien, cuando e IP anonimizada (E-§12) | manual: probar a mano | archivo |
| PAN-32 | 3 | Endurecimiento: cabeceras de seguridad, cookies con flags y Cache-Control private, no-store en el panel (E-§7, E-§8) | manual: probar a mano | salida |
