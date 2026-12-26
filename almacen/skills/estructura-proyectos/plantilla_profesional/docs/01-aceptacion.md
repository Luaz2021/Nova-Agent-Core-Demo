# Aceptación · {{proyecto}}

<!-- Escenarios Gherkin en español, uno o más por RF, con `# RF-01` encima. Los lee herramientas/qa/gherkin_a_flujos.py
y los pasa a flujos del qa.json, así que la gramática es EXACTA:
  Etiquetas (línea anterior al escenario): @web o @flet · @rol:admin · @parte:panel (opcional) · @id:nombre_flujo (opcional)
  Escenario: <título>
  Dado que soy "admin"  (rol) · Dado que estoy en "/login" (web) · Dado que estoy en la vista "login" (flet)
  Cuando relleno "Correo" con la variable QA_ADMIN_USUARIO   (secretos SIEMPRE por variable de entorno)
  Cuando relleno "Nombre" con "Ana"   (solo datos NO secretos) · Cuando pulso "Entrar" · Cuando voy a "/reservas" (solo web)
  Entonces veo "Reservas" · Entonces estoy en "/panel" (solo web)
  Y / Pero continúan el paso anterior.
Los errores (sin permiso, dato inválido) también llevan escenario: un RF sin su caso de error no está cubierto. -->

# RF-01
@web @rol:admin @parte:panel @id:admin_entra_panel
Escenario: El admin entra al panel
  Dado que soy "admin"
  Y que estoy en "/login"
  Cuando relleno "Correo" con la variable QA_ADMIN_USUARIO
  Y relleno "Contraseña" con la variable QA_ADMIN_CLAVE
  Y pulso "Entrar"
  Entonces estoy en "/panel"
  Y veo "Reservas"

# RF-01
@flet @rol:admin @id:admin_entra_flet
Escenario: El admin entra en la app de escritorio
  Dado que soy "admin"
  Y que estoy en la vista "login"
  Cuando relleno "Correo" con la variable QA_ADMIN_USUARIO
  Y relleno "Contraseña" con la variable QA_ADMIN_CLAVE
  Y pulso "Entrar"
  Entonces veo "Reservas"

## Pasarlos al QA
```
python "<NOVA_HOME>/antigravity/herramientas/qa/gherkin_a_flujos.py" <raiz> [--seco]
```
