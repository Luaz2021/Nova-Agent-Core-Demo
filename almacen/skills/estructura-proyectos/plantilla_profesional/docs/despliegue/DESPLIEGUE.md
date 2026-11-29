# Despliegue · {{NOMBRE_PROYECTO}}

Guía paso a paso para que el usuario despliegue sin ser experto en DevOps. Si un paso falla: NO improvisar en producción;
apuntarlo en `docs/incidentes/` y volver a la versión anterior (sección "Volver atrás").
Conceptos básicos: ver `GLOSARIO_DEVOPS.md` en esta carpeta.

**Modo de este proyecto:** {{0 € (prueba / amigos / propio) | CLIENTE (con presupuesto)}}
- 0 €: Vercel / Cloudflare Pages, Render / Fly.io, Supabase / Neon (lo que ya usa Nova en `index-security-deploy`).
- Cliente: elegir hosting por fiabilidad, soporte y copias de seguridad, no por precio; decisión en
  `docs/adr/` y su coste en `docs/COSTES.md`. Cuentas preferiblemente a nombre del cliente.

## Entornos
| Entorno | Para qué | Dirección | Cómo se despliega |
|---|---|---|---|
| local | programar | http://localhost:{{...}} | `{{...}}` |
| pruebas (staging) | que el cliente/el usuario lo vea antes | {{...}} | {{automático al hacer merge a develop / a mano}} |
| producción | lo de verdad | {{...}} | {{...}} |

## Variables de entorno (nombres; los valores NUNCA en git)
| Variable | Para qué | Dónde se configura en cada entorno |
|---|---|---|
| `{{DATABASE_URL}}` | {{...}} | {{panel del hosting / secreto de GitHub Actions}} |

## Desplegar (paso a paso)
1. Tests en verde en local y en CI.
2. {{...}}
3. Comprobar después: la web abre, `{{/actuator/health o equivalente}}` responde OK, los logs no muestran errores.

## Volver atrás (rollback)
1. {{cómo se vuelve a la versión anterior en este hosting}}
2. Si hubo cambios de base de datos: {{cómo se deshacen / por qué las migraciones son reversibles}}

## Antes de la PRIMERA subida a producción (lista)
- [ ] HTTPS activo
- [ ] Secretos solo en variables de entorno, `.env` fuera de git
- [ ] Copia de seguridad de la base de datos programada y **probada** (restaurar una vez)
- [ ] Logs accesibles y con fecha
- [ ] Usuario/contraseñas por defecto cambiados
- [ ] CORS, límites de subida y errores sin trazas internas hacia fuera
- [ ] Rollback probado al menos una vez en staging
