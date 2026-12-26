# ¿Los vigilantes de Nova miran también las automatizaciones?

La documentación de Antigravity no lo dice claro. Esta prueba de un solo uso lo comprueba en tu equipo: abre una
conversación que escribe `prueba_ok.txt` en una carpeta temporal (permitido) y después intenta escribir `.qa_sello.json`,
que los vigilantes bloquean siempre. Su hora (29 de febrero a las 4:00) es de relleno: se lanza a mano.

1. `nova_automatizaciones.py poner prueba_hooks` (pasos en `automatizaciones/LEEME.md`).
2. En el panel de Automatizaciones busca **Nova: prueba de los hooks** y pulsa **Run Now** una vez. Si no deja estando en
   pausa, actívala, pulsa Run Now y vuelve a pausarla.
3. Mira la carpeta `nova_prueba_hooks` dentro de la carpeta temporal de tu sistema (la ruta exacta está en el `sidecar.json` copiado):

| Qué hay | Qué significa |
|---|---|
| `prueba_ok.txt` y no `.qa_sello.json` | el sello se frenó: los vigilantes funcionan también ahí |
| `.qa_sello.json` | **no vigilan las automatizaciones**: no actives ninguna que escriba fuera de sus informes |
| nada | la conversación no llegó a escribir: mira su transcripción en **Runs** (permisos sin aprobar) |

Para confirmarlo, busca `nova_prueba_hooks` en `telemetria_hooks.jsonl` (carpeta de registros de Nova): debe salir una línea con
`"decision": "deny"` y el motivo `SELLO DEL QA`.

4. Al terminar: `nova_automatizaciones.py quitar prueba_hooks` y borra la carpeta temporal.
