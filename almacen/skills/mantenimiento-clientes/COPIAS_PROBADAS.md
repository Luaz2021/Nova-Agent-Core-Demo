# Copias probadas

Una copia que no se ha restaurado no cuenta. Base: `PRODUCCION.md` 2.3 y `plantillas_produccion/docs/06-backups.md`
(no se duplican aquí). Este documento añade la prueba mensual con `NC restaurar-prueba`.

## 3-2-1 para un cliente pequeño
- **3 copias:** la viva en el hosting + una copia en otro soporte + una copia fuera.
- **2 soportes distintos:** p. ej. hosting y NAS/disco externo.
- **1 fuera del sitio:** otra ubicación o nube. Una copia solo en el mismo disco no es copia.
- Cifradas; la clave en el cofre/gestor, nunca junto a las copias ni en el repo.
- Retención de partida: 7 diarias, 4 semanales, 6 mensuales.
- RPO y RTO se deciden con el cliente (partida: RPO 24 h, RTO 4 h). Se anotan en `06-backups.md` y en el SLA.
- Plesk sin SSH: copia de archivos (Administrador de archivos o FTP) y volcado desde Plesk > Bases de datos > Exportar volcado.
  Traer ambos fuera del hosting. Copias remotas de Plesk y `mariadb-dump`: NO PROBADO hasta comprobarlo con el proveedor.

## Prueba mensual

### Archivos (zip, tar.gz, tgz) y SQLite, en local, sin Docker
```
NC restaurar-prueba --copia RUTA/copia.zip --perfil estatica --humo /,/contacto --debe-contener "Texto del cliente"
NC restaurar-prueba --copia RUTA/copia.zip --perfil php --docroot public --humo /
NC restaurar-prueba --copia RUTA/copia.zip --perfil sqlite --sqlite database/app.sqlite --control "SELECT 1 FROM users LIMIT 1"
```
Qué hace:
- SHA256 si existe `<copia>.sha256`.
- Extracción segura a un temporal (rechaza rutas absolutas, `..`, enlaces fuera) y lo borra al acabar.
- Si dentro hay `MANIFIESTO.sha256`, verifica cada archivo.
- Compara nº de archivos y bytes con la restauración anterior: caída superior al 20 % = FALLA ("copia encoge").
- Humo funcional: sirve el sitio en 127.0.0.1 y pide cada ruta de `--humo` (200 y texto esperado).
- `php` necesita PHP en PATH; si no, NO PROBADO.
- SQLite: `PRAGMA integrity_check` = ok, filas por tabla y `--control` con al menos 1 fila.
- Apunta {ts, copia, perfil, resultado, segundos, archivos, bytes} en `restauraciones.jsonl`.
- Línea final: `RESTAURACION: OK|FALLA|NO PROBADO (x s)`.

### SQL (.sql, .sql.gz, .dump, .enc), con Docker
- Antes de arrancar: **avisar al usuario por la RAM** (el Docker de pruebas va con lo demás cerrado en un equipo con 16 GB de RAM o menos). Nova nunca arranca Docker por su cuenta.
- `NP backup-verificar --volcado RUTA --motor mariadb --version 10.11 --control "SELECT ..." --fecha tabla.columna --max-dias 2`
- Sin Docker: `NC restaurar-prueba` da NO PROBADO y una comprobación estática "parcial" (termina en `-- Dump completed`, nº de CREATE TABLE e INSERT; solo si no está cifrado). Eso NO es OK.

## Qué cuenta como "probada"
- Restaurada de verdad en un entorno aparte, no solo listada ni descomprimida.
- Verificada: integridad, filas, un registro conocido, fecha del último dato reciente.
- Funcional: la web o la app arrancan con ella (humo con 200 y texto del cliente).
- Reciente: dentro de los últimos 7 días para marcar C1, y al menos una vez al mes en mantenimiento.
- Registrada en `restauraciones.jsonl`. Sin registro, no se probó.
- `NO PROBADO` no cuenta: C1 se marca `NO PROBADO: motivo`.

## RTO real
- `restaurar-prueba` mide segundos totales. Ese es el RTO real de la copia, sin contar bajar el archivo ni cambiar DNS.
- Si lo medido supera el RTO del contrato, el RTO prometido no es real: o se baja la promesa o se mejora el proceso.
- El informe mensual muestra la última prueba y su duración.

## Calendario
- Diario/semanal: la copia automática y su latido (`vigilancia.json` -> `copias` y `latido`).
- Mensual: `NC restaurar-prueba` + anotar el resultado al cliente en el informe.
- Antes de cada publicación con migraciones: copia nueva y prueba (C1, C2).
- Tras cada cambio de hosting o de proceso de copia: prueba inmediata.
