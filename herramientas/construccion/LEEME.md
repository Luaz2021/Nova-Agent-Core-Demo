# Cadena de construccion segura (0 tokens)

Criterio: `ESTANDAR_CONSTRUCCION.md`. Solo libreria estandar.
Lanzar con `<PYTHON> "<ruta>/script.py" ...` en Windows, macOS y Linux.

| Script | Que hace | Cuando |
|---|---|---|
| `arquitectura.py <carpeta> [--respuestas r.json] [--nombre X] [--lenguaje python\|js\|ts] [--forzar]` | Proyecto NUEVO. Elige simple por capas / monolito modular (por defecto) / servicios (solo con equipos separados Y escalado muy distinto, justificado). Escribe `ARQUITECTURA.md` (ADR) y `.importlinter` (o `.dependency-cruiser.cjs`). | Al empezar un proyecto, antes de escribir codigo. |
| `arquitectura.py --existente <carpeta>` | Proyecto YA EMPEZADO (diagnostico). Describe el estado actual, quien importa a quien, donde estan credenciales y SQL, recomendaciones por prioridad, sin obligar a reorganizar. El contrato de capas sale de las carpetas reales; lo que ya incumple va en `ignore_imports` (deuda conocida). | Al entrar en un proyecto que ya existe (p. ej. antes de anadir el panel admin). |
| `revisor_construccion.py <carpeta> [--informe r.md] [--json] [--quien nova\|claude] [--sin-externas]` | Revisor [A] de la checklist: secretos (escaner + gitleaks), `.env` sin ignorar, prefijos publicos, reglas Firebase, `service_role` en cliente, RLS, capas, dependencias, logs, debug, SRI, SQL armado con texto, rate limit, cabeceras, tests de permisos, backups, GitHub Actions, Docker. Informe con la parte [M] y la tabla de cobertura por nivel. Sale con 1 si hay BLOQUEA. | **Al hacer commit o al entregar. No en cada escritura.** |
| `revisor_construccion.py --matriz` | Imprime la matriz de los niveles 0-10 del pentest (CUBIERTO / REVISION / SOLO_ATACANDO) en Markdown. | Para pegarla en el estandar. |
| `matriz_niveles.py` | Datos de la matriz (se puede editar). | - |
| `_grafo.py` | Grafo de imports con `ast` (lo comparten los dos scripts). | - |
| `ejemplos/generar_ejemplos.py` | Genera `flet_malo`, `flet_limpio` y `flet_empezado` (los tests los crean en una carpeta temporal; no hay secretos falsos en disco). | Solo para pruebas. |
| `test_construccion.py` | Tests `unittest`, sin red y sin depender de gitleaks / osv-scanner. | `<PYTHON> ".../test_construccion.py"` |

## Grados y excepciones

- BLOQUEA (solo lo seguro) / AVISA (dudoso, no para) / NOTA. Lo que no se pudo comprobar nunca sale como OK.
- Excepciones: `<proyecto>/.revisor_excepciones`, una por linea: `ID_REGLA ruta_glob # motivo` (motivo de 5+ letras; sin motivo se ignora y avisa).
- `--sin-externas` no lanza gitleaks, osv-scanner, pip-audit, npm audit ni lint-imports. Sin `lint-imports` se usa un comprobador de capas propio y aproximado (AVISA, nunca BLOQUEA).
- Proyecto empezado: las dependencias que ya incumplian salen como una sola AVISA "deuda conocida"; una violacion posterior sale como "violacion NUEVA" (tambien AVISA).
- Informe por defecto en `<proyecto>/REVISION_CONSTRUCCION.md` (o `2_versiones/pruebas/` si existe). Cuatro ojos: si programo Nova revisa Claude y viceversa; el usuario da el OK.
