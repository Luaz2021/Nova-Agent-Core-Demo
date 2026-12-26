# Informe semanal de Nova

Cada **lunes a las 9:00** Antigravity abre una conversación nueva y Nova, sin tocar código ni configuración:
1. lee la escalera de modelos de la semana (`nova_escalera.py resumen --dias 7`);
2. lee el último `nocturno_<fecha>.md`;
3. lee la curva de cuota (`cuota.jsonl`) y avisa si un día gastó más del 15 % semanal;
4. lee las lecciones aprendidas y, si hay más de 15 sin destilar, te propone `/destilar`;
5. escribe `semana_<fecha>.md` (máximo 25 líneas). Lo que falle sale como NO COMPROBADO.

**Coste:** una conversación corta de Gemini por semana.

**Antes:** conviene tener puesto el nocturno (`registrar_nocturno.py`, sin cuota). Sin él, el informe dirá que no está activado.

**Ponerla:** `nova_automatizaciones.py poner informe_semanal` (pasos en `automatizaciones/LEEME.md`).
