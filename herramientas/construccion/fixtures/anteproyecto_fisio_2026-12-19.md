# Anteproyecto · Reservas Fisio Ruiz

- Proyecto: Reservas Fisio Ruiz · Fecha: 2026-12-19 · Tamaño: M
- Estado: borrador (caso de prueba inventado,)
- Parte de: docs/01-PRD.md
- Decide: El usuario

## 1. Resumen y alcance

Web de reservas para una clínica de fisioterapia con dos fisios y una recepcionista. Los pacientes ven los huecos
libres y reservan o cancelan sin llamar; recepción gestiona la agenda completa y los fisios ven su día y marcan quién
vino. Objetivo: acabar con las dobles reservas y bajar las ausencias sin aviso (hoy un 15 %) con recordatorios.

- **Dentro del alcance:** reserva y cancelación en línea, agenda por fisio, bloqueo de huecos, recordatorio por correo,
  panel de recepción, registro de asistencia y un cuadro de mando sencillo.
- **Fuera del alcance:** Pagos en línea; App móvil nativa.
- **Encargo de partida:** la clínica da las citas por teléfono y WhatsApp; se pierden huecos, hay dobles reservas y un
  15 % de citas no se presentan sin avisar.

## 2. Lógica de negocio

### Actores
| Actor | Qué quiere | Qué puede hacer |
|---|---|---|
| Paciente | Reservar sin llamar | Ver huecos, reservar, cancelar hasta 24 h antes |
| Fisio | Ver su agenda del día | Ver sus citas, marcar asistencia |
| Recepción | Gestionar la agenda | Crear, mover y cancelar cualquier cita; bloquear huecos |
| Sistema de correo | Entregar avisos | Recibir los recordatorios que envía la app |

### Procesos
1. El paciente elige fisio y día y ve los huecos libres.
2. Elige un hueco y deja nombre, correo y teléfono (o entra con su cuenta).
3. El sistema bloquea el hueco, confirma la cita y manda el correo de confirmación.
4. 24 h antes manda el recordatorio con enlace para cancelar.
5. El día de la cita el fisio marca "asistió" o "no vino".

```mermaid
flowchart TD
  %% diagrama: actividad
  subgraph paciente[Paciente]
    elegir[Elige fisio y día] --> hueco[Elige un hueco]
    hueco --> datos[Deja sus datos]
  end
  subgraph sistema[Sistema]
    libre{¿Sigue libre?}
    confirmar[Confirma la cita y envía correo]
    recordar[Recordatorio 24 h antes]
  end
  subgraph fisio[Fisio]
    asistencia{¿Vino?}
    asistio[Marca asistió]
    novino[Marca no vino]
  end
  datos --> libre
  libre -- Sí --> confirmar
  libre -- No --> hueco
  confirmar --> recordar
  recordar --> asistencia
  asistencia -- Sí --> asistio
  asistencia -- No --> novino
```

### Reglas de negocio
- RN-01: Una cita dura 45 minutos (pendiente de confirmar con el cliente, ver decisiones abiertas).
- RN-02: Un fisio no puede tener dos citas que se solapen; tampoco una cita sobre un hueco bloqueado.
- RN-03: El paciente solo puede cancelar hasta 24 h antes; después solo recepción.
- RN-04: Un paciente no puede tener más de 2 citas futuras a la vez.
- RN-05: Tres "no vino" en 6 meses → la siguiente reserva en línea queda pendiente de que la confirme recepción.

### Casos límite
- CL-01: Dos pacientes reservan el mismo hueco a la vez → la base de datos rechaza la segunda (restricción única por
  fisio y hora de inicio) y el segundo ve "ese hueco acaba de ocuparse" con los huecos libres más cercanos.
- CL-02: Doble clic en "Reservar" → la petición lleva una clave de idempotencia; se crea una sola cita.
- CL-03: Cancelación a 23 h → se rechaza con el teléfono de la clínica.
- CL-04: Recepción bloquea un hueco que ya tiene cita → no se deja; primero hay que mover la cita.
- CL-05: El correo del recordatorio rebota → se marca y recepción ve la lista para llamar.
- CL-06: Cambio de hora (horario de verano) → las horas se guardan en UTC y se muestran en Europe/Madrid.

### Glosario (lenguaje ubicuo)
| Término | Significado para el cliente |
|---|---|
| Hueco | Franja de 45 minutos de un fisio en la que se puede reservar |
| Cita | Hueco reservado por un paciente |
| Bloqueo | Franja que recepción cierra (vacaciones, formación) |
| No vino | Cita a la que el paciente no se presentó sin avisar |

## 3. Requisitos

| Id | Requisito | Prioridad | Escenario (Gherkin) |
|---|---|---|---|
| RF-01 | El sistema permite a Paciente reservar una cita en un hueco libre. | Debe | RF-01 reservar un hueco libre |
| RF-02 | El sistema permite a Paciente cancelar su cita hasta 24 h antes. | Debe | RF-02 cancelar con 24 h de antelación |
| RF-03 | El sistema permite a Recepción crear, mover y cancelar citas y bloquear huecos. | Debe | por escribir en 01-aceptacion.md |
| RF-04 | El sistema permite a Fisio ver su agenda y marcar la asistencia. | Debe | por escribir en 01-aceptacion.md |
| RF-05 | El sistema envía un recordatorio por correo 24 h antes de la cita. | Debería | por escribir en 01-aceptacion.md |

**No funcionales (medibles):**

| Id | Requisito | Umbral |
|---|---|---|
| RNF-01 | Rendimiento: p95 de la API | < 300 ms con 20 usuarios |
| RNF-02 | RGPD: borrado de datos tras la baja | ≤ 30 días |

## 4. Recomendación de stack

| Pieza | Elección | Por qué | Descartado |
|---|---|---|---|
| Interfaz | HTML con plantillas del servidor + htmx | Pocas pantallas, sin app nativa; menos piezas que mantener | SPA en React: sobra para 6 pantallas |
| Servidor / lógica | Python + FastAPI, monolito modular | Stack por defecto de Nova (ESTANDAR_CONSTRUCCION), tests fáciles | Laravel: válido, pero el cliente no tiene PHP |
| Base de datos | PostgreSQL gestionado | Restricción única y transacciones para evitar dobles reservas | SQLite: no aguanta bien escrituras concurrentes |
| Alojamiento | VPS en la UE (Hetzner) con Docker | Barato, datos en la UE (RGPD) | Render/Heroku: servidores en EE. UU. por defecto |
| Correo | Brevo (UE) | Envío transaccional con proveedor europeo | SMTP propio: mala entregabilidad |

## 5. Arquitectura

**Estilo:** monolito modular por capas (ui → servicios → datos) · **Por qué:** un solo equipo, un solo despliegue y un
dominio pequeño (agenda); separar en servicios no aporta nada y complica el despliegue.

```mermaid
C4Context
  %% diagrama: c4_contexto
  title Contexto · Reservas Fisio Ruiz
  Person(paciente, "Paciente", "Reserva y cancela citas")
  Person(recepcion, "Recepción", "Gestiona la agenda")
  Person(fisio, "Fisio", "Ve su día y marca asistencia")
  System(reservas, "Reservas Fisio Ruiz", "Web de reservas")
  System_Ext(correo, "Brevo", "Correo transaccional")
  Rel(paciente, reservas, "Reserva", "HTTPS")
  Rel(recepcion, reservas, "Gestiona", "HTTPS")
  Rel(fisio, reservas, "Consulta", "HTTPS")
  Rel(reservas, correo, "Envía confirmaciones y recordatorios", "API HTTPS")
```

```mermaid
C4Container
  %% diagrama: c4_contenedores
  title Contenedores · Reservas Fisio Ruiz
  Person(paciente, "Paciente")
  System_Boundary(sis, "Reservas Fisio Ruiz") {
    Container(web, "Aplicación web", "FastAPI + Jinja + htmx", "Pantallas y API")
    Container(tareas, "Tareas programadas", "APScheduler", "Recordatorios y borrado RGPD")
    ContainerDb(bd, "Base de datos", "PostgreSQL", "Citas, pacientes, agenda")
  }
  System_Ext(correo, "Brevo")
  Rel(paciente, web, "Usa", "HTTPS")
  Rel(web, bd, "Lee y escribe", "SQL")
  Rel(tareas, bd, "Lee citas de mañana", "SQL")
  Rel(tareas, correo, "Envía recordatorios", "API HTTPS")
```

## 6. Modelo de datos

```mermaid
erDiagram
  %% diagrama: er
  FISIO ||--o{ CITA : atiende
  PACIENTE ||--o{ CITA : reserva
  FISIO ||--o{ BLOQUEO : tiene
  FISIO {
    int id PK
    string nombre
    boolean activo
  }
  PACIENTE {
    int id PK
    string nombre "dato personal"
    string email UK "dato personal"
    string telefono "dato personal"
    int no_vino_6m
    datetime created_at
    datetime deleted_at
  }
  CITA {
    int id PK
    int fisio_id FK
    int paciente_id FK
    datetime inicio_utc
    string estado
    string clave_idempotencia UK
    datetime created_at
  }
  BLOQUEO {
    int id PK
    int fisio_id FK
    datetime desde_utc
    datetime hasta_utc
    string motivo
  }
```

- **Datos personales:** nombre, correo y teléfono del paciente. Base jurídica: ejecución del servicio pedido (art. 6.1.b
  RGPD). Restricción única `(fisio_id, inicio_utc)` en CITA para las citas no canceladas. Borrado: 30 días después de
  la baja (tarea programada); las citas pasadas se anonimizan y quedan para estadística.

## 7. Diagramas UML

### Casos de uso
```mermaid
flowchart LR
  %% diagrama: casos_uso
  paciente[/Paciente/]
  recepcion[/Recepción/]
  fisio[/Fisio/]
  subgraph sistema[Reservas Fisio Ruiz]
    cu1([Ver huecos libres])
    cu2([Reservar cita])
    cu3([Cancelar cita])
    cu4([Gestionar agenda y bloqueos])
    cu5([Ver agenda del día])
    cu6([Marcar asistencia])
  end
  paciente --> cu1
  paciente --> cu2
  paciente --> cu3
  recepcion --> cu4
  recepcion --> cu3
  fisio --> cu5
  fisio --> cu6
```

### Clases (dominio)
```mermaid
classDiagram
  %% diagrama: clases
  class Agenda {
    +Fisio fisio
    +huecos_libres(dia)
    +reservar(paciente, inicio)
    +bloquear(desde, hasta)
  }
  class Cita {
    +int id
    +datetime inicio_utc
    +string estado
    +cancelar(por, ahora)
    +marcar_asistencia(vino)
  }
  class Paciente {
    +int id
    +string email
    +int no_vino_6m
    +puede_reservar_en_linea()
  }
  class Fisio {
    +int id
    +string nombre
  }
  Agenda "1" --> "*" Cita : contiene
  Agenda "1" --> "1" Fisio : de
  Paciente "1" --> "*" Cita : reserva
```

Agregado raíz: **Agenda** (por fisio). Toda reserva, cancelación o bloqueo pasa por ella, que es donde se cumplen RN-02
y RN-04.

### Secuencia
```mermaid
sequenceDiagram
  %% diagrama: secuencia
  actor P as Paciente
  participant W as Web
  participant S as ServicioReservas
  participant B as PostgreSQL
  participant C as Brevo
  P->>W: Reservar lunes 10:00 (clave de idempotencia)
  W->>S: reservar(fisio, paciente, inicio)
  S->>B: INSERT cita (restricción única)
  alt hueco libre
    B-->>S: id
    S->>C: Correo de confirmación
    S-->>W: Cita confirmada
    W-->>P: Confirmación
  else hueco ocupado
    B-->>S: Violación de unicidad
    S-->>W: Hueco ocupado y alternativas
    W-->>P: Ese hueco acaba de ocuparse
  end
```

### Estados
```mermaid
stateDiagram-v2
  %% diagrama: estados
  [*] --> Pendiente : reserva de paciente con 3 no vino
  [*] --> Confirmada : reserva normal
  Pendiente --> Confirmada : recepción confirma
  Pendiente --> Cancelada : recepción rechaza
  Confirmada --> Cancelada : cancelar (más de 24 h o recepción)
  Confirmada --> Asistida : fisio marca asistió
  Confirmada --> NoVino : fisio marca no vino
  Asistida --> [*]
  NoVino --> [*]
  Cancelada --> [*]
```

### Despliegue
```mermaid
flowchart LR
  %% diagrama: despliegue
  navegador[Navegador del paciente o del personal]
  subgraph vps[VPS Hetzner UE · Docker]
    proxy[Caddy · HTTPS]
    app[Contenedor FastAPI]
    cron[Contenedor tareas]
  end
  subgraph gestionada[PostgreSQL gestionado UE]
    bd[(reservas)]
  end
  brevo[Brevo · correo]
  navegador -->|HTTPS| proxy
  proxy --> app
  app -->|TLS| bd
  cron -->|TLS| bd
  cron -->|HTTPS| brevo
```

## 8. Arquitectura de data analytics y privacidad

- **Qué preguntas de negocio responde:** ¿bajan las ausencias sin aviso? ¿qué huecos se quedan vacíos? ¿cuánta gente
  reserva en línea frente a teléfono?
- **Qué datos se recogen y de dónde:** tabla CITA (estado, hora, canal de reserva) y visitas a la web.
- **Dónde se guardan y cómo llegan:** OLTP en PostgreSQL; consultas SQL con un usuario de solo lectura sobre vistas
  agregadas (sin datos personales). Sin almacén: el volumen es de unas 400 citas al mes.
- **Herramientas:** Umami autohospedado (sin cookies) para la web y Metabase autohospedado sobre las vistas.

| KPI | Fórmula | Fuente | Frecuencia | Responsable |
|---|---|---|---|---|
| Ausencias sin aviso | citas NoVino / citas pasadas del mes | CITA | mensual | Marta Ruiz |
| Ocupación | citas confirmadas / huecos ofertados | CITA, agenda | semanal | Recepción |
| Reserva en línea | citas en línea / citas totales | CITA.canal | mensual | Marta Ruiz |

- **RGPD:** base jurídica de ejecución del servicio para las citas; Umami sin cookies ni datos personales (medición de
  audiencia exenta de consentimiento según la guía AEPD, conservación máx. 25 meses); vistas analíticas sin datos
  personales; registro de actividades de tratamiento actualizado con "gestión de citas".
- **EIPD y transferencias fuera de la UE:** no hace falta EIPD (sin perfilado y sin datos de salud: no se guardan
  diagnósticos; confirmarlo con el cliente). Todos los proveedores en la UE, sin transferencias.
- **Cuadro de mando:** un panel en Metabase con los 3 KPI, comparación con el mes anterior; lo mira Marta Ruiz el
  primer lunes de cada mes.

## 9. Riesgos

| Id | Riesgo | Probabilidad | Impacto | Puntuación | Mitigación |
|---|---|---|---|---|---|
| R-01 | Dobles reservas por concurrencia | 3 | 5 | 15 | Restricción única en BD + test de concurrencia |
| R-02 | Los recordatorios van a spam | 3 | 3 | 9 | SPF/DKIM con Brevo y prueba con 3 proveedores |
| R-03 | Se cuelan datos de salud en notas | 2 | 5 | 10 | Sin campo de notas libre; aviso en el formulario |
| R-04 | Duración de cita distinta por tipo | 3 | 3 | 9 | Duración como dato del fisio, no constante |
| R-05 | La recepcionista no adopta el panel | 2 | 4 | 8 | Sesión de formación y panel con pocas acciones |

## 10. Estimación

| Tarea | Optimista | Probable | Pesimista | Esperado (E) |
|---|---|---|---|---|
| Modelo de datos y migraciones | 4 | 6 | 10 | 6,3 |
| Reserva y cancelación (paciente) | 10 | 14 | 24 | 15,0 |
| Panel de recepción y bloqueos | 8 | 12 | 20 | 12,7 |
| Agenda del fisio y asistencia | 4 | 6 | 10 | 6,3 |
| Recordatorios y borrado RGPD | 4 | 6 | 12 | 6,7 |
| Analítica (Umami, vistas, Metabase) | 3 | 5 | 8 | 5,2 |
| Despliegue y pruebas finales | 6 | 8 | 14 | 8,7 |

- **Contingencia:** 15 % (R-01 alto) · **Total esperado:** 60,9 h + 15 % ≈ 70 h

## 11. Decisiones abiertas y validación

- ¿Las citas duran siempre 45 min o depende del tipo de sesión? (cliente)
- ¿Recepción quiere poder reservar por teléfono en nombre del paciente con su consentimiento verbal? (cliente)
- Confirmar que no se guarda ningún dato de salud (diagnóstico, motivo) en la cita. (el usuario con el cliente)

**Validación:** pendiente. El usuario lo valida escribiendo en el chat «apruebo el anteproyecto».
