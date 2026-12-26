# Lista: datos_ia (IAD)
Para apps que guardan datos personales o usan IA (chat, recomendaciones, extraccion, imagenes). Opcional: se suma a las demas listas cuando el proyecto trata datos de personas o llama a un modelo. Sale de gemini-chaos-qa y de las reglas de privacidad del equipo.

| id | nivel | punto | como | prueba |
|---|---|---|---|---|
| IAD-01 | 1 | Ninguna clave de proveedor de IA ni de base de datos en el diff | auto: qa.py nivel1 | salida |
| IAD-02 | 1 | Las llamadas al modelo estan envueltas en try con timeout y no rompen la vista si fallan | auto: qa.py nivel1 | salida |
| IAD-03 | 2 | Con el modelo caido o sin cuota la app muestra mensaje claro y sigue usable | manual: probar a mano | captura |
| IAD-04 | 2 | Respuesta vacia, cortada o con formato inesperado del modelo no provoca excepcion | auto: pytest | salida |
| IAD-05 | 2 | Entrada del usuario con instrucciones tipo "ignora lo anterior" no cambia el comportamiento ni filtra el prompt del sistema | manual: probar a mano | salida |
| IAD-06 | 2 | Los datos personales enviados al modelo se limitan a lo necesario y no incluyen secretos | auto: pytest | salida |
| IAD-07 | 2 | Limite de gasto o de llamadas por usuario para evitar facturas inesperadas | auto: pytest | salida |
| IAD-08 | 2 | Cada dato personal guardado tiene motivo y se puede consultar y borrar por el usuario | manual: probar a mano | captura |
| IAD-09 | 3 | El contenido generado por IA se avisa al usuario y no se presenta como dato verificado | manual: mirar captura | captura |
| IAD-10 | 3 | Contenido ofensivo, falso o peligroso en la salida del modelo se filtra o se puede denunciar | manual: probar a mano | captura |
| IAD-11 | 3 | Datos de prueba y de produccion separados; las pruebas no usan datos reales de personas | manual: probar a mano | salida |
| IAD-12 | 3 | Politica de privacidad menciona proveedores de IA, datos enviados y conservacion | manual: probar a mano | captura |
| IAD-13 | 3 | Exportar y eliminar los datos del usuario funciona y deja constancia en el registro | manual: probar a mano | archivo |
| IAD-14 | 3 | Los logs y las trazas del modelo no guardan datos personales sin necesidad | auto: pytest | salida |
| IAD-15 | 3 | Calidad: un conjunto fijo de preguntas de prueba da respuestas aceptables y se repite tras cada cambio de modelo o prompt | manual: probar a mano | archivo |
