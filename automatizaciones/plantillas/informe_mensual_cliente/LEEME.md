# Informe mensual de mantenimiento a clientes

El **día 2 de cada mes a las 9:30** Antigravity abre una conversación nueva y Nova:
1. lee `~/.gemini/antigravity/memory/proyectos_mantenimiento.txt` (una ruta de proyecto por línea; `#` = comentario);
2. en cada proyecto con `mantenimiento.json` ejecuta `nova_ciclo_prod.py informe-mensual` (del mes anterior) y `dependencias`;
3. deja la lista de informes en `mantenimiento_<AAAA-MM>.md`.

No envía nada al cliente: revisas cada informe y lo envías tú. No actualiza, no instala, no hace commit.

**Coste:** una conversación corta de Gemini al mes. El informe lo hace el script, sin IA.

**Antes:** crea `proyectos_mantenimiento.txt` con tus proyectos; cada uno necesita su `mantenimiento.json` y la vigilancia
programada (si no, la disponibilidad saldrá "Sin datos este mes").

**Ponerla:** `nova_automatizaciones.py poner informe_mensual_cliente` (pasos en `automatizaciones/LEEME.md`).
El informe en PDF o Word lo pides después al redactor (tipo `informe_mensual`).
