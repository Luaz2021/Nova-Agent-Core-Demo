r"""nova_ciclo_prod: ciclo de vida en produccion de proyectos de CLIENTES (T-101, 19/12/2026). Solo biblioteca estandar.

Complementa a nova_produccion.py (kit de 16/12) y lo REUTILIZA (checklist, salud, backup-verificar, incidentes, logs).
Uso: python nova_ciclo_prod.py <subcomando> [--proyecto RUTA] [--json]

Subcomandos:
  golive --perfil estatica|backend|laravel_compartido|flet [--url URL] [--paquete ZIP] [--php 8.3]
        Guarda su resultado en .golive_sello.json: en proyectos reales M/L la puerta de produccion lo exige en OK.
        Comprobaciones AUTOMATICAS (G-*) sobre los archivos del proyecto; cada una indica que ID del checklist manual
        respalda. Termina con `GO-LIVE <perfil>: OK|FALLA|INCOMPLETO (n/m)` y una linea `checklist --marcar` sugerida
        (solo con los IDs cuyos G-* estan todos OK; NO escribe el sello).
  vigilar [--config vigilancia.json] [--alertar] [--sin-historial]
        Uptime, TLS, caducidad de dominio (RDAP), disco, copias, logs y latido. Anade una linea al historial.
  restaurar-prueba --copia RUTA [--perfil estatica|php|sqlite|sql] [--docroot sub] [--humo /,/contacto] [--version 10.3.39]
        [--debe-contener TEXTO] [--sqlite RUTA_RELATIVA] [--control SQL] [--php RUTA_PHP]
        Restaura EN LOCAL y comprueba que funciona (servidor local, SQLite, volcado SQL via Docker si lo hay).
  dependencias [--hoy AAAA-MM-DD] [--registrar seguridad|menores|mayores|stack]
        Calendario de revisiones, fin de soporte del stack y enganche con la auditoria de dependencias (T-98).
  postmortem-guion [--id INC-...]    guion para `redactar.py` (tipo postmortem) a partir de un incidente.
  informe-mensual [--mes AAAA-MM]    informe determinista (sin IA) para el cliente + guion para el redactor.
  paquete-plesk --version vX [--php 8.3] [--salida carpeta]
        Zip `release_<vX>.zip` con raiz releases/<vX>/ para hosting sin SSH (no ejecuta composer).

Codigos de salida: 0 OK, 1 FALLA, 2 uso incorrecto, 3 NO PROBADO / INCOMPLETO. Nunca lanza trazas al usuario.
Estados: "OK", "FALLA", "NO PROBADO: motivo", "NO APLICA: motivo". NO PROBADO nunca cuenta como OK.

Archivos del proyecto (raiz): `produccion.json` (kit), `vigilancia.json` y `mantenimiento.json`.
Historiales JSONL en carpeta_produccion(raiz): vigilancia_historial.jsonl, restauraciones.jsonl.

vigilancia.json (todo opcional salvo `urls`):
  {"urls": [{"url": "https://x.es/", "esperado": 200, "max_ms": 2000, "debe_contener": "texto"}],
   "tls_dias": 21, "dominios": [{"dominio": "x.es", "dias_aviso": 30}],
   "disco": [{"ruta": "D:/copias", "min_libre_pct": 15}], "estado_url": "https://x.es/estado.json",
   "copias": [{"carpeta": "ruta", "patron": "*.sql.gz*", "max_horas": 26, "min_bytes": 1024}],
   "logs": {"rutas": ["ruta/access.log"], "u5xx": 10},
   "latido": {"archivo": "ruta/ultimo_ok.txt", "max_horas": 26}}
  `estado_url` devuelve opcionalmente {"disco_libre_pct": n, "ultima_copia": iso}. Dominio: RDAP (evento "expiration").
  Historial: {"ts", "resultados": {check: estado}, "detalles": {check: texto}} (detalles lo usa informe-mensual).

mantenimiento.json:
  {"cliente": "...", "nivel": "basico|estandar|premium",
   "sla": {"respuesta_horas": {"1": 4, "2": 8, "3": 24, "4": 72}, "resolucion_horas": {"1": 24, "2": 72},
           "disponibilidad_pct": 99.5, "horas_incluidas": 2},
   "contacto_cliente": "...",
   "revisiones": {"seguridad": "AAAA-MM-DD", "menores": "...", "mayores": "...", "stack": "..."},
   "stack": {"php": "8.3", "mariadb": "10.11"}, "auditor": null,
   "horas": [{"fecha": "AAAA-MM-DD", "horas": 1.5, "concepto": "..."}]}
"""
from __future__ import annotations

import argparse
import contextlib
import glob
import gzip
import hashlib
import http.client
import importlib.util
import json
import os
import re
import shlex
import shutil
import socket
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import tomllib
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import date, datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import nova_produccion as np_  # noqa: E402

# Enganche T-98 (auditoria de dependencias: la hace otra sesion). Rutas relativas a nova_core.
AUDITOR_DEPENDENCIAS = ["nova_auditoria_dependencias.py"]

# Inyeccion para pruebas (red, certificado, reloj). Todo None = comportamiento real.
INY: dict = {"abrir": None, "cert": None, "ahora": None}

PERFILES = ["estatica", "backend", "laravel_compartido", "flet"]
NIVELES = ("basico", "estandar", "premium")
IGNORAR_ARBOL = {".git", "node_modules", "vendor", ".venv", "venv", "env", "__pycache__", "site-packages", ".dart_tool"}

# Tabla de fin de soporte a 19/12/2026: comprobar en https://endoflife.date antes de fiarse.
EOL = {
    "php": {"8.1": "2025-12-31", "8.2": "2026-12-31", "8.3": "2027-12-31", "8.4": "2028-12-31"},
    "python": {"3.10": "2026-10-31", "3.11": "2027-10-31", "3.12": "2028-10-31", "3.13": "2029-10-31"},
    "node": {"20": "2026-04-30", "22": "2027-04-30", "24": "2028-04-30"},
    "mariadb": {"10.6": "2026-07-06", "10.11": "2028-02-16", "11.4": "2029-05-29"},
    "laravel": {"10": "2025-02-04", "11": "2026-03-12", "12": "2027-02-24"},
}
INTERVALOS = {"seguridad": 7, "menores": 30, "mayores": 90, "stack": 180}
AVISO_EOL_DIAS = 90


# ------------------------------------------------------------------------------------------------ utilidades
def _ahora() -> datetime:
    return INY.get("ahora") or datetime.now()


def _hoy() -> date:
    return _ahora().date()


def _leer_json(ruta):
    return np_._leer_json(ruta)


def _leer_jsonl(ruta) -> list[dict]:
    out = []
    try:
        for linea in Path(ruta).read_text(encoding="utf-8", errors="replace").splitlines():
            linea = linea.strip()
            if not linea:
                continue
            try:
                d = json.loads(linea)
            except ValueError:
                continue
            if isinstance(d, dict):
                out.append(d)
    except OSError:
        pass
    return out


def _anadir_jsonl(ruta, obj: dict) -> None:
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def _fecha(s) -> date | None:
    try:
        return date.fromisoformat(str(s)[:10])
    except (ValueError, TypeError):
        return None


def _dt(s) -> datetime | None:
    try:
        return datetime.fromisoformat(str(s).replace("Z", "")).replace(tzinfo=None)
    except (ValueError, TypeError):
        return None


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _sin_acentos(s) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(s or "")) if unicodedata.category(c) != "Mn").lower().strip()


def _leer_texto(p: Path, tope: int = 2_000_000) -> str:
    try:
        with open(p, "rb") as f:
            return f.read(tope).decode("utf-8", "replace")
    except OSError:
        return ""


def _recorrer(raiz: Path, ignorar=IGNORAR_ARBOL, tope: int = 30000):
    n = 0
    for base, dirs, files in os.walk(raiz):
        dirs[:] = [d for d in dirs if d not in ignorar]
        for f in files:
            n += 1
            if n > tope:
                return
            yield Path(base) / f


def _mant(raiz) -> dict:
    d = _leer_json(Path(raiz) / "mantenimiento.json")
    return d if isinstance(d, dict) else {}


def _dur(horas: float | None) -> str:
    if horas is None:
        return "sin dato"
    m = round(horas * 60)
    if m < 60:
        return f"{m} min"
    return f"{m // 60} h {m % 60:02d} min" if m % 60 else f"{m // 60} h"


def _estado_corto(estado: str) -> str:
    return estado.split(":")[0].strip()


def _chk(id_: str, estado: str, detalle: str, relacion: list[str] | None = None) -> dict:
    return {"id": id_, "estado": estado, "detalle": detalle, "relacion": list(relacion or [])}


# ------------------------------------------------------------------------------------------------ red inyectable
class _SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def _peticion(url: str, cuerpo: bool = False, seguir: bool = True, timeout: float = 10):
    """(status, cabeceras en minusculas, cuerpo|None). Lanza URLError/OSError si no hay conexion."""
    req = urllib.request.Request(url, headers={"User-Agent": "Nova-Ciclo/1.0"})
    abrir = INY.get("abrir")
    if abrir is None:
        abrir = urllib.request.urlopen if seguir else urllib.request.build_opener(_SinRedireccion).open
    try:
        with abrir(req, timeout=timeout) as r:
            h = {k.lower(): v for k, v in r.headers.items()}
            return r.status, h, (r.read(1 << 20) if cuerpo else None)
    except urllib.error.HTTPError as e:
        h = {k.lower(): v for k, v in (e.headers.items() if e.headers else [])}
        body = None
        if cuerpo:
            with contextlib.suppress(Exception):
                body = e.read(1 << 20)
        return e.code, h, body
    except http.client.HTTPException as e:
        raise OSError(f"respuesta HTTP inválida ({type(e).__name__})") from e


def _fallo_red(host: str, e: Exception, que: str) -> tuple[str, str]:
    if not np_._hay_red(host):
        return "NO PROBADO", "sin red: no se pudo comprobar"
    return "FALLA", f"{que}: {type(e).__name__}"


def _http(url: str, esperado: int = 200, max_ms: float | None = None) -> tuple[str, str]:
    return np_.comprobar_http(url, esperado, max_ms, abrir=INY.get("abrir"))


def _tls(host: str, puerto: int, min_dias: float) -> tuple[str, str]:
    kw = {"ahora": INY["ahora"].timestamp()} if INY.get("ahora") else {}
    if INY.get("cert"):
        kw["obtener"] = INY["cert"]
    return np_.comprobar_tls(host, puerto, min_dias, **kw)


# ------------------------------------------------------------------------------------------------ golive: comunes
RE_ENV_SEGURO = (".example", ".sample", ".dist", ".template")
EXT_VOLCADO = (".sql", ".sql.gz", ".sql.zip", ".sql.enc", ".sql.gz.enc", ".dump", ".bak", ".sqlite", ".sqlite3")
EXT_ARCHIVO = (".zip", ".tar", ".tar.gz", ".tgz", ".rar", ".7z")
DIRS_COPIAS = ("backups", "backup", "copias", "_backups")


def _es_sensible(rel: str) -> bool:
    """Lo que nunca viaja en un paquete: .git a cualquier nivel, copias de base de datos, copias y archivos sueltos en la
    raíz y credenciales de composer. (.env anidados y claves no se excluyen en silencio: hacen FALLAR el paquete.)"""
    p = rel.lower().split("/")
    n = p[-1]
    if ".git" in p:
        return True
    if p[0] in DIRS_COPIAS and len(p) > 1:
        return True
    if len(p) == 1 and n.endswith(EXT_ARCHIVO):
        return True
    if n == "auth.json" or (n.startswith("secrets") and n.endswith(".json")):
        return True
    if p[0] == "vendor" or p[:2] == ["database", "schema"]:  # el esquema de Laravel es código
        return False
    return n.endswith(EXT_VOLCADO)


def _es_secreto(rel: str, ruta: Path) -> bool:
    n = rel.replace("\\", "/").rsplit("/", 1)[-1].lower()
    if re.match(r"\.env($|[.~_-])", n) and not n.endswith(RE_ENV_SEGURO):
        return True
    if n.endswith(".pem") and rel.replace("\\", "/").startswith("vendor/") and ruta.is_file():
        return "PRIVATE KEY" in _leer_texto(ruta)  # los certificados públicos (cacert.pem) de las librerías no son un secreto
    if n.endswith((".pem", ".key", ".pfx", ".p12", ".ppk")) or n in ("id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"):
        return True
    if n.endswith((".sqlite", ".sqlite3", ".db")):
        try:
            return ruta.stat().st_size > 0
        except OSError:
            return False
    return False


def _ficheros_git(raiz: Path) -> list[str] | None:
    if not (raiz / ".git").exists():
        return None
    try:
        r = subprocess.run(["git", "-C", str(raiz), "ls-files", "-z"], capture_output=True, timeout=30)
        if r.returncode == 0:  # -z: sin él, git entrecomilla las rutas con acentos y no se encontraban
            return [x for x in r.stdout.decode("utf-8", "replace").split("\0") if x]
    except (OSError, subprocess.SubprocessError):
        pass
    return None


_ESC: dict = {}
EXT_BINARIA = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".ico", ".pdf", ".zip", ".gz", ".woff", ".woff2", ".ttf", ".eot",
               ".mp4", ".webm", ".mp3", ".phar", ".exe", ".dll"}


def _escaner():
    """El mismo escáner de claves del hook de commit. LANZA si no está: quien llama lo dice (nunca pasa en silencio)."""
    if "mod" not in _ESC:
        ruta = AQUI.parent / "antigravity" / "scripts" / "security" / "entropy_secret_scanner.py"
        spec = importlib.util.spec_from_file_location("nova_escaner_claves", ruta)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _ESC["mod"] = mod
    return _ESC["mod"]


def _claves_escritas(raiz: Path, rels, solo_formato: bool = False) -> list[str]:
    """Archivos con claves escritas dentro ("ruta:línea", nunca el valor). Respeta .guardianignore, igual que el commit.
    solo_formato: para lo ya compilado (dist/): solo claves con formato conocido, y no las de Google (en web son públicas)."""
    esc = _escaner()
    reglas = esc.load_guardianignore(raiz)
    out = []
    for rel in rels:
        rel = rel.replace("\\", "/")
        p = raiz / rel
        if p.suffix.lower() in EXT_BINARIA or rel.startswith(("vendor/", "node_modules/")) or not p.is_file():
            continue
        if solo_formato:
            hall = [h for n, ln in enumerate(_leer_texto(p).splitlines(), 1) for h in esc.scan_line(ln, n, p)
                    if str(h["type"]).startswith("PATRON") and "Google" not in str(h["type"])]
        else:
            hall = esc.scan_file(p, raiz, reglas, _leer_texto(p))
        out += [f"{rel}:{h['line']}" for h in hall if h["blocking"]][:1]
    return out


def g_claves_codigo(raiz: Path) -> dict:
    rels = _ficheros_git(raiz)
    if rels is None:
        rels = [p.relative_to(raiz).as_posix() for p in _recorrer(raiz)]
    try:
        malos = _claves_escritas(raiz, rels)
    except Exception as e:
        return _chk("G-CLAVES", "NO PROBADO", f"NO PROBADO: el escáner de claves no funcionó ({type(e).__name__})", ["C4"])
    if malos:
        return _chk("G-CLAVES", "FALLA", "claves escritas en: " + ", ".join(malos[:8]), ["C4"])
    return _chk("G-CLAVES", "OK", "sin claves escritas dentro de los archivos", ["C4"])


def g_secretos(raiz: Path) -> dict:
    git = _ficheros_git(raiz)
    if git is not None:
        rels = [(g, raiz / g) for g in git]
        donde = "git ls-files"
    else:
        rels = [(str(p.relative_to(raiz)), p) for p in _recorrer(raiz)]
        donde = "árbol (sin git)"
    malos = [r for r, p in rels if _es_secreto(r, p) and p.exists()]
    if malos:
        return _chk("G-SECRETOS", "FALLA", f"secretos en {donde}: " + ", ".join(sorted(malos)[:8]), ["C4"])
    return _chk("G-SECRETOS", "OK", f"sin .env, claves ni bases de datos con datos en {donde}", ["C4"])


def g_gitignore(raiz: Path) -> dict:
    gi = raiz / ".gitignore"
    if not gi.is_file():
        return _chk("G-GITIGNORE", "FALLA", "no hay .gitignore", ["C4"])
    try:  # lo dice git (cuentan los "!" y el orden); fuera de un repo, se mira el texto
        r = subprocess.run(["git", "-C", str(raiz), "-c", "core.excludesFile=", "check-ignore", "-q", "--no-index", ".env"],
                           capture_output=True, timeout=15).returncode if (raiz / ".git").exists() else -1
    except (OSError, subprocess.SubprocessError):
        r = -1
    if r == 0 or (r != 1 and any(re.match(r"^/?\.env\*?\s*$", ln.strip()) for ln in _leer_texto(gi).splitlines())):
        return _chk("G-GITIGNORE", "OK", ".env está en .gitignore", ["C4"])
    return _chk("G-GITIGNORE", "FALLA", ".env no está en .gitignore", ["C4"])


RE_SIN_RELLENAR = re.compile(r"RELLENAR|<donde>|<quién>|<ok/falló y qué>")


def g_vuelta(raiz: Path) -> dict:
    for p in _recorrer(raiz):
        if p.name.lower() == "05-vuelta-atras.md":
            texto = _leer_texto(p)
            if len(texto.strip()) < 20 or RE_SIN_RELLENAR.search(texto):
                return _chk("G-VUELTA", "FALLA", f"{p.relative_to(raiz)} está vacío o sin rellenar", [])
            return _chk("G-VUELTA", "OK", f"docs de vuelta atrás: {p.relative_to(raiz)}", [])
    for p in _recorrer(raiz):
        if p.name.lower() == "despliegue.md" and re.search(r"(?i)vuelta atr[aá]s|rollback", _leer_texto(p)):
            return _chk("G-VUELTA", "OK", f"sección de vuelta atrás en {p.relative_to(raiz)}", [])
    return _chk("G-VUELTA", "FALLA", "no hay 05-vuelta-atras.md ni sección «vuelta atrás»/«rollback» en DESPLIEGUE.md", [])


def g_restauracion(raiz: Path, dias: float = 7) -> dict:
    """C1 exige una restauracion PROBADA reciente (restaurar-prueba o backup-verificar), no solo el documento."""
    regs = [r for r in _leer_jsonl(np_.carpeta_produccion(raiz) / "restauraciones.jsonl") if r.get("resultado") == "OK"]
    fechas = [d for d in (_dt(r.get("ts")) for r in regs) if d]
    if not fechas:
        return _chk("G-RESTAURACION", "FALLA", "ninguna restauración de prueba en OK (ejecuta restaurar-prueba)", ["C1"])
    edad = (_ahora() - max(fechas)).total_seconds() / 86400
    if edad > dias:
        return _chk("G-RESTAURACION", "FALLA", f"la última restauración en OK tiene {edad:.0f} días (máx. {dias:.0f})", ["C1"])
    return _chk("G-RESTAURACION", "OK", f"restauración de prueba en OK hace {edad:.1f} días", ["C1"])


def g_backups(raiz: Path) -> dict:
    for p in _recorrer(raiz):
        if p.name.lower() == "06-backups.md":
            if "RELLENAR" in _leer_texto(p):
                return _chk("G-BACKUPS", "FALLA", f"{p.relative_to(raiz)} aún tiene RELLENAR", ["C1"])
            return _chk("G-BACKUPS", "OK", f"{p.relative_to(raiz)} completo (la restauración probada va aparte: restaurar-prueba)", ["C1"])
    return _chk("G-BACKUPS", "FALLA", "no existe 06-backups.md", ["C1"])


def g_vigilancia(raiz: Path) -> dict:
    d = _leer_json(raiz / "vigilancia.json")
    if not isinstance(d, dict):
        return _chk("G-VIGILANCIA", "FALLA", "vigilancia.json no existe o no es JSON válido", ["C6"])
    urls = d.get("urls")
    if not isinstance(urls, list) or not any(isinstance(u, dict) and u.get("url") for u in urls):
        return _chk("G-VIGILANCIA", "FALLA", "vigilancia.json sin ninguna url", ["C6"])
    return _chk("G-VIGILANCIA", "OK", f"vigilancia.json válido ({len(urls)} url)", ["C6"])


def g_mant(raiz: Path) -> dict:
    d = _leer_json(raiz / "mantenimiento.json")
    if not isinstance(d, dict):
        return _chk("G-MANT", "FALLA", "mantenimiento.json no existe o no es JSON válido")
    if _sin_acentos(d.get("nivel")) not in NIVELES:
        return _chk("G-MANT", "FALLA", "mantenimiento.json sin nivel de SLA (basico|estandar|premium)")
    return _chk("G-MANT", "OK", f"nivel de SLA: {_sin_acentos(d.get('nivel'))}")


def _comunes(raiz: Path) -> list[dict]:
    return [g_secretos(raiz), g_claves_codigo(raiz), g_gitignore(raiz), g_vuelta(raiz), g_backups(raiz), g_restauracion(raiz), g_vigilancia(raiz),
            g_mant(raiz)]


# ------------------------------------------------------------------------------------------------ golive: estatica
def _dir_publicada(raiz: Path) -> Path:
    for c in ("dist", "build", "public"):
        if (raiz / c / "index.html").is_file():
            return raiz / c
    if (raiz / "index.html").is_file():
        return raiz
    for c in ("dist", "build", "public"):
        if (raiz / c).is_dir():
            return raiz / c
    return raiz


RE_MIXTO = re.compile(r"""(?:\bsrc|\bsrcset|\bposter|<link\b[^>]*?\bhref|\baction)\s*=\s*["']\s*http://|url\(\s*["']?http://""", re.I)


def _sin_comentarios(html: str) -> str:
    return re.sub(r"<!--.*?-->", "", html, flags=re.S)


def g_publicado(raiz: Path, pub: Path) -> dict:
    """La carpeta que se sube se mira entera: lo que git ignora (un .env en dist/) también acaba en internet."""
    if pub == raiz and (raiz / "package.json").is_file():
        return _chk("G-PUBLICADO", "NO APLICA", "NO APLICA: no hay carpeta compilada (dist, build o public); si subes la raíz a mano, no subas el .env", ["C4"])
    rels = [p.relative_to(raiz).as_posix() for p in _recorrer(pub)]
    malos = [r for r in rels if _es_secreto(r, raiz / r)]
    try:
        malos += [r for r in _claves_escritas(raiz, rels, solo_formato=True) if r.rsplit(":", 1)[0] not in malos]
    except Exception as e:
        return _chk("G-PUBLICADO", "NO PROBADO", f"NO PROBADO: el escáner de claves no funcionó ({type(e).__name__})", ["C4"])
    if malos:
        return _chk("G-PUBLICADO", "FALLA", "en la carpeta que se publica hay secretos: " + ", ".join(sorted(malos)[:8]), ["C4"])
    return _chk("G-PUBLICADO", "OK", f"sin secretos en la carpeta que se publica ({len(rels)} archivos)", ["C4"])


def checks_estatica(raiz: Path) -> list[dict]:
    pub = _dir_publicada(raiz)
    donde = str(pub.relative_to(raiz)) if pub != raiz else "raíz"
    out = []
    for nombre, id_ in (("index.html", "G-INDEX"), ("404.html", "G-404"), ("robots.txt", "G-ROBOTS"), ("sitemap.xml", "G-SITEMAP")):
        ok = (pub / nombre).is_file()
        out.append(_chk(id_, "OK" if ok else "FALLA", f"{nombre} {'existe' if ok else 'no existe'} en {donde}", []))
    idx = _sin_comentarios(_leer_texto(pub / "index.html"))
    ok = bool(re.search(r"<meta[^>]+name=[\"']viewport[\"']", idx, re.I))
    out.append(_chk("G-VIEWPORT", "OK" if ok else "FALLA", "meta viewport " + ("presente" if ok else "ausente") + " en index.html", []))
    mixtos = [str(p.relative_to(pub)) for p in _recorrer(pub) if p.suffix.lower() in (".html", ".htm", ".css") and RE_MIXTO.search(_sin_comentarios(_leer_texto(p)))]
    out.append(_chk("G-MIXTO", "FALLA" if mixtos else "OK",
                    ("recursos http:// (contenido mixto) en " + ", ".join(mixtos[:6])) if mixtos else "sin recursos http:// en el html/css", ["C4"]))
    mapas = [str(p.relative_to(pub)) for p in _recorrer(pub) if p.suffix.lower() == ".map"]
    out.append(_chk("G-MAPS", "FALLA" if mapas else "OK",
                    ("source maps publicados: " + ", ".join(mapas[:6])) if mapas else "sin *.map en la carpeta publicada", ["C4"]))
    out.append(g_publicado(raiz, pub))
    return out


# ------------------------------------------------------------------------------------------------ golive: backend
CODIGO_EXT = {".py", ".js", ".ts", ".mjs", ".cjs", ".php", ".go", ".java", ".rb", ".cs"}


def checks_backend(raiz: Path) -> list[dict]:
    out = []
    hallado = None
    for p in _recorrer(raiz):
        if p.suffix.lower() in CODIGO_EXT and not re.search(r"(^|/)(tests?|__tests__)(/|$)|test_|\.test\.|\.spec\.", str(p.relative_to(raiz)).replace("\\", "/")):
            if re.search(r"""["'`]/health(z|/)?["'`]""", _leer_texto(p, 500_000)):
                hallado = p.relative_to(raiz)
                break
    out.append(_chk("G-HEALTH", "OK" if hallado else "FALLA", f"ruta /health en {hallado}" if hallado else "no hay ruta /health en el código", ["C6"]))
    locks = [n for n in ("poetry.lock", "uv.lock", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "Pipfile.lock") if (raiz / n).is_file()]
    reqs = list(raiz.glob("requirements*.txt"))
    sueltas = []
    for r in reqs:
        for ln in _leer_texto(r).splitlines():
            ln = ln.split("#")[0].strip()
            if ln and not ln.startswith(("-", "git+", "http")) and "==" not in ln:
                sueltas.append(f"{r.name}: {ln}")
    if locks and not sueltas:
        out.append(_chk("G-DEPS", "OK", "dependencias fijadas con " + ", ".join(locks), []))
    elif reqs and not sueltas:
        out.append(_chk("G-DEPS", "OK", "requirements con versiones exactas (==)", []))
    elif sueltas:
        out.append(_chk("G-DEPS", "FALLA", "dependencias sin fijar: " + "; ".join(sueltas[:5]), []))
    else:
        out.append(_chk("G-DEPS", "FALLA", "sin lock ni requirements con ==", []))
    malos = []
    for p in _recorrer(raiz):
        n = p.name.lower()
        if ".production" in n or ".prod" in n:
            if re.search(r"(?im)^\s*(?:export\s+)?(?:APP_)?DEBUG\s*=\s*[\"']?(true|1|on|yes)\b", _leer_texto(p)):
                malos.append(str(p.relative_to(raiz)))
    out.append(_chk("G-DEBUG", "FALLA" if malos else "OK",
                    ("DEBUG activado en " + ", ".join(malos)) if malos else "ningún DEBUG=True en archivos de producción", ["C5"]))
    ej = raiz / ".env.example"
    if not ej.is_file():
        out.append(_chk("G-ENVEJEMPLO", "NO APLICA", "NO APLICA: no hay .env.example", ["C4"]))
    else:
        sosp = []
        for ln in _leer_texto(ej).splitlines():
            m = re.match(r"^\s*([A-Za-z0-9_]*(?:KEY|SECRET|TOKEN|PASSWORD)[A-Za-z0-9_]*)\s*=\s*[\"']?([A-Za-z0-9+/_\-=]{20,})[\"']?\s*$", ln)
            if m:
                sosp.append(m.group(1))
        out.append(_chk("G-ENVEJEMPLO", "FALLA" if sosp else "OK",
                        ("valores con pinta de secreto en .env.example: " + ", ".join(sosp)) if sosp else ".env.example sin valores con pinta de secreto", ["C4"]))
    return out


# ------------------------------------------------------------------------------------------------ golive: laravel
def _vtuple(s: str) -> tuple[int, int, int]:
    p = [int(x) if x.isdigit() else 0 for x in (s.split(".") + ["0", "0"])[:3]]
    return p[0], p[1], p[2]


def _clausula(c: str, v: tuple[int, int, int]) -> bool:
    m = re.match(r"^(\^|~|>=|<=|>|<|==|=|!=)?\s*v?(\d+(?:\.\d+)?(?:\.\d+)?(?:\.\*)?)", c.strip())
    if not m:
        return True
    op, num = m.group(1) or "=", m.group(2)
    if num.endswith(".*"):
        n = len(num[:-2].split("."))
        return v[:n] == _vtuple(num[:-2])[:n]
    b = _vtuple(num)
    n = len(num.split("."))
    if op == "^":
        sup = (b[0] + 1, 0, 0) if b[0] > 0 else (0, b[1] + 1, 0)
        return b <= v < sup
    if op == "~":
        sup = (b[0] + 1, 0, 0) if n <= 2 else (b[0], b[1] + 1, 0)
        return b <= v < sup
    return {">=": v >= b, "<=": v <= b, ">": v > b, "<": v < b, "!=": v != b}.get(op, v[:n] == b[:n])


def php_compatible(restriccion: str, version: str) -> bool:
    """Evalua una restriccion de composer (^8.2, >=8.1, ~8.3.0, 8.2.*, A || B, A B) contra la version del hosting."""
    v = _vtuple(version)
    v = (v[0], v[1], v[2] if len(version.split(".")) > 2 else 99)
    for alt in re.split(r"\s*\|\|?\s*", restriccion.strip()):
        clausulas = [c for c in re.split(r"[\s,]+", alt.strip()) if c]
        if clausulas and all(_clausula(c, v) for c in clausulas):
            return True
    return False


def checks_laravel(raiz: Path, php_ver: str = "8.3") -> list[dict]:
    out = []
    d = _leer_json(raiz / "composer.json") if (raiz / "composer.json").is_file() else None
    falta = [n for n in ("composer.json", "composer.lock") if not (raiz / n).is_file()]
    out.append(_chk("G-COMPOSER", "FALLA" if falta or not isinstance(d, dict) else "OK",
                    ("falta " + ", ".join(falta)) if falta else ("composer.json no es JSON válido" if not isinstance(d, dict) else "composer.json y composer.lock presentes"), []))
    rest = ((d or {}).get("require") or {}).get("php") if isinstance(d, dict) else None
    if not rest:
        out.append(_chk("G-PHPVER", "FALLA", "composer.json sin restricción «php»", []))
    elif php_compatible(str(rest), php_ver):
        out.append(_chk("G-PHPVER", "OK", f"php {rest} es compatible con el hosting ({php_ver})", []))
    else:
        out.append(_chk("G-PHPVER", "FALLA", f"php {rest} NO es compatible con el hosting ({php_ver})", []))
    faltan = [n for n in ("public/index.php", "public/.htaccess") if not (raiz / n).is_file()]
    out.append(_chk("G-PUBLIC", "FALLA" if faltan else "OK", ("falta " + ", ".join(faltan)) if faltan else "public/index.php y public/.htaccess presentes", []))
    mig = sorted((raiz / "database" / "migrations").glob("*.php")) if (raiz / "database" / "migrations").is_dir() else []
    sin_down = [m.name for m in mig if not re.search(r"function\s+down\s*\(", _leer_texto(m))]
    if sin_down:
        out.append(_chk("G-MIGRA", "FALLA", f"{len(sin_down)} migración(es) sin down(): " + ", ".join(sin_down[:6]), []))
    else:
        out.append(_chk("G-MIGRA", "OK", f"{len(mig)} migración(es), todas con down()", []))
    malos = [p.name for p in raiz.glob(".env.production*") if re.search(r"(?im)^\s*APP_DEBUG\s*=\s*[\"']?(true|1)\b", _leer_texto(p))]
    out.append(_chk("G-APPDEBUG", "FALLA" if malos else "OK", ("APP_DEBUG=true en " + ", ".join(malos)) if malos else "ningún APP_DEBUG=true en .env.production*", ["C5"]))
    lista: list[Path] = []
    for sub in ("app", "routes", "config", "database", "public"):
        lista += sorted((raiz / sub).rglob("*.php")) if (raiz / sub).is_dir() else []
    if (raiz / "bootstrap").is_dir():
        lista += sorted((raiz / "bootstrap").glob("*.php"))  # sin bootstrap/cache
    if (raiz / "artisan").is_file():
        lista.append(raiz / "artisan")
    php = shutil.which("php")
    if not lista:
        out.append(_chk("G-PHPLINT", "NO PROBADO", "NO PROBADO: no se encontró ningún archivo PHP que revisar (app, routes, config, database, public, bootstrap, artisan)", []))
    elif not php:
        out.append(_chk("G-PHPLINT", "NO PROBADO", "NO PROBADO: php no está en el PATH", []))
    else:
        errores, n = [], 0
        for p in lista:
            n += 1
            try:
                r = subprocess.run([php, "-l", str(p)], capture_output=True, timeout=30)
                if r.returncode != 0:
                    errores.append(str(p.relative_to(raiz)))
            except (OSError, subprocess.SubprocessError):
                errores.append(str(p.relative_to(raiz)) + " (no se pudo ejecutar)")
        out.append(_chk("G-PHPLINT", "FALLA" if errores else "OK",
                        ("php -l falla en " + ", ".join(errores[:6])) if errores else f"php -l correcto en {n} archivo(s)", []))
    return out


def check_paquete(zip_ruta: Path) -> dict:
    try:
        with zipfile.ZipFile(zip_ruta) as z:
            nombres = [n.replace("\\", "/") for n in z.namelist()]
            publicos = {n.replace("\\", "/") for n in z.namelist() if "/vendor/" in "/" + n and n.lower().endswith(".pem")
                        and b"PRIVATE KEY" not in z.read(n)}
    except (OSError, zipfile.BadZipFile) as e:
        return _chk("G-PAQUETE", "FALLA", f"no se pudo abrir el zip ({type(e).__name__})", [])
    aut = [n for n in nombres if n.endswith("vendor/autoload.php")]
    if not aut:
        return _chk("G-PAQUETE", "FALLA", "el zip no contiene vendor/autoload.php (ejecuta `composer install --no-dev --optimize-autoloader` antes)", [])
    pref = min(aut, key=len)[: -len("vendor/autoload.php")]
    rel = [n[len(pref):] for n in nombres if n.startswith(pref)]
    malos = []
    for r in rel:
        p = r.split("/")
        if (p[0].startswith(".env") or (_es_secreto(r, Path(r)) and pref + r not in publicos) or p[0] in ("node_modules", "tests") or (r and not r.endswith("/") and _es_sensible(r))
                or (p[:2] == ["storage", "logs"] and p[-1].endswith(".log"))
                or p[-1].lower().endswith(".map")
                or p[-1].lower().endswith((".sqlite", ".sqlite3"))):
            malos.append(r)
    if malos:
        return _chk("G-PAQUETE", "FALLA", "el zip contiene archivos que no deben ir: " + ", ".join(sorted(malos)[:6]), [])
    return _chk("G-PAQUETE", "OK", f"el zip lleva vendor/autoload.php y no lleva .env, .git, logs, node_modules ni tests ({len(rel)} entradas)", [])


# ------------------------------------------------------------------------------------------------ golive: flet
def checks_flet(raiz: Path) -> list[dict]:
    out = []
    pyp = {}
    if (raiz / "pyproject.toml").is_file():
        with contextlib.suppress(OSError, tomllib.TOMLDecodeError):
            pyp = tomllib.loads(_leer_texto(raiz / "pyproject.toml"))
    textos = [_leer_texto(raiz / "pyproject.toml")] + [_leer_texto(r) for r in raiz.glob("requirements*.txt")]
    fijado = any(re.search(r"""(?i)["'\s]flet(\[[^\]]*\])?\s*==\s*\d""", "\n" + t) or re.search(r"(?im)^flet(\[[^\]]*\])?==\d", t) for t in textos)
    out.append(_chk("G-FLET-DEP", "OK" if fijado else "FALLA", "flet fijado a versión exacta (==)" if fijado else "flet no está fijado con == en pyproject.toml/requirements", []))
    app = ((pyp.get("tool") or {}).get("flet") or {}).get("app") or {}
    cands = []
    if app.get("path") or app.get("module"):
        cands.append(raiz / str(app.get("path", ".")) / (str(app.get("module", "main")) + ".py"))
    cands += [raiz / "main.py", raiz / "src" / "main.py"]
    main = next((c for c in cands if c.is_file()), None)
    if main and re.search(r"\b(?:ft|flet)\.(?:app|run)\s*\(", _leer_texto(main)):
        out.append(_chk("G-FLET-MAIN", "OK", f"{main.relative_to(raiz)} con ft.app()/ft.run()", []))
    else:
        out.append(_chk("G-FLET-MAIN", "FALLA", "no hay main.py (o el de [tool.flet]) con ft.app( / ft.run(", []))
    ver = (pyp.get("project") or {}).get("version") or ((pyp.get("tool") or {}).get("flet") or {}).get("version")
    out.append(_chk("G-FLET-VERSION", "OK" if ver else "FALLA", f"versión del proyecto: {ver}" if ver else "versión del proyecto no declarada en pyproject.toml", []))
    assets = raiz / "assets"
    icono = next((p.name for p in assets.glob("icon*")), None) if assets.is_dir() else None
    out.append(_chk("G-FLET-ICONO", "OK" if icono else "FALLA", f"assets/{icono}" if icono else "falta assets/ con icono (icon.png)", []))
    return out


# ------------------------------------------------------------------------------------------------ golive: url
def checks_url(url: str) -> list[dict]:
    out = []
    u = urllib.parse.urlparse(url)
    host = u.hostname or ""
    e, d = _http(url)
    out.append(_chk("G-HTTP", e, d, []))
    if u.scheme == "https":
        e, d = _tls(host, u.port or 443, 14)
        out.append(_chk("G-TLS", e, d, []))
    try:
        _, h, _ = _peticion(url)
        falt = []
        if "strict-transport-security" not in h:
            falt.append("Strict-Transport-Security")
        if "nosniff" not in h.get("x-content-type-options", "").lower():
            falt.append("X-Content-Type-Options: nosniff")
        csp = h.get("content-security-policy", "").strip()
        if not csp:
            falt.append("Content-Security-Policy (o frame-ancestors)")
        out.append(_chk("G-CABECERAS", "FALLA" if falt else "OK", ("faltan cabeceras: " + ", ".join(falt)) if falt else "HSTS, nosniff y CSP presentes", ["C4"]))
    except (urllib.error.URLError, OSError) as ex:
        e, d = _fallo_red(host, ex, "no se pudieron leer las cabeceras")
        out.append(_chk("G-CABECERAS", e, d, ["C4"]))
    if u.scheme == "https":
        http_url = urllib.parse.urlunparse(("http", u.netloc, u.path or "/", "", "", ""))
        try:
            st, h, _ = _peticion(http_url, seguir=False)
            if st in (301, 302, 303, 307, 308) and h.get("location", "").lower().startswith("https://"):
                out.append(_chk("G-HTTPS", "OK", f"http:// redirige a https:// (HTTP {st})", ["C4"]))
            else:
                out.append(_chk("G-HTTPS", "FALLA", f"http:// no redirige a https:// (HTTP {st})", ["C4"]))
        except (urllib.error.URLError, OSError) as ex:
            e, d = _fallo_red(host, ex, "no se pudo probar la redirección a https")
            out.append(_chk("G-HTTPS", e, d, ["C4"]))
    else:
        out.append(_chk("G-HTTPS", "FALLA", "la URL es http://, no https://", ["C4"]))
    return out


def golive(raiz: Path, perfil: str, url: str | None = None, paquete: str | None = None, php: str = "8.3") -> list[dict]:
    ch = _comunes(raiz)
    if perfil == "estatica":
        ch += checks_estatica(raiz)
    elif perfil == "backend":
        ch += checks_backend(raiz)
    elif perfil == "laravel_compartido":
        ch += checks_laravel(raiz, php)
        if paquete:
            ch.append(check_paquete(Path(paquete)))
    elif perfil == "flet":
        ch += checks_flet(raiz)
    if url:
        ch += checks_url(url)
    return ch


def _resumen_golive(ch: list[dict]) -> str:
    estados = [_estado_corto(c["estado"]) for c in ch]
    if "FALLA" in estados:
        return "FALLA"
    if "NO PROBADO" in estados:
        return "INCOMPLETO"
    return "OK"


def _marcas_sugeridas(ch: list[dict]) -> list[str]:
    por: dict[str, list[str]] = {}
    for c in ch:
        for r in c["relacion"]:
            por.setdefault(r, []).append(_estado_corto(c["estado"]))
    return sorted((i for i, es in por.items() if all(e in ("OK", "NO APLICA") for e in es)), key=lambda x: (len(x), x))


def cmd_golive(a) -> tuple[int, list[str], dict]:
    raiz = np_.resolver_raiz(a.proyecto)
    if not raiz.is_dir():
        return 2, [f"No existe la carpeta del proyecto: {raiz}"], {}
    if a.paquete and not Path(a.paquete).is_file():
        return 2, [f"No existe el paquete: {a.paquete}"], {}
    ch = golive(raiz, a.perfil, a.url, a.paquete, a.php)
    res = _resumen_golive(ch)
    pendientes = [f"{c['id']} {_estado_corto(c['estado'])}" for c in ch if _estado_corto(c["estado"]) in ("FALLA", "NO PROBADO")]
    np_.escribir_golive(raiz, a.perfil, res, pendientes)
    ok = sum(1 for c in ch if _estado_corto(c["estado"]) in ("OK", "NO APLICA"))
    lineas = [f"[{_estado_corto(c['estado'])}] {c['id']}" + (f" ({', '.join(c['relacion'])})" if c["relacion"] else "") + f": {c['detalle']}" for c in ch]
    lineas.append(f"GO-LIVE {a.perfil}: {res} ({ok}/{len(ch)})")
    marcas = _marcas_sugeridas(ch)
    if marcas:
        lineas.append("Marcas sugeridas (NO se escribe el sello; las pones tú): python nova_produccion.py checklist "
                      + " ".join(f'--marcar "{i}=OK"' for i in marcas) + f' --proyecto "{raiz}"')
    return {"OK": 0, "FALLA": 1, "INCOMPLETO": 3}[res], lineas, {"resultado": res, "perfil": a.perfil, "ok": ok, "total": len(ch),
                                                                  "comprobaciones": ch, "marcas_sugeridas": marcas}


# ------------------------------------------------------------------------------------------------ vigilar
def _check_url(u: dict) -> tuple[str, str]:
    url = str(u.get("url", ""))
    e, d = _http(url, int(u.get("esperado", 200)), u.get("max_ms"))
    if e == "OK" and u.get("debe_contener"):
        try:
            _, _, body = _peticion(url, cuerpo=True)
            if str(u["debe_contener"]) not in (body or b"").decode("utf-8", "replace"):
                return "FALLA", f"{d}; falta el texto esperado"
        except (urllib.error.URLError, OSError) as ex:
            return _fallo_red(urllib.parse.urlparse(url).hostname or "", ex, "no se pudo leer el cuerpo")
    return e, d


def _check_dominio(dom: str, dias_aviso: float) -> tuple[str, str]:
    try:
        st, _, body = _peticion(f"https://rdap.org/domain/{urllib.parse.quote(dom)}", cuerpo=True)
    except (urllib.error.URLError, OSError) as ex:
        return "NO PROBADO", f"sin red o RDAP no disponible ({type(ex).__name__})"
    if st != 200 or not body:
        return "NO PROBADO", f"RDAP respondió HTTP {st}: sin dato de caducidad"
    try:
        j = json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return "NO PROBADO", "RDAP devolvió algo que no es JSON"
    fechas = [_dt(e.get("eventDate")) for e in (j.get("events") or []) if isinstance(e, dict) and e.get("eventAction") == "expiration"]
    fechas = [f for f in fechas if f]
    if not fechas:
        return "NO PROBADO", "RDAP sin evento de caducidad"
    dias = (fechas[0] - _ahora()).total_seconds() / 86400
    if dias < 0:
        return "FALLA", f"dominio caducado hace {-dias:.0f} días"
    if dias < dias_aviso:
        return "FALLA", f"el dominio caduca en {dias:.0f} días (aviso a {dias_aviso:g})"
    return "OK", f"dominio válido, caduca en {dias:.0f} días"


def _check_disco(ruta: str, minimo: float) -> tuple[str, str]:
    try:
        du = shutil.disk_usage(ruta)
    except OSError:
        return "FALLA", f"no se pudo leer el disco de {ruta}"
    libre = du.free * 100 / du.total if du.total else 0
    if libre < minimo:
        return "FALLA", f"queda {libre:.0f}% libre en {ruta} (mínimo {minimo:g}%)"
    return "OK", f"{libre:.0f}% libre en {ruta}"


def _check_copias(c: dict) -> tuple[str, str]:
    carpeta, patron = str(c.get("carpeta", "")), str(c.get("patron", "*"))
    cand = [Path(x) for x in glob.glob(str(Path(carpeta) / patron))]
    cand = [x for x in cand if x.is_file()]
    if not cand:
        return "FALLA", f"no hay copias que casen con {patron} en {carpeta}"
    ult = max(cand, key=lambda x: x.stat().st_mtime)
    edad = (_ahora().timestamp() - ult.stat().st_mtime) / 3600
    tam = ult.stat().st_size
    if edad > float(c.get("max_horas", 26)):
        return "FALLA", f"la última copia ({ult.name}) tiene {edad:.1f} h (máximo {c.get('max_horas', 26)})"
    if tam < int(c.get("min_bytes", 1)):
        return "FALLA", f"la última copia ({ult.name}) pesa {tam} bytes (mínimo {c.get('min_bytes', 1)})"
    return "OK", f"última copia {ult.name}: {edad:.1f} h, {tam} bytes"


def _check_latido(c: dict) -> tuple[str, str]:
    p = Path(str(c.get("archivo", "")))
    if not p.is_file():
        return "FALLA", f"no existe el archivo de latido {p.name}"
    edad = (_ahora().timestamp() - p.stat().st_mtime) / 3600
    mx = float(c.get("max_horas", 26))
    if edad > mx:
        return "FALLA", f"último latido hace {edad:.1f} h (máximo {mx:g})"
    return "OK", f"último latido hace {edad:.1f} h"


def ejecutar_vigilancia(cfg: dict) -> list[tuple[str, str, str]]:
    res: list[tuple[str, str, str]] = []

    def anota(check, r):
        res.append((check, r[0], r[1]))

    def mira(check, f, *args):
        """Un dato mal escrito en una línea es FALLA de esa línea: antes tumbaba toda la vigilancia y nadie avisaba (24/12)."""
        try:
            anota(check, f(*args))
        except Exception as e:
            anota(check, ("FALLA", f"no se pudo comprobar: revisa este dato en vigilancia.json ({type(e).__name__})"))

    try:
        tls_dias = float(cfg.get("tls_dias", 21))
    except (TypeError, ValueError):
        tls_dias = 21.0
        anota("tls_dias", ("FALLA", "tls_dias no es un número en vigilancia.json (se usa 21)"))
    vistos = set()
    for u in cfg.get("urls") or []:
        if not isinstance(u, dict) or not u.get("url"):
            continue
        mira(f"url:{u['url']}", _check_url, u)
        try:
            pu = urllib.parse.urlparse(str(u["url"]))
            _ = pu.port
        except ValueError:
            continue  # dirección imposible: ya ha salido como FALLA arriba
        if pu.scheme == "https" and pu.hostname and (pu.hostname, pu.port or 443) not in vistos:
            vistos.add((pu.hostname, pu.port or 443))
            anota(f"tls:{pu.hostname}", _tls(pu.hostname, pu.port or 443, tls_dias))
    for d in cfg.get("dominios") or []:
        if isinstance(d, dict) and d.get("dominio"):
            mira(f"dominio:{d['dominio']}", lambda d=d: _check_dominio(str(d["dominio"]), float(d.get("dias_aviso", 30))))
    for d in cfg.get("disco") or []:
        if isinstance(d, dict) and d.get("ruta"):
            mira(f"disco:{d['ruta']}", lambda d=d: _check_disco(str(d["ruta"]), float(d.get("min_libre_pct", 15))))
    if cfg.get("estado_url"):
        try:
            st, _, body = _peticion(str(cfg["estado_url"]), cuerpo=True)
            j = json.loads((body or b"").decode("utf-8", "replace")) if st == 200 else None
        except (urllib.error.URLError, OSError, ValueError):
            j = None
        if not isinstance(j, dict):
            anota("estado_url", ("NO PROBADO", "no se pudo leer el estado publicado por el servidor"))
        else:
            if "disco_libre_pct" in j:
                minimo = float(((cfg.get("disco") or [{}])[0] or {}).get("min_libre_pct", 15))
                v = float(j["disco_libre_pct"])
                anota("estado_url:disco", ("FALLA", f"el servidor informa {v:g}% libre (mínimo {minimo:g}%)") if v < minimo else ("OK", f"el servidor informa {v:g}% libre"))
            if "ultima_copia" in j:
                f = _dt(j["ultima_copia"])
                mx = float(((cfg.get("copias") or [{}])[0] or {}).get("max_horas", 26))
                if not f:
                    anota("estado_url:copia", ("NO PROBADO", "fecha de última copia ilegible"))
                else:
                    h = (_ahora() - f).total_seconds() / 3600
                    anota("estado_url:copia", ("FALLA", f"última copia hace {h:.1f} h (máximo {mx:g})") if h > mx else ("OK", f"última copia hace {h:.1f} h"))
    for c in cfg.get("copias") or []:
        if isinstance(c, dict) and c.get("carpeta"):
            mira(f"copias:{c['carpeta']}", _check_copias, c)
    lg = cfg.get("logs")
    if isinstance(lg, dict) and lg.get("rutas"):
        rutas = [str(r) for r in lg["rutas"]]
        faltan = [r for r in rutas if not Path(r).is_file()]
        if faltan:
            anota("logs", ("FALLA", f"no existe el log {Path(faltan[0]).name}"))
        else:
            try:
                r = np_.analizar_logs(rutas, "auto", int(lg.get("u5xx", 10)))
                anota("logs", ("FALLA", f"{len(r['alertas'])} alerta(s) en logs") if r["alertas"] else ("OK", f"{r['total']} peticiones sin alertas"))
            except (OSError, TypeError, ValueError) as e:
                anota("logs", ("FALLA", f"no se pudo leer el log ({type(e).__name__})"))
    if isinstance(cfg.get("latido"), dict) and cfg["latido"].get("archivo"):
        mira("latido", _check_latido, cfg["latido"])
    return res


def cmd_vigilar(a) -> tuple[int, list[str], dict]:
    raiz = np_.resolver_raiz(a.proyecto)
    ruta = Path(a.config) if a.config else raiz / "vigilancia.json"
    cfg = _leer_json(ruta)
    if not isinstance(cfg, dict) or not any(isinstance(u, dict) and u.get("url") for u in (cfg.get("urls") or [])):
        lineas = [f"Necesito un vigilancia.json válido con al menos una url ({ruta.name})."]
        if a.alertar:  # en una tarea programada nadie lee la pantalla: sin aviso, la web se queda sin vigilar y no se sabe
            np_._alertar(raiz, f"no se está vigilando nada: {ruta.name} no existe, está roto o no tiene ninguna url", lineas)
        return 2, lineas, {}
    try:
        res = ejecutar_vigilancia(cfg)
    except Exception as e:  # red de seguridad: la vigilancia nunca se cae callada
        res = [("vigilancia", "FALLA", f"no se pudo completar: revisa {ruta.name} ({type(e).__name__})")]
    total = np_._resumen([_estado_corto(e) for _, e, _ in res])
    lineas = [f"[{e}] {c}: {d}" for c, e, d in res] + [f"VIGILANCIA: {total}"]
    if not a.sin_historial:
        _anadir_jsonl(np_.carpeta_produccion(raiz) / "vigilancia_historial.jsonl",
                      {"ts": np_._iso(_ahora()), "resultados": {c: e for c, e, _ in res}, "detalles": {c: d for c, _, d in res}})
    if total == "FALLA" and a.alertar:
        fallos = "; ".join(f"{c}: {d}" for c, e, d in res if e == "FALLA")
        np_._alertar(raiz, f"vigilancia en FALLA. {fallos}", lineas)
    return np_._CODIGO[total], lineas, {"resultado": total, "comprobaciones": [{"check": c, "estado": e, "detalle": d} for c, e, d in res]}


# ------------------------------------------------------------------------------------------------ restaurar-prueba
class _Peligro(Exception):
    pass


class _Corte(Exception):
    pass


def _dentro(p: Path, base: Path) -> bool:
    try:
        b = os.path.normcase(str(base))
        return os.path.commonpath([os.path.normcase(str(p)), b]) == b
    except ValueError:
        return False


def _destino_seguro(nombre: str, destino: Path) -> Path:
    n = nombre.replace("\\", "/")
    if n.startswith("/") or re.match(r"^[A-Za-z]:", n):
        raise _Peligro(f"ruta absoluta en el archivo: {np_.neutralizar(nombre, 80)}")
    partes = [p for p in n.split("/") if p not in ("", ".")]
    if ".." in partes or any(":" in p for p in partes):
        raise _Peligro(f"ruta con «..» o «:» en el archivo: {np_.neutralizar(nombre, 80)}")
    dest = (destino.joinpath(*partes)).resolve() if partes else destino.resolve()
    if not _dentro(dest, destino.resolve()):
        raise _Peligro(f"ruta fuera del destino: {np_.neutralizar(nombre, 80)}")
    return dest


def _enlace_seguro(destino_enlace: Path, objetivo: str, base: Path) -> None:
    o = objetivo.replace("\\", "/")
    if o.startswith("/") or re.match(r"^[A-Za-z]:", o):
        raise _Peligro(f"enlace absoluto en el archivo: {np_.neutralizar(objetivo, 80)}")
    if not _dentro((destino_enlace.parent / o).resolve(), base.resolve()):
        raise _Peligro(f"enlace que sale del destino: {np_.neutralizar(objetivo, 80)}")


MAX_DESCOMPRIMIDO = 4 << 30


def extraer_seguro(origen: Path, destino: Path) -> tuple[int, int]:
    """Extrae zip/tar(.gz) sin salir de `destino`. Devuelve (archivos, bytes). Lanza _Peligro si algo es sospechoso.
    Los enlaces simbolicos inocuos se omiten (no se crean)."""
    destino.mkdir(parents=True, exist_ok=True)
    n = tam = 0
    if origen.name.lower().endswith(".zip"):
        with zipfile.ZipFile(origen) as z:
            for zi in z.infolist():
                dest = _destino_seguro(zi.filename, destino)
                if (zi.external_attr >> 16) & 0o170000 == 0o120000:
                    _enlace_seguro(dest, z.read(zi).decode("utf-8", "replace"), destino)
                    continue
                if zi.is_dir():
                    dest.mkdir(parents=True, exist_ok=True)
                    continue
                tam += zi.file_size
                if tam > MAX_DESCOMPRIMIDO:
                    raise _Peligro("el archivo descomprimido supera 4 GB")
                dest.parent.mkdir(parents=True, exist_ok=True)
                with z.open(zi) as src, open(dest, "wb") as out:
                    shutil.copyfileobj(src, out)
                n += 1
        return n, tam
    with tarfile.open(origen) as tf:
        for m in tf:
            dest = _destino_seguro(m.name, destino)
            if m.issym() or m.islnk():
                _enlace_seguro(dest, m.linkname, destino)
                continue
            if m.isdir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            if not m.isreg():
                raise _Peligro(f"entrada especial en el archivo: {np_.neutralizar(m.name, 80)}")
            tam += m.size
            if tam > MAX_DESCOMPRIMIDO:
                raise _Peligro("el archivo descomprimido supera 4 GB")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with open(dest, "wb") as out:
                shutil.copyfileobj(tf.extractfile(m), out)
            n += 1
    return n, tam


def verificar_manifiesto(carpeta: Path) -> tuple[bool, str] | None:
    """Si hay MANIFIESTO.sha256 en el arbol extraido, verifica cada archivo (formato sha256sum)."""
    mans = sorted(carpeta.rglob("MANIFIESTO.sha256"), key=lambda p: len(p.parts))
    if not mans:
        return None
    man = mans[0]
    base = man.parent
    n = 0
    for ln in _leer_texto(man).splitlines():
        if not ln.strip():
            continue
        m = re.match(r"^([0-9a-fA-F]{64})[ \t]+\*?(.+)$", ln.rstrip("\r\n"))
        if not m:
            return False, f"línea ilegible en MANIFIESTO.sha256: {np_.neutralizar(ln, 60)}"
        rel = m.group(2).strip()
        try:
            p = _destino_seguro(rel, base)
        except _Peligro:
            return False, f"ruta peligrosa en el manifiesto: {np_.neutralizar(rel, 60)}"
        if not p.is_file():
            return False, f"falta {np_.neutralizar(rel, 80)} (está en el manifiesto)"
        if _sha256(p) != m.group(1).lower():
            return False, f"SHA256 distinto en {np_.neutralizar(rel, 80)}"
        n += 1
    return True, f"MANIFIESTO.sha256 correcto ({n} archivos)"


def _puerto_libre() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@contextlib.contextmanager
def _servidor_estatico(docroot: Path):
    class H(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(docroot), **k)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()
        t.join(5)


@contextlib.contextmanager
def _servidor_php(php: str, docroot: Path):
    puerto = _puerto_libre()
    p = subprocess.Popen([php, "-S", f"127.0.0.1:{puerto}", "-t", str(docroot)], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        fin = time.monotonic() + 15
        listo = False
        while time.monotonic() < fin and p.poll() is None:
            try:
                socket.create_connection(("127.0.0.1", puerto), timeout=0.5).close()
                listo = True
                break
            except OSError:
                time.sleep(0.1)
        if not listo:
            raise OSError("el servidor php no arrancó")
        yield puerto
    finally:
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def _get_local(puerto: int, ruta: str) -> tuple[int, str]:
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with op.open(f"http://127.0.0.1:{puerto}{ruta}", timeout=10) as r:
            return r.status, r.read(2 << 20).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


def _humo(servidor, rutas: list[str], debe: str | None) -> tuple[str, str]:
    fallos, ok = [], []
    with servidor as puerto:
        for r in rutas:
            try:
                st, body = _get_local(puerto, r)
            except (urllib.error.URLError, OSError) as e:
                fallos.append(f"{r}: sin respuesta ({type(e).__name__})")
                continue
            if st != 200:
                fallos.append(f"{r}: HTTP {st}")
            elif debe and debe not in body:
                fallos.append(f"{r}: falta el texto «{np_.neutralizar(debe, 40)}»")
            else:
                ok.append(r)
    if fallos:
        return "FALLA", "humo: " + "; ".join(fallos)
    return "OK", "humo: 200 en " + ", ".join(ok) + (f" con «{np_.neutralizar(debe, 40)}»" if debe else "")


def comprobar_sqlite(ruta: Path, control: str | None) -> tuple[str, str, dict]:
    try:
        con = sqlite3.connect(f"{ruta.resolve().as_uri()}?mode=ro", uri=True)
    except sqlite3.Error as e:
        return "FALLA", f"no se pudo abrir la base SQLite ({type(e).__name__})", {}
    try:
        cur = con.cursor()
        ic = cur.execute("PRAGMA integrity_check").fetchall()
        if [r[0] for r in ic] != ["ok"]:
            return "FALLA", "integrity_check: " + "; ".join(str(r[0]) for r in ic[:3]), {}
        tablas = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
        filas = {t: cur.execute('SELECT COUNT(*) FROM "' + t.replace('"', '""') + '"').fetchone()[0] for t in tablas}
        info = {"tablas": filas}
        if not tablas:
            return "FALLA", "la base no tiene tablas", info
        txt = f"integrity_check ok; {len(tablas)} tabla(s): " + ", ".join(f"{t}={n}" for t, n in filas.items())
        if control:
            rows = cur.execute(control).fetchall()
            if len(rows) < 1:
                return "FALLA", txt + "; el control no devolvió filas", info
            txt += f"; control: {len(rows)} fila(s)"
        return "OK", txt, info
    except sqlite3.Error as e:
        return "FALLA", f"error SQLite: {type(e).__name__}: {np_.neutralizar(str(e), 100)}", {}
    finally:
        con.close()


def parcial_volcado(p: Path) -> dict | None:
    info = np_._info_volcado(p.name)
    if info["cifrado"] or info["kind"] != "sql":
        return None
    tablas = inserts = 0
    cola: list[str] = []
    try:
        with (gzip.open(p, "rb") if info["gz"] else open(p, "rb")) as f:
            for ln in f:
                s = ln.lstrip()[:20].upper()
                if s.startswith(b"CREATE TABLE"):
                    tablas += 1
                elif s.startswith(b"INSERT INTO"):
                    inserts += 1
                if ln.strip():
                    cola = (cola + [ln.decode("utf-8", "replace").strip()])[-5:]
    except (OSError, EOFError):
        return {"legible": False}
    return {"legible": True, "cierre": any("Dump completed" in c for c in cola), "create_table": tablas, "insert": inserts}


def _previa(raiz: Path, perfil: str) -> dict | None:
    prev = [r for r in _leer_jsonl(np_.carpeta_produccion(raiz) / "restauraciones.jsonl")
            if r.get("perfil") == perfil and r.get("resultado") == "OK" and r.get("archivos") is not None]
    return prev[-1] if prev else None


def restaurar(raiz: Path, copia: Path, perfil: str | None = None, docroot: str | None = None, humo: list[str] | None = None,
              debe: str | None = None, sqlite_rel: str | None = None, control: str | None = None, php: str | None = None,
              docker=None, version: str | None = None) -> tuple[str, list[str], dict]:
    t0 = time.perf_counter()
    nombre = copia.name.lower()
    es_arch = nombre.endswith((".zip", ".tar.gz", ".tgz", ".tar"))
    es_sqlite = nombre.endswith((".sqlite", ".sqlite3", ".db"))
    info_sql = np_._info_volcado(copia.name)
    if perfil is None:
        perfil = "sqlite" if es_sqlite or (es_arch and sqlite_rel) else ("sql" if info_sql["kind"] else "estatica")
    L: list[str] = [f"Copia: {copia.name} ({copia.stat().st_size} bytes), perfil {perfil}"]
    res: list[tuple[str, str]] = []
    datos: dict = {"copia": copia.name, "perfil": perfil}
    archivos, tam = 1, copia.stat().st_size
    tmp = Path(tempfile.mkdtemp(prefix="nova_restauracion_"))
    try:
        sha = Path(str(copia) + ".sha256")
        if sha.is_file():
            esperado = (_leer_texto(sha).split() or [""])[0].lower()
            if _sha256(copia) != esperado:
                res.append(("FALLA", "SHA256 NO coincide: copia corrupta"))
                raise _Corte()
            res.append(("OK", "SHA256 coincide"))
        else:
            L.append("SHA256: sin archivo .sha256 (no se comprueba)")
        raiz_ext = tmp / "x"
        if es_arch:
            try:
                archivos, tam = extraer_seguro(copia, raiz_ext)
            except _Peligro as e:
                res.append(("FALLA", f"extracción rechazada: {e}"))
                raise _Corte()
            except (OSError, zipfile.BadZipFile, tarfile.TarError, EOFError) as e:
                res.append(("FALLA", f"no se pudo abrir el archivo ({type(e).__name__})"))
                raise _Corte()
            res.append(("OK", f"extraído en seguro: {archivos} archivos, {tam} bytes"))
            man = verificar_manifiesto(raiz_ext)
            if man is not None:
                res.append(("OK" if man[0] else "FALLA", man[1]))
                if not man[0]:
                    raise _Corte()
            prev = _previa(raiz, perfil)
            if prev:
                for etiqueta, a1, a0 in (("archivos", archivos, prev.get("archivos")), ("bytes", tam, prev.get("bytes"))):
                    if a0 and a1 < a0 * 0.8:
                        res.append(("FALLA", f"la copia encoge: {etiqueta} {a0} -> {a1} ({100 - a1 * 100 / a0:.0f}% menos que la restauración anterior)"))
            if perfil in ("estatica", "php"):
                raiz_doc = raiz_ext
                if docroot:
                    try:
                        raiz_doc = _destino_seguro(docroot, raiz_ext)
                    except _Peligro as e:
                        res.append(("FALLA", f"--docroot no válido: {e}"))
                        raise _Corte()
                if not raiz_doc.is_dir():
                    res.append(("FALLA", f"no existe el docroot {docroot or '(raíz)'} dentro de la copia"))
                    raise _Corte()
                rutas = [("/" + r.strip().lstrip("/")) for r in (humo or ["/"]) if r.strip()] or ["/"]
                if perfil == "estatica":
                    res.append(_humo(_servidor_estatico(raiz_doc), rutas, debe))
                else:
                    binario = php or shutil.which("php")
                    if not binario:
                        res.append(("NO PROBADO", "NO PROBADO: php no está en el PATH (usa --php RUTA)"))
                    else:
                        try:
                            res.append(_humo(_servidor_php(binario, raiz_doc), rutas, debe))
                        except OSError as e:
                            res.append(("FALLA", f"no se pudo arrancar php -S ({e})"))
        if perfil == "sqlite":
            if es_sqlite:
                ruta_db = copia
            elif es_arch and sqlite_rel:
                try:
                    ruta_db = _destino_seguro(sqlite_rel, raiz_ext)
                except _Peligro as e:
                    res.append(("FALLA", f"--sqlite no válido: {e}"))
                    raise _Corte()
            else:
                res.append(("FALLA", "perfil sqlite: pasa un .sqlite/.db o un archivo con --sqlite RUTA"))
                raise _Corte()
            if not ruta_db.is_file():
                res.append(("FALLA", f"no existe {sqlite_rel} dentro de la copia"))
            else:
                e, d, inf = comprobar_sqlite(ruta_db, control)
                res.append((e, "SQLite: " + d))
                datos.update(inf)
        elif perfil == "sql":
            if not info_sql["kind"]:
                res.append(("FALLA", "perfil sql: la copia debe ser .sql, .sql.gz, .dump (o .enc)"))
                raise _Corte()
            motor = "postgres" if info_sql["kind"] == "dump" else "mariadb"
            cfg = np_.leer_config(raiz).get("backup") or {}
            if version is None and str(cfg.get("motor") or "mariadb").lower() == motor:
                version = cfg.get("version")  # la misma versión que producción
            e, inf, d = np_.verificar_backup(copia, motor, version=version, descargar=False, control=control, historial=np_.carpeta_produccion(raiz) / "backup_historial.json",
                                             docker=docker or np_._docker)
            if e == "USO":
                res.append(("FALLA", "volcado no soportado: " + (inf[-1] if inf else "")))
            else:
                res.append((e, "Docker: " + "; ".join(x for x in inf[-3:] if not x.startswith("BACKUP:"))))
                datos["volcado"] = d
                if e == "NO PROBADO":
                    par = parcial_volcado(copia)
                    if par is None:
                        L.append("Comprobación parcial: no disponible (volcado cifrado o binario).")
                    elif not par["legible"]:
                        L.append("Comprobación parcial: el volcado no se pudo leer (¿corrupto?).")
                    else:
                        L.append("Comprobación parcial (solo informativa, NO sustituye a restaurar): "
                                 + ("termina en «-- Dump completed»" if par["cierre"] else "SIN «-- Dump completed» al final (¿truncado?)")
                                 + f"; {par['create_table']} CREATE TABLE, {par['insert']} INSERT")
                    datos["parcial"] = par
        elif perfil not in ("estatica", "php"):
            res.append(("FALLA", f"perfil desconocido: {perfil}"))
    except _Corte:
        pass
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    total = np_._resumen([_estado_corto(e) for e, _ in res]) if res else "NO PROBADO"
    seg = time.perf_counter() - t0
    L += [f"[{_estado_corto(e)}] {t}" for e, t in res]
    L.append(f"RESTAURACION: {total} ({seg:.1f} s)")
    datos.update({"resultado": total, "segundos": round(seg, 2), "archivos": archivos, "bytes": tam,
                  "comprobaciones": [{"estado": e, "detalle": t} for e, t in res]})
    return total, L, datos


def cmd_restaurar(a) -> tuple[int, list[str], dict]:
    raiz = np_.resolver_raiz(a.proyecto)
    copia = Path(a.copia)
    if not copia.is_file():
        return 2, [f"No existe la copia: {np_.neutralizar(str(copia), 200)}"], {}
    n = copia.name.lower()
    if not (n.endswith((".zip", ".tar.gz", ".tgz", ".tar", ".sqlite", ".sqlite3", ".db")) or np_._info_volcado(copia.name)["kind"]):
        return 2, ["Formato de copia no soportado (.zip, .tar.gz, .tgz, .sqlite, .db, .sql, .sql.gz, .dump y .enc)."], {}
    humo = (a.humo or "/").split(",")
    res, L, datos = restaurar(raiz, copia, a.perfil, a.docroot, humo, a.debe_contener, a.sqlite, a.control, a.php,
                              docker=INY.get("docker"), version=a.version)
    _anadir_jsonl(np_.carpeta_produccion(raiz) / "restauraciones.jsonl",
                  {"ts": np_._iso(_ahora()), "copia": copia.name, "perfil": datos["perfil"], "resultado": res,
                   "segundos": datos["segundos"], "archivos": datos["archivos"], "bytes": datos["bytes"]})
    return np_._CODIGO[res], L, datos


# ------------------------------------------------------------------------------------------------ dependencias
def _clave_eol(prod: str, ver: str) -> str | None:
    m = re.search(r"(\d+)(?:\.(\d+))?", str(ver))
    if not m:
        return None
    return m.group(1) if prod in ("node", "laravel") else (f"{m.group(1)}.{m.group(2)}" if m.group(2) else m.group(1))


def detectar_stack(raiz: Path, mant: dict) -> dict[str, tuple[str, str]]:
    st: dict[str, tuple[str, str]] = {}
    cj = _leer_json(raiz / "composer.json")
    if isinstance(cj, dict):
        req = cj.get("require") or {}
        if req.get("php"):
            st["php"] = (str(req["php"]), "composer.json")
        if req.get("laravel/framework"):
            st["laravel"] = (str(req["laravel/framework"]), "composer.json")
    if (raiz / "pyproject.toml").is_file():
        with contextlib.suppress(OSError, tomllib.TOMLDecodeError):
            rp = (tomllib.loads(_leer_texto(raiz / "pyproject.toml")).get("project") or {}).get("requires-python")
            if rp:
                st["python"] = (str(rp), "pyproject.toml")
    pj = _leer_json(raiz / "package.json")
    if isinstance(pj, dict) and (pj.get("engines") or {}).get("node"):
        st["node"] = (str(pj["engines"]["node"]), "package.json")
    for k, v in (mant.get("stack") or {}).items():
        st[str(k).lower()] = (str(v), "mantenimiento.json")
    return st


def _auditor(raiz: Path, mant: dict) -> tuple[str, str]:
    cmd = None
    if mant.get("auditor"):
        try:
            # Seguridad (revision Claude 19/12): mantenimiento.json es un archivo del proyecto; no se ejecuta un comando
            # cualquiera sacado de ahi, solo un script .py que viva dentro de nova_core, con el python de Nova.
            ruta = (AQUI / str(mant["auditor"]).strip().strip("\"")).resolve()
            if ruta.suffix != ".py" or not ruta.is_file() or AQUI.resolve() not in ruta.parents:
                return "NO PROBADO", "C9 auditoría: NO PROBADO: el «auditor» de mantenimiento.json debe ser un .py dentro de nova_core"
            cmd = [sys.executable, str(ruta)]
        except (ValueError, OSError):
            return "NO PROBADO", "C9 auditoría: NO PROBADO: el «auditor» de mantenimiento.json no se puede interpretar"
    else:
        for c in AUDITOR_DEPENDENCIAS:
            p = AQUI / c
            if p.is_file():
                cmd = [sys.executable, str(p)]
                break
    if not cmd:
        return "NO PROBADO", "C9 auditoría: NO PROBADO: enganche T-98 sin instalar"
    try:
        r = subprocess.run([*cmd, "--proyecto", str(raiz), "--json"], capture_output=True, timeout=600, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        return "NO PROBADO", f"C9 auditoría: NO PROBADO: no se pudo ejecutar ({type(e).__name__})"
    resumen = ""
    with contextlib.suppress(ValueError, AttributeError):
        msgs = json.loads(r.stdout.decode("utf-8", "replace")).get("mensajes") or []
        resumen = (" · " + np_.neutralizar(str(msgs[-1]), 120)) if msgs else ""
    if r.returncode == 0:
        return "OK", f"C9 auditoría: OK (código 0){resumen}"
    if r.returncode == 1:
        return "FALLA", f"C9 auditoría: FALLA (código 1){resumen}"
    return "NO PROBADO", f"C9 auditoría: NO PROBADO: el auditor devolvió código {r.returncode}{resumen}"


def dependencias(raiz: Path, hoy: date) -> tuple[str, list[str], dict]:
    mant = _mant(raiz)
    rev = mant.get("revisiones") or {}
    items: list[dict] = []
    for k, dias in INTERVALOS.items():
        f = _fecha(rev.get(k))
        if not f:
            items.append({"clave": f"revision:{k}", "estado": "NO PROBADO", "texto": f"revisión de {k}: sin fecha registrada (usa --registrar {k})"})
            continue
        toca = f + timedelta(days=dias)
        falta = (toca - hoy).days
        if falta < 0:
            items.append({"clave": f"revision:{k}", "estado": "FALLA", "texto": f"revisión de {k}: VENCIDA hace {-falta} días (cada {dias}; última {f})"})
        elif falta <= (2 if k == "seguridad" else 7):
            items.append({"clave": f"revision:{k}", "estado": "AVISO", "texto": f"revisión de {k}: próxima, toca el {toca} (en {falta} días)"})
        else:
            items.append({"clave": f"revision:{k}", "estado": "OK", "texto": f"revisión de {k}: al día, toca el {toca} (en {falta} días)"})
    for prod, (ver, origen) in sorted(detectar_stack(raiz, mant).items()):
        clave = _clave_eol(prod, ver)
        eol = _fecha(EOL.get(prod, {}).get(clave or ""))
        if not eol:
            items.append({"clave": f"stack:{prod}", "estado": "NO PROBADO", "texto": f"{prod} {ver} ({origen}): sin dato de fin de soporte en la tabla (comprobar en endoflife.date)"})
            continue
        falta = (eol - hoy).days
        if falta < 0:
            items.append({"clave": f"stack:{prod}", "estado": "FALLA", "texto": f"{prod} {clave} ({origen}): SIN SOPORTE desde {eol} (hace {-falta} días)"})
        elif falta < AVISO_EOL_DIAS:
            items.append({"clave": f"stack:{prod}", "estado": "AVISO", "texto": f"{prod} {clave} ({origen}): fin de soporte el {eol} (en {falta} días)"})
        else:
            items.append({"clave": f"stack:{prod}", "estado": "OK", "texto": f"{prod} {clave} ({origen}): soportado hasta {eol} (en {falta} días)"})
    e, t = _auditor(raiz, mant)
    items.append({"clave": "auditoria", "estado": e, "texto": t})
    total = np_._resumen(["OK" if i["estado"] == "AVISO" else i["estado"] for i in items])
    lineas = [f"[{i['estado']}] {i['texto']}" for i in items] + [f"DEPENDENCIAS: {total}"]
    return total, lineas, {"resultado": total, "hoy": str(hoy), "items": items}


def cmd_dependencias(a) -> tuple[int, list[str], dict]:
    raiz = np_.resolver_raiz(a.proyecto)
    hoy = _fecha(a.hoy) if a.hoy else _hoy()
    if hoy is None:
        return 2, ["--hoy debe ser AAAA-MM-DD."], {}
    previas = []
    if a.registrar:
        ruta = raiz / "mantenimiento.json"
        d = _leer_json(ruta) if ruta.is_file() else {}
        if not isinstance(d, dict):
            return 2, ["mantenimiento.json no es un JSON válido: no lo toco."], {}
        d.setdefault("revisiones", {})[a.registrar] = str(hoy)
        np_._escribir_json(ruta, d)
        previas.append(f"Registrada la revisión de {a.registrar}: {hoy}")
    total, lineas, datos = dependencias(raiz, hoy)
    return np_._CODIGO[total], previas + lineas, datos


# ------------------------------------------------------------------------------------------------ postmortem-guion
def _primera_respuesta(j: dict) -> float | None:
    ap = _dt(j.get("apertura"))
    for e in j.get("cronologia") or []:
        h = _dt(e.get("hora"))
        if e.get("evento") == "nota" and h and ap and h >= ap:
            return (h - ap).total_seconds() / 3600
    return None


def cmd_postmortem_guion(a) -> tuple[int, list[str], dict]:
    raiz = np_.resolver_raiz(a.proyecto)
    p, j, err = np_._elegir(raiz, a.id, o_ultimo=True)
    if not p:
        return 2, [err], {}
    ap, ci = _dt(j.get("apertura")), _dt(j.get("cierre"))
    fuente = str(p)
    pr = _primera_respuesta(j)
    datos = [
        {"dato": f"Gravedad: SEV{j.get('sev')}", "fuente": fuente},
        {"dato": f"Apertura: {j.get('apertura')}", "fuente": fuente},
        {"dato": f"Cierre: {j.get('cierre') or 'sin cerrar'}", "fuente": fuente},
        {"dato": "Duración: " + (_dur((ci - ap).total_seconds() / 3600) if ap and ci else "sin dato (incidente sin cerrar)"), "fuente": fuente},
        {"dato": "Tiempo hasta la primera respuesta: " + (_dur(pr) if pr is not None else "sin dato (no hay ninguna nota tras la apertura)"), "fuente": fuente},
    ]
    for e in j.get("cronologia") or []:
        datos.append({"dato": f"Cronología {str(e.get('hora', '')).replace('T', ' ')} [{e.get('evento')}]: {e.get('texto')}", "fuente": fuente})
    if j.get("datos_personales"):
        datos.append({"dato": f"Datos personales afectados: sí; plazo de notificación a la AEPD: {j.get('rgpd_limite')}", "fuente": fuente})
    contexto = (f"Incidente {j.get('id')}: {j.get('titulo')}. Resumen de cierre: {j.get('resumen') or 'sin cerrar'}. "
                "Postmortem sin culpas: describe sistemas y procesos, no personas. Usa solo los datos con fuente.")
    guion = {"tipo": "postmortem", "titulo": f"Postmortem {j.get('id')}: {j.get('titulo')}", "fecha": str(_hoy()),
             "contexto": contexto, "datos": datos}
    dest = p.with_name(f"guion_postmortem_{j['id']}.json")
    np_._escribir_json(dest, guion)
    cmd = f'python redactar.py nuevo --tipo postmortem --guion "{dest}" --carpeta postmortem_{str(j["id"]).lower()}'
    return 0, [f"Guion creado: {dest}", "Siguiente paso (genera el borrador con IA, lo revisas tú):", cmd], {"ruta": str(dest), "comando": cmd, "guion": guion}


# ------------------------------------------------------------------------------------------------ informe-mensual
SIN = "Sin datos este mes"


def _en_mes(ts, mes: str) -> bool:
    return str(ts or "").startswith(mes)


def _disponibilidad(raiz: Path, mes: str) -> tuple[float | None, int, str]:
    ruta = np_.carpeta_produccion(raiz) / "vigilancia_historial.jsonl"
    n = ok = 0
    for r in _leer_jsonl(ruta):
        if not _en_mes(r.get("ts"), mes):
            continue
        est = [_estado_corto(v) for k, v in (r.get("resultados") or {}).items() if k.startswith("url:") and _estado_corto(v) in ("OK", "FALLA")]
        if not est:
            continue
        n += 1
        ok += all(e == "OK" for e in est)
    return (ok * 100 / n if n else None), n, str(ruta)


_RE_ARCH_INTERNO = r"(?:mantenimiento|vigilancia|produccion)\.json|composer\.json|package\.json|pyproject\.toml"


def _para_cliente(t: str) -> str:
    """El informe es para el cliente: sin nombres de archivos internos del proyecto."""
    t = re.sub(r" \((?:" + _RE_ARCH_INTERNO + r")\)", "", t)
    return re.sub(_RE_ARCH_INTERNO, "la configuración del proyecto", t)


def construir_informe(raiz: Path, mes: str) -> tuple[str, dict, list[dict]]:
    mant = _mant(raiz)
    sla = mant.get("sla") if isinstance(mant.get("sla"), dict) else {}
    prod = np_.carpeta_produccion(raiz)
    datos: list[dict] = []
    resumen: dict = {"mes": mes}
    sla_ev: list[tuple[str, bool]] = []
    y, m = int(mes[:4]), int(mes[5:7])
    fin_mes = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
    L = [f"# Informe mensual de mantenimiento · {mes}", "",
         f"Cliente: {mant.get('cliente') or 'sin dato'} · Nivel: {_sin_acentos(mant.get('nivel')) or 'sin dato'}", ""]
    f_hist = str(prod / "vigilancia_historial.jsonl")

    pct, n, _ = _disponibilidad(raiz, mes)
    L += ["## Disponibilidad"]
    if pct is None:
        L.append(f"{SIN} (no hay ejecuciones de `vigilar` con comprobaciones de URL en {mes}).")
    else:
        L.append(f"Disponibilidad medida: **{pct:.2f} %** sobre {n} comprobaciones.")
        datos.append({"dato": f"Disponibilidad {mes}: {pct:.2f} % sobre {n} comprobaciones", "fuente": f_hist})
        obj = sla.get("disponibilidad_pct")
        if obj is not None:
            cumple = pct >= float(obj)
            sla_ev.append(("disponibilidad", cumple))
            L.append(f"Objetivo del contrato: {obj} % → {'CUMPLIDO' if cumple else 'INCUMPLIDO'}.")
    resumen["disponibilidad_pct"] = None if pct is None else round(pct, 2)
    resumen["comprobaciones"] = n
    L.append("")

    L += ["## Seguridad y certificados"]
    ult: dict[str, tuple[str, str]] = {}
    for r in _leer_jsonl(f_hist):
        if _en_mes(r.get("ts"), mes):
            for k, v in (r.get("resultados") or {}).items():
                if k.startswith(("tls:", "dominio:")):
                    ult[k] = (str(r.get("ts"))[:10], (r.get("detalles") or {}).get(k, v))
    if not ult:
        L.append(f"{SIN} (sin medidas de certificado ni dominio en el historial de vigilancia).")
    for k, (f, d) in sorted(ult.items()):
        L.append(f"- {'Certificado' if k.startswith('tls:') else 'Dominio'} {k.split(':', 1)[1]}: {d} (medido el {f})")
        datos.append({"dato": f"{k} el {f}: {d}", "fuente": f_hist})
    L.append("")

    L += ["## Copias de seguridad"]
    rest = [r for r in _leer_jsonl(prod / "restauraciones.jsonl") if _en_mes(r.get("ts"), mes)]
    if not rest:
        L.append(f"{SIN} (no se registró ninguna restauración de prueba en {mes}).")
    else:
        u = rest[-1]
        L.append(f"Restauraciones de prueba este mes: {len(rest)}. La última ({str(u.get('ts'))[:10]}): {u.get('resultado')} en {u.get('segundos')} s (copia {u.get('copia')}).")
        datos.append({"dato": f"{len(rest)} restauraciones de prueba en {mes}; última {u.get('resultado')} en {u.get('segundos')} s", "fuente": str(prod / "restauraciones.jsonl")})
    resumen["restauraciones"] = len(rest)
    L.append("")

    L += ["## Incidencias"]
    incs = [(p, j) for p, j in np_._incidentes(raiz) if _en_mes(j.get("apertura"), mes)]
    if not incs:
        L.append(f"Sin incidencias registradas en {mes}.")
    for p, j in incs:
        ap, ci = _dt(j.get("apertura")), _dt(j.get("cierre"))
        dur = (ci - ap).total_seconds() / 3600 if ap and ci else None
        pr = _primera_respuesta(j)
        txt = f"duración {_dur(dur) if dur is not None else 'sin cerrar'}, primera respuesta {_dur(pr) if pr is not None else 'sin dato'}"
        L.append(f"- {j['id']} · SEV{j.get('sev')} · {j.get('titulo')} · {txt}")
        datos.append({"dato": f"{j['id']} SEV{j.get('sev')} {j.get('titulo')}: {txt}", "fuente": str(p)})
        sev = str(j.get("sev"))
        lim = (sla.get("respuesta_horas") or {}).get(sev)
        if lim is not None and pr is not None:
            sla_ev.append((f"{j['id']} respuesta", pr <= float(lim)))
        lim = (sla.get("resolucion_horas") or {}).get(sev)
        if lim is not None and dur is not None:
            sla_ev.append((f"{j['id']} resolución", dur <= float(lim)))
    resumen["incidencias"] = len(incs)
    L.append("")

    L += ["## Cumplimiento del SLA"]
    if not sla:
        L.append(f"{SIN} (el contrato no tiene definido el SLA).")
        veredicto = "SIN DATOS"
    elif not sla_ev:
        L.append(f"{SIN} (nada que evaluar contra el SLA: sin disponibilidad medida ni incidencias con tiempos).")
        veredicto = "SIN DATOS"
    else:
        malos = [k for k, ok_ in sla_ev if not ok_]
        veredicto = "INCUMPLIDO" if malos else "CUMPLIDO"
        L.append(f"SLA {veredicto} ({len(sla_ev) - len(malos)}/{len(sla_ev)} compromisos)" + (": " + ", ".join(malos) if malos else "."))
    resumen["sla"] = veredicto
    L.append("")

    ref = min(fin_mes, _hoy())
    tot, lin_dep, dd = dependencias(raiz, ref)
    L += ["## Actualizaciones", f"Estado a {ref}:"] + [f"- {_para_cliente(x)}" for x in lin_dep if not x.startswith("DEPENDENCIAS:")] + [""]
    datos.append({"dato": "Estado de dependencias: " + "; ".join(_para_cliente(i["texto"]) for i in dd["items"]), "fuente": str(raiz / "mantenimiento.json")})
    resumen["dependencias"] = tot

    L += ["## Horas de soporte"]
    if not isinstance(mant.get("horas"), list):
        L.append(f"{SIN} (no hay registro de horas de soporte).")
    else:
        es = [h for h in mant["horas"] if isinstance(h, dict) and _en_mes(h.get("fecha"), mes)]
        usadas = sum(float(h.get("horas", 0) or 0) for h in es)
        inc = sla.get("horas_incluidas")
        if inc is not None:
            L.append(f"Horas consumidas: {usadas:g} de {inc} incluidas" + (f" (extra: {usadas - float(inc):g} h)" if usadas > float(inc) else "") + ".")
        else:
            L.append(f"Horas consumidas: {usadas:g} (horas incluidas sin definir).")
        for h in es:
            L.append(f"- {h.get('fecha')}: {h.get('horas')} h · {h.get('concepto', '')}")
        datos.append({"dato": f"Horas de soporte {mes}: {usadas:g}" + (f" de {inc} incluidas" if inc is not None else ""), "fuente": str(raiz / "mantenimiento.json")})
        resumen["horas"] = usadas
    L.append("")

    L += ["## Próximos pasos"]
    pasos = [_para_cliente(i["texto"]) for i in dd["items"] if i["estado"] in ("FALLA", "AVISO") and i["clave"] != "auditoria"]
    if veredicto == "INCUMPLIDO":
        pasos.append("Revisar con el cliente por qué no se cumplió el SLA y qué se cambia.")
    if not rest:
        pasos.append("Hacer y registrar una restauración de prueba de las copias.")
    if not ult:
        pasos.append("Activar la vigilancia de certificado y dominio.")
    L += [f"- {p}" for p in pasos] if pasos else ["- Sin acciones pendientes detectadas."]
    L += ["", "_Informe generado a partir de los registros de vigilancia, copias e incidencias; lo que no tiene registro aparece como «Sin datos»._"]
    return "\n".join(L) + "\n", resumen, datos


def cmd_informe_mensual(a) -> tuple[int, list[str], dict]:
    raiz = np_.resolver_raiz(a.proyecto)
    mes = a.mes or _hoy().strftime("%Y-%m")
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", mes):
        return 2, ["--mes debe ser AAAA-MM."], {}
    md, resumen, datos = construir_informe(raiz, mes)
    d = np_.carpeta_produccion(raiz) / "informes"
    d.mkdir(parents=True, exist_ok=True)
    ruta_md, ruta_g = d / f"informe_{mes}.md", d / f"guion_informe_{mes}.json"
    ruta_md.write_text(md, encoding="utf-8")
    mant = _mant(raiz)
    guion = {"tipo": "informe_mensual", "titulo": f"Informe mensual de mantenimiento {mes}" + (f" · {mant['cliente']}" if mant.get("cliente") else ""),
             "fecha": str(_hoy()),
             "contexto": f"Informe de mantenimiento del mes {mes} para un cliente no técnico. Usa solo los datos con fuente; "
                         "lo que figure como «Sin datos» se dice tal cual, sin inventar.",
             "datos": datos or [{"dato": SIN, "fuente": str(ruta_md)}]}
    np_._escribir_json(ruta_g, guion)
    resumen.update({"informe": str(ruta_md), "guion": str(ruta_g)})
    disp = resumen["disponibilidad_pct"] if resumen["disponibilidad_pct"] is not None else "sin datos"
    return 0, [f"Informe: {ruta_md}", f"Guion para el redactor: {ruta_g}",
               f'Siguiente paso: python redactar.py nuevo --tipo informe_mensual --guion "{ruta_g}" --carpeta informe_{mes}',
               f"INFORME {mes}: disponibilidad {disp} · SLA {resumen['sla']} · incidencias {resumen['incidencias']}"], resumen


# ------------------------------------------------------------------------------------------------ paquete-plesk
VACIAS = ["storage/logs", "storage/framework/cache", "storage/framework/sessions", "storage/framework/views"]


def _excluido(rel: str) -> bool:
    p = rel.split("/")
    n = p[-1]
    if _es_sensible(rel):
        return True
    if n.lower() in ("desktop.ini", "thumbs.db", ".ds_store") or p[0] in (".idea", ".vscode"):  # Drive, Windows, Mac y editores
        return True
    if len(p) == 1 and n.startswith(".env"):
        return True
    if p[0] in ("node_modules", "tests"):
        return True
    if p[:2] == ["storage", "logs"] and n != ".gitkeep":
        return True
    if p[:2] == ["storage", "framework"] and len(p) > 3 and p[2] in ("cache", "sessions", "views") and n != ".gitkeep":
        return True
    return n.lower().endswith((".sqlite", ".sqlite3", ".map"))  # .map = source maps (exponen el código fuente)


RECETA = [
    "Receta Plesk sin SSH (detalle: skill mantenimiento-clientes/RECETA_PLESK_SIN_SSH.md):",
    "  1. Prueba local del paquete: nova_ciclo_prod.py restaurar-prueba --copia <zip> --perfil php --docroot releases/{v}/public",
    "  2. Antes de tocar nada: copia de la BD (Plesk > Bases de datos > Exportar volcado) y de los archivos.",
    "  3. Subir el zip al Administrador de archivos de Plesk (httpdocs/) y extraer: queda httpdocs/releases/{v}/.",
    "  4. Poner el .env de producción en releases/{v}/ (no viaja en el zip) y enlazar el storage compartido.",
    "  5. Migrar: Laravel Toolkit, o tarea programada «ejecutar ahora» con `php artisan migrate --force`.",
    "  6. Modo mantenimiento, cambiar la raíz de documentos a releases/{v}/public, humo y checklist C8.",
    "  7. Vuelta atrás: raíz de documentos a la release anterior (+ migrate:rollback --step o restaurar el volcado).",
]


def paquete_plesk(raiz: Path, version: str, php: str, salida: Path) -> tuple[str, list[str], dict]:
    ch = checks_laravel(raiz, php)
    if (raiz / "vendor" / "autoload.php").is_file():
        ch.append(_chk("G-VENDOR", "OK", "vendor/autoload.php presente", []))
    else:
        ch.append(_chk("G-VENDOR", "FALLA", "falta vendor/autoload.php: ejecuta antes `composer install --no-dev --optimize-autoloader` (este script no ejecuta composer)", []))
    L = [f"[{_estado_corto(c['estado'])}] {c['id']}: {c['detalle']}" for c in ch]
    if any(_estado_corto(c["estado"]) == "FALLA" for c in ch):
        return "FALLA", L + ["PAQUETE: FALLA (no se crea el zip)"], {"comprobaciones": ch}
    try:
        exige = bool(np_.exige_golive(raiz))
    except Exception as e:
        exige = False
        L.append(f"AVISO: no se pudo comprobar si este paquete exige go-live ({type(e).__name__}).")
    salida.mkdir(parents=True, exist_ok=True)
    zip_ruta = salida / f"release_{version}.zip"
    base = f"releases/{version}"
    entradas: list[tuple[str, Path | None]] = []
    apartados: list[str] = []
    locales: list[str] = []
    en_git = set(_ficheros_git(raiz) or [])
    sal_res = salida.resolve()
    for b, dirs, files in os.walk(raiz):
        dr = Path(b).relative_to(raiz).as_posix()
        dirs[:] = [d for d in dirs if not (dr == "." and d in (".git", "node_modules", "tests")) and not _dentro(Path(b, d).resolve(), sal_res)]
        for f in files:
            p = Path(b) / f
            rel = f if dr == "." else f"{dr}/{f}"
            if p.is_symlink() or _excluido(rel):
                if not p.is_symlink() and _es_sensible(rel) and ".git" not in rel.split("/"):
                    apartados.append(rel)
                continue
            if rel.startswith("storage/app/") and rel not in en_git and f not in (".gitkeep", ".gitignore") and not _es_secreto(rel, p):
                locales.append(rel)  # subidas y datos de pruebas de este equipo: pueden ser de personas reales
                continue
            entradas.append((rel, p))
    claves = [r for r, p in entradas if _es_secreto(r, p)]
    if claves:
        return "FALLA", L + [f"G-SECRETOS: FALLA: claves o bases con datos que irían en el zip: {', '.join(claves[:6])}", "PAQUETE: FALLA (no se crea el zip)"], {"comprobaciones": ch}
    try:
        escritas = _claves_escritas(raiz, [r for r, _ in entradas])
    except Exception as e:
        return "FALLA", L + [f"G-CLAVES: FALLA: el escáner de claves no funcionó ({type(e).__name__})", "PAQUETE: FALLA (no se crea el zip)"], {"comprobaciones": ch}
    if escritas:
        return "FALLA", L + [f"G-CLAVES: FALLA: claves escritas dentro de: {', '.join(escritas[:6])}", "PAQUETE: FALLA (no se crea el zip)"], {"comprobaciones": ch}
    presentes = {r for r, _ in entradas}
    for v in VACIAS:
        if f"{v}/.gitkeep" not in presentes:
            entradas.append((f"{v}/.gitkeep", None))
    entradas.sort(key=lambda x: x[0])
    commit = np_._head(raiz) or "sin git"
    version_txt = f"version: {version}\ncommit: {commit}\nfecha: {np_._iso(_ahora())}\n".encode()
    man: list[str] = []
    with zipfile.ZipFile(zip_ruta, "w", zipfile.ZIP_DEFLATED) as z:
        for rel, p in entradas:
            datos = b"" if p is None else p.read_bytes()
            z.writestr(f"{base}/{rel}", datos)
            man.append(f"{hashlib.sha256(datos).hexdigest()}  {rel}")
        z.writestr(f"{base}/VERSION.txt", version_txt)
        man.append(f"{hashlib.sha256(version_txt).hexdigest()}  VERSION.txt")
        z.writestr(f"{base}/MANIFIESTO.sha256", "\n".join(man) + "\n")
    Path(str(zip_ruta) + ".sha256").write_text(f"{_sha256(zip_ruta)}  {zip_ruta.name}\n", encoding="utf-8")
    L += [f"Paquete: {zip_ruta} ({len(entradas) + 2} archivos, {zip_ruta.stat().st_size} bytes)", f"SHA256: {zip_ruta}.sha256", "PAQUETE: OK"]
    if apartados:
        L.append(f"Dejados fuera por seguridad ({len(apartados)}): " + ", ".join(sorted(apartados)[:8]))
    if locales:
        L.append(f"Dejados fuera por ser datos de este equipo, storage/app sin git ({len(locales)}): " + ", ".join(sorted(locales)[:8]))
    L += [x.format(v=version) for x in RECETA]
    for clave, motivo in np_.faltas_salida(raiz) if exige else []:
        L.append(f"AVISO antes de subirlo al hosting, falta ({clave}): {motivo}")
    return "OK", L, {"zip": str(zip_ruta), "archivos": len(entradas) + 2, "comprobaciones": ch}


def cmd_paquete(a) -> tuple[int, list[str], dict]:
    raiz = np_.resolver_raiz(a.proyecto)
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,40}", a.version):
        return 2, ["--version solo admite letras, números, punto, guion y guion bajo (p. ej. v1.2.0)."], {}
    salida = Path(a.salida) if a.salida else np_.carpeta_produccion(raiz) / "paquetes"
    res, L, datos = paquete_plesk(raiz, a.version, a.php, salida)
    datos["resultado"] = res
    return np_._CODIGO[res], L, datos


# ------------------------------------------------------------------------------------------------ CLI
def _parser() -> argparse.ArgumentParser:
    raw = argparse.RawDescriptionHelpFormatter
    padre = argparse.ArgumentParser(add_help=False)
    padre.add_argument("--proyecto", help="carpeta del proyecto (por defecto la actual y su raíz git)")
    padre.add_argument("--json", action="store_true", help="salida en JSON para máquinas")
    p = argparse.ArgumentParser(prog="nova_ciclo_prod", formatter_class=raw,
                                description="Ciclo de vida en producción de proyectos de clientes. Códigos: 0 OK, 1 FALLA, 2 uso incorrecto, 3 NO PROBADO.")
    sp = p.add_subparsers(dest="cmd", required=True)

    g = sp.add_parser("golive", parents=[padre], formatter_class=raw, help="checks automáticos de salida a producción",
                      description="Comprobaciones G-* sobre los archivos del proyecto (sin red salvo --url). Sugiere las marcas del checklist; no escribe el sello.")
    g.add_argument("--perfil", required=True, choices=PERFILES)
    g.add_argument("--url", help="URL pública: añade HTTP, TLS, cabeceras y redirección a https")
    g.add_argument("--paquete", metavar="ZIP", help="(laravel_compartido) revisa el zip de release")
    g.add_argument("--php", default="8.3", help="versión de PHP del hosting (por defecto 8.3)")

    v = sp.add_parser("vigilar", parents=[padre], formatter_class=raw, help="vigilancia programable (uptime, TLS, dominio, copias...)",
                      description="Lee vigilancia.json. Apto para tarea programada. Añade una línea al historial.")
    v.add_argument("--config", metavar="vigilancia.json")
    v.add_argument("--alertar", action="store_true", help="manda Telegram si hay FALLA")
    v.add_argument("--sin-historial", action="store_true")

    r = sp.add_parser("restaurar-prueba", parents=[padre], formatter_class=raw, help="restaura una copia en local y comprueba que funciona",
                      description="Extracción segura, SHA256, manifiesto, humo funcional (http.server / php -S), SQLite y volcados SQL (Docker si lo hay; nunca lo arranca).")
    r.add_argument("--copia", required=True)
    r.add_argument("--perfil", choices=["estatica", "php", "sqlite", "sql"])
    r.add_argument("--docroot", metavar="SUB", help="subcarpeta del archivo que sirve de raíz web")
    r.add_argument("--humo", default="/", metavar="/,/contacto", help="rutas a pedir (por defecto /)")
    r.add_argument("--debe-contener", metavar="TEXTO")
    r.add_argument("--sqlite", metavar="RUTA_RELATIVA", help="base SQLite dentro del archivo")
    r.add_argument("--control", help="SQL que debe devolver al menos una fila")
    r.add_argument("--php", metavar="RUTA_PHP", help="ejecutable de php (por defecto el del PATH)")
    r.add_argument("--version", metavar="10.3.39", help="versión de MariaDB/Postgres para un volcado SQL (por defecto backup.version de produccion.json; si no, 10.11 o 16). "
                   "Si la imagen no está en el equipo, avisa y dice qué orden usar: no descarga nada")

    d = sp.add_parser("dependencias", parents=[padre], formatter_class=raw, help="calendario de revisiones y fin de soporte del stack",
                      description="Lee mantenimiento.json. Enganche T-98: si existe el auditor de dependencias, se ejecuta y se resume su código.")
    d.add_argument("--hoy", metavar="AAAA-MM-DD", help="fecha de referencia (por defecto hoy)")
    d.add_argument("--registrar", choices=list(INTERVALOS), help="anota hoy como fecha de esa revisión en mantenimiento.json")

    pm = sp.add_parser("postmortem-guion", parents=[padre], help="guion del redactor (tipo postmortem) a partir de un incidente")
    pm.add_argument("--id")

    im = sp.add_parser("informe-mensual", parents=[padre], help="informe mensual para el cliente (sin IA) + guion del redactor")
    im.add_argument("--mes", metavar="AAAA-MM", help="por defecto el mes actual")

    pk = sp.add_parser("paquete-plesk", parents=[padre], formatter_class=raw, help="zip de release Laravel para Plesk sin SSH",
                       description="Comprueba, exige vendor/autoload.php (no ejecuta composer) y crea release_<vX>.zip con raíz releases/<vX>/.")
    pk.add_argument("--version", required=True, metavar="vX")
    pk.add_argument("--php", default="8.3")
    pk.add_argument("--salida", metavar="CARPETA")
    return p


_CMDS = {"golive": cmd_golive, "vigilar": cmd_vigilar, "restaurar-prueba": cmd_restaurar, "dependencias": cmd_dependencias,
         "postmortem-guion": cmd_postmortem_guion, "informe-mensual": cmd_informe_mensual, "paquete-plesk": cmd_paquete}


def main(argv: list[str] | None = None) -> int:
    for f in (sys.stdout, sys.stderr):
        if hasattr(f, "reconfigure"):
            with contextlib.suppress(OSError, ValueError):
                f.reconfigure(encoding="utf-8", errors="replace")
    a = _parser().parse_args(argv)
    try:
        codigo, lineas, datos = _CMDS[a.cmd](a)
    except KeyboardInterrupt:
        return 3
    except Exception as e:
        print(f"Error inesperado ({type(e).__name__}): no se pudo completar `{a.cmd}`.")
        return 3
    if getattr(a, "json", False):
        print(json.dumps({"codigo": codigo, "datos": datos, "mensajes": lineas}, ensure_ascii=False, indent=2, default=str))
    else:
        print("\n".join(lineas))
    return codigo


if __name__ == "__main__":
    sys.exit(main())
