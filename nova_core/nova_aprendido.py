r"""
NOVA · APRENDIDO (23/11/2026, Claude, con el usuario: "que lo que aprende lo lea antes de picar codigo").

UNA entrada y UN dataset:
  - Entrada: memory\inbox_lecciones.md (quejas del usuario, lecciones de Nova y correcciones de Claude, una linea:
    `- [AAAA-MM-DD] [tema] (de: usuario|nova|claude) cuando ... -> hacer en su lugar`).
  - Dataset: memory\aprendido.jsonl (una regla por error; si se repite, sube 'veces'). Lo actualiza el /destilar
    (Claude) entrada a entrada, nunca reescribiendolo entero.
  - Reglas que nacen de un INCIDENTE de un proyecto (15/12, capa 07): campos opcionales `incidente` (ficha INC), `proyecto`
    (raiz o nombre del proyecto) y `test` (ruta del test que lo evita). `estado` lista los incidentes de proyectos M/L
    (nova_tamano) que aun no tienen `test`. Las reglas sin esos campos no cambian.
  - Lo que LEE Nova: el bloque "Errores que ya cometiste" de cada kit de carril (y de index-nova-core para el tema
    nova). Lo escribe este script: `kits`. No se edita a mano.

Uso:
  <PYTHON> nova_aprendido.py kits                  # regenera los bloques de los kits
  <PYTHON> nova_aprendido.py buscar web css        # reglas de un tema que contengan una palabra
  <PYTHON> nova_aprendido.py estado                # resumen + inbox pendiente + candidatas a freno
"""

import json
import re
import sys
from pathlib import Path

GEMINI = Path.home() / ".gemini"
MEMORIA = GEMINI / "antigravity" / "memory"
DATASET = MEMORIA / "aprendido.jsonl"
INBOX = MEMORIA / "inbox_lecciones.md"
CARRILES = GEMINI / "antigravity" / "herramientas" / "carriles"
TEMAS = ("web", "backend", "consola", "redaccion", "investigacion", "video", "rea", "nova")
KIT = {t: CARRILES / f"carril_{t}.md" for t in TEMAS if t != "nova"}
KIT["nova"] = GEMINI / "config" / "skills" / "index-nova-core" / "SKILL.md"
INICIO, FIN = "<!-- ERRORES_YA_COMETIDOS:INICIO -->", "<!-- ERRORES_YA_COMETIDOS:FIN -->"
MAX_EN_KIT = 8
AVISO_INBOX = 15  # a partir de aqui toca /destilar
CAMPOS = ("id", "tema", "origen", "cuando", "error", "regla", "comprobacion", "veces", "fechas", "prioridad", "estado")
PESO = {"alta": 0, "media": 1, "baja": 2}
OPCIONALES_TEXTO = ("incidente", "proyecto", "test")  # 15/12: solo las reglas nacidas de un incidente de proyecto


def cargar() -> list[dict]:
    reglas = []
    for n, linea in enumerate(DATASET.read_text(encoding="utf-8").splitlines(), 1):
        if not linea.strip():
            continue
        r = json.loads(linea)
        falta = [c for c in CAMPOS if c not in r]
        if falta or r["tema"] not in TEMAS:
            raise ValueError(f"aprendido.jsonl linea {n}: campos {falta} o tema '{r.get('tema')}' no valido")
        mal = [c for c in OPCIONALES_TEXTO if c in r and not isinstance(r[c], str)]
        if mal:
            raise ValueError(f"aprendido.jsonl linea {n}: {mal} debe ser texto")
        reglas.append(r)
    return reglas


def orden(r: dict) -> tuple:
    return (PESO.get(r["prioridad"], 1), -int(r["veces"]), "".join(sorted(r["fechas"])[-1:]) and
            -int(sorted(r["fechas"])[-1].replace("-", "")))


def bloque(tema: str, reglas: list[dict]) -> str:
    activas = sorted((r for r in reglas if r["tema"] == tema and r["estado"] == "activa"), key=orden)
    en_codigo = [r for r in reglas if r["tema"] == tema and r["estado"] == "en_codigo"]
    lineas = [INICIO, "## Errores que ya cometiste (no los repitas)",
              f"_Lo genera `nova_aprendido.py kits` desde `memory\\aprendido.jsonl`: no lo edites a mano._"]
    for r in activas[:MAX_EN_KIT]:
        lineas.append(f"- **Cuando {r['cuando']}:** {r['regla']}. Comprueba: {r['comprobacion']}. "
                      f"_(x{r['veces']}, {r['id']})_" + (f" Test: `{r['test']}`." if r.get("test") else ""))
    if not activas:
        lineas.append("- (sin errores apuntados todavia en este tema)")
    if en_codigo:
        lineas.append("- Ya te frena el hook (no hace falta recordarlo): " +
                      "; ".join(f"{r['id']} {r['cuando']}" for r in en_codigo[:4]) + ".")
    resto = len(activas) - MAX_EN_KIT
    if resto > 0:
        lineas.append(f"- Hay {resto} mas: `<PYTHON> <NOVA_HOME>/nova_core/nova_aprendido.py buscar "
                      f"{tema} <palabra>`.")
    lineas.append(FIN)
    return "\n".join(lineas)


def kits() -> None:
    reglas = cargar()
    for tema, ruta in KIT.items():
        if not ruta.exists():
            print(f"  (sin kit para {tema}: {ruta.name})")
            continue
        crudo = ruta.read_bytes().decode("utf-8")
        crlf = "\r\n" in crudo  # 14/12: respetar el fin de linea del kit (read_text pasaba CRLF a LF)
        texto = crudo.replace("\r\n", "\n")
        nuevo = bloque(tema, reglas)
        if INICIO in texto and FIN in texto:
            texto = re.sub(re.escape(INICIO) + r".*?" + re.escape(FIN), lambda _m: nuevo, texto, flags=re.S)
        else:
            texto = texto.rstrip() + "\n\n" + nuevo + "\n"
        ruta.write_text(texto.replace("\n", "\r\n") if crlf else texto, encoding="utf-8", newline="")
        n = sum(1 for r in reglas if r["tema"] == tema and r["estado"] == "activa")
        print(f"  {ruta.name:24} {min(n, MAX_EN_KIT)}/{n} reglas activas | {len(texto.splitlines())} lineas")


def pendientes_inbox() -> int:
    try:
        return sum(1 for l in INBOX.read_text(encoding="utf-8").splitlines() if l.startswith("- ["))
    except OSError:
        return 0


def buscar(tema: str, palabra: str = "") -> None:
    for r in sorted(cargar(), key=orden):
        if (tema in ("", "todo", r["tema"])) and palabra.lower() in json.dumps(r, ensure_ascii=False).lower():
            print(f"[{r['id']}] ({r['estado']}, x{r['veces']}) cuando {r['cuando']}\n   -> {r['regla']}\n"
                  f"   comprueba: {r['comprobacion']}")


def _tamano_proyecto(proyecto: str) -> str:
    try:
        import nova_tamano  # mismo directorio; contrato comun del plan de las 7 capas
        return nova_tamano.tamano(proyecto)
    except Exception:
        return ""


def incidentes_sin_test(reglas: list[dict]) -> list[dict]:
    """Reglas nacidas de un incidente de un proyecto M/L que todavia no llevan `test` (ruta del test que lo evita)."""
    return [r for r in reglas if r.get("incidente") and r.get("proyecto") and not str(r.get("test") or "").strip()
            and _tamano_proyecto(r["proyecto"]) in ("M", "L")]


def candidatas(reglas: list[dict]) -> list[str]:
    """Activas con 3+ veces y con `freno` sin decidir. 15/12 (el usuario): `freno` con texto = ya decidido (donde vive el freno,
    "parcial: ..." si el codigo solo cubre una parte, o "no: criterio/visual ..." si se queda como regla escrita)."""
    return [r["id"] for r in reglas if r["estado"] == "activa" and int(r["veces"]) >= 3
            and not str(r.get("freno") or "").strip()]


def estado() -> None:
    reglas = cargar()
    from collections import Counter
    print(f"{len(reglas)} reglas | por tema: {dict(Counter(r['tema'] for r in reglas))}")
    print(f"en codigo (las impone un hook): {sum(r['estado'] == 'en_codigo' for r in reglas)}")
    cand = candidatas(reglas)
    print(f"candidatas a freno de codigo (activas con 3+ veces y sin 'freno' decidido): {cand or 'ninguna'}")
    sin_test = incidentes_sin_test(reglas)
    if sin_test:
        print(f"incidentes de proyectos M/L SIN test que los evite ({len(sin_test)}): " +
              ", ".join(f"{r['id']} ({r['incidente']})" for r in sin_test))
    n = pendientes_inbox()
    print(f"inbox sin destilar: {n} lecciones" + (" -> TOCA /destilar" if n >= AVISO_INBOX else ""))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:] or ["estado"]
    if a[0] == "kits":
        kits()
    elif a[0] == "buscar":
        buscar(a[1] if len(a) > 1 else "", " ".join(a[2:]))
    else:
        estado()
