# Lista: app_flet (FLT)
Para aplicaciones hechas con Flet (escritorio, web o movil): cualquier vista, componente o flujo. Nace del incidente del panel de Cerca, donde llegaron rotos a produccion errores de tema, layout, datos y montaje de vistas. Se suma a movil, escritorio o panel_admin segun el destino.

| id | nivel | punto | como | prueba |
|---|---|---|---|---|
| FLT-01 | 1 | Cada vista tocada se construye con cada rol y pasa por el serializador de Flet sin excepcion | auto: qa.py nivel1 | salida |
| FLT-02 | 1 | Entrar con cada rol y llegar a su pantalla sin errores en el log del servidor | auto: qa.py nivel1 | salida |
| FLT-03 | 1 | Pulsar cada boton de cada pantalla con datos reales sin que reviente | auto: qa.py nivel1 | salida |
| FLT-04 | 1 | Ningun atributo de tema o de control inexistente en la version de Flet instalada (comprobar contra el codigo instalado, no de memoria) | auto: qa.py nivel1 | salida |
| FLT-05 | 1 | Ningun Row con wrap=True contiene un hijo con expand | auto: qa.py nivel1 | salida |
| FLT-06 | 1 | Ningun control con ancho infinito (expand o width inf) dentro de un Row sin limite | auto: qa.py nivel1 | salida |
| FLT-07 | 1 | Ningun scroll ni expand anidado dentro de un contenedor que ya hace scroll | auto: qa.py nivel1 | salida |
| FLT-08 | 1 | Dropdown con opciones ft.dropdown.Option y nunca con cadenas sueltas | auto: qa.py nivel1 | salida |
| FLT-09 | 1 | TextField con min_lines no mayor que max_lines, tambien tras pulsar botones que cambian el campo | auto: qa.py nivel1 | salida |
| FLT-10 | 1 | Ninguna llamada a run_task ni a tareas de red durante la construccion de la vista; se lanzan al montar | auto: qa.py nivel1 | salida |
| FLT-11 | 1 | Ninguna pantalla pinta texto de error tecnico (doc_id, trazas, None) | auto: qa.py nivel1 | salida |
| FLT-12 | 1 | Campos que faltan en los datos reales no provocan KeyError: se usa get con valor por defecto | auto: qa.py nivel1 | salida |
| FLT-13 | 1 | Lint y tests del modulo tocado en verde | auto: qa.py nivel1 | salida |
| FLT-14 | 1 | Sin secretos ni claves en el diff | auto: qa.py nivel1 | salida |
| FLT-15 | 2 | Flujo de punta a punta por rol (login, pantalla destino, accion principal) en modo web con semantica activada | auto: qa.py nivel2 | salida |
| FLT-16 | 2 | Las llamadas a la API existen y la vista tolera la forma real de la respuesta, tambien lista vacia y error | auto: pytest | salida |
| FLT-17 | 2 | La navegacion adaptativa cambia con el ancho: barra inferior en movil, rail o lateral en escritorio | manual: mirar captura | captura |
| FLT-18 | 2 | Capturas a 390, 768 y 1440 por pantalla sin desbordes, recortes ni texto cortado | auto: revisar_interfaz.py | captura |
| FLT-19 | 2 | Estados vacio, cargando, error y sin red de cada vista con texto y accion | manual: probar a mano | captura |
| FLT-20 | 2 | Ver como invitado: sin pantallas ni enlaces de cuenta; como registrado: sin "Entrar" | manual: mirar captura | captura |
| FLT-21 | 2 | Formularios: vacio, solo espacios, texto muy largo, emoji, ñ y coma decimal se tratan bien; doble clic no duplica | manual: probar a mano | captura |
| FLT-22 | 2 | Lo que se hace con el dedo (filas deslizables, listas) tambien se puede con raton en escritorio | manual: probar a mano | captura |
| FLT-23 | 3 | Tema claro y oscuro con contraste 4.5:1 en texto y 3:1 en componentes | manual: mirar captura | captura |
| FLT-24 | 3 | Texto muy largo y numeros grandes (1.250.000) no rompen filas ni tarjetas | manual: mirar captura | captura |
| FLT-25 | 3 | Rotar, redimensionar y cambiar el tamano de fuente del sistema sin romper el layout | manual: probar a mano | captura |
| FLT-26 | 3 | Rutas y recarga: recargar a mitad de flujo y volver atras conservan o recuperan el estado sin pantalla rota | manual: probar a mano | captura |
| FLT-27 | 3 | Informe final del recorrido completo de roles y pantallas sin fallos graves abiertos | auto: qa.py nivel3 | archivo |
| FLT-28 | 2 | Endurecimiento: sin secretos ni claves en el codigo ni en el paquete de la app (E-§10, E-§15) | auto: gitleaks | salida |
| FLT-29 | 2 | Endurecimiento: la autorizacion se hace en el servidor; cambiar el rol o el id desde la app no da acceso a datos ajenos (E-§3) | manual: probar a mano | salida |
| FLT-30 | 3 | Endurecimiento: los permisos se comprueban con dos usuarios de prueba y la respuesta a lo ajeno es 404 (E-§3) | manual: probar a mano | salida |
