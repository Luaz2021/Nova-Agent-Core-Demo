r"""
NOVA SEGURIDAD · reglas propias (04/12/2026). Sin red, solo lectura.

Las usa nova_seguridad.py (mismo directorio). Aqui viven los analizadores que no estan en nova_auditoria.py:
  - reglas de Firebase (firestore.rules / storage.rules)
  - datos personales en logs (RGPD)
  - rutas (Express/Flask/FastAPI, Next app/route y pages/api, Firebase functions) + heuristica IDOR
  - CORS "*" con credenciales
  - GitHub Actions (pull_request_target, Actions sin SHA)
  - clave privada de cuenta de servicio (service account)
  - ajuste de gravedad: apiKey web de Firebase (publica por diseno), archivos de ejemplo y placeholders -> BAJA
Cada analizador devuelve candidatos con el mismo formato que el resto: herramienta, sev, que, donde, prueba, arreglo.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

IGNORAR = {"node_modules", ".git", "dist", "build", ".next", ".venv", "venv", "__pycache__", ".nuxt", "coverage",
           "vendor", "nova_tareas", "nova_auditoria", ".nova_respaldo",
           ".director"}  # 23/12: paquetes y diffs del director (repiten el codigo): cada aviso salia dos veces
EXT_LEER = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".php", ".java", ".kt", ".vue", ".svelte", ".html",
            ".json", ".yml", ".yaml", ".rules"}
JS_ = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".vue", ".svelte"}
PY_ = {".py"}
MAX_BYTES = 1_500_000
SIN_LEER = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "npm-shrinkwrap.json"}
COMENTARIO = ("#", "//", "*", "--", "/*")


def leer_proyecto(carpeta: Path) -> list[tuple[str, str, str]]:
    """[(ruta relativa con /, extension, texto)] de los archivos de texto utiles (sin node_modules, .git, locks...)."""
    out = []
    for dirpath, dirs, files in os.walk(carpeta):
        dirs[:] = [d for d in dirs if d not in IGNORAR]
        for f in files:
            p = Path(dirpath) / f
            ext = p.suffix.lower()
            if ext not in EXT_LEER or f in SIN_LEER or ".min." in f:
                continue
            try:
                if p.stat().st_size > MAX_BYTES:
                    continue
                texto = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            out.append((p.relative_to(carpeta).as_posix(), ext, texto))
    out.sort()
    return out


def _es_test(rel: str) -> bool:
    partes = [x.lower() for x in rel.split("/")]
    n = partes[-1]
    return bool(set(partes[:-1]) & {"test", "tests", "__tests__", "spec", "e2e", "mocks", "__mocks__"}
                or re.search(r"\.(test|spec)\.|^test_|_test\.py$|^conftest", n))


def _c(sev: str, que: str, donde: str, prueba: str, arreglo: str, cwe: str) -> dict:
    """cwe: identificador oficial (ver gemini-owasp-sentinel\\MATRIZ_OWASP.md)."""
    return {"herramienta": "reglas_propias", "sev": sev, "que": que, "donde": donde,
            "prueba": ocultar(prueba)[:200], "arreglo": arreglo, "cwe": cwe}


def _linea_de(texto: str, pos: int) -> int:
    return texto.count("\n", 0, pos) + 1


def ocultar(linea: str) -> str:
    """Tapa valores que parecen secretos para que no viajen al PAQUETE.md ni a candidatos.json."""
    s = linea.rstrip("\n")
    s = re.sub(r"(sk-|AIza|gh[pousr]_|AKIA|xox[abp]-)[A-Za-z0-9_-]{6,}", r"\1****", s)
    s = re.sub(r"(?i)((?:secret|token|passw\w*|pwd|api_?key|private_?key|client_?secret)\w*['\"]?\s*[=:]\s*['\"]?)[^'\"\s,;]{6,}",
               r"\1****", s)
    s = re.sub(r"[A-Za-z0-9+/_=-]{40,}", "[tapado]", s)
    return s


# ----------------------------------------------------------------------------------------------------------------------
# Firebase: firestore.rules / storage.rules
# ----------------------------------------------------------------------------------------------------------------------
RE_ALLOW = re.compile(r"\ballow\s+([A-Za-z][A-Za-z,\s]*?)\s*(?::\s*if\s+([^;]*?))?\s*;", re.S)
OPS_ESCRITURA = {"write", "create", "update", "delete"}


def analizar_firebase_rules(archivos: list[tuple[str, str, str]]) -> list[dict]:
    h = []
    for rel, ext, texto in archivos:
        nombre = rel.rsplit("/", 1)[-1].lower()
        if nombre not in ("firestore.rules", "storage.rules"):
            continue
        limpio = re.sub(r"//[^\n]*", lambda m: " " * len(m.group()), texto)
        for m in RE_ALLOW.finditer(limpio):
            ops = set(re.findall(r"[a-z]+", m.group(1).lower()))
            cond = m.group(2)
            n = _linea_de(limpio, m.start())
            donde = f"{rel}:{n}"
            frase = " ".join(m.group(0).split())
            if cond is not None and re.fullmatch(r"\(?\s*true\s*\)?", cond.strip()):
                h.append(_c("CRITICA", "Regla de Firebase abierta a todo el mundo (allow ... if true)", donde, frase,
                            "exigir request.auth != null y comprobar el dueno (request.auth.uid == resource.data.uid)", "CWE-862"))
            elif cond is None and ops & OPS_ESCRITURA:
                h.append(_c("CRITICA", "Regla de Firebase con escritura sin ninguna condicion", donde, frase,
                            "anadir una condicion: usuario autenticado y dueno del documento", "CWE-862"))
            elif cond is not None and ops & OPS_ESCRITURA:
                c = " ".join(cond.split())
                # 10/12: escritura que no mira quien es el usuario (p. ej. solo el tamano del archivo en storage.rules):
                # cualquiera, sin cuenta, puede escribir. Si la condicion llama a una funcion (isOwner()...) no se juzga.
                if re.search(r"request\.time\s*<", c) and not re.search(r"auth", c, re.I):
                    h.append(_c("CRITICA", "Regla de Firebase en modo prueba (abierta hasta una fecha, sin usuario)", donde, frase,
                                "sustituir por reglas con request.auth y dueno del documento antes de publicar", "CWE-862"))
                elif (not re.search(r"auth", c, re.I) and not re.search(r"\w\s*\(", c)
                        and not re.fullmatch(r"\(?\s*false\s*\)?", c)):
                    dato = "Storage" if nombre == "storage.rules" else "Firestore"
                    h.append(_c("ALTA", f"Regla de {dato} con escritura sin comprobar el usuario (cualquiera sin cuenta escribe)",
                                donde, frase, "exigir request.auth != null y comprobar el dueno (request.auth.uid == ...)", "CWE-862"))
                elif "request.auth != null" in c and not re.search(r"request\.auth\.uid\s*==|==\s*request\.auth\.uid|\.uid\s*==", c):
                    h.append(_c("MEDIA", "Escritura en Firebase con solo request.auth != null (cualquier usuario escribe lo de otro)",
                                donde, frase, "comprobar el dueno: request.auth.uid == resource.data.uid (o el id del documento)", "CWE-863"))
    return h


# ----------------------------------------------------------------------------------------------------------------------
# Datos personales en logs (RGPD)
# ----------------------------------------------------------------------------------------------------------------------
RE_LOG = re.compile(r"\b(?:print|console\.(?:log|info|warn|error|debug)|logger\.\w+|logging\.\w+|log\.(?:info|warn|error|debug)"
                    r"|System\.out\.print\w*|Log\.[dviwe])\s*\(")
RE_PII = re.compile(r"(?<![A-Za-z])(?:dni|nif|nie|email|e-mail|correo|telefono|tel[eé]fono|phone|pasaporte)(?![A-Za-z])", re.I)


def analizar_pii_logs(archivos: list[tuple[str, str, str]]) -> list[dict]:
    h = []
    for rel, ext, texto in archivos:
        if ext in (".json", ".yml", ".yaml", ".rules", ".html") or _es_test(rel):
            continue
        for n, lin in enumerate(texto.splitlines(), 1):
            if lin.strip().startswith(COMENTARIO) or len(lin) > 600:
                continue
            if RE_LOG.search(lin) and RE_PII.search(lin):
                h.append(_c("MEDIA", "Datos personales en logs (RGPD)", f"{rel}:{n}", lin.strip(),
                            "no registrar DNI, correo ni telefono; si hace falta, enmascarar (j***@dominio) o registrar solo un id", "CWE-532"))
    return h


# ----------------------------------------------------------------------------------------------------------------------
# Rutas (matriz de acceso) + heuristica IDOR
# ----------------------------------------------------------------------------------------------------------------------
RE_RUTA_JS = re.compile(r"""\b(?:app|router|[A-Za-z_]\w*Router|api|server)\.(get|post|put|patch|delete)\s*\(\s*(['"`])([^'"`\n]+)\2""")
RE_RUTA_PY = re.compile(r"""@\s*[A-Za-z_]\w*\.(route|get|post|put|patch|delete)\s*\(\s*(['"])([^'"\n]+)\2([^\n)]*)""")
RE_NEXT_METODO = re.compile(r"\bexport\s+(?:async\s+function|function|const)\s+(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\b")
RE_NEXT_APP = re.compile(r"(?:^|/)app/((?:.+/)?)route\.(?:ts|js|tsx|jsx|mjs)$")
RE_NEXT_PAGES = re.compile(r"(?:^|/)pages/api/(.+)\.(?:ts|js|tsx|jsx|mjs)$")
RE_FB_FUNC = re.compile(r"\b(?:functions\.https\.|https\.)?(onRequest|onCall)\s*\(")
RE_FB_NOMBRE = re.compile(r"\bexports\.(\w+)|\bexport\s+(?:const|default)\s+(\w+)")
RE_PARAM = re.compile(r":\w+|<[^>/]+>|\[[^\]/]+\]|\{\w+\}")
RE_AUTH = re.compile(r"(?i)auth|login_required|verifytoken|isauthenticated|currentuser|current_user|req\.user|request\.user|"
                     r"getsession|getserversession|verifyidtoken|jwt_required|permission_classes")
EXT_RUTAS = {".js", ".mjs", ".cjs", ".ts", ".py", ".jsx", ".tsx"}


def rutas_proyecto(archivos: list[tuple[str, str, str]]) -> list[dict]:
    """Rutas con linea: [{'met','ruta','rel','n'}]. Express/Flask/FastAPI, Next (app/route y pages/api) y Firebase functions."""
    out = []
    for rel, ext, texto in archivos:
        if ext not in EXT_RUTAS:
            continue
        lineas = texto.splitlines()
        if ext in JS_:
            m = RE_NEXT_APP.search(rel)
            if m:
                trozos = [t for t in m.group(1).split("/") if t and not (t.startswith("(") and t.endswith(")"))]
                ruta = "/" + "/".join(trozos)
                for n, lin in enumerate(lineas, 1):
                    mm = RE_NEXT_METODO.search(lin)
                    if mm:
                        out.append({"met": mm.group(1), "ruta": ruta, "rel": rel, "n": n})
            m = RE_NEXT_PAGES.search(rel)
            if m:
                ruta = "/api/" + re.sub(r"(?:^|/)index$", "", m.group(1))
                n = next((i for i, lin in enumerate(lineas, 1) if "export default" in lin or "module.exports" in lin), 1)
                out.append({"met": "ANY", "ruta": ruta.rstrip("/") or "/api", "rel": rel, "n": n})
        for n, lin in enumerate(lineas, 1):
            if lin.strip().startswith(COMENTARIO):
                continue
            if ext == ".py":
                for m in RE_RUTA_PY.finditer(lin):
                    met = m.group(1).upper()
                    if met == "ROUTE":
                        mm = re.search(r"methods\s*=\s*[\[(]([^\])]*)", m.group(4))
                        met = "/".join(re.findall(r"[A-Za-z]+", mm.group(1))).upper() if mm else "GET"
                    out.append({"met": met, "ruta": m.group(3), "rel": rel, "n": n})
            else:
                for m in RE_RUTA_JS.finditer(lin):
                    out.append({"met": m.group(1).upper(), "ruta": m.group(3), "rel": rel, "n": n})
                mf = RE_FB_FUNC.search(lin)
                if mf and ("exports." in lin or "export " in lin or "functions.https" in lin):
                    nom = RE_FB_NOMBRE.search(lin)
                    nombre = (nom.group(1) or nom.group(2)) if nom else "?"
                    out.append({"met": "FUNCION", "ruta": f"/{nombre} ({mf.group(1)})", "rel": rel, "n": n})
    return out


def detectar_rutas(carpeta: Path, tope: int = 200, archivos=None) -> tuple[list[tuple[str, str, str]], bool]:
    """(metodo, ruta, archivo:linea). Tope 200. Misma firma que la version antigua de nova_seguridad.py."""
    rutas = rutas_proyecto(archivos if archivos is not None else leer_proyecto(carpeta))
    lista = [(r["met"], r["ruta"], f"{r['rel']}:{r['n']}") for r in rutas]
    return lista[:tope], len(lista) > tope


def analizar_idor(archivos: list[tuple[str, str, str]], permisos: dict | None = None) -> list[dict]:
    """22/12: la tabla de permisos (permisos_rutas.py) sigue los middlewares y el dueno del dato. La mirada de antes (16 lineas
    alrededor de la ruta) se queda solo para las rutas que esa tabla da por NO PROBADO."""
    import permisos_rutas as PR  # aqui dentro: permisos_rutas importa este modulo

    permisos = permisos or PR.analizar(archivos)
    lineas_de = {rel: texto.splitlines() for rel, _, texto in archivos}
    h, vistos = PR.candidatos(permisos), set()
    for r in permisos["filas"]:
        if r["acceso"] != PR.NO_PROBADO or not RE_PARAM.search(r["ruta"]) or (r["rel"], r["n"]) in vistos:
            continue
        vistos.add((r["rel"], r["n"]))
        ventana = "\n".join(lineas_de[r["rel"]][r["n"] - 1: r["n"] + 15])
        if not RE_AUTH.search(ventana):
            h.append(_c("MEDIA", "Ruta con parametro sin autenticacion visible (posible IDOR)", f"{r['rel']}:{r['n']}",
                        f"{r['met']} {r['ruta']}", "comprobar sesion y que el recurso pertenece al usuario (resource.owner == user.id) "
                        "antes de devolverlo o cambiarlo", "CWE-639"))
    return h


# ----------------------------------------------------------------------------------------------------------------------
# CORS "*" con credenciales
# ----------------------------------------------------------------------------------------------------------------------
RE_CORS_ESTRELLA = re.compile(r"""\borigins?\s*[:=]\s*['"]\*['"]|Access-Control-Allow-Origin['"]?\s*[:,]\s*['"]\*['"]""", re.I)
RE_CORS_CRED = re.compile(r"credentials\s*:\s*true|supports_credentials\s*=\s*True|Allow-Credentials['\"]?\s*[,:]\s*['\"]?true", re.I)


def analizar_cors(archivos: list[tuple[str, str, str]]) -> list[dict]:
    h = []
    for rel, ext, texto in archivos:
        if ext not in JS_ | PY_ or _es_test(rel) or not RE_CORS_CRED.search(texto):
            continue
        for n, lin in enumerate(texto.splitlines(), 1):
            if RE_CORS_ESTRELLA.search(lin) and not lin.strip().startswith(COMENTARIO):
                h.append(_c("ALTA", "CORS abierto a cualquier origen (*) junto con credentials (otra web actua como el usuario)",
                            f"{rel}:{n}", lin.strip(), "origin con lista blanca concreta; nunca * si hay credentials", "CWE-942"))
                break
    return h


# ----------------------------------------------------------------------------------------------------------------------
# GitHub Actions
# ----------------------------------------------------------------------------------------------------------------------
RE_USES = re.compile(r"^\s*-?\s*uses:\s*['\"]?([^\s#'\"]+)")


RE_OIDC = re.compile(r"^\s*id-token\s*:\s*['\"]?write\b|^permissions\s*:\s*(?:write-all|\{.*id-token\s*:\s*write)")


def es_job(lineas: list[str], n: int) -> bool:
    """True si la linea n (desde 1) cuelga de jobs: y no de un permissions: global."""
    for lin in reversed(lineas[:n]):
        if re.match(r"[A-Za-z_'\"]", lin):
            return lin.startswith("jobs")
    return False


def analizar_workflows(archivos: list[tuple[str, str, str]]) -> list[dict]:
    h = []
    for rel, ext, texto in archivos:
        if ext not in (".yml", ".yaml") or ".github/workflows/" not in "/" + rel:
            continue
        prt = otro = oidc = False
        lineas = texto.splitlines()
        for n, lin in enumerate(lineas, 1):
            if lin.strip().startswith("#"):
                continue
            if not prt and re.search(r"\bpull_request_target\b", lin):
                prt = True
                h.append(_c("ALTA", "Workflow con pull_request_target (corre con secretos y permisos de escritura sobre un PR ajeno)",
                            f"{rel}:{n}", lin.strip(), "usar pull_request; si hace falta pull_request_target, no hacer checkout del codigo del PR", "CWE-829"))
            if not otro and re.search(r"^\s*-?\s*(?:issue_comment|workflow_run)\s*(?::|$)|^on\s*:.*\b(?:issue_comment|workflow_run)\b", lin):
                otro = True  # 22/12: GitHub no bloquea estos disparadores
                h.append(_c("MEDIA", "Workflow con issue_comment o workflow_run (corre con permisos del repo por algo que puede mandar otro)",
                            f"{rel}:{n}", lin.strip(), "no ejecutar codigo del PR, comprobar quien lo lanza y dar permisos minimos", "CWE-829"))
            if not oidc and RE_OIDC.match(lin) and not es_job(lineas, n):
                oidc = True  # 22/12: caso TanStack
                h.append(_c("MEDIA", "id-token: write para todo el workflow (cualquier job puede pedir el token de publicacion)",
                            f"{rel}:{n}", lin.strip(), "ponerlo solo en el job que publica o despliega", "CWE-250"))
            m = RE_USES.match(lin)
            if m:
                valor = m.group(1)
                if valor.startswith(("./", "docker://")):
                    continue
                ref = valor.rsplit("@", 1)[1] if "@" in valor else ""
                if not re.fullmatch(r"[0-9a-f]{40}", ref):
                    h.append(_c("MEDIA", "Action sin fijar por SHA (la etiqueta puede moverse: cadena de suministro)",
                                f"{rel}:{n}", lin.strip(), "fijar al SHA completo de 40 caracteres (con la version en un comentario)", "CWE-829"))
    return h


# ----------------------------------------------------------------------------------------------------------------------
# Clave privada de cuenta de servicio
# ----------------------------------------------------------------------------------------------------------------------
RE_SERVICE_ACCOUNT = re.compile(r"""["']type["']\s*:\s*["']service_account["']""")
RE_PRIVATE_KEY = re.compile(r"""["']private_key["']\s*:\s*["']-----BEGIN[ A-Z]*PRIVATE KEY""")


def analizar_clave_servicio(archivos: list[tuple[str, str, str]]) -> list[dict]:
    h = []
    for rel, ext, texto in archivos:
        if _es_test(rel):
            continue
        m = RE_SERVICE_ACCOUNT.search(texto) or RE_PRIVATE_KEY.search(texto)
        if m:
            n = _linea_de(texto, m.start())
            h.append(_c("CRITICA", "Clave privada de cuenta de servicio (service_account / private_key) en el proyecto",
                        f"{rel}:{n}", "campo type=service_account o private_key presente (valores tapados)",
                        "sacarla del repo, REVOCAR la clave en la consola de Google Cloud y cargarla desde el cofre o variables de entorno", "CWE-798"))
    return h


# ----------------------------------------------------------------------------------------------------------------------
# Uso de IA (para el punto "inyeccion de prompt" del nivel 4)
# ----------------------------------------------------------------------------------------------------------------------
RE_USO_IA = re.compile(r"(?i)\b(openai|anthropic|gemini|openrouter|groq|generativeai|genai|mistralai|langchain|ollama)\b")


def detectar_uso_ia(archivos: list[tuple[str, str, str]], tope: int = 8) -> list[str]:
    """Archivos (codigo, package.json) que nombran un proveedor de IA. [] si no hay. Maximo `tope` rutas."""
    out = []
    for rel, ext, texto in archivos:
        if ext in (".html", ".rules", ".yml", ".yaml") or _es_test(rel):
            continue
        if ext == ".json" and rel.rsplit("/", 1)[-1] != "package.json":
            continue
        m = RE_USO_IA.search(texto)
        if m:
            out.append(f"{rel}:{_linea_de(texto, m.start())} ({m.group(1).lower()})")
            if len(out) >= tope:
                break
    return out


def analizar_todo(archivos: list[tuple[str, str, str]], permisos: dict | None = None) -> list[dict]:
    h = analizar_idor(archivos, permisos)
    for fn in (analizar_firebase_rules, analizar_pii_logs, analizar_cors, analizar_workflows, analizar_clave_servicio):
        h += fn(archivos)
    return h


# ----------------------------------------------------------------------------------------------------------------------
# Ajuste de gravedad (apiKey publica de Firebase, ejemplos, placeholders) y CORS duplicado
# ----------------------------------------------------------------------------------------------------------------------
NOTA_FIREBASE = "publica por diseno, protegerla con App Check y restricciones (referrers HTTP / APIs permitidas)"
RE_PLACEHOLDER = re.compile(r"(?i)(?:your[\w-]*|x{3,}\w*|\*{3,}|<[^>]*>|change[-_]?me|replace[\w-]*|placeholder\w*|example\w*"
                            r"|dummy\w*|todo|\.{3}|\$\{[^}]*\})")


def _linea_y_contexto(carpeta: Path, donde: str, radio: int = 8) -> tuple[str, str]:
    ruta, _, n = donde.rpartition(":")
    try:
        p = Path(ruta) if Path(ruta).is_absolute() else carpeta / ruta
        lineas = p.read_text(encoding="utf-8", errors="replace").splitlines()
        i = int(n) - 1
        return lineas[i], "\n".join(lineas[max(0, i - radio): i + radio + 1])
    except (ValueError, OSError, IndexError):
        return "", ""


def ajustar_candidatos(cands: list[dict], carpeta: Path) -> list[dict]:
    """BAJA para: archivos *.example/.sample/.template, apiKey web de Firebase y valores placeholder.
    Quita el 'CORS abierto' MEDIO de nova_auditoria si reglas_propias ya lo saca como ALTA en la misma linea."""
    cors_alta = {c["donde"] for c in cands if c["herramienta"] == "reglas_propias" and c["que"].startswith("CORS abierto")}
    out = []
    for c in cands:
        if c["herramienta"] != "reglas_propias" and c["donde"] in cors_alta and c["que"].startswith("CORS abierto"):
            continue
        if c["sev"] in ("CRITICA", "ALTA"):
            ruta = c["donde"].rpartition(":")[0] or c["donde"]
            if ruta.lower().endswith((".example", ".sample", ".template")):
                c["sev"] = "BAJA"
                c["arreglo"] = ("Archivo de ejemplo: comprobar que solo lleva placeholders. " + c.get("arreglo", "")).strip()
            elif c["herramienta"] != "reglas_propias":
                lin, ctx = _linea_y_contexto(carpeta, c["donde"])
                if re.search(r"AIza[0-9A-Za-z_-]{20,}", lin) and re.search(r"(?i)firebase|initializeApp|authDomain|messagingSenderId", ctx):
                    c["sev"] = "BAJA"
                    c["arreglo"] = f"Clave web de Firebase: {NOTA_FIREBASE}."
                else:
                    mv = re.search(r"[:=]\s*['\"]?([^'\"\s,;]+)", lin)
                    if mv and RE_PLACEHOLDER.fullmatch(mv.group(1)):
                        c["sev"] = "BAJA"
                        c["arreglo"] = "Valor tipo placeholder: comprobar que no es una clave real."
        out.append(c)
    return out
