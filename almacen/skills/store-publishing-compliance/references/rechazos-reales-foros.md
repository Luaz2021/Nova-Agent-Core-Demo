# Rechazos Reales, Denegaciones y Suspensiones en Play Store & App Store (Postmortems de Foros 2024-2026)

Recopilacion de casos reales documentados en `r/androiddev`, `r/GooglePlayDeveloper`, `r/iOSProgramming`, `r/FlutterDev`, `r/appledevelopers`, GitHub Issues (`flet-dev/flet`, `serious_python`) y StackOverflow. Formato: **Sintoma -> Causa Raiz -> Solucion Practica**.

---

## 1. Google Play Store — Rechazos Reales

### 1.1 "More testing required to access Google Play production"
- **Sintoma:** Tras 14 dias en Closed Testing con 12+ testers, Google deniega produccion o suspende por *High Risk Behavior*.
- **Causa raiz:** Testers pasivos (instalaron Dia 1 y no volvieron a abrir), 0 actualizaciones subidas durante los 14 dias, respuestas genericas en el cuestionario, usar Internal Testing por error, o contratar granjas de testers en Fiverr (misma IP/dispositivo o cuentas vinculadas a devs baneados).
- **Solucion:** Reclutar 15-20 testers organicos reales (`r/AndroidClosedTesting` con Google Groups o conocidos), pedir uso cada 1-2 dias, publicar 2-3 builds incrementales en esos 14 dias y redactar respuestas tecnicas especificas citando bugs reales y el `versionCode` que los arreglo.

### 1.2 Rechazo por `READ_MEDIA_IMAGES` / `READ_MEDIA_VIDEO`
- **Sintoma:** Bucle de rechazos por *Photo and Video Permissions policy* aunque el dev no haya pedido el permiso manualmente.
- **Causa raiz:** Plugins antiguos de galeria/camara inyectan el permiso en el `AndroidManifest.xml` fusionado, **o** un `.aab` viejo que aun esta activo en *Internal/Closed Testing* sigue conteniendo el permiso (Google escanea todos los tracks activos).
- **Solucion:** Usar Android Photo Picker (`image_picker: ^1.1.2+` o `PickVisualMedia`), bloquear el permiso en `AndroidManifest.xml` con `tools:node="remove"` (para `READ_MEDIA_IMAGES`, `READ_MEDIA_VIDEO` y `READ_MEDIA_VISUAL_USER_SELECTED`), verificar el manifest dentro del `.aab` y sobreescribir/pausar todos los tracks antiguos con el `.aab` limpio.

### 1.3 Rechazo por Ubicacion (`Location Permissions policy`)
- **Sintoma:** Rechazo al pedir `ACCESS_BACKGROUND_LOCATION` o `ACCESS_FINE_LOCATION`.
- **Causa raiz:** Falta de pantalla *Prominent Disclosure* previa al dialogo nativo del SO, ocultar la explicacion en la Privacy Policy, o enviar un video donde el permiso ya estaba concedido.
- **Solucion:** Eliminar `ACCESS_BACKGROUND_LOCATION` si no es estrictamente imprescindible. Si se necesita ubicacion, mostrar dialogo explicativo claro antes del popup nativo y, si pide video, grabar 30-45s desde instalacion limpia mostrando todo el flujo.

### 1.4 Rechazo por Account Deletion
- **Sintoma:** Incumplimiento de *Account Deletion Policy* incluso en apps con solo OAuth o WebView.
- **Causa raiz:** Hacer solo `signOut()` o desactivar cuenta sin borrar datos en servidor; poner URL de Privacy Policy generica, `mailto:`, o una web que exige login sin explicar los pasos.
- **Solucion:** Doble via obligatoria: boton funcional in-app que borre Auth + registros en BD, y URL web publica dedicada (sin login para leer instrucciones) con proceso claro de solicitud.

### 1.5 Data Safety inconsistente con SDKs
- **Sintoma:** *"Data safety section invalid / discrepancy detected"*.
- **Causa raiz:** Marcar "no recopilamos datos" mientras la app empaqueta Firebase (Analytics, Crashlytics, Auth) o AdMob, que recogen *Device IDs*, *Crash logs* y *Diagnostics*.
- **Solucion:** Auditar todas las dependencias reales y rellenar Data Safety siguiendo la tabla oficial de cada SDK incluido.

### 1.6 Suspension por "High Risk Behavior" / "Associated Accounts"
- **Sintoma:** Terminacion permanente de la cuenta de Play Console.
- **Causa raiz:** Acceder a Play Console desde Wi-Fi publica/coworking/VPN compartida con devs baneados; reutilizar tarjeta, perfil de pagos, telefono, direccion, keystore o codigo de una cuenta cerrada; usar granjas de testers de pago; acumular rechazos seguidos en cuenta nueva.
- **Solucion:** Prevencion total (red privada propia, keystore nuevo, perfil limpio). Si ocurre por falso positivo: apelar para obtener Appeal/Routing ID, escalar en Google Play Help Community via Product Expert y, en la UE, acudir a Google Play Mediation Scheme (CEDR).

### 1.7 Fallos tecnicos especificos de Flet / Flutter en `.aab`
- **Error 16 KB page size (Flet Issue #5607):**
  - *Causa:* `.so` de `serious_python` o wheels C/Rust sin alineacion ELF de 16 KB (`p_align >= 0x4000`).
  - *Solucion:* Android SDK Build-Tools 35+, NDK r28+, AGP 8.5.1+, version reciente de Flet + `serious_python` (0.9.4+) y `useLegacyPackaging = false` (`android:extractNativeLibs="false"`).
- **Crashes en release con `serious_python` / ProGuard R8:**
  - *Causa:* R8 elimina clases de method channels/bridge Python o librerias nativas fallan solo en release (`SIGABRT`, `libpyjni.so`).
  - *Solucion:* Probar siempre build **release** real con `adb logcat` antes de subir; anadir reglas `-keep` en `proguard-rules.pro` para los canales Flutter y el bridge Python.
- **Tamano inflado por ABIs sobrantes:**
  - *Solucion:* Ejecutar limpieza de `build/` y `.flet/` antes de compilar y entregar siempre `.aab` (`flet build aab`) para que Google Play haga split automatico por arquitectura.

---

## 2. Apple App Store — Rechazos Reales

### 2.1 Guideline 4.2 (Minimum Functionality)
- **Sintoma:** Rechazo a apps Flutter/Flet/RN por parecer "una web envuelta".
- **Causa raiz:** Abusar de WebViews, abrir en un muro de login vacio o no integrar funciones nativas de iOS.
- **Solucion:** Mostrar contenido util desde el inicio e integrar capacidades nativas (push, biometria, haptica, cache offline, Share Sheet).

### 2.2 Guideline 2.1 (App Completeness — iPad, IPv6, OTP)
- **Sintoma:** Crash al abrir en revision o rechazo por no poder probar la app.
- **Causa raiz:** (1) Soporte iPad activo por defecto provoca overflow/crash en revision sobre iPad; (2) backend/IP hardcodeada falla en la red IPv6-only de Apple; (3) registro con OTP/SMS real que el revisor no puede recibir.
- **Solucion:** Fijar `Targeted Device Family = iPhone only` si no esta disenada para tablet; usar DNS compatible con IPv6; crear cuenta demo precargada con bypass OTP y adjuntar video de 30-60s en *App Review Notes*; probar siempre el build exacto en TestFlight sobre dispositivo fisico.

### 2.3 Guideline 4.8 (Sign in with Apple)
- **Sintoma:** Rechazo inmediato al tener Google Sign-In u otro login social.
- **Causa raiz:** Cualquier OAuth de terceros obliga a ofrecer Sign in with Apple con igual prominencia y soporte de email privado.
- **Solucion:** Integrar Sign in with Apple (y revocar su token al borrar cuenta) o dejar solo email/contrasena.

### 2.4 Guideline 5.1.1 y 5.1.1(v) (Muro de login en Marketplace + Borrado in-app)
- **Sintoma:** Rechazo por exigir registro antes de ver el catalogo o por redirigir a web/email para borrar cuenta.
- **Causa raiz:** Apple prohibe bloquear la exploracion de un marketplace/catalogo sin cuenta, y exige iniciar el borrado real dentro de la app iOS.
- **Solucion:** Implementar **Guest Mode** (navegar, buscar y ver anuncios sin login; pedir cuenta solo para publicar, chatear, guardar o comprar) y boton nativo de borrado real en Ajustes.

### 2.5 Guideline 3.1.1 y 3.1.2 (IAP en Boosts/PRO + EULA)
- **Sintoma:** Rechazo por cobrar destacados/PRO con Stripe o por faltar EULA en paywalls.
- **Causa raiz:** Confundir exencion de bienes fisicos con funciones digitales; mencionar precios web mas baratos; omitir enlaces clicables a EULA y Privacy Policy en pantallas de suscripcion.
- **Solucion:** Destacados/boosts/PRO por StoreKit IAP; bienes fisicos por Stripe/Apple Pay; cero menciones a checkout web; enlaces visibles a Privacy Policy y EULA en el paywall y ficha de App Store Connect.

### 2.6 Guideline 1.2 (UGC)
- **Sintoma:** Rechazo en minutos en apps con anuncios, perfiles o chat.
- **Causa raiz:** Tener "Reportar" sin "Bloquear", o bloquear sin ocultar inmediatamente los anuncios/mensajes de ese usuario.
- **Solucion:** Reportar y Bloquear accesibles en 1-2 taps, ocultacion inmediata al bloquear, filtro basico en backend, aceptacion de EULA y contacto de soporte (<24h).

### 2.7 Error automatico `ITMS-91053` (`PrivacyInfo.xcprivacy`)
- **Sintoma:** Email automatico de Apple rechazando el binario recien subido por *Missing API declaration*.
- **Causa raiz:** Flutter, CocoaPods o Flet usan APIs restringidas (`UserDefaults`, `FileTimestamp`, `DiskSpace`) sin `PrivacyInfo.xcprivacy` o sin marcar **Target Membership -> Runner**.
- **Solucion:** Anadir `ios/Runner/PrivacyInfo.xcprivacy` marcado en Runner Target con los codigos `CA92.1` (UserDefaults), `C617.1` (FileTimestamp) y `E174.1` (DiskSpace), y actualizar plugins (`flutter pub upgrade` + `pod install`).
