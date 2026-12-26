# Anteproyecto · Taller Bici Rápida

- Proyecto: Taller Bici Rápida · Fecha: 2026-12-20 · Tamaño: M
- Estado: borrador
- Parte de: encargo inicial de prueba (sin PRD previo)
- Decide: El usuario

## 1. Resumen y alcance

Se construye una aplicación web para Taller Bici Rápida, un taller de reparación de bicicletas con dos mecánicos. Los clientes podrán pedir cita de revisión o reparación, subir fotos de la avería, recibir y aceptar el presupuesto, y consultar en todo momento si su bicicleta está recibida, en reparación o lista. El dueño dispondrá de un panel para revisar cuántas reparaciones completan cada mes y cuánto tiempo tardan en resolverlas. El objetivo es ordenar la entrada de bicicletas, ahorrar llamadas de seguimiento y dar al dueño control sobre la carga real del taller.

- **Dentro del alcance:** reserva de citas según la disponibilidad de los dos mecánicos y subida de fotos de la avería. También incluye elaboración y aceptación o rechazo de presupuestos, seguimiento del estado de la bici (recibida, en reparación, lista), avisos por correo y panel mensual de métricas para el dueño.
- **Fuera del alcance:** pago en línea con pasarela bancaria, tienda de repuestos o venta de bicicletas, facturación electrónica oficial, gestión de nóminas, aplicación móvil nativa y seguimiento por mensajería instantánea externa en esta primera versión.
- **Encargo de partida:** proyecto de prueba para Taller Bici Rápida (dos mecánicos). Web para pedir cita de revisión o reparación con fotos de la avería, recibir presupuesto, ver el estado de la bicicleta (recibida, en reparación, lista) y ofrecer al dueño estadísticas mensuales de reparaciones y tiempos de resolución.

## 2. Lógica de negocio

### Actores
| Actor | Qué quiere | Qué puede hacer |
|---|---|---|
| Cliente | Pedir cita sin llamar, conocer el coste antes de arreglar la bici y saber cuándo recogerla. | Crear cuenta o acceder con código de seguimiento, pedir cita, subir fotos de la avería, aceptar o rechazar el presupuesto y ver el estado de su bicicleta. |
| Mecánico | Organizar las reparaciones del día sin papeles sueltos ni interrupciones. | Ver la agenda de citas, revisar las fotos adjuntas, redactar presupuestos, registrar la recepción de la bici y actualizar su estado hasta dejarla lista. |
| Dueño del taller | Controlar el volumen mensual de trabajo y detectar cuellos de botella en los tiempos. | Hacer todo lo que hace un mecánico, gestionar horarios y bajas de los dos mecánicos, y consultar el panel de métricas mensuales y tiempos de reparación. |

### Procesos
1. El cliente elige el tipo de servicio (revisión o reparación), selecciona un día y franja libre, describe el problema y adjunta fotos de la avería.
2. El sistema valida los datos, comprueba que haya hueco para alguno de los dos mecánicos y crea la cita en estado solicitada.
3. Un mecánico revisa la cita y las fotos, estima mano de obra y piezas, y envía un presupuesto al cliente (o solicita ver la bici en persona si las fotos no bastan).
4. El cliente recibe aviso por correo, consulta el presupuesto en la web y decide si lo acepta o lo rechaza.
5. Cuando el cliente entrega la bicicleta en el taller, el mecánico marca la orden como recibida y queda registrada la hora exacta de entrada.
6. Al empezar el trabajo, el mecánico pasa la orden a en reparación; al terminarlo, la marca como lista y el sistema envía un aviso automático al cliente.
7. Cuando el cliente recoge la bicicleta, el mecánico cierra la orden como entregada y el sistema consolida los tiempos reales para las estadísticas mensuales del dueño.

```mermaid
flowchart TD
  %% diagrama: actividad
  subgraph cli[Cliente]
    inicio((Inicio)) --> pedir[Pide cita y sube fotos]
    ver_pres[Revisa el presupuesto] --> decide{Acepta?}
    decide -- Si --> acepta[Acepta presupuesto y lleva la bici]
    decide -- No --> rechaza[Rechaza presupuesto]
    recoge[Recoge la bici] --> fin((Fin))
  end
  subgraph sis[Sistema]
    pedir --> hueco{Hay hueco?}
    hueco -- No --> aviso_hueco[Propone otra franja]
    aviso_hueco --> pedir
    hueco -- Si --> guarda[Crea orden solicitada]
    envia[Envía aviso de presupuesto] --> ver_pres
    rechaza --> cancela[Cierra orden rechazada]
    cancela --> fin
    avisa_lista[Envía aviso de bici lista] --> recoge
  end
  subgraph mec[Mecanico]
    guarda --> valora[Revisa fotos y redacta presupuesto]
    valora --> envia
    acepta --> recibe[Marca orden como recibida]
    recibe --> repara[Marca orden en reparacion]
    repara --> termina[Marca orden como lista]
    termina --> avisa_lista
  end
```

### Reglas de negocio
- RN-01: El taller cuenta con dos mecánicos activos; en una misma franja horaria no pueden confirmarse más citas simultáneas que mecánicos disponibles.
- RN-02: Una cita debe solicitarse para una fecha y hora futura dentro del horario laboral configurado del taller.
- RN-03: Cada solicitud admite hasta cinco fotos en formato JPG, PNG o WebP con un tamaño máximo de 5 MB por archivo.
- RN-04: Ninguna orden pasa a en reparación sin un presupuesto aceptado por el cliente, salvo que el cliente apruebe en persona una revisión de tarifa fija.
- RN-05: Las transiciones de estado en taller siguen el orden estricto recibida, en reparación, lista y entregada; el sistema guarda fecha y hora en UTC de cada cambio.
- RN-06: Cada cliente solo puede ver y gestionar sus propias citas, fotos y presupuestos; nunca los de otro cliente.
- RN-07: El tiempo de reparación medido en las estadísticas del dueño se calcula desde la marca de recibida hasta la marca de lista, y el tiempo activo de trabajo desde en reparación hasta lista.
- RN-08: Una reparación cuenta en el total mensual del dueño en el mes en que pasa a estado lista (o entregada si se cierra directamente).

### Casos límite
- CL-01: Dos clientes intentan reservar la última franja libre al mismo tiempo → el sistema bloquea la franja con transacción en base de datos, confirma solo la primera petición y muestra al segundo cliente las franjas libres más cercanas.
- CL-02: El cliente sube un archivo dañado, un vídeo o una imagen de 20 MB → el servidor rechaza la subida validando firma binaria y tamaño antes de guardarlo y explica el límite permitido.
- CL-03: El cliente hace doble clic al enviar la cita o al aceptar el presupuesto → el botón se desactiva al primer envío y el servidor usa clave de idempotencia para evitar duplicados.
- CL-04: El cliente no trae la bicicleta el día de la cita → el mecánico puede marcarla como no presentado y liberar el hueco del día sin sumar esa cita a las reparaciones completadas.
- CL-05: Al desmontar la bicicleta aparece una avería oculta que encarece la reparación → el mecánico emite una revisión de presupuesto; el trabajo queda en pausa hasta que el cliente acepte el nuevo importe.
- CL-06: El cliente pierde la conexión mientras rellena el formulario o sube fotos → el formulario conserva los campos escritos en el navegador y permite reintentar la subida sin perder el texto.
- CL-07: Uno de los dos mecánicos causa baja o vacaciones → el dueño bloquea su calendario y la agenda reduce automáticamente la capacidad a una cita por franja sin cancelar las ya recibidas.

### Glosario (lenguaje ubicuo)
| Término | Significado para el cliente |
|---|---|
| Cita | Reserva de día y franja horaria para llevar la bicicleta al taller. |
| Orden de reparación | Ficha única que agrupa la cita, las fotos, el presupuesto y el historial de estados de una bicicleta. |
| Revisión | Puesta a punto general (frenos, cambios, presión y engrase) sin avería concreta. |
| Reparación | Intervención sobre una avería o pieza concreta descrita por el cliente. |
| Presupuesto | Desglose orientativo de mano de obra y piezas que el cliente debe aceptar antes de reparar. |
| Recibida | La bicicleta ya está físicamente en el taller a la espera de entrar al potro. |
| En reparación | Un mecánico está trabajando activamente sobre la bicicleta. |
| Lista | La reparación ha terminado y el cliente ya puede pasar a recoger su bicicleta. |

## 3. Requisitos

| Id | Requisito | Prioridad | Escenario (Gherkin) |
|---|---|---|---|
| RF-01 | El cliente solicita cita de revisión o reparación eligiendo día y franja disponible. | Debe | Dado un horario con huecos, cuando el cliente envía la cita, entonces se crea en estado solicitada y ocupa una plaza. |
| RF-02 | El cliente adjunta hasta cinco fotos de la avería al crear la cita. | Debe | Dado un archivo JPG de 2 MB, cuando el cliente lo sube en la solicitud, entonces queda vinculado a su orden. |
| RF-03 | El mecánico consulta las citas entrantes con sus fotos y redacta un presupuesto desglosado. | Debe | Dada una orden solicitada, cuando el mecánico guarda el presupuesto, entonces la orden pasa a presupuestada y avisa al cliente. |
| RF-04 | El cliente revisa el presupuesto y lo acepta o rechaza desde la web. | Debe | Dado un presupuesto pendiente, cuando el cliente pulsa aceptar, entonces queda registrada su aprobación con fecha y hora. |
| RF-05 | El mecánico actualiza el estado de la bicicleta: recibida, en reparación, lista y entregada. | Debe | Dada una orden recibida, cuando el mecánico la marca lista, entonces cambia el estado y se envía aviso al cliente. |
| RF-06 | El cliente consulta en tiempo real el estado actual y el historial de su bicicleta. | Debe | Dado un cliente autenticado, cuando abre su orden, entonces ve el estado actual y las horas de cada paso. |
| RF-07 | El dueño consulta un panel con el total de reparaciones por mes y el tiempo medio de resolución. | Debe | Dado un mes con órdenes completadas, cuando el dueño abre el panel, entonces ve el recuento mensual y la duración media. |
| RF-08 | El dueño configura el horario del taller y los días no disponibles de cada mecánico. | Debería | Dado un día de baja de un mecánico, cuando el dueño lo bloquea, entonces la agenda solo ofrece una plaza por franja. |
| RF-09 | El mecánico puede emitir un presupuesto revisado si detecta una avería adicional en taller. | Debería | Dada una orden en reparación, cuando se emite revisión de presupuesto, entonces se pide nueva aceptación al cliente. |
| RF-10 | El sistema envía avisos automáticos por correo al crear cita, recibir presupuesto y quedar lista la bici. | Debe | Dado un cambio a estado lista, cuando se guarda en base de datos, entonces se despacha un correo al cliente. |

**No funcionales (medibles):**

| Id | Requisito | Umbral |
|---|---|---|
| RNF-01 | Tiempo de respuesta de pantallas y consultas de estado en condiciones normales. | Percentil 95 menor o igual a 400 ms. |
| RNF-02 | Disponibilidad de la web en horario comercial y fuera de horario para reservas. | Al menos 99,5 % mensual. |
| RNF-03 | Seguridad en subida de fotos y control de acceso entre clientes. | Validación de tipo binario, tamaño máximo 5 MB y pruebas automáticas sin fugas entre usuarios. |
| RNF-04 | Uso fluido desde teléfono móvil para subir fotos de la avería al momento. | Usable en pantallas de 375 px de ancho sin desplazamiento horizontal. |
| RNF-05 | Copias de seguridad de la base de datos y recuperación ante fallos. | Copia diaria automática con retención de 30 días y restauración probada en menos de 30 minutos. |
| RNF-06 | Cumplimiento de protección de datos (RGPD) y cifrado en tránsito. | HTTPS obligatorio, contraseñas con Argon2 y borrado de fotos tras el plazo legal. |

## 4. Recomendación de stack

| Pieza | Elección | Por qué | Descartado |
|---|---|---|---|
| Interfaz | HTML semántico, CSS moderno y JavaScript con plantillas servidas por el servidor (o React ligero solo en el panel) | Carga rápida en móvil, cero complejidad innecesaria para formularios y estados, y mantenimiento sencillo por una sola persona. | SPA compleja con Next.js o Angular: sobredimensionada para un taller de dos mecánicos y duplica validaciones. |
| Servidor / lógica | Python 3.12 con FastAPI y Pydantic | Tipado estricto, validación automática de entradas, excelente ecosistema de pruebas y alineado con el estándar de construcción de Nova. | Microservicios en Node o Go: añaden latencia de red, despliegue múltiple y coste de mantenimiento sin beneficio real. |
| Base de datos | PostgreSQL 16 | Transacciones ACID para evitar dobles reservas en la misma franja, integridad referencial estricta y consultas analíticas limpias por mes. | MongoDB o SQLite en producción: MongoDB complica relaciones de citas y presupuestos; SQLite limita bloqueos concurrentes y copias gestionadas. |
| Almacenamiento de fotos | Almacenamiento de objetos compatible con S3 en región UE (por ejemplo, Cloudflare R2 o Hetzner Object Storage) | Evita llenar el disco del servidor web, sirve miniaturas rápido y permite enlaces firmados privados para cada cliente. | Guardar imágenes en base de datos (BLOB) o disco local sin respaldo: encarece copias y complica migraciones. |
| Alojamiento y correo | Servidor VPS en la Unión Europea (Hetzner o Scaleway) con Docker, Caddy (HTTPS automático) y proveedor SMTP europeo | Coste mensual muy bajo, control total del entorno, cumplimiento directo de residencia de datos en la UE y despliegue reproducible. | Clúster Kubernetes en AWS o GCP: coste fijo y carga operativa desproporcionados para el tráfico del taller. |

## 5. Arquitectura

**Estilo:** monolito modular · **Por qué:** un taller de dos mecánicos necesita simplicidad operativa, transacciones seguras en una sola base de datos y despliegues rápidos. Dividir el código en módulos de dominio (`citas`, `presupuestos`, `taller`, `analitica`, `usuarios`) con fronteras verificadas evita el desorden sin pagar el coste de red de los microservicios.

```mermaid
C4Context
  %% diagrama: c4_contexto
  title Contexto del sistema · Taller Bici Rapida
  Person(cliente, "Cliente", "Pide cita, sube fotos, acepta presupuesto y sigue su bici")
  Person(mecanico, "Mecanico", "Revisa fotos, presupuesta y actualiza estados en taller")
  Person(dueno, "Dueno del taller", "Supervisa agenda y consulta metricas mensuales")
  System(web_taller, "Web Taller Bici Rapida", "Gestiona citas, fotos, presupuestos, estados y metricas")
  System_Ext(smtp, "Servicio de correo SMTP", "Envia confirmaciones, presupuestos y avisos de bici lista")
  System_Ext(s3, "Almacenamiento de objetos UE", "Guarda de forma privada las fotos de averias")
  Rel(cliente, web_taller, "Solicita citas y consulta estado", "HTTPS")
  Rel(mecanico, web_taller, "Gestiona ordenes y presupuestos", "HTTPS")
  Rel(dueno, web_taller, "Consulta metricas y horarios", "HTTPS")
  Rel(web_taller, smtp, "Envia notificaciones", "SMTPS / API")
  Rel(web_taller, s3, "Sube y lee fotos firmadas", "HTTPS")
```

```mermaid
C4Container
  %% diagrama: c4_contenedores
  title Contenedores · Taller Bici Rapida
  Person(cliente, "Cliente")
  Person(personal, "Mecanico y Dueno")
  System_Boundary(taller, "Taller Bici Rapida") {
    Container(proxy, "Proxy inverso", "Caddy", "Termina HTTPS, cabeceras de seguridad y limite de tasa")
    Container(app, "Aplicacion Web y API", "Python / FastAPI", "Monolito modular: citas, presupuestos, taller y analitica")
    ContainerDb(bd, "Base de datos relacional", "PostgreSQL 16", "Usuarios, citas, presupuestos, historial de estados y horarios")
    Container(bi, "Capa analitica", "DuckDB + Metabase", "Vistas mensuales de reparaciones y tiempos para el dueno")
  }
  System_Ext(s3, "Almacenamiento S3 UE", "Fotos de averias")
  System_Ext(smtp, "Proveedor SMTP UE", "Correos automaticos")
  Rel(cliente, proxy, "Navega desde movil o PC", "HTTPS")
  Rel(personal, proxy, "Gestiona taller y metricas", "HTTPS")
  Rel(proxy, app, "Reenvia peticiones", "HTTP interno")
  Rel(app, bd, "Lee y escribe datos", "SQL / TLS")
  Rel(app, s3, "Guarda fotos y firma URLs", "HTTPS")
  Rel(app, smtp, "Despacha avisos", "HTTPS / SMTPS")
  Rel(bi, bd, "Sincronizacion nocturna solo lectura", "SQL")
```

## 6. Modelo de datos

Convenciones del modelo: identificador entero autoincremental (`id`) en todas las tablas, marcas temporales `created_at` y `updated_at` en UTC, índice explícito en cada clave foránea (`FK`) y borrado lógico o anonimización controlada para no distorsionar las métricas históricas.

```mermaid
erDiagram
  %% diagrama: er
  USUARIO ||--o{ BICICLETA : posee
  USUARIO ||--o{ ORDEN_REPARACION : solicita
  USUARIO ||--o{ ORDEN_REPARACION : atiende
  BICICLETA ||--o{ ORDEN_REPARACION : entra_en
  ORDEN_REPARACION ||--o{ FOTO_AVERIA : incluye
  ORDEN_REPARACION ||--o{ PRESUPUESTO : tiene
  ORDEN_REPARACION ||--o{ HISTORIAL_ESTADO : registra
  USUARIO ||--o{ BLOQUEO_AGENDA : tiene

  USUARIO {
    int id PK
    string nombre "dato personal"
    string email UK "dato personal"
    string telefono "dato personal"
    string password_hash
    string rol "cliente|mecanico|dueno"
    boolean activo
    datetime created_at
    datetime updated_at
  }

  BICICLETA {
    int id PK
    int cliente_id FK
    string marca_modelo
    string tipo_bici
    string color
    datetime created_at
    datetime updated_at
  }

  ORDEN_REPARACION {
    int id PK
    string codigo_seguimiento UK
    int cliente_id FK
    int bicicleta_id FK
    int mecanico_id FK
    string tipo_servicio "revision|reparacion"
    string descripcion_averia
    datetime cita_inicio
    datetime cita_fin
    string estado_actual "solicitada|presupuestada|recibida|en_reparacion|lista|entregada|cancelada"
    datetime recibida_at
    datetime inicio_reparacion_at
    datetime lista_at
    datetime entregada_at
    datetime created_at
    datetime updated_at
  }

  FOTO_AVERIA {
    int id PK
    int orden_id FK
    string ruta_objeto
    string mime_type
    int tamano_bytes
    datetime created_at
  }

  PRESUPUESTO {
    int id PK
    int orden_id FK
    int version
    decimal importe_mano_obra
    decimal importe_piezas
    decimal importe_total
    string detalle_trabajos
    string estado "enviado|aceptado|rechazado|caducado"
    datetime respondido_at
    datetime created_at
    datetime updated_at
  }

  HISTORIAL_ESTADO {
    int id PK
    int orden_id FK
    int usuario_id FK
    string estado_anterior
    string estado_nuevo
    string nota_interna
    datetime created_at
  }

  BLOQUEO_AGENDA {
    int id PK
    int mecanico_id FK
    datetime inicio
    datetime fin
    string motivo
    datetime created_at
  }
```

- **Datos personales:** `nombre`, `email` y `telefono` en `USUARIO`, más las imágenes en `FOTO_AVERIA` (sin metadatos EXIF, que se borran al subirlas). La base jurídica es la ejecución del contrato de servicio (art. 6.1.b RGPD) y la obligación legal del histórico de trabajos. Las fotos se borran automáticamente a los 90 días de entregar la bicicleta. Los datos de contacto se conservan durante la relación activa y el plazo legal de garantía o prescripción fiscal; después se anonimizan y solo quedan las métricas agregadas.

## 7. Diagramas UML

### Casos de uso
```mermaid
flowchart LR
  %% diagrama: casos_uso
  cliente[/Cliente/]
  mecanico[/Mecanico/]
  dueno[/Dueno/]

  subgraph sistema[Web Taller Bici Rapida]
    cu1([Pedir cita y subir fotos])
    cu2([Aceptar o rechazar presupuesto])
    cu3([Consultar estado de la bici])
    cu4([Redactar presupuesto])
    cu5([Actualizar estado de orden])
    cu6([Ver metricas mensuales y tiempos])
    cu7([Configurar horarios y bajas])
  end

  cliente --> cu1
  cliente --> cu2
  cliente --> cu3
  mecanico --> cu4
  mecanico --> cu5
  dueno --> cu4
  dueno --> cu5
  dueno --> cu6
  dueno --> cu7
```

### Clases (dominio)
```mermaid
classDiagram
  %% diagrama: clases
  class Usuario {
    +int id
    +string nombre
    +string email
    +string rol
    +puedeGestionarTaller() bool
  }
  class OrdenReparacion {
    <<Raiz de agregado>>
    +int id
    +string codigoSeguimiento
    +string tipoServicio
    +string estadoActual
    +datetime recibidaAt
    +datetime listaAt
    +adjuntarFoto(foto)
    +emitirPresupuesto(presupuesto)
    +avanzarEstado(nuevoEstado, actor)
    +calcularTiempoResolucionHoras() float
  }
  class FotoAveria {
    +int id
    +string rutaObjeto
    +string mimeType
    +int tamanoBytes
  }
  class Presupuesto {
    +int id
    +int version
    +decimal importeTotal
    +string estado
    +aceptar()
    +rechazar()
  }
  class HistorialEstado {
    +int id
    +string estadoAnterior
    +string estadoNuevo
    +datetime createdAt
  }
  Usuario "1" --> "*" OrdenReparacion : solicita
  OrdenReparacion "1" *-- "0..5" FotoAveria : contiene
  OrdenReparacion "1" *-- "0..*" Presupuesto : versiona
  OrdenReparacion "1" *-- "1..*" HistorialEstado : audita
```

### Secuencia
```mermaid
sequenceDiagram
  %% diagrama: secuencia
  actor C as Cliente
  participant W as Web
  participant A as API FastAPI
  participant S3 as Storage S3
  participant BD as PostgreSQL
  participant M as Correo SMTP

  C->>W: Selecciona franja y adjunta fotos
  W->>A: POST /citas (datos + fotos)
  A->>A: Valida formato binario, tamano y borra EXIF
  A->>BD: Verifica capacidad de los 2 mecanicos
  BD-->>A: Franja libre confirmada
  A->>S3: Sube fotos con nombre aleatorio
  S3-->>A: Claves de objeto
  A->>BD: INSERT orden_reparacion + fotos + historial
  BD-->>A: Orden creada (id y codigo)
  A->>M: Envia confirmacion de cita
  A-->>W: 201 Creado con codigo de seguimiento
  W-->>C: Muestra cita confirmada
```

### Estados
```mermaid
stateDiagram-v2
  %% diagrama: estados
  [*] --> Solicitada : cliente pide cita
  Solicitada --> Presupuestada : mecanico envia presupuesto
  Solicitada --> Cancelada : cliente cancela o no acude
  Presupuestada --> Recibida : cliente acepta y entrega bici
  Presupuestada --> Rechazada : cliente rechaza presupuesto
  Recibida --> EnReparacion : mecanico inicia trabajo
  EnReparacion --> Lista : mecanico finaliza reparacion
  Lista --> Entregada : cliente recoge bici
  Entregada --> [*]
  Cancelada --> [*]
  Rechazada --> [*]
```

### Despliegue
```mermaid
flowchart LR
  %% diagrama: despliegue
  nav[Navegador movil o PC]
  subgraph vps[VPS Union Europea]
    caddy[Caddy HTTPS]
    app[Contenedor FastAPI]
    meta[Metabase + DuckDB]
  end
  subgraph gestionado[Servicios gestionados UE]
    pg[(PostgreSQL 16)]
    s3[(Almacenamiento S3)]
    smtp[Servidor SMTP]
  end
  nav -->|HTTPS| caddy
  caddy -->|HTTP local| app
  app -->|TLS| pg
  app -->|HTTPS firmado| s3
  app -->|SMTPS| smtp
  meta -->|Lectura programada| pg
```

## 8. Arquitectura de data analytics y privacidad

- **Qué preguntas de negocio responde:** cuántas reparaciones y revisiones se completan cada mes y cuánto tarda de media una bici desde que entra hasta que está lista. También muestra qué parte del tiempo es espera frente a trabajo activo, qué porcentaje de presupuestos se aceptan y qué días tienen más carga.
- **Qué datos se recogen y de dónde:** marcas de tiempo de cambio de estado (`recibida_at`, `inicio_reparacion_at`, `lista_at`, `entregada_at`), tipo de servicio, importe aceptado y estado final desde la base de datos operativa (`PostgreSQL`), más visitas agregadas sin cookies desde analítica web ligera.
- **Dónde se guardan y cómo llegan (OLTP / réplica / almacén, ETL o ELT):** la operativa diaria vive en `PostgreSQL` (OLTP). Para evitar sobrecargar la operativa con informes históricos, una tarea nocturna extrae los registros agregados y sin datos personales hacia un fichero `DuckDB` (ELT ligero), que alimenta el cuadro de mando en `Metabase`. El panel básico del mes en curso también puede leer una vista SQL ligera directa.
- **Herramientas:** `DuckDB` para consultas analíticas rápidas en disco, `Metabase` autohospedado para los gráficos del dueño y `Umami` (o `Plausible` autohospedado) para tráfico web sin cookies de seguimiento.

| KPI | Fórmula | Fuente | Frecuencia | Responsable |
|---|---|---|---|---|
| Reparaciones completadas al mes | Conteo de órdenes que pasan a estado lista en el mes natural | `orden_reparacion` (`lista_at`) | Mensual y acumulada diaria | Dueño del taller |
| Tiempo medio de resolución | Promedio de (`lista_at` − `recibida_at`) en horas laborables | `orden_reparacion` | Semanal y mensual | Dueño del taller |
| Tiempo medio en potro | Promedio de (`lista_at` − `inicio_reparacion_at`) en horas | `orden_reparacion` | Mensual | Dueño del taller |
| Tasa de aceptación de presupuestos | (Presupuestos aceptados / presupuestos respondidos) × 100 | `presupuesto` | Mensual | Dueño del taller |
| Tasa de ausencias a cita | (Citas no presentadas / citas confirmadas) × 100 | `orden_reparacion` | Mensual | Dueño del taller |
| Ocupación semanal de agenda | (Franjas reservadas / franjas totales de los dos mecánicos) × 100 | `orden_reparacion` y `bloqueo_agenda` | Semanal | Dueño del taller |

- **RGPD:** la base jurídica es la ejecución del contrato de reparación (art. 6.1.b RGPD). Se usa analítica web sin cookies de rastreo, por lo que solo se emplean cookies técnicas estrictamente necesarias de sesión (exentas de banner invasivo, pero descritas en la política de privacidad). Minimización: solo se piden nombre, correo y teléfono para avisos. Las fotos se limpian de metadatos EXIF al subirse y se eliminan automáticamente a los 90 días de la entrega. El taller mantendrá un registro interno sencillo de actividades de tratamiento (citas y comunicaciones de taller).
- **EIPD y transferencias fuera de la UE:** no se requiere Evaluación de Impacto (EIPD) obligatoria porque no hay tratamiento a gran escala, perfilado automatizado ni datos de categorías especiales. Todos los proveedores recomendados (servidor VPS, base de datos, almacenamiento S3 y correo) operan en centros de datos dentro de la Unión Europea para evitar transferencias internacionales fuera del Espacio Económico Europeo.
- **Cuadro de mando:** un panel principal exclusivo para el dueño con seis métricas clave. Muestra el total de reparaciones del mes frente al anterior, la evolución de los últimos doce meses y el tiempo medio desde recepción hasta bici lista. También desglosa el reparto entre espera y trabajo activo, la tasa de aceptación de presupuestos y la proporción entre revisiones y reparaciones.

## 9. Riesgos

| Id | Riesgo | Probabilidad | Impacto | Puntuación | Mitigación |
|---|---|---|---|---|---|
| R-01 | Sobrerreserva de citas si dos clientes reservan la última plaza al mismo tiempo | 3 | 4 | 12 | Bloqueo transaccional en PostgreSQL al confirmar franja y pruebas automáticas de concurrencia. |
| R-02 | Subida de archivos maliciosos o fotos muy pesadas desde el móvil | 3 | 4 | 12 | Validar firma binaria real, recodificar imagen eliminando EXIF, limitar a 5 MB y guardar fuera del directorio público. |
| R-03 | Acceso indebido de un cliente a fotos o presupuestos de otro cliente (IDOR) | 2 | 5 | 10 | Comprobar propiedad en servidor en cada petición, usar URLs firmadas temporales y ejecutar pruebas automáticas de permisos A/B. |
| R-04 | Fotos insuficientes para presupuestar sin ver la bicicleta físicamente | 4 | 3 | 12 | Permitir presupuesto "sujeto a revisión presencial" y botón de revisión de presupuesto en taller. |
| R-05 | Los mecánicos olvidan pulsar el cambio de estado y distorsionan los tiempos reales | 4 | 3 | 12 | Interfaz de un solo toque pensada para móvil o tableta en el banco de trabajo, con lista ordenada por urgencia. |
| R-06 | Correos de aviso marcados como spam y clientes que no se enteran de que su bici está lista | 3 | 3 | 9 | Configurar registros SPF, DKIM y DMARC en el dominio del taller y ofrecer consulta directa por enlace web. |
| R-07 | Pérdida de datos por fallo del servidor | 2 | 5 | 10 | Copias diarias cifradas en almacenamiento externo UE y prueba periódica de restauración. |

## 10. Estimación

| Tarea | Optimista | Probable | Pesimista | Esperado (E) |
|---|---|---|---|---|
| Diseño de interfaz móvil y panel del taller | 12 h | 16 h | 24 h | 16,7 h |
| Modelo de datos, migraciones y acceso por roles | 8 h | 12 h | 18 h | 12,3 h |
| Agenda de citas (dos mecánicos) y subida segura de fotos | 10 h | 14 h | 22 h | 14,7 h |
| Presupuestos (envío, aceptación, revisión) y seguimiento de estado | 12 h | 16 h | 24 h | 16,7 h |
| Panel del dueño y capa de métricas mensuales y tiempos | 8 h | 12 h | 18 h | 12,3 h |
| Avisos automáticos por correo y cumplimiento RGPD | 6 h | 10 h | 16 h | 10,3 h |
| Pruebas automáticas (permisos y flujo completo) y despliegue | 10 h | 14 h | 22 h | 14,7 h |

- **Contingencia:** 15 % (14,7 h) por los riesgos de concurrencia en agenda, subida de archivos y adaptación del flujo real de taller · **Total esperado:** 97,7 h base + 14,7 h de contingencia = 112,4 h (aproximadamente 112 horas).

## 11. Decisiones abiertas y validación

- ¿El cliente debe crear cuenta con contraseña para pedir cita o prefiere entrar sin registro mediante un enlace privado enviado por correo?
- ¿Qué duración tiene cada franja de cita y cuál es el horario de apertura del taller (lunes a viernes, sábados)?
- ¿El presupuesto debe caducar automáticamente si el cliente no responde en un plazo concreto (por ejemplo, 7 días)?
- ¿El tiempo medio de reparación para el dueño se mide en horas de reloj natural o solo contando horas de apertura del taller?
- ¿Se desea incluir en una segunda fase avisos por WhatsApp o pago por adelantado de piezas caras?

**Validación:** pendiente. El usuario lo valida escribiendo en el chat «apruebo el anteproyecto».
