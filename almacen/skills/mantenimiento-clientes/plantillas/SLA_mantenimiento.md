# Contrato de mantenimiento y nivel de servicio (SLA)

> Modelo orientativo. Si el importe o el riesgo lo merecen, revisar con un abogado. Los valores entre [corchetes] se pactan con el cliente.
> Se firma junto al contrato de prestación (`guion_contrato_mantenimiento.json`) o como anexo.

## 1. Partes y objeto
- Prestador: [nombre, NIF]. Cliente: [nombre, CIF]. Sitio: [dominio].
- Objeto: vigilancia, copias, actualizaciones y soporte del sitio indicado.

## 2. Niveles de servicio
Valores de partida (el cliente contrata uno):

| | Básico | Estándar | Premium |
|---|---|---|---|
| Respuesta SEV1 (caída total, pérdida o fuga de datos) | 8 h | 4 h | 2 h |
| Respuesta SEV2 (función clave rota) | 24 h | 8 h | 4 h |
| Respuesta SEV3 (degradación) | 72 h | 24 h | 12 h |
| Respuesta SEV4 (cosmético) | 120 h | 72 h | 48 h |
| Resolución o mitigación SEV1 | 48 h | 24 h | 8 h |
| Resolución o mitigación SEV2 | 120 h | 72 h | 24 h |
| Disponibilidad objetivo | 99,0 % | 99,5 % | 99,9 % |
| Horas de soporte incluidas al mes | [1] | [2] | [5] |
| Prueba de restauración | mensual | mensual | mensual |
| Informe | mensual | mensual | mensual |

- Los tiempos son objetivos de servicio de partida; el importe de cada nivel se fija en el contrato.
- Respuesta = primer contacto con el cliente con diagnóstico inicial. Resolución = servicio restablecido o solución provisional.
- Los tiempos cuentan en horario de atención desde que el prestador tiene constancia (aviso del cliente o alerta).

## 3. Horario
- Atención: [lunes a viernes, 9:00-18:00, hora de Madrid, excepto festivos].
- SEV1 fuera de horario: [solo Premium / solo con aviso por teléfono] (decidir).

## 4. Qué entra
- Vigilancia de disponibilidad, certificado y dominio.
- Copia fuera del hosting y prueba de restauración mensual.
- Parches de seguridad semanales y actualizaciones menores mensuales.
- Respuesta a incidencias y postmortem de las graves.
- Pequeños ajustes dentro de las horas incluidas.

## 5. Qué no entra
- Funciones nuevas o rediseños (presupuesto aparte).
- Contenidos, fotos, textos.
- Fallos del hosting, DNS, registrador o terceros fuera del control del prestador (se gestionan, pero no cuentan como incumplimiento).
- Incidencias causadas por cambios del cliente o de otros proveedores sin avisar.
- Recuperación de datos que el cliente borró sin copia posible.

## 6. Horas
- Incluidas: [N] h al mes; no se acumulan.
- Extra: [importe/hora], solo con aceptación previa del cliente (excepto SEV1 donde se actúa y se informa).
- Registro de horas en el informe mensual.

## 7. Disponibilidad y exclusiones
- Disponibilidad medida por las comprobaciones de vigilancia (cada [15-30] min) sobre las URL pactadas.
- No cuenta: mantenimiento avisado con [48] h, fuerza mayor, ataques masivos fuera de lo razonable, caída del hosting contratado por el cliente, fallos de DNS ajenos.
- Compensación por incumplimiento: [ninguna / descuento en la cuota] (decidir; no prometer lo que no se pueda cumplir).

## 8. Copias, RPO y RTO
- Copias 3-2-1, cifradas, una fuera del hosting. Restauración probada cada mes.
- RPO objetivo: [24 h]. RTO objetivo: [4 h]. El RTO real medido se informa cada mes.
- Son objetivos. Si el RTO real supera el prometido, se revisa el proceso o se baja la promesa.

## 9. Obligaciones del cliente
- Dar acceso a hosting, dominio y DNS por los canales acordados (nunca claves por chat o correo en abierto).
- Avisar de cambios (nuevo proveedor, cambio de hosting, campañas con picos de tráfico).
- Mantener al día dominio y hosting (pagos, correo del titular).
- Designar un contacto para avisos: [nombre, teléfono, correo].
- MFA en sus cuentas de administración.

## 10. Datos personales y brechas
- El prestador es encargado del tratamiento: contrato de encargo aparte.
- Ante una brecha, avisa al cliente sin dilación. El cliente decide con el prestador la notificación a la AEPD en 72 h desde la constancia.

## 11. Informe mensual
- Disponibilidad, certificados y dominio, copias probadas, incidencias, actualizaciones y horas.
- Se envía los primeros días del mes siguiente.

## 12. Duración y baja
- Duración: [12 meses], renovable. Preaviso de baja: [30] días por escrito.
- A la baja: entrega de copias y accesos en [N] días y retirada de la vigilancia.

## 13. Ley y jurisdicción
- Ley [española]. Tribunales de [Madrid].
