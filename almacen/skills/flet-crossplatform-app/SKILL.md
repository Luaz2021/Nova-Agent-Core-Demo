---
name: flet-crossplatform-app
trigger: model_decision
description: "Arquitectura, toolchain y empaquetado de aplicaciones Python Flet para Web, Escritorio (Windows/macOS/Linux) y Android Play Store (flet build aab/web/windows). Activar al disenar, estructurar, asegurar o compilar proyectos multiplataforma con Flet."
---

# Python Flet Multiplataforma: Web + Escritorio + Google Play Store

Guia operativa para construir y empaquetar una app Flet que corra en los 3 destinos sin romper seguridad, rendimiento ni compilacion.

---

## 1. Versiones y Toolchain Obligatorio

### Python y Flet (2025-2026)
- **Python host:** 3.10+ (recomendado **3.12 o 3.13** para maxima disponibilidad de wheels). `flet build` empaqueta un runtime CPython standalone (`--python-version 3.12`).
- **Rama `0.28.x` vs `1.0+`:** Flet 1.0 no es drop-in compatible con `0.28` (pasa a modelo **single-threaded async**, `ft.run(main)`, `page.shared_preferences`, `FilePicker` como servicio async en `page.services`, `page.show_dialog()`). Fijar version exacta en `pyproject.toml` desde el dia 1 y nunca mezclar APIs.
- **Flutter SDK:** Flet descarga y cachea automaticamente la version exacta de Flutter requerida (`python -c "import flet.version; print(flet.version.flutter_version)"`).

### Compilacion por destino
- **Android Play Store (`flet build aab`):**
  - **Java JDK 17** obligatorio (`JAVA_HOME`) + **Android SDK** (`ANDROID_HOME`) + Build-Tools 35+ + **NDK r28+** (necesario para alineacion 16 KB en Android 15+/16).
  - Firma de produccion con upload keystore `.jks` + **Google Play App Signing**. Nunca guardar contrasenas en `pyproject.toml`; usar `FLET_ANDROID_SIGNING_KEY_STORE_PASSWORD` y `FLET_ANDROID_SIGNING_KEY_PASSWORD`.
  - **Dependencias Android:** solo *Pure Python* o paquetes con wheels ARM64 en `pypi.flet.dev`. Prohibido `pip freeze > requirements.txt`; declarar manualmente solo dependencias directas.
- **Escritorio (sin cross-compilation: compilar en cada SO o usar runners nativos de GitHub Actions):**
  - **Windows (`flet build windows`):** Visual Studio 2022+ con workload "Desarrollo para el escritorio con C++" (MSVC + Windows SDK + CMake).
  - **macOS (`flet build macos`):** macOS 12+ + Xcode completo + CocoaPods (Developer ID + notarizacion para distribucion externa).
  - **Linux (`flet build linux`):** `clang cmake ninja-build pkg-config libgtk-3-dev liblzma-dev` (no instalar Flutter por `snap`).
- **Web (`flet build web` vs `flet.fastapi`):**
  - **`flet build web` (Pyodide/WASM estatico):** corre en el navegador, hosting gratuito (Cloudflare Pages/Vercel), cero latencia UI tras cargar, pero carga inicial pesada y solo paquetes compatibles con WASM. Ideal si el cliente es 100% thin client.
  - **`flet.fastapi` (Servidor ASGI + WebSockets):** arranque mas rapido y codigo protegido en servidor, pero consume RAM/WebSockets por usuario activo y requiere servidor permanente.

---

## 2. Arquitectura Obligatoria: Thin Client + Backend API

**Regla de seguridad critica:** en Android (`.aab`) y en Web (Pyodide), el codigo Python empaquetado puede extraerse. Por tanto:
1. **Cero credenciales, cero API keys privadas y cero drivers de BD (`psycopg2`, etc.) dentro del cliente Flet.**
2. **Cliente Flet (`apps/client`):** solo UI, navegacion, estado ligero de sesion y llamadas HTTPS/WebSocket asincronas (`httpx` / `asyncio`).
3. **Backend API (`apps/api`):** FastAPI (REST + WebSockets) + PostgreSQL/PostGIS (o Supabase) + Object Storage (Cloudflare R2 / S3 / Supabase Storage) con **Presigned URLs** para subida de imagenes. Toda logica de precios, permisos, escrow y moderacion vive en el backend.

### Estructura recomendada
```text
proyecto/
├── apps/
│   ├── api/                  # FastAPI + BD + Alembic + Workers
│   └── client/               # App Flet multiplataforma
│       ├── pyproject.toml
│       ├── assets/           # icon.png (1024x1024), splash.png, fonts/
│       └── src/
│           ├── main.py
│           ├── core/         # config, api_client, ws_client, auth_storage, platform_utils
│           ├── state/        # estado en memoria
│           ├── views/        # vistas de pantalla
│           └── components/   # widgets reutilizables y shell responsive
└── packages/
    └── shared_schemas/       # DTOs pure-python compartidos (opcional)
```

### Secciones clave de `pyproject.toml`
- `[project]`: dependencias directas limpias (`flet`, `httpx`, `flet-geolocator`, `flet-permission-handler`, `flet-secure-storage`).
- `[tool.flet]`: `org`, `product`, `company`, `build_number`, `icon`.
- `[tool.flet.android]`: `min_sdk_version = 23`, `target_sdk_version = 36`, `adaptive_icon_background`, `split_per_abi = false` (para `.aab`).
- `[tool.flet.android.permission]`: declarar SOLO permisos estrictamente usados (`INTERNET`, `CAMERA`, `ACCESS_COARSE_LOCATION` / `ACCESS_FINE_LOCATION`, `POST_NOTIFICATIONS`). Nunca incluir `READ_MEDIA_IMAGES` ni `ACCESS_BACKGROUND_LOCATION`.

---

## 3. Manejo de Diferencias entre Web, Escritorio y Android

- **Deteccion:** encapsular `page.web` y `page.platform` (`ANDROID`, `IOS`, `WINDOWS`, `MACOS`, `LINUX`) en `core/platform_utils.py`.
- **Layout responsive:** usar `ft.ResponsiveRow` (12 columnas: `xs` <576px 2 cols, `md` >=768px 3 cols, `lg` >=992px 4 cols, max-width 1280px). En movil mostrar `page.navigation_bar` inferior; en escritorio/web ancho cambiar a `NavigationRail` o `AppBar`.
- **Almacenamiento de tokens JWT:** usar **`flet-secure-storage`** (Android Keystore, Windows Credential Manager, macOS Keychain, WebCrypto/IndexedDB). Evitar guardar tokens de refresco en texto plano en `client_storage` / `shared_preferences`. En `flet.fastapi`, preferir cookies `HttpOnly; Secure; SameSite=Lax`.
- **`FilePicker` (trampa Web vs Nativo):**
  - En Escritorio y Android devuelve `file.path` legible desde Python.
  - En Web **no existe `file.path`** y `pick_files()` debe dispararse de forma sincrona en el gesto `on_click`. Usar una abstraccion `upload_image(file)` que en Web use `file_picker.upload(...)` hacia el backend/Presigned URL y en nativo envie los bytes.

---

## 4. Soluciones a Limitaciones Reales en Produccion

1. **Subida y compresion de fotos:** evitar `Pillow` en cliente Android/WASM. Subir directo via Presigned URL y comprimir a WebP + generar thumbnails en el backend (o Cloudflare Images / Supabase Image Transformations).
2. **Geolocalizacion:** usar `flet-geolocator` + `flet-permission-handler` en Android/Web HTTPS, pero ofrecer **siempre selector manual de codigo postal/ciudad** como fallback para Escritorio o permisos denegados.
3. **Chat en tiempo real:** cliente WebSocket `async` con reconexion exponencial (`backoff`) y resincronizacion por `last_message_id` al volver de segundo plano (`page.on_app_lifecycle_state_change`). Nunca bloquear el hilo principal (critico en Flet 1.0).
4. **Notificaciones Push Android (FCM):** `flet-android-notifications` solo cubre locales. Para **push reales con la app cerrada**, crear una pequena **extension Flet en Dart** que envuelva `firebase_messaging` para registrar el FCM token en el backend y abrir la ruta del chat al pulsar la notificacion.
5. **SEO en Web publica (marketplaces/landing):** Flet Web pinta en `<canvas>` (CanvasKit) sin DOM semantico, por lo que Google no indexa bien fichas ni categorias. Solucion estandar: **arquitectura hibrida** con web publica SSR ligera (Astro o Next.js) para landing y fichas indexables en `tudominio.com` + app Flet en `app.tudominio.com` y Play Store.

---

## 5. Definicion de Hecho (Build Multiplataforma)
- Cliente Flet sin secretos ni drivers de BD en el bundle.
- `pyproject.toml` con dependencias minimas directas y permisos Android auditados.
- Probado en modo release en cada destino objetivo (`flet build web`, `flet build windows`, `flet build aab` verificado con `adb logcat` y alineacion 16 KB).
