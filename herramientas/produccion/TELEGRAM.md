# Telegram para las alertas de producción (pasos para el usuario)

Sirve para que Nova te avise al móvil (caída, certificado, reloj de 72 h del RGPD...) aunque la web esté caída.
Regla: el token y el chat_id NUNCA van en un chat, en un archivo de un proyecto ni en git. Solo en tu archivo de claves (`~/.gemini/config/secrets.env`), que Nova no lee.

## Pasos

1. En Telegram, abre una conversación con **@BotFather** (comprueba que es la cuenta oficial con el tic azul).
2. Escribe `/newbot`. Te pide un nombre (el que quieras, p. ej. "Nova Alertas") y un usuario que **acabe en `bot`**
   (p. ej. `mis_alertas_nova_bot`).
3. BotFather te da un **token**. Cópialo SIN pegarlo en ningún chat ni archivo (ni en este con Claude ni con Nova).
4. Busca tu bot por su usuario y **escríbele un mensaje** (cualquier cosa, p. ej. "hola"). Sin este paso no hay chat_id.
5. Saca tu `chat_id`: abre en el navegador `https://api.telegram.org/bot<TOKEN>/getUpdates` (sustituye `<TOKEN>`
   por el token) y busca `"chat":{"id":...}`. El número que sigue a `"id":` es tu chat_id.
   - Aviso: esa URL **contiene el token**. No la compartas, no la guardes en favoritos y cierra la pestaña después.
6. Guarda las dos, `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID`. En una terminal:
   - `<PYTHON> "<NOVA_HOME>/antigravity/scripts/nova_claves.py" --servicio telegram`
   - Si la ventana todavía no trae Telegram, abre tú `~/.gemini/config/secrets.env` con un editor de texto y añade una
     línea por cada una (`TELEGRAM_BOT_TOKEN=...` y `TELEGRAM_CHAT_ID=...`).
   - El valor se escribe **en la ventana que se abre**, nunca en el chat.
7. Prueba: `<PYTHON> <NOVA_HOME>/nova_core/nova_telegram.py prueba`. Debe llegarte un mensaje de prueba al móvil.
   Si no llega: revisa que escribiste al bot (paso 4) y que el chat_id es el correcto.

## Qué alerta llega y cuándo

- `salud --alertar`: la web/API no responde, tarda más de `max_ms`, el certificado caduca en menos de `tls_dias`
  o un puerto esperado no responde. Llega cuando se ejecuta la comprobación (nocturna o programada).
- `incidente abrir`: aviso de que se ha abierto un incidente SEV1 o SEV2 (los SEV3-4 no avisan).
- `incidente estado --alertar`: recordatorio de horas transcurridas y, si hay datos personales, cuenta atrás del
  plazo de 72 h del RGPD.
- Backups: `backup-verificar --alertar` avisa si la restauración falla o el volcado ha encogido más del umbral
  (el nocturno lo pasa con `--alertar` en los proyectos reales M/L con `backup` en su `produccion.json`).
- `logs --alertar` e `integridad comprobar --alertar`: avisan si encuentran picos, escaneos o archivos cambiados.
- Si dejas de recibir el mensaje de prueba, trátalo como C6 en FALLA hasta arreglarlo.

## Si el token se filtra

1. En @BotFather escribe `/revoke`, elige el bot y se genera un token nuevo (el viejo deja de funcionar al instante).
2. Guarda el token nuevo (paso 6; sustituye el valor de `TELEGRAM_BOT_TOKEN`).
3. Repite la prueba (paso 7).
4. Si el token apareció en un repo o chat, avisa a Claude/Nova para limpiar el rastro. El chat_id no es secreto
   crítico, pero tampoco se publica.
