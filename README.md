# Nova Agent

**Agente de ingeniería de software para Google Antigravity, con reglas que se cumplen por código, memoria local y 171 skills.**

[![Versión](https://img.shields.io/badge/versión-3.4.2-blueviolet.svg)](https://github.com/Luaz2021/Nova-Agent-Core-Demo/releases/latest)
[![Licencia](https://img.shields.io/badge/licencia-MIT-blue.svg)](LICENSE)
[![Plataformas](https://img.shields.io/badge/plataformas-Windows%20%7C%20macOS%20%7C%20Linux-success.svg)](#qué-funciona-en-cada-sistema)
[![Runtime](https://img.shields.io/badge/runtime-Google%20Antigravity-orange.svg)](https://antigravity.google)

Nova convierte Google Antigravity en un compañero de ingeniería con criterio: planifica antes de escribir, prueba antes de dar algo por terminado, cuida tu cupo de modelos y no puede saltarse sus propias reglas, porque las hace cumplir un hook local que el modelo no controla.

Está pensada sobre todo para quien **no domina todavía la IA**: Nova pone el método, los frenos y las herramientas; tú pones el encargo.

Creada por **Saúl Alexander Martínez Rivas** ([@Luaz2021](https://github.com/Luaz2021)).

---

## Índice

1. [Qué hace Nova](#qué-hace-nova)
2. [Cómo trabaja](#cómo-trabaja)
3. [Instalación](#instalación)
4. [Actualizar y reparar](#actualizar-y-reparar)
5. [Qué funciona en cada sistema](#qué-funciona-en-cada-sistema)
6. [Herramientas principales](#herramientas-principales)
7. [Skills](#skills)
8. [Voz](#voz)
9. [Seguridad](#seguridad)
10. [Historial de versiones](#historial-de-versiones)
11. [Contacto con el creador](#contacto-con-el-creador)
12. [Licencia y créditos](#licencia-y-créditos)

---

## Qué hace Nova

| Necesitas | Nova lo resuelve con |
| :--- | :--- |
| Código limpio sin experimentos en tu rama | Planificación previa, pruebas antes de tocar producción y KISS estricto |
| No quemar el cupo de Antigravity | Elige el modelo adecuado para cada tarea y avisa antes de agotar la bolsa |
| Que no borre ni rompa lo que no debe | Hooks locales que bloquean o preguntan ante lo peligroso, en todos los modos |
| Webs con personalidad, no "cara de IA" | Cerebro de diseño: entrevista, ADN de marca, composición y un detector de "cara de IA" |
| Proyectos grandes sin perder el hilo | Nova Director: planos con los modelos fuertes y construcción por fases verificadas |
| Documentos formales | Motor de redacción: presupuestos, informes, APA 7, tesis, Word, PDF y Excel |
| Trabajo para clientes o empresa | Organización profesional: specs, ADR, despliegue, costes, incidentes y freno de rama |
| La misma Nova en varios equipos | Nova Sync por tu propio Google Drive |

---

## Cómo trabaja

Nova sigue una regla sencilla: **lo pesado y lo privado se hace en tu equipo; la nube dirige y decide**. Cada mensaje y cada herramienta pasan antes por los hooks.

```mermaid
flowchart TD
    U([Tú, en Antigravity]) --> T[Hook de turno<br>tipo de proyecto · permisos · avisos]
    T --> B[Modelo base<br>Gemini 4 Hydrogen]
    B -->|cada herramienta| H{Hook guardián<br>zona blindada · claves · rama asignada · gasto}
    H -->|bloquea o pregunta| U
    H -->|permitido| D{Qué hay que hacer}
    D --> W[Cerebro de diseño · Clonador]
    D --> P[Nova Director]
    D --> R[Redacción formal]
    D --> L[Tareas locales y privadas<br>IA local opcional]
    B -->|no sale tras 2 intentos| A[Asesor y consultas<br>modelos fuertes]
    A --> C[Claude<br>última instancia]
```

### Modelos y cupo

| Papel | Modelo | Coste relativo |
| :--- | :--- | :--- |
| Base: dirige, escribe código, revisa capturas | **Gemini 4 Hydrogen** | ×1 |
| Diseño de arquitectura, planos del Director, casos difíciles | **Gemini 4 Carbon / Neon** | ×4, solo cuando hace falta |
| Última instancia tras fallos repetidos | **Claude Sonnet / Opus** | Sonnet ×4 · Opus ×10 |
| Tareas locales y privadas (resumir, clasificar, describir fotos) | **IA local opcional** (Ollama) | 0 tokens de nube |

**Cupo:** en Antigravity el uso va por familias, cada una en **su propia bolsa**: todos los Gemini comparten una y todos los Claude otra. `nova_core/nova_cupo.py` calcula cuánto gasta cada modelo y avisa antes de agotar la bolsa.

### Los hooks

| Hook | Qué vigila |
| :--- | :--- |
| `nova_core/nova_hook.py` (antes de cada herramienta) | Zona blindada (sus propias reglas, configuración y copias), claves y secretos, borrados, rama asignada en proyectos de trabajo, gasto |
| `nova_core/nova_hook_turno.py` (cada mensaje) | Tipo de proyecto, permisos explícitos del usuario, lecciones pendientes, avisos de contexto |

Nova trabaja en tres modos: **charla** (pregunta antes de escribir fuera de su zona), **encargo** (trabaja sola en su zona) y **total**. La zona blindada no se toca en ningún modo.

---

## Instalación

> [!TIP]
> **Primero instala Google Antigravity** desde [antigravity.google](https://antigravity.google/), ábrelo una vez, inicia sesión y ciérralo. Nova no instala Antigravity por ti.

**Requisitos:** Python 3.10 o superior para lanzar el instalador, y git. Nova monta después **su propio Python** (`~/.gemini/nova_env`) sin tocar el tuyo. La IA local y el pack de voz son opcionales; el instalador solo los ofrece si tu equipo puede.

**Windows (PowerShell):**
```powershell
irm https://raw.githubusercontent.com/Luaz2021/Nova-Agent-Core-Demo/main/instalar_nova.bat -OutFile $env:TEMP\instalar_nova.bat; & $env:TEMP\instalar_nova.bat
```
También puedes descargar el ZIP de la [última versión](https://github.com/Luaz2021/Nova-Agent-Core-Demo/releases/latest) y abrir `instalar_nova.bat`.

**macOS y Linux:**
```bash
curl -fsSL https://raw.githubusercontent.com/Luaz2021/Nova-Agent-Core-Demo/main/instalar_nova.sh | bash
```

El instalador te pregunta tu nombre y tu perfil, analiza tu equipo, monta el Python de Nova con sus librerías, registra los hooks y **al terminar te dice si todo quedó bien**. Si algo falla, te da la orden para repararlo.

> [!IMPORTANT]
> Después de instalar, **abre Antigravity desde su acceso directo**: así arrancan solos el guardián de tokens, el puente de adjuntos y la aduana de claves. **Nunca pegues claves de API en el chat**: usa `nova_claves.py`.

> [!NOTE]
> El instalador con **firma digital** (comprobación de que la versión es la oficial antes de ejecutar nada) llega en la v3.5. Hasta entonces, instala solo desde este repositorio.

---

## Actualizar y reparar

| Frase en el chat | Qué hace |
| :--- | :--- |
| *"Nova, busca actualizaciones"* · `/actualizar-nova` | Baja solo los archivos que cambiaron, verificados uno a uno con SHA-256, y guarda una copia antes. Nunca toca tu memoria, tu perfil ni tus claves. |
| *"Nova, revísate"* | **Nova Doctor:** revisa y repara carpetas, skills, hooks, el Python de Nova y sus librerías (si una pide compilar, busca una versión ya compilada). |
| *"Nova, repárate"* · `/reparar` | **Nova Reparar:** coteja tu instalación con este repositorio, pasa el Doctor y comprueba que los servicios arrancan. Hasta 3 rondas. Si queda algo, deja un informe sin datos personales. |

Lo que se aparta va siempre a `~/.gemini/antigravity/backups/`. Después de actualizar, **cierra y abre Antigravity** para activar los hooks.

---

## Qué funciona en cada sistema

| Función | Windows | macOS | Linux |
| :--- | :---: | :---: | :---: |
| Reglas, skills, memoria y hooks | ✅ | ✅ | ✅ |
| Documentos, webs, clonador, IA local | ✅ | ✅ | ✅ |
| Nova Doctor y actualizaciones | ✅ | ✅ | ✅ |
| Nova Reparar | ✅ | Sin probar | Sin probar |
| Nova Director, carriles, frenos y modos | ✅ | ✅ | ✅ |
| Organización profesional y freno de rama | ✅ | ✅ | ✅ |
| Cerebro de diseño y detector de "cara de IA" | ✅ | Sin probar | Sin probar |
| Nova Sync | ✅ automático | ✅ con frases | Con rclone |
| Extensión de navegador (Chromium) | ✅ | ✅ | ✅ |
| Voz del sistema en avisos | ✅ | ✅ `say` | ✅ `spd-say` |
| Pack de voz local (Ayla y Marina) | ✅ GPU NVIDIA | Chip Apple (experimental) | ✅ GPU NVIDIA |
| Voz manos libres y aduana de adjuntos | ✅ | — | — |
| Servicios de fondo (guardián de sesión) | ✅ | Próximamente | Próximamente |

---

## Herramientas principales

| Herramienta | Para qué | Cómo se usa |
| :--- | :--- | :--- |
| **Cerebro de diseño** (`herramientas/diseno/`) | Webs con identidad propia: entrevista, ADN, composición, banco de medios y detector de "cara de IA" | *"Quiero una web para mi heladería"* |
| **Nova Director** (`herramientas/director/`) | Proyectos grandes por fases, con planos e inspección de los modelos fuertes | *"/director hazme una app de..."* (necesita la CLI `agy`) |
| **Clonador** (`clonador/`) | Rehace en local una web de referencia **propia o con permiso** y mide el parecido | `clonador/motor/clonar.py <url>` |
| **Motor de redacción** (`nova_core/redactar.py`) | Presupuestos, informes, APA 7, tesis y documentación de software en PDF, Word y Excel | `redactar.py tipos` |
| **Organización profesional** (skill `estructura-proyectos`) | Proyectos de cliente o trabajo: `AGENTS.md`, specs, ADR, despliegue, costes e incidentes | *"Modo encargo [cliente]: ..."* |
| **Radiografía de proyectos** (`herramientas/codebase_memory/`) | Entender un proyecto grande: piezas, dependencias, código muerto, impacto de un cambio | *"Desglosa este proyecto"* |
| **Revisión visual** (`herramientas/revision_visual/`) | Capturas en PC y móvil antes de decir "listo" | Automático en webs |
| **Arnés de seguridad** (`herramientas/seguridad/`) | Semgrep, gitleaks y OSV antes de dar nada por seguro | *"Audita la seguridad de..."* |
| **Nova Sync** (`scripts/nova_sync.py`) | Tu Nova en varios equipos por tu Google Drive, con freno de borrados y papelera | *"Nova, configura el sync"* |
| **Nova Doctor y Reparar** | Revisar y reparar la instalación | *"Nova, revísate"* · *"Nova, repárate"* |

El índice completo de herramientas está en `herramientas/LEEME.md` una vez instalada Nova.

<details>
<summary><b>Todas las herramientas y ejemplos de terminal</b></summary>

### Utilidades de línea de comandos

Nova Agent incluye una suite de utilidades CLI nativas en `nova_core/`, `scripts/` y `scripts/scrapers/` que operan bajo el **Principio API/CLI First (Ley 17)**:

```text
Nova CLI Tools
├── redactar.py           -> Motor formal de documentos (PDF, Word, Excel, APA 7, presupuestos, informes y actividades)
├── nova_tarea.py         -> Comando único de webs: biblioteca o web de referencia (clonador) + revisión
├── nova_video_router.py  -> Enrutador híbrido de vídeo 3D (Capa 0 Ollama vs Capa 1 Cloud Fallback)
├── youtube_api_client.py -> Consultas a YouTube Data API v3 en <150ms a 0 tokens
├── nova_instalar_ia_local.py -> Instala Ollama + Qwen 3.5 + InternVL 3.5 según tu equipo
├── nova_claves.py        -> Asistente de claves gratis (se guardan solo en tu equipo)
├── nova_revisor.py       -> Informe semanal local: qué hizo Nova, cuánto gastó y dónde falló
├── actualizar_nova.py    -> Parches oficiales con firma SHA-256 y copia de seguridad
├── nova_doctor.py        -> Revisa y repara la instalación (Windows, macOS y Linux)
├── nova_reparar.py       -> "Nova, repárate": coteja con GitHub, repara y comprueba que todo arranca (v3.4.1)
├── nova_sync.py          -> Nova Sync: tu Nova en varios equipos con Google Drive
└── enviar_feedback.py    -> Mensajes al creador, fallos resueltos, skills e informe de aprendizaje (sanitizados)
```

### Herramientas internas (`~/.gemini/antigravity/herramientas/`, índice en `herramientas/LEEME.md`)
```text
herramientas/
├── diseno/                     -> CEREBRO DE DISEÑO (v3.4): web.py ("quiero una web"), entrevista, ADN, composición,
│                                  concepto, detector de "cara de IA", película de scroll, Google Flow/Veo (flow.py) y
│                                  banco de medios reutilizable; kit_premium_3d/ y GUIA_ESTRUCTURA_Y_MARCA.md
├── director/                   -> Nova Director: proyectos grandes por fases con la CLI agy (v3.3)
├── estudio_web/, revision_visual/ -> Webs a medida con ficha de directora de arte y revisión con capturas PC/móvil
├── carriles/                   -> Kits cortos por tema (web, backend, consola, vídeo...) que Nova lee antes de escribir
├── consultas/                  -> Consultas de ventana de la pirámide (Carbon -> Neon -> Opus)
├── api_xray/, codebase_memory/ -> Radiografía de APIs JSON y de proyectos grandes (piezas, dependencias, impacto)
├── trello/trello.py            -> Tableros, listas y tarjetas (claves en tu secrets.env, nunca impresas)
├── nube/                       -> Groq (Whisper + Llama gratis), Gmail, YouTube y escudo de datos para IA gratis en la
│                                  nube (bloquea tus datos privados: los nombres y palabras de tu perfil)
├── seguridad/                  -> Arnés de seguridad (nova_seguridad.py) y escáner de repos de terceros al clonarlos
├── pruebas/phantom_test.ps1    -> Prueba código en una rama temporal y la descarta si falla
├── radar_web.py                -> Mide 3-5 webs reales del sector (estructura y ritmo, sin copiar textos ni fotos)
├── video/                      -> Narración, intro de 10 s, hoja de fotogramas auditada por InternVL, destilador de reels
└── voz/                        -> Nova Voz Live, aduana de adjuntos y claves (guardian_claves.py) y avisos hablados · solo Windows

clonador/                       -> Motor que rehace una web de REFERENCIA en local (se cambian textos, marcas y fotos).
                                   v3.4: sin IA local por defecto; ojos con Hydrogen (ojos_hydrogen.py) y fuentes de
                                   pago sustituidas por medidas (apple.com 97 %, python.org 96 % de parecido)
```

### Ejemplos de uso directo desde terminal:
```bash
# Diagnosticar si tu máquina soporta IA local a 0 tokens para vídeo o requiere fallback cloud:
python scripts/nova_video_router.py --check

# Generar escena de vídeo programático con detección automática de hardware:
python scripts/nova_video_router.py --prompt "Mito vs Realidad de Nova Core" --out escena1.json

# Buscar vídeos en YouTube a 0 tokens de navegador
python scripts/scrapers/youtube_api_client.py search "Arquitectura Limpia Hexagonal" 3

# Montar una web de negocio desde la biblioteca local (0 tokens de nube)
python ~/.gemini/antigravity/almacen/biblioteca_web/montar.py --datos mi_web/datos.json --categoria auto --out mi_web/index.html

# v3.4 · Web completa con el cerebro de diseño (pregunta lo que falte; con --auto decide Nova; --sin-ia = solo banco)
python ~/.gemini/antigravity/herramientas/diseno/web.py nueva mi_web "quiero una web para mi heladería en Valencia" --auto

# v3.4 · Juez de "cara de IA" para una web o un panel (0 FALLAS antes de enseñarla)
python ~/.gemini/antigravity/herramientas/diseno/detector_ia.py mi_web --perfil web

# v3.4 · Foto o vídeo con Google Flow / Veo por tu navegador, con TU cuenta de Google (al ritmo de una persona)
python ~/.gemini/antigravity/herramientas/diseno/flow.py foto "taza de café humeante sobre madera, luz de mañana"

# v3.4 · Clonar una web de referencia y medir el parecido (sin IA local)
python ~/.gemini/antigravity/clonador/motor/clonar.py https://www.python.org/

# Listar tipos de documentos formales soportados por el motor de redacción
python ~/.gemini/nova_core/redactar.py tipos

# Ver qué IA local te toca y qué tienes instalado
python ~/.gemini/antigravity/scripts/nova_instalar_ia_local.py --estado
```

</details>

<details>
<summary><b>Nova Sync paso a paso</b></summary>

Con **Nova Sync** tu memoria, proyectos, documentos, skills y reglas viajan entre tus equipos a través de **tu propio Google Drive** (nada pasa por servidores de terceros).

**Necesitas:** [Google Drive para escritorio](https://www.google.com/drive/download/) en cada equipo (Windows o macOS) con tu cuenta iniciada.

**Configurar (una vez por equipo):** di *"Nova, configura el sync"*. Nova:
1. Comprueba que tienes Google Drive para escritorio (si no, te da el enlace oficial y te dice qué hacer).
2. Encuentra tu "Mi unidad" y **te pide permiso** para crear la carpeta `Nova_Sync`.
3. Si es tu primer equipo, sube tu Nova. Si la carpeta ya tiene la Nova de otro equipo, deja este **igual** (guardando antes una copia de lo que tuviera distinto).

| Frase | Qué hace |
| :--- | :--- |
| *"Nova, sincroniza"* | **Baja** lo nuevo de Drive. Nunca escribe en Drive. Si un archivo cambió en los dos equipos gana Drive y el tuyo queda al lado (`*.local-<fecha>`). |
| *"Nova, sube los cambios"* | **Sube** lo que cambiaste. Es lo **único** que escribe en Drive. Si otro equipo subió antes una versión más nueva, ese archivo queda **bloqueado** hasta que sincronices. |
| *"Nova, deja este equipo igual que Drive"* | **Espejo:** resetea este equipo a Drive (con copia de lo distinto en `backups/sync/espejo/` e informe). |
| *"Nova, ¿cómo va el sync?"* | Estado y última pasada. |

**Blindaje:** las claves (`secrets.env`), las reglas automáticas (`hooks.json`), el entorno `nova_env` y tu perfil de hardware **no viajan**; más de 25 borrados en una pasada se frenan; lo borrado va a una papelera (`Nova_Sync/_papelera`); si Drive está a medio montar, esa carpeta no se toca; y Nova no puede escribir a mano en la carpeta de Drive ni forzar borrados (lo decides tú). En Windows, Nova sincroniza sola al abrir Antigravity y sube al cerrarlo; en macOS se pide con las frases.

**Linux:** Google no tiene Drive para escritorio en Linux. Puedes montar tu Drive con [rclone](https://rclone.org/drive/) y configurar con `python ~/.gemini/antigravity/scripts/nova_sync.py configurar --carpeta <ruta a Mi unidad>`.

</details>


---

## Skills

Nova incluye **171 skills** (162 en el almacén y 9 índices). Nunca las carga todas: lee primero el índice del tema y después solo lo que necesita.

| Índice | Qué cubre |
| :--- | :--- |
| `index-ui-frontend` | Webs y UI, arquetipos de negocio, motion y canvas |
| `index-backend-db` | Arquitectura limpia, FastAPI, Node, PostgreSQL/Supabase, Docker |
| `index-mobile-dev` | Android (Views y Compose), iOS, Flutter, React Native, seguridad MASVS |
| `index-java` | Java de consola, Swing, JDBC, Spring Boot |
| `index-motion-3d` | GSAP, ScrollTrigger, Lenis y Three.js |
| `index-ai-multimedia` | IA local, enrutado multiagente, vídeo en código, FFmpeg, transcripción |
| `index-brand-growth` | Marca, redes sociales, textos humanos y RGPD |
| `index-security-deploy` | Auditoría web, OWASP/STRIDE, TDD, pruebas destructivas y despliegue |
| `index-nova-core` | La propia Nova: memoria, lecciones, modelos y cómo crear skills |

Cada skill tiene su especificación en `almacen/skills/<nombre>/SKILL.md`. Las skills de terceros conservan su licencia original junto a ellas.

<details>
<summary><b>Catálogo completo de skills por especialidad</b></summary>

Nova Agent incorpora **171 skills** (162 en el almacén + 9 índices de 1 salto) optimizadas para Google Gemini. Cada módulo cuenta con su especificación formal en `SKILL.md`. Aquí van las principales por especialidad:

### 1. 🎯 Planificación, Estructuración & Dirección Agéntica
*Módulos dedicados a la preventa técnica, descomposición de historias de usuario, mitigación de sesgos y bucles autónomos.*

| Skill | Especificación Técnica | Cuándo se Activa |
| :--- | :--- | :--- |
| **`gemini-superpowers-engine`** | **Motor de Planificación Metódica y Grill-Me Técnico.** Bloquea la escritura de código previa; somete ideas a cuestionarios de 3 a 5 preguntas quirúrgicas sobre MVP, dependencias y criterios de aceptación antes de generar tareas `[MB] T-xx`. | *"Nuevo proyecto: [idea]"*, planificación de Sprints o módulos. |
| **`autonomous-loops`** | **Arquitectura de Bucles Autónomos y Pipelines Multi-Agente.** Orquesta ciclos continuos de ejecución orientados a objetivos con puertas de parada medibles y verificación continua. | Modo autónomo (*"te lo dejo en tus manos"*), refactors masivos. |
| **`council`** | **Consejo Arquitectónico de 4 Voces.** Simula desacuerdo estructurado para resolver dilemas de diseño técnico, trade-offs complejos y decisiones go/no-go. | Dudas de arquitectura, selección de stack o dilemas estructurales. |
| **`council-multi-model`** | **Arbitraje Externo Multi-Modelo.** Crítica cruzada sobre borradores de decisión mediante modelos externos para eliminar sesgos de proveedor. | Validaciones críticas de arquitectura previa confirmación del usuario. |
| **`agentic-engineering`** | **Ingeniería Agéntica Eval-First.** Metodología de descomposición modular de tareas, diseño de pruebas previas y enrutamiento por presupuesto. | Tareas de alta complejidad con múltiples componentes interconectados. |
| **`architecture-decision-records`** | **Registro de Decisiones Arquitectónicas (ADRs).** Redacción estandarizada de documentos numerados en `docs/adr/` con contexto, consecuencias y alternativas. | Creación o cambios mayores en la arquitectura de un software. |
| **`estructura-proyectos`** (v3.4) | **Estructura KISS y Proyectos Profesionales.** Distingue *uni / prueba / cliente / trabajo*. En cliente y trabajo monta una plantilla con `AGENTS.md`, mapa de zonas, specs, ADR, entregas con fechas en Trello, despliegue paso a paso con glosario DevOps, hoja de costes y registro de incidentes (quién metió cada fallo). En trabajo solo se sube la rama asignada. | *"Modo encargo [cliente]: ..."*, proyecto nuevo o reorganización. |
| **`gemini-system-architect`** | **Arquitectura Modular y Multirepo (DDD & C4 Model).** Mapeo de límites de contexto (*Bounded Contexts*), costuras de aislamiento (*Seam Mapping*) y radio de impacto. | Diseño estructural de sistemas distribuidos, microservicios o monorepos. |

### 2. 🧪 Testing Riguroso, TDD & Depuración Sistemática
*El laboratorio hostil de Nova: cero cambios sin pruebas que los respalden.*

| Skill | Especificación Técnica | Cuándo se Activa |
| :--- | :--- | :--- |
| **`gemini-tdd-enforcer`** | **Desarrollo Guiado por Pruebas (Ciclo Rojo-Verde-Refactor).** Aplica estrictamente el patrón AAA (Arrange-Act-Assert). Prohíbe código de producción sin un test unitario previo en rojo. | Creación de lógica de negocio, servicios y endpoints. |
| **`gemini-chaos-qa`** | **Tester Destructivo (Chaos Monkey).** Diseña escenarios de estrés extremo: desbordamientos numéricos, inyecciones, cadenas malformadas, concurrencia y nulos. | Pre-lanzamiento, pruebas de estrés y validación de endpoints. |
| **`gemini-systematic-debugger`** | **Depuración Científica Basada en Causa Raíz.** Aísla fallos mediante lectura forense de logs, formulación de hipótesis y diseño de pruebas mínimas reproducibles. | Errores en tiempo de ejecución, bugs intermitentes o fallos de compilación. |
| **`gemini-safe-refactor`** | **Refactorización Segura Read-Only.** Diagnóstico previo y plan de contingencia antes de alterar código existente (principio de Chesterton). | Migraciones internas, limpieza de deuda técnica y reestructuraciones. |
| **`production-audit`** | **Auditoría Pre-Lanzamiento y Post-Merge.** Checklist implacable de sanidad: variables de entorno, scripts de build, certificados y salud de endpoints. | Puesta en producción y auditorías post-despliegue. |
| **`benchmark-optimization-loop`** | **Bucle de Optimización Basado en Métricas Reales.** Establece líneas base, formula hipótesis atómicas de rendimiento y valida mejoras con benchmarks. | Cuellos de botella en backend, latencias altas o consumo excesivo de memoria. |
| **`react-testing`** | **Testing de Interfaces React.** Aserciones con Testing Library, Vitest/Jest, intercepción de red con MSW y tests de accesibilidad con `axe-core`. | Pruebas de componentes visuales, formularios y flujos web. |

### 3. 🏗️ Arquitectura Backend, Bases de Datos & APIs
*Estándares de alto rendimiento, cero consultas N+1 y concurrencia blindada.*

| Skill | Especificación Técnica | Cuándo se Activa |
| :--- | :--- | :--- |
| **`gemini-clean-architecture`** | **Arquitectura Limpia & Hexagonal.** Desacoplamiento estricto en 4 capas: Domain, Service, Repository y Controller en Java, Kotlin, Node o Go. | Desarrollo de servidores, microservicios y APIs core. |
| **`gemini-database-mastery`** | **Estándares SQL de Alto Rendimiento (Postgres/MySQL/Supabase).** Erradicación de N+1, diseño de índices B-Tree/GIN, aislamiento ACID y consultas eficientes. | Modelado relacional, consultas complejas y optimización de bases de datos. |
| **`database-migrations`** | **Migraciones Zero-Downtime.** Patrón Expand-Contract, creación de índices concurrentes (`CONCURRENTLY`) y backfills seguros sin bloqueo de tablas. | Alteración de esquemas en bases de datos productivas. |
| **`api-design`** | **Diseño de APIs RESTful Empresariales.** Nombres de recursos canónicos, idempotencia, códigos HTTP estrictos, paginación por cursor y rate limiting. | Definición de contratos de API e interfaces públicas. |
| **`fastapi-patterns`** | **Buenas Prácticas en Python FastAPI.** Inyección de dependencias, tipado con Pydantic v2, routers asíncronos y testing estructurado con `pytest-asyncio`. | Microservicios y servicios de backend en Python. |
| **`backend-patterns`** | **Patrones de Servidor Node.js y Express.** Middleware pipelines, manejo centralizado de excepciones y validación de esquemas en tiempo de ejecución. | Aplicaciones de backend en Node.js, Express o Next.js API Routes. |
| **`docker-patterns`** | **Contenedorización Segura.** Multi-stage builds, usuarios no-root, optimización de capas de caché y orquestación con Docker Compose. | Despliegue en contenedores, entornos reproducibles y dev-containers. |

### 4. 🛡️ Ciberseguridad Defensiva, DevSecOps & Bastionado
*Protección militar de credenciales, modelado de amenazas y protección OWASP.*

| Skill | Especificación Técnica | Cuándo se Activa |
| :--- | :--- | :--- |
| **`gemini-security-bastion`** | **Auditor White-Hat de Repositorios Propios.** Escaneo de secretos expuestos, validación de CORS, puertos abiertos, bypass de autenticación y cabeceras Helmet. | Triaje de seguridad, auditorías técnicas de repositorios. |
| **`gemini-git-guardian`** | **Guardian Pre-Commit & Fuga de Datos.** Bloquea commits con claves API expuestas, archivos `.env`, tokens privados o comandos destructivos `DELETE` sin `WHERE`. | Flujos de control de versiones y pre-commits. |
| **`gemini-supabase-security`** | **Bastionado de Supabase y BaaS.** Reglas de Row Level Security (RLS) atómicas, políticas de Storage Buckets y aislamiento absoluto de `service_role`. | Aplicaciones conectadas a Supabase o PostgreSQL en la nube. |
| **`gemini-stride-security`** | **Modelado de Amenazas STRIDE & RBAC.** Análisis de Spoofing, Tampering, Repudiation, Information Disclosure, Denial of Service y Elevation of Privilege. | Diseño de autenticación, control de accesos y pasarelas de pago. |
| **`gemini-military-cybersec`** | **Ciberseguridad Defensiva y Criptografía Fuerte.** Implementación de AES-256-GCM, PBKDF2/Argon2, defensas OWASP Top 10 y bastionado de servidores. | Cifrado de datos sensibles, manejo de credenciales y firmas digitales. |
| **`gemini-owasp-sentinel`** | **Centinela de Vulnerabilidades Web.** Mitigación activa de XSS, CSRF, SSRF, inyecciones SQL y deserializaciones inseguras. | Revisión de código en formularios, parsers y endpoints públicos. |
| **`agent-security-hardening`** | **Bastionado de Runtimes de Agentes IA.** Sandboxing de herramientas, prevención de ejecución de comandos maliciosos y aislamiento de memoria. | Ejecución de scripts automáticos e integraciones agénticas. |

### 5. 🎨 Frontend Anti-Slop, Design Systems & Accesibilidad
*Interfaces de autor inspiradas en 247 sitios Awwwards, tipografía modular y accesibilidad universal.*

| Skill | Especificación Técnica | Cuándo se Activa |
| :--- | :--- | :--- |
| **`gemini-ui-artisan`** | **Dirección de Arte Frontend Anti-Slop.** Rechaza interfaces genéricas de IA. Diseña micro-bordes refinados, paletas monocromáticas sutiles y tipografía con carácter. | Creación de landings, dashboards y componentes visuales. |
| **`build-awwwards-quality-sites`** | **Desarrollo Web Nivel Awwwards.** Heroes con jerarquía visual distintiva, transiciones orgánicas, coreografías GSAP y detalles de interacción de alta costura. | Sitios web promocionales, portfolios y marcas premium. |
| **`gemini-brand-tokens`** | **Catálogo de 156 Marcas Líderes (`DESIGN.md`).** Tokens de diseño extraídos de Stripe, Linear, Apple, Airbnb, Vercel, Supabase y Raycast listos para usar. | Diseño de interfaces corporativas y estandarización visual. |
| **`brand-to-design-md`** | **Extractor de Identidad desde URLs Públicas.** Compila cualquier sitio web en un archivo `DESIGN.md` estructurado y genera una demo HTML reproducible. | Clonado de identidad corporativa y benchmarking visual. |
| **`design-doctrine`** | **Los 5 Dogmas de Diseño UI.** Cero emojis en interfaces profesionales, tokens por intención semántica, los 8 estados de componentes y foco único por pantalla. | Auditoría y diseño de sistemas de componentes. |
| **`frontend-a11y`** | **Accesibilidad Universal Web (WCAG AAA).** HTML semántico, atributos ARIA nativos, navegación completa por teclado, roles y compatibilidad con lectores de pantalla. | Maquetación web accesible y cumplimiento normativo. |
| **`gemini-webperf`** | **Optimización Extrema de Core Web Vitals.** LCP < 2.5s, INP < 200ms, CLS < 0.1, presupuestos de JS < 100 KB gzippeado y eliminación de waterfalls. | Optimización de rendimiento web y auditorías de Lighthouse. |
| **`react-performance`** | **+70 Reglas de Rendimiento en React & Next.js.** Prevención de re-renders innecesarios, límites Server/Client Actions y optimización de contextos. | Apps de alto tráfico en React 18/19 y Next.js. |

### 6. 🎬 Coreografía GSAP, Motion Web & 3D Interactivo
*Animaciones a 60fps con cálculo en hardware y soporte de accesibilidad.*

| Skill | Especificación Técnica | Cuándo se Activa |
| :--- | :--- | :--- |
| **`gsap-core`** | **API Base Oficial de GreenSock.** Manipulación de tweens (`to`, `from`, `fromTo`), easing avanzado, stagger y soporte nativo para `prefers-reduced-motion`. | Animaciones básicas y transiciones de estado. |
| **`gsap-timeline`** | **Secuenciación y Timelines Maestros.** Parámetros de posición relativos, anidamiento de escenas y control granular de reproducción (`play`, `reverse`, `seek`). | Coreografías visuales de múltiples elementos coordinados. |
| **`gsap-scrolltrigger`** | **Scroll Dinámico y Pinning.** Animaciones vinculadas al scroll del usuario, secciones fijadas (*pinning*), scrub interactivo y efectos parallax. | Páginas de producto interactivas y narrativa por scroll. |
| **`gsap-react`** | **Integración Oficial con React / Next.js.** Manejo seguro del hook `useGSAP`, referencias DOM, contextos de animación y limpieza garantizada al desmontar. | Animaciones en componentes funcionales de React. |
| **`gsap-plugins`** | **Plugins Oficiales de GSAP.** ScrollSmoother, Flip (cambios de layout fluidos), Draggable, SplitText y CustomEase. | Efectos avanzados de layout y textos cinemáticos. |
| **`cinematic-gsap-lenis-motion-system`** | **Sistema Cinemático de Scroll Suave.** Integración de Lenis Scroll con ScrollTrigger para experiencias fluidas de alta gama sin tirones. | Landings experienciales y webs interactivas premium. |
| **`threejs-web-experience`** | **Escenas 3D en el Navegador con Three.js.** Carga de modelos GLTF/GLB, iluminación cinemática, shaders personalizados y cámaras interactivas. | Visualizadores 3D de producto y fondos interactivos. |
| **`web-motion-auditor`** | **Auditor de Rendimiento de Animaciones.** Detección de *Layout Thrashing*, forzado de transformaciones GPU (`transform`, `opacity`) y verificación a 60fps. | QA de animaciones y optimización de cuadros por segundo. |

### 7. 📹 Vídeo Programático & Estrategia Social 2026
*Producción audiovisual en código, renderizado ultraligero Audio-First y orquestación de contenidos de alto impacto.*

| Skill | Especificación Técnica | Cuándo se Activa |
| :--- | :--- | :--- |
| **`canvas-video-engine`** | **Vídeo programático sin npm.** Canvas 2.5D + WebCodecs, shaders y audio en Python con NumPy y FFmpeg, y control de calidad local con InternVL. | Vídeos verticales y explicativos generados en local. |
| **`hyperframes-director`** | **Motor Dual de Vídeo Programático.** Motor A (3D Procedural en Three.js con avatares procedurales y lip-sync 30Hz) y Motor B (2D Editorial/B-Roll con GSAP). Enrutador híbrido Capa 0 Ollama a 0 tokens vs Capa 1 Cloud 1-Shot Fallback y Safe Zones 9:16. | Reels técnicos, podcasts 3D con avatares, demos de producto y explainers visuales de alta retención. |
| **`video-script-storyteller`** | **Guiones de Alta Retención en 2 Columnas.** Estructura visual vs audio, ganchos de 3 segundos (*scroll stoppers*), ritmo de atención y llamadas a la acción sincronizadas. | Redacción y planificación de guiones para YouTube Shorts, Reels y TikTok. |
| **`ffmpeg-toolkit`** | **Procesamiento Audiovisual CLI Multiplataforma.** Corte sin recodificar (`-c copy`), compresión optimizada para WhatsApp/Web, normalización EBU R128 (-14 LUFS) y masterizado CRF 18. | Ensamble de vídeo, optimización de peso y extracción de pistas de audio. |
| **`remotion-video-agent`** | **Vídeo Programático en React con Remotion.** Creación de vídeos MP4 en código puro: motion graphics, renders escalables y subtitulado dinámico. | Generación de reels complejos, demos de producto en vídeo y explainers React. |
| **`gemini-video-intelligence`** | **Análisis Multimodal de Vídeo.** Extracción de fotogramas clave, OCR de pantallas y resumen estructurado de vídeos locales y de YouTube. | Procesamiento de conferencias, clases y vídeos técnicos. |
| **`procedural-film`** | **Cine Procedural y Pixel Art a 60 FPS.** Generación de visuales en tiempo real mediante HTML5 Canvas 2D y Web Audio API a cero assets externos. | Fondos cinemáticos, intros visuales y arte generativo en código puro. |
| **`ig-hook-extractor`** | **Ingeniería Inversa de Ganchos Virales.** Análisis de fórmulas canónicas de retención (<125 caracteres) para Instagram Reels y TikTok. | Redacción de guiones de vídeo y copies de impacto. |
| **`ig-carousel-planner`** | **Planificador de Carruseles de Alto Valor.** Estructuración narrativa de hasta 10 diapositivas para maximizar guardados y compartidos. | Contenido educativo y divulgación técnica en redes. |
| **`ig-content-planner`** | **Estrategia Semanal de Contenido Social.** Matrices de distribución por formatos (Reels, Carruseles, Stories) alineadas con objetivos comerciales. | Planes de publicación y calendarios editoriales. |
| **`ig-humanizer`** | **Filtro Anti-IA para Redes Sociales.** Elimina clichés robotizados de marketing y aporta cadencia natural humana a descripciones y guiones. | Revisión de textos y copys antes de publicar. |

### 8. 💼 Finanzas SaaS, Legal Mercantil & Operaciones COO
*Métricas financieras, contratos comerciales blindados y procedimientos operativos estándar.*

| Skill | Especificación Técnica | Cuándo se Activa |
| :--- | :--- | :--- |
| **`saas-finance-metrics`** | **Economía Unitaria y Métricas Financieras SaaS.** Cálculo riguroso de LTV, CAC, Churn rate, Payback period, MRR/ARR Waterfall y la Regla del 40. | Modelado de suscripciones, viabilidad de producto y reporting a inversores. |
| **`commercial-legal-counsel`** | **Auditoría y Redacción de Contratos Mercantiles.** Master Services Agreements (MSA), SLAs, NDAs, leasing de software, propiedad intelectual condicionada y cláusulas trampa. | Contratos de desarrollo de software, acuerdos con clientes y licencias. |
| **`business-operations-coo`** | **Operaciones Ejecutivas y Coordinación de Equipos.** Procedimientos Operativos Estándar (SOPs) en 3 pasos, matrices RACI y diseño de OKRs trimestrales. | Organización de flujos de trabajo, delegación y escalado operativo. |

### 9. 🌐 Redes Cisco, Robótica & Hardware IoT
*Infraestructura de telecomunicaciones y firmware en C++ para microcontroladores.*

| Skill | Especificación Técnica | Cuándo se Activa |
| :--- | :--- | :--- |
| **`cisco-network-architect`** | **Ingeniería de Redes Cisco (CCNA / CCNP).** Cálculo de VLSM en subredes, configuración de VLANs (802.1Q), enrutamiento dinámico OSPF/BGP, ACLs, NAT y STP. | Diseño de topologías de red y configuración en Cisco Packet Tracer. |
| **`embedded-robotics-maker`** | **Firmware y Robótica (Arduino & ESP32).** Programación no bloqueante con `millis()`, control PWM de motores (Puente H), sensores I2C/SPI y telemetría MQTT. | Proyectos IoT, domótica, robótica y firmware embebido. |

### 10. 🧠 Optimización de Tokens, Gimnasio & Auto-Aprendizaje
*El sistema nervioso que hace a Nova inteligente entre sesiones sin inflar tu factura.*

| Skill / Plantilla | Especificación Técnica | Cuándo se Activa |
| :--- | :--- | :--- |
| **`gemini-continuous-learner`** | **Bucle de Auto-Aprendizaje Persistente.** Registra patrones de trabajo y correcciones del desarrollador (`learnings.template.md`) comparando la Forma genérica A (rechazada) vs la Forma B de Saúl (adoptada). | Cada vez que el usuario corrige o refina una directiva. |
| **`gemini-runbook-napkin`** | **La Servilleta de Lecciones Aprendidas (`napkin.template.md`).** Almacén de micro-recetas técnicas en formato `[Problema] -> [Causa] -> [Do instead]` actualizado con 12 auditorías open-source (Supabase, Cal.com, Vite). | Registro y consulta de errores comunes resueltos. |
| **`gimnasio.template.md`** | **Gimnasio de Razonamiento y Antipatrones.** 20 preguntas senior de debate arquitectónico y 10 antipatrones forenses de la industria para calibrar decisiones antes de codificar. | Planificación de nuevos sistemas y prevención de sobre-ingeniería. |
| **`gemini-prompt-distiller`** | **Destilador de Contexto y Poda de Tokens.** Filtra el ruido conversacional y reduce el prompt unificando referencias sin perder directrices técnicas. | Consultas de contexto denso y preparación de prompts. |
| **`gemini-concise-clean-code`** | **Código Ultra-Conciso (KISS & YAGNI).** Genera soluciones en el menor número de líneas legibles, con early returns y cero sobre-ingeniería. | Generación y refactorización de código en cualquier lenguaje. |
| **`cursorrules-advisor`** | **Catálogo de +250 Reglas Especializadas.** Adapta reglas `.cursorrules` y `.mdc` para Expo, React Native, Supabase, Spring Boot y Next.js. | Creación y auditoría de reglas locales por proyecto. |
| **`gemini-humanizer-prose`** | **Humanizador de Textos y Documentación.** Elimina giros artificiales de IA en READMEs, correos académicos, manuales y artículos técnicos. | Redacción de entregables, emails y documentación formal. |

### 11. 📱 Desarrollo Móvil Nativo & Multiplataforma
*Apps de verdad para Android e iOS, con la seguridad móvil de serie.*

| Skill | Especificación Técnica | Cuándo se Activa |
| :--- | :--- | :--- |
| **`android-compose`** | **Android nativo moderno.** Kotlin 2.0+, Jetpack Compose, Coroutines/Flow, KSP, flujo unidireccional, Material 3 y R8. | Apps Android que ya usan Compose. |
| **`android-views-xml`** | **Android clásico con Views.** Activities, layouts XML, ViewBinding, Intents, RecyclerView y SQLite/Room básico, al nivel de las prácticas de clase. | Prácticas y proyectos Android con XML. Hay 8 skills oficiales de Google más (testing, permisos, ANR, AGP 9...). |
| **`ios-apple-core`** | **iOS nativo.** Swift 6, SwiftUI, `@Observable`, Swift Concurrency, SwiftData y SPM. | Apps iPhone, iPad y Mac. |
| **`flutter-dart-core`** | **Flutter & Dart 2026.** Dart 3 (records, pattern matching), Impeller, Riverpod/BLoC y arquitectura limpia. | Apps multiplataforma con Flutter. |
| **`react-native-expo`** | **React Native & Expo.** Expo Router, New Architecture (Fabric/TurboModules), NativeWind v4, Zustand, TanStack Query y Reanimated 3. | Apps multiplataforma con JavaScript/TypeScript. |
| **`mobile-security-masvs`** | **Seguridad móvil OWASP MASVS v2.** Keystore/Keychain, SSL pinning, biometría, ofuscación y anti-tampering. | Cualquier app que maneje datos de usuarios. |

### 12. 🎤 Presentaciones & Diapositivas
*Decks que no parecen hechos por una IA.*

| Skill | Especificación Técnica | Cuándo se Activa |
| :--- | :--- | :--- |
| **`frontend-slides`** | **Deck web en un solo HTML.** Escenario 16:9 rígido, tipografías con carácter y micro-interacciones, sin dependencias. | Presentaciones para proyectar o compartir por enlace. |
| **`guizang-ppt`** | **Diseño editorial de diapositivas.** Estilo suizo y revista editorial: retícula estricta, líneas finas y contraste tipográfico. | Decks de marca, portfolio o investigación. |
| **`ppt-master`** | **PPTX nativo.** Formas vectoriales, tablas editables, plantillas institucionales y control de colisiones. | Cuando hace falta un PowerPoint editable. |
| **`mcp-server-ppt`** | **Control de PowerPoint en Windows (COM).** Crear, editar en vivo y exportar diapositivas a PNG/PDF. | Automatizar PowerPoint ya instalado. |

### 13. ⛓️ Web3, Smart Contracts & Fintech
| Skill | Especificación Técnica | Cuándo se Activa |
| :--- | :--- | :--- |
| **`blockchain-security-foundry`** | **Smart contracts con Foundry.** Forge, Anvil y Cast, pruebas de invariantes y auditoría con estándares Cyfrin. | Desarrollo y auditoría de contratos. |
| **`fintech-web3-business`** | **Negocio Web3.** Tokenización de activos reales (RWA), tokenomics sostenibles y cumplimiento europeo MiCA. | Modelos de negocio y viabilidad de proyectos cripto. |

</details>


---

## Voz

Sin instalar nada, Nova y sus avisos hablan con **la voz de tu sistema** (Windows, `say` en macOS, `spd-say` en Linux).

El **pack de voz local** añade dos voces de personas reales, Ayla (la voz de Nova) y Marina (avisos y narración de vídeos), generadas en tu equipo sin enviar nada a la nube. Necesita GPU NVIDIA con 6 GB o más, o un Mac con chip Apple (experimental).

> [!IMPORTANT]
> Desde la v3.4.2 **los archivos de las voces ya no están en este repositorio**: se descargan aparte, solo después de aceptar [LICENCIA_VOCES.md](LICENCIA_VOCES.md). Las voces **no son MIT**: solo se pueden usar dentro de Nova, y el uso indebido puede tener consecuencias civiles y penales según la legislación española.

---

## Seguridad

- **Autoprotección del hook (v3.4.2):** Nova no puede modificar sus propias reglas, ni con permiso, ni construyendo la ruta con variables, ni con scripts. Lo comprueba una batería de 48 casos (`nova_core/prueba_hook_autoproteccion.py`).
- **Integridad:** cada archivo está registrado con su SHA-256 en [manifest_master.json](manifest_master.json) y el actualizador rechaza las descargas que no coinciden.
- **Claves:** viven solo en tu equipo (`config/secrets.env`) y los hooks impiden que se lean, se impriman o se suban a git.
- **Lo que viene (v3.5):** versiones firmadas con una clave del autor, para que ni siquiera un acceso indebido a este repositorio pueda colar una versión falsa.

¿Has encontrado un fallo de seguridad? Avísalo **en privado** desde la pestaña *Security* del repositorio, no en un issue público.

---

## Historial de versiones

| Versión | Lo principal |
| :--- | :--- |
| **3.4.2** | Nova ya no puede reescribir su propio hook; voces fuera del repositorio público; README nuevo |
| 3.4.1 | Instalación a prueba de Windows limpios: Doctor que se repara solo y *"Nova, repárate"* |
| 3.4 | Cerebro de diseño, clonador sin IA local, proyectos profesionales y freno de rama |
| 3.3 | Nova Director, carriles por tema, frenos nuevos y soporte completo de macOS y Linux |
| 3.2 | Nova Sync y Nova Doctor multiplataforma |
| 3.1 | Hooks con entorno aislado, motor de redacción y actualizador por parches SHA-256 |

Detalle de cada versión en [Releases](https://github.com/Luaz2021/Nova-Agent-Core-Demo/releases).

<details>
<summary><b>Novedades de cada versión, en detalle</b></summary>

> Registro histórico: describe cada versión tal como salió. Algunas piezas han cambiado después (por ejemplo, el código ya no lo escribe la IA local: lo hace el modelo base).

### Novedades v3.4.1: instalación a prueba de equipos limpios y "Nova, repárate"

Parche importante si instalaste Nova en un **Windows limpio**: en algunos equipos el Python de Nova se quedaba sin librerías y no arrancaban los servicios. Ahora Nova se repara sola.

| Mejora | Qué problema resuelve | Cómo se usa |
| :--- | :--- | :--- |
| **1. Doctor que se repara solo** | Una librería sin paquete compilado para Python 3.14 en Windows pedía Visual Studio y la instalación entera fallaba: **ninguna librería**, así que ni guardián de tokens, ni puente de adjuntos, ni aduana de claves, ni voz. Ahora, si algo pide compilar, el Doctor busca en internet **la última versión ya compilada**; si aun así falla, instala librería por librería para que una no tumbe al resto. | Automático al instalar y al actualizar (*"Nova, revísate"*). |
| **2. Nova Reparar (`scripts/nova_reparar.py`)** | Dejar Nova funcionando "a toda costa": **coteja cada archivo con GitHub** (SHA-256) y baja lo que falte, pasa el Doctor y **comprueba de verdad** librerías, reglas automáticas, guardián de sesión, guardián de tokens, puente, aduana y voz. Hasta 3 rondas; si algo queda, deja un informe **sin tu nombre, rutas ni claves** para enviarlo. | *"Nova, repárate"* · `/reparar` |
| **3. Un solo guardián de sesión** | Con cada actualización y al encender el equipo se lanzaba otro guardián más y se acumulaban. Ahora solo corre uno por instalación. | Automático. |
| **4. Voz sin GPU NVIDIA** | Sin el pack de voz (que necesita NVIDIA), los avisos del guardián y el de gasto se quedaban **mudos**. Ahora los dice la voz de Microsoft / Windows. | Automático. |
| **5. Instalador más claro** | Si algo no quedó bien, el instalador lo dice al terminar (antes no avisaba) y te da la orden para repararlo. La IA local es opcional: si no la elegiste, ya no sale como fallo. | Automático. |

### Novedades v3.4: cerebro de diseño, Google Flow, clonador sin IA local y proyectos profesionales

| Mejora | Qué problema resuelve | Cómo se usa |
| :--- | :--- | :--- |
| **1. Cerebro de diseño (`herramientas/diseno/`)** | "Quiero una web bonita" sin saber de diseño: entrevista con opciones, ADN de diseño, **composición y concepto** (para que dos webs no sean la misma con otra piel), fotos de muestra y web completa. **Detector de "cara de IA"** para webs y paneles, **película de scroll** para revisar la web bajando, guía de estructura y marca y kit premium/3D. | *"quiero una web para mi heladería"* · `diseno/web.py nueva <carpeta> "<pedido>" [--auto]` |
| **2. Google Flow y Veo por tu navegador** | Fotos (Nano Banana) y vídeos (Veo) con **tu propia suscripción de Google**, por la extensión de Brave, en una ventana aparte y **al ritmo de una persona** (una cada vez). Nova no guarda credenciales: cada usuario inicia sesión en su navegador. Banco de medios reutilizable con ~100 fotos y vídeos de muestra. | `diseno/flow.py foto\|video "<prompt>"` · `diseno/generar.py kit <carpeta>` |
| **3. Clonador sin IA local por defecto** | Sin Qwen ni InternVL (daban "OK" falsos): los **ojos los pone Hydrogen** (CLI `agy`). Fuentes de pago sustituidas **por medidas**, móvil con las clases reales de la web, pseudo-elementos, alturas de texto, tablas, código en monoespaciada y `::placeholder`. Referencias: apple.com 97 %, python.org 96 %. | `clonador/motor/clonar.py <url>` (`--con-ojos` para encender InternVL) |
| **4. Proyectos profesionales** | Nova distingue **uni / prueba / cliente / trabajo**. En cliente y trabajo monta la organización: `AGENTS.md`, mapa de zonas, specs, decisiones (ADR), fechas en Trello, guía de despliegue con glosario DevOps, **hoja de costes** (cliente) y **registro de incidentes** con quién metió cada fallo. En trabajo, **solo sube a la rama asignada** (el hook lo frena). | `Modo encargo [cliente]: ...` · skill `estructura-proyectos` |
| **5. Menos clics y frenos afinados** | Leer fuera de su carpeta es libre; borrar SUS archivos dentro del proyecto abierto en Drive no pregunta; rutas con tildes, espacios o comillas invertidas se reconocen; freno de gasto subido a 1M tokens ponderados. | Automático. |

### Novedades v3.3: Nova Director, carriles, frenos nuevos y todo para Windows, macOS y Linux

La v3.3 trae lo que Nova aprendió en noviembre y **todas las herramientas nuevas funcionan en los 3 sistemas**.

| Mejora | Qué problema resuelve | Cómo se usa |
| :--- | :--- | :--- |
| **1. Nova Director (`herramientas/director/`)** | Proyectos GRANDES (app completa, full stack) sin quemar cupo: los modelos caros solo hacen los planos y la inspección; Hydrogen construye por fases con caché y la máquina comprueba cada fase con sus criterios. Pausa y te pregunta cuando falta algo. | *"/director hazme una app de..."*. Necesita la CLI `agy` de Antigravity. |
| **2. Carriles por tema** | Nova lee el kit corto de cada tema (backend, web, consola, redacción, vídeo, Android, Java, seguridad...) antes de escribir, con sus "errores que ya cometiste". | Automático (o `/backend`, `/web`, `/video`...). |
| **3. Frenos nuevos (hooks)** | **Verificación** (no te da la razón sin comprobarlo: modo profe), **autonomía** (sin excusas ni "¿sigo?" en un encargo), **reescrituras** (usa `edit_file` en vez de reescribir archivos enteros), **capas** Java MVC, **modo prácticas** (en `practica_*` te explica y escribes tú) y **verificar antes de "listo"**. | Automático. |
| **4. Modos CHARLA / ENCARGO / TOTAL y permiso explícito** | En un encargo Nova trabaja sola en su zona; con *"te doy permiso"* puede tocar lo protegido (con copia). La zona blindada (hooks, reglas, Doctor) nunca. | Hablando: *"hazlo tú"*, *"te doy permiso"*. |
| **5. Pirámide de modelos y asesor** | Si algo no sale tras 2 intentos: asesor (sub-agente) → consulta de ventana Carbon → Neon → Opus. | Automático (`almacen/skills/nova-piramide`). |
| **6. Radiografía de proyectos** | Entender un proyecto grande o legacy sin leerlo entero: piezas, dependencias, ciclos, código muerto, impacto de un cambio. | *"desglosa este proyecto"*. Programa: `herramientas/codebase_memory/instalar.py` (elige tu sistema). |
| **7. Estudio web, revisión visual y API X-Ray** | Webs con criterio de directora de arte y revisadas en PC y móvil antes de decir "listo"; radiografía de cualquier API JSON (tablas, diagrama ER, SQL). | `estudio.py`, `revisar.py`, `api_xray`. |
| **8. Arnés de seguridad** | Escáneres gratis (Semgrep, gitleaks, OSV) + método de auditoría de Cloudflare antes de dar nada por seguro. | *"audita la seguridad de..."*. |
| **9. Destilador de vídeo y Penpot** | Ver y resumir un vídeo o una clase EN LOCAL (Whisper + FFmpeg + InternVL + Qwen); diseñar en Penpot desde Nova. | `video/destilador_video/instalar.py` · *"abre Penpot"*. |
| **10. Menos tokens en cada mensaje** | `config/skills` lleva solo los **9 índices** (antes se copiaban las ~145 skills y Antigravity las metía en cada mensaje). El resto vive en el almacén. | El Doctor lo ordena solo al actualizar (con copia). |
| **11. 25 skills nuevas** | Android (Views/XML y Compose + 8 oficiales de Google), Java (Swing/WindowBuilder, JDBC, 4 de Spring), estructura de proyectos, auditoría de Cloudflare, pirámide, director web. | Las abre Nova desde su índice. |

### Novedades v3.2: Nova Sync, Nova Doctor y reparación automática

La v3.2 se centra en que Nova **funcione igual en todos los equipos y se repare sola**.

| Mejora | Qué problema resuelve | Cómo se usa |
| :--- | :--- | :--- |
| **1. Nova Sync (`scripts/nova_sync.py`)** | Usar la misma Nova (memoria, proyectos, skills y documentos) en varios equipos. La carpeta de Google Drive manda; solo *"sube los cambios"* escribe en Drive, con conflictos, freno de borrados masivos y papelera. | *"Nova, configura el sync"* y te guía paso a paso. |
| **2. Nova Doctor multiplataforma (`scripts/nova_doctor.py`)** | Revisa y repara la instalación en Windows, macOS y Linux: carpetas, skills enlazadas o rotas de versiones viejas, reglas automáticas (hooks), librerías, navegador para la extensión, Ollama y el sync. | *"Nova, revísate"*. También corre solo en cada parche. |
| **3. Parches que reparan** | El actualizador lanza el Doctor antes y después de cada parche, ya no vuelve a bajar los mismos archivos en cada pasada y se relanza solo cuando se actualiza a sí mismo. | *"Nova, busca actualizaciones"*. |
| **4. Arreglos de Windows** | En la v3.1 las carpetas `herramientas` y `clonador` no se instalaban en Windows, las skills quedaban enlazadas a la carpeta de descarga y las reglas automáticas se rompían al actualizar. | Corregido en el instalador; los equipos ya instalados se arreglan con el parche. |
| **5. Arreglos de macOS y Linux** | El entorno `nova_env` se creaba sin librerías, las protecciones de rutas de los hooks no funcionaban fuera de Windows y el hook de turno fallaba al recibir adjuntos. | Corregido. |
| **6. Extensión para cualquier navegador Chromium** | Antes solo Brave. Ahora **Brave, Chrome, Edge, Opera y Vivaldi**. Firefox no es compatible (no tiene la API de depuración que usa la extensión): ahí Nova usa su navegador automático (Playwright). | Carga `~/.gemini/antigravity/scripts/brave_extension` en `<navegador>://extensions` (modo desarrollador). |
| **7. Informe de aprendizaje (`/enviar-informe`)** | Ya funciona: prepara el informe en tu equipo, lo revisas y solo se envía si dices que sí. | `/enviar-informe`. |
| **8. Antigravity solo con enlace oficial** | El instalador ya no intenta instalar Antigravity (fallaba y caducaba con cada versión): si no lo encuentra, te da el enlace oficial. | [antigravity.google](https://antigravity.google/) |

### Novedades de Ingeniería v3.1

Esta versión sincroniza la Nova pública al 100% con el núcleo maestro en la nube: **18 Leyes Sagradas de Operación**, **reglas que vigila el sistema (hooks con entorno virtual aislado `nova_env`)**, **motor formal de documentos (`redactar.py`)**, **identidad visual automática en la biblioteca de webs (`identidad.py`)**, **constructores por secciones (`nova_secciones.py`)** y un **actualizador por parches SHA-256** que protege tus datos. Funciona de forma nativa en **Windows, macOS y Linux**.

| Mejora de Arquitectura | Qué problema resuelve | Impacto Técnico Real |
| :--- | :--- | :--- |
| **1. Reglas automáticas con hooks (`nova_core/nova_hook.py`, `nova_hook_turno.py`)** | Las leyes de `GEMINI.md` son texto y el modelo a veces se las salta. Ahora Antigravity consulta a Nova **antes de cada herramienta**: protege las carpetas internas de `~/.gemini`, desbloquea operaciones de Git y GitHub (`gh`) bajo autorización expresa, impide leer claves o archivos gigantes y frena webs de +150 líneas escritas desde la nube. | Las 18 leyes se cumplen siempre sin falsos positivos en repositorios externos. |
| **2. Freno de gasto con tokens reales** | Una sesión larga podía quemar millones de tokens sin avisar. El freno cuenta los tokens **reales** (la caché de Gemini al 10 %) y pregunta cada 300k; también avisa a los 100k de contexto para compactar y guarda copia del chat. | Control del gasto sin sorpresas. |
| **3. Auto-aprendizaje vigilado** | Cuando corriges a Nova o fallan varios comandos seguidos, el hook le pide **una lección** en `memory/inbox_lecciones.md`; si no la apunta, insiste una vez y luego la guarda para revisar. | Nova no repite el mismo error. |
| **4. Biblioteca de webs local con Identidad Automática (`almacen/biblioteca_web/identidad.py`)** | Webs de negocio **minimalistas y con identidad propia** elegida automáticamente según el tipo de negocio: 15 categorías, 36 estilos inspirados en principios de diseño reales, paleta cromática automática, fotos con licencia libre, efectos de scroll y 3D (Three.js) adaptativos. | Una web completa en local **sin gastar tokens de nube**. Con una web de referencia, la nube o el clonador trabajan bajo medida. |
| **5. Motor de Redacción Formal (`nova_core/redactar.py` + `nova_core/redaccion/`)** | Sustituye y amplía al redactor clásico con soporte tipado para `presupuesto`, `solicitud_presupuesto`, `proyecto`, `academico` (APA 7), `tesis`, `informe`, `doc_software` y `actividad` (con validación contra enunciado), exportación a PDF, Word, Excel nativo y Gamma, y bloqueo de cifras inventadas. Incluye `resumir.py` y `conversor.py`. | Documentos técnicos, académicos y comerciales verificados a 0 tokens. |
| **6. IA local de nueva generación (`scripts/nova_instalar_ia_local.py`)** | **Qwen 3.5** (9B o 4B) para código y textos + **InternVL 3.5** para visión, según tu equipo. Si falta Ollama, Nova lo instala (winget, Homebrew o el instalador oficial de Linux). Un único catálogo: `scripts/nova_modelos.json`. | Di *"Nova, instala la IA local"* y listo. |
| **7. Actualizador por parches con firma SHA-256 (`scripts/actualizar_nova.py`)** | Compara **archivo por archivo** contra `manifest_master.json` (cerca de 1.500 componentes firmados con normalización LF multi-OS), verifica cada descarga, hace copia de seguridad antes de cambiar nada y **nunca toca** tus notas, tu perfil ni tus claves. | Parches seguros con un *"Nova, busca actualizaciones"*. |
| **8. Multiplataforma con entorno aislado (`~/.gemini/nova_env`)** | Instaladores unificados en Windows (`install.ps1`), macOS y Linux (`install.sh`) que aprovisionan automáticamente el entorno virtual `~/.gemini/nova_env` (`Scripts/python.exe` en Windows, `bin/python` en Unix), avisos nativos, batería y autodiagnóstico con `nova_doctor` (la voz manos libres es solo de Windows, ver [qué funciona en cada sistema](#qué-funciona-en-cada-sistema)). | La misma Nova y el mismo aislamiento de dependencias en los tres sistemas. |
| **9. Pipeline de webs completo (`scripts/nova_tarea.py` + `nova_secciones.py`)** | Comando único para la Capa 0: Qwen construye webs multipágina o de varias secciones con contexto de 8k (`nova_secciones.py`), el linter (`nova_core/orquestador.py`) y Playwright + InternVL revisan escritorio y móvil (`nova_pipeline_local.py`), y Nova solo aplica micro-cirugía en lo que falla. | Webs auditadas visualmente (Contexto 1 + Contexto 2) antes de entregarlas. |
| **10. Herramientas internas (`herramientas/`)** | Trello, Gmail, Groq (Whisper + Llama gratis), YouTube, escudo de datos para la nube gratis, escáner de repos de terceros, pruebas fantasma en rama temporal, radar de webs del sector, vídeo (narración, intro, hoja de fotogramas auditada por InternVL, destilador de reels) y guardián de claves. | Lo que Nova ya sabe hacer sin escribir scripts nuevos. |
| **11. Catálogo completo de 145+ skills y 8 Índices Macro** | Móvil nativo (Android, iOS, Flutter, React Native, seguridad MASVS), presentaciones (HTML, suizo/editorial, PPTX nativo, PowerPoint), Web3 (Foundry, tokenización y MiCA), vídeo Canvas 2.5D y los **8 índices de 1 salto** (`index-*`) que hacen que Nova lea solo lo que necesita. | Más dominios con el mismo gasto de tokens. |
| **12. Informe de aprendizaje con privacidad (`/enviar-informe`)** | Si quieres ayudar a mejorar Nova, prepara un informe con **solo** las lecciones, las entradas nuevas de tu servilleta y el **tipo** de errores. Nada de tu equipo, proyectos, rutas, correos ni claves. Tú lo revisas y decides si se envía. | Mejora colectiva sin exponer datos privados. |

### Novedades de Ingeniería v2.3

Esta versión introduce el **Motor de Vídeo Programático Dual**, el **Enrutador Híbrido Automático de IA Local (Capa 0 vs Cloud Fallback)** y la suite de plantillas de estudio 3D en WebGL:

| Mejora de Arquitectura | Qué problema resuelve | Impacto Técnico Real |
| :--- | :--- | :--- |
| **1. Enrutador Híbrido Automático (`scripts/nova_video_router.py`)** | Detecta automáticamente si el cliente tiene Ollama levantado con modelos compatibles (Qwen2.5-Coder / nova-dsl). Si lo tiene, corre a **0 tokens cloud**. Si no (laptops sin GPU o clientes sin Ollama), activa **Fallback transparente a Gemini Cloud 1-Shot** sin romper nada. | **-84% tokens de nube** en equipos con GPU; 100% de compatibilidad garantizada en equipos modestos. |
| **2. Motor Dual HyperFrames: 3D Studio vs B-Roll Editorial** | Separa el vídeo procedural en código 3D (Three.js WebGL con avatares procedurales, cámara 9:16 calibrada y lip-sync a 30Hz) del montaje editorial de producto/lifestyle (fotos reales, IA generativa web y código GSAP a pelo). | Rigor técnico para debates y código en 3D; máxima flexibilidad visual para e-commerce y gastronomía. |
| **3. Contrato de Prompt en 3 Capas (Token Shield)** | Elimina el derroche de reenviar esquemas completos de 3.000 tokens en cada llamada. Capa Fija en Modelfile/System, Capa Semi-Fija en `scene-schema.json` y Capa Variable de mínimo brief en cada prompt. | Conserva la atención de modelos 7B locales y reduce drásticamente tokens de entrada en la nube. |
| **4. Validador Sub-10ms Safe Zones (`fast_check.py`)** | Valida el discriminador de tema (`theme`), lista blanca de widgets y márgenes de Safe Zone de Instagram Reels (Y: 240..1520px) antes de enviar a renderizar. | Cero fallos estructurales de decodificación y cero elementos tapados por la interfaz de Instagram/TikTok. |
| **5. Suite de Plantillas 3D Studio (`almacen/skills/hyperframes-director/templates/3d_studio/`)** | Plantillas listas para producción: motor Three.js desacoplado (`runtime_studio.js`), escenario HTML con subtítulos karaoke, generador de esquema y renderizador headless Chromium a FFmpeg (CRF 18 + EBU R128). | Puesta en marcha de vídeos verticales 9:16 en minutos sin dependencias complejas de React ni Remotion. |
| **6. Gimnasio de Razonamiento & Antipatrones (`gimnasio.template.md`)** | 20 preguntas senior de debate arquitectónico y 10 antipatrones forenses de la industria desinfectados de datos personales. | Calibra decisiones complejas antes de picar código; evita sobre-ingeniería. |
| **7. Auto-Aprendizaje de Trinchera (`learnings.template.md`)** | Registra cuando una corrección o atajo define la forma óptima ("Forma B de Saúl") frente a la genérica ("Forma A"). | Cero divagaciones repetitivas en prompts posteriores. |

</details>


---

## Contacto con el creador

| Comando | Qué hace |
| :--- | :--- |
| `/creador [mensaje]` | Mensaje directo al creador en GitHub, con rutas, IPs y claves borradas antes |
| `/reportar-fallo` | Comparte un fallo que resolviste, sin datos privados |
| `/compartir-skill [nombre]` | Propone una skill tuya para el núcleo, con tus créditos |
| `/enviar-informe` | Informe de aprendizaje (solo lecciones y tipos de error); lo revisas antes de enviarlo |

Todo se envía desde tu navegador y con tu cuenta de GitHub: ves exactamente qué sale antes de pulsar enviar.

---

## Licencia y créditos

- **Código:** [MIT](LICENSE). Si redistribuyes Nova o un derivado, mantén el aviso de copyright y, por favor, el archivo [NOTICE](NOTICE) con la autoría original.
- **Voces Ayla y Marina:** licencia propia, [LICENCIA_VOCES.md](LICENCIA_VOCES.md). Solo dentro de Nova.
- **Skills de terceros:** cada una con su licencia en su carpeta.
- **Uso:** Nova actúa en tu equipo con tu cuenta de Antigravity; según los [términos de Antigravity](https://antigravity.google/terms/), tú eres responsable de lo que hacen tus agentes.

**Agradecimientos:** Google Antigravity y Gemini (plataforma); [obra/superpowers](https://github.com/obra/superpowers) (ingeniería agéntica); [JuliusBrussee/caveman](https://github.com/JuliusBrussee/caveman) (comunicación concisa); [blader/humanizer](https://github.com/blader) (textos sin tono de IA); [GSAP](https://greensock.com/gsap), [Remotion](https://github.com/remotion-dev/remotion) y [OWASP](https://owasp.org); [Diátaxis](https://diataxis.fr), [C4](https://c4model.com) y [Backstage](https://backstage.io) (organización de proyectos).

<details>
<summary><b>Todos los agradecimientos</b></summary>

Nova Agent es un proyecto de código abierto construido con orgullo sobre los hombros de gigantes. Creemos en la transparencia total, sin plumas decorativas ni cajas negras:

| Creador / Proyecto Original | Repositorio / Enlace | Contribución al Ecosistema de Nova Agent |
| :--- | :--- | :--- |
| **Google DeepMind & Gemini Team** | [antigravity.google](https://antigravity.google) | **Plataforma y Motor:** Por crear **Google Antigravity 2.0**, el entorno agéntico multimodal sobre el que corre Nova, y la familia de modelos Gemini. |
| **Jesse Vincent (Obra)** | [`obra/superpowers`](https://github.com/obra/superpowers) | **Filosofía Agéntica:** Por sentar las bases de la ingeniería agéntica moderna (*Systematic Debugging*, *TDD Enforcer* estricto y desacoplamiento de subagentes). |
| **Julius Brussee** | [`JuliusBrussee/caveman`](https://github.com/JuliusBrussee/caveman) | **Eficiencia Extrema:** Por la premisa de comunicación ultraconcisa para la preservación de ventanas de contexto y reducción de latencia. |
| **Blader** | [`blader/humanizer`](https://github.com/blader) | **Cultura Anti-IA:** Por los principios editoriales para erradicar el lenguaje robótico y la arquitectura de servilleta de lecciones (*napkin*). |
| **Meng To & DesignCode Team** | [designcode.io](https://designcode.io) | **Frontend de Autor:** Por inspirar las técnicas avanzadas de maquetación visual, diseño de interacción Awwwards y shaders en Three.js. |
| **GreenSock (GSAP)** | [greensock.com/gsap](https://greensock.com/gsap) | **Animación Web Profesional:** Por el estándar de la industria en micro-movimiento a 60fps en el que se basa nuestra suite oficial GSAP. |
| **Remotion Team** | [`remotion-dev/remotion`](https://github.com/remotion-dev/remotion) | **Vídeo en Código:** Por revolucionar la generación programática de vídeo utilizando React y CSS nativo. |
| **Sameness Design** | [`sameness-design/brand.md`](https://github.com/sameness-design) | **Identidad de Marca Ejecutable:** Por el estándar abierto `brand.md` para empaquetar sistemas de diseño legibles por agentes de IA. |
| **Vercel Labs & Comunidad skills.sh** | [skills.sh](https://skills.sh) / [vercel.com](https://vercel.com) | **Web Interface Guidelines:** Por los estándares de diseño de componentes, micro-interacciones, accesibilidad y Core Web Vitals. |
| **OWASP Foundation** | [owasp.org](https://owasp.org) | **Seguridad Global:** Por los estándares internacionales de mitigación de vulnerabilidades web (OWASP Top 10) aplicados en nuestros centinelas. |
| **Comunidad Awesome Cursorrules** | [`PatrickJS/awesome-cursorrules`](https://github.com/PatrickJS/awesome-cursorrules) | **Ecosistema de Reglas:** Por recopilar y refinar las mejores directrices de desarrollo para frameworks contemporáneos. |
| **Google Flow, Veo y Nano Banana** | [flow.google.com](https://flow.google.com/) | **Fotos y Vídeo con IA (v3.4):** el cerebro de diseño genera fotos y vídeos de muestra con la suscripción de Google de cada usuario, desde su propio navegador. |
| **Diátaxis, C4 Model, ADR, Spring Modulith y Backstage** | [diataxis.fr](https://diataxis.fr) · [c4model.com](https://c4model.com) · [spring.io/projects/spring-modulith](https://spring.io/projects/spring-modulith) · [backstage.io](https://backstage.io) | **Organización de Proyectos (v3.4):** la plantilla profesional de `estructura-proyectos` se inspira en estos estándares (documentación por tipos, diagramas por niveles, registro de decisiones, monolito modular y un dueño por módulo). |
| **Cisco Networking Academy** | [netacad.com](https://www.netacad.com) | **Arquitectura de Redes:** Por los estándares de diseño jerárquico de redes, direccionamiento VLSM y protocolos de enrutamiento. |

</details>

Autor: **Saúl Alexander Martínez Rivas** ([@Luaz2021](https://github.com/Luaz2021)) · Repositorio oficial: [Luaz2021/Nova-Agent-Core-Demo](https://github.com/Luaz2021/Nova-Agent-Core-Demo)
