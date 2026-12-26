r"""
NOVA · PIEZAS DEL ESTUDIO DE DISENO (22/12/2026, Claude). Lo usa estudio_diseno.py; no se llama a mano.

No son pasos ni frenos nuevos: son comprobaciones que se suman al mensaje de pasos que ya existian, para que Nova vea de una
vez TODO lo que falta.
  - carpetas: 1_legado, 2_versiones (coordinacion, pruebas, v1_web) y 3_final; el estudio vive en 2_versiones\v1_web.
  - marca: estrategia, voz, identidad, logo + negativo y aplicaciones. Se pide en `direccion_arte`.
  - estructura: preguntas del visitante, forma del relato y una maqueta por seccion. Se pide en `direccion_arte`.
  - tecnicas: 1-4 tecnicas con su porque y un dato literal de su receta. Se pide en `momento_firma` y se busca en `construir`.
  - soporte: web | movil | escritorio. En apps la critica trabaja con capturas REALES de la app.
"""

from __future__ import annotations

import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import AG, contraste, delta_e, hex_rgb, leer_json, normal  # noqa: E402

AQUI = Path(__file__).resolve().parent
GUIA_MARCA = AQUI / "GUIA_ESTRUCTURA_Y_MARCA.md"
TECNICAS = AQUI / "kit_premium_3d" / "TECNICAS_AWWWARDS_01-12.md"
RECETARIO = AG / "almacen" / "biblioteca_web" / "recetario"
ENC = "utf-8-sig"
PEND = "[PENDIENTE]"


# ------------------------------------------------------------------------------------------------ carpetas
TRES = ("1_legado", "2_versiones", "3_final")
LEEME_RAIZ = """# {nombre}

**Tipo:** (propio | cliente | trabajo: lo dice el usuario)

- `1_legado/`: marca, material del cliente o generado con IA y referencias. Solo se añade.
- `2_versiones/`: aquí se trabaja, una carpeta por versión (`v1_web`, `v2_...`). `coordinacion/` guarda los .md entre IAs y
  `pruebas/` el QA, SEO, legal, seguridad y accesibilidad.
- `3_final/`: COPIA de la versión que el usuario aprueba. Nunca se edita directamente.

Versión en curso: `{version}`
"""


def en_versiones(carpeta: Path) -> bool:
    return Path(carpeta).parent.name.lower() == "2_versiones"


def raiz_proyecto(carpeta: Path) -> Path:
    carpeta = Path(carpeta)
    return carpeta.parent.parent if en_versiones(carpeta) else carpeta


def nombre_proyecto(carpeta: Path) -> str:
    """Nombre para el registro: el del proyecto, no `v1_web`. Un estudio ya empezado conserva el que tenga apuntado."""
    est = leer_json(Path(carpeta) / "diseno" / "estado_estudio.json", None)
    if isinstance(est, dict) and est.get("proyecto"):
        return str(est["proyecto"])
    return raiz_proyecto(carpeta).name


def _tiene_estudio(p: Path) -> bool:
    return (p / "diseno" / "estado_estudio.json").is_file()


def _num_version(p: Path) -> int:
    m = re.match(r"v(\d+)", p.name, re.I)
    return int(m[1]) if m else -1


def resolver(carpeta: Path) -> Path:
    """Acepta la raiz del proyecto o la carpeta de la version: devuelve donde esta el estudio (la version mas alta que lo tenga)."""
    carpeta = Path(carpeta)
    if _tiene_estudio(carpeta) or not (carpeta / "2_versiones").is_dir():
        return carpeta
    con = [p for p in (carpeta / "2_versiones").iterdir() if p.is_dir() and _tiene_estudio(p)]
    return max(con, key=lambda p: (_num_version(p), p.name)) if con else carpeta


def preparar_carpetas(carpeta: Path) -> Path:
    """Carpeta de trabajo del estudio. En un proyecto nuevo crea las 3 carpetas; un proyecto que ya tiene web o estudio en la raiz
    no se reordena (no se mueve nada de nadie)."""
    carpeta = Path(carpeta)
    if en_versiones(carpeta) or (carpeta / "diseno").is_dir() or (carpeta / "index.html").exists() or (carpeta / "package.json").exists():
        return carpeta
    ya = resolver(carpeta)
    if ya != carpeta:
        return ya
    for rel in ("1_legado/marca", "1_legado/material_cliente", "1_legado/referencias", "2_versiones/coordinacion", "2_versiones/pruebas", "3_final"):
        (carpeta / rel).mkdir(parents=True, exist_ok=True)
    n = max([_num_version(p) for p in (carpeta / "2_versiones").iterdir() if p.is_dir()] + [0]) + 1
    trabajo = carpeta / "2_versiones" / f"v{n}_web"
    trabajo.mkdir(parents=True, exist_ok=True)
    if not (carpeta / "AGENTS.md").exists():
        (carpeta / "AGENTS.md").write_text(LEEME_RAIZ.format(nombre=carpeta.name, version=f"2_versiones/{trabajo.name}"), encoding="utf-8")
    return trabajo


# ------------------------------------------------------------------------------------------------ marca
def dir_marca(carpeta: Path) -> Path:
    """marca\\ de la version si existe; si el proyecto lleva 3 carpetas, 1_legado\\marca; si no, <carpeta>\\marca."""
    carpeta = Path(carpeta)
    if (carpeta / "marca").is_dir() or not en_versiones(carpeta):
        return carpeta / "marca"
    return raiz_proyecto(carpeta) / "1_legado" / "marca"


PLANTILLAS_MARCA = {
    "estrategia.md": f"""# Estrategia de marca
Posicionamiento: {PEND}
La verdad del negocio: {PEND}
Es: {PEND}
No es: {PEND}

<!-- Posicionamiento: "Para [quién] que [necesidad], [marca] es [qué] que [diferencia], a diferencia de [alternativa]".
La verdad: lo que este negocio tiene y los demás no (oficio, lugar, método). Es / No es: 3 adjetivos cada uno, separados por comas. -->
""",
    "voz.md": f"""# Voz
Cómo habla: {PEND}
Lema: {PEND}
Por qué se llama así: {PEND}

## Diría
- {PEND}

## Nunca diría
- {PEND}

<!-- Lema de 2 a 6 palabras. 5 frases en cada lista, de las que irían tal cual en la web, un cartel o un mensaje. -->
""",
    "identidad.json": json.dumps({
        "origen": "estudio",
        "paleta": [{"hex": "", "uso": "60 | 30 | 10", "porque": PEND}],
        "fuentes": {"titulares": {"familia": "", "porque": PEND}, "texto": {"familia": "", "porque": PEND}},
        "fotografia": {"luz": PEND, "encuadre": PEND, "coletilla_prompt": PEND},
        "movimiento": PEND}, ensure_ascii=False, indent=2) + "\n",
    "aplicaciones.md": f"""# Aplicaciones
- {PEND}

<!-- 3 o más piezas que saldrán con esta misma identidad (web, carta, cartel, post, bolsa...) y qué lleva cada una. -->
""",
}


def crear_marca(carpeta: Path) -> Path:
    m = dir_marca(carpeta)
    m.mkdir(parents=True, exist_ok=True)
    for n, t in PLANTILLAS_MARCA.items():
        if not (m / n).exists():
            (m / n).write_text(t, encoding="utf-8")
    return m


def _leer(p: Path) -> str:
    try:
        return re.sub(r"<!--.*?-->", "", p.read_text(encoding=ENC, errors="replace"), flags=re.S)
    except OSError:
        return ""


def _campo(texto: str, *claves: str) -> str:
    """Valor de `Clave: valor`, con o sin guion y negritas (tambien vale el formato de las plantillas de agencia-marca)."""
    for lin in texto.splitlines():
        m = re.match(r"^\s*(?:[-*]\s+)?\**\s*([^:]{2,70}?)\s*:\s*\**\s*(.*)$", lin)
        if m and PEND not in m[2] and any(normal(m[1]).replace("*", "").strip().startswith(normal(c)) for c in claves):
            return m[2].strip(" *")
    return ""


def _lista(texto: str, titulo: str) -> list[str]:
    m = re.search(rf"^##\s+{titulo}[^\n]*\n(.*?)(?=^##\s|\Z)", texto, re.S | re.M | re.I)
    return [x.strip() for x in re.findall(r"^\s*(?:[-*]|\d+[.)])\s+(\S.*)$", m[1], re.M) if PEND not in x] if m else []


def _svg_ok(p: Path) -> str:
    """'' si el svg vale; si no, que le pasa."""
    try:
        r = ET.parse(p).getroot()
    except (OSError, ET.ParseError):
        return "no se puede leer como SVG"
    if not r.tag.endswith("svg") or not r.get("viewBox"):
        return "no tiene viewBox"
    dibujo = [e for e in r.iter() if str(e.tag).rsplit("}", 1)[-1] in ("path", "text", "circle", "ellipse", "polygon", "polyline", "line")]
    return "" if dibujo else "está vacío (sin trazos ni letras)"


def paleta_cliente(carpeta: Path) -> list[str]:
    """Colores de marca que justifican un color aunque no salga de las imagenes. La identidad que se crea DENTRO del estudio
    (`"origen": "estudio"`) no cuenta: seria la propia paleta declarada dandose la razon."""
    import paleta_imagenes as PI
    for base in (Path(carpeta), dir_marca(carpeta)):
        for rel in ("marca/identidad.json", "identidad.json", "diseno/marca/identidad.json"):
            d = leer_json(base / rel, None)
            if d is not None:
                return [] if isinstance(d, dict) and d.get("origen") == "estudio" and PI.localizar_medios(carpeta) else PI.paleta_marca(base)
    return []


def buscar_logo(m: Path, negativo: bool) -> Path | None:
    for d in (m, m / "logo"):
        for p in sorted(d.glob("*.svg")) if d.is_dir() else []:
            if ("negativ" in p.stem.lower()) == negativo and p.stem.lower().startswith("logo"):
                return p
    return None


def faltas_marca(carpeta: Path, display: str = "") -> list[tuple[str, str]]:
    """Una linea por archivo de marca con todo lo que le falta."""
    m, f = dir_marca(carpeta), []

    def falta(nombre: str, que: list[str]) -> None:
        if que:
            f.append((f"marca\\{nombre}: falta {'; '.join(que)}", f"Rellénalo en {m / nombre}"))

    t = _leer(m / "estrategia.md")
    q = []
    if len(_campo(t, "posicionamiento")) < 60:
        q.append("el posicionamiento en 1 frase (para quién, qué es, qué lo diferencia)")
    if len(_campo(t, "la verdad")) < 30:
        q.append("la verdad del negocio")
    es, noes = _campo(t, "es", "personalidad"), _campo(t, "no es", "personalidad")
    if len([x for x in re.split(r"[,;]| y ", es) if x.strip()]) < 3 or len([x for x in re.split(r"[,;]| y ", noes) if x.strip()]) < 3:
        q.append("3 adjetivos que es y 3 que no es")
    falta("estrategia.md", q)

    t = _leer(m / "voz.md")
    q = []
    if len(_campo(t, "como habla")) < 20:
        q.append("cómo habla")
    if not 2 <= len(_campo(t, "lema", "tagline").split()) <= 6:
        q.append("el lema de 2 a 6 palabras")
    for tit, nom in ((r"(?:s[ií]\s+)?dir[ií]a", "que diría"), (r"nunca", "que nunca diría")):
        n = len(_lista(t, tit))
        if n < 5:
            q.append(f"{5 - n} de las 5 frases {nom}")
    falta("voz.md", q)

    q, idn = [], leer_json(m / "identidad.json", None)
    if not isinstance(idn, dict):
        q.append("un JSON válido")
    else:
        pal = [x for x in (idn.get("paleta") or []) if isinstance(x, dict)] if isinstance(idn.get("paleta"), list) else []
        buenos = [x for x in pal if hex_rgb(str(x.get("hex", ""))) and len(str(x.get("porque", ""))) >= 15 and PEND not in str(x.get("porque"))]
        if len(buenos) < 3:
            q.append(f"3 colores con su hex y su porqué (hay {len(buenos)})")
        fu = idn.get("fuentes") if isinstance(idn.get("fuentes"), dict) else {}
        fams = {k: str((fu.get(k) or {}).get("familia", "") if isinstance(fu.get(k), dict) else fu.get(k) or "") for k in ("titulares", "texto")}
        if not all(fams.values()):
            q.append("las 2 fuentes (titulares y texto)")
        elif display and re.sub(r"\W", "", normal(display)) != re.sub(r"\W", "", normal(fams["titulares"])):
            q.append(f"que la fuente de titulares sea la del concepto elegido («{display}», no «{fams['titulares']}»)")
        foto = json.dumps(idn.get("fotografia") or "", ensure_ascii=False)
        if len(foto) < 40 or PEND in foto:
            q.append("el estilo de foto")
        mov = str(idn.get("movimiento") or "")
        if len(mov) < 12 or PEND in mov:
            q.append("el movimiento de marca en 1 frase")
    falta("identidad.json", q)

    pos, neg, q = buscar_logo(m, False), buscar_logo(m, True), []
    for p, nom in ((pos, "logo.svg"), (neg, "logo_negativo.svg")):
        mal = _svg_ok(p) if p else "no existe"
        if mal:
            q.append(f"{nom} ({mal})")
    if not q and pos.read_bytes() == neg.read_bytes():
        q.append("que el negativo sea distinto del normal (para fondo oscuro)")
    if q:
        f.append((f"marca\\: falta {'; '.join(q)}", f"Wordmark propio en SVG con viewBox, en {m}; el negativo es el mismo dibujo para fondo oscuro"))

    n = len([x for x in re.findall(r"^\s*(?:[-*]\s+|\|\s*\d+\s*\|)(\S.*)$", _leer(m / "aplicaciones.md"), re.M) if PEND not in x])
    falta("aplicaciones.md", [f"{3 - n} piezas más (mínimo 3)"] if n < 3 else [])
    return f


# ------------------------------------------------------------------------------------------------ estructura
FORMAS = ("proceso", "ritual", "oficio", "lugar", "coleccion", "un dia", "transformacion", "prueba", "herencia", "elige el tuyo")
PLANTILLA_ESTRUCTURA = """
## Estructura
Forma del relato:
-
-
-
-
"""
AYUDA_ESTRUCTURA = f"""`## Estructura`: el esqueleto sale del negocio. Lee {GUIA_MARCA} (partes A y B, 5 minutos): de ahí salen esta sección y la carpeta de marca.
`Forma del relato:` una de {", ".join(FORMAS)}. Después 4 a 7 líneas en orden: `- ¿Pregunta del visitante? | Sección: nombre | Maqueta: cómo se compone`.
Cada sección responde UNA pregunta real de quien entra y ninguna maqueta se repite.
MARCA: rellena también la carpeta de marca (ya tiene sus plantillas); se comprueba junto con este archivo."""


def seccion(texto: str, titulo: str) -> str | None:
    m = re.search(rf"^##\s+{titulo}[^\n]*\n(.*?)(?=^##\s|\Z)", re.sub(r"<!--.*?-->", "", texto, flags=re.S), re.S | re.M | re.I)
    return m[1] if m else None


def forma_relato(texto: str) -> str:
    v = normal(_campo(seccion(texto, "Estructura") or "", "forma del relato"))
    return next((x for x in FORMAS if v.startswith(x)), "")


def faltas_estructura(texto: str) -> list[tuple[str, str]]:
    s = seccion(texto, "Estructura")
    ayuda = f"`- ¿Pregunta? | Sección: nombre | Maqueta: cómo se compone` ({GUIA_MARCA.name}, parte B)"
    if s is None:
        return [("Falta la sección «Estructura» en direccion_arte.md", "Añade `## Estructura` con `Forma del relato:` y 4 a 7 líneas " + ayuda)]
    q = []
    if not forma_relato(texto):
        q.append("la forma del relato (" + ", ".join(FORMAS) + ")")
    filas = [x for x in re.findall(r"^\s*[-*]\s+(\S.*)$", s, re.M) if "forma del relato" not in normal(x)]
    buenas, maquetas = 0, []
    for x in filas:
        sec, maq = re.search(r"secci[oó]n\s*:\s*([^|]{3,})", x, re.I), re.search(r"maqueta\s*:\s*([^|]{8,})", x, re.I)
        if "?" in x.split("|")[0] and sec and maq:
            buenas += 1
            maquetas.append(normal(maq[1]).strip())
    if buenas < 4:
        q.append(f"{4 - buenas} secciones más con pregunta, sección y maqueta (mínimo 4)")
    if len(set(maquetas)) < len(maquetas):
        q.append("que ninguna maqueta se repita")
    return [("Estructura: falta " + "; ".join(q), ayuda)] if q else []


def cursivas_de_adorno(raiz) -> tuple[int, int]:
    """(titulares h1-h3 con una parte, no todo, en <em> o <i>; total de titulares). `raiz` es un Nodo de estudio_diseno.
    Una palabra extranjera marcada con `lang` va en cursiva por ortografía y no cuenta."""
    tit = [n for n in raiz.sub() if n.tag in ("h1", "h2", "h3") and n.texto_total().strip()]

    def parcial(n) -> bool:
        cur = " ".join(x.texto_total() for x in n.sub() if x.tag in ("em", "i") and not x.attrs.get("lang")).split()
        return 0 < len(cur) < len(n.texto_total().split())
    return sum(parcial(n) for n in tit), len(tit)


# ------------------------------------------------------------------------------------------------ tecnicas
def _plano(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[«»“”\"'‘’`*]", "", normal(t))).strip()


def catalogo_tecnicas() -> dict[str, dict]:
    """{id: {titulo, que, receta(texto), ruta}} de las tecnicas de Awwwards (T1..T16) y del recetario."""
    cat: dict[str, dict] = {}
    try:
        txt = TECNICAS.read_text(encoding=ENC, errors="replace")
    except OSError:
        txt = ""
    for m in re.finditer(r"^## (T\d+) · ([^\n]+)\n(.*?)(?=^## |^---|\Z)", txt, re.S | re.M):
        cat[m[1].lower()] = {"titulo": m[2].strip(), "receta": m[3], "ruta": f"{TECNICAS} (línea {txt[:m.start()].count(chr(10)) + 1})"}
    for x in leer_json(RECETARIO / "indice.json", []) or []:
        if isinstance(x, dict) and x.get("id"):
            leeme = RECETARIO / x["id"] / "LEEME.md"
            cat[x["id"].lower()] = {"titulo": x.get("nombre", ""), "ruta": str(leeme),
                                    "receta": leeme.read_text(encoding=ENC, errors="replace") if leeme.is_file() else ""}
    return cat


def ayuda_tecnicas() -> str:
    lin = "\n".join(f"  {k.upper() if re.fullmatch(r't[0-9]+', k) else k}: {v['titulo']}" for k, v in catalogo_tecnicas().items())
    return f"""`## Técnicas`: de 2 a 4 (en nivel normal vale con 1), elegidas por lo que cuenta ESTE negocio; todas a la vez es una demo de efectos.
Una línea por técnica: `- T4 | Por qué: qué del negocio pide esta técnica | Dónde: sección de la web | Receta: un dato copiado tal cual de su receta`.
Al construir, el elemento que la lleva se marca con `data-tecnica="T4"`. Abre solo las recetas que elijas:
{TECNICAS} (T1 a T16) y {RECETARIO}\\<id>\\LEEME.md. Catálogo:
{lin}"""


PLANTILLA_TECNICAS = "\n## Técnicas\n-\n-\n"


def tecnicas_de(texto: str) -> list[dict]:
    """[{id, por que, donde, receta}] de la seccion `## Tecnicas`."""
    res = []
    for x in re.findall(r"^\s*[-*]\s+(\S.*)$", seccion(texto, "T[ée]cnicas") or "", re.M):
        partes = [p.strip() for p in x.split("|")]
        d = {"id": re.split(r"[\s·:(]", partes[0].strip("`* "))[0].strip("`*").lower()}
        for p in partes[1:]:
            k, _, v = p.partition(":")
            d[normal(k).strip()] = v.strip()
        res.append(d)
    return res


def faltas_tecnicas(texto: str, nivel: str, idea: str = "", app: bool = False) -> list[tuple[str, str]]:
    cat, tec, f = catalogo_tecnicas(), tecnicas_de(texto), []
    minimo = 0 if app else 1 if nivel == "normal" else 2  # las tecnicas del catalogo son de webs con scroll
    formato = "`- T4 | Por qué: ... | Dónde: ... | Receta: dato copiado de su receta`"
    if not minimo <= len(tec) <= 4:
        f.append((f"Técnicas: hay {len(tec)} y el nivel {nivel} pide de {minimo} a 4", f"En `## Técnicas` de momento_firma.md, {formato}. Catálogo: {TECNICAS}"))
    base = {p[:5] for p in re.findall(r"[a-z0-9]{5,}", normal(idea))}
    for t in tec:
        c = cat.get(t["id"])
        if not c:
            f.append((f"Técnica «{t['id']}» no está en el catálogo", "Usa T1 a T16 o un id del recetario"))
            continue
        q, pq = [], t.get("por que", "")
        if len(pq) < 30 or (base and not {p[:5] for p in re.findall(r"[a-z0-9]{5,}", normal(pq))} & base):
            q.append("el porqué ligado a la idea de esta web")
        if len(t.get("donde", "")) < 4:
            q.append("dónde va")
        rec = _plano(t.get("receta", ""))
        if len(rec) < 12 or rec not in _plano(c["receta"]):
            q.append("un dato copiado literal de su receta (12+ caracteres)")
        if q:
            f.append((f"Técnica {t['id'].upper()}: falta {'; '.join(q)}", f"Receta: {c['ruta']}"))
    ids = [t["id"] for t in tec]
    if len(set(ids)) < len(ids):
        f.append(("Hay técnicas repetidas", "Una línea por técnica"))
    return f


def faltas_tecnicas_web(texto_momento: str, codigo: str) -> list[tuple[str, str]]:
    """Las tecnicas elegidas tienen que estar en la web: cada una marcada con data-tecnica. Un estudio anterior sin la seccion no falla."""
    marcas = {x.lower() for v in re.findall(r"data-tecnica\s*=\s*[{\"'`]+([^\"'`}]+)", codigo) + re.findall(r"dataset\.tecnica\s*=\s*[\"'`]([^\"'`]+)", codigo)
              for x in re.split(r"[\s,]+", v) if x}
    faltan = [t["id"].upper() if re.fullmatch(r"t\d+", t["id"]) else t["id"] for t in tecnicas_de(texto_momento) if t["id"] not in marcas]
    if not faltan:
        return []
    return [(f"Técnicas elegidas que no están en la web: {', '.join(faltan)}",
             f"Constrúyelas y marca su elemento con `data-tecnica=\"{faltan[0]}\"`, o cámbialas en momento_firma.md si has decidido otra cosa")]


# ------------------------------------------------------------------------------------------------ soporte: apps movil y escritorio
SOPORTES = ("web", "movil", "escritorio")
AMBOS = "movil+escritorio"  # 23/12: una sola app con un diseño propio para cada uno
CAPTURAS_APP = "capturas_app"
MIN_PANTALLAS = 5
MIN_IMAGENES_APP = {"normal": 0, "chill": 2, "top": 4, "premium": 6}
CODIGO_APP = (".py", ".kt", ".kts", ".java", ".dart", ".swift", ".tsx", ".jsx", ".ts", ".js", ".vue", ".svelte", ".xaml", ".cs", ".qml", ".xml", ".css", ".html")
FUERA_APP = {"node_modules", "build", "dist", ".gradle", ".git", "__pycache__", ".venv", "venv", "diseno", "marca", ".dart_tool", "test", "tests"}


def leer_soporte(texto: str) -> str | None:
    """'web' si no dice nada (estudios anteriores); AMBOS si pide móvil y escritorio; None si lo que pone no vale."""
    m = re.search(r"^\s*Soporte\s*:[ \t]*(.*)$", re.sub(r"<!--.*?-->", "", texto, flags=re.S), re.M | re.I)
    v = normal(m[1]).strip(" `.") if m else ""
    if not v or v in SOPORTES:
        return v or "web"
    partes = {x for x in re.split(r"[\s,;/|+]+|\by\b", v) if x}
    return AMBOS if partes in ({"movil", "escritorio"}, {"ambos"}) else None


def soporte_de(carpeta: Path) -> str:
    try:
        return leer_soporte((Path(carpeta) / "diseno" / "idea.md").read_text(encoding=ENC, errors="replace")) or "web"
    except OSError:
        return "web"


def codigo_app(carpeta: Path) -> list[Path]:
    carpeta, res = Path(carpeta), []
    pila = [carpeta]
    while pila and len(res) < 1500:
        d = pila.pop()
        for p in sorted(d.iterdir()):
            if p.is_dir():
                if p.name.lower() not in FUERA_APP:
                    pila.append(p)
            elif p.suffix.lower() in CODIGO_APP:
                res.append(p)
    return res


AYUDA_PASO_APP = {
    "conceptos": "Es una APP: añade a cada concepto `Pantalla: título | fila | fila | fila | botón principal` con textos reales de la pantalla que más se usa; "
                 "la lámina la dibuja en móvil y en escritorio con su paleta y sus fuentes.",
    "lista_planos": "Es una APP: si no va a llevar imágenes y el nivel no pide ninguna, basta con una línea `Sin planos: <por qué y con qué se resuelve lo visual>`.",
    "momento_firma": "Es una APP: las técnicas del catálogo son de webs con scroll; `## Técnicas` es opcional. Cuenta aquí el gesto que más se repite.",
}


def html_pantalla_app(c: dict, soporte: str, tinta: str, fondo: str, acento: str, sobre_acento: str) -> str:
    """La pantalla principal del concepto dibujada en móvil y/o escritorio (para la lámina de una app). Textos de `Pantalla:`, o del recorrido si falta."""
    import html as H
    trozos = [x.strip() for x in c.get("pantalla", "").split("|") if x.strip()]
    if len(trozos) < 3:
        pasos = [re.sub(r"^\s*\d+[.)]\s*", "", x)[:70] for x in c.get("recorrido", "").splitlines() if x.strip()]
        trozos = ["Pantalla principal", *(pasos or ["Fila", "Fila", "Fila"]), "Acción principal"]
    titulo, filas, boton = trozos[0], trozos[1:-1][:5], trozos[-1]
    e = H.escape
    sup = next((p for p in re.findall(r"#[0-9A-Fa-f]{6}", c.get("paleta", "")) if p.upper() not in (fondo.upper(), acento.upper(), tinta.upper())), fondo)
    # el segundo color de la paleta solo sirve de superficie si la tinta se lee encima
    if hex_rgb(sup) and contraste(hex_rgb(sup), hex_rgb(tinta)) < 4.5:
        sup = fondo
    lista = "".join(f'<div class="fi{" on" if i == 0 else ""}">{e(f)}</div>' for i, f in enumerate(filas))
    btn = f'<div class="bt">{e(boton)}</div>'
    movil = f'<div class="tel"><h2>{e(titulo)}</h2>{lista}{btn}</div>' if "movil" in soporte else ""
    esc = (f'<div class="ven"><div class="iz"><h2>{e(titulo)}</h2>{lista}</div><div class="de"><h3>{e(filas[0])}</h3>'
           f'<p>{e(" · ".join(filas[1:3]))}</p>{btn}</div></div>') if "escritorio" in soporte else ""
    css = (f'.app{{position:absolute;left:36px;right:36px;top:76px;height:560px;display:flex;gap:24px;align-items:center;justify-content:center}}'
           f'.tel{{width:250px;height:541px;flex:none;border:6px solid {tinta}30;border-radius:30px;padding:26px 14px 14px;display:flex;flex-direction:column;gap:9px;overflow:hidden}}'
           f'.ven{{flex:1;height:{400 if movil else 520}px;border:1px solid {tinta}40;border-radius:8px;display:flex;overflow:hidden}}'
           f'.iz{{width:52%;padding:20px;display:flex;flex-direction:column;gap:9px;border-right:1px solid {tinta}30}}.de{{flex:1;padding:20px;background:{sup};display:flex;flex-direction:column;gap:14px}}'
           f'.app h2{{font-family:"{c.get("display", "").strip()}",serif;font-size:27px;line-height:1.1;margin-bottom:6px}}.app h3{{font-family:"{c.get("display", "").strip()}",serif;font-size:21px;line-height:1.2}}'
           f'.app p{{font-size:14px;line-height:1.5}}.fi{{background:{sup};border:1px solid {tinta}26;padding:11px 12px;font-size:14px;line-height:1.3}}.fi.on{{border-color:{acento}}}'
           f'.bt{{margin-top:auto;background:{acento};color:{sobre_acento};font-weight:700;font-size:16px;text-align:center;padding:15px 10px}}')
    return f'<style>{css}</style><div class="app">{movil}{esc}</div>'


def python_flet() -> str:
    """El Python que tiene Flet (el de Nova no lo lleva): entornos en la carpeta de datos local de cada sistema."""
    if sys.platform == "win32":
        if not os.environ.get("LOCALAPPDATA"):
            return ""
        base, dentro = Path(os.environ["LOCALAPPDATA"]) / "Nova", "Scripts/python.exe"
    elif sys.platform == "darwin":
        base, dentro = Path.home() / "Library" / "Application Support" / "Nova", "bin/python"
    else:
        base, dentro = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "nova", "bin/python"
    return next((str(p) for p in sorted((base / "entornos").glob(f"flet-*/{dentro}"), reverse=True)), "")


def ayuda_app(carpeta: Path, soporte: str) -> str:
    d = Path(carpeta) / "diseno" / CAPTURAS_APP
    movil, esc = "390x844 (o las del móvil)", "1440x900 y dos de ellas también con la ventana estrecha (1024 o menos)"
    medida = f"{movil} y OTRAS TANTAS a {esc}, con el ancho en el nombre; por cada juego" if soporte == AMBOS else movil if soporte == "movil" else esc
    return (f"Capturas REALES de la app en marcha en {d}, `<pantalla>.png`, a {medida}: {MIN_PANTALLAS}+ pantallas y al menos una "
            f"con `vacio` o `error` en el nombre. Flet o web: revisar_interfaz.py --url ... --salida; Android: adb exec-out screencap -p"
            + (f". Una app de Flet se arranca con {python_flet()} (el Python de Nova no tiene Flet)" if python_flet() else ""))


def faltas_codigo_app(carpeta: Path, display: str) -> list[tuple[str, str]]:
    cod = codigo_app(carpeta)
    if not cod:
        return [("No hay código de la app en la carpeta", f"Construye la app en {carpeta}")]
    junto = re.sub(r"[^a-z0-9]", "", normal("".join(p.read_text(encoding="utf-8", errors="replace") for p in cod if p.stat().st_size < 600_000)))
    if display and re.sub(r"[^a-z0-9]", "", normal(display)) not in junto:
        return [(f"La display elegida «{display}» no aparece en el código de la app", "Incluye la fuente en la app y úsala en los titulares")]
    if display and not fuente_en_app(carpeta, display, cod):
        locales = sorted({p.stem.split("-")[0] for p in (AQUI / "kits").glob("*/fuentes/*.ttf")})
        return [(f"La app nombra «{display}» pero no lleva la fuente: se verá con una de sistema",
                 "Mete su archivo (.ttf/.otf) en la app y regístralo (en Flet: `page.fonts = {\"" + display + "\": \"fuentes/archivo.ttf\"}` y `assets_dir` en ft.app)"
                 + (f". Sin descargar nada hay en {AQUI / 'kits'}: {', '.join(locales)}; si usas una de ellas, cambia también `Display:` en conceptos.md" if locales else ""))]
    return []


def fuente_en_app(carpeta: Path, display: str, cod: list[Path]) -> bool:
    """¿La app lleva de verdad la fuente? Un archivo con su nombre, o una carga en el código (Google Fonts, @font-face con url)."""
    limpio = lambda t: re.sub(r"[^a-z0-9]", "", normal(t))  # noqa: E731
    d = limpio(display)
    for raiz, dirs, nombres in os.walk(carpeta):
        dirs[:] = [x for x in dirs if x.lower() not in FUERA_APP]
        if any(n.lower().endswith((".ttf", ".otf", ".woff", ".woff2")) and d in limpio(n) for n in nombres):
            return True
    for p in cod:
        if p.stat().st_size < 600_000:
            for m in re.finditer(r"fonts\.googleapis\.com/[^\s\"')]+|GoogleFonts\.\w+|https?://[^\s\"')]+\.(?:ttf|otf|woff2?)|@fontsource[^\s\"')]*", p.read_text(encoding="utf-8", errors="replace"), re.I):
                if d in limpio(m[0]):
                    return True
    return False


def pantalla_rota(im) -> bool:
    """La pantalla de error de Flet: fondo liso y una franja rosa (#FFDAD6) con «There was an error while processing your request». No es una pantalla de la app."""
    from collections import Counter
    m = im.convert("RGB").resize((160, max(1, round(160 * im.size[1] / im.size[0]))), 0)
    cuenta = Counter(m.getdata())
    n = m.width * m.height
    rosa = sum(q for c, q in cuenta.items() if delta_e(c, (255, 218, 214)) < 4) / n
    return cuenta.most_common(1)[0][1] / n > 0.85 and 0.005 < rosa < 0.15


def _es_vertical(p: Path) -> bool:
    from PIL import Image
    try:
        with Image.open(p) as im:
            return im.size[1] > im.size[0]
    except OSError:
        return True


def revisar_capturas_app(carpeta: Path, soporte: str, fondo: str = "", acento: str = "", vertical: bool | None = None) -> tuple[list[str], list[str], list[Path]]:
    """(fallos, oks, capturas validas): numero, medidas, estados, que no sean viejas y que los colores declarados se vean de verdad.
    Con AMBOS se revisa cada juego por separado: las verticales como móvil y las apaisadas como escritorio."""
    from PIL import Image
    if soporte == AMBOS:
        r = [(n, revisar_capturas_app(carpeta, s, fondo, acento, v)) for n, s, v in (("Móvil", "movil", True), ("Escritorio", "escritorio", False))]
        return [f"{n}: {x}" for n, (f, _, _) in r for x in f], [f"{n}: {x}" for n, (_, o, _) in r for x in o], [p for _, (_, _, c) in r for p in c]
    carpeta, fallos, oks = Path(carpeta), [], []
    d = carpeta / "diseno" / CAPTURAS_APP
    todas = sorted(p for p in d.glob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")) if d.is_dir() else []
    if vertical is not None:
        todas = [p for p in todas if _es_vertical(p) == vertical]
    buenas, estrechas, mal, claros, vistas, iguales = [], 0, [], [], {}, []
    for p in todas:
        try:
            with Image.open(p) as im:
                w, h = im.size
                mini = im.convert("RGB").resize((80, max(1, round(80 * h / w))))
                rota = pantalla_rota(im)
        except OSError:
            mal.append(f"{p.name} (no se abre)")
            continue
        px = list(mini.getdata())
        if rota:
            mal.append(f"{p.name} (la app se ha roto: es la pantalla de error de Flet; ábrela, dice qué falla)")
            continue
        if vistas.setdefault((w, h, tuple(px)), p.name) != p.name:
            iguales.append(f"{p.name} = {vistas[(w, h, tuple(px))]}")
            continue
        if len(set(px)) < 12:
            mal.append(f"{p.name} (casi lisa: pantalla en blanco)")
        elif soporte == "movil" and not (h > w and w >= 360):
            mal.append(f"{p.name} ({w}x{h}: no es de móvil en vertical)")
        elif soporte == "escritorio" and w < 1200:
            estrechas += 1
            buenas.append((p, px))
        else:
            buenas.append((p, px))
    if mal:
        fallos.append("Capturas que no valen: " + ", ".join(mal))
    if iguales:
        oks.append("AVISO: capturas idénticas que cuentan una sola vez: " + ", ".join(iguales))
    anchas = len(buenas) - estrechas
    if anchas < MIN_PANTALLAS:
        fallos.append(f"Hay {anchas} capturas válidas de la app y hacen falta {MIN_PANTALLAS}. {ayuda_app(carpeta, soporte)}")
    else:
        oks.append(f"{anchas} capturas reales de la app")
    if soporte == "escritorio" and estrechas < 2:
        fallos.append(f"Faltan capturas con la ventana estrecha (hay {estrechas} de 2): una app de escritorio se redimensiona")
    if buenas and not any(re.search(r"vaci|error", normal(p.stem)) for p, _ in buenas):
        fallos.append("Ninguna captura enseña un estado vacío o de error (`vacio` o `error` en el nombre)")
    cod = codigo_app(carpeta)
    if buenas and cod:
        nuevo = max(cod, key=lambda p: p.stat().st_mtime)
        viejas = [p.name for p, _ in buenas if p.stat().st_mtime < nuevo.stat().st_mtime - 2]
        if viejas:
            fallos.append(f"{len(viejas)} capturas son anteriores al último cambio del código ({nuevo.name}): repítelas ({', '.join(viejas[:4])})")
    if buenas and hex_rgb(fondo):
        for p, px in buenas:
            if sum(delta_e(c, hex_rgb(fondo)) < 9 for c in px) / len(px) >= 0.08:
                claros.append(p)
        if len(claros) < len(buenas) / 2:
            fallos.append(f"El fondo declarado {fondo} solo se ve en {len(claros)} de {len(buenas)} capturas: la app no usa la paleta de direccion_arte.md")
        else:
            oks.append(f"El fondo declarado se ve en {len(claros)} de {len(buenas)} capturas")
    if buenas and hex_rgb(acento):
        exceso = [p.name for p, px in buenas if sum(delta_e(c, hex_rgb(acento)) < 9 for c in px) / len(px) > 0.35]
        if len(exceso) > 1:
            fallos.append(f"El acento {acento} ocupa más de un tercio en {', '.join(exceso[:4])}: deja de ser un acento")
    return fallos, oks, [p for p, _ in buenas]
