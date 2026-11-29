# Glosario DevOps (lo básico para no perderse)

- **Entorno**: una copia del sistema funcionando. Normalmente local (tu PC), staging/pruebas y producción.
- **Variable de entorno**: un valor que la aplicación lee al arrancar (URL de la base de datos, claves). Así el mismo
  código sirve en todos los entornos y los secretos no van en git. En local suelen ir en `.env`.
- **Build**: convertir el código en algo ejecutable (en Java, un `.jar` con `mvn package` o `gradle build`).
- **Artefacto**: el resultado del build (el `.jar`, la imagen Docker, la carpeta `dist/` del front).
- **Docker / imagen / contenedor**: una imagen es el artefacto con todo lo que necesita para funcionar (Java,
  librerías...); un contenedor es esa imagen ejecutándose. Hace que "en mi PC funciona" sea igual en el servidor.
- **CI (integración continua)**: un robot (GitHub Actions, GitLab CI) que en cada push compila y pasa los tests.
  Si sale rojo, no se mezcla.
- **CD (despliegue continuo)**: el robot además despliega solo cuando todo está en verde.
- **Pipeline**: la lista de pasos del robot (compilar -> tests -> build -> desplegar).
- **Migración de base de datos**: script versionado que cambia el esquema (Flyway o Liquibase en Spring). Nunca
  cambiar tablas a mano en producción.
- **Rollback**: volver a la versión anterior cuando algo sale mal.
- **Health check**: una dirección (`/actuator/health` en Spring) que dice si la aplicación está viva; el hosting la usa
  para saber si reiniciarla.
- **Logs**: lo que la aplicación escribe mientras funciona; es lo primero que se mira cuando algo falla.
- **Reverse proxy / HTTPS**: el servidor de delante (Nginx, Caddy, el del hosting) que recibe las peticiones, pone el
  candado HTTPS y las pasa a tu aplicación.
- **PaaS** (Render, Railway, Fly.io, Heroku, Azure App Service...): hosting donde subes el código o la imagen y ellos
  ponen el servidor. Lo más fácil para empezar. **VPS** (un servidor tuyo): más control, más trabajo.
- **Staging**: entorno igual que producción pero para probar. Si algo solo falla en producción, falta parecido entre ambos.
