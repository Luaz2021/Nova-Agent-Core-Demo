# Monitorización barata para un estudio pequeño

> **Condiciones a 12/2026: comprobar antes de contratar.** Los planes gratuitos cambian límites y condiciones.
> Aquí no hay precios ni cifras de límites: miradlos en la web de cada servicio. Lo no verificado va "(comprobar)".

## Qué vigilar
- **Disponibilidad (uptime):** la URL responde 200 y contiene un texto esperado.
- **Errores:** picos de 5xx y excepciones de la app.
- **Certificado TLS:** días que quedan y renovación automática.
- **Dominio:** fecha de caducidad (RDAP) y renovación en el registrador.
- **Espacio en disco:** aviso al 80 %.
- **Copias:** existe una reciente, no vacía, y se prueba cada mes.
- **Latido de cron:** la tarea programada avisa al acabar; si no llega el latido, alerta.

## Regla de oro
- Un monitor dentro de tu propia red no ve las caídas de internet. Al menos una comprobación va desde fuera.
- Los avisos van a un canal que funcione con la web caída: Telegram (`antigravity/herramientas/produccion/TELEGRAM.md`).
- Dos fuentes mejor que una: monitor externo + `NC vigilar` propio.

## Opciones (todas "comprobar plan gratuito y límites")

| Necesidad | Opción | Notas |
|---|---|---|
| Uptime externo | UptimeRobot | Plan gratuito (comprobar límites de monitores e intervalo). |
| Uptime externo | Better Stack | Plan gratuito (comprobar). Útil también para página de estado. |
| Latidos de cron y copias | Healthchecks.io | Plan gratuito (comprobar). El cron hace un ping al acabar; sin ping, alerta. |
| Segunda opinión | Uptime Kuma autoalojado | Gratis, en el NAS (Docker). No detecta caídas de tu propia red: por eso es segunda opinión. |
| Errores de la app | Sentry | Plan gratuito para desarrolladores (comprobar límites de eventos). |
| Caducidad de dominio | Avisos del registrador | Activar aviso por correo a 2 direcciones. Comprobar que el correo del titular funciona. |
| Certificado | Let's Encrypt en Plesk | Renovación automática (extensión de Let's Encrypt de Plesk); comprobar que la renovación está activa. |

## Lo que cubre `NC vigilar`
Configuración en `vigilancia.json` (plantilla: `plantillas/vigilancia.json`).
- `urls`: código esperado, tiempo máximo y texto que debe contener.
- `tls_dias`: días mínimos de certificado.
- `dominios`: caducidad por RDAP (sin red o sin dato: NO PROBADO).
- `disco`: espacio libre en rutas locales.
- `estado_url`: JSON público `{"disco_libre_pct": n, "ultima_copia": iso}` que publica el propio servidor (hosting sin acceso a disco).
- `copias`: archivo más reciente del patrón: edad y tamaño.
- `logs`: reutiliza `analizar_logs` (picos de 5xx, escaneos).
- `latido`: archivo `ultimo_ok.txt` con edad máxima.
- Cada ejecución añade una línea a `vigilancia_historial.jsonl`; de ahí sale la disponibilidad del informe mensual.
- Línea final: `VIGILANCIA: OK|FALLA|NO PROBADO`. `--alertar` avisa por Telegram solo si hay FALLA.

## Programarlo

### Windows (Programador de tareas), en un equipo que esté siempre encendido (un PC o un servidor)
- Acción: `<PYTHON> <NOVA_HOME>/nova_core/nova_ciclo_prod.py vigilar --proyecto RUTA --alertar`
- Desencadenador: cada 15-30 min (comprobar que el equipo no se suspende).
- Opciones: "ejecutar tanto si el usuario inició sesión como si no" (comprobar permisos para leer el proyecto).

### macOS y Linux
- El mismo comando, cada 15-30 min, con `cron` (`crontab -e`), un temporizador de systemd de usuario en Linux o un agente de
  launchd en macOS. Sin probar por Nova en estos dos sistemas: comprobar que se ejecuta de verdad con el primer registro.
  `*/15 * * * * <PYTHON> <NOVA_HOME>/nova_core/nova_ciclo_prod.py vigilar --proyecto RUTA --alertar`

### Plesk (tarea programada)
- Plesk no tiene procesos permanentes ni Docker: no es sitio para el vigilante completo.
- Sí sirve para el **latido**: una tarea que haga ping a Healthchecks.io al acabar la copia o el cron.
- Y para publicar `estado.json` (disco libre y última copia) que `NC vigilar` lee desde fuera con `estado_url`.

## Mínimo recomendable por cliente
1. Monitor externo con aviso al móvil.
2. `NC vigilar` programado fuera del hosting.
3. Latido de la copia (Healthchecks.io o archivo `ultimo_ok.txt`).
4. Aviso de caducidad del dominio en el registrador.
5. Prueba mensual de restauración (`COPIAS_PROBADAS.md`).
