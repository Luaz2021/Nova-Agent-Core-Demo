# Runbook de incidentes para proyectos de clientes

Base: `PRODUCCION.md` 2.2 (reglas) y 2.5-2.6 (RGPD y postmortem). Aquí solo lo propio del cliente: SLA y comunicación.
Sin culpas: se habla de sistemas y procesos, no de personas.

## Gravedades ligadas al SLA
Los tiempos salen de `mantenimiento.json` -> `sla` (plantilla: `plantillas/SLA_mantenimiento.md`). Contar desde que se tiene constancia.

| SEV | Qué es | Respuesta (valor de partida) | Resolución (partida) |
|---|---|---|---|
| 1 | Caída total, pérdida de datos o posible fuga | 4 h | 24 h |
| 2 | Función clave rota para parte de los usuarios | 8 h | 72 h |
| 3 | Degradación sin impacto en el flujo principal | 24 h | siguiente ventana |
| 4 | Cosmético o aviso | 72 h | a pendientes |
- Ante la duda, subir un nivel. Los valores reales dependen del nivel contratado.
- "Respuesta" = primera nota en la cronología y aviso al cliente. Lo mide `NC informe-mensual`.

## Primeros 15 minutos
1. `NP incidente abrir --sev N --titulo "..." [--datos-personales]` (antes de investigar).
2. Confirmar desde datos móviles (no desde la wifi propia): ¿web, BD o hosting entero? ¿Lo ve el cliente?
3. Guardar pruebas: copia de logs y estado de la BD antes de tocar nada. No borrar logs.
4. Un solo operador toca el sistema. `NP incidente nota "..."` antes de cada acción.
5. Contener: modo mantenimiento, bloquear cuenta, desactivar endpoint.
6. Avisar al cliente (mensaje 1) y al usuario por Telegram.
7. `NP incidente estado` para el reloj (y el de 72 h del RGPD).

## Comunicación al cliente (mensajes tipo)
Canal que funcione con la web caída: correo y teléfono, no el propio sitio.

**Aviso (en el plazo de respuesta del SLA)**
> Asunto: Incidencia en [web] - [hora]
> Hemos detectado un problema: [qué ve el usuario, en una frase]. Estamos trabajando en ello. Próxima actualización antes de las [hora].

**Actualización (SEV1: cada 30-60 min; resto: cuando haya novedad)**
> Situación a las [hora]: [qué sabemos / qué hemos hecho / qué falta]. Estimación: [hora o "sin estimación todavía"]. Próxima actualización a las [hora].

**Resolución**
> A las [hora] el servicio vuelve a funcionar. Causa: [una frase, sin tecnicismos]. Impacto: [de la hora a la hora; qué usuarios o datos]. Hemos comprobado [qué]. Os enviaremos un resumen en [48 h] con las medidas para que no se repita.

Reglas: sin culpar a nadie, sin inventar causas ni horas, sin prometer lo que no se puede cumplir.

## Casos típicos

### Web caída
- `NP salud --url URL`. Panel y estado del proveedor. Probar desde datos móviles.
- Si fue tras un despliegue: vuelta atrás (ver "Error tras despliegue").
- Si es el hosting: abrir ticket con el proveedor, página de mantenimiento si se puede, anotar hora de inicio y fin.

### Certificado caducado
- Renovar (Let's Encrypt de Plesk), recargar, comprobar con `NP salud --url URL --tls-dias 14`.
- Causa a revisar: renovación automática no comprobada. `NC vigilar` con `tls_dias` lo habría avisado.

### Dominio caducado
- Renovar en el registrador YA (SEV1: la web y el correo caen). Comprobar que el pago llega.
- Si entró en periodo de gracia o rescate, hablar con el registrador (condiciones: comprobar).
- Causas: correo del titular que no existe, tarjeta caducada. Activar aviso (`vigilancia.json` -> `dominios`).

### Disco lleno
- Causas: logs sin rotar, copias locales antiguas, binlogs. Alerta al 80 %.
- No borrar la copia que haga falta para restaurar ni el binlog. Rotar logs y aplicar retención.

### Hackeo o defacement
- Modo mantenimiento. Guardar logs y copia del estado ANTES de limpiar.
- Cambiar contraseñas y claves (panel, BD, app, FTP). Cerrar el acceso usado.
- No limpiar a mano: restaurar de una copia anterior a la intrusión y reaplicar solo lo legítimo.
- `NP logs RUTA` y `NP integridad comprobar CARPETA`. Si hay datos personales: abrir con `--datos-personales` (RGPD).
- Nova solo informa: no bloquea IPs ni toca firewall o Cloudflare; lo decide el usuario.

### Copia fallida
- Alerta de `NC vigilar` (copias o latido). No esperar al siguiente día: hacer copia manual.
- Si la última copia buena es más vieja que el RPO, avisar al usuario (SEV3, o SEV2 si el cliente tiene datos nuevos importantes).
- Tras arreglar: `NC restaurar-prueba` a esa copia.

### Error tras despliegue (vuelta atrás)
- Volver a la versión anterior YA, luego investigar. Guía: `plantillas_despliegue/docs/05-vuelta-atras.md`.
- El código no revierte la BD: `migrate:rollback --step N` si la migración es reversible, o restaurar el volcado de justo antes.
- Plesk sin SSH: apuntar la raíz de documentos a la release anterior (`RECETA_PLESK_SIN_SSH.md`).

## RGPD: brecha de datos personales (72 h)
- La AEPD se notifica como máximo 72 h desde que se tiene constancia, no desde que ocurrió. Se puede por fases.
- Siempre se documenta, aunque no haya que notificar.
- Si el riesgo es alto, también se informa a los afectados.
- La decisión de notificar la toma el usuario con el cliente (el responsable del tratamiento suele ser el cliente). Nova prepara hechos: qué datos, cuántas personas, cuándo, medidas.
- Anotar la hora exacta de la constancia en la cronología.

## Cierre
1. Verificar con pruebas reales (humo funcional, no solo "responde").
2. `NP incidente cerrar --resumen "causa, arreglo, impacto"`.
3. `NC postmortem-guion --id INC-...` -> crea `guion_postmortem_<id>.json`.
4. `python redactar.py nuevo --tipo postmortem --guion <ruta> --carpeta <nombre>` (comando que imprime el paso anterior).
5. Completar en 48 h; cada acción con dueño y fecha. Sin culpas.
6. Resumen al cliente (mensaje de resolución + postmortem en versión corta si lo pide).
7. El incidente sale en el siguiente informe mensual (`NC informe-mensual`).
