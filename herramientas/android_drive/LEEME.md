# Android en Google Drive

Solo si guardas tus proyectos de Android Studio en Google Drive. Drive mete archivos `desktop.ini` y bloquea las carpetas `build/`, y la
compilación falla. Esta herramienta borra esos archivos, saca `build/` al disco de tu equipo (`~/.android-builds`) y avisa si el SDK de
`local.properties` no existe aquí.

```
<PYTHON> "<NOVA_HOME>/antigravity/herramientas/android_drive/arreglar_proyecto.py" "<proyecto>"            solo mira
<PYTHON> "<NOVA_HOME>/antigravity/herramientas/android_drive/arreglar_proyecto.py" "<proyecto>" --aplicar
```

- Si el proyecto no está en Drive, lo dice y termina sin tocar nada.
- Si tu carpeta de Drive tiene otro nombre: `--es-drive`. Solo los `desktop.ini`: `--solo-ini`.
- Borra `build/` (Android Studio la vuelve a crear) y añade un bloque a `build.gradle`: con el usuario delante y tras enseñarle la simulación.

Probado en Windows con carpetas de prueba. macOS y Linux: sin probar.
