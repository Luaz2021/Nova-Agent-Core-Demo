"""
Nova Sync con un repositorio Git PRIVADO del usuario (Windows, macOS y Linux). Es opcional: sin activarlo, Nova vive en local.
Se usa a traves de nova_sync.py / nova_sync_pedir.py.

  configurar                 explica las dos formas y que se sube
  configurar --guiame        paso a paso: lo haces tu y Nova te acompana
  configurar --hazlo [--si]  lo hace Nova, con UN permiso (--si) despues de explicar que crea y que sube
  configurar --url DIRECCION [--si]   usar un repositorio que ya existe (tambien el segundo equipo)
  bajar | subir [--simular]  "Nova, sincroniza" | "Nova, sube los cambios"
  resolver ARCHIVO --la-mia | --la-otra    cuando dos equipos cambiaron lo mismo
  estado

Que viaja: SOLO lo que admite destino(): tu memoria (memory/*.md y aprendido.jsonl), los datos personales del perfil, tus reglas si
las has cambiado y las skills que has puesto tu. Nada mas: ni claves, ni hooks.json, ni nova_env, ni el mapa local, ni proyectos.
Seguridad:
  - Antes de cada subida se comprueba, SIN identificarse, que el repositorio no lo puede ver cualquiera. Si es publico, o si
    no se puede saber, no se sube nada. Ademas, un escaner de claves retiene los archivos sospechosos.
  - Nova no pide, ni ve, ni guarda contrasenas o tokens: la sesion la inicia el usuario en la pagina oficial (gh o Git).
  - Nunca se fuerza la subida. Antes de cambiar o quitar algo de este equipo se guarda copia en antigravity/backups/sync/git/.
  - ~/.gemini NO se convierte en un repositorio: se usa uno aparte, sin carpeta de trabajo (antigravity/.nova_sync_git).
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

import actualizar_nova as act
import nova_sync as espejo

GEMINI, AG, MEMORIA = act.GEMINI, act.ANTIGRAVITY, act.MEMORIA
CONFIG, ESTADO = espejo.CONFIG, espejo.ESTADO
REPO = AG / ".nova_sync_git"
BASE = AG / "sync_git.json"  # como estaba todo la ultima vez que este equipo y el repositorio coincidieron
COPIAS = AG / "backups" / "sync" / "git"
PERFIL = MEMORIA / "perfil_usuario.json"
MAX_BYTES, MAX_BORRADOS = 1_000_000, 25
REF = "refs/remotes/origin/nova"
MARCA_REPO = "nova_sync.json"
DE_FABRICA = {"README.md", "LICENSE", ".gitignore", ".gitattributes"}  # lo que GitHub pone al crear un repositorio
LEEME = ("# Mi Nova\n\nAqui guarda Nova tu memoria, tus reglas y tus skills para usarlas en varios equipos. Lo gestiona ella.\n"
         "**Manten este repositorio privado**: si lo haces publico, Nova deja de subir.\n")

SKILLS = {"skills/config/": "config/skills/", "skills/almacen/": "antigravity/almacen/skills/",
          "skills/antigravity/": "antigravity/skills/"}
EXT_SKILL = {".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".csv", ".py", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".html",
             ".css", ".scss", ".svg", ".sh", ".ps1", ".bat", ".sql", ".xml"}
RE_MEMORIA = re.compile(r"^memoria/([^/]+\.md|aprendido\.jsonl)$")
DE_PASO = {"ultimo_contexto_puente.md", "informe_para_enviar.md", "napkin_oficial.md"}  # de este equipo y de un rato
RE_NUNCA = re.compile(r"(?i)(^|/)(\.|~\$|(con|prn|aux|nul|com\d|lpt\d)(\.|/|$)|secrets?\b|credential|credencial|hooks\.json|mcp_config|"
                      r"config\.json$|nova_env|node_modules/|__pycache__/|venv/|env/)|\.env\b|\.(key|pem|clave|pfx|p12)$|"
                      r"\.local-\d{8}|\.template\.md$|\.ilegible-|\.nova_tmp$")
# Del perfil viaja lo de la PERSONA; el hardware, la IA local y los permisos son de cada equipo
CAMPOS_PERFIL = ("nombre", "profesion", "pedagogia_calibrada", "archetype", "pedagogy_level")
SIN_RELLENAR = (None, "", "Desarrollador", "auto_detect")
RE_CLAVE = re.compile(r"(?i)(contrase(?:ñ|n)a|password|passwd|clave|secret|token|api[_ -]?key)\w*[\"'*`]*\s*(?:es|is|[:=])\s*[\"'`]?"
                      r"(?=[^\s\"'`]*\d)(?=[^\s\"'`]*[A-Za-z])([^\s\"'`<>{}()$]{8,})")


class Aviso(Exception):
    """Algo que se le cuenta al usuario tal cual. No se ha perdido ni subido nada."""


def dentro(p: Path) -> bool:
    """Un enlace que lleve fuera de ~/.gemini no se sigue: ni se sube lo de fuera ni se escribe alli."""
    try:
        return p.resolve().is_relative_to(GEMINI.resolve())
    except OSError:
        return False


# ------------------------------------------------------------------ git y gh
def programa(nombre: str) -> str | None:
    if act.PRUEBAS and nombre == "gh":  # en pruebas, nunca el gh de verdad
        return os.environ.get("NOVA_PRUEBAS_GH")
    return shutil.which(nombre)


def lanzar(orden: list[str], entrada: bytes | None = None, espera: int = 180, **env: str) -> subprocess.CompletedProcess:
    # Solo al configurar puede abrirse la pagina para iniciar sesion; las pasadas de cada dia no esperan a nadie
    entorno = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C",
               **({} if "configurar" in sys.argv else {"GCM_INTERACTIVE": "never"}), **env}
    try:
        return subprocess.run(orden, input=entrada, stdin=None if entrada is not None else subprocess.DEVNULL, capture_output=True,
                              timeout=espera, env=entorno, check=False,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise Aviso("Git ha tardado demasiado: mira tu conexion y repite") from None


def git(*args: str, entrada: bytes | None = None, vale: tuple[int, ...] = (0,), **env: str) -> bytes:
    exe = programa("git")
    if not exe:
        raise Aviso(FALTA_GIT)
    ajustes = ["-c", "core.autocrlf=false", "-c", "core.quotePath=false", "-c", "gc.auto=0", "-c", "fetch.fsckObjects=true"]
    gh = programa("gh")
    if gh and (leer_config() or {}).get("acceso") == "gh":  # la sesion la guarda gh; aqui solo se le dice a git que se la pida
        ajustes += ["-c", "credential.https://github.com.helper=",
                    "-c", f"credential.https://github.com.helper=!'{Path(gh).as_posix()}' auth git-credential"]
    r = lanzar([exe, "--git-dir", str(REPO), *ajustes, *args], entrada, **env)
    if r.returncode not in vale:
        lineas = [x for x in r.stderr.decode("utf-8", "replace").splitlines() if x.strip()]
        raise Aviso(f"Git no ha podido ({args[0]}): " + (lineas[-1].strip() if lineas else f"codigo {r.returncode}"))
    return r.stdout


FALTA_GIT = ("Falta Git, el programa que guarda los cambios. " + {
    "win32": "Se instala con: winget install --id Git.Git -e   (o desde https://git-scm.com)",
    "darwin": "Se instala con: xcode-select --install",
}.get(sys.platform, "Se instala con el gestor de tu Linux, por ejemplo: sudo apt install git"))
FALTA_GH = ("Falta 'gh', el programa oficial de GitHub con el que creo el repositorio. " + {
    "win32": "Se instala con: winget install --id GitHub.cli -e",
    "darwin": "Se instala con: brew install gh",
}.get(sys.platform, "Como instalarlo: https://github.com/cli/cli/blob/trunk/docs/install_linux.md")
             + "   (si no lo quieres, di 'guiame' y lo hacemos por la pagina)")


def leer_config() -> dict | None:
    cfg = act.leer_json(CONFIG)
    return cfg if cfg.get("tipo") == "git" and cfg.get("remoto") else None


def direccion(texto: str) -> tuple[str, str]:
    """(direccion para git, direccion web). Solo https o ssh; nunca con una clave dentro."""
    t = texto.strip().strip("<>\"'")
    if re.match(r"(?i)https?://[^/]*@", t):
        raise Aviso("Esa direccion lleva una clave dentro: no la uso ni la guardo. Copiala sin clave (https://github.com/tu-usuario/"
                    "tu-repositorio) y, por seguridad, anula esa clave en la pagina donde la creaste")
    if act.PRUEBAS and Path(t).is_dir():
        return Path(t).as_posix(), ""
    t = re.sub(r"(\.git)?/*$", "", t)
    ruta = r"([\w.~-]+(?:/[\w.~-]+)+?)/?$"
    if m := re.match(r"^https://(\w[\w.-]*(?::\d+)?)/" + ruta, t):
        return f"https://{m[1]}/{m[2]}.git", f"https://{m[1]}/{m[2]}"
    if m := re.match(r"^(?:ssh://)?git@(\w[\w.-]*)[:/]" + ruta, t):
        return f"git@{m[1]}:{m[2]}.git", f"https://{m[1]}/{m[2]}"
    raise Aviso("Esa direccion no me vale. Tiene que ser como https://github.com/tu-usuario/tu-repositorio")


def lo_ve_cualquiera(web: str) -> bool:
    """Pregunta por el repositorio SIN identificarse. Si no queda claro que esta cerrado, Aviso (y no se sube)."""
    pedido = urllib.request.Request(web + ".git/info/refs?service=git-upload-pack", headers={"User-Agent": "git/2.40"})
    try:
        with urllib.request.urlopen(pedido, timeout=30) as r:
            if r.status == 200 and "git-upload-pack" in r.headers.get("Content-Type", ""):
                return True
            detalle = f"respuesta {r.status}"
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            return False
        detalle = f"error {e.code}"
    except (OSError, ValueError) as e:
        detalle = type(e).__name__
    raise Aviso(f"No he podido comprobar que tu repositorio es privado ({detalle}), asi que no subo nada. Repitelo en un rato")


def exigir_privado(remoto: str, web: str) -> None:
    publico = False
    if web:
        publico = lo_ve_cualquiera(web)
        gh = programa("gh")
        if not publico and gh and web.startswith("https://github.com/"):  # "interno" de una empresa tampoco es privado
            r = lanzar([gh, "repo", "view", web, "--json", "visibility", "--jq", ".visibility"])
            publico = r.returncode == 0 and r.stdout.decode().strip().upper() not in ("PRIVATE", "")
    elif Path(remoto, "PUBLICO").exists():  # solo en pruebas: carpeta local
        publico = True
    elif Path(remoto, "SIN_RED").exists():
        raise Aviso("No he podido comprobar que tu repositorio es privado, asi que no subo nada")
    if publico:
        raise Aviso("Ese repositorio lo puede ver mas gente: NO he subido nada. Ponlo en privado (en GitHub: Settings > General > "
                    "Danger Zone > Change visibility) y repite")


# ------------------------------------------------------------------ que viaja
class Local:
    """Lo de este equipo que puede viajar: {ruta en el repositorio: contenido con saltos LF}."""

    def __init__(self):
        base_m = act.manifiesto_base()
        mapa = act.leer_mapa(base_m) or act.hacer_mapa()
        nova = {a["ruta"]: a["huella"] for a in mapa["archivos"] if a["origen"] == "nova" and a["estado"] != "retirado"}
        self.nova = {n.lower() for n in nova}
        self.skills_nova = {"/".join(r.split("/")[:n]).lower() for r in nova for raiz in SKILLS.values() if r.startswith(raiz)
                            for n in [raiz.count("/") + 1]}
        self.archivos: dict[str, bytes] = {}
        self.fuera: dict[str, str] = {}  # estan aqui pero no pueden viajar: ni se suben ni cuentan como borrados
        self.sin_tocar: set[str] = set()  # tal como los trajo Nova: no son del usuario
        for p in sorted(MEMORIA.glob("*")):
            rel = "memoria/" + p.name
            if p.is_file() and self.destino(rel):
                self.meter(rel, p)
                molde = act.leer(p.with_name(p.stem + "_oficial.md"))  # la plantilla de Nova, aun sin estrenar
                if molde is not None and act.con_lf(molde) == self.archivos.get(self.nombre(rel)):
                    self.sin_tocar.add(self.nombre(rel))
        reglas = GEMINI / "config" / "GEMINI.md"
        if reglas.exists():
            self.meter("reglas/GEMINI.md", reglas)
            if act.huella_archivo(reglas) == nova.get("config/GEMINI.md"):
                self.sin_tocar.add("reglas/GEMINI.md")
        for ruta in act.cosas_del_usuario(set(nova), []):
            raiz = next(((r, v) for r, v in SKILLS.items() if ruta.startswith(v) and ruta.endswith("/")), None)
            if raiz and dentro(GEMINI / ruta):
                self.meter_carpeta(raiz[0] + ruta[len(raiz[1]):], GEMINI / ruta)
        self.leer_perfil()

    @staticmethod
    def nombre(rel: str) -> str:
        return unicodedata.normalize("NFC", rel)  # macOS puede separar las tildes

    def meter_carpeta(self, rel: str, carpeta: Path) -> None:
        for d, carpetas, nombres in os.walk(carpeta):
            sub = rel + ("" if Path(d) == carpeta else Path(d).relative_to(carpeta).as_posix() + "/")
            carpetas[:] = [c for c in carpetas if not RE_NUNCA.search(sub + c + "/") and dentro(Path(d, c))]
            for n in nombres:
                if n.startswith((".", "~$")):
                    continue
                if self.destino(sub + n):
                    self.meter(sub + n, Path(d, n))
                else:
                    self.fuera[self.nombre(sub + n)] = "no es texto o su nombre parece de claves"

    def meter(self, rel: str, p: Path) -> None:
        rel = self.nombre(rel)
        try:
            datos = act.leer(p) if p.stat().st_size <= MAX_BYTES and dentro(p) else None
        except OSError:
            datos = None
        if datos is None:
            self.fuera[rel] = "pesa mas de 1 MB o no se puede leer"
        elif b"\0" in datos:
            self.fuera[rel] = "no es texto"
        else:
            self.archivos[rel] = act.con_lf(datos)

    def leer_perfil(self) -> None:
        datos = act.leer_json(PERFIL)
        suyo = {k: datos[k] for k in CAMPOS_PERFIL if isinstance(datos.get(k), str) and datos[k] not in SIN_RELLENAR}
        if suyo:
            self.archivos["perfil/perfil.json"] = perfil_en_texto(suyo)
        else:
            self.fuera["perfil/perfil.json"] = "aun sin rellenar"

    def destino(self, rel: str) -> Path | None:
        """LA lista de lo permitido, para subir y para bajar. Lo que no encaje aqui no viaja, venga de donde venga."""
        if RE_NUNCA.search(rel) or re.search(r'[\\:*?"<>|\x00-\x1f]', rel) or \
                any(x in ("", ".", "..") or x != x.rstrip(". ") for x in rel.split("/")):
            return None
        if rel == "perfil/perfil.json":
            return PERFIL
        if rel == "reglas/GEMINI.md":
            return GEMINI / "config" / "GEMINI.md"
        if m := RE_MEMORIA.match(rel):
            local = f"antigravity/memory/{m[1]}"
            return None if m[1].lower() in DE_PASO or local.lower() in self.nova else GEMINI / local
        for raiz, carpeta in SKILLS.items():
            resto = rel[len(raiz):]
            if rel.startswith(raiz) and "/" in resto and Path(rel).suffix.lower() in EXT_SKILL:
                suya = carpeta + resto.split("/")[0]
                return None if suya.lower() in self.skills_nova else GEMINI / (carpeta + resto)
        return None


def perfil_en_texto(d: dict) -> bytes:
    return (json.dumps({k: d[k] for k in CAMPOS_PERFIL if k in d}, indent=1, ensure_ascii=False) + "\n").encode("utf-8")


def objeto(datos: bytes) -> str:
    """El nombre que le da git a un contenido: asi se compara sin traerlo."""
    return hashlib.sha1(b"blob %d\0" % len(datos) + datos, usedforsecurity=False).hexdigest()


def claves_dentro(datos: bytes) -> bool:
    sys.path.insert(0, str(Path(__file__).parent / "security"))
    try:
        from entropy_secret_scanner import scan_line
    except ImportError:
        raise Aviso("No encuentro el escaner de claves de Nova: sin el no subo nada. Repara Nova y repite") from None
    finally:
        sys.path.pop(0)
    for linea in datos.decode("utf-8", "replace").splitlines():
        if RE_CLAVE.search(linea) or any(h["blocking"] for h in scan_line(linea, 1, Path("x"))):
            return True
    return False


# ------------------------------------------------------------------ una pasada
class Pasada:
    def __init__(self, modo: str, cfg: dict, simular: bool = False):
        self.modo, self.cfg, self.simular = modo, cfg, simular
        self.fecha = time.strftime("%Y%m%d_%H%M%S")
        self.local = Local()
        guardado = act.leer_json(BASE)
        guardado = guardado if guardado.get("remoto") == cfg["remoto"] else {}
        self.base: dict[str, str] = guardado.get("base") or {}
        self.conflictos: dict[str, dict] = guardado.get("conflictos") or {}
        self.subidos, self.bajados, self.juntados, self.quitados = [], [], [], []
        self.pend_subir, self.pend_bajar, self.retenidos, self.frenados = [], [], [], []
        self.al_dia = 0

    # --- el repositorio
    def traer(self) -> dict[str, str]:
        """Baja lo ultimo y devuelve {ruta permitida: objeto}. No cambia nada de Nova."""
        if not (REPO / "HEAD").exists():
            lanzar([programa("git") or "git", "init", "-q", "--bare", str(REPO)])
        rama = self.cfg["rama"]
        hay = git("ls-remote", self.cfg["remoto"], f"refs/heads/{rama}").strip()
        if not hay:
            if self.base:
                raise Aviso("Tu repositorio esta vacio y antes no lo estaba. No toco nada: mira si lo has borrado o cambiado")
            self.punta = ""
            return {}
        git("fetch", "-q", "--no-tags", self.cfg["remoto"], f"+refs/heads/{rama}:{REF}")
        self.punta = git("rev-parse", REF).decode().strip()
        remoto, vistos, todos = {}, set(), set()
        for linea in git("ls-tree", "-r", "-l", "-z", self.punta).decode("utf-8", "replace").split("\0"):
            if not linea:
                continue
            (modo, tipo, obj, pesa), ruta = linea.split("\t")[0].split(), linea.split("\t", 1)[1]
            todos.add(ruta)
            if tipo == "blob" and modo != "120000" and int(pesa) <= MAX_BYTES and self.local.destino(ruta) and \
                    ruta.lower() not in vistos:  # A.md y a.md son el mismo archivo en Windows y macOS
                vistos.add(ruta.lower())
                remoto[ruta] = obj
        if MARCA_REPO not in todos:
            if todos - DE_FABRICA:
                raise Aviso("Ese repositorio ya tiene otras cosas y no es el de una Nova: no lo toco. Usa uno nuevo y vacio")
        elif json.loads(git("cat-file", "blob", f"{self.punta}:{MARCA_REPO}")).get("formato") != 1:
            raise Aviso("Lo ha escrito una Nova mas nueva que esta. Actualiza Nova en este equipo y repite")
        self.con_marca = MARCA_REPO in todos
        return remoto

    @staticmethod
    def contenido(obj: str) -> bytes:
        return act.con_lf(git("cat-file", "blob", obj))

    # --- que ha cambiado y donde
    def comparar(self, remoto: dict[str, str]) -> dict[str, list[str]]:
        ops: dict[str, list[str]] = {k: [] for k in ("subir", "bajar", "quitar_alli", "quitar_aqui", "choque")}
        self.al_dia = 0
        for ruta in sorted({*self.local.archivos, *remoto, *self.base}):
            datos = self.local.archivos.get(ruta)
            aqui, alli, base = objeto(datos) if datos is not None else None, remoto.get(ruta), self.base.get(ruta)
            if aqui == alli:
                self.conflictos.pop(ruta, None)
                if aqui:
                    self.base[ruta] = aqui
                    self.al_dia += 1
                else:
                    self.base.pop(ruta, None)
            elif ruta == "perfil/perfil.json" and ruta in self.local.fuera:
                if alli and (not PERFIL.exists() or act.leer_json(PERFIL)):
                    ops["bajar"].append(ruta)
            elif ruta in self.local.fuera:
                continue
            elif ruta in self.local.sin_tocar:
                if alli and (alli != base or ruta.startswith("memoria/")):
                    ops["bajar"].append(ruta)
            elif alli == base:
                ops["subir" if aqui else "quitar_alli"].append(ruta)
            elif aqui == base or not aqui:  # lo borrado aqui y cambiado alli, vuelve
                ops["bajar" if alli else "quitar_aqui"].append(ruta)
            elif not alli:
                ops["subir"].append(ruta)  # lo borrado alli y cambiado aqui, se conserva
            else:
                ops["choque"].append(ruta)
        for k in ("quitar_alli", "quitar_aqui"):
            if len(ops[k]) > MAX_BORRADOS:
                self.frenados += ops[k]
                ops[k] = []
        return ops

    # --- cambios en este equipo, siempre con copia
    def guardar_copia(self, ruta: str) -> None:
        p = self.local.destino(ruta)
        datos = act.leer(p) if p else None
        if datos is not None:
            act.escribir(COPIAS / self.fecha / ruta, datos)

    def poner(self, ruta: str, datos: bytes) -> None:
        p = self.local.destino(ruta)
        if p is None or not dentro(p):
            raise Aviso(f"{ruta} no puede escribirse en este equipo")
        self.guardar_copia(ruta)
        if ruta == "perfil/perfil.json":
            nuevo = json.loads(datos)
            suyo = {k: nuevo[k] for k in CAMPOS_PERFIL if isinstance(nuevo.get(k), str)}
            act.escribir_json(PERFIL, {**act.leer_json(PERFIL), **suyo})
            datos = perfil_en_texto(suyo)
        else:
            act.escribir(p, datos)
        self.local.archivos[ruta] = datos

    def quitar(self, ruta: str) -> None:
        self.guardar_copia(ruta)
        p = self.local.destino(ruta)
        p.unlink()
        self.local.archivos.pop(ruta, None)
        for c in list(p.parents)[:3]:  # la carpeta de la skill, si se queda vacia
            if not ruta.startswith("skills/") or c.name in ("skills", ""):
                break
            try:
                c.rmdir()
            except OSError:
                break

    def juntar(self, ruta: str, alli: str) -> bytes | None:
        """Las dos versiones en una, solo si no se pisan. None = hay que preguntar."""
        mio, suyo = self.local.archivos[ruta], self.contenido(alli)
        base = None
        if self.base.get(ruta):
            try:
                base = self.contenido(self.base[ruta])
            except Aviso:
                pass
        if ruta == "perfil/perfil.json":
            a, b, c = (json.loads(x) if x else {} for x in (mio, suyo, base))
            for k in CAMPOS_PERFIL:
                if k in b and a.get(k) != b[k]:
                    if k in a and a[k] != c.get(k) and b[k] != c.get(k):
                        return None
                    if k not in a or a[k] == c.get(k):
                        a[k] = b[k]
            return perfil_en_texto(a)
        if not ruta.startswith("memoria/") and base is None:
            return None
        if base is None:  # primera vez que se juntan dos equipos: las lineas de los dos
            lineas = suyo.decode("utf-8", "replace").splitlines()
            vistas = {x.strip() for x in lineas}
            lineas += [x for x in mio.decode("utf-8", "replace").splitlines() if x.strip() and x.strip() not in vistas]
            return ("\n".join(lineas) + "\n").encode("utf-8")
        if not ruta.endswith((".md", ".jsonl")):
            return None
        with tempfile.TemporaryDirectory(prefix="nova_junta_") as t:
            rutas = []
            for nombre, datos in (("mio", mio), ("base", base), ("suyo", suyo)):
                rutas.append(str(Path(t, nombre)))
                Path(t, nombre).write_bytes(datos if datos.endswith(b"\n") or not datos else datos + b"\n")
            exe = programa("git") or "git"
            r = lanzar([exe, "merge-file", "-p", *rutas])
            if r.returncode and self.solo_anaden(base, mio, suyo):  # los dos apuntaron cosas en el mismo sitio: valen las dos
                r = lanzar([exe, "merge-file", "-p", "--union", *rutas])
            return r.stdout if r.returncode == 0 else None

    @staticmethod
    def solo_anaden(base: bytes, *versiones: bytes) -> bool:
        b = base.decode("utf-8", "replace").splitlines()
        return all(op[0] in ("equal", "insert") for v in versiones for op in
                   difflib.SequenceMatcher(None, b, v.decode("utf-8", "replace").splitlines(), False).get_opcodes())

    def resolver_choques(self, choques: list[str], remoto: dict[str, str]) -> list[str]:
        """Junta lo que se pueda; lo demas queda apuntado con las dos versiones guardadas. Devuelve lo juntado."""
        juntados = []
        for ruta in choques:
            if self.conflictos.get(ruta, {}).get("objeto") == remoto[ruta]:
                continue  # ya se pregunto y sigue igual
            junto = self.juntar(ruta, remoto[ruta])
            if junto is None:
                copia = COPIAS / self.fecha / "otro_equipo" / ruta
                if not self.simular:
                    act.escribir(copia, self.contenido(remoto[ruta]))
                self.conflictos[ruta] = {"objeto": remoto[ruta], "copia": copia.relative_to(GEMINI).as_posix()}
                continue
            if not self.simular:
                self.poner(ruta, junto)
            self.base[ruta] = remoto[ruta]
            self.conflictos.pop(ruta, None)
            juntados.append(ruta)
        self.juntados += juntados
        return juntados

    # --- las dos direcciones
    def bajar(self) -> None:
        remoto = self.traer()
        ops = self.comparar(remoto)
        self.pend_subir = ops["subir"] + ops["quitar_alli"] + self.resolver_choques(ops["choque"], remoto)
        for ruta in ops["bajar"]:
            if not self.simular:
                self.poner(ruta, self.contenido(remoto[ruta]))
                self.base[ruta] = remoto[ruta]
            self.bajados.append(ruta)
        for ruta in ops["quitar_aqui"]:
            if not self.simular:
                self.quitar(ruta)
                self.base.pop(ruta, None)
            self.quitados.append(ruta)

    def subir(self) -> None:
        for _ in range(4):
            exigir_privado(self.cfg["remoto"], self.cfg.get("web", ""))
            remoto = self.traer()
            ops = self.comparar(remoto)
            suben = ops["subir"] + [r for r in self.resolver_choques(ops["choque"], remoto) if not self.simular]
            self.pend_bajar = ops["bajar"] + ops["quitar_aqui"]
            self.retenidos = [r for r in suben if claves_dentro(self.local.archivos[r]) or claves_dentro(r.encode())]
            suben = [r for r in suben if r not in self.retenidos and objeto(self.local.archivos[r]) != remoto.get(r)]
            if not suben and not ops["quitar_alli"] and self.punta:
                return
            if self.simular or self.empujar(suben, ops["quitar_alli"]):
                for ruta in [] if self.simular else suben:
                    self.base[ruta] = objeto(self.local.archivos[ruta])
                for ruta in [] if self.simular else ops["quitar_alli"]:
                    self.base.pop(ruta, None)
                self.subidos, self.quitados = suben, ops["quitar_alli"]
                return
        raise Aviso("Otro equipo esta subiendo a la vez. No se ha perdido nada: repite en un minuto")

    def empujar(self, suben: list[str], quitar: list[str]) -> bool:
        """Un cambio nuevo encima de lo ultimo del repositorio. False = otro equipo se ha adelantado (se vuelve a mirar)."""
        indice = {"GIT_INDEX_FILE": str(REPO / f"indice_{os.getpid()}")}
        nuevos = {r: self.local.archivos[r] for r in suben}
        if not self.punta or not self.con_marca:
            nuevos[MARCA_REPO] = b'{"nova_sync": "Repositorio de Nova: no lo edites a mano", "formato": 1}\n'
            nuevos["README.md"] = LEEME.encode()
        try:
            git("read-tree", *([self.punta] if self.punta else ["--empty"]), **indice)
            lineas = []
            for ruta, datos in nuevos.items():
                obj = git("hash-object", "-w", "--stdin", entrada=datos).decode().strip()
                lineas.append(f"100644 {obj}\t{ruta}")
            lineas += [f"0 {'0' * 40}\t{ruta}" for ruta in quitar]
            git("update-index", "-z", "--index-info", entrada=("\0".join(lineas) + "\0").encode("utf-8"), **indice)
            arbol = git("write-tree", **indice).decode().strip()
        finally:
            Path(indice["GIT_INDEX_FILE"]).unlink(missing_ok=True)
        # Autor generico: el correo del usuario no hace falta para nada
        quien = {f"GIT_{q}_{c}": v for q in ("AUTHOR", "COMMITTER") for c, v in (("NAME", "Nova"), ("EMAIL", "nova@localhost"))}
        cambio = git("commit-tree", arbol, *(["-p", self.punta] if self.punta else []), "-m",
                     f"Nova: {len(suben)} archivos desde {self.cfg.get('equipo') or 'un equipo'}", **quien).decode().strip()
        destino = f"refs/heads/{self.cfg['rama']}"
        r = git("push", "--porcelain", self.cfg["remoto"], f"{cambio}:{destino}", vale=(0, 1)).decode("utf-8", "replace")
        if re.search(r"(?m)^[ *]\t", r):
            return True
        if re.search(r"(?m)^!\t.*(fetch first|non-fast-forward|stale|cannot lock|already exists|failed to update|incorrect old value)", r):
            time.sleep(1)
            return False
        motivo = re.search(r"(?m)^!\t[^\t]*\t(.*)$", r)
        raise Aviso("Tu repositorio no ha aceptado la subida: " + (motivo[1] if motivo else "sin motivo"))

    # --- cierre
    def guardar(self) -> None:
        if not self.simular:
            act.escribir_json(BASE, {"remoto": self.cfg["remoto"], "base": dict(sorted(self.base.items())),
                                     "conflictos": self.conflictos})

    def resumen(self) -> str:
        c, malo = self.conflictos, self.retenidos or self.frenados
        r = {"Estado": "ALERTA_REVISAR" if malo else "BLOQUEADOS" if c else "OK", "Modo": self.modo, "Motor": "nova_sync_git.py",
             "Tipo": "git", "Timestamp": espejo.ahora(), "Maquina": self.cfg.get("equipo", ""), "Simulacion": self.simular,
             "PrimeraVez": False, "AlDia": self.al_dia, "Subidos": len(self.subidos), "Bajados": len(self.bajados),
             "Mezclados": len(self.juntados), "Borrados": len(self.quitados), "PendientesSubir": len(self.pend_subir) + len(self.retenidos),
             "PendientesBajar": len(self.pend_bajar), "Bloqueados": sorted(c), "CopiasLocalesGuardadas": [], "CarpetasOmitidas": [],
             "Errores": [f"{x}: parece que lleva una clave" for x in self.retenidos], "BorradosFrenados": bool(self.frenados),
             "NoViajan": self.local.fuera}
        if not self.simular:
            act.escribir_json(ESTADO, r)
        t = [f"{self.al_dia} al dia"]
        t += [f"{len(x)} {n}" for x, n in ((self.subidos, "subidos"), (self.bajados, "bajados"), (self.juntados, "juntados"),
                                         (self.quitados, "quitados"), (self.pend_subir, "sin subir (di 'sube los cambios')"),
                                         (self.pend_bajar, "nuevos de otro equipo (di 'sincroniza')")) if x]
        s = f"SYNC {self.modo}{' (simulacion, no se ha cambiado nada)' if self.simular else ''}: {r['Estado']} | " + ", ".join(t)
        if self.retenidos:
            s += (f" | NO SUBIDOS porque parecen llevar una clave: {', '.join(self.retenidos[:5])} (quita la clave y repite)")
        if self.frenados:
            s += (f" | FRENO: faltan {len(self.frenados)} archivos de golpe y no he borrado ninguno ({', '.join(self.frenados[:3])}...)")
        grandes = [x for x, m in self.local.fuera.items() if x != "perfil/perfil.json"]
        if grandes:
            s += f" | se quedan solo aqui (pesan o no son texto): {len(grandes)}"
        if c:
            s += (" | PREGUNTA: dos equipos han cambiado lo mismo y he guardado las dos versiones. "
                  + "; ".join(f"{k} (la del otro equipo: {v['copia']})" for k, v in sorted(c.items())[:5])
                  + ". Con cual te quedas, la de aqui o la del otro equipo?")
        return s


def sincronizar(modo: str, cfg: dict, simular: bool = False) -> tuple[str, Pasada]:
    p = Pasada(modo, cfg, simular)
    try:
        getattr(p, modo)()
    finally:
        p.guardar()  # aunque se corte: lo que ya se cambio, consta
    if not simular and (p.bajados or p.quitados or p.juntados):
        act.guardar_mapa()
    return p.resumen(), p


def resolver(cfg: dict, args: list[str]) -> str:
    guardado = act.leer_json(BASE)
    c = guardado.get("conflictos") or {}
    pedido = next((a for a in args if not a.startswith("--")), "")
    rutas = [r for r in c if r == pedido or r.endswith("/" + pedido)] if pedido else list(c)
    if len(rutas) != 1 or ("--la-mia" in args) == ("--la-otra" in args):
        raise Aviso("Dime que archivo y con cual te quedas: resolver ARCHIVO --la-mia | --la-otra. Pendientes: " + (", ".join(c) or "ninguno"))
    ruta, p = rutas[0], Pasada("bajar", cfg)
    obj = p.conflictos.pop(ruta)["objeto"]
    if "--la-otra" in args:
        p.poner(ruta, p.contenido(obj))
    p.base[ruta] = obj  # lo que habia alli ya esta visto: si luego vuelve a cambiar, se volvera a preguntar
    p.guardar()
    act.guardar_mapa()
    if "--la-otra" in args:
        return f"SYNC: {ruta} es ahora la del otro equipo (la tuya esta en {(COPIAS / p.fecha).relative_to(GEMINI).as_posix()})"
    return f"SYNC: {ruta} se queda como en este equipo. Di 'sube los cambios' para que la tengan los demas"


# ------------------------------------------------------------------ ponerlo en marcha
QUE_SUBE = ("Que subiria: tu memoria (notas, tareas y lecciones), tu nombre y tu profesion, tus reglas si las has cambiado y las skills que "
            "has puesto tu.\nQue NO sube nunca: claves, proyectos, documentos, archivos pesados ni nada del equipo.")


def presentar(con_espejo: bool) -> str:
    cambio = ("Ahora usas la carpeta de Google Drive y puede seguir asi. Si cambias, copio lo tuyo, compruebo que esta todo y tu carpeta "
              "de Drive se queda intacta.\n") if con_espejo else ""
    return ("== Tu Nova en varios equipos ==\nTu Nova se guarda en un repositorio PRIVADO tuyo (una carpeta en internet que solo ves tu, "
            "por ejemplo en GitHub, gratis).\nEs opcional: si no lo activas, todo se queda en este equipo.\n" + cambio + QUE_SUBE +
            "\nDos formas:\n  'guiame'    te llevo paso a paso (configurar --guiame)\n"
            "  'hazlo tu'  lo hago yo; tu solo inicias sesion en la pagina oficial (configurar --hazlo)\n"
            "Cual prefieres?")


def guiar() -> str:
    pasos = []
    if not programa("git"):
        pasos.append(FALTA_GIT + ".")
    pasos += ["Entra en https://github.com con tu cuenta. Si no tienes, crea una gratis en https://github.com/signup.",
              ("Abre https://github.com/new?name=nova-privada&visibility=private . Mira que este marcado 'Private' y pulsa "
               "'Create repository'. No marques nada mas."),
              "Copia la direccion de la pagina que se abre (https://github.com/tu-usuario/nova-privada) y pegamela aqui.",
              "La primera vez se abrira la pagina de GitHub para que inicies sesion alli. A mi no me des nunca la contrasena."]
    return ("== Paso a paso ==\n" + "\n".join(f"{i}. {p}" for i, p in enumerate(pasos, 1)) + "\n" + QUE_SUBE +
            "\nSi es tu segundo equipo, no crees otro: pegame la direccion del que ya tienes.\n"
            "(Nova: con la direccion, configurar --url DIRECCION)")


def con_gh(nombre: str) -> tuple[str, str]:
    """Crea el repositorio privado (o encuentra el que ya habia) con el programa oficial de GitHub."""
    if not programa("git"):
        raise Aviso(FALTA_GIT)
    gh = programa("gh")
    if not gh:
        raise Aviso(FALTA_GH)
    r = lanzar([gh, "api", "user", "--jq", ".login"])
    usuario = r.stdout.decode().strip()
    if r.returncode or not re.fullmatch(r"[\w-]+", usuario):
        raise Aviso("Falta que inicies sesion en GitHub. Abre una terminal, escribe:  gh auth login --web --git-protocol https   y sigue la "
                    "pagina oficial que se abre. Si no tienes cuenta: https://github.com/signup . Luego dime 'ya esta'")
    completo = f"{usuario}/{nombre}"
    r = lanzar([gh, "repo", "view", completo, "--json", "visibility,url"])
    if r.returncode:
        if b"Could not resolve" not in r.stderr and b"not found" not in r.stderr.lower():
            raise Aviso("No he podido mirar tus repositorios en GitHub. Mira tu conexion y repite")
        r = lanzar([gh, "repo", "create", completo, "--private", "--description", "Mi Nova (privado)"])
        if r.returncode:
            raise Aviso("GitHub no me ha dejado crear el repositorio: " + r.stderr.decode("utf-8", "replace").strip()[-200:])
        print(f"[OK] Repositorio privado creado: {completo}")
        r = lanzar([gh, "repo", "view", completo, "--json", "visibility,url"])
    else:
        print(f"[OK] Ya tenias el repositorio {completo}: uso ese.")
    try:
        datos = json.loads(r.stdout)
    except ValueError:
        raise Aviso("GitHub no contesta bien. Repite en un minuto") from None
    if datos.get("visibility") != "PRIVATE":
        raise Aviso(f"{completo} no es privado: no subo nada. Ponlo en privado o elige otro nombre (--nombre)")
    return direccion(datos["url"])


def conectar(remoto: str, web: str, acceso: str, si: bool, viejo: dict) -> str:
    """Comprueba, junta y sube. Si algo falla, este equipo se queda como estaba configurado."""
    cfg = {"tipo": "git", "remoto": remoto, "web": web, "rama": "main", "acceso": acceso, "equipo": platform.node()[:40],
           "configurado": espejo.ahora(), "nota": "Archivo de ESTE equipo: no viaja."}
    exigir_privado(remoto, web)
    anterior = act.leer(CONFIG)
    act.escribir_json(CONFIG, cfg)
    bien = False
    try:
        ref = re.search(r"ref: refs/heads/(\S+)\s+HEAD", git("ls-remote", "--symref", remoto, "HEAD").decode("utf-8", "replace"))
        cfg["rama"] = ref[1] if ref else "main"
        act.escribir_json(CONFIG, cfg)
        prueba = Pasada("subir", cfg, simular=True)
        ya_hay = bool(prueba.traer())
        if not si:
            raise Aviso(("Ese repositorio ya tiene tu Nova de otro equipo: la bajo y la junto con lo de aqui, con copia antes"
                         if ya_hay else "El repositorio es privado y esta vacio: subo tu Nova") +
                        f".\n{QUE_SUBE}\nTe parece bien? (Nova: con su permiso, repite con --si)")
        if viejo:
            traer_del_espejo(Path(viejo["carpeta"]))
        print(sincronizar("bajar", cfg)[0])
        texto, p = sincronizar("subir", cfg)
        if viejo:
            comprobar_espejo(Path(viejo["carpeta"]), p)
            act.escribir(CONFIG.with_name("nova_sync.espejo.json"), anterior or b"{}")
        bien = True
    finally:
        if not bien:
            if anterior is None:
                CONFIG.unlink(missing_ok=True)
            else:
                act.escribir(CONFIG, anterior)
    return texto + ("\n[OK] Cambio hecho: todo lo tuyo esta en tu repositorio privado. Tu carpeta de Drive sigue igual; los proyectos y "
                    "documentos que hubiera en ella no viajan por aqui." if viejo else "") + \
        "\n[OK] Listo. 'Nova, sincroniza' baja y 'Nova, sube los cambios' sube."


def traer_del_espejo(carpeta: Path) -> None:
    """Lo ultimo de Drive, a este equipo. Drive no se toca (el modo bajar no puede escribir en el)."""
    if not carpeta.is_dir():
        raise Aviso("No veo tu carpeta de Google Drive. Abre Google Drive, espera a que cargue y repite: asi no se pierde nada")
    r = espejo.Motor("bajar", carpeta).ejecutar()
    if r["Errores"] or r["BorradosFrenados"] or r["CarpetasOmitidas"]:
        raise Aviso("No he podido bajar todo lo de tu Drive, asi que no cambio nada. " + espejo.linea(r))


def comprobar_espejo(carpeta: Path, p: Pasada) -> None:
    """Cada linea de lo tuyo que hay en Drive tiene que estar en el repositorio, o en la lista de lo retenido."""
    en_repo = p.traer()
    faltan = []
    for en_drive, en_git in (("memory", "memoria/"), ("skills_indices", "skills/config/"), ("almacen/skills", "skills/almacen/")):
        for f in sorted((carpeta / en_drive).rglob("*")):
            ruta = Local.nombre(en_git + f.relative_to(carpeta / en_drive).as_posix())
            if not f.is_file() or not p.local.destino(ruta) or ruta in p.local.fuera or ruta in p.retenidos or ruta in p.local.sin_tocar:
                continue
            suyas = {x.strip() for x in f.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip()}
            alli = p.contenido(en_repo[ruta]).decode("utf-8", "replace") if ruta in en_repo else ""
            if suyas - {x.strip() for x in alli.splitlines()} and ruta not in p.conflictos:
                faltan.append(ruta)
    if faltan:
        raise Aviso(f"He comprobado la copia y faltan cosas ({', '.join(faltan[:5])}). Sigues con Google Drive, como estabas")


def configurar(args: list[str]) -> str:
    def valor(nombre: str) -> str | None:
        return args[args.index(nombre) + 1] if nombre in args and args.index(nombre) + 1 < len(args) else None
    si, url, nombre = "--si" in args, valor("--url"), valor("--nombre") or "nova-privada"
    actual = leer_config()
    if actual and not url:
        return f"Ya esta configurado con {actual.get('web') or actual['remoto']}. Di 'sincroniza' o 'sube los cambios'."
    viejo = {} if actual else act.leer_json(CONFIG)
    viejo = viejo if viejo.get("carpeta") else {}
    if "--guiame" in args:
        return guiar()
    if url:
        remoto, web = direccion(url)
        gh = programa("gh")
        con_sesion = bool(gh) and web.startswith("https://github.com/") and lanzar([gh, "auth", "status"]).returncode == 0
        return conectar(remoto, web, "gh" if con_sesion else "git", si, viejo)
    if "--hazlo" not in args:
        raise Aviso(presentar(bool(viejo)))
    if not re.fullmatch(r"[A-Za-z0-9][\w.-]{0,60}", nombre):
        raise Aviso("Ese nombre no vale: usa letras, numeros y guiones, sin espacios")
    if not si:
        raise Aviso(f"Con tu permiso: creo en TU cuenta de GitHub un repositorio PRIVADO llamado '{nombre}' (si ya lo tienes, uso ese), subo "
                    f"alli tu Nova y lo dejo listo.\n{QUE_SUBE}\nEn Windows, ademas, se baja al abrir Antigravity y se sube al cerrarlo.\n"
                    "Si falta Git o el programa oficial de GitHub, te lo digo para instalarlo. La sesion la inicias tu en la pagina oficial.\n"
                    "Me das permiso? (Nova: si dice que si, configurar --hazlo --si)")
    return conectar(*con_gh(nombre), "gh", True, viejo)


def main(args: list[str]) -> int:
    modo = {"sincroniza": "bajar", "sincronizar": "bajar", "sube": "subir"}.get(args[0], args[0]) if args else "estado"
    cfg = leer_config()
    try:
        if modo == "configurar":
            if not any(a in args for a in ("--url", "--hazlo")) or "--si" not in args and "--url" not in args:
                print(configurar(args[1:]))
                return 0
            with espejo.Candado(), act.candado():
                print(configurar(args[1:]))
            return 0
        if not cfg:
            raise Aviso("Este equipo no sincroniza con nadie (es opcional). Di 'Nova, configura el sync'")
        if modo in ("bajar", "subir", "resolver"):
            with espejo.Candado(), act.candado():
                if modo == "resolver":
                    print(resolver(cfg, args[1:]))
                    return 0
                texto, p = sincronizar(modo, cfg, "--simular" in args)
            print(texto)
            return 1 if p.retenidos or p.frenados else 0
        if modo == "espejo":
            raise Aviso("Eso era de la carpeta de Google Drive. Ahora di 'sincroniza': baja lo nuevo sin perder lo de aqui")
        r = act.leer_json(ESTADO)
        print(f"[SYNC] Repositorio privado: {cfg.get('web') or cfg['remoto']}")
        print(f"[SYNC] Ultima vez: {r.get('Modo')} {r.get('Timestamp')}: {r.get('Estado')}, {r.get('PendientesSubir', 0)} sin subir, "
              f"{len(r.get('Bloqueados') or [])} por decidir" if r else "[SYNC] Aun no ha hecho ninguna pasada")
        return 0
    except (Aviso, act.Parada) as e:
        print(f"[SYNC] {e}." if not str(e).endswith((")", "?", ".")) else f"[SYNC] {e}")
        return 4 if "permiso" in str(e) or "prefieres" in str(e) else 2
    except OSError as e:
        print(f"[SYNC] No he podido leer o escribir un archivo ({type(e).__name__}). No se ha perdido nada: repite en un momento.")
        return 2
