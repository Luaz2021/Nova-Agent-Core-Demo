# Lista: movil (MOV)
Para apps moviles empaquetadas (APK o AAB de Android, iOS), hechas con Flet, Flutter o nativas. Sale de PLAN_QA_3_NIVELES (Maestro, adb, AVD), mobile-security-masvs y store-publishing-compliance. iOS sin Mac o CI con macOS se marca NO APLICA con motivo, nunca OK.

| id | nivel | punto | como | prueba |
|---|---|---|---|---|
| MOV-01 | 1 | El proyecto compila o pasa el analisis estatico (flutter analyze o equivalente) | auto: qa.py nivel1 | salida |
| MOV-02 | 1 | Sin secretos ni claves en el diff ni dentro del codigo de la app | auto: qa.py nivel1 | salida |
| MOV-03 | 1 | Tests unitarios del modulo tocado en verde | auto: qa.py nivel1 | salida |
| MOV-04 | 2 | Compilar el APK de depuracion sin errores | auto: qa.py nivel2 | archivo |
| MOV-05 | 2 | Instalar el APK en el emulador y abrirlo hasta la primera pantalla sin cierre inesperado | auto: adb install | captura |
| MOV-06 | 2 | Logcat durante el recorrido sin FATAL EXCEPTION ni ANR | auto: adb logcat | salida |
| MOV-07 | 2 | Flujo principal por rol (entrar, ver, accion principal) con Maestro | auto: maestro test | salida |
| MOV-08 | 2 | Los permisos se piden solo al usarlos, con explicacion previa, y la app funciona si el usuario dice que no | manual: probar a mano | captura |
| MOV-09 | 2 | Sin red: modo limitado con aviso y reintento; al volver la red se recupera sin reiniciar | manual: probar a mano | captura |
| MOV-10 | 2 | Boton atras de Android: sube un nivel, no cierra la app en mitad de un formulario ni deja pantallas fantasma | manual: probar a mano | captura |
| MOV-11 | 2 | Rotar la pantalla no pierde lo escrito ni rompe el layout | manual: probar a mano | captura |
| MOV-12 | 2 | Mandar la app a segundo plano y volver, o matarla y abrirla, recupera el estado correcto | manual: probar a mano | captura |
| MOV-13 | 2 | Capturas a pantalla pequena (360 px) y grande o tablet sin desbordes ni textos cortados | manual: mirar captura | captura |
| MOV-14 | 3 | Teclado: el campo activo no queda tapado y se cierra al tocar fuera | manual: probar a mano | captura |
| MOV-15 | 3 | Objetivos tactiles de 48 px o mas y contraste 4.5:1 en texto | manual: mirar captura | captura |
| MOV-16 | 3 | Tamano de fuente grande del sistema y TalkBack: etiquetas legibles y orden de lectura correcto | manual: probar a mano | captura |
| MOV-17 | 3 | MASVS almacenamiento: tokens y datos personales en almacen seguro (Keystore o Keychain), nunca en texto plano | manual: probar a mano | salida |
| MOV-18 | 3 | MASVS red: todo el trafico por TLS, sin cleartext permitido ni NSAllowsArbitraryLoads | auto: semgrep | salida |
| MOV-19 | 3 | Nada sensible (token, correo, telefono) en logcat ni en logs de la app | auto: adb logcat | salida |
| MOV-20 | 3 | Sin claves maestras ni service_role en el binario release descompilado | auto: gitleaks | salida |
| MOV-21 | 3 | Release con ofuscacion R8 activa y sin modo depuracion ni backup permitido en el manifiesto | manual: probar a mano | archivo |
| MOV-22 | 3 | Dependencias sin vulnerabilidades conocidas | auto: osv-scanner | salida |
| MOV-23 | 3 | Tienda: targetSdk exigido por Google Play, AAB firmado y bibliotecas nativas alineadas a 16 KB | manual: probar a mano | salida |
| MOV-24 | 3 | Tienda: icono, capturas, descripcion y ficha de seguridad de datos coinciden con lo que hace la app | manual: mirar captura | captura |
| MOV-25 | 3 | Tienda: politica de privacidad con URL publica y eliminacion de cuenta dentro de la app si hay registro | manual: probar a mano | captura |
| MOV-26 | 3 | Tienda: si hay contenido de usuarios, denuncia y bloqueo funcionan | manual: probar a mano | captura |
| MOV-27 | 3 | iOS: compilar y recorrer el flujo principal en simulador (CI con macOS); sin Mac queda NO APLICA con motivo | manual: probar a mano | captura |
| MOV-28 | 2 | Endurecimiento: el servidor recalcula precios, permisos y estados; una peticion con valores manipulados desde el cliente no los cambia (E-§3) | manual: probar a mano | salida |
| MOV-29 | 2 | Endurecimiento: la API limita por cuenta, no solo por IP: 20 intentos de login en un minuto dan 429 (E-§5) | manual: probar a mano | salida |
| MOV-30 | 3 | Endurecimiento: los tokens estan en Keystore o EncryptedSharedPreferences, no en SharedPreferences en claro ni en el codigo (E-§15) | manual: probar a mano | archivo |
| MOV-31 | 3 | Endurecimiento: network_security_config sin cleartext y sin confiar en certificados de usuario; si hay pinning, con pin de reserva (E-§15) | manual: probar a mano | archivo |
| MOV-32 | 3 | Endurecimiento: la sesion se revoca en el servidor al cerrar sesion en la app; reusar el refresh viejo falla (E-§4) | manual: probar a mano | salida |
