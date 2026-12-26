---
name: proveedores-cloud
description: "Guia de proveedores cloud para Nova (Cloudflare, Vercel, Netlify, AWS, Amplify, Azure, Google Cloud, Firebase, Render, Supabase, Railway, Fly.io, Heroku, Neon, PlanetScale, Hetzner, DigitalOcean, OVH, Contabo, Hostinger, IONOS, Linode, Vultr, hosting compartido Plesk). Limites, que protege cada uno, que NO protege, si se puede hacer pentest propio y a quien avisar. Regla principal: un proveedor que no este en la guia no se toca. Usar antes de desplegar, hacer pentest o probar nada activo contra un servicio de un proyecto."
---

# Proveedores cloud (20/12/2026)

Guia corta: Nova la lee en cada proyecto que despliega o prueba contra un servicio. La ficha de cada
proveedor (a quien avisar, que esta prohibido y que esta verificado) esta en `proveedores.json`.
Solo informativo, no es asesoria legal. Los limites y politicas cambian: mirar la URL oficial antes de una prueba activa.

## 1. REGLA PRINCIPAL (decidida por el usuario)

**Un servicio o proveedor que NO esta en esta guia (`proveedores.json`) no se toca.**

1. Nova lo investiga en fuentes oficiales: terminos, politica de uso aceptable, politica de pentest, limites y protecciones.
2. Lo escribe como entrada nueva del registro, con los mismos campos y estado `investigado`.
3. Lo revisa el usuario.
4. Solo con el OK del usuario («apruebo el proveedor X») se pasa a `aprobado`.
5. Mientras tanto, **nada activo contra ese servicio**: solo revision de codigo en local.

`proveedores.json` -> `estado`: `investigado` (esta en la guia, el usuario aun no lo ha aprobado) o `aprobado`. **El estado lo
cambia el usuario a mano; Nova NO lo cambia ni tiene comando para ello** (el script no tiene `aprobar` a proposito).
Con `investigado`: solo lo que la guia marca como permitido sin aviso, y lo agresivo primero en local.

## 2. Proyecto propio o de cliente

- **Proyecto PROPIO del usuario** (sus cuentas y dominios): no hace falta autorizacion firmada. Basta un `ALCANCE.md` de 3 lineas
  (dominios, servicios, «propio: si») en el proyecto, y respetar las condiciones de cada proveedor de la tabla.
- **Cliente o terceros**: sigue haciendo falta la autorizacion firmada y, ademas, que las cuentas y el
  hosting lo permitan (en hosting compartido, mirar «Trampas»).

## 3. Reglas comunes a todos

- Nunca DoS ni pruebas de carga contra produccion.
- Nunca atacar la plataforma del proveedor ni a otros clientes (tenants vecinos, infraestructura compartida).
- Lo agresivo, primero en local (Docker/WSL aislado; ver skill `seguridad-multilenguaje`).
- Avisar antes donde el proveedor lo pida (columna «aviso previo»). Si el proveedor te contacta por tus pruebas, parar.
- Escaneos contra produccion: ritmo bajo, sin explotar, y con las protecciones del proveedor puestas.
- Claves y tokens solo en el cofre, nunca en el chat ni en git.

## 4. Detectar los proveedores de un proyecto

```
python antigravity/almacen/skills/proveedores-cloud/proveedores.py detectar <carpeta>
python antigravity/almacen/skills/proveedores-cloud/proveedores.py listar
```

Mira archivos de config (render.yaml, vercel.json, netlify.toml, wrangler.toml, fly.toml, firebase.json, railway.json,
amplify.yml, app.yaml, azure-pipelines.yml, staticwebapp.config.json, carpeta `supabase/`), dependencias de
`package.json` (`@supabase/supabase-js`...) y URLs (`*.onrender.com`, `*.supabase.co`, `*.vercel.app`, `*.workers.dev`,
`*.amazonaws.com`, `*.run.app`...). Dockerfile, Procfile y serverless.yml solo salen como PISTA.
Codigo de salida: **0** todo esta en el registro; **1** hay un proveedor `DESCONOCIDO: investigar antes de tocar`
(aplicar la regla principal); **2** uso incorrecto. Tests: `test_proveedores.py` (en esta carpeta).

## 5. Tabla resumen

Confianza: **V** = VERIFICADO en fuente oficial el 20/12/2026; **NV** = NO VERIFICADO (foro, tercero o no encontrado).
«No protege» = cosa tuya, no del proveedor.

| Proveedor | Pentest propio | Aviso previo | Prohibido | Protege | NO protege (tuyo) | Confianza |
|---|---|---|---|---|---|---|
| Cloudflare | Si, sobre tus activos y con WAF/OWASP/rate limiting puestos | No para pentest normal; DDoS: dos paginas se contradicen, leer en vivo | Objetivos fuera de lista, explotar en escaneos, terceros | DDoS L3-L7 sin medir, TLS de borde, CDN, WAF segun plan | Tu codigo, origen expuesto, secretos, cuenta | V (bug bounty y terminos CDN: NV) |
| Vercel | Solo Pro y Enterprise; Hobby NO | No en no volumetricas; volumetricas solo Enterprise avisando a CSM/AE | Atacar la plataforma; pruebas en Hobby; el consumo lo pagas tu | DDoS automatico, WAF, IP blocking, Deployment Protection | Codigo, secretos, gasto disparado, dependencias | V (ToS Hobby y brecha abr. 2026: NV) |
| Netlify | Solo con permiso expreso (todos los planes) | Si: pedir permiso por escrito | Probar sin permiso; plataforma y otros clientes | DDoS de red, TLS, cifrado, auditorias | Aplicacion, autenticacion, cache, secretos | V limites; NV politica de pentest |
| AWS Amplify (nuevo) | No investigado (politica general AWS) | No encontrado | No encontrado | No encontrado | No encontrado | NV (solo el lanzamiento es V) |
| AWS | Si, sin aprobar, en una lista de servicios (EC2, RDS, Lambda, Lightsail, CloudFront...) | Formulario Simulated Events (2 sem. o mas) para C2, red team, phishing, volumetrico | DoS/DDoS, flooding, zone walking y hijacking Route 53, toma de buckets S3, subdomain takeover | Hipervisor y fisico, Shield Standard (L3/L4) | SO invitado, security groups, IAM, datos, buckets publicos | V (cuotas y S3: NV) |
| Azure | Si, en tu tenant, sin aprobar | No; reportar a MSRC si ves algo de Microsoft | DoS/DDoS, stress sobre servidores de Microsoft, tenants ajenos, post-explotacion | Datacenter, red, hipervisor, DDoS de infraestructura | Datos, identidades, configuracion, SO de VMs | V (cuotas y precios DDoS: NV) |
| Google Cloud | Si, en tus proyectos | No | Incumplir AUP, DoS que afecte a otros, tocar proyectos ajenos | Infra y red subyacentes, DDoS L3/L4 en load balancers | IAM, datos, SO de Compute Engine, configuracion | V (spend cap y DDoS simulado: NV) |
| Render | Si, sin aprobar | No | DoS, infra de Render y de otros clientes | DDoS (Cloudflare), SO, TLS externo BD, AES-256 BD | Secretos, accesos, app, backups; BD abierta a 0.0.0.0/0 por defecto | V |
| Supabase | Si, sobre tu proyecto | Docs: no; `security.txt`: avisar a security@supabase.com antes de escaneres automaticos | DoS, inundar peticiones, otros clientes, ir contra el AUP | Postgres gestionado, TLS, aislamiento por proyecto | RLS apagado o mal hecho, `service_role` en cliente, backups en Free | V (DDoS y cifrado: NV) |
| Railway | No hay politica de pentest | Preguntar antes: abuse@railway.com | DDoS, malware, probar sistemas ajenos | AES-256, TLS, WireGuard, DDoS L4, 2FA | Codigo, contenido, control de acceso | V limites; pentest: no encontrado |
| Fly.io | Si, segun foro oficial (informal, 2022) | «Generally» no | Pruebas disruptivas, infra de Fly | Infra, TLS, red privada, auth de plataforma | Imagen, librerias, config, tokens | V precios; pentest NV |
| Heroku | Si, bajo volumen | No | Nada que parezca DoS (carga: sus guidelines) | Plataforma y parches (parcial) | Seguridad de tu app y acceso a la cuenta | V pentest y precios |
| Firebase | Si, por politica de Google Cloud (no hay pagina de Firebase) | No | Afectar a otros, ir contra AUP | Infra Google, TLS | Security Rules abiertas, costes en Blaze | V; pentest de Firebase NV |
| Neon | No indicado: consultar | Prudente: security@databricks.com | No tocar datos de terceros | Pentests anuales de terceros (NV) | NV | V planes; resto NV |
| PlanetScale | No encontrado | Prudente: security@planetscale.com | No encontrado | NV | NV | V precios; resto NV |
| Hetzner | No dice nada | No consta | (d)DoS, spam, mineria | Bloqueo 25/465 | SO, SSH, firewall, backups propios | Parcial |
| DigitalOcean | Si en tus droplets (foro) | No consta | Probar sistemas ajenos o de DO; DoS; carga que afecte al hipervisor | Aislamiento, firewall opcional | SO, SSH, parches | AUP V; pentest NV |
| OVHcloud | Si, escaneo de vulnerabilidades en tu servicio | No | Escanear otras infraestructuras; desactivar protecciones de red | Anti-DDoS, Anti-Hack | SO, aplicaciones | Alta (escaneo propio) |
| Contabo | No consta | No consta | Spam, scripts que dañen servidor, Tor | Poco documentado | Todo el VPS | Media-baja |
| Hostinger | No consta | No consta | Spam y abuso | Firewall gestionado opcional | SO, SSH, apps | Baja |
| IONOS | Si, registrado y aprobado antes | Si: security@ionos.com, 5 dias laborables antes | Infra de IONOS, datos ajenos, phishing, afectar a otros | Puerto 25 bloqueado, firewall | SO, apps | Alta (pentest) |
| Linode (Akamai) | Si, en tus servidores (foro) | Recomendado: ticket | Sistemas de Linode o ajenos, DoS | Cloud Firewall opcional | SO, apps | Baja-media |
| Vultr | NV (AUP no accesible) | No consta; ticket antes | Escaneo no autorizado (segun tercero) | Puerto 25 bloqueado | SO, apps | Baja |
| Plesk compartido | Normalmente NO: maquina compartida | Si, consultar siempre al hosting | Escanear o estresar el servidor compartido | El hosting: SO, web server, PHP, red | Tu codigo, permisos, BD, cron, 2FA del panel | Media |

## 6. Trampas por proveedor (lo mas peligroso y accionable)

- **Supabase**: tabla sin RLS = legible y escribible con la clave publica. Revisar RLS en TODAS las tablas de `public`.
  `service_role`/`sb_secret_` jamas en el cliente (ni con `NEXT_PUBLIC_`). Politicas con `auth.uid() is null` devuelven
  todo; no autorizar con `user_metadata` (lo edita el usuario); vistas sin `security_invoker`. El plan Free no tiene
  backups: `supabase db dump` externo. Escaneres automaticos: avisar antes a security@supabase.com.
- **Render**: la BD acepta conexiones de cualquier IP (0.0.0.0/0) por defecto: poner allowlist o URL interna. Postgres Free
  caduca a los 30 dias y no tiene backups; Free no vale para produccion. El DoS esta expresamente prohibido.
- **AWS, Azure y Google Cloud**: los presupuestos solo AVISAN, no cortan (AWS Budgets, Cost Management, alertas de GCP; con
  retraso de horas). Solo hay corte real con una accion automatica propia (IAM deny, action group, desactivar facturacion
  por Pub/Sub) o con el spending limit de Azure (solo cuentas gratis/creditos). Una clave filtrada = factura. En AWS, el
  pentest sin aprobar solo vale para su lista de servicios; DoS, flooding y subdomain takeover estan prohibidos.
- **Vercel Hobby**: sin uso comercial y SIN pentest permitido (Pro o Enterprise). Al pasar los limites pausan el equipo. En
  Pro el escaneo se cobra como consumo. Pruebas volumetricas: solo Enterprise y avisando.
- **Netlify**: pide permiso expreso para cualquier pentest, en todos los planes. En Free, al pasar los creditos se
  pausan TODOS los proyectos del equipo.
- **Cloudflare**: probar con el WAF puesto (es lo que esperan). Las dos paginas sobre pruebas DDoS se contradicen: leer en
  vivo antes de nada volumetrico. Proteger el origen (Tunnel o solo IPs de Cloudflare).
- **Firebase**: las Security Rules son la unica barrera; el Test mode deja la BD publica. Costes sin tope en Blaze.
- **Railway, Fly.io, Neon, PlanetScale**: no hay politica de pentest clara o es informal: avisar antes (ver tabla) y no
  pasar de revision local mientras el usuario no lo apruebe.
- **VPS (Hetzner, DigitalOcean, OVH, Contabo, Hostinger, Linode, Vultr)**: todo el SO es tuyo (SSH con clave, firewall,
  parches, backups fuera). IONOS exige registrar el pentest 5 dias laborables antes; Vultr y Linode: ticket antes.
- **Hosting compartido (Plesk)**: cualquier prueba intrusiva o de carga afecta a otros clientes de la maquina.
  Pedir permiso al hosting, limitar a tu dominio y pruebas no destructivas. No hay root.

## 7. Fechas
Todo se consulto el 20/12/2026 en las paginas oficiales de cada proveedor. Las condiciones cambian: antes de una prueba
activa, abrir la politica vigente del proveedor y, si ha cambiado, avisar al usuario.

Conexion: el tema `proveedores_cloud` de `nova_core/lecturas_obligatorias.json` obliga a leer esta skill al nombrar un proveedor,
al hablar de despliegue/pentest/VPS/hosting o al editar sus archivos de config.
