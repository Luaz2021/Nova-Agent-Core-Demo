# Anteproyecto · {{proyecto}}

- Proyecto: {{proyecto}} · Fecha: {{fecha}} · Tamaño: {{tamano}}
- Estado: borrador / validado por el usuario
- Parte de: {{prd}}
- Decide: El usuario

<!-- PASO DE ANTEPROYECTO. Va DESPUÉS del PRD aprobado y ANTES de ARQUITECTURA.md y del código.
Lo genera `anteproyecto.py nuevo` y lo comprueba `anteproyecto.py comprobar`. Rellena cada {{...}} y sustituye cada
diagrama marcado con "%% EJEMPLO" por el del proyecto (quita la línea "%% EJEMPLO"). Mientras quede un {{...}},
un [PENDIENTE] o un "%% EJEMPLO", el documento NO está completo.
APROBACIÓN: queda validado cuando el usuario escribe en el chat "apruebo el anteproyecto". Entonces el hook guarda el sello
`.anteproyecto_aprobado.json` junto a este archivo, con su huella. Si el documento cambia, hay que volver a validarlo.
Nova NO escribe ese sello (ni lo edita ni lo copia).
Cada diagrama lleva en su segunda línea "%% diagrama: <tipo>" (casos_uso, clases, secuencia, actividad, estados,
despliegue, er, c4_contexto, c4_contenedores, c4_componentes): así el comprobador sabe qué es cada uno. -->

## 1. Resumen y alcance

{{Qué se construye, para quién y por qué, en 4-6 líneas. Sin tecnología.}}

- **Dentro del alcance:** {{...}}
- **Fuera del alcance:** {{...}}
- **Encargo de partida:** {{resumen del encargo o del PRD}}

## 2. Lógica de negocio

### Actores
| Actor | Qué quiere | Qué puede hacer |
|---|---|---|
| {{rol}} | {{objetivo}} | {{acciones}} |

### Procesos
<!-- El proceso principal de principio a fin. En M/L, con carriles (subgraph) si intervienen varios roles. -->
1. {{paso}}

```mermaid
flowchart TD
  %% diagrama: actividad
  %% EJEMPLO: sustituir por el proceso principal del proyecto
  inicio((Inicio)) --> pedir[El usuario pide algo]
  pedir --> valido{¿Es válido?}
  valido -- Sí --> guardar[Se guarda]
  valido -- No --> avisar[Se avisa del error]
  guardar --> fin((Fin))
  avisar --> fin
```

### Reglas de negocio
<!-- Una regla por línea, comprobable: "Una reserva no puede solaparse con otra del mismo recurso". -->
- RN-01: {{regla}}

### Casos límite
<!-- Qué pasa cuando algo va mal o en el borde: doble clic, sin conexión, fechas pasadas, cupo lleno, pago fallido. -->
- CL-01: {{caso}} → {{qué hace el sistema}}

<!-- tam: M L -->
### Glosario (lenguaje ubicuo)
| Término | Significado para el cliente |
|---|---|
| {{término}} | {{definición}} |
<!-- /tam -->

## 3. Requisitos

<!-- Los RF y RNF salen del PRD (docs/01-PRD.md) y cada RF tiene escenario en docs/01-aceptacion.md. Aquí se
listan con su prioridad (MoSCoW) y se enlazan; no se reescriben. -->
| Id | Requisito | Prioridad | Escenario (Gherkin) |
|---|---|---|---|
| {{RF-01}} | {{requisito}} | {{Debe}} | {{escenario}} |

<!-- tam: M L -->
**No funcionales (medibles):**

| Id | Requisito | Umbral |
|---|---|---|
| {{RNF-01}} | {{requisito}} | {{umbral}} |
<!-- /tam -->

## 4. Recomendación de stack

<!-- Una fila por pieza. "Por qué" en función de los requisitos, del tamaño y de quién lo mantendrá; "Descartado"
dice la alternativa razonable que no se eligió y por qué. Stack por defecto de Nova: ver ESTANDAR_CONSTRUCCION.md. -->
| Pieza | Elección | Por qué | Descartado |
|---|---|---|---|
| Interfaz | {{...}} | {{...}} | {{...}} |
| Servidor / lógica | {{...}} | {{...}} | {{...}} |
| Base de datos | {{...}} | {{...}} | {{...}} |
| Alojamiento | {{...}} | {{...}} | {{...}} |

## 5. Arquitectura

**Estilo:** {{simple por capas / monolito modular / servicios}} · **Por qué:** {{...}}

<!-- Las decisiones se registran como ADR en ARQUITECTURA.md con arquitectura.py cuando el usuario valide este documento. -->

```mermaid
C4Context
  %% diagrama: c4_contexto
  %% EJEMPLO: sustituir por el contexto del proyecto
  title Contexto del sistema
  Person(usuario, "Usuario", "Quien usa la app")
  System(app, "La aplicación", "Lo que construimos")
  System_Ext(correo, "Correo", "Envío de avisos")
  Rel(usuario, app, "Usa", "HTTPS")
  Rel(app, correo, "Envía avisos", "SMTP")
```

<!-- tam: M L -->
```mermaid
C4Container
  %% diagrama: c4_contenedores
  %% EJEMPLO: sustituir por los contenedores del proyecto
  title Contenedores
  Person(usuario, "Usuario")
  System_Boundary(sis, "La aplicación") {
    Container(web, "Web", "HTML/JS", "Pantallas")
    Container(api, "API", "Python", "Lógica de negocio")
    ContainerDb(bd, "Base de datos", "PostgreSQL", "Datos")
  }
  Rel(usuario, web, "Usa", "HTTPS")
  Rel(web, api, "Llama", "JSON/HTTPS")
  Rel(api, bd, "Lee y escribe", "SQL")
```
<!-- /tam -->

<!-- tam: L -->
```mermaid
C4Component
  %% diagrama: c4_componentes
  %% EJEMPLO: sustituir por los componentes del contenedor crítico
  title Componentes de la API
  Container_Boundary(api, "API") {
    Component(rutas, "Rutas", "FastAPI", "Entrada HTTP")
    Component(servicio, "Servicio", "Python", "Reglas de negocio")
    Component(repo, "Repositorio", "SQLAlchemy", "Acceso a datos")
  }
  ContainerDb(bd, "Base de datos", "PostgreSQL")
  Rel(rutas, servicio, "Usa")
  Rel(servicio, repo, "Usa")
  Rel(repo, bd, "SQL")
```
<!-- /tam -->

## 6. Modelo de datos

<!-- Entidad-relación lógico: entidades, claves, cardinalidades. Convenciones: una sola convención de id,
created_at/updated_at en UTC, índice en cada FK. Marca qué campos son DATOS PERSONALES (RGPD). -->

```mermaid
erDiagram
  %% diagrama: er
  %% EJEMPLO: sustituir por el modelo del proyecto
  USUARIO ||--o{ PEDIDO : hace
  USUARIO {
    int id PK
    string email UK "dato personal"
    datetime created_at
  }
  PEDIDO {
    int id PK
    int usuario_id FK
    string estado
    datetime created_at
  }
```

- **Datos personales:** {{qué campos, base jurídica y plazo de borrado}}

<!-- tam: M L -->
## 7. Diagramas UML

### Casos de uso
```mermaid
flowchart LR
  %% diagrama: casos_uso
  %% EJEMPLO: actores a la izquierda, casos de uso como óvalos dentro del sistema
  usuario[/Usuario/]
  subgraph sistema[La aplicación]
    cu1([Hacer pedido])
    cu2([Ver mis pedidos])
  end
  usuario --> cu1
  usuario --> cu2
```

### Clases (dominio)
```mermaid
classDiagram
  %% diagrama: clases
  %% EJEMPLO: entidades del dominio con sus reglas; marca la raíz de cada agregado
  class Usuario {
    +int id
    +string email
  }
  class Pedido {
    +int id
    +string estado
    +confirmar()
  }
  Usuario "1" --> "*" Pedido : hace
```

### Secuencia
<!-- tam: L -->
<!-- En L, una secuencia por cada flujo crítico (al menos dos). -->
<!-- /tam -->
```mermaid
sequenceDiagram
  %% diagrama: secuencia
  %% EJEMPLO: el flujo crítico del proyecto
  actor U as Usuario
  participant W as Web
  participant A as API
  participant B as BD
  U->>W: Rellena el formulario
  W->>A: POST /pedidos
  A->>B: INSERT pedido
  B-->>A: id
  A-->>W: 201 Creado
  W-->>U: Confirmación
```

### Estados
```mermaid
stateDiagram-v2
  %% diagrama: estados
  %% EJEMPLO: ciclo de vida de la entidad principal
  [*] --> Pendiente
  Pendiente --> Confirmado : confirmar
  Pendiente --> Cancelado : cancelar
  Confirmado --> [*]
  Cancelado --> [*]
```

### Despliegue
```mermaid
flowchart LR
  %% diagrama: despliegue
  %% EJEMPLO: dónde corre cada pieza y qué terceros hay
  navegador[Navegador del usuario]
  subgraph hosting[Servidor de alojamiento]
    web[Web estática]
    api[API]
  end
  subgraph datos[Base de datos gestionada]
    bd[(PostgreSQL)]
  end
  navegador -->|HTTPS| web
  web -->|HTTPS| api
  api -->|TLS| bd
```
<!-- /tam -->

## 8. Arquitectura de data analytics y privacidad

<!-- Guía:
S: analítica web sin cookies (Plausible/Umami/Matomo) + consultas SQL de solo lectura. M: lo mismo,
con los informes dentro de la propia app; DuckDB o Metabase SOLO si el cliente pide explorar datos por su cuenta o hay
muchos (Metabase necesita su propia memoria y mantenimiento: no lo metas en un proyecto que debe ser barato). L: + almacén, ELT con dbt y orquestador. Preferir herramientas UE o autohospedadas. -->

- **Qué preguntas de negocio responde:** {{...}}
- **Qué datos se recogen y de dónde:** {{...}}
- **Dónde se guardan y cómo llegan (OLTP / réplica / almacén, ETL o ELT):** {{...}}
- **Herramientas:** {{...}}

| KPI | Fórmula | Fuente | Frecuencia | Responsable |
|---|---|---|---|---|
| {{KPI}} | {{fórmula}} | {{tabla o evento}} | {{semanal}} | {{quién}} |

- **RGPD:** {{base jurídica, cookies (exentas o con consentimiento), minimización, plazo de conservación, registro de
  actividades}}
<!-- tam: M L -->
- **EIPD y transferencias fuera de la UE:** {{valoración de si hace falta EIPD; proveedores fuera de la UE}}
- **Cuadro de mando:** {{qué paneles, 5-7 métricas cada uno, quién los mira}}
<!-- /tam -->

## 9. Riesgos

<!-- Probabilidad e impacto de 1 a 5; puntuación = P × I (1-4 bajo, 5-9 medio, 10-16 alto, 20-25 crítico). -->
| Id | Riesgo | Probabilidad | Impacto | Puntuación | Mitigación |
|---|---|---|---|---|---|
| R-01 | {{riesgo}} | {{1-5}} | {{1-5}} | {{P×I}} | {{...}} |

## 10. Plan de pruebas

<!-- Qué pruebas necesita ESTA app, decidido antes de programar. Rellena los datos; si no sabes uno, pregúntaselo al usuario
(no lo inventes). La tabla la pone `anteproyecto.py plan <raiz> --escribir`. En S es solo una recomendación. -->

- **Usuarios a la vez, un día normal:** {{número}}
- **Usuarios a la vez, en el peor momento:** {{número}}
- **Datos que guarda:** {{ninguno / personales / sensibles (salud, menores) / pagos}}
- **Login o roles:** {{sí / no}}
- **Varios clientes en la misma app:** {{sí / no}}
- **Se compra o se reserva algo:** {{sí / no}}
- **Expuesta a internet:** {{sí / no}}
- **Fechas de mucho uso:** {{cuáles o ninguna}}

| Prueba | Decisión | Por qué | Capa | Cuándo se repite |
|---|---|---|---|---|
| Carga ligera | {{SÍ / BÁSICA / NO}} | {{...}} | {{...}} | {{...}} |
| Revisión de seguridad | {{SÍ / BÁSICA / NO}} | {{...}} | {{...}} | {{...}} |
| Pentest | {{SÍ / BÁSICA / NO}} | {{...}} | {{...}} | {{...}} |
| Estrés | {{SÍ / BÁSICA / NO}} | {{...}} | {{...}} | {{...}} |

Orden antes de publicar, en una copia con datos falsos: revisión de seguridad, pentest, arreglar, estrés, publicar.

## 11. Estimación

<!-- tam: S -->
| Tarea | Horas (rango) |
|---|---|
| {{tarea}} | {{min-max}} |
<!-- /tam -->
<!-- tam: M L -->
<!-- PERT: E = (O + 4M + P) / 6 ; sigma = (P - O) / 6. Contingencia 10-20 % según los riesgos altos. -->
| Tarea | Optimista | Probable | Pesimista | Esperado (E) |
|---|---|---|---|---|
| {{tarea}} | {{O}} | {{M}} | {{P}} | {{E}} |

- **Contingencia:** {{%}} · **Total esperado:** {{...}}
<!-- /tam -->

## 12. Decisiones abiertas y validación

<!-- Antes de entregar: cada estado y campo que uses en reglas, casos límite y KPI debe existir en el modelo de datos y en el diagrama de estados; `comprobar` avisa si no. -->

- {{Duda que tiene que resolver el usuario o el cliente antes de programar}}

**Validación:** pendiente. El usuario lo valida escribiendo en el chat «apruebo el anteproyecto».
