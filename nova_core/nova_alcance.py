"""
NOVA ALCANCE - freno de herramientas de ataque (10/12/2026).

Lo usa nova_hook.py (PreToolUse) y vale TAMBIEN para el agente externo (NOVA_AGENTE_EXTERNO=1). Ninguna herramienta
de ataque (caido, k6, zap, ffuf, schemathesis, sqlmap, nuclei, nmap...) arranca si no se cumple TODO esto:

  REGLA CERO  El proyecto (carpeta con .git) tiene codigo fuente. Sin codigo propio no se ataca nada.
  LISTA CERRADA  Cada destino del comando es: localhost, 127.0.0.1, ::1; un contenedor listado en ALCANCE.md; o el
                 dominio `staging` de ALCANCE.md (exacto, sin subdominios) y SOLO con los requisitos de staging.
                 Todo lo demas (otros dominios, 0.0.0.0, host.docker.internal, comando sin destino) se deniega.

Formato de ALCANCE.md (clave: valor por linea, clave insensible a mayusculas, `#` = comentario/titulo;
plantilla en nova_core/plantillas/ALCANCE.ejemplo.md). Se busca en este orden: <raiz del proyecto>/ALCANCE.md,
la ruta de la variable NOVA_LAB_ALCANCE y D:/Lab/ALCANCE.md.
    proyecto: Cerca
    contenedores: juice-shop, lab-api, firebase-emu     (separados por comas)
    staging: staging.ejemplo.test                       (un solo dominio, exacto)
    caduca: 2026-12-31                                  (AAAA-MM-DD; vale hasta ese dia incluido)
    firmado_por: Nombre Apellido
    fecha_firma: 2026-12-10
    permiso_escrito: permisos/permiso_cliente.pdf       (ruta relativa a la raiz; el archivo debe existir)
    token_propiedad: <cadena aleatoria larga, >= 16 car.>

Requisitos para staging (niveles 9-10): codigo fuente + ALCANCE.md completo y vigente + prueba de propiedad del
dominio vigente (<raiz>/.nova_pentest/propiedad.json, de hace <= 24 h, que crea `python nova_alcance.py propiedad
<carpeta>`: GET https://<staging>/.well-known/nova-pentest.txt con el token, o TXT `_nova-pentest.<staging>`).

QUIEN LO PONE: ALCANCE.md, el archivo de `permiso_escrito` y la cache .nova_pentest/propiedad.json los pone EL USUARIO (o
el propio script con `propiedad`), nunca Nova: el hook deniega a Nova escribirlos o borrarlos (leerlos si puede).
`permiso_escrito` debe quedar DENTRO de la raiz del proyecto (ni `..` que salga ni ruta absoluta de fuera).
`contenedores` solo admite nombres de contenedor ([a-z0-9][a-z0-9_-]*): sin puntos ni dos puntos, ni IPs; los demas se
ignoran (y `comprobar` lo avisa), asi `contenedores: 8.8.8.8, evil.com` no abre nada.

El hook solo usa funciones puras y lee ficheros locales: NUNCA hace red. La red solo vive en verificar_propiedad (CLI).

CLI:  python nova_alcance.py comprobar <carpeta>   |   python nova_alcance.py propiedad <carpeta>
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

EXT_CODIGO = {".py", ".js", ".ts", ".tsx", ".jsx", ".dart", ".go", ".rs", ".java", ".kt", ".php", ".rb", ".cs",
              ".vue", ".svelte"}
IGNORAR_DIRS = {"node_modules", ".git", "build", "dist"}
ALCANCE_LAB_DEFECTO = Path("D:/Lab/ALCANCE.md")
LOCALES = {"localhost", "127.0.0.1", "::1"}
CACHE_REL = Path(".nova_pentest") / "propiedad.json"
MAX_HORAS_PROPIEDAD = 24
MIN_TOKEN = 16


# ---------------------------------------------------------------------------------------------------------- raiz y regla cero
def buscar_raiz_proyecto(ruta) -> Path | None:
    """Sube desde `ruta` hasta una carpeta con `.git` (carpeta o archivo). None si no hay."""
    try:
        p = Path(ruta).expanduser().resolve()
    except (OSError, ValueError):
        return None
    if p.is_file():
        p = p.parent
    for c in [p, *p.parents]:
        try:
            if (c / ".git").exists():
                return c
        except OSError:
            continue
    return None


def tiene_codigo_fuente(carpeta) -> tuple[bool, str]:
    """REGLA CERO: carpeta existente + .git en su raiz + al menos un archivo de codigo (para al primero)."""
    try:
        base = Path(carpeta)
        if not base.is_dir():
            return False, f"REGLA CERO: la carpeta '{carpeta}' no existe."
    except (OSError, ValueError):
        return False, f"REGLA CERO: la carpeta '{carpeta}' no es valida."
    raiz = buscar_raiz_proyecto(base)
    if raiz is None:
        return False, ("REGLA CERO: la carpeta no esta dentro de un proyecto con git (.git); sin codigo fuente propio "
                       "no se ataca nada.")
    for dirpath, dirnames, filenames in os.walk(raiz):
        dirnames[:] = [d for d in dirnames if d not in IGNORAR_DIRS]
        for f in filenames:
            if os.path.splitext(f)[1].lower() in EXT_CODIGO:
                return True, f"codigo fuente encontrado en {raiz}"
    return False, (f"REGLA CERO: el proyecto {raiz} tiene git pero ningun archivo de codigo fuente "
                   f"({', '.join(sorted(EXT_CODIGO))}); sin codigo propio no se ataca nada.")


# ------------------------------------------------------------------------------------------------------------------- ALCANCE.md
_RE_CONTENEDOR = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def _fecha(txt):
    try:
        return date.fromisoformat(str(txt).strip()[:10])
    except (ValueError, TypeError):
        return None


def _host_de(txt: str) -> str:
    """Normaliza un host/URL: minusculas, sin esquema, usuario, puerto ni ruta; [::1] -> ::1."""
    t = str(txt or "").strip().strip("'\"").lower()
    t = re.sub(r"^[a-z][a-z0-9+.-]*://", "", t)
    t = re.split(r"[/?#]", t, maxsplit=1)[0]
    t = t.rsplit("@", 1)[-1]
    if t.startswith("["):
        return t[1:].split("]", 1)[0]
    if t.count(":") == 1:
        t = t.split(":", 1)[0]
    return t.rstrip(".")


def leer_alcance(raiz: Path) -> dict | None:
    """Lee ALCANCE.md (raiz > NOVA_LAB_ALCANCE > D:/Lab/ALCANCE.md). Dict normalizado o None si no hay ninguno.
    Claves: proyecto, contenedores (lista en minusculas), staging (host o None), caduca (date|None), firmado_por,
    fecha_firma (date|None), permiso_escrito, token_propiedad (str|None) y _origen (ruta leida)."""
    candidatos = []
    if raiz:
        candidatos.append(Path(raiz) / "ALCANCE.md")
    env = os.environ.get("NOVA_LAB_ALCANCE")
    if env:
        candidatos.append(Path(env))
    candidatos.append(Path(ALCANCE_LAB_DEFECTO))
    for ruta in candidatos:
        try:
            if ruta.is_file():
                texto = ruta.read_text(encoding="utf-8-sig", errors="replace")
                break
        except OSError:
            continue
    else:
        return None
    crudo: dict[str, str] = {}
    for linea in texto.splitlines():
        linea = linea.strip().lstrip("-*").strip()
        if not linea or linea.startswith("#") or ":" not in linea:
            continue
        k, v = linea.split(":", 1)
        crudo[k.strip().lower()] = v.strip().strip("`")
    todos = [c.strip().lower() for c in crudo.get("contenedores", "").split(",") if c.strip()]
    contenedores = [c for c in todos if _RE_CONTENEDOR.match(c) and not c.isdigit()]
    ignorados = [c for c in todos if c not in contenedores]
    staging = _host_de(crudo["staging"]) if crudo.get("staging") else None
    return {
        "proyecto": crudo.get("proyecto") or None,
        "contenedores": contenedores,
        "contenedores_ignorados": ignorados,
        "staging": staging or None,
        "caduca": _fecha(crudo.get("caduca")),
        "firmado_por": crudo.get("firmado_por") or None,
        "fecha_firma": _fecha(crudo.get("fecha_firma")),
        "permiso_escrito": crudo.get("permiso_escrito") or None,
        "token_propiedad": crudo.get("token_propiedad") or None,
        "_origen": str(ruta),
    }


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _propiedad_vigente(raiz: Path, al: dict, ahora: datetime) -> str | None:
    """None si la prueba de propiedad es valida; si no, el motivo."""
    cache = Path(raiz) / CACHE_REL
    try:
        d = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ("falta la prueba de propiedad del dominio (ejecuta `python nova_alcance.py propiedad <carpeta>` con el "
                "token publicado en /.well-known/nova-pentest.txt o en el TXT _nova-pentest.<staging>)")
    if not isinstance(d, dict):
        return "la cache de propiedad (.nova_pentest/propiedad.json) esta corrupta"
    if _host_de(d.get("dominio")) != al.get("staging"):
        return "la prueba de propiedad es de otro dominio distinto de `staging`"
    tok = al.get("token_propiedad") or ""
    if not tok or d.get("token_sha256") != _sha(tok):
        return "el token de la prueba de propiedad no coincide con el token_propiedad de ALCANCE.md"
    try:
        f = datetime.fromisoformat(str(d.get("fecha")))
    except ValueError:
        return "la fecha de la prueba de propiedad no es valida"
    ref = ahora if f.tzinfo is None else datetime.now(f.tzinfo)
    edad = ref - f
    if edad > timedelta(hours=MAX_HORAS_PROPIEDAD):
        return f"la prueba de propiedad caduco (tiene mas de {MAX_HORAS_PROPIEDAD} h); repitela con `propiedad`"
    if edad < -timedelta(minutes=5):
        return "la fecha de la prueba de propiedad esta en el futuro"
    return None


def requisitos_staging(raiz: Path, hoy: date | None = None, ahora: datetime | None = None) -> tuple[bool, list[str]]:
    """Las TRES cosas para niveles 9-10 (staging): codigo fuente, ALCANCE.md vigente y firmado, propiedad vigente.
    Devuelve (True, []) o (False, [motivos en español])."""
    hoy = hoy or date.today()
    ahora = ahora or datetime.now()
    motivos: list[str] = []
    if raiz is None:
        return False, ["no hay proyecto con git (regla cero)"]
    ok_cod, m_cod = tiene_codigo_fuente(raiz)
    if not ok_cod:
        motivos.append(m_cod)
    al = leer_alcance(raiz)
    if al is None:
        motivos.append("no existe ALCANCE.md (ni en el proyecto, ni en NOVA_LAB_ALCANCE, ni en D:/Lab/ALCANCE.md)")
        return False, motivos
    if not al["staging"]:
        motivos.append("ALCANCE.md no define `staging`")
    if al["caduca"] is None:
        motivos.append("ALCANCE.md no tiene `caduca` (AAAA-MM-DD) valida")
    elif al["caduca"] < hoy:
        motivos.append(f"ALCANCE.md caduco el {al['caduca']}")
    if not al["firmado_por"]:
        motivos.append("ALCANCE.md no tiene `firmado_por`")
    if al["fecha_firma"] is None:
        motivos.append("ALCANCE.md no tiene `fecha_firma` (AAAA-MM-DD) valida")
    if not al["permiso_escrito"]:
        motivos.append("ALCANCE.md no indica `permiso_escrito`")
    else:
        pe = Path(al["permiso_escrito"])
        pe = pe if pe.is_absolute() else Path(raiz) / pe
        try:
            dentro = pe.resolve().is_relative_to(Path(raiz).resolve())
        except (OSError, ValueError):
            dentro = False
        if not dentro:
            motivos.append(f"el `permiso_escrito` ({al['permiso_escrito']}) debe estar DENTRO del proyecto "
                           "(sin `..` ni ruta absoluta de fuera)")
        elif not pe.is_file():
            motivos.append(f"el `permiso_escrito` ({al['permiso_escrito']}) no existe en el proyecto")
    tok = al["token_propiedad"] or ""
    if len(tok) < MIN_TOKEN:
        motivos.append(f"ALCANCE.md no tiene `token_propiedad` (minimo {MIN_TOKEN} caracteres)")
    elif al["staging"]:
        m = _propiedad_vigente(raiz, al, ahora)
        if m:
            motivos.append(m)
    return (not motivos), motivos


# ---------------------------------------------------------------------------------------------------------- propiedad del dominio
def _fetch_defecto(url: str) -> str:
    import urllib.request

    class _NoRedir(urllib.request.HTTPRedirectHandler):  # un 302 a otro dominio no prueba nada
        def redirect_request(self, *a, **k):
            return None

    op = urllib.request.build_opener(_NoRedir)
    with op.open(url, timeout=10) as r:
        return r.read(8192).decode("utf-8", errors="replace")


def _dns_txt_defecto(nombre: str) -> list[str]:
    r = subprocess.run(["nslookup", "-type=TXT", nombre], capture_output=True, text=True, timeout=15,
                       encoding="utf-8", errors="replace")
    return [ln.strip().strip('"') for ln in r.stdout.splitlines() if ln.strip()]


def verificar_propiedad(raiz: Path, fetch=None, dns_txt=None) -> tuple[bool, str]:
    """Comprueba que quien pide el pentest controla `staging`. Solo por CLI, nunca desde el hook.
    fetch(url)->str y dns_txt(nombre)->list[str] inyectables. Si vale, escribe la cache (solo sha256, sin token)."""
    fetch = fetch or _fetch_defecto
    dns_txt = dns_txt or _dns_txt_defecto
    al = leer_alcance(raiz)
    if not al or not al["staging"]:
        return False, "ALCANCE.md no existe o no define `staging`."
    tok = al["token_propiedad"] or ""
    if len(tok) < MIN_TOKEN:
        return False, f"ALCANCE.md necesita un `token_propiedad` de al menos {MIN_TOKEN} caracteres."
    dom = al["staging"]
    metodo = None
    try:
        if tok in str(fetch(f"https://{dom}/.well-known/nova-pentest.txt")).strip():
            metodo = "http"
    except Exception:
        pass
    if metodo is None:
        try:
            if any(tok in str(t) for t in (dns_txt(f"_nova-pentest.{dom}") or [])):
                metodo = "dns"
        except Exception:
            pass
    if metodo is None:
        return False, (f"No se pudo probar la propiedad de {dom}: ni https://{dom}/.well-known/nova-pentest.txt "
                       f"ni el TXT _nova-pentest.{dom} contienen el token de ALCANCE.md.")
    cache = Path(raiz) / CACHE_REL
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"dominio": dom, "token_sha256": _sha(tok), "metodo": metodo,
                                 "fecha": datetime.now().isoformat(timespec="seconds")}, indent=2), encoding="utf-8")
    return True, f"Propiedad de {dom} probada por {metodo}; vale {MAX_HORAS_PROPIEDAD} h."


# --------------------------------------------------------------------------------------------- deteccion de herramientas de ataque
_NOMBRES = {"caido", "caido-cli", "k6", "zap", "zaproxy", "zap-baseline", "zap-full-scan", "zap-api-scan", "ffuf",
            "schemathesis", "sqlmap", "nuclei", "nikto", "wfuzz", "gobuster", "feroxbuster", "dirb", "hydra", "nmap",
            "masscan", "wpscan", "dalfox"}
_EXT_EJEC = (".exe", ".sh", ".bat", ".cmd", ".ps1", ".py")
_RE_IMAGEN = re.compile(r"(?:^|/)(?:grafana/k6|zaproxy/zap[\w.-]*|zaproxy/zaproxy|projectdiscovery/nuclei|"
                        r"schemathesis/schemathesis|[\w.-]+/zaproxy/[\w.-]+)(?::[\w.-]+)?$")
_LECTURA = {"echo", "printf", "write-host", "write-output", "cat", "type", "get-content", "grep", "rg", "findstr",
            "select-string", "ls", "dir", "man", "which", "where", "get-command", "git", "gh", "ssh-keygen", "sed", "awk"}
_GESTORES = {"pip", "pip3", "pipx", "npm", "pnpm", "yarn", "winget", "choco", "scoop", "brew", "apt", "apt-get", "cargo",
             "gem", "go", "dotnet", "uv"}
_SUBCMD_INSTALAR = {"install", "uninstall", "add", "remove", "update", "upgrade", "search", "show", "info", "list",
                    "download", "pull", "i"}
_ENVOLTORIOS = {"sudo", "env", "time", "nohup", "call", "start", "start-process", "npx", "bunx", "pnpx", "uvx", "xargs",
                "exec", "command", "nice", "timeout", "wsl", "cmd", "pipx", "uv", "dlx", "exec"}
_SHELLS = {"bash", "sh", "zsh", "powershell", "pwsh", "cmd"}
_PYTHONS = {"python", "python3", "py", "python.exe", "py.exe", "python3.exe"}
_AYUDA = {"--help", "-help", "--version", "-version", "version", "help", "-v"}


def _segmentos(cmd: str) -> list[str]:
    """Parte por ; | & && || y saltos de linea respetando comillas."""
    out, cur, q, i = [], [], None, 0
    while i < len(cmd):
        ch = cmd[i]
        if q:
            cur.append(ch)
            if ch == q:
                q = None
        elif ch in "\"'":
            q = ch
            cur.append(ch)
        elif ch in ";|&\n\r":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        i += 1
    out.append("".join(cur))
    return [s.strip() for s in out if s.strip()]


def _tokens(seg: str) -> list[str]:
    try:
        toks = shlex.split(seg, posix=False)
    except ValueError:
        toks = seg.split()
    return [t.strip("\"'") if len(t) > 1 and t[0] == t[-1] and t[0] in "\"'" else t for t in toks]


def _nombre_base(tok: str) -> str:
    b = tok.replace("\\", "/").rsplit("/", 1)[-1].lower()
    for e in _EXT_EJEC:
        if b.endswith(e):
            b = b[: -len(e)]
            break
    return b


def _es_nombre_ataque(b: str) -> bool:
    return b in _NOMBRES or bool(re.fullmatch(r"zap(roxy)?([-_](baseline|full-scan|api-scan))?", b)) or b in (
        "zap-baseline", "zap-full-scan", "zap-api-scan")


def _herramienta_en_segmento(toks: list[str], prof: int = 0) -> str | None:
    if not toks or prof > 3:
        return None
    i = 0
    while i < len(toks) and (toks[i] == "&" or toks[i] == "." or re.fullmatch(r"[A-Za-z_]\w*=\S*", toks[i])):
        i += 1
    if i >= len(toks):
        return None
    primero = _nombre_base(toks[i])
    resto = toks[i + 1:]
    if primero in _LECTURA:
        return None
    if primero in _GESTORES and (not resto or resto[0].lower() in _SUBCMD_INSTALAR):
        return None
    if primero in _GESTORES and primero not in _ENVOLTORIOS:
        return None
    if primero == "docker" or primero == "podman" or primero == "docker-compose":
        sub = [t for t in resto if not t.startswith("-")]
        if not sub or (sub[0] != "run" and sub[0] != "exec" and sub[0] != "compose"):
            return None
        if sub[0] == "compose" and (len(sub) < 2 or sub[1] not in ("run", "exec")):
            return None
        for t in resto:
            tl = t.lower().strip("\"'")
            if _RE_IMAGEN.search(tl):
                return tl.split(":")[0].rsplit("/", 1)[-1] if "k6" not in tl else "k6"
            b = _nombre_base(tl.split(":")[0])
            if _es_nombre_ataque(b):
                return b
        return None
    if primero in _PYTHONS:
        j = 0
        while j < len(resto) and resto[j].startswith("-") and resto[j] != "-m":
            j += 1
        if j < len(resto) and resto[j] == "-m" and j + 1 < len(resto):
            mod = resto[j + 1].lower().split(".")[0]
            return mod if _es_nombre_ataque(mod) and not _pide_ayuda(resto[j + 2:]) else None
        if j < len(resto):
            b = _nombre_base(resto[j])
            if _es_nombre_ataque(b) and not _pide_ayuda(resto[j + 1:]):
                return b
        return None
    if primero in _SHELLS:
        for k, t in enumerate(resto):
            if t.lower() in ("-c", "/c", "-command", "-lc", "/k") and k + 1 < len(resto):
                inner = " ".join(resto[k + 1:]).strip("\"'")
                return herramienta_en_texto(inner, prof + 1)
        return None
    if primero in _ENVOLTORIOS:
        j = 0
        while j < len(resto) and (resto[j].startswith("-") or (primero == "cmd" and resto[j].startswith("/"))
                                  or resto[j].isdigit() or resto[j].lower() in ("run", "exec", "dlx")
                                  or re.fullmatch(r"[A-Za-z_]\w*=\S*", resto[j])):
            if resto[j].lower() in ("/c", "/k") and j + 1 < len(resto):
                return herramienta_en_texto(" ".join(resto[j + 1:]).strip("\"'"), prof + 1)
            j += 1
        return _herramienta_en_segmento(resto[j:], prof + 1)
    if primero == "st" and resto and resto[0].lower() == "run":
        return "schemathesis"
    if _es_nombre_ataque(primero):
        if _pide_ayuda(resto):
            return None
        return "caido" if primero == "caido-cli" else ("zap" if primero.startswith("zap") else primero)
    return None


def _pide_ayuda(resto: list[str]) -> bool:
    if not resto:
        return False
    r = [t.lower() for t in resto]
    if r[0] in _AYUDA and len(r) <= 2:
        return True
    if "--help" in r or "--version" in r:
        return True
    return r == ["-h"] or r[:1] == ["-h"] and len(r) == 1


def herramienta_en_texto(cmd: str, prof: int = 0) -> str | None:
    for seg in _segmentos(cmd):
        h = _herramienta_en_segmento(_tokens(seg), prof)
        if h:
            return "zap" if h.startswith("zap") else ("caido" if h.startswith("caido") else h)
    return None


def es_herramienta_ataque(cmd: str) -> str | None:
    """Nombre de la herramienta de ataque que lanza el comando, o None. Decision sobre el texto suelto: solo cuenta
    la palabra en posicion de comando (tras ; | && , envoltorios como npx/sudo/python -m/docker run/bash -c), asi
    `echo k6`, `git commit -m "ffuf"`, `pip install sqlmap`, `k6 version`, `nmap --help` o `ffuffle` NO saltan."""
    return herramienta_en_texto(str(cmd or ""))


# ------------------------------------------------------------------------------------------------------------------------ destinos
_RE_URL = re.compile(r"(?i)\b(?:https?|wss?)://(?:[^/\s@\"']*@)?(\[[0-9a-f:]+\]|[^/\s:?#\"'\\]+)")
_FLAGS_URL = {"-u", "--url", "--target", "--base-url", "--base_url", "--host", "-target", "--target-url", "--api-url"}
_FLAGS_DEBIL = {"-t", "-h"}  # solo si el valor parece host (nuclei -t = plantillas, ffuf -t = hilos)
_RE_IP = re.compile(r"^\d{1,3}(\.\d{1,3}){3}(/\d{1,2})?(:\d+)?$")
_RE_DOM = re.compile(r"^(?:[a-z0-9_-]+\.)+([a-z]{2,})(:\d+)?$")
_EXT_ARCHIVO = {"js", "ts", "py", "yaml", "yml", "json", "txt", "md", "html", "sh", "bat", "exe", "ps1", "xml", "csv",
                "lst", "log", "toml", "ini", "cfg", "conf", "gz", "zip", "jsx", "tsx", "mjs", "cjs", "out", "xlsx"}
_VALOR_NMAP = {"-p", "-oN", "-oX", "-oG", "-oA", "-oS", "-iL", "-e", "-S", "-g", "--script", "--top-ports", "--max-rate",
               "--rate", "-T", "-sI", "--exclude", "--excludefile", "--ports", "-oJ", "-oL", "--wait", "--source-port",
               "--min-rate", "--max-retries", "--host-timeout", "--script-args", "--proxies", "--adapter"}


def _parece_host(v: str) -> bool:
    v = v.strip("\"'").lower()
    if v in ("localhost", "::1", "[::1]") or v.startswith("localhost:"):
        return True
    if _RE_IP.match(v):
        return True
    m = _RE_DOM.match(v)
    return bool(m and m.group(1) not in _EXT_ARCHIVO)


def destinos_del_comando(cmd: str) -> list[str]:
    """Hosts a los que apunta el comando (minusculas, sin puerto; [::1] -> ::1). Sin duplicados, en orden."""
    cmd = str(cmd or "")
    res: list[str] = []

    def add(h):
        h = _host_de(h)
        if h and h not in res:
            res.append(h)

    for m in _RE_URL.finditer(cmd):
        add(m.group(1))
    for seg in _segmentos(cmd):
        toks = _tokens(seg)
        herr = _herramienta_en_segmento(toks) or ""
        loose = herr in ("nmap", "masscan", "hydra")
        prev_val = False
        for i, t in enumerate(toks):
            tl = t.lower()
            if prev_val:
                prev_val = False
                continue
            flag, valor = (tl.split("=", 1) + [None])[:2] if tl.startswith("-") and "=" in tl else (tl, None)
            if flag in _FLAGS_URL or (flag in _FLAGS_DEBIL and not (flag == "-h" and herr == "nmap")):
                v = valor if valor is not None else (toks[i + 1] if i + 1 < len(toks) else "")
                if valor is None:
                    prev_val = True
                v = v.strip("\"'")
                if not v or v.startswith("-"):
                    continue
                if flag in _FLAGS_URL or _parece_host(v) or _RE_URL.match(v):
                    if re.fullmatch(r"\d+", v):
                        continue
                    add(v)
                continue
            if t.startswith("-"):
                if loose and t in _VALOR_NMAP:
                    prev_val = True
                continue
            if _RE_URL.match(t) or i == 0:
                continue
            if _parece_host(t) or (loose and re.fullmatch(r"[a-z0-9_.-]+", tl) and not re.fullmatch(r"[\d,-]+", tl)
                                   and i > 0):
                add(t)
    return res


# ------------------------------------------------------------------------------------------------------------------------ decision
def decidir_ataque(cmd: str, cwd: str, hoy: date | None = None) -> tuple[str, str] | None:
    """None si el comando no lanza una herramienta de ataque. Si la lanza: ("deny"|"allow", motivo en español)."""
    herr = es_herramienta_ataque(cmd)
    if not herr:
        return None
    raiz = buscar_raiz_proyecto(cwd or os.getcwd())
    if raiz is None:
        return "deny", (f"REGLA CERO: '{herr}' es una herramienta de ataque y la carpeta de trabajo no esta dentro de un "
                        "proyecto con git; sin codigo fuente propio no se ataca nada.")
    ok, m = tiene_codigo_fuente(raiz)
    if not ok:
        return "deny", f"{m} (herramienta: {herr})"
    destinos = destinos_del_comando(cmd)
    if not destinos:
        return "deny", (f"FRENO DE ALCANCE: no se detecta ningun destino en el comando de '{herr}', asi que no se puede "
                        "comprobar contra ALCANCE.md. Indica el destino explicito (URL o --url) en localhost, un "
                        "contenedor del laboratorio o el staging firmado.")
    al = leer_alcance(raiz)
    contenedores = set(al["contenedores"]) if al else set()
    staging = al["staging"] if al else None
    staging_ok, staging_motivos = None, []
    for d in destinos:
        if d == "0.0.0.0":
            return "deny", "FRENO DE ALCANCE: 0.0.0.0 no es un destino valido (usa 127.0.0.1 o localhost)."
        if d in LOCALES:
            continue
        if d in contenedores:
            continue
        if staging and d == staging:
            if staging_ok is None:
                staging_ok, staging_motivos = requisitos_staging(raiz, hoy)
            if staging_ok:
                continue
            return "deny", (f"FRENO DE ALCANCE: el destino '{d}' es el staging de ALCANCE.md pero faltan requisitos "
                            f"(niveles 9-10): {'; '.join(staging_motivos)}.")
        falta = ("no hay ALCANCE.md" if al is None else
                 "no esta en `contenedores` ni es el `staging` exacto de ALCANCE.md")
        return "deny", (f"FRENO DE ALCANCE: el destino '{d}' esta fuera del alcance ({falta}). Solo se permite "
                        "localhost, 127.0.0.1, ::1, los contenedores listados y el staging firmado y verificado.")
    return "allow", f"alcance ok: {herr} contra {', '.join(destinos)} (proyecto {raiz})"


# ---------------------------------------------------------------------------------------------------------------------------- CLI
def _cli(argv: list[str]) -> int:
    if len(argv) < 3 or argv[1] not in ("comprobar", "propiedad"):
        print("uso: python nova_alcance.py comprobar|propiedad <carpeta>")
        return 2
    carpeta = Path(argv[2])
    raiz = buscar_raiz_proyecto(carpeta)
    if argv[1] == "comprobar":
        ok, m = tiene_codigo_fuente(carpeta)
        print(f"Regla cero: {'OK' if ok else 'NO'} - {m}")
        al = leer_alcance(raiz) if raiz else None
        if al and al["contenedores_ignorados"]:
            print(f"AVISO: contenedores ignorados por no ser nombres validos: {', '.join(al['contenedores_ignorados'])}")
        if raiz:
            ok2, mot = requisitos_staging(raiz)
            print(f"Staging (niveles 9-10): {'OK' if ok2 else 'NO'}")
            for x in mot:
                print(f"  - {x}")
        return 0 if ok else 1
    if raiz is None:
        print("No hay proyecto con git en esa carpeta.")
        return 1
    ok, m = verificar_propiedad(raiz)
    print(m)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(_cli(sys.argv))
