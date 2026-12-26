"""
Nova Doctor multiplataforma v3.2 (Windows / macOS / Linux)
==========================================================
Creado por Saul Alexander Martinez Rivas (@Luaz2021)

Revisa la instalacion de Nova en ESTE equipo y, con --reparar, arregla sola lo que sepa arreglar.
Lo lanzan: el actualizador (/actualizar-nova) al terminar cada parche, y Nova cuando algo no va
("Nova, revisate" -> python ~/.gemini/antigravity/scripts/nova_doctor.py --reparar).
En Windows, ademas, llama al Doctor completo de PowerShell (nova_doctor.ps1: Python propio con uv, hooks.json,
Ollama, voz...). En macOS/Linux hace aqui lo equivalente.

Revisa:
  1. Carpetas de Nova en ~/.gemini (si falta una -> el actualizador la trae con --force).
  2. Carpeta rota de v3.0/v3.1 en Windows (nombre con un caracter invisible): rescata herramientas/clonador.
  3. Skills ENLAZADAS (junctions/symlinks de instalaciones viejas) -> copias reales; enlaces rotos -> fuera.
  4. Python propio de Nova (nova_env) y sus librerias (macOS/Linux: las instala con pip; si una no se puede, las demas si) y
     el navegador de Playwright.
  5. Reglas automaticas (hooks) registradas en ~/.gemini/config/hooks.json, y que CONTESTAN.
  6. Reglas GEMINI.md en su sitio.
  7. Navegador para la extension (Brave/Chrome/Edge/Opera/Vivaldi; Firefox no es compatible) y Ollama con sus modelos, si el usuario lo eligio.
Resultado: ~/.gemini/antigravity/memory/doctor_estado.json (lo lee Nova) y una linea de resumen.
Nunca borra datos del usuario: lo que aparta va a ~/.gemini/antigravity/backups/doctor_<fecha>/.

Uso:
  python nova_doctor.py            (solo revisar)
  python nova_doctor.py --reparar  (revisar y reparar)
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

GEMINI = Path.home() / ".gemini"
AG = GEMINI / "antigravity"
MEM = AG / "memory"
ESTADO = MEM / "doctor_estado.json"
BACKUP = AG / "backups" / f"doctor_{datetime.datetime.now():%Y%m%d_%H%M%S}"
WIN = os.name == "nt"
MAC = sys.platform == "darwin"

CARPETAS = ["nova_core", "config", "config/skills", "config/agents", "antigravity/scripts", "antigravity/memory",
            "antigravity/almacen", "antigravity/herramientas", "antigravity/clonador", "antigravity/skills"]
# Modulos que Nova usa en TODOS los sistemas (la voz con bandeja y la aduana son de Windows: ver LEEME)
MODULOS = ["numpy", "PIL", "docx", "openpyxl", "pptx", "fitz", "aiohttp", "psutil", "playwright", "watchdog"]

res: list[dict] = []


def nota(area: str, estado: str, texto: str) -> None:
    res.append({"area": area, "estado": estado, "texto": texto})
    print(f"  [{estado}] {area}: {texto}")


def es_enlace(p: Path) -> bool:
    """Symlink o junction de Windows (sin depender de Python 3.12)."""
    try:
        if p.is_symlink():
            return True
        if WIN:
            st = os.lstat(p)
            return bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except OSError:
        return False
    return False


def quitar_enlace(p: Path) -> None:
    """Quita SOLO el enlace (nunca el contenido al que apunta)."""
    try:
        os.unlink(p)
    except (IsADirectoryError, PermissionError, OSError):
        os.rmdir(p)  # junction de Windows


def casa_de_pruebas() -> bool:
    """HOME de mentira o modo pruebas: el Doctor no toca nada del equipo (variables, tareas, Inicio, accesos)."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import nova_comun
        return nova_comun.casa_de_pruebas()
    except Exception:  # noqa: BLE001  instalacion a medias: manda la variable
        return bool(os.environ.get("NOVA_PRUEBAS") or os.environ.get("NOVA_DOCTOR_SIN_PS"))


def nova_python() -> Path | None:
    p = GEMINI / "nova_env" / ("Scripts/python.exe" if WIN else "bin/python")
    return p if p.exists() else None


# ------------------------------------------------------------------ 1. carpetas
def revisar_carpetas(reparar: bool) -> None:
    faltan = [c for c in CARPETAS if not (GEMINI / c).is_dir()]
    if not faltan:
        nota("carpetas", "OK", "estan todas las carpetas de Nova")
        return
    if reparar:
        for c in faltan:
            (GEMINI / c).mkdir(parents=True, exist_ok=True)
        nota("carpetas", "ARREGLADO", f"creadas {', '.join(faltan)}; su contenido lo trae: python actualizar_nova.py --force")
    else:
        nota("carpetas", "FALLA", f"faltan {', '.join(faltan)} (repara: python nova_doctor.py --reparar)")


# ------------------------------------------------------------------ 2. carpeta rota de v3.0/v3.1 (Windows)
def revisar_carpeta_invisible(reparar: bool) -> None:
    if not WIN:
        return
    sospechosas = []
    for base in (GEMINI, GEMINI.parent):
        try:
            sospechosas += [d for d in base.iterdir() if d.is_dir() and any(ord(ch) < 32 for ch in d.name)]
        except OSError:
            pass
    if not sospechosas:
        return
    if not reparar:
        nota("carpeta_rota", "FALLA", f"{len(sospechosas)} carpeta(s) con nombre roto de la v3.1 (repara con --reparar)")
        return
    for d in sospechosas:
        for sub in ("herramientas", "clonador"):
            if (d / sub).is_dir():
                shutil.copytree(d / sub, AG / sub, dirs_exist_ok=True)
        destino = BACKUP / "carpeta_rota"
        destino.mkdir(parents=True, exist_ok=True)
        shutil.move(str(d), str(destino / d.name.encode("ascii", "replace").decode().replace("?", "_")))
    nota("carpeta_rota", "ARREGLADO", "herramientas/clonador rescatados de la carpeta rota de la v3.1 (copia en backups)")


# ------------------------------------------------------------------ 3. skills enlazadas
def revisar_enlaces(reparar: bool) -> None:
    enlaces, rotos = [], []
    for raiz in (GEMINI / "config" / "skills", AG / "skills"):
        if not raiz.is_dir() or es_enlace(raiz):
            continue
        for p in raiz.iterdir():
            if es_enlace(p):
                (enlaces if p.exists() else rotos).append(p)
    if not enlaces and not rotos:
        nota("skills", "OK", "skills como copias reales (sin enlaces)")
        return
    if not reparar:
        nota("skills", "FALLA" if rotos else "AVISO",
             f"{len(rotos)} skill(s) con enlace ROTO y {len(enlaces)} enlazadas a la carpeta de descarga "
             "(repara: python nova_doctor.py --reparar)")
        return
    for p in enlaces:  # enlace vivo -> se copia su contenido y queda carpeta real
        tmp = p.with_name(p.name + ".nova_copia")
        shutil.copytree(p, tmp, dirs_exist_ok=True)
        quitar_enlace(p)
        tmp.rename(p)
    for p in rotos:  # enlace roto -> fuera; el actualizador vuelve a traer la skill
        quitar_enlace(p)
    nota("skills", "ARREGLADO", f"{len(enlaces)} skills pasadas a copia real y {len(rotos)} enlaces rotos quitados "
         + ("(las que faltan las trae: python actualizar_nova.py --force)" if rotos else ""))


# ------------------------------------------------------------------ 3b. config/skills = SOLO indices (v3.3)
RENOMBRADAS = {"android-core": "android-compose"}  # v3.3: nombre viejo -> nuevo en el almacen


def instaladas_por_nova() -> set[str]:
    """Rutas que puso Nova en este equipo, segun el mapa local (lo escribe el actualizador). Vacio si no hay mapa."""
    try:
        d = json.loads((AG / "mapa_local.json").read_text(encoding="utf-8"))
        return {a["ruta"] for a in d["archivos"] if a.get("origen") == "nova"}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def mismo_texto(a: Path, b: Path) -> bool:
    try:
        return a.read_bytes().replace(b"\r\n", b"\n") == b.read_bytes().replace(b"\r\n", b"\n")
    except OSError:
        return False


def revisar_skills_sueltas(reparar: bool) -> None:
    """v3.3: Antigravity mete en CADA mensaje la lista de config/skills. Hasta la v3.2 el instalador copiaba alli las
    ~145 skills (tokens de mas en cada mensaje). Ahora config/skills lleva solo los index-* y el resto vive en
    antigravity/almacen/skills. Se apartan (no se borran) las que instalo Nova o son IGUALES a la del almacen. Una del
    usuario no se toca, aunque se llame como una de Nova."""
    cfg, alm = GEMINI / "config" / "skills", AG / "almacen" / "skills"
    if not cfg.is_dir() or not alm.is_dir():
        return
    sueltas, suyas, de_nova = [], [], instaladas_por_nova()
    for d in cfg.iterdir():
        if not d.is_dir() or d.name.startswith("index-") or es_enlace(d):
            continue
        gemelas = [x for n in (d.name, RENOMBRADAS.get(d.name)) if n and (x := alm / n / "SKILL.md").is_file()]
        if not gemelas:
            continue
        if f"config/skills/{d.name}/SKILL.md" in de_nova or any(mismo_texto(d / "SKILL.md", x) for x in gemelas):
            sueltas.append(d)
        else:
            suyas.append(d.name)
    if suyas:
        nota("skills_propias", "OK", f"se llaman como una de Nova pero son distintas, se quedan: {', '.join(sorted(suyas)[:8])}")
    if not sueltas:
        nota("skills_indices", "OK", "config/skills solo con indices (el resto en el almacen)")
        return
    if not reparar:
        nota("skills_indices", "AVISO", f"{len(sueltas)} skills repetidas en config/skills gastan tokens en cada mensaje "
             "(repara: python nova_doctor.py --reparar)")
        return
    destino = BACKUP / "config_skills_repetidas"
    destino.mkdir(parents=True, exist_ok=True)
    movidas = 0
    for d in sueltas:
        try:
            shutil.move(str(d), str(destino / d.name))
            movidas += 1
        except OSError:
            pass  # abierta por otro programa: se reintenta en la proxima pasada
    nota("skills_indices", "ARREGLADO", f"{movidas} skills repetidas apartadas de config/skills (siguen en el almacen; "
         f"copia en {destino}). Cierra y abre Antigravity")


# ------------------------------------------------------------------ 4. Python de Nova
def corre(*cmd, limite: int = 1800) -> tuple[int, str]:
    try:
        r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=limite)
        return r.returncode, r.stdout + r.stderr
    except (OSError, subprocess.SubprocessError) as e:
        return 1, str(e)


def modulos_que_faltan(py: Path) -> list[str]:
    """Se IMPORTAN de verdad: una libreria con un binario roto tambien cuenta como que falta."""
    code = ("import sys\nm=[]\nfor x in sys.argv[1:]:\n    try: __import__(x)\n    except Exception: m.append(x)\n"
            "print('FALTAN:'+','.join(m))")
    _, out = corre(py, "-c", code, *MODULOS, limite=180)
    linea = next((x for x in reversed(out.splitlines()) if x.startswith("FALTAN:")), None)
    return list(MODULOS) if linea is None else [m for m in linea[7:].split(",") if m]


def huella(py: Path, req: Path) -> str:
    """Si cambia la lista de librerias o la version de Python, hay que volver a instalar."""
    _, version = corre(py, "-c", "import sys; print('%d.%d' % sys.version_info[:2])", limite=60)
    return hashlib.sha256(req.read_bytes().replace(b"\r\n", b"\n")).hexdigest() + "|" + version.strip()


def instalar_librerias(py: Path, req: Path) -> list[str]:
    """pip instala TODO o NADA: una libreria sin paquete para este sistema dejaba a Nova sin ninguna. Por eso:
      1. la lista tal cual; 2. si alguna pide COMPILAR, se repite sin compilar esas (pip busca una version ya compilada);
      3. una a una, y sin version fija si hace falta. Devuelve las que no se pudieron."""
    pip = (py, "-m", "pip", "install", "--disable-pip-version-check")
    codigo, out = corre(*pip, "-r", req)
    if codigo == 0:
        return []
    compilar = sorted({m.lower() for m in re.findall(r"(?i)(?:Failed building wheel for|Building wheel for|Failed to build)\s+([\w.-]+)", out)})
    sin_compilar = [x for p in compilar for x in ("--only-binary", p)]
    if compilar and corre(*pip, "-r", req, *sin_compilar)[0] == 0:
        return []
    rotas, binaria = [], "--only-binary"
    for linea in req.read_text(encoding="utf-8").splitlines():
        lib = linea.split("#")[0].strip()
        nombre = re.split(r"[=<>!~ ]", lib)[0]
        if lib and all(corre(*pip, *intento)[0] for intento in ((lib,), (lib, binaria, nombre), (nombre, binaria, nombre))):
            rotas.append(lib)
    return rotas


def revisar_python(reparar: bool) -> None:
    if WIN:
        return  # en Windows lo monta nova_doctor.ps1 (uv + Python fijado), llamado al final
    py = nova_python()
    if py and reparar and corre(py, "-c", "pass", limite=60)[0]:  # le quitaron el Python en el que se apoyaba
        roto = GEMINI / f"nova_env.roto-{datetime.datetime.now():%Y%m%d_%H%M%S}"
        (GEMINI / "nova_env").rename(roto)
        nota("python_roto", "ARREGLADO", f"el Python de Nova no arrancaba: apartado en {roto.name} y hecho de nuevo")
        py = None
    if not py and reparar:
        corre(sys.executable, "-m", "venv", GEMINI / "nova_env")
        py = nova_python()
    if not py:
        nota("python", "FALLA", "no hay ~/.gemini/nova_env (en Debian/Ubuntu: sudo apt install python3-venv; luego --reparar)")
        return
    req, marca = GEMINI / "nova_core" / "requisitos_nova.txt", GEMINI / "nova_env" / ".huella_nova"
    faltan = modulos_que_faltan(py)
    quiere = huella(py, req) if req.is_file() else ""
    antes = marca.read_text(encoding="utf-8").splitlines() if marca.is_file() else []  # 1a linea = huella; las demas = lo que no se pudo
    if not faltan and (not quiere or antes[:1] == [quiere]):
        nota("python", "AVISO" if antes[1:] else "OK", f"Python de Nova con sus {len(MODULOS)} librerias"
             + (f"; en este sistema no hay: {', '.join(antes[1:])} (esa funcion no va)" if antes[1:] else ""))
        return
    if not reparar:
        nota("python", "FALLA" if faltan else "AVISO", (f"faltan librerias: {', '.join(faltan)}" if faltan else "hay librerias nuevas por instalar")
             + " (repara con --reparar)")
        return
    if not quiere:
        nota("python", "FALLA", "falta nova_core/requisitos_nova.txt (lo trae: actualizar_nova.py --force)")
        return
    rotas = instalar_librerias(py, req)
    faltan = modulos_que_faltan(py)
    if faltan:
        nota("python", "FALLA", f"no se pudieron instalar: {', '.join(faltan)}. El resto SI esta (hay internet?)")
        return
    marca.write_text("\n".join([quiere, *rotas]), encoding="utf-8")  # si solo falta algo secundario no se reintenta en cada pasada
    nota("python", "ARREGLADO" if not rotas else "AVISO", "librerias instaladas" if not rotas else
         f"lo imprescindible esta; sin instalar (esa funcion no ira): {', '.join(rotas)}")


def revisar_playwright(reparar: bool) -> None:
    """El navegador automatico (capturas, radar web). En Windows lo mira nova_doctor.ps1."""
    py = nova_python()
    if WIN or not py:
        return
    base = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or Path.home() / ("Library/Caches" if MAC else ".cache") / "ms-playwright")

    def esta() -> bool:
        return base.is_dir() and any(base.glob("chromium*"))
    if esta():
        nota("playwright", "OK", "navegador automatico instalado")
        return
    if reparar:
        corre(py, "-m", "playwright", "install", "chromium")
    sudo = "" if MAC else f"; si luego no abre: sudo {py} -m playwright install-deps chromium"
    nota("playwright", "ARREGLADO" if esta() else "AVISO", "navegador automatico instalado" + sudo if esta() else
         "falta el navegador automatico: sin el no hay capturas (repara con --reparar, con internet)")


# ------------------------------------------------------------------ 5. hooks
def hooks_ok() -> bool:
    """Las 3 entradas de Nova estan en hooks.json y sus scripts EXISTEN (un nombre corto viejo NOVA_H~1.PY no vale)."""
    try:
        d = json.loads((GEMINI / "config" / "hooks.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False
    claves = ("nova-guardia-herramientas", "nova-recordatorio-codigo", "nova-correccion-codigo-chat")
    if not all(k in d for k in claves):
        return False
    texto = json.dumps(d).lower()
    try:  # con 10 s (v3.x) un hook lento dejaba PASAR la orden
        a_tiempo = d["nova-guardia-herramientas"]["PreToolUse"][0]["hooks"][0]["timeout"] >= 30
    except (KeyError, IndexError, TypeError):
        a_tiempo = False
    return a_tiempo and "nova-guardia-turno" not in d and "nova_hook.py" in texto and "nova_hook_turno.py" in texto


def hooks_contestan() -> str:
    """Prueba de fuego: se ejecutan las MISMAS ordenes de hooks.json. '' = bien; si no, que ha pasado."""
    d = json.loads((GEMINI / "config" / "hooks.json").read_text(encoding="utf-8-sig"))
    casos = ((d["nova-guardia-herramientas"]["PreToolUse"][0]["hooks"][0]["command"],
              {"toolCall": {"name": "view_file", "args": {"AbsolutePath": str(GEMINI / "x.txt")}}, "conversationId": "doctor"}, "decision"),
             (d["nova-recordatorio-codigo"]["PreInvocation"][0]["command"], {"conversationId": "doctor", "lastUserInput": ""}, None))
    for orden, entrada, clave in casos:
        try:
            r = subprocess.run(orden, shell=True, input=json.dumps(entrada), capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=60)
        except (OSError, subprocess.SubprocessError) as e:
            return str(e)[:200]
        try:
            sale = json.loads(r.stdout)
        except ValueError:
            sale = None
        if not isinstance(sale, dict) or (clave and clave not in sale):
            return (r.stderr or r.stdout or "no contesta").strip()[-200:]
    return ""


def revisar_hooks(reparar: bool) -> None:
    if hooks_ok():
        fallo = hooks_contestan()
        nota("hooks", "FALLA" if fallo else "OK", f"los vigilantes no contestan: {fallo}" if fallo else "reglas automaticas registradas y contestan")
        return
    inst = GEMINI / "nova_core" / "instalar_hooks.py"
    if reparar and inst.exists():
        subprocess.run([str(nova_python() or sys.executable), str(inst)], check=False)
    ok = hooks_ok()
    if ok and (fallo := hooks_contestan()):
        nota("hooks", "FALLA", f"reglas registradas de nuevo, pero no contestan: {fallo}")
        return
    nota("hooks", "ARREGLADO" if ok and reparar else ("OK" if ok else "FALLA"),
         "reglas automaticas registradas de nuevo (cierra y abre Antigravity)" if ok
         else "las reglas automaticas no estan registradas (repara: python nova_doctor.py --reparar)")


# ------------------------------------------------------------------ 6. GEMINI.md
def revisar_reglas() -> None:
    g = GEMINI / "config" / "GEMINI.md"
    if g.exists():
        nota("reglas", "OK", "GEMINI.md en su sitio")
    else:
        nota("reglas", "FALLA", "falta ~/.gemini/config/GEMINI.md (lo trae: python actualizar_nova.py --force)")


# ------------------------------------------------------------------ 7. navegador y Ollama (informativo)
def navegadores() -> list[str]:
    encontrados = []
    if WIN:
        pf = [os.environ.get(v, "") for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        rutas = {"Brave": r"BraveSoftware\Brave-Browser\Application\brave.exe",
                 "Chrome": r"Google\Chrome\Application\chrome.exe",
                 "Edge": r"Microsoft\Edge\Application\msedge.exe",
                 "Opera": r"Programs\Opera\opera.exe", "Vivaldi": r"Vivaldi\Application\vivaldi.exe",
                 "Firefox": r"Mozilla Firefox\firefox.exe"}
        for n, r in rutas.items():
            if any(b and Path(b, r).exists() for b in pf):
                encontrados.append(n)
    elif MAC:
        for n, app in {"Brave": "Brave Browser", "Chrome": "Google Chrome", "Edge": "Microsoft Edge",
                       "Opera": "Opera", "Vivaldi": "Vivaldi", "Firefox": "Firefox"}.items():
            if Path(f"/Applications/{app}.app").exists():
                encontrados.append(n)
    else:
        for n, exes in {"Brave": ["brave-browser", "brave"], "Chrome": ["google-chrome", "google-chrome-stable"],
                        "Chromium": ["chromium", "chromium-browser"], "Edge": ["microsoft-edge"],
                        "Vivaldi": ["vivaldi"], "Opera": ["opera"], "Firefox": ["firefox"]}.items():
            if any(shutil.which(e) for e in exes):
                encontrados.append(n)
    return encontrados


def revisar_navegador() -> None:
    nav = navegadores()
    chromium = [n for n in nav if n != "Firefox"]
    if chromium:
        nota("navegador", "OK", f"extension de Nova compatible con: {', '.join(chromium)} "
             "(cargala desde ~/.gemini/antigravity/scripts/brave_extension en <navegador>://extensions, modo desarrollador)")
    elif nav:
        nota("navegador", "AVISO", "solo hay Firefox: la extension de Nova necesita un navegador Chromium "
             "(Brave, Chrome, Edge...). Mientras, Nova usa su navegador automatico (Playwright)")
    else:
        nota("navegador", "AVISO", "no encuentro navegador Chromium: Nova usara su navegador automatico (Playwright)")


def revisar_sync() -> None:
    cfg_p = GEMINI / "config" / "nova_sync.json"
    if not cfg_p.exists():
        nota("sync", "OK", "Nova Sync sin configurar (opcional: 'Nova, configura el sync')")
        return
    try:
        cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
        ult = json.loads((MEM / "sync_status.json").read_text(encoding="utf-8")) if (MEM / "sync_status.json").exists() else {}
    except (OSError, ValueError):
        nota("sync", "AVISO", "la configuracion de Nova Sync no se puede leer (repite 'Nova, configura el sync')")
        return
    if ult.get("Estado") == "BLOQUEADOS":
        nota("sync", "AVISO", "dos equipos cambiaron lo mismo: di 'sincroniza' y te pregunto con cual te quedas")
    elif cfg.get("tipo") != "git" and not Path(cfg.get("carpeta", "")).is_dir():
        nota("sync", "AVISO", f"no veo la carpeta de Drive ({cfg.get('carpeta')}): abre Google Drive para escritorio")
    elif ult.get("Estado") not in (None, "OK", "CONFLICTOS"):
        nota("sync", "AVISO", f"ultima pasada {ult.get('Modo')}: {ult.get('Estado')} ('Nova, como va el sync')")
    else:
        nota("sync", "OK", f"Nova Sync activo ({ult.get('Timestamp', 'sin pasadas aun')})")


def comando_voz() -> str:
    """G2b: el comando EXACTO del instalador del pack de voz (en Windows sin -ExecutionPolicy Bypass lo bloquea)."""
    if WIN:
        return 'powershell -ExecutionPolicy Bypass -File "%s"' % (AG / "herramientas" / "voz_clon" / "instalar.ps1")
    return 'sh "%s"' % (AG / "herramientas" / "voz_clon" / "instalar.sh")


def revisar_voz() -> None:
    base = Path.home() / "nova_voz_clon"
    pack = AG / "herramientas" / "voz_clon" / "voces"
    py = base / "env_fq" / ("Scripts/python.exe" if WIN else "bin/python")
    if not (pack / "ayla" / "referencia.wav").exists():
        nota("voz", "AVISO", "faltan las voces de Nova en herramientas/voz_clon/voces (las trae: actualizar_nova.py --force)")
    elif not py.exists():
        import platform
        apto = "Mac con chip Apple" if MAC and platform.machine() == "arm64" else ("GPU NVIDIA" if shutil.which("nvidia-smi") else "")
        nota("voz", "OK", "voz del sistema (pack de voz opcional: 'Nova, instala tu voz'"
             + (f"; tu equipo puede: {apto}; a mano: {comando_voz()})" if apto else "; necesita GPU NVIDIA o Mac con chip Apple)"))
    elif not (base / "licencia_voces_aceptada.json").exists():
        nota("voz", "AVISO", f"pack de voz montado pero SIN aceptar LICENCIA_VOCES.md: ejecuta {comando_voz()} y escribe ACEPTO")
    else:
        nota("voz", "OK", "pack de voz listo: Nova habla con Ayla y el guardian con Marina")


def revisar_voz_live() -> None:
    """v3.2: Nova Voz Live (Windows): conversacion en tiempo real con Gemini Live + monito flotante."""
    if not WIN or not (AG / "herramientas" / "voz" / "nova_voz_live.py").exists():
        return
    clave = any(os.environ.get(n) for n in ("GEMINI_API_KEY", "GOOGLE_API_KEY"))
    if not clave:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                for n in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
                    try:
                        clave = clave or bool(winreg.QueryValueEx(k, n)[0])
                    except OSError:
                        pass
        except OSError:
            pass
    if not clave:
        try:
            sec = (GEMINI / "config" / "secrets.env").read_text(encoding="utf-8-sig")
            clave = any(l.split("=", 1)[0].strip() in ("GEMINI_API_KEY", "GOOGLE_API_KEY") and l.split("=", 1)[1].strip()
                        for l in sec.splitlines() if "=" in l)
        except OSError:
            pass
    if clave:
        nota("voz_live", "OK", "Nova Voz Live activa: di 'Nova' y habla (monito flotante fuera de Antigravity)")
    else:
        nota("voz_live", "OK", "voz clasica con monito flotante; para conversar en tiempo real pon tu clave gratis de Gemini "
             "(https://aistudio.google.com/apikey) con: python \"%s\" y reabre Antigravity"
             % (AG / "scripts" / "nova_clave_gemini.py"))


def modelos_ollama() -> list[str] | None:
    import urllib.request
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=3) as r:
            return [m.get("name", "") for m in json.loads(r.read().decode()).get("models", [])]
    except (OSError, ValueError):
        return None


def encender_ollama() -> list[str] | None:
    exe = shutil.which("ollama")
    if casa_de_pruebas() or not (exe or MAC and Path("/Applications/Ollama.app").exists()):
        return None
    import nova_comun
    try:
        nova_comun.lanzar_fondo([exe, "serve"] if exe else ["open", "-g", "-a", "Ollama"], MEM / "registros" / "ollama.log")
    except OSError:
        return None
    for _ in range(20):
        time.sleep(1)
        if (tiene := modelos_ollama()) is not None:
            return tiene
    return None


def revisar_ollama(reparar: bool) -> None:
    """La IA local es OPCIONAL: solo es un fallo si el usuario la eligio (perfil_usuario.json, ia_local.instalada)."""
    if WIN and not casa_de_pruebas():
        return  # lo mira y lo enciende nova_doctor.ps1
    try:
        ia = json.loads((MEM / "perfil_usuario.json").read_text(encoding="utf-8")).get("ia_local") or {}
    except (OSError, ValueError, AttributeError):
        ia = {}
    elegida, tiene, encendido = bool(ia.get("instalada")), modelos_ollama(), False
    if tiene is None and elegida and reparar:
        tiene = encender_ollama()
        encendido = tiene is not None
    if tiene is None:
        nota("ollama", "FALLA" if elegida else "AVISO", "la IA local esta apagada y no arranca" if elegida else
             "IA local sin instalar (opcional): Nova trabaja en la nube. Para activarla: 'Nova, instala la IA local'")
        return
    try:
        cat = json.loads((AG / "scripts" / "nova_modelos.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cat = {}
    quiere = [m for k in ("coder", "vl") if (m := ia.get(k) or cat.get(k))] if elegida else []
    faltan = [m for m in quiere if m not in tiene and f"{m}:latest" not in tiene]
    if faltan:
        nota("ollama", "FALLA", f"faltan modelos: {', '.join(faltan)} (instalar con: ollama pull <modelo>)")
    else:
        nota("ollama", "ARREGLADO" if encendido else "OK", f"IA local encendida ({len(tiene)} modelos)")


# ------------------------------------------------------------------ orden, ficha del equipo y cambios de una vez
def revisar_orden(reparar: bool) -> None:
    try:  # instalacion a medias: que falte una pieza de estas no para al Doctor
        import nova_cambios
        import nova_estructura
        nova_cambios.revisar(nota, reparar)
        nova_estructura.revisar(nota)
        if WIN:
            import nova_python_enlaces
            nova_python_enlaces.revisar(nota)
    except Exception as e:  # noqa: BLE001
        nota("orden", "AVISO", f"no se pudo revisar: {e.__class__.__name__}: {e}")


# ------------------------------------------------------------------ Windows: Doctor completo
def doctor_windows() -> None:
    ps = AG / "scripts" / "nova_doctor.ps1"
    if WIN and ps.exists() and not casa_de_pruebas():
        import nova_comun
        print("[DOCTOR] Doctor completo de Windows (Python propio, hooks, Ollama, voz)...")
        subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps),
                        "-SinServicios", "-SinAviso"], check=False,
                       **({} if sys.stdout else nova_comun.sin_ventana()))  # lanzado con pythonw: que no salga una consola


def sumar_avisos_windows() -> None:
    """nova_doctor.ps1 escribe su propio estado: se le anade lo que solo se mira aqui, para que Nova lo cuente."""
    mios = [f"{r['area']}: {r['texto']}" for r in res if r["estado"] == "AVISO" and r["area"] in ("cambios", "rutas", "trabajo", "node_modules", "orden")]
    if not WIN or not mios:
        return
    try:
        d = json.loads(ESTADO.read_text(encoding="utf-8-sig"))
        d["avisos"] = [*(d.get("avisos") or []), *(m for m in mios if m not in (d.get("avisos") or []))]
        ESTADO.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    except (OSError, ValueError, TypeError, AttributeError):
        pass


def main() -> int:
    reparar = "--reparar" in sys.argv
    print(f"[NOVA DOCTOR] Revisando Nova en este equipo ({sys.platform}){' y reparando' if reparar else ''}...")
    revisar_carpeta_invisible(reparar)
    revisar_carpetas(reparar)
    revisar_enlaces(reparar)
    revisar_skills_sueltas(reparar)
    if "--estructura" in sys.argv:  # lo usa el actualizador ANTES de bajar el parche (rapido, sin pip ni Doctor)
        return 0
    revisar_python(reparar)
    revisar_playwright(reparar)
    revisar_hooks(reparar)
    revisar_reglas()
    revisar_navegador()
    revisar_sync()
    revisar_voz()
    revisar_voz_live()
    revisar_ollama(reparar)
    revisar_orden(reparar)
    fallos = [r for r in res if r["estado"] == "FALLA"]
    resumen = ("Nova Doctor: todo OK" if not fallos else
               f"Nova Doctor: {len(fallos)} fallo(s) - " + " | ".join(f"{r['area']}: {r['texto']}" for r in fallos))
    if not WIN:  # en Windows el estado lo escribe nova_doctor.ps1 (mas completo)
        (MEM / "registros").mkdir(parents=True, exist_ok=True)
        ESTADO.write_text(json.dumps({
            "fecha": f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S}", "ok": not fallos, "resumen": resumen,
            "fallos": [f"{r['area']}: {r['texto']}" for r in fallos],
            "arreglos": [f"{r['area']}: {r['texto']}" for r in res if r["estado"] == "ARREGLADO"],
            "avisos": [f"{r['area']}: {r['texto']}" for r in res if r["estado"] == "AVISO"], "avisado": [],
        }, indent=2, ensure_ascii=False), encoding="utf-8")
        try:
            with (MEM / "registros" / "doctor.log").open("a", encoding="utf-8") as f:
                f.write(f"---- {datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n" + "".join(f"{r['estado']} {r['area']} - {r['texto']}\n" for r in res))
        except OSError:
            pass
    print(resumen)
    doctor_windows()
    sumar_avisos_windows()
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
