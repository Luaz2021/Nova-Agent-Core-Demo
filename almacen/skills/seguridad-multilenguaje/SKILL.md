---
name: seguridad-multilenguaje
description: "Pruebas de seguridad para cualquier lenguaje o software propio del usuario/Nova: Node/TypeScript, Electron, Tauri, Expo/React Native, Python y Flet de escritorio (PyInstaller), Go, Rust, Java/Kotlin, .NET/C#, Android y PHP. Detecta el stack, pasa reglas propias, semgrep, secretos (gitleaks) y auditoria de dependencias (osv-scanner, npm audit, govulncheck, cargo audit, dotnet, pip-audit), dice que herramientas faltan y como instalarlas, y monta el kit de un proyecto real (reglas, semgrep, lab Docker aislado). Usar al revisar o entregar cualquier proyecto que no sea solo web Python/Laravel (package.json, go.mod, Cargo.toml, pom.xml, build.gradle, *.csproj, AndroidManifest.xml, app.json de Expo, tauri.conf.json, Flet)."
---

# Seguridad multilenguaje (19/12/2026)

Herramientas en `antigravity/herramientas/seguridad/multilenguaje/`.
Laravel/PHP tiene su kit propio (skill `laravel-php`, `revisor_construccion.py`); esto lo complementa.
**Antes de desplegar o probar contra un servicio real** (Render, Supabase, Vercel, AWS, VPS...): skill `proveedores-cloud`
(`almacen/skills/proveedores-cloud/SKILL.md`). Un proveedor que no esté en esa guía no se toca.

## 1. Revisar un proyecto (siempre antes de entregar)

```
python antigravity/herramientas/seguridad/multilenguaje/orquestador_seguridad.py <carpeta>
```

- Opciones: `--json`, `--informe ruta.md`, `--sin-externas` (solo reglas propias, rapido y sin red),
  `--solo-stack node,go`.
- Salida con el mismo formato que el revisor de construccion: `Revision de ...: BLOQUEA n | AVISA n | NOTA n`,
  lineas `[BLOQUEA]`/`[AVISA]`, `Stack:`, `Herramientas:`, `Faltan:`, `Informe:` y `Resultado:`.
- Codigos: **0** sin bloqueos · **1** hay BLOQUEA (NO entregar) · **2** carpeta inexistente · **3** alguna
  herramienta dio ERROR (p. ej. sin red): **no es limpio**, repetir con red o decirlo al usuario.
- Informe: `<proyecto>/2_versiones/pruebas/` si existe; si no, `nova_multilenguaje/` en la carpeta temporal del sistema.
- `semgrep = PARCIAL` significa que solo corrieron las reglas locales (sin registro). Decirlo en la entrega.
- Nunca se muestran valores de secretos. Si sale `SECRETO_EN_CODIGO`, la clave se da por quemada: rotarla
  (lo hace el usuario) y sacarla del codigo y del historial git.

- **Permisos por ruta** (Flask, FastAPI, aiohttp, Express, Next, Laravel): `python antigravity/herramientas/seguridad/permisos_rutas.py
  <carpeta>`. Go, Rust, Java/Kotlin, .NET, Django, NestJS... salen como **NO PROBADO**: mirarlos a mano, no darlos por buenos.
- **Desde fuera, con la app propia arrancada en este equipo** (vale para cualquier lenguaje): `python
  antigravity/herramientas/seguridad/mirar_fuera.py http://127.0.0.1:PUERTO --proyecto <carpeta>`. Solo admite este equipo.
- **Permisos entre dos usuarios** (cualquier lenguaje, app con login): `python antigravity/herramientas/seguridad/permisos_dos_usuarios.py
  receta.json`; el formato de la receta esta en su cabecera. Lo NO CONCLUYENTE no cuenta como limpio.
- **`SIN REVISAR` = la herramienta termino sin mirar nada.** No es limpio: averiguar por que o decirlo en la entrega.

## 2. Que hacer con cada grado

- **BLOQUEA**: arreglar antes de entregar. Si de verdad no aplica, excepcion en `<carpeta>/.revisor_excepciones`:
  `<ID_REGLA> <ruta_glob> # motivo de al menos 5 letras` (sin motivo se ignora y sale AVISA). Las excepciones
  se ven en el informe: revisalas con el usuario antes de entregar.
- **AVISA**: arreglar si es razonable; si no, explicarlo en la entrega.
- **NOTA**: informativo (p. ej. falta lockfile en Go/Rust, bloques `unsafe` en Rust).

## 3. Herramientas que faltan

El orquestador lista `Faltan: <herramienta> (instalar con: ...)`. **No instales nada global sin OK del usuario**:
pasale la lista. Una herramienta que falta sale como no ejecutada, nunca como limpia.

## 4. Reglas propias (resumen)

- **Node/TS**: eval dinamico, exec con plantilla, SQL concatenado, TLS desactivado, ruta de archivo con req.*,
  redireccion abierta, CORS abierto con credenciales, JWT sin algorithms, XSS (innerHTML,
  dangerouslySetInnerHTML), contaminacion de prototipo, secretos en codigo, sin helmet, login sin rate limit,
  sin lockfile.
- **Electron**: nodeIntegration, contextIsolation, sandbox, webSecurity, shell.openExternal con variable.
  **Tauri**: CSP nula. **Expo**: `EXPO_PUBLIC_*` o `app.json extra` con secretos (todo eso va al movil del cliente).
- **Python/Flet/PyInstaller**: shell=True/os.system con variable, eval/exec, pickle/yaml.load, SQL con f-string,
  verify=False, secretos, mktemp, md5/sha1 para contrasenas, requests sin timeout, `page.launch_url` con variable,
  Flet web sin autenticacion, `.spec` que empaqueta `.env`/claves.
- **Go/Rust/Java/Kotlin/C#**: SQL concatenado, TLS inseguro, exec por shell, deserializacion (ObjectInputStream,
  BinaryFormatter), `unsafe` (NOTA). **Android**: debuggable, allowBackup, cleartext, exported sin permiso,
  addJavascriptInterface.
- Semgrep local: `semgrep/multilenguaje.yml` (offline) + `construccion/semgrep/endurecimiento.yml`.

## 5. Kit para un proyecto real (receta)

Cuando entra un proyecto real de un lenguaje concreto (como se hizo con Laravel):

1. **Detectar** el stack: `python detector_stack.py <carpeta>`.
2. **Generar el kit** (no arranca nada):
   `python kit_proyecto.py <carpeta> --nombre <x>` (la carpeta del lab por defecto sale en `--help`; `--salida` para dejar
   el KIT en otra carpeta; `--forzar` para sobrescribir). Crea `KIT_<x>.md` (stack, herramientas
   instaladas/que faltan, checklist), `.revisor_excepciones.plantilla`, `semgrep_proyecto.yml` (reglas locales del
   stack para afinar) y en el lab `docker-compose.yml` (red `internal: true`, codigo montado `:ro`, MobSF en
   perfil `movil` solo en 127.0.0.1), `LEEME.md`, `ALCANCE.md` y `.gitignore`.
3. **Afinar las reglas** al proyecto: anadir a `semgrep_proyecto.yml` los patrones propios (su ORM, su
   framework) y probarlas con `semgrep --test` sobre un archivo anotado (`ruleid:` / `ok:`).
4. **Primera pasada** con el orquestador y `--informe` en `2_versiones/pruebas/`.
5. **Lab dinamico**: El usuario rellena `ALCANCE.md`. **Antes de `docker compose up` avisar al usuario** (con 16 GB de RAM o menos,
   cerrar Antigravity, Brave, emulador...). Nunca apuntar a produccion ni a servidores de clientes.
6. Si el lenguaje se va a repetir, convertir lo aprendido en reglas propias (`reglas_*.py` + trampa mala/limpia
   en `trampas/generar_trampas.py` + tests) y pedir que lo revise otra persona o una conversacion nueva.

## 6. Tests

`python antigravity/herramientas/seguridad/multilenguaje/test_multilenguaje.py` (unittest, ~3 min por semgrep).
Trampas con fallos sembrados por lenguaje (node, electron, expo, flet, go, rust, java, dotnet, android), generadas
en temporal; las versiones limpias no deben dar BLOQUEA ni AVISA.
