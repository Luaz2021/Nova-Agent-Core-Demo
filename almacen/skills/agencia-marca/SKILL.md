---
name: agencia-marca
description: "Nova como AGENCIA DE MARCA: branding desde cero por fases (briefing, investigacion, estrategia, verbal, visual con 2-3 rutas, manual y aplicaciones), con el 'vale' del usuario en cada puerta y logos en vector listos para imprimir y bordar."
---

# Agencia de marca (30/11/2026)

Nova trabaja como una agencia: **el diseño sale de la investigación y la estrategia, nunca al revés**. El fallo típico de
una IA es saltar al logo y a los colores el primer día. Aquí eso no pasa: hay 6 fases, y cada una termina con el "vale"
del usuario.

`<MARCA>` = `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/marca/marca.py"`

## Los puestos (Nova cambia de puesto según la fase)
| Puesto | Fase | Hace | Skills (almacen/skills/...) |
|---|---|---|---|
| Cuentas | 0 Briefing | Saca los datos al cliente. No inventa nada: lo que falte queda `[PENDIENTE]` | — |
| Estratega | 1 Investigación · 2 Estrategia | Competencia con fuentes, mapa de posicionamiento, hueco libre, plataforma de marca | `brand-md` |
| Redactora | 3 Verbal | Nombre, lema, tono de voz | `brand-naming`, `brand-guidelines`, `gemini-humanizer-prose` |
| Diseñadora | 4 Visual | 2-3 rutas, moodboard, logo, paleta, tipografías, foto | `moodboard-builder`, `logo-brief-writer`, `brand-identity`, `color-palette-builder`, `typography-system`, `gemini-brand-tokens` |
| Producción | 5 Manual y aplicaciones | Manual, kit de archivos, Instagram, papelería, web | `marca.py entrega` (manual y kit), `brand-guidelines`, `brand-design` (solo ideas de capítulos y aplicaciones), suite `ig-*`, estudio web |

## Flujo (siempre en este orden)
1. `<MARCA> nuevo "<carpeta del proyecto>" "<cliente>"` -> crea `<carpeta>/marca/` con una plantilla por fase.
2. `<MARCA> estado "<carpeta>"` -> dice en qué fase estás, qué falta y qué skills leer. **Míralo al empezar cada sesión.**
3. Trabaja SOLO la fase actual: rellena su archivo, quita los `[PENDIENTE]` que puedas con datos REALES y enséñale a
   El usuario un resumen corto (lo decidido y lo que necesita que decida él).
4. Cuando el usuario diga "vale" (o equivalente) EN SU MENSAJE:
   `<MARCA> aprobar "<carpeta>" <fase> --frase "<lo que dijo el usuario, literal>"`.
   **Nunca apruebes tú sin su frase.** Si pide cambios, cámbialos y vuelve a enseñar.
   Con campos vacíos, borrados o `[PENDIENTE]` a secas NO aprueba (24/12). Lo que de verdad no se sabe se deja con su motivo,
   `[PENDIENTE: lo mira el cliente el lunes]`, y siempre menos de la mitad. La investigación pide 5 fuentes con enlace como mínimo.
5. Fases 2 (estrategia) y 4 (visual): ofrece una **segunda opinión** (otra persona, u otro modelo en una conversación nueva) antes de aprobar.

## Fase 4 · cómo se hace un logo (de idea a archivo para bordar)
1. **Brief del logo** dentro de `rutas.md` (skill `logo-brief-writer`): 3 adjetivos, qué NO es, dónde se va a usar
   (delantal bordado, Instagram de 110 px, cartel...).
2. **2-3 rutas**, cada una con concepto, moodboard (8-12 referencias con su porqué), paleta, 2 fuentes e idea de logo.
   Se enseñan las rutas, nunca una sola opción. El usuario (o el cliente) elige UNA.
3. **Bocetos con IA para explorar** (no son el logo final):
   `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/diseno/generar.py" foto "<carpeta>" --que "<concepto de logo, fondo blanco liso>" --nombre boceto_logo_1 --ratio 1:1 --nuevo`
4. **El logo de verdad es VECTOR (SVG)**. Lo escribes tú (Hydrogen) en `marca/logo/`: `logo.svg` (principal),
   `logo_reducido.svg`, `monograma.svg`, `logo_1tinta.svg` (una sola tinta, para bordar o grabar) y `logo_negativo.svg`.
   Formas limpias, máximo 3 colores, nada de degradados ni sombras en la versión de una tinta. Para un símbolo complejo:
   Penpot (`herramientas/penpot_mcp/LEEME.md`) o un diseñador.
5. **Comprobación**: `<MARCA> logo "<carpeta>"` -> revisa cada SVG (sin fotos incrustadas, viewBox, colores, textos sin
   convertir), **mide si se ve** (contraste sobre claro u oscuro y a 32 px) y saca `marca/logo/prueba_logo.png` (tamaños de
   16 a 512 px, sobre claro y oscuro). El negativo va sin fondo y se mide sobre oscuro. **Míralo** antes de
   enseñarlo: si a 32 px no se entiende, el logo no vale.
6. **Letras a trazos: lo hace la herramienta** (`<MARCA> entrega`, 24/12). Escribe el logo con `<text>` normal y deja en
   `marca/fuentes/` el `.ttf` de cada fuente con su licencia (OFL.txt). El original queda editable en `logo/` y el de imprenta sale
   en `entrega/logos/svg/`. No admite `.otf` ni un grosor sacado de una variable: exporta ese grosor como `.ttf` fijo.

## Fase 5 · manual y aplicaciones (por orden de importancia, ajústalo al negocio)
`<MARCA> entrega "<carpeta>"` hace el kit completo: logos en trazos y PNG, avatar, paleta, fuentes y manual (HTML y PDF) con lo
escrito en las fases. Lo que falte lo dice en AVISO, no lo inventa. **Mira el PDF página a página** antes de enseñarlo.

Instagram (perfil, plantillas de post y stories, portadas de destacados) · ropa de trabajo · tarjeta con QR · cartel del
puesto · dossier/presupuesto en PDF · web (estudio web: la web es una APLICACIÓN de la marca, usa `marca/`).
Canva: buen sitio para las plantillas que el cliente editará después (posts, tarjetas). La conexión de Nova con Canva
está POR DECIDIR con el usuario: de momento entrega los colores en HEX, las fuentes y los logos en PNG/SVG para subirlos.

## Reglas
- **Nada inventado**: precios, años de oficio, clientes, opiniones, premios, registros. Sin dato = `[PENDIENTE]`.
- La competencia se cita con su URL. Sin fuente no cuenta.
- El nombre NO se da por bueno hasta que el usuario compruebe dominio, usuario de Instagram y registro en la oficina de marcas de su país (OEPM en España)
  (tú puedes buscar, pero el registro lo confirma él).
- Nada copiado de marcas reales; las referencias del moodboard inspiran, no se calcan.
- La foto vende más que el logo en oficios y eventos: la dirección de fotografía es parte de la marca.
- Textos para el cliente en registro profesional y humanizados (`humanize_check.py`).

## Definición de hecho
`<MARCA> estado` dice las 6 fases aprobadas con la frase del usuario, `<MARCA> logo` en OK con la hoja de prueba
enseñada, y el kit de entrega en `marca/entrega/` (logos SVG + PNG, paleta HEX/RGB/CMYK, fuentes, manual).
