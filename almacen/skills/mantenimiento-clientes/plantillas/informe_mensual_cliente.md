# Informe mensual: cómo queda y qué rellena la herramienta

Lo genera `NC informe-mensual --mes AAAA-MM` (sin IA, solo datos). Sale en `carpeta_produccion/informes/informe_<AAAA-MM>.md`
y se acompaña de `guion_informe_<AAAA-MM>.json` (tipo `informe_mensual` del redactor) con cada dato y su fuente.
Si un dato no existe, la sección dice `Sin datos este mes (motivo)`. Nunca se inventa.
Para el PDF/DOCX con tono para cliente no técnico: `python redactar.py nuevo --tipo informe_mensual --guion <guion> --carpeta <nombre>`.

## Esquema

```
# Informe de mantenimiento: <cliente> - <mes>

## 1. Resumen del mes
Una frase por bloque: disponibilidad, incidencias, copias, actualizaciones, horas.

## 2. Disponibilidad
- Disponibilidad medida: XX,X % (objetivo: XX,X %)
- Comprobaciones realizadas: N
Fuente: vigilancia_historial.jsonl
(el % es el de ejecuciones de `vigilar` con todas las URL en OK)

## 3. Seguridad y certificados
- Certificado: caduca en N días (medido el <fecha>)
- Dominio: caduca el <fecha> (N días) - o "Sin datos este mes (sin red/RDAP)"

## 4. Copias de seguridad
- Última restauración probada: <fecha>, resultado OK/FALLA, duración X s
- Pruebas este mes: N
Fuente: restauraciones.jsonl

## 5. Incidencias
Tabla: ID, gravedad, duración, primera respuesta, cumplió el SLA (sí/no).
O "Sin incidencias este mes".

## 6. Actualizaciones
Resumen de `NC dependencias`: revisiones hechas, vencidas, fin de soporte próximo.

## 7. Horas de soporte
- Incluidas: N h - Consumidas: N h - Saldo: N h
- Detalle: fecha, horas, concepto

## 8. Próximos pasos
Lista breve: qué se hará el mes siguiente y qué necesita el cliente.
```

## Qué rellena la herramienta y qué no
| Sección | De dónde sale | A mano |
|---|---|---|
| Disponibilidad | `vigilancia_historial.jsonl` | Nada |
| Certificado y dominio | Última medida de `vigilar` | Nada |
| Copias | `restauraciones.jsonl` | Nada |
| Incidencias | `incidentes` de `nova_produccion` | Revisar texto del resumen |
| SLA | `mantenimiento.json` -> `sla` | Nada |
| Actualizaciones | `NC dependencias` | Nada |
| Horas | `mantenimiento.json` -> `horas` | Apuntar las horas cada vez |
| Próximos pasos | Derivados de lo vencido | Revisión final del usuario |

## Antes de enviar
- El usuario lo lee. Nada se envía al cliente sin su OK.
- Si hubo incidencias, enlazar el postmortem (versión corta).
- Lenguaje sin siglas: "tiempo que la web estuvo disponible", no "uptime".
