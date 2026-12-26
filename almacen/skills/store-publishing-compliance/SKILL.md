---
name: store-publishing-compliance
trigger: model_decision
description: "Requisitos oficiales (2025-2026) y checklist anti-rechazo para publicar apps (especialmente multiplataforma Flutter/Flet y marketplaces/UGC tipo Wallapop) en Google Play Store y Apple App Store. Activar al preparar builds de produccion, revisar politicas de tienda, permisos, pagos IAP/fisicos, privacidad o depurar rechazos."
---

# Publicacion y Cumplimiento en Google Play Store & Apple App Store (2025-2026)

Reglas oficiales verificadas y filtros anti-rechazo para llevar una app a produccion sin bloqueos ni suspensiones. Para el catalogo detallado de casos reales de rechazo en foros y su solucion practica, leer `references/rechazos-reales-foros.md`.

---

## 1. Google Play Store — Reglas Obligatorias (2025-2026)

### A. Cuenta, coste y pruebas cerradas
- **Coste:** 25 USD pago unico (tarjeta bancaria; no prepago).
- **Personal vs Organizacion:**
  - **Personal:** verificacion de identidad (DNI/pasaporte) + correo/telefono OTP. Prohibida en banca/salud/VPN/gobierno. **Obligada a Closed Testing** si se creo desde el 13 nov 2023.
  - **Organizacion:** exige **D-U-N-S** de 9 digitos (gratis, tarda ~30 dias; nombre legal y direccion deben coincidir exactos con Google Payments Profile). **Exenta de Closed Testing**, muestra razon social y protege la direccion personal bajo DSA UE.
- **Closed Testing (cuentas personales):**
  - Minimo **12 testers activos** durante **14 dias consecutivos** en track de *Closed Testing* (reclutar 15-20 de colchon; Internal Testing no cuenta).
  - **Regla anti-rechazo:** subir 2-3 actualizaciones reales durante los 14 dias, pedir uso recurrente y responder el cuestionario de produccion con datos concretos (bugs reales y `versionCode` que los arreglo). **Prohibido** contratar granjas de testers/Fiverr (riesgo de cierre por *High Risk Behavior*).

### B. Requisitos tecnicos del binario
- **Formato y firma:** `.aab` obligatorio + **Play App Signing** + arquitectura **64 bits** (`arm64-v8a`).
- **Target API Level:** desde el **31 de agosto de 2026**, apps nuevas y actualizaciones exigen **`targetSdk >= 36` (Android 16)**. Apps existentes necesitan >= 35 para visibilidad.
- **Alineacion de pagina de 16 KB (Android 15+):** obligatoria para cualquier `.so` nativo (Flutter, CPython, wheels C/Rust). Requiere **NDK r28+** y **AGP 8.5.1+**. **Bloqueo definitivo: 1 de febrero de 2027.** Verificar siempre con APK Analyzer o `readelf -h`.
- **Tamano maximo:** modulo base del `.aab` <= **200 MB** (si supera, usar Play Asset Delivery).

### C. Permisos sensibles y declaraciones (`App content`)
- **Fotos y Videos (vigente desde 28 may 2025):** **PROHIBIDO** `READ_MEDIA_IMAGES` / `READ_MEDIA_VIDEO` en marketplaces, chats o avatares. Usar **Android Photo Picker** (`PickVisualMedia`). Auditar el `AndroidManifest.xml` fusionado final y aplicar `tools:node="remove"` si un plugin antiguo los inyecta; limpiar tambien tracks viejos (Internal/Closed).
- **Ubicacion:** usar solo primer plano (`ACCESS_COARSE_LOCATION` / `ACCESS_FINE_LOCATION`). **Nunca** declarar `ACCESS_BACKGROUND_LOCATION` en un marketplace (exige declaracion, Prominent Disclosure y video).
- **Notificaciones:** `POST_NOTIFICATIONS` en tiempo de ejecucion (Android 13+).
- **Data Safety + Politica de Privacidad:** declarar los datos reales de la app **y de todos los SDKs** (Firebase, Crashlytics, AdMob, Analytics). Politica en URL publica HTTPS (HTTP 200 sin login) y accesible in-app.
- **Account Deletion (obligatorio si hay registro u OAuth):**
  1. Boton funcional de **borrado real** (no solo desactivar) dentro de la app.
  2. **URL web publica dedicada** (sin login obligatorio para leer pasos) declarada en Data Safety.
- **IARC + Publico objetivo:** marcar 16-18 / 18+ en marketplaces para no activar *Families Policy*.
- **EU DSA (Trader Status):** obligatorio declarar si monetizas en la UE.

### D. Marketplace, UGC y Pagos en Google Play
- **UGC obligatorio:** aceptacion de Terminos antes de publicar + boton **Reportar** in-app + boton **Bloquear usuario** in-app + moderacion activa (prohibir armas, drogas, medicamentos con receta, tabaco/vapeadores, falsificaciones).
- **Pagos:**
  - **Bienes fisicos / envios / P2P:** **EXENTOS** (no usar Google Play Billing; usar Stripe, Mangopay, PayPal, etc. con 0% comision Google).
  - **Funciones digitales in-app** (destacar anuncios, boosts, suscripcion PRO, quitar ads): **OBLIGATORIO Google Play Billing** (15% primer millon USD y suscripciones; 30% por encima). En la UE existe Alternative Billing bajo DMA (con reporte API y tarifa reducida).

### E. Activos de ficha de tienda (Google Play)
- Icono: `512x512` PNG 32-bit (max 1 MB).
- Feature Graphic: `1024x500` JPG/PNG 24-bit sin alfa (max 15 MB).
- Capturas: min 2 (max 8/dispositivo), 320-3840 px, sin alfa, max 8 MB.
- Limites: Titulo 30 chars, Descripcion corta 80 chars, Completa 4.000 chars.
- Prohibido en graficos: "#1", "Gratis", "50% off", badges de tienda o CTAs ("Descarga ya").

---

## 2. Apple App Store — Reglas Obligatorias (2025-2026)

### A. Cuenta, coste y cumplimiento UE
- **Coste:** **99 USD/ano** (renovacion anual obligatoria).
- **Compilacion:** exige **macOS + Xcode** (Mac fisico o CI con runners macOS).
- **Organizacion:** exige **D-U-N-S** (9 digitos), sociedad constituida y web corporativa.
- **EU DSA (Trader Status):** obligatorio para distribuir en la UE; si no se completa, Apple retira la app de Europa. Como Individual expone tu direccion fisica/telefono; Organizacion expone datos del D-U-N-S.
- **Acuerdos:** aceptar *Paid Applications Agreement* + formularios fiscales (W-8BEN/W-8BEN-E) y banca si hay IAP.

### B. Requisitos tecnicos y privacidad
- **SDK minimo:** desde el **28 de abril de 2026**, obligatorio compilar con **Xcode 26+ / iOS 26 SDK** (`arm64`).
- **Privacy Manifest (`PrivacyInfo.xcprivacy`):** obligatorio en el target **Runner** declarando Required Reason APIs (`NSPrivacyAccessedAPITypes`: tipicamente `UserDefaults` `CA92.1`, `FileTimestamp` `C617.1`, `DiskSpace` `E174.1`) para evitar el error automatico **`ITMS-91053`**.
- **Exportacion de cifrado (`Info.plist`):** declarar `ITSAppUsesNonExemptEncryption = NO` si solo usas HTTPS/TLS estandar.
- **Purpose Strings (`Info.plist`):** descripciones concretas con ejemplo real (`NSCameraUsageDescription`, `NSLocationWhenInUseUsageDescription`, etc.). Cero claves de permisos que no se usen. Usar `PHPickerViewController` para evitar pedir acceso completo a la galeria.
- **ATT:** si hay tracking entre apps/webs, configurar `NSPrivacyTracking`, `NSPrivacyTrackingDomains` y `NSUserTrackingUsageDescription`.

### C. Clausulas criticas de App Review Guidelines (Marketplaces / UGC)
- **2.1 App Completeness:** cero placeholders/enlaces rotos; probar en red IPv6; fijar `Targeted Device Family = iPhone only` si no hay soporte real de iPad; dar **cuenta demo precargada sin bloqueo OTP real** + video corto en *App Review Notes*.
- **4.2 Minimum Functionality:** prohibido envoltorios de web; incluir valor nativo (push, biometria, haptica, cache offline, Share Sheet).
- **4.8 Sign in with Apple:** si hay cualquier login social (Google, Facebook, etc.), **Sign in with Apple es obligatorio** con el mismo peso visual, y al borrar cuenta debe revocarse su token en backend.
- **5.1.1 y 5.1.1(v) Guest Mode + Borrado in-app:**
  - En marketplaces/catalogos, permitir **Modo Invitado** para explorar anuncios sin obligar a registrarse antes.
  - **Borrado real de cuenta dentro de la app** (mandar a web o email es rechazo automatico en iOS).
- **1.2 UGC (los 4 pilares obligatorios):** (1) filtro de contenido + aceptacion de EULA, (2) boton **Reportar** en 1-2 taps, (3) boton **Bloquear usuario** en 1-2 taps que **oculte su contenido al instante**, (4) contacto visible de soporte/moderacion (<24h).
- **3.1.1 vs 3.1.3(e) Pagos:**
  - **Bienes fisicos / envios (3.1.3(e)):** **DEBEN** ir fuera de IAP (Stripe, Apple Pay, tarjeta; 0% comision Apple).
  - **Digital (3.1.1 — boosts, destacados, PRO):** **DEBEN** ir por Apple StoreKit IAP (30% estandar; 15% Small Business Program <= 1M USD/ano y suscripciones ano 2+). En UE bajo DMA Unified Business Terms: IAP 26%/15%, procesador alternativo in-app 20%/10%, link-out 15%/10%. Prohibido mencionar pagos web externos en el copy. Incluir enlaces clicables a **Privacy Policy y EULA** en el paywall (3.1.2).

### D. Activos obligatorios (App Store Connect)
- Capturas JPG/PNG opaco sRGB sin alfa: **iPhone 6.9"** (`1320x2868`, `1290x2796` o `1260x2736`; fallback 6.5" `1284x2778`); **iPad 13"** (`2064x2752`) solo si soporta iPad.
- Metadatos: App Name 30 chars, Subtitle 30 chars, Promotional Text 170 chars, Keywords 100 bytes, Description 4.000 chars.
- **App Privacy Nutrition Labels** 100% alineadas con `PrivacyInfo.xcprivacy`, SDKs y Politica de Privacidad.

---

## 3. Checklist Pre-Flight Obligatorio (antes de subir cualquier build)
1. **Cuenta y legal:** Organizacion + D-U-N-S (si hay empresa) + DSA UE + Privacy Policy + EULA publicados en HTTPS.
2. **Privacidad y cuentas:** Guest Mode activo (iOS) + Account Deletion real in-app (iOS/Android) + URL web borrado (Android) + Sign in with Apple (si hay login social) + Data Safety / Nutrition Labels cuadradas con SDKs.
3. **UGC:** Aceptacion de Terminos + Reportar + Bloquear con ocultacion inmediata + moderacion de articulos prohibidos.
4. **Pagos:** Bienes fisicos por pasarela externa; boosts/PRO por Play Billing / StoreKit IAP.
5. **Binario Android:** `.aab` + Play App Signing + `arm64-v8a` + `targetSdk >= 36` + alineacion **16 KB** verificada + cero `READ_MEDIA_*` ni `ACCESS_BACKGROUND_LOCATION` en manifest final y tracks viejos + reglas ProGuard/R8 probadas en release con `adb logcat`.
6. **Binario iOS:** Xcode 26+ / iOS 26 SDK + `PrivacyInfo.xcprivacy` en Runner + `ITSAppUsesNonExemptEncryption` + Purpose Strings exactos + iPhone-only (si no hay diseno iPad) + cuenta demo sin OTP + TestFlight probado en dispositivo real.
7. **Higiene Play Console:** Cero VPN/Wi-Fi publica al entrar a Play Console, cero keystores/cuentas recicladas, cero granjas de testers.
