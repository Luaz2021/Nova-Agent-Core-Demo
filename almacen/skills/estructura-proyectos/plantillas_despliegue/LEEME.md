# Plantillas de despliegue (capa 05 de las 7 capas)

Para proyectos Python (FastAPI) y Node. Las dos carpetas son un proyecto mínimo que funciona (solo `/health`):
copiar a la raíz del proyecto y sustituir la app de ejemplo por la real.

```
python-fastapi/   Dockerfile (multi-stage, usuario no root, healthcheck), .dockerignore, docker-compose.yml (app + Postgres),
                  .github/workflows/ci.yml (lint -> tests -> escaneo -> build; deploy comentado), .env.example, app/, tests/
node/             lo mismo para Node 22
docs/05-vuelta-atras.md   solo para L: vuelta atrás concreta + nota de IaC
```

## Qué copiar según el tamaño (el tamaño lo da `nova_tamano.tamano(raiz)`, del `qa.json`)

| Tamaño | Qué lleva el proyecto |
|---|---|
| **S** | Solo `docker-compose.yml` (+ `.env.example`) o un comando para levantarlo (`levantar.ps1`, `Makefile`...). Sin CI. |
| **M** | S + `Dockerfile` + `.dockerignore` + `.github/workflows/ci.yml` (lint -> tests -> escaneo -> build). |
| **L** | M + `docs/05-vuelta-atras.md` con el plan rellenado y ensayado. IaC solo si el documento dice que hace falta. |
| sin decidir | No se aplica nada: se pide al usuario que confirme el tamaño primero. |

## Reglas
- `.env.example` solo con **nombres**, nunca valores. El `.env` real no se sube (`.gitignore` y `.dockerignore`).
- El compose no lleva secretos: todo `${VARIABLE}` desde `.env`; `:?` obliga a definirla.
- El deploy de la CI va **comentado**: activarlo exige la aprobación del usuario (en L, antes de producción).
- Imágenes etiquetadas con el SHA del commit, no solo `latest`.
- Fijar versiones (`requirements.txt` con `==`, `package-lock.json` obligatorio para `npm ci`).

## Comprobación
```
<PYTHON> "<NOVA_HOME>/antigravity/herramientas/proyecto/revisar_despliegue.py" <raiz_del_proyecto>
```
Comprueba lo mínimo que pide el tamaño, que el Dockerfile no corra como root y tenga healthcheck, que la CI tenga tests y
escaneo, y que no haya secretos en el compose. Si `hadolint` o `docker` están instalados, los usa.

## Probar la imagen de ejemplo
```
cd python-fastapi
cp .env.example .env        # rellenar POSTGRES_USER/PASSWORD/DB con valores de prueba
docker compose up --build   # esperar a "healthy" en: docker compose ps
```

Skills de apoyo: `docker-patterns`, `deployment-patterns`, `fastapi-patterns`.
