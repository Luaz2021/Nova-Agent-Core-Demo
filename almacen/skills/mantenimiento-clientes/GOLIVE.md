# Go-live: checklist de salida por perfil

`NC golive --perfil <perfil> [--url URL] [--paquete ZIP] [--php 8.3]`. Comprueba archivos del proyecto (sin red salvo `--url`).
Cada comprobación sale como `G-...` con estado (`OK`, `FALLA`, `NO PROBADO: motivo`, `NO APLICA: motivo`) y los IDs
C* que respalda. Línea final: `GO-LIVE <perfil>: OK|FALLA|INCOMPLETO (n/m)`.
La herramienta sugiere `NP checklist --marcar "C4=OK" ...` solo con los C* cuyos G-* estén todos en OK. No escribe el sello.
Guía y puerta: `antigravity/herramientas/produccion/PRODUCCION.md`. Aquí solo lo propio del cliente.

## El go-live cuenta en la puerta (proyectos reales M/L)

`golive` guarda su resultado (`.golive_sello.json`). Si el proyecto es real y su `qa.json` dice `tamano` M o L, la puerta de
producción exige, además del checklist, ese go-live en `OK`, de menos de 24 h y sin commits posteriores. `INCOMPLETO`
(algún `NO PROBADO`) no pasa. El perfil se deduce del proyecto; móvil nativo y escritorio no tienen perfil y no lo exigen.
Tamaño S, sin decidir, proyecto no real, o si el usuario ha dicho que ya está en marcha, es repo compartido, ticket o arreglo urgente: solo el checklist, como siempre. Publicar igualmente: lo aprueba el usuario.

## Común a todos los perfiles

| G-* | Qué comprueba | Respalda |
|---|---|---|
| G-SECRETOS | Sin `.env`, `*.pem`, `*.key`, `id_rsa`, `*.sqlite` con datos en git (o en el árbol, sin `.venv`/`node_modules`/`vendor`) | C4 |
| G-CLAVES | Ninguna clave escrita dentro de los archivos (mismo escáner que el commit; respeta `.guardianignore`) | C4 |
| G-GITIGNORE | `.env` en `.gitignore` | C4 |
| G-VUELTA | Existe `05-vuelta-atras.md` rellenado (ni vacío ni con `RELLENAR`/`<donde>`) o sección "vuelta atrás"/"rollback" en `DESPLIEGUE.md` | (ninguno: C2 exige ensayarla) |
| G-BACKUPS | `06-backups.md` sin `RELLENAR` | C1 |
| G-RESTAURACION | Restauración de prueba en OK hace 7 días o menos (`restauraciones.jsonl` de `NC restaurar-prueba`) | C1 (junto con G-BACKUPS) |
| G-VIGILANCIA | `vigilancia.json` válido con al menos una URL | C6 |
| G-MANT | `mantenimiento.json` con nivel de SLA | (ninguno) |
| G-CABECERAS | Con `--url`: HSTS, X-Content-Type-Options y CSP (o frame-ancestors) | C4 |
| G-HTTPS | Con `--url`: http redirige a https; TLS con días suficientes | C4 |

## Manual en todos los perfiles (la herramienta no lo mira)
- **C1** la herramienta solo lo sugiere si G-BACKUPS y G-RESTAURACION están en OK; una prueba con `NP backup-verificar` (Docker) no queda en `restauraciones.jsonl`: márcala a mano. Ver `COPIAS_PROBADAS.md`.
- La herramienta nunca sugiere C2, C3, C7, C8 ni C9: no se deducen de los archivos.
- **C2** vuelta atrás ensayada de verdad, no solo escrita.
- **C3** QA sobre el commit que se publica.
- **C5** configuración de producción revisada (DEBUG apagado, variables puestas).
- **C7** ventana tranquila, el usuario avisado, alguien disponible 1 h después.
- **C8** humo y logs 15 min DESPUÉS de publicar (antes: `C8=NO PROBADO: se comprueba tras publicar`).
- **C9** dependencias sin CVE y stack parcheado (ver `ACTUALIZACIONES.md`).
- **C10** MFA en panel de hosting, registrador, GitHub y correo.
- **C11** solo si hay LLM dentro.
- Telegram probado (`TELEGRAM.md`) para C6.
- OK explícito del usuario.

## Perfil `estatica`
- G-ESTATICA: `index.html`, `404.html`, `robots.txt`, `sitemap.xml`.
- Meta viewport en `index.html`.
- Sin recursos `http://` (contenido mixto) en los html.
- G-PUBLICADO: la carpeta que se sube se mira entera, también lo que git ignora (un `.env` en `dist/`, claves en el js compilado).
- Sin `*.map` en la carpeta publicada (`dist/`, `build/`, `public/` o raíz).
- Manual: formularios con anti-spam y textos legales (W5), caché/CDN purgada (W4), probar en móvil y escritorio.

## Perfil `backend`
- Ruta `/health` en el código.
- Dependencias fijadas (`==` en requirements, o `poetry.lock`, `uv.lock`, `package-lock.json`).
- Ningún `DEBUG=True` / `APP_DEBUG=true` en archivos de producción (`*.production*`, `*.prod*`).
- `.env.example` sin valores con pinta de secreto (20 o más caracteres alfanuméricos en claves `*KEY*`, `*SECRET*`, `*TOKEN*`, `*PASSWORD*`).
- Manual: `/health` que mira BD y dependencias (A1), migraciones con backup previo (A2), límites y CORS (A3), logs sin datos personales (A4).

## Perfil `laravel_compartido` (Plesk sin SSH)
- `composer.json` y `composer.lock`.
- Restricción `php` compatible con el hosting (`--php 8.3` por defecto): `^8.2` vale, `^8.4` FALLA, `>=8.1` vale.
- `public/index.php` y `public/.htaccess`.
- Migraciones con `down()`; las que no lo tienen se listan y FALLAN en C2.
- Ningún `APP_DEBUG=true` en `.env.production*`.
- `php -l` de `app/`, `routes/`, `config/`, `database/` (sin `php` en PATH: NO PROBADO).
- Con `--paquete`: el zip lleva `vendor/autoload.php` y NO lleva `.env` (a ningún nivel), claves, `.git/`, `storage/logs/*.log`, `node_modules/`, `tests/`.
- Manual: volcado de la BD antes de migrar, modo mantenimiento, humo en el hosting real. Receta: `RECETA_PLESK_SIN_SSH.md`.

## Perfil `flet`
- `pyproject.toml` o requirements con `flet` fijado (versión exacta).
- `main.py` (o el indicado en `[tool.flet]`) con `ft.app(` o `ft.run(`.
- Versión del proyecto declarada.
- Carpeta `assets/` con icono.
- Manual: prueba en equipo limpio (E1), firma (E2), actualización (E3).

## Orden recomendado
1. `NC golive --perfil ...` y arreglar las FALLA.
2. `NP checklist --marcar ...` con lo sugerido y lo manual.
3. OK del usuario -> publicar -> C8 -> `NP checklist --renovar` si hubo commits nuevos.
