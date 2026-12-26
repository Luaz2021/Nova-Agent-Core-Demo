# CARRIL REDACCIÓN (puntero corto)

Todo documento (actividad, informe, presupuesto, trabajo de clase) va por `redactar.py`. No escribas un documento a mano.
1. Tipo: `<PYTHON> <NOVA_HOME>/nova_core/redactar.py tipos` (con enunciado: `redactar.py enunciado --archivo <e> --carpeta X`).
2. Guion en scratch -> `redactar.py nuevo --guion <guion.json> --carpeta <proyecto>` -> `revisar` -> `rehacer` / `bloquear` -> `exportar` solo cuando el usuario lo diga.
3. **Texto humano**: frases cortas (< 45 palabras), sin muletillas de IA ("en el panorama actual", "cabe destacar", "en conclusión"), español con tildes y eñes, sin jerga.
4. Toda cifra en `"datos"` con su `"fuente"`; sin datos inventados.
   **`"dado"` es obligatorio** (o `--dado`) en presupuesto, factura, contrato, legales, proyecto, informe y técnicos: copia TAL CUAL lo que ha escrito el usuario y/o las rutas de SUS archivos. Lo que escribas tú (contexto, puntos, literal) no cuenta. Todo importe, fecha, %, NIF, nombre, correo o teléfono que no esté ahí sale `[PENDIENTE]`: pregúntaselo, no lo rellenes ni lo metas tú en `dado`.
   Texto de una sección: clave `literal` (`contenido` también vale). Sección sin texto ni puntos = `[PENDIENTE]`.
5. Antes de entregar CUALQUIER documento (también Gamma): `redactar.py comprobar --archivo X [--enunciado E]`.
- Tipos profesionales, sin IA (22/12): factura, contrato, aviso_legal, encargo_tratamiento, nda, sla, sow, orden_cambio, acta_aceptacion, requisitos, plan_pruebas, informe_pentest, runbook, changelog, api, adr. Ejemplo: `redactar.py tipos <tipo>`. Los legales y la factura los revisa un profesional antes de usarlos: díselo.
- Autorización de pentest/testing (permiso y reglas de enfrentamiento): SIEMPRE `redactar.py tipos autorizacion` -> guion de datos -> `nuevo`. Sin IA: lo que no está en el guion sale entre corchetes. Nunca con el tipo `proyecto` (15/12 inventó hechos). Sin nombres de personas del equipo.
- Definición de hecho: `comprobar` sin bloqueos y `revision.md` revisado.

<!-- ERRORES_YA_COMETIDOS:INICIO -->
## Errores que ya cometiste (no los repitas)
_Lo genera `nova_aprendido.py kits` desde `memory/aprendido.jsonl` (tus propios errores): no lo edites a mano. Aun no hay ninguno._
<!-- ERRORES_YA_COMETIDOS:FIN -->
