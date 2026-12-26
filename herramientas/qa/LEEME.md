# qa_cliente.py - probador QA "como cliente"

Playwright (Python síncrono, Chromium). Recorre una web como una persona y saca un informe con
**fallos funcionales** (bloquean el "hecho") y **avisos** (diseño, accesibilidad, velocidad).

## Uso

```
set PYTHONIOENCODING=utf-8
python qa_cliente.py --url http://localhost:8000 --salida salidas/mi_web
python qa_cliente.py --url https://staging.ejemplo.com --rutas /,/tienda --rutas-privadas /cuenta,/publicar ^
       --estado sesion.json --rol registrado --anchos 390,1440 --max-acciones 300
```

| Opción | Qué hace |
|---|---|
| `--url` | Base de la web (obligatoria). Para webs estáticas: `python -m http.server 8000 --directory <carpeta>` |
| `--rutas` | Rutas de inicio, separadas por comas (def. `/`). El resto se descubre siguiendo enlaces |
| `--rutas-privadas` | Rutas que NO deben verse sin sesión (se abren siempre en un contexto limpio) |
| `--estado` / `--rol` | `storage_state` de Playwright para explorar con sesión / etiqueta del rol (solo informativa) |
| `--salida` | Carpeta de salida (`informe_qa_cliente.md`, `informe.json`, `capturas/`) |
| `--max-acciones` | Tope de acciones (enlaces + clics + envíos de formulario + rutas privadas). Def. 300 |
| `--max-paginas`, `--max-enlaces` | Topes de rastreo (25 páginas, 150 enlaces) |
| `--anchos` | Anchos para el diseño medible (def. `390,1440`; la exploración funcional usa el mayor) |
| `--peligrosos` | Pulsa también botones destructivos/pago (borrar, pagar, cerrar sesión...). Por defecto solo aviso |
| `--sin-formularios` | No envía formularios |

Código de salida: **1** si hay fallos funcionales, **0** si no, **2** si el probador se rompió sin fallos.

## Enganches de la fase F2 (15/12)
- **Puerta de nivel 2 por tamano:** `git push` a rama compartida / `gh pr create` en un proyecto real exige sello n2 solo si el `qa.json` dice `"tamano": "M"` o `"L"` (`nova_core/nova_tamano.py`). S o sin decidir: libre. `qa_puerta_n2` en `nova_hooks_config.json`: `false` = apagada (emergencia), `true` = en todo proyecto real, ausente o `"tamano"` = por tamano.
- **Seguridad automatica:** `seguridad_auto.py` (semgrep, gitleaks, osv-scanner) dentro de `nivel3.py --auto`. Falta una herramienta -> NO EJECUTADA (nunca OK).
- **Nivel 3 al cerrar en M/L:** el hook de Stop recuerda UNA vez por mensaje del usuario `nivel3.py --proyecto <ruta>` y `--auto` si Nova dice hecho/listo sin QA nivel 3 de hoy (`qa_n3_cierre: false` lo apaga).
- **Paso `jdbc` del nivel 1 (15/12):** en los `.java` tocados, BLOQUEA (error) si hay `Connection`/`Statement`/`PreparedStatement`/`ResultSet` locales sin try-with-resources ni `close()` en `finally`, o `setAutoCommit(false)` sin `setAutoCommit(true)` en `finally` (leccion backend-002). Python puro, sin semgrep. Test: `test_qa_jdbc.py`.
- **Skills:** `gemini-playwright-tester` (flujos E2E web del nivel 2) y `dependency-time-traveler` (dependencias): ver `listas/LEEME.md`.

## Qué comprueba
Enlaces (HEAD/GET) · botones muertos · formularios (vacío, válido, inválidos, 5000 caracteres, XSS, doble clic) ·
rutas privadas sin sesión · errores de consola/JS/red (5xx, 4xx propios) e imágenes rotas · accesibilidad básica
(axe-core solo si hay copia local: `QA_AXE_PATH` o `qa/axe.min.js`; si no, comprobaciones propias) ·
velocidad (aviso > 3 s) · scroll horizontal y elementos cortados · Flet (intenta activar la semántica).

## Ojo
- **Envía formularios de verdad** con datos de prueba (`qa.test@example.com`...). Úsalo contra desarrollo/staging.
- No descarga nada (ni axe). No guarda tokens/claves en el informe (se filtran) ni el `--estado`.
- Flet/Flutter: sin capa de semántica el informe lo dice ("Flet sin semántica: no se pueden explorar botones").

## Test
`python test_qa_trampa.py` levanta `trampa/servidor.py` (9 fallos plantados + elementos buenos) y exige 9/9 detectados
y 0 falsos positivos funcionales. Salida en `salidas/trampa/`.
