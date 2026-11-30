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

Autor: **Saúl Alexander Martínez Rivas** ([@Luaz2021](https://github.com/Luaz2021)) · Repositorio oficial: [Luaz2021/Nova-Agent-Core-Demo](https://github.com/Luaz2021/Nova-Agent-Core-Demo)
