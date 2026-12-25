# Lista: web (WEB)
Para webs HTML/CSS/JS publicas (landing, corporativa, tienda, blog), estaticas o con framework. Sale de GUIA_UX_UI_QA (seccion 0), gemini-chaos-qa, WCAG 2.2 y web.dev. Si la web tiene zona privada, suma tambien panel_admin.

| id | nivel | punto | como | prueba |
|---|---|---|---|---|
| WEB-01 | 1 | Abrir cada ruta tocada: la pagina carga con codigo 200 y sin pantalla en blanco | auto: qa.py nivel1 | salida |
| WEB-02 | 1 | La consola del navegador no muestra errores ni avisos propios en ninguna ruta tocada | auto: qa.py nivel1 | salida |
| WEB-03 | 1 | Lint del codigo tocado sin errores (HTML, CSS, JS) | auto: qa.py nivel1 | salida |
| WEB-04 | 1 | Sin secretos ni claves en el diff | auto: qa.py nivel1 | salida |
| WEB-05 | 1 | Ninguna imagen, fuente ni script propio devuelve 404 | auto: qa.py nivel1 | salida |
| WEB-06 | 2 | A 390 px no hay scroll horizontal ni elementos cortados en ninguna pagina | auto: revisar.py --todas | captura |
| WEB-07 | 2 | A 768 px la rejilla y la navegacion se adaptan sin solapes | auto: revisar.py --todas | captura |
| WEB-08 | 2 | A 1440 px el contenido respeta el ancho maximo y no hay cosas de movil (barra inferior, botones a todo el ancho) | auto: revisar.py --todas | captura |
| WEB-09 | 2 | Todos los enlaces internos y externos responden, sin enlaces rotos ni anclas vacias | auto: n3/recorrido.py | salida |
| WEB-10 | 2 | Cada formulario rechaza campo vacio, solo espacios y formato mal escrito con mensaje junto al campo | manual: probar a mano | captura |
| WEB-11 | 2 | Camino no feliz del formulario: texto larguisimo, emoji y ñ, doble clic en enviar, recargar a mitad | manual: probar a mano | captura |
| WEB-12 | 2 | Tras enviar un formulario se ve confirmacion clara o error con salida; no queda el boton sin respuesta | manual: probar a mano | captura |
| WEB-13 | 2 | Estados vacio, cargando y error de cada lista dinamica se ven con texto y accion | manual: mirar captura | captura |
| WEB-14 | 2 | Todo lo que se desliza con el dedo (carruseles, filas) se mueve en escritorio con rueda, flechas o clic | manual: probar a mano | captura |
| WEB-15 | 2 | Cada pagina tiene un solo h1, title y meta description propios | auto: revisar.py --todas | salida |
| WEB-16 | 3 | Accesibilidad con axe sin fallos graves ni criticos en todas las paginas | auto: n3/a11y.py | salida |
| WEB-17 | 3 | Contraste de texto 4.5:1 y de texto grande o iconos 3:1 en todas las paginas | auto: n3/a11y.py | salida |
| WEB-18 | 3 | Todo se maneja solo con teclado: orden de tabulador logico y foco visible en cada control | manual: probar a mano | captura |
| WEB-19 | 3 | Objetivos tactiles de al menos 44 px en movil | manual: mirar captura | captura |
| WEB-20 | 3 | Imagenes con alt, formato moderno (webp o avif), tamano acorde y carga diferida bajo el pliegue | auto: n3/rendimiento.py | salida |
| WEB-21 | 3 | Lighthouse movil: rendimiento 90 o mas, LCP menos de 2.5 s, CLS menos de 0.1 | auto: n3/rendimiento.py | archivo |
| WEB-22 | 3 | SEO basico: sitemap.xml, robots.txt, canonical, Open Graph y datos estructurados validos | auto: n3/rendimiento.py | salida |
| WEB-23 | 3 | Aviso legal, politica de privacidad y de cookies enlazados en el pie y con contenido real | manual: probar a mano | captura |
| WEB-24 | 3 | Banner de cookies: sin cookies no esenciales antes de aceptar y rechazar es tan facil como aceptar | manual: probar a mano | captura |
| WEB-25 | 3 | Regresion visual: capturas a 390, 768 y 1440 sin diferencias no previstas frente a la ultima version aprobada | auto: n3/capturas.py comparar | archivo |
| WEB-26 | 3 | Pagina 404 propia con salida a la portada | manual: probar a mano | captura |
| WEB-27 | 3 | Cabeceras de seguridad (HTTPS, CSP, X-Frame-Options) y sin contenido mixto | auto: semgrep | salida |
| WEB-28 | 3 | Dependencias sin vulnerabilidades conocidas | auto: osv-scanner | salida |
| WEB-29 | 2 | Endurecimiento: la respuesta lleva CSP sin unsafe-inline, nosniff, Referrer-Policy y frame-ancestors, y no lleva Server ni X-Powered-By; HSTS si es https (E-§8) | manual: probar a mano | salida |
| WEB-30 | 2 | Endurecimiento: las cookies de sesion llevan HttpOnly, Secure (en https) y SameSite, y las paginas con sesion llevan Cache-Control private, no-store (E-§4, E-§7) | manual: probar a mano | salida |
| WEB-31 | 2 | Endurecimiento: un formulario que cambia estado rechaza la peticion sin token CSRF valido (E-§4) | manual: probar a mano | salida |
| WEB-32 | 2 | Endurecimiento: un texto con etiquetas y comillas en cualquier campo se muestra escapado, sin ejecutarse (E-§2) | manual: probar a mano | captura |
| WEB-33 | 3 | Endurecimiento: login, registro y recuperacion dan 429 tras unos 20 intentos en un minuto contra el servicio LOCAL (E-§5) | manual: probar a mano | salida |
| WEB-34 | 3 | Endurecimiento: un error forzado muestra una pagina generica sin traza, ruta ni version (E-§2) | manual: probar a mano | captura |
