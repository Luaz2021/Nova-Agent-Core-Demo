# Revisión mensual de Nova

El **día 1 de cada mes a las 9:30** Antigravity abre una conversación nueva y Nova, sin tocar nada:
1. saca la lista de tus proyectos reales de tamaño M o L (`nova_nocturno.py --lista`);
2. en cada uno mira las dependencias desactualizadas (`pip list --outdated` con su `.venv`, `npm outdated`) y copia la
   línea de seguridad del último nocturno;
3. mide la deuda técnica: TODO/FIXME/HACK y los 3 archivos más largos;
4. escribe una **propuesta** en `mes_<AAAA-MM>.md` (máximo 40 líneas): primero lo vulnerable, luego los saltos de versión
   mayor (en rama aparte y con tests) y luego lo menor.

No actualiza, no instala, no hace commit ni PR: lo decides tú.

**Coste:** una conversación de Gemini al mes, algo más larga que la semanal. Necesita internet.

**Antes:** solo entran los proyectos registrados como reales y con tamaño M o L en su `qa.json` (`nova_tamano.py <ruta>`);
si no hay ninguno, el informe sale vacío. Sin el nocturno, la parte de vulnerabilidades dirá "nocturno no activado".

**Ponerla:** `nova_automatizaciones.py poner revision_mensual` (pasos en `automatizaciones/LEEME.md`).
