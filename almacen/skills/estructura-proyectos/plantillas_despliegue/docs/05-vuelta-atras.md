# 05 - Vuelta atrás (plantilla para proyectos L)

> Copiar a `docs/05-vuelta-atras.md` del proyecto y rellenar lo que está entre `<...>`.
> Un plan de vuelta atrás que nadie ha probado es solo texto: la sección 4 se ejecuta de verdad antes de producción.

## 1. Qué se puede deshacer y cómo

| Qué cambia | Cómo se vuelve atrás | Tiempo objetivo |
|---|---|---|
| Código (imagen) | Redesplegar la imagen anterior (sección 2) | < 5 min |
| Base de datos (esquema) | Migración hacia atrás (sección 3) o restaurar copia | < 15 min |
| Configuración / variables | Volver al valor anterior en el proveedor (guardado en `<donde>`) | < 5 min |

## 2. Versión anterior de la imagen

Cada despliegue etiqueta la imagen con el SHA del commit (`app:<sha>`), **nunca solo `latest`**.
Antes de desplegar se anota el tag que está en producción:

```powershell
# Qué imagen corre ahora (anótala ANTES de desplegar)
docker compose images
docker inspect --format '{{.Config.Image}}' <contenedor>
```

Volver atrás = fijar el tag anterior y recrear:

```powershell
$env:APP_TAG = "<sha-anterior>"      # el compose de la plantilla ya trae: image: ${APP_IMAGE:-app}:${APP_TAG:-local}
docker compose pull app              # solo si la imagen está en un registro (APP_IMAGE=<registro>/app)
docker compose up -d --no-build app  # --no-build: usa la imagen del tag, no reconstruye con el código actual
```

Ensayado en Docker el 15/12/2026 con la plantilla python-fastapi: v1 -> v2 -> vuelta a v1 en ~9 s, `healthy` y con la imagen anterior.

Guardar los últimos 5 tags en `<registro>`; no limpiarlos hasta pasar 2 despliegues buenos.

## 3. Migraciones reversibles

Reglas (Alembic en Python, el equivalente en Node: knex/prisma migrate):

1. Toda migración tiene `downgrade()` escrito y probado (subir y bajar en local y en CI).
2. Patrón **expandir → migrar → contraer**: nunca borrar ni renombrar una columna en la misma versión que deja de usarla.
   El código nuevo y el viejo deben convivir con el esquema intermedio (así la imagen anterior sigue funcionando).
3. Una migración destructiva (DROP, pérdida de datos) exige copia de seguridad antes y aprobación del usuario.

```powershell
alembic current                 # versión actual del esquema
alembic downgrade -1            # una migración hacia atrás
alembic current                 # confirmar
```

Si la migración no es reversible: restaurar la copia de seguridad (`docs/06-backups.md`).

## 4. Cómo comprobar que ha vuelto

Se ejecuta tras la vuelta atrás **y** como ensayo antes del primer despliegue a producción:

- [ ] `docker compose ps` -> el servicio `app` está `healthy` (healthcheck del Dockerfile).
- [ ] `curl http://<host>:<puerto>/health` -> `200 {"status":"ok"}`.
- [ ] La imagen en marcha tiene el tag anterior (`docker inspect`, sección 2).
- [ ] `alembic current` coincide con la versión del esquema de ese tag.
- [ ] Flujo humo del `qa.json` en verde contra el entorno (`python qa.py ...`).
- [ ] Se apunta en el registro de incidentes: qué falló, a qué hora, a qué versión se volvió y por qué.

Ensayo hecho el `<fecha>` por `<quién>`: resultado `<ok/falló y qué>`.

## 5. Quién decide y cuándo

Se vuelve atrás si, tras desplegar, el healthcheck falla 3 veces seguidas o la tasa de errores sube respecto a la línea base
durante 5 min. No se arregla "hacia delante" en caliente en producción salvo que el usuario lo decida.

## 6. IaC (infraestructura como código): cuándo hace falta de verdad

**No montar Terraform por defecto.** Un solo servidor o PaaS con `docker compose` y la CI de esta plantilla ya es
infraestructura reproducible (el compose es la definición).

Hace falta IaC cuando se cumple alguno de estos:

- Hay **varios entornos** (staging y producción) que deben ser idénticos y se montan más de una vez.
- La infraestructura es **de nube** con varios recursos (red, balanceador, BD gestionada, colas, DNS) y recrearla a mano llevaría horas.
- Hay que poder **reconstruir producción desde cero** tras un desastre, o el cliente/auditoría lo exige.
- Más de una persona toca la infraestructura y hace falta revisarla como código.

Qué usar (de menos a más):

| Situación | Herramienta |
|---|---|
| Un servidor / VPS | `docker compose` + script de arranque (cloud-init); sin IaC |
| PaaS (Fly.io, Railway, Render) | su archivo de configuración (`fly.toml`, `render.yaml`) en el repo |
| Nube con varios recursos | **Terraform / OpenTofu**, con el estado en remoto y `plan` revisado en la CI |
| Configurar servidores ya existentes | Ansible |

Solo se monta Terraform si el proyecto lo pide y el usuario lo aprueba; este documento lo deja anotado, no lo instala.
