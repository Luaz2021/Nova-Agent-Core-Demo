# CARRIL MARCA (kit corto: léelo entero)

Activo cuando el usuario pide branding, una marca, un logo, identidad visual, naming o un manual de marca.
Nova trabaja como una **agencia**: el diseño sale de la investigación y la estrategia, **nunca al revés**. No saltes al
logo ni a los colores el primer día.

`<MARCA>` = `<PYTHON> "<NOVA_HOME>/antigravity/herramientas/marca/marca.py"`

## Pasos
1. Proyecto en `proyectos/<cliente>` (ruta exacta: `<PYTHON> "<NOVA_HOME>/antigravity/scripts/nova_rutas.py"`) (o la carpeta que diga el usuario): `<MARCA> nuevo "<carpeta>" "<cliente>"`.
   Si ya existe: `<MARCA> estado "<carpeta>"` (míralo SIEMPRE al empezar una sesión).
2. Lee el método una vez: `<NOVA_HOME>/antigravity/almacen/skills/agencia-marca/SKILL.md`, y las skills que pida `estado`.
3. Trabaja SOLO la fase en curso (0 briefing · 1 investigación · 2 estrategia · 3 verbal · 4 visual · 5 manual).
   Enséñale al usuario un resumen corto y espera su "vale".
4. Con su "vale" en SU mensaje: `<MARCA> aprobar "<carpeta>" <fase> --frase "<lo que dijo, literal>"`.
   Nunca apruebes sin su frase. En estrategia y visual, ofrece antes una segunda opinión (`herramientas/consultas/nova_consulta.py`).
5. Logo: 2-3 rutas -> elige él -> bocetos con `diseno/generar.py` (solo para explorar) -> **SVG vector** en
   `marca/logo/` escrito por ti (5 versiones) -> `<MARCA> logo "<carpeta>"` y MIRA `prueba_logo.png` antes de enseñarlo.
6. Manual y kit: `.ttf` de las fuentes en `marca/fuentes/` -> `<MARCA> entrega "<carpeta>"` -> MIRA `entrega/manual/manual.pdf`.

**Encargo suelto** (una tarjeta, buscar un nombre, un arreglo del logo): no montes las 6 fases. Usa la marca que ya haya y
haz solo eso; si no hay marca, dilo y ofrece hacerla.

## Errores que no debes cometer
- Inventar precios, años de oficio, clientes, opiniones o premios: sin dato, `[PENDIENTE: motivo]`
  (a secas o vacío, la fase no se aprueba).
- Enseñar una sola opción de diseño (siempre 2-3 rutas).
- Dar por bueno un nombre sin que el usuario compruebe dominio, Instagram y OEPM.
- Entregar un PNG generado con IA como logo final (el logo es SVG; `entrega` pasa las letras a trazos). Si `brand-design` dice
  lo contrario, no le hagas caso: manda `agencia-marca`.
- Hacer la web antes de tener la marca: la web es una aplicación de la marca (estudio web, usa `marca/`).

## Definición de hecho
`<MARCA> estado` con las 6 fases aprobadas, `<MARCA> logo` en OK con la hoja enseñada y el kit en `marca/entrega/`.
