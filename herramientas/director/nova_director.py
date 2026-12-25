r"""NOVA DIRECTOR · orquestador casero por fases (26/11/2026, Claude; idea y prueba A/B del usuario).

"El arquitecto no vive en la obra": los modelos caros entran con un PAQUETE pequeno, deciden y se van.
Cada llamada es una conversacion NUEVA de la CLI de Antigravity (`agy -p`), sin el chat de nadie:

  1. PLANOS      (Neon Medium)      idea + radiografia -> .director\arquitectura.md + .director\fases.json
  2. OBRA        (Hydrogen High)    una conversacion por fase, solo con su ficha; en paralelo las que no dependen
                                    entre si ni tocan los mismos archivos. Tras cada fase, los CRITERIOS (comandos)
                                    los comprueba el director, no el modelo. Falla -> 2o intento en la misma
                                    conversacion (cache) -> Neon High -> Carbon Medium -> se para y avisa.
  3. INSPECCION  (Neon Medium)      escaneres (nova_seguridad.py) + diff de TODO el proyecto + criterios ->
                                    hallazgos.json; Neon Extra High solo en las zonas criticas. Critico/alto -> Hydrogen
                                    arregla solo eso -> criterios -> reinspeccion corta (Neon Medium, solo el diff del arreglo).

Uso (desde cualquier sitio; el proyecto es la carpeta de trabajo de los modelos):
  <PYTHON> nova_director.py todo       <proyecto> --idea TAREA.md [--radiografia RADIOGRAFIA.md]
  <PYTHON> nova_director.py planos     <proyecto> --idea TAREA.md [--radiografia ...]
  <PYTHON> nova_director.py obra       <proyecto>
  <PYTHON> nova_director.py inspeccion <proyecto>
  <PYTHON> nova_director.py auditoria  <proyecto>   (0 tokens, antes de entregar; vale para cualquier proyecto con git)
  <PYTHON> nova_director.py estado     <proyecto>   (progreso: %, fase, que falta; tambien en .director\PROGRESO.md)
  <PYTHON> nova_director.py modelos            (comprueba que los slugs de director.json existen en `agy models`)

Todo queda en <proyecto>\.director\ (estado.json con el gasto por llamada, paquetes, informes, foto inicial).
Ajustes en director.json, que es lo que manda (modelos, paralelo, intentos, presupuesto).
Prueba sin gastar: DIRECTOR_AGY=<simulador>.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# 26/11 (el usuario: "me saltan muchas ventanas negras"): lanzado con pythonw (sin consola), CADA programa de consola que
# arranca el director (agy, powershell de los criterios, escaneres, tasklist) abria su propia ventana. Todo sin ventana.
SIN_VENTANA = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW


# v3.3: piezas de sistema (Windows / macOS / Linux) ----------------------------------------------------------------
WIN, MAC = os.name == "nt", sys.platform == "darwin"


def _vivo(pid) -> bool:
    if not pid:
        return False
    if not WIN:
        try:
            os.kill(int(pid), 0)
            return True
        except (OSError, ValueError):
            return False
    try:
        p = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, timeout=20,
                           creationflags=SIN_VENTANA)
        return str(pid) in p.stdout
    except (OSError, subprocess.TimeoutExpired):
        return False


def _matar_arbol(pid) -> None:
    """Para un proceso y sus hijos (el servidor de la app, uvicorn...)."""
    if WIN:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, creationflags=SIN_VENTANA)
        return
    import signal

    try:
        os.killpg(os.getpgid(int(pid)), signal.SIGTERM)
    except (OSError, ValueError):
        try:
            os.kill(int(pid), signal.SIGTERM)
        except (OSError, ValueError):
            pass


def _sonar(wav=None) -> None:
    """Un clip .wav (o un pitido si no hay) en los 3 sistemas, sin ventanas."""
    try:
        if WIN:
            import winsound

            if wav:
                winsound.PlaySound(str(wav), winsound.SND_FILENAME)
            else:
                for _ in range(3):
                    winsound.MessageBeep(winsound.MB_ICONASTERISK)
                    time.sleep(0.6)
            return
        if wav:
            for prog in (["afplay"] if MAC else ["paplay", "aplay"]):
                if shutil.which(prog):
                    subprocess.run([prog, str(wav)], capture_output=True, timeout=60)
                    return
        sys.stdout.write("\a")
        sys.stdout.flush()
    except Exception:
        pass


def _devtools_port_dirs() -> list:
    """Donde deja Antigravity su DevToolsActivePort en cada sistema (aviso en el chat por el puerto de depuracion)."""
    if WIN:
        base = Path(os.environ.get("APPDATA", ""))
    elif MAC:
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return [base / "Antigravity", base / "antigravity"]


def _python_txt() -> str:
    """El Python de Nova escrito para la terminal de este sistema (PowerShell necesita `&` delante de las comillas)."""
    return ("& " if WIN else "") + f'"{os.environ.get("NOVA_PYTHON") or sys.executable}"'


def _shell(cmd: str) -> list:
    """Una orden (criterio, arranque) en la terminal de cada sistema: PowerShell en Windows, bash en macOS/Linux."""
    return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd] if WIN else ["bash", "-lc", cmd]


# Lanzador de doble clic que deja la ultima fase
ARRANCADOR = "levantar.bat" if WIN else "levantar.command" if MAC else "levantar.sh"
SISTEMA = "PowerShell (Windows)" if WIN else f"bash ({'macOS' if MAC else 'Linux'})"

_run_original = subprocess.run


def _run_sin_ventana(*args, **kwargs):
    kwargs.setdefault("creationflags", SIN_VENTANA)
    return _run_original(*args, **kwargs)


subprocess.run = _run_sin_ventana

AQUI = Path(__file__).resolve().parent
CONFIG = AQUI / "director.json"
NOVA = Path.home() / ".gemini" / "antigravity"
SEGURIDAD = NOVA / "herramientas" / "seguridad" / "nova_seguridad.py"
IGNORAR = {".director", ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache",
           ".mypy_cache", "dist", "build", ".idea", ".vscode"}
EXT_TEXTO = {".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".kt", ".xml", ".json", ".md", ".txt", ".html", ".css",
             ".sql", ".yml", ".yaml", ".toml", ".cfg", ".ini", ".properties", ".gradle", ".sh", ".ps1", ".env.example"}
EXT_CODIGO = {".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".kt", ".html", ".css", ".sql", ".php", ".cs", ".go"}
CANDADO = threading.RLock()  # 22/12: reentrante, para leer-cambiar-guardar el estado de una vez


# ----------------------------------------------------------------------------------------------- utilidades
def cfg() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def log(proy: Path, texto: str) -> None:
    linea = f"[{time.strftime('%H:%M:%S')}] {texto}"
    print(linea, flush=True)
    with CANDADO, open(proy / ".director" / "director.log", "a", encoding="utf-8") as f:
        f.write(linea + "\n")


# Registros: los que diga nova_rutas.registros_dir; plan B: la carpeta local de siempre
try:
    sys.path.insert(0, str(Path.home() / ".gemini" / "antigravity" / "scripts"))
    import nova_rutas as _nova_rutas_reg

    REG_DIR = _nova_rutas_reg.registros_dir(crear=True)
except Exception:
    REG_DIR = Path.home() / ".gemini" / "antigravity" / "memory" / "registros"
if os.environ.get("DIRECTOR_REGISTROS"):  # pruebas: no ensuciar el registro que lee la revision semanal
    REG_DIR = Path(os.environ["DIRECTOR_REGISTROS"])
ERRORES = REG_DIR / "director_errores.jsonl"


def registrar_error(proy: Path, tipo: str, **datos) -> None:
    """26/11 noche (el usuario: "los errores deben ir apuntados para la revision semanal y cazar lo que falla"): un registro
    central de TODO lo que va mal en el director (viaja por Drive; lo resume nova_revisor.py seccion 9).
    tipo: fase_falla | cli_error | pausa | parado | inspeccion_sin_informe."""
    fila = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "proyecto": proy.name, "tipo": tipo}
    fila.update({k: (str(v)[:800] if isinstance(v, str) else v) for k, v in datos.items()})
    try:
        ERRORES.parent.mkdir(parents=True, exist_ok=True)
        with CANDADO, open(ERRORES, "a", encoding="utf-8") as f:
            f.write(json.dumps(fila, ensure_ascii=False) + "\n")
    except OSError:
        pass


def leer_estado(proy: Path) -> dict:
    try:
        return json.loads((proy / ".director" / "estado.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"llamadas": [], "fases": {}, "etapa": "nueva"}


def guardar_estado(proy: Path, e: dict) -> None:
    with CANDADO:
        (proy / ".director" / "estado.json").write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")
        try:  # el progreso, legible sin preguntar a nadie
            (proy / ".director" / "PROGRESO.md").write_text(
                progreso(proy, e) + f"\n\n(actualizado {time.strftime('%d/%m %H:%M')})\n", encoding="utf-8")
        except (OSError, KeyError, TypeError, ValueError):
            pass


def anotar(proy: Path, **cambios) -> None:
    """Cambia claves del estado sin pisar lo que otra fase en paralelo acaba de guardar."""
    with CANDADO:
        e = leer_estado(proy)
        e.update(cambios)
        guardar_estado(proy, e)


def anotar_fase(proy: Path, fid: str, **datos) -> None:
    with CANDADO:
        e = leer_estado(proy)
        e["fases"].setdefault(fid, {}).update(datos)
        guardar_estado(proy, e)


# (22/12): % por tramos: planos 10, obra 65 (a partes iguales por fase), inspeccion 15, auditoria 10
PASO_FINAL = {"obra_hecha": (75, "revisando el resultado"), "inspeccionada": (90, "pasando la auditoria final"),
              "auditada": (100, "")}


def progreso(proy: Path, e: dict | None = None, vivo: bool = True) -> str:
    """Donde va, cuanto lleva, que falta y si te toca a ti. Todo sale de estado.json: 0 tokens y sin registros."""
    e = e or leer_estado(proy)
    etapa, fases = e.get("etapa", "nueva"), e.get("fases") or {}
    hechas = [k for k, v in fases.items() if v.get("estado") == "hecha"]
    pct = 10 + round(65 * len(hechas) / len(fases)) if fases else 0
    if etapa in PASO_FINAL:
        pct = PASO_FINAL[etapa][0]
    nombre = lambda k: f"{k} {fases[k].get('titulo', '')}".strip()
    curso = [k for k, v in fases.items() if v.get("estado") == "en curso"]
    if etapa == "auditada":
        ahora = f"terminado · {e.get('auditoria', '')}".rstrip(" ·")
    elif etapa == "pausa":
        ahora = f"EN PAUSA, te toca a ti: {e.get('pausa', 'mira PAUSA.md')}"
    elif e.get("parado") or etapa == "obra_parada":
        ahora = f"PARADO: {e.get('parado') or 'una fase no sale'}"
    elif not vivo:
        ahora = "PARADO: el director no esta en marcha (seguir: lanzar --continuar)"
    elif etapa in PASO_FINAL:
        ahora = PASO_FINAL[etapa][1]
    elif curso:
        ahora = "construyendo " + " y ".join(
            f"{nombre(k)} (desde {fases[k].get('desde', '?')}, intento {fases[k].get('intento', 1)})" for k in curso)
    else:
        ahora = "empezando la obra" if fases else "pensando los planos"
    falta = [nombre(k) for k in fases if k not in hechas and k not in curso]
    if etapa != "auditada":
        falta += (["revision"] if etapa != "inspeccionada" else []) + ["auditoria final"]
    barra = "█" * (pct // 10) + "░" * (10 - pct // 10)
    return "\n".join([f"{proy.name}: {pct} % {barra}" + (f" · {len(hechas)} de {len(fases)} fases" if fases else ""),
                      f"Ahora: {ahora}"] + ([f"Falta: {', '.join(falta)}"] if falta else []))


def familia(slug: str) -> str:
    s = slug.lower()
    return "neon" if "neon" in s else "carbon" if "carbon" in s else "hydrogen"


def gasto(uso: dict) -> tuple[int, int, int]:
    """(nuevos, cache, salida) de lo que devuelva la CLI en 'usage', sin depender de los nombres exactos."""
    nuevos = cache = salida = 0
    for k, v in (uso or {}).items():
        if not isinstance(v, (int, float)):
            continue
        k = k.lower()
        if "cache" in k:
            cache += int(v)
        elif "total" in k:
            continue
        elif "output" in k or "thinking" in k or "candidates" in k or "completion" in k:
            salida += int(v)
        elif "input" in k or "prompt" in k:
            nuevos += int(v)
    return nuevos, cache, salida


def ponderado_total(e: dict) -> int:
    return int(sum(x.get("ponderado", 0) for x in e["llamadas"]))


# --------------------------------------------------------------------------------------- llamar a la CLI agy
def comando_agy(c: dict) -> list[str]:
    sim = os.environ.get("DIRECTOR_AGY")
    if sim:
        return [sys.executable, sim]
    agy = c.get("agy", "agy")
    if isinstance(agy, list):
        return list(agy)
    if not shutil.which(agy):  # el instalador avisa de que puede no estar en el PATH de esta consola
        exe = "agy.exe" if WIN else "agy"  # v3.3: macOS/Linux
        for p in (Path.home() / "agy" / "bin" / exe, Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / exe,
                  Path.home() / ".local" / "bin" / exe, Path("/opt/homebrew/bin") / exe, Path("/usr/local/bin") / exe):
            if p.exists():
                return [str(p)]
    return [agy]


def solo_edita(c: dict) -> bool:
    """22/12: con `--mode accept-edits` agy escribe archivos pero NO ejecuta comandos, y si lo intenta el turno se corta
    ahi, a medias y sin respuesta. Se enciende con DIRECTOR_MODO=accept-edits o en 'args_extra'; el director avisa en
    cada encargo y ejecuta el los comandos."""
    return os.environ.get("DIRECTOR_MODO") == "accept-edits" or "accept-edits" in c.get("args_extra", [])


SIN_COMANDOS = ("NO ejecutes NINGUN comando de terminal (aqui estan denegados y cortan tu turno a medias): escribe los "
                "archivos y termina; los comandos los ejecuta el director al acabar tu. ")


def llamar(proy: Path, rol: str, modelo_clave: str, paquete: Path, conversacion: str | None = None) -> dict:
    """Una llamada sin ventana. El prompt es corto: el paquete va en un archivo (la linea de comandos de Windows
    corta a ~32k caracteres). Devuelve {ok, respuesta, conversacion}."""
    c = cfg()
    slug = c["modelos"][modelo_clave]
    e = leer_estado(proy)
    if ponderado_total(e) > c["presupuesto_ponderado"]:
        raise SystemExit(f"[DIRECTOR] PRESUPUESTO agotado ({ponderado_total(e)} > {c['presupuesto_ponderado']}): "
                         "se para aqui. Sube 'presupuesto_ponderado' en director.json si el usuario lo aprueba.")
    prompt = (f"[NOVA DIRECTOR · {rol}] Lee ENTERO el paquete {paquete} y haz exactamente lo que pide. "
              "No abras el chat de nadie ni archivos que el paquete no necesite. Trabaja en esta carpeta."
              + (" " + SIN_COMANDOS if solo_edita(c) else ""))
    # 26/11 (probado): sin ventana la CLI solo confia en System32 -> el terminal da "acceso denegado" en el proyecto.
    # La carpeta del proyecto se marca confiable SOLO para esta llamada (--settings no se guarda).
    ajustes = json.dumps({"trustedWorkspaces": [str(proy)]})
    cmd = (comando_agy(c) + ["-p", prompt, "--model", slug, "--output-format", "json", "--settings", ajustes]
           + list(c.get("args_extra", [])))
    if solo_edita(c) and "accept-edits" not in cmd:
        cmd += ["--mode", "accept-edits"]
    if conversacion:
        cmd += ["--conversation", conversacion]
    t0 = time.time()
    log(proy, f"-> {rol} con {slug}{' (misma conversacion)' if conversacion else ''}")
    try:
        p = subprocess.run(cmd, cwd=proy, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=c["timeout_llamada_s"])
        salida, err, codigo = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired:
        salida, err, codigo = "", "timeout", -1
    except FileNotFoundError:
        raise SystemExit("[DIRECTOR] No encuentro la CLI 'agy'. Instalala (ver LEEME.md) o ajusta 'agy' en director.json.")
    try:
        r = json.loads(salida.strip().splitlines()[-1]) if salida.strip() else {}
    except (ValueError, IndexError):
        r = {"response": salida[-2000:]}
    nuevos, cache, sal = gasto(r.get("usage") or {})
    acum = {"nuevos": nuevos, "cache": cache, "salida": sal}
    # 26/11 (medido en la v3): al CONTINUAR una conversacion (--conversation) agy devuelve el uso ACUMULADO de toda
    # la conversacion, no el de esta llamada -> se resta lo ya contado de esa conversacion.
    if conversacion:
        previas = [x for x in leer_estado(proy)["llamadas"] if x.get("conversacion") == conversacion]
        if previas:
            ult = previas[-1].get("acum") or {k: previas[-1][k] for k in acum}
            nuevos, cache, sal = (max(0, acum[k] - ult.get(k, 0)) for k in ("nuevos", "cache", "salida"))
    real = nuevos + cache * 0.1 + sal
    fila = {"rol": rol, "modelo": slug, "segundos": round(time.time() - t0), "codigo": codigo,
            "estado": r.get("status"), "conversacion": r.get("conversation_id") or conversacion,
            "nuevos": nuevos, "cache": cache, "salida": sal, "acum": acum,
            "ponderado": int(real * cfg()["peso"].get(familia(slug), 1))}
    with CANDADO:  # 22/12: guardar DENTRO del candado (dos fases en paralelo se pisaban el estado)
        e = leer_estado(proy)
        e["llamadas"].append(fila)
        guardar_estado(proy, e)
    ok = codigo == 0 and str(r.get("status") or "ok").lower() not in ("error", "failed", "denied")
    if not ok:
        log(proy, f"   {rol}: la CLI devolvio codigo {codigo} / {r.get('status')} {err[-300:]}")
        registrar_error(proy, "cli_error", rol=rol, modelo=slug, codigo=codigo, estado=str(r.get("status")),
                        detalle=err[-300:])
    return {"ok": ok, "respuesta": str(r.get("response") or ""), "conversacion": fila["conversacion"]}


# ------------------------------------------------------------------------------------- foto y diff del proyecto
def archivos_texto(raiz: Path) -> dict[str, Path]:
    out = {}
    for p in raiz.rglob("*"):
        rel = p.relative_to(raiz)
        if any(parte in IGNORAR for parte in rel.parts) or not p.is_file():
            continue
        if p.name.lower() == "desktop.ini":  # 26/11: Google Drive lo pone en cada carpeta, en UTF-16 (bytes nulos)
            continue
        if (p.suffix.lower() in EXT_TEXTO or p.name in ("Dockerfile", "requirements.txt")) and p.stat().st_size < 400_000:
            with open(p, "rb") as fh:
                if b"\x00" in fh.read(8192):  # binario o UTF-16: agy rechaza un paquete con bytes nulos
                    continue
            out[str(rel)] = p
    return out


def git_excluir(proy: Path) -> None:
    """26/11 noche (D6, ramas del trabajo): si el proyecto es un repo git, `.director/` va a .git/info/exclude (local,
    no toca el .gitignore del repo) para que nunca se suba. El director nunca hace commit/push (regla de la ficha)."""
    # 22/12: un proyecto recien creado no tenia git y la suite de seguridad (REGLA CERO: solo codigo propio, con .git) no
    # escaneaba NADA. Solo si nace vacio y no cuelga de otro repo; sin commits. En uno que ya existe no se toca.
    if (not any((c / ".git").exists() for c in (proy, *proy.parents)) and shutil.which("git")
            and not any(p.suffix.lower() in EXT_CODIGO for p in archivos_texto(proy).values())):
        # 24/12: sin GIT_DIR y compania heredados: con ellos el init caia en el repo de otro (paso con el del arnes)
        limpio = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        subprocess.run(["git", "init", "-q", str(proy)], capture_output=True, env=limpio)
    ex = proy / ".git" / "info" / "exclude"
    if not (proy / ".git").is_dir():
        return
    try:
        texto = ex.read_text(encoding="utf-8") if ex.exists() else ""
        if ".director/" not in texto:
            ex.parent.mkdir(parents=True, exist_ok=True)
            ex.write_text(texto.rstrip("\n") + ("\n" if texto else "") + ".director/\n", encoding="utf-8")
    except OSError:
        pass


def ruta_foto(proy: Path, cual: str) -> Path:
    """22/12: las copias (foto_inicial, foto_prearreglo) van FUERA del proyecto: dentro, los escaneres las contaban como
    codigo y repetian cada aviso. Las de proyectos anteriores se siguen usando donde estaban."""
    vieja = proy / ".director" / cual
    clave = hashlib.sha1(str(proy).lower().encode("utf-8")).hexdigest()[:8]
    return vieja if vieja.exists() else NOVA / "temporal" / "director_fotos" / f"{proy.name}_{clave}" / cual


def foto(proy: Path) -> None:
    destino = ruta_foto(proy, "foto_inicial")
    if destino.exists():
        return
    for rel, p in archivos_texto(proy).items():
        (destino / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, destino / rel)
    destino.mkdir(parents=True, exist_ok=True)


def diff(proy: Path, base: Path, limite: int) -> str:
    ahora, antes = archivos_texto(proy), archivos_texto(base) if base.exists() else {}
    trozos = []
    for rel in sorted(set(ahora) | set(antes)):
        a = antes[rel].read_text(encoding="utf-8", errors="replace").splitlines() if rel in antes else []
        b = ahora[rel].read_text(encoding="utf-8", errors="replace").splitlines() if rel in ahora else []
        if a != b:
            trozos.append("\n".join(difflib.unified_diff(a, b, f"antes/{rel}", f"ahora/{rel}", lineterm="", n=2)))
    texto = "\n\n".join(trozos).replace("\x00", "")
    if len(texto) > limite:
        texto = texto[:limite] + f"\n\n[... diff cortado en {limite} caracteres: lee tu los archivos que falten]"
    return texto


# ------------------------------------------------------------------------------------------------ criterios
def con_navegador(cmd: str) -> str:
    """22/12: `--with pytest-playwright` a secas baja el Playwright mas nuevo, cuyo navegador no esta instalado: la fase falla
    y ningun modelo puede arreglarlo. Se fija la version del entorno de Nova, que si lo tiene (no se instala nada)."""
    if not re.search(r"--with[ =]['\"]?(pytest-)?playwright\b", cmd) or "playwright==" in cmd:
        return cmd
    try:
        from importlib.metadata import version
        return re.sub(r"(--with[ =]['\"]?(?:pytest-)?playwright\b)", f"--with playwright=={version('playwright')} \\1", cmd,
                      count=1)
    except Exception:
        return cmd


def comprobar(proy: Path, criterios: list[str]) -> tuple[bool, str]:
    """Los criterios los ejecuta el director (maquina = gratis). Devuelve (todo_ok, informe con los errores)."""
    informe, ok = [], True
    for original in criterios:
        # 22/12: `powershell -Command "Test-Path x"` escribe False pero sale con 0: el criterio daba SIEMPRE por bueno (el
        # vale de diseno no paraba nunca). Un Test-Path / Select-String suelto se convierte en codigo de salida.
        cmd = (f"if ({original}) {{ exit 0 }} else {{ exit 1 }}"
               if WIN and re.match(r"\s*\(?\s*(Test-Path|Select-String)\b[^;{}]*$", original, re.I) else original)
        cmd = con_navegador(cmd)
        try:
            p = subprocess.run(_shell(cmd), cwd=proy,
                               capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=cfg()["timeout_criterio_s"])
            bien, texto = p.returncode == 0, (p.stdout + p.stderr)
        except subprocess.TimeoutExpired:
            bien, texto = False, "TIMEOUT"
        ok &= bien
        informe.append(f"$ {original}\n-> {'OK' if bien else 'FALLA'}\n" + ("" if bien else texto[-3000:]))
    return ok, "\n".join(informe)


# ---------------------------------------------------------------------------------------------------- PLANOS
FORMATO_FASES = """{
  "ruta": "sin_ui | con_ui | web_negocio | clon | legacy",
  "tamano": "pequeno | mediano | grande",
  "arranque": "comando que levanta la app en 127.0.0.1:{puerto} (con {puerto} literal); vacio si no se abre en el navegador",
  "fases": [
    {"id": "F1", "titulo": "...", "objetivo": "que debe quedar hecho (2-4 lineas)",
     "herramienta": "obra | pausa",
     "skills": ["0-2 indices de la lista INDICES DE SKILLS que esta fase necesita, p. ej. index-security-deploy"],
     "instrucciones_nova": "solo en 'pausa': que debe hacer Nova con que herramienta y que tiene que quedar",
     "archivos": ["ruta/relativa.py", "..."],
     "depende_de": [],
     "criterios": ["comando (PowerShell en Windows, bash en macOS/Linux) que sale con codigo 0 si la fase esta bien"],
     "critica": false}
  ]
}"""
CATALOGO = AQUI / "catalogo.md"


def catalogo_texto() -> str:
    """El catalogo con las rutas de este equipo y, en macOS/Linux, sus ordenes en bash (esta escrito para PowerShell)."""
    t = CATALOGO.read_text(encoding="utf-8", errors="replace")
    t = t.replace("`<PY>` = `<PYTHON>`", f"`<PY>` = `{_python_txt()}`")
    t = t.replace("`$env:USERPROFILE\\.gemini\\antigravity\\herramientas`", f"`{NOVA / 'herramientas'}`")
    if WIN:
        return t
    t = re.sub(r"`[^`\n]+`", lambda m: m.group().replace("\\", "/"), t).replace("Test-Path ", "test -f ")
    return re.sub(r'`if \(\((<PY> .+?)\) -match "([^"]+)"\)[^`]*`', r"`\1 | grep -q '\2'`", t)


SKILLS = Path.home() / ".gemini" / "config" / "skills"
SKILL_AUDITORIA = NOVA / "almacen" / "skills" / "security-audit-cloudflare" / "SKILL.md"


def indices_skills() -> str:
    """26/11 noche (el usuario: "el full stack se beneficia de TODAS las skills: ciberseguridad, diseno, backend..."): los
    indices de skills de Nova (config\\skills\\index-*) con su descripcion, para que el arquitecto asigne a cada fase
    los que necesita y el director se los meta en el sobre."""
    lineas = []
    for p in sorted(SKILLS.glob("index-*/SKILL.md")):
        desc = ""
        for ln in p.read_text(encoding="utf-8", errors="replace").splitlines()[:12]:
            if ln.lower().startswith("description:"):
                desc = ln.split(":", 1)[1].strip().strip('"')[:160]
                break
        lineas.append(f"- `{p.parent.name}`: {desc}")
    return "\n".join(lineas)


class Pausa(Exception):
    """El director se para a proposito: preguntas para el usuario o una fase 'pausa' (diseno, vale...)."""


def pausar(proy: Path, titulo: str, texto: str) -> None:
    (proy / ".director" / "PAUSA.md").write_text(
        f"# EN PAUSA · {titulo}\n\n{texto}\n\nCuando este hecho: `{_python_txt()} \"{Path(__file__).resolve()}\" lanzar \"{proy}\" "
        "--continuar` (Nova) o `continuar` (a mano).\n", encoding="utf-8")
    anotar(proy, etapa="pausa", pausa=titulo)
    log(proy, f"PAUSA: {titulo}")
    registrar_error(proy, "pausa", titulo=titulo, detalle=texto[:600])
    raise Pausa(titulo)


def supuestos_texto(proy: Path) -> str:
    """Lo que el arquitecto decidio solo: va en el MISMO mensaje que las preguntas y en el resumen (el usuario no lo veia)."""
    try:
        sup = json.loads((proy / ".director" / "preguntas.json").read_text(encoding="utf-8")).get("supuestos") or []
    except (OSError, ValueError, AttributeError):
        return ""
    return "\n\nLo demas lo he decidido yo (corrigeme si algo no encaja):\n" + "\n".join(f"- {x}" for x in sup) if sup else ""


def existente_texto(proy: Path, codigo: dict[str, Path]) -> str:
    """22/12: si la radiografia no salia, el paquete decia "Nuevo, no hay codigo" y el arquitecto preguntaba donde estaba."""
    lista = [f"- `{rel}` ({p.stat().st_size // 1024 + 1} KB)" for rel, p in sorted(codigo.items())]
    return (f"## Proyecto YA EXISTENTE: el codigo esta en `{proy}`\n\nRuta `legacy`. Aqui SI puedes leer los archivos que el "
            "cambio toque (y solo esos). Conserva su estilo, sus tests y sus datos: fases pequenas, y si cambia la base de "
            "datos, que actualice la que ya hay sin perder nada. No preguntes lo que se ve en el codigo.\n\n"
            + "\n".join(lista[:120]) + (f"\n- ... y {len(lista) - 120} mas" if len(lista) > 120 else "") + "\n")


def radiografiar(proy: Path) -> tuple[Path | None, str]:
    """ (RADIOGRAFIA.md, motivo si no salio). El indice es local (0 tokens)."""
    rx = NOVA / "herramientas" / "codebase_memory" / "radiografia.py"
    if os.environ.get("DIRECTOR_SIN_ESCANERES") or not rx.exists():
        return None, "desactivada o no instalada"
    try:
        for intento in (1, 2, 3):  # 22/12 (uso real): el indice aborta si la nube (Drive, OneDrive...) toca los archivos o no cierra a tiempo
            p = subprocess.run([os.environ.get("NOVA_PYTHON") or sys.executable, str(rx), "analizar", str(proy)],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
            if "Listo en" in p.stdout or intento == 3:
                break
            time.sleep(6)
    except (OSError, subprocess.TimeoutExpired) as ex:
        return None, str(ex)[:200]
    ruta = next((ln.split(" s: ", 1)[1].strip() for ln in p.stdout.splitlines() if ln.startswith("Listo en")), "")
    return (Path(ruta), "") if ruta and Path(ruta).exists() else (None, " ".join((p.stdout + p.stderr).split())[-300:])


def planos(proy: Path, idea: Path, radiografia: Path | None) -> None:
    """v4 (26/11): ESPECIFICAR + PLANOS en una llamada. Con el CATALOGO de herramientas elige la ruta (con/sin UI...),
    escribe spec.md con criterios de aceptacion y, si falta un dato que cambia el diseno, PREGUNTA en vez de suponer
    (la especificacion floja es ~40 % de los fallos de sistemas multiagente: MAST, Berkeley 2025)."""
    d = proy / ".director"
    d.mkdir(exist_ok=True)
    foto(proy)
    codigo = {rel: p for rel, p in archivos_texto(proy).items() if p.suffix.lower() in EXT_CODIGO}
    if not radiografia:  # si ya habia un proyecto de verdad, el arquitecto entra con su radiografia
        if len(codigo) >= 8:
            radiografia, motivo = radiografiar(proy)
            log(proy, f"RADIOGRAFIA del proyecto existente: {radiografia or 'no salio: ' + motivo}")
    respuestas = d / "respuestas.md"
    (d / "fases.json").unlink(missing_ok=True)
    paquete = d / "paquete_planos.md"
    paquete.write_text(
        "# PAQUETE · ESPECIFICAR Y PLANOS (eres el ARQUITECTO: entras, decides y te vas)\n\n"
        "## Que tienes que hacer\n"
        f"1. Escribe `{d / 'spec.md'}` (maximo 60 lineas): objetivo, usuarios y roles, la RUTA elegida del catalogo y "
        "por que, requisitos numerados R1..Rn cada uno con su criterio 'CUANDO ..., EL SISTEMA DEBE ...', pantallas o "
        "endpoints, datos, y 'Fuera de alcance'.\n"
        f"2. Escribe `{d / 'preguntas.json'}`: {{\"bloqueantes\": [\"...\"], \"supuestos\": [\"lo que decidiste tu y por que\"]}}. "
        "Bloqueante = un dato que cambia el diseno y no esta en el enunciado ni en las respuestas (no preguntes "
        "gustos ni lo que puedas decidir con sentido comun).\n"
        "3. SOLO si no hay bloqueantes:\n"
        f"   a. `{d / 'arquitectura.md'}` (maximo 60 lineas): modulos, capas, datos, seguridad (de donde salen las claves, "
        "como se guardan contrasenas y dinero), riesgos. Si hay back y front: el CONTRATO (endpoints con entrada/salida) "
        "para que puedan ir en paralelo.\n"
        f"   b. `{d / 'fases.json'}` con EXACTAMENTE este formato:\n```json\n{FORMATO_FASES}\n```\n"
        "Reglas de las fases:\n"
        "- Sigue las cajas de la RUTA del catalogo. Tamano segun la tabla del catalogo: PEQUENO -> 1-2 fases y sin "
        "pausas; mediano 2-3; grande 3-5; nunca >6. "
        "Cada fase de tamano MEDIO que un modelo rapido (Hydrogen) pueda hacer sin alucinar.\n"
        "- `herramienta: pausa` para lo que necesita al usuario o una herramienta interactiva (estudio web, clonador): "
        "el director se para y Nova lo hace con `instrucciones_nova`; sus `criterios` comprueban que quedo hecho.\n"
        "- Se breve: decide y escribe, sin explorar el disco ni ejecutar nada.\n"
        "- `archivos`: los que la fase CREA o MODIFICA. Dos fases que tocan el mismo archivo NO pueden ir en paralelo: "
        "ponlas en `depende_de`.\n"
        "- `criterios`: comandos que comprueban SOLO lo de esa fase y lo anterior (py_compile, tests de ESA parte con "
        "-k o su archivo, compilar). NUNCA tests de fases futuras: fallarian por fuerza. La ultima fase pasa TODO.\n"
        f"- Los `criterios` y `arranque` se ejecutan en {SISTEMA}: escribelos con esa sintaxis.\n"
        "- Proyecto en una carpeta sincronizada (Google Drive, OneDrive, iCloud) y Python: "
        "`uv run --with-requirements requirements.txt <comando>` (nada de .venv dentro de esa carpeta).\n"
        "- `critica: true` si toca autenticacion, claves, permisos, cobros, o datos personales accesibles desde fuera del "
        "equipo. Nombres y telefonos en una app local sin cuentas NO la hacen critica (la revision cara vale 3 veces mas).\n"
        "- App con pantallas: rellena `arranque` y haz que guarde sus datos en la carpeta de la variable de entorno "
        "APP_DATOS (por defecto `datos/` del proyecto), para poder probarla sin tocar los datos reales. La ultima fase deja "
        f"`{ARRANCADOR}` (copia los datos a `datos/copias/` con la fecha y deja las 14 ultimas, arranca y abre el navegador con "
        "doble clic), `.gitignore` (con `datos/`) y un README.md de 15 "
        "lineas para quien la va a usar.\n"
        "- Dependencias con version exacta (`==`).\n"
        "- Ningun archivo de pantalla de mas de 150 lineas: reparte desde ya css/js en modulos y ponlos TODOS en `archivos`.\n"
        "- NO escribas codigo ni toques nada fuera de .director. No leas otros archivos salvo los de este paquete "
        "y, si existen, los tests del proyecto (sin modificarlos).\n\n"
        f"## CATALOGO DE HERRAMIENTAS Y RUTAS\n\n{catalogo_texto()}\n\n"
        "## INDICES DE SKILLS DE NOVA (asigna a cada fase en `skills` los 0-2 que necesite: auth/permisos/claves -> "
        "seguridad; pantallas -> ui-frontend; BD/API -> backend-db; Android -> mobile; 3D/animacion -> motion-3d...)\n\n"
        f"{indices_skills()}\n\n"
        f"## Idea / enunciado\n\n{idea.read_text(encoding='utf-8', errors='replace')}\n\n"
        + (f"## RESPUESTAS DEL USUARIO A TUS PREGUNTAS\n\n{respuestas.read_text(encoding='utf-8', errors='replace')}\n\n"
           if respuestas.exists() else "")
        + (f"## Radiografia del proyecto existente\n\n{radiografia.read_text(encoding='utf-8', errors='replace')}\n"
           if radiografia else "")
        + (existente_texto(proy, codigo) if codigo else "## Proyecto\n\nNuevo (no hay codigo previo).\n"),
        encoding="utf-8")
    log(proy, "ESPECIFICAR + PLANOS")
    r = llamar(proy, "PLANOS", "planos", paquete)
    try:
        bloqueantes = json.loads((d / "preguntas.json").read_text(encoding="utf-8")).get("bloqueantes") or []
    except (OSError, ValueError):
        bloqueantes = []
    if bloqueantes and not (d / "fases.json").exists():
        pausar(proy, "preguntas para el usuario", "Antes de disenar falta saber:\n" + "\n".join(
            f"{i}. {q}" for i, q in enumerate(bloqueantes, 1)) + supuestos_texto(proy) + f"\n\nNova: preguntaselas al usuario y escribe sus "
            f"respuestas (numeradas) en `{respuestas}`.")
    fases = validar_fases(proy)
    if not r["ok"] or not fases:
        raise SystemExit("[DIRECTOR] Los planos no salieron bien (mira .director\\director.log). Se para aqui.")
    e = leer_estado(proy)
    e["etapa"] = "planos"
    plan = json.loads((d / "fases.json").read_text(encoding="utf-8"))
    e["ruta"], e["tamano"], e["arranque"] = plan.get("ruta", "?"), plan.get("tamano", ""), plan.get("arranque", "")
    e["fases"] = {f["id"]: {"estado": "pendiente", "titulo": f.get("titulo", "")} for f in fases}
    guardar_estado(proy, e)
    log(proy, f"PLANOS OK: ruta {e['ruta']} · {len(fases)} fases ({sum(f.get('critica', False) for f in fases)} "
              f"criticas, {sum(f.get('herramienta') == 'pausa' for f in fases)} pausas)")


def validar_fases(proy: Path) -> list[dict]:
    try:
        fases = json.loads((proy / ".director" / "fases.json").read_text(encoding="utf-8"))["fases"]
        ids = {f["id"] for f in fases}
        for f in fases:
            assert f["id"] and f["objetivo"] and isinstance(f["archivos"], list) and f["criterios"]
            assert all(x in ids for x in f.get("depende_de", []))
        return fases
    except (OSError, ValueError, KeyError, AssertionError, TypeError) as ex:
        log(proy, f"fases.json no valido: {ex!r}")
        return []


# ------------------------------------------------------------------------------------------------------ OBRA
def lecturas_del_arnes(proy: Path, f: dict) -> str:
    """26/11 noche (el usuario: "te pasas por los huevos el arnes que tu mismo armaste"): la ficha de obra NO llevaba los kits
    de Nova ni sus skills ni referencias -> Hydrogen disenaba a ciegas. Ahora, como Nova con sus carriles: segun los
    archivos de la fase, el kit de su carril (nova_carriles.por_ruta) + en front el indice de diseno, los tokens del
    estudio y las IMAGENES de referencia del proyecto (diseno\\referencias\\: Mobbin, capturas del clonador...)."""
    kits: list[str] = []
    try:
        sys.path.insert(0, str(Path.home() / ".gemini" / "nova_core"))
        import nova_carriles
        for a in f.get("archivos", []):
            for c in nova_carriles.por_ruta(str(proy / a)):
                k = str(nova_carriles.kit(c))
                if k not in kits and Path(k).exists():
                    kits.append(k)
    except Exception:
        pass
    for s in f.get("skills") or []:  # los indices que el arquitecto asigno a esta fase
        p = SKILLS / str(s).strip() / "SKILL.md"
        if p.exists() and str(p) not in kits:
            kits.append(str(p))
    carriles_dir = NOVA / "herramientas" / "carriles"
    por_ext = {".html": "carril_web.md", ".css": "carril_web.md", ".js": "carril_web.md", ".jsx": "carril_web.md",
               ".tsx": "carril_web.md", ".vue": "carril_web.md", ".py": "carril_backend.md", ".sql": "carril_backend.md",
               ".java": str(Path.home() / ".gemini" / "config" / "skills" / "index-java" / "SKILL.md"),
               ".kt": str(Path.home() / ".gemini" / "config" / "skills" / "index-mobile-dev" / "SKILL.md")}
    for a in f.get("archivos", []):
        k = por_ext.get(Path(a).suffix.lower())
        if k:
            k = str(carriles_dir / k) if not Path(k).is_absolute() else k
            if k not in kits and Path(k).exists():
                kits.append(k)
    panel = any(re.search(r"dashboard|panel|admin|\bapps?\b|gestion|mostrador|api\b", str(f.get(k, "")), re.I)
                for k in ("titulo", "objetivo")) or bool(leer_estado(proy).get("arranque"))
    guia_paneles = NOVA / "herramientas" / "diseno" / "GUIA_PANELES.md"
    if panel and guia_paneles.exists():  # 22/12: el carril web manda montar el ESTUDIO de una web de marketing; una app no
        kits = [str(guia_paneles) if Path(k).name == "carril_web.md" else k for k in kits]
        kits = list(dict.fromkeys(kits))
    front = any(Path(a).suffix.lower() in (".html", ".css", ".js", ".jsx", ".tsx", ".vue") for a in f.get("archivos", []))
    extra: list[str] = []
    if front:
        ui = Path.home() / ".gemini" / "config" / "skills" / "index-ui-frontend" / "SKILL.md"
        if ui.exists() and str(ui) not in kits:
            kits.append(str(ui))
        tokens = proy / "estudio" / "estilos" / "00_tokens.css"
        if tokens.exists():
            extra.append(f"- Tokens del estudio (usa SOLO estas variables): `{tokens}`")
        refs = sorted((proy / "diseno" / "referencias").glob("*.png"))[:4] if (proy / "diseno").exists() else []
        if refs:
            extra.append("- REFERENCIAS REALES (miralas con read_file ANTES de componer; copia su composicion y densidad, "
                         "no su contenido): " + ", ".join(f"`{r}`" for r in refs))
        adn = proy / "diseno" / "adn.json"
        if adn.exists():
            extra.append(f"- ADN de diseno (paleta 60-30-10, 2 fuentes, efecto firma, estilo de foto; NO lo cambies): `{adn}`"
                         + (f" y sus variables `{proy / 'diseno' / 'tokens.css'}`" if (proy / "diseno" / "tokens.css").exists() else ""))
        dis = NOVA / "herramientas" / "diseno"  # 28/11 cerebro de diseno: las prohibiciones salen de reglas.json (una fuente)
        reglas = next((p for p in (dis / "datos" / "reglas.json", NOVA / "almacen" / "diseno" / "reglas.json") if p.exists()), None)
        try:
            chequeos = json.loads(reglas.read_text(encoding="utf-8"))["chequeos"] if reglas else []
        except (OSError, ValueError, KeyError):
            chequeos = []
        perfil = "panel" if panel else "web"
        if chequeos:
            extra.append(f"- PROHIBIDO (lo comprueba {dis / 'detector_ia.py'} --perfil {perfil}; lo pasa la inspeccion): "
                         + "; ".join(f"{c['nombre']} -> {c['arreglo']}" for c in chequeos
                                     if c.get("nivel") == "falla" and c.get("perfil") in ("comun", perfil)))
        else:
            extra.append("- NADA de lo generico de IA: eyebrow en mayusculas sobre el titulo, badge encima del H1, 3 tarjetas "
                         "identicas con icono, pasos 1-2-3, franjas de cifras, degradados, brillos, glass, logo de iniciales, "
                         "copy de marketing ('sin friccion', 'siguiente nivel') en pantallas de trabajo.")
        extra.append("- Una app de uso diario ensena DATOS y ACCIONES, no un discurso."
                     + (f" Base de panel moderna (copiala y cambia tokens y datos): `{dis / 'datos' / 'paneles' / 'panel_base.html'}`" if panel else ""))
    if not kits and not extra:
        return ""
    return ("## Antes de escribir: lee en UNA llamada en paralelo (es lo esencial de tus skills de este tema)\n"
            + "\n".join(f"- `{k}`" for k in kits) + ("\n" if kits else "") + "\n".join(extra) + "\n\n")


def ficha(proy: Path, f: dict, extra: str = "") -> Path:
    d = proy / ".director" / "fases"
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{f['id']}{'_arreglo' if extra else ''}.md"
    p.write_text(
        f"# FICHA DE OBRA · {f['id']} · {f['titulo']}\n\n"
        f"Arquitectura (leela si necesitas contexto): `{proy / '.director' / 'arquitectura.md'}`\n\n"
        f"## Objetivo\n{f['objetivo']}\n\n"
        + lecturas_del_arnes(proy, f)
        + "## Archivos que creas o modificas (solo estos)\n" + "\n".join(f"- `{a}`" for a in f["archivos"]) + "\n\n"
        "## Cuando acabes, esto tiene que salir con codigo 0 (lo comprueba el director"
        + (")" if solo_edita(cfg()) else ", pruebalo tu antes)") + "\n"
        + "\n".join(f"- `{c}`" for c in f["criterios"]) + "\n\n"
        "## Reglas\n- Cambios por fragmentos (edit_file) en archivos que ya existen; no reescribas archivos enteros.\n"
        "- No modifiques tests ni archivos de otras fases. No pidas confirmacion: haz la fase entera.\n"
        "- Nunca claves/contrasenas con valor por defecto en el codigo; dinero con Decimal.\n"
        "- Archivos de web (.html/.css/.js): MAXIMO 150 lineas cada uno (el hook frena los mas grandes): parte en "
        "modulos desde el principio (p. ej. js/api.js, js/vistas_cliente.js, css/base.css, css/componentes.css).\n"
        "- Herramientas de Nova (estudio web, revisar.py...): `" + _python_txt() + " \"<script>\" ...` (python a secas NO "
        "funciona aqui). El codigo del proyecto: `uv run --with-requirements requirements.txt ...`.\n"
        "- Git: NUNCA commit, push, checkout, reset ni clean (eso lo decide el usuario).\n"
        "- Si el hook te frena algo que de verdad necesitas, NO lo esquives: dilo en tu respuesta final (que y por que).\n"
        + (f"\n## LO QUE FALLO EN EL INTENTO ANTERIOR (arreglalo)\n```\n{extra}\n```\n" if extra else ""),
        encoding="utf-8")
    return p


def hacer_fase(proy: Path, f: dict, conv: str | None = None) -> tuple[bool, str | None]:
    """v3 (26/11): `conv` = conversacion de Hydrogen que ya hizo fases anteriores de esta misma linea -> la fase
    entra en ella y reaprovecha la cache (en la v2 cada fase nueva pagaba ~50k de entrada). Devuelve (ok, conv)."""
    c = cfg()
    errores = ""
    desde = time.strftime("%Y-%m-%d %H:%M:%S")
    convs: list[str] = []
    if leer_estado(proy)["fases"].get(f["id"], {}).get("intento"):  # se retoma tras un corte o un arreglo a mano
        ok, errores = comprobar(proy, f["criterios"])
        if ok:
            log(proy, f"   {f['id']}: ya pasa sus criterios (se retoma sin gastar)")
            return True, conv
    # escalera: Hydrogen (intentos_obra, todos en su conversacion = cache) -> Neon -> Carbon (conversaciones nuevas)
    pasos = [("obra", True)] * c["intentos_obra"] + [("arreglo", False), ("arreglo_2", False)]
    for i, (clave, misma_conv) in enumerate(pasos):
        if clave != "obra" and (frenos := frenos_hook(convs, desde)):
            # 26/11 noche (D2c): si Hydrogen fallo y el HOOK le freno algo, Neon/Carbon chocarian con el mismo freno:
            # se PAUSA y el usuario decide (el "dale seguir" por proyecto: .director\permisos.json)
            pausar(proy, f"{f['id']} · el hook freno algo que la fase necesita", texto_frenos(proy, f, frenos))
        anotar_fase(proy, f["id"], estado="en curso", titulo=f.get("titulo", ""), intento=i + 1,
                    desde=time.strftime("%H:%M"))
        paquete = ficha(proy, f, errores)
        r = llamar(proy, f"OBRA {f['id']} intento {i + 1}", clave, paquete, conv if misma_conv else None)
        if clave == "obra":
            conv = r["conversacion"]
        if r["conversacion"]:
            convs.append(r["conversacion"])
        ok, errores = comprobar(proy, f["criterios"])
        log(proy, f"   {f['id']} intento {i + 1} ({c['modelos'][clave]}): {'OK' if ok else 'FALLA criterios'}")
        if ok:
            return True, conv
        registrar_error(proy, "fase_falla", fase=f["id"], titulo=f["titulo"], intento=i + 1,
                        modelo=c["modelos"][clave], error=errores[-600:])
    return False, conv


TELEMETRIA = Path(os.environ.get("DIRECTOR_TELEMETRIA") or REG_DIR / "telemetria_hooks.jsonl")


def frenos_hook(convs: list[str], desde: str) -> list[dict]:
    """Frenos del hook (deny / force_ask) en estas conversaciones desde `desde` (la telemetria guarda conv[:8])."""
    cortos = {c[:8] for c in convs if c}
    if not cortos or not TELEMETRIA.exists():
        return []
    salida = []
    try:
        with open(TELEMETRIA, "rb") as fh:
            fh.seek(max(0, TELEMETRIA.stat().st_size - 3_000_000))
            for linea in fh.read().decode("utf-8", errors="replace").splitlines():
                try:
                    x = json.loads(linea)
                except ValueError:
                    continue
                if (x.get("conv") in cortos and str(x.get("t", "")) >= desde
                        and x.get("decision") in ("deny", "force_ask")):
                    salida.append(x)
    except OSError:
        return []
    return salida


def texto_frenos(proy: Path, f: dict, frenos: list[dict]) -> str:
    vistos, lineas = set(), []
    for x in frenos:
        que = (x.get("comando") or x.get("ruta") or "")[:160]
        if que in vistos:
            continue
        vistos.add(que)
        lineas.append(f"- `{que}` -> {str(x.get('motivo', ''))[:200]}")
    return (f"La fase {f['id']} ({f['titulo']}) no pasa sus criterios y en sus conversaciones el hook de Nova freno:\n\n"
            + "\n".join(lineas[:8]) + "\n\n## Para Nova\nExplicale al usuario QUE se freno y POR QUE (en palabras "
            "sencillas). Si dice que lo permite, anade a `" + str(proy / ".director" / "permisos.json") + "`:\n"
            '`{"permitir": [{"patron": "<regex que casa con ese comando o ruta>", "motivo": "<lo que dijo el usuario>"}]}`\n'
            "(solo para este proyecto; nunca vale para claves, cofre ni la zona blindada) y lanza con --continuar. "
            "Si no lo permite, dile que la fase necesita otro enfoque y espera su decision.")


def obra(proy: Path) -> None:
    c = cfg()
    fases = {f["id"]: f for f in validar_fases(proy)}
    if not fases:
        raise SystemExit("[DIRECTOR] No hay fases.json valido: ejecuta antes 'planos'.")
    foto(proy)
    e = leer_estado(proy)
    hechas = {k for k, v in e["fases"].items() if v.get("estado") == "hecha"}
    en_marcha: dict = {}
    # v3: conversaciones de Hydrogen LIBRES {conv: {"fases": n, "ultima": id}} para encadenar fases seguidas
    libres: dict[str, dict] = {}
    max_fases = c.get("max_fases_por_conversacion", 4)

    def elegir_conv(f: dict) -> str | None:
        candidatas = [(cid, v) for cid, v in libres.items() if v["fases"] < max_fases]
        if not candidatas:
            return None
        # mejor la que acaba de hacer una fase de la que esta depende (tiene ese codigo en su contexto)
        candidatas.sort(key=lambda x: (x[1]["ultima"] not in f.get("depende_de", []), -x[1]["fases"]))
        cid = candidatas[0][0]
        info = libres.pop(cid)
        usadas[cid] = info
        return cid

    usadas: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=c["max_paralelo"]) as pool:
        while len(hechas) < len(fases):
            ocupados = {a for fid in en_marcha for a in fases[fid]["archivos"]}
            listas = [f for fid, f in fases.items() if fid not in hechas and fid not in en_marcha
                      and all(d in hechas for d in f.get("depende_de", []))
                      and not (set(f["archivos"]) & ocupados)]
            espera = None  # v4: fase 'pausa' lista (diseno, vale del usuario...) que aun no esta hecha
            resuelta = False
            for f in [x for x in listas if x.get("herramienta") == "pausa"]:
                listas.remove(f)
                ok_p, _ = comprobar(proy, f["criterios"])
                if ok_p:  # Nova/el usuario ya lo hicieron
                    log(proy, f"PAUSA {f['id']} ya resuelta (criterios OK)")
                    hechas.add(f["id"])
                    anotar_fase(proy, f["id"], estado="hecha")
                    resuelta = True
                else:
                    espera = espera or f
            if resuelta:  # hay fases que dependian de esa pausa: recalcular cuales estan listas
                continue
            for f in listas[: c["max_paralelo"] - len(en_marcha)]:
                conv = elegir_conv(f)
                log(proy, f"OBRA {f['id']}: {f['titulo']}" + (f" (sigue en la conversacion {conv[:8]})" if conv else ""))
                en_marcha[f["id"]] = pool.submit(hacer_fase, proy, f, conv)
                ocupados |= set(f["archivos"])
            if not en_marcha:
                if len(hechas) == len(fases):
                    break
                if espera:  # todo lo que se podia hacer sin el usuario esta hecho
                    anotar_fase(proy, espera["id"], estado="esperando")
                    pausar(proy, f"{espera['id']} · {espera['titulo']}",
                           f"{espera['objetivo']}\n\n## Para Nova\n{espera.get('instrucciones_nova', '')}\n\n"
                           "## Se da por hecha cuando esto sale bien\n" + "\n".join(f"- `{x}`" for x in espera["criterios"]))
                raise SystemExit("[DIRECTOR] Fases bloqueadas (dependencias imposibles). Revisa fases.json.")
            time.sleep(1)
            for fid, fut in list(en_marcha.items()):
                if fut.done():
                    del en_marcha[fid]
                    ok_fase, conv_fase = fut.result()
                    if conv_fase:  # la conversacion queda libre para la siguiente fase de su linea
                        previa = usadas.pop(conv_fase, {"fases": 0})
                        libres[conv_fase] = {"fases": previa["fases"] + 1, "ultima": fid}
                    if ok_fase:
                        hechas.add(fid)
                        anotar_fase(proy, fid, estado="hecha")
                    else:
                        anotar_fase(proy, fid, estado="fallida")
                        anotar(proy, etapa="obra_parada")
                        raise SystemExit(f"[DIRECTOR] La fase {fid} falla tras Hydrogen, Neon y Carbon. Se para: "
                                         f"mira .director\\fases\\{fid}_arreglo.md (ultimo error). Decide el usuario (o pide ayuda a otro modelo).")
    anotar(proy, etapa="obra_hecha")
    log(proy, "OBRA terminada: todas las fases pasan sus criterios")


# ------------------------------------------------------------------------------------------------ INSPECCION
FORMATO_HALLAZGOS = """{"hallazgos": [{"id": "H1", "gravedad": "critica|alta|media|baja", "archivo": "ruta",
  "linea": 0, "problema": "que pasa y como se explota", "arreglo": "cambio minimo",
  "contradice_enunciado": false}],
 "descartados": {"C001": "por que no es un problema real (los candidatos C... de los escaneres que descartes)"},
 "zonas_criticas": ["ruta/de/archivo.py"],
 "veredicto": "apto | apto con avisos | no apto"}"""
REGLAS_INSPECTOR = (
    "REGLAS DE GASTO: todo lo que necesitas esta en este paquete. NO ejecutes comandos ni pruebas. Lee como MAXIMO {n} "
    "archivos del proyecto, y solo si el paquete no basta. Escribe los dos archivos de salida y termina.\n"
    "`contradice_enunciado: true` si arreglarlo obliga a cambiar lo que pide el enunciado o sus tests (p. ej. un "
    "registro publico que el enunciado manda abierto): se avisa al usuario, no se arregla solo.\n")


def escaneres(proy: Path) -> str:
    if os.environ.get("DIRECTOR_SIN_ESCANERES"):
        return "(escaneres desactivados para esta prueba)"
    if not SEGURIDAD.exists():
        return "(nova_seguridad.py no esta: sin escaneres)"
    try:
        p = subprocess.run([os.environ.get("NOVA_PYTHON") or sys.executable, str(SEGURIDAD), str(proy)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        ruta = next((ln.split("paquete:")[-1].strip() for ln in p.stdout.splitlines() if "paquete:" in ln), "")
        if ruta:
            anotar(proy, escaneo=str(Path(ruta).with_name("candidatos.json")))  # para casar los descartes en la auditoria
        return Path(ruta).read_text(encoding="utf-8")[:20000] if ruta else p.stdout[-3000:]
    except (OSError, subprocess.TimeoutExpired) as ex:
        return f"(escaneres fallaron: {ex})"


def visual(proy: Path) -> str:
    """Ruta con_ui (o una web con index.html): revision visual local (0 tokens) para el inspector y la auditoria."""
    if (os.environ.get("DIRECTOR_SIN_ESCANERES")
            or leer_estado(proy).get("ruta") != "con_ui" and not (proy / "index.html").exists()):
        return ""
    rv = NOVA / "herramientas" / "revision_visual" / "revisar.py"
    if not rv.exists():
        return "## Revision visual\n\n(revisar.py no esta)\n\n"
    servidor, objetivo = arrancar_app(proy)  # 26/11 noche (D5): si la app SIRVE su web (FastAPI), revisar la URL
    try:
        p = subprocess.run([os.environ.get("NOVA_PYTHON") or sys.executable, str(rv), objetivo]
                           + ([] if objetivo.startswith("http") else ["--todas"]),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        informe = next((ln.split("Informe:")[-1].strip() for ln in p.stdout.splitlines() if "Informe:" in ln), "")
        texto = Path(informe).read_text(encoding="utf-8")[:12000] if informe else p.stdout[-3000:]
        det = NOVA / "herramientas" / "diseno" / "detector_ia.py"  # 28/11: juez de "cara de IA" (webs y paneles)
        pagina = objetivo if objetivo.startswith("http") else next(
            (str(x) for x in (proy / "index.html", proy / "static" / "index.html", proy / "public" / "index.html") if x.exists()), "")
        if det.exists() and pagina:
            pd = subprocess.run([os.environ.get("NOVA_PYTHON") or sys.executable, str(det), pagina, "--perfil", "auto"],
                                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
            texto += "\n\n### Detector de cara de IA (FALLAS = criterio no cumplido)\n" + pd.stdout[-4000:]
    except (OSError, subprocess.TimeoutExpired) as ex:
        texto = f"(fallo: {ex})"
    finally:
        if servidor:
            _matar_arbol(servidor.pid)
    return f"## Revision visual (capturas PC y movil, automatica; {objetivo})\n\n{texto}\n\n"


def arrancar_app(proy: Path):
    """Si el proyecto es una app Python que sirve su web (app/main.py con FastAPI), la arranca con uvicorn en un puerto
    libre y devuelve (proceso, url). Si no, (None, carpeta). La primera version miraba la carpeta y salian '0 paginas'."""
    import socket
    import urllib.error
    import urllib.request
    main_py = proy / "app" / "main.py"
    arranque = str(leer_estado(proy).get("arranque") or "")
    if "{puerto}" not in arranque and (not main_py.exists() or "FastAPI" not in main_py.read_text(encoding="utf-8", errors="replace")):
        return None, str(proy)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    tmp = proy / ".director" / "visual.db"
    cmd = ["uv", "run", "--with-requirements", "requirements.txt", "python", "-c",
           f"import uvicorn, app.main as m; uvicorn.run(m.crear_app(r'{tmp}') if hasattr(m, 'crear_app') else m.app, host='127.0.0.1', "
           f"port={puerto}, log_level='warning')"]
    datos = proy / ".director" / "datos_prueba"  # nunca los datos reales
    datos.mkdir(parents=True, exist_ok=True)
    if "{puerto}" in arranque:  # 22/12: lo dice el plan (antes solo valia una FastAPI con crear_app)
        cmd = _shell(arranque.replace("{puerto}", str(puerto)))
    try:
        srv = subprocess.Popen(cmd, cwd=proy, env={**os.environ, "APP_DATOS": str(datos)}, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL,
                               **({"creationflags": SIN_VENTANA} if WIN else {"start_new_session": True}))
    except OSError:
        return None, str(proy)
    url = f"http://127.0.0.1:{puerto}/"
    for _ in range(90):
        try:
            with urllib.request.urlopen(url, timeout=2):
                return srv, url
        except urllib.error.HTTPError:  # responde aunque sea con error: esta viva
            return srv, url
        except Exception:
            if srv.poll() is not None:  # 22/12: ya se ha caido; antes esperaba 90 s a un muerto
                return None, str(proy)
            time.sleep(1)
    _matar_arbol(srv.pid)
    return None, str(proy)


def inspeccion(proy: Path) -> None:
    c = cfg()
    d = proy / ".director"
    fases = validar_fases(proy)
    todos = list(dict.fromkeys(x for f in fases for x in f["criterios"]))
    log(proy, "INSPECCION: comprobaciones, capturas y escaneres (1-3 min, 0 tokens)")
    with ThreadPoolExecutor(max_workers=3) as pool:  # 22/12: a la vez (en fila eran ~4 min sin decir nada)
        f_crit, f_vis, f_esc = pool.submit(comprobar, proy, todos), pool.submit(visual, proy), pool.submit(escaneres, proy)
        (ok, informe_crit), t_visual, t_escaneres = f_crit.result(), f_vis.result(), f_esc.result()
    paquete = d / "paquete_inspeccion.md"
    paquete.write_text(
        "# PAQUETE · INSPECCION FINAL (eres el INSPECTOR: seguridad primero)\n\n"
        "El codigo lo escribio un modelo rapido por fases. Los tests pueden pasar y aun asi estar MAL. Busca lo que un "
        "proyecto real necesita aunque el enunciado no lo diga:\n"
        "- Secretos y claves: en el codigo, con valor por defecto (`os.environ.get('X', 'algo')` = tokens falsificables), "
        "en logs o en respuestas.\n- Autenticacion y permisos: quien puede ver/cambiar que (otro usuario, otro rol, ids "
        "ajenos), tokens (firma, caducidad, algoritmo).\n- Inyeccion (SQL, comandos, rutas), validacion de entradas, "
        "errores 500 con datos raros.\n- Dinero con float, fechas/zonas horarias, condiciones de carrera.\n"
        "- Dependencias sin version, lo que pide el enunciado y no esta.\n"
        "Los ESCANERES dan falsos positivos (p. ej. contrasenas de los tests, f-strings con solo `?`): confirmalos o "
        "descartalos con una linea. NO modifiques nada del proyecto.\n"
        + (f"METODO (skill de auditoria de Nova; cuenta como 1 de tus lecturas): `{SKILL_AUDITORIA}` - intenta "
           "DESMONTAR cada candidato: de donde entra el dato, por donde pasa, donde hace dano; sin camino real no cuenta.\n"
           if SKILL_AUDITORIA.exists() else "")
        + REGLAS_INSPECTOR.format(n=5) + "\n"
        f"Escribe `{d / 'hallazgos.json'}` con este formato:\n```json\n{FORMATO_HALLAZGOS}\n```\n"
        "(`zonas_criticas`: los 2-6 archivos donde un fallo haria mas dano: auth, permisos, dinero, datos personales)\n"
        f"y `{d / 'INSPECCION.md'}` (maximo 50 lineas) para el usuario: veredicto, hallazgos por gravedad, que esta bien.\n\n"
        "Ademas de la seguridad: comprueba requisito a requisito de la SPEC si esta cumplido (en INSPECCION.md, una "
        "tabla corta R1..Rn: cumplido / parcial / falta). Lo que falte es hallazgo 'alta'.\n\n"
        + (f"## SPEC (lo que se pidio)\n\n{(d / 'spec.md').read_text(encoding='utf-8', errors='replace')}\n\n"
           if (d / "spec.md").exists() else "")
        + f"## Arquitectura prevista\n\n{(d / 'arquitectura.md').read_text(encoding='utf-8', errors='replace')}\n\n"
        f"## Criterios ({'todos OK' if ok else 'HAY FALLOS'})\n```\n{informe_crit[-6000:]}\n```\n\n"
        + t_visual
        + f"## Escaneres automaticos\n\n{t_escaneres}\n\n"
        f"## Diff completo desde el inicio\n```diff\n{diff(proy, ruta_foto(proy, 'foto_inicial'), c['max_diff_caracteres'])}\n```\n",
        encoding="utf-8")
    # v3 (26/11): PASO 1 revisa TODO con el paquete cerrado; PASO 2 Neon Extra High SOLO las zonas criticas.
    # v5 (26/11, medido en la v3: inspeccion = 9 de 12 puntos del 5h): paso 1 y reinspeccion con Neon Medium, y MODOS:
    #   completa = paso 1 + paso 2 (si hay algo critico) + arreglo + reinspeccion · ligera = solo paso 1 (avisa, no
    #   arregla) · ninguna = solo maquinas (criterios + escaneres), 0 tokens.
    modo = leer_estado(proy).get("inspeccion") or c.get("inspeccion_modo", "completa")
    if modo == "ninguna":
        (d / "INSPECCION.md").write_text(
            f"# Inspeccion (solo maquinas, modo 'ninguna')\n\nCriterios: {'todos OK' if ok else 'HAY FALLOS'}\n\n"
            f"```\n{informe_crit[-3000:]}\n```\n\n## Escaneres\n\n{t_escaneres[:6000]}\n", encoding="utf-8")
        (d / "hallazgos.json").write_text(json.dumps({"hallazgos": [], "veredicto": "sin revisar por modelo"}),
                                          encoding="utf-8")
        log(proy, "INSPECCION modo 'ninguna': solo criterios y escaneres")
        e = leer_estado(proy)
        e["etapa"] = "inspeccionada"
        guardar_estado(proy, e)
        return
    pedir_informe(proy, "INSPECCION paso 1", "inspeccion_1", paquete)
    if modo == "completa":
        zonas = zonas_criticas(proy, fases)
        if zonas:
            profunda(proy, zonas, informe_crit, ok)
    else:
        log(proy, "INSPECCION modo 'ligera': sin revision profunda ni arreglos automaticos")
        e = leer_estado(proy)
        e["etapa"] = "inspeccionada"
        guardar_estado(proy, e)
        return
    graves = leer_graves(proy)
    if graves and c.get("reinspeccion"):
        arreglar_hallazgos(proy, graves, todos)
    if not leer_graves(proy):
        arreglar_menores(proy, todos)
    e = leer_estado(proy)
    e["etapa"] = "inspeccionada"
    guardar_estado(proy, e)
    log(proy, f"INSPECCION terminada: {len(leer_graves(proy))} critico/alto pendientes · "
              f"gasto total {ponderado_total(e)} ponderados · informe: {d / 'INSPECCION.md'}")


def pedir_informe(proy: Path, rol: str, clave: str, paquete: Path) -> None:
    """Llama al inspector y exige hallazgos.json + INSPECCION.md (2 intentos; la v2 acabo una vez en SUCCESS sin nada)."""
    d = proy / ".director"
    antes = (d / "hallazgos.json").stat().st_mtime if (d / "hallazgos.json").exists() else 0
    for intento in (1, 2):
        log(proy, f"{rol} ({cfg()['modelos'][clave]})" + (" reintento" if intento == 2 else ""))
        r = llamar(proy, rol + (" reintento" if intento == 2 else ""), clave, paquete)
        h = d / "hallazgos.json"
        if h.exists() and h.stat().st_mtime > antes and (d / "INSPECCION.md").exists():
            try:
                json.loads(h.read_text(encoding="utf-8"))
                return
            except ValueError:
                pass
        log(proy, f"   {rol}: no dejo hallazgos.json valido + INSPECCION.md. Dijo: {r['respuesta'][:300]}")
        registrar_error(proy, "inspeccion_sin_informe", rol=rol, intento=intento, respuesta=r["respuesta"][:300])
    raise SystemExit(f"[DIRECTOR] {rol} fallo 2 veces sin informe. Se para (mira director.log).")


def zonas_criticas(proy: Path, fases: list[dict]) -> list[str]:
    """Archivos para la revision profunda. Vacio (= sin paso 2, ahorro) si ninguna fase es critica y el paso 1 no
    encontro nada critico/alto."""
    try:
        h = json.loads((proy / ".director" / "hallazgos.json").read_text(encoding="utf-8"))
        z = h.get("zonas_criticas") or []
        graves = any(str(x.get("gravedad", "")).lower() in ("critica", "alta") for x in h.get("hallazgos", []))
    except (OSError, ValueError):
        z, graves = [], False
    if not graves and (not any(f.get("critica") for f in fases) or leer_estado(proy).get("tamano") == "pequeno"):
        return []
    if not z:  # si el paso 1 no las dice: los archivos de las fases marcadas criticas
        z = [a for f in fases if f.get("critica") for a in f["archivos"]]
    return [a for a in dict.fromkeys(z) if (proy / a).is_file()][:4]  # 26/11 noche (D5): 6 -> 4 (paso 2 = ~750k)


def profunda(proy: Path, zonas: list[str], informe_crit: str, ok: bool) -> None:
    d = proy / ".director"
    previo = (d / "hallazgos.json").read_text(encoding="utf-8")
    codigo = "\n\n".join(f"### {a}\n```\n{(proy / a).read_text(encoding='utf-8', errors='replace')[:15000]}\n```"
                         for a in zonas)
    paquete = d / "paquete_inspeccion_profunda.md"
    paquete.write_text(
        "# PAQUETE · INSPECCION PROFUNDA (solo las zonas criticas; eres el inspector senior)\n\n"
        "Un inspector anterior reviso todo el proyecto (sus hallazgos abajo). Tu trabajo: en ESTOS archivos, "
        "(1) confirma o descarta cada hallazgo suyo que les afecte, (2) busca lo que se le escapo: escalada de "
        "privilegios, acceso a datos ajenos, tokens/claves, dinero, entradas que rompen (NaN, Infinity, enormes), "
        "carreras.\n" + REGLAS_INSPECTOR.format(n=3) + "\n"
        f"Reescribe `{d / 'hallazgos.json'}` (mismo formato) con TODOS los hallazgos: los del inspector anterior que "
        f"sigan valiendo + los tuyos (marca los tuyos con \"de\": \"profunda\"). Anade al final de `{d / 'INSPECCION.md'}` "
        "una seccion '## Revision profunda' (maximo 20 lineas).\n\n"
        f"## Hallazgos del inspector anterior\n```json\n{previo}\n```\n\n"
        f"## Criterios ({'todos OK' if ok else 'HAY FALLOS'})\n```\n{informe_crit[-3000:]}\n```\n\n"
        f"## Codigo de las zonas criticas\n\n{codigo}\n", encoding="utf-8")
    pedir_informe(proy, "INSPECCION paso 2 (profunda)", "inspeccion", paquete)


def leer_graves(proy: Path) -> list[dict]:
    """Critico/alto que se arreglan solos. Los que contradicen el enunciado se avisan al usuario, no se tocan."""
    try:
        h = json.loads((proy / ".director" / "hallazgos.json").read_text(encoding="utf-8")).get("hallazgos", [])
    except (OSError, ValueError):
        log(proy, "AVISO: no hay hallazgos.json valido (la inspeccion no lo escribio).")
        return []
    return [x for x in h if str(x.get("gravedad", "")).lower() in ("critica", "alta")
            and not x.get("contradice_enunciado")]


def arreglar_menores(proy: Path, criterios: list[str]) -> None:
    """22/12 (ensayo real): la inspeccion encontro un "null" en pantalla y una busqueda que fallaba con tildes, de gravedad
    media/baja, y se entregaban sin arreglar. UNA pasada de Hydrogen; si rompe los criterios se vuelve a lo de antes."""
    ruta = proy / ".director" / "hallazgos.json"
    try:
        h = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    menores = [x for x in h.get("hallazgos", []) if str(x.get("gravedad", "")).lower() in ("media", "baja")
               and not x.get("contradice_enunciado")]
    if not menores:
        return
    ok, _, _ = aplicar_arreglo(proy, menores, criterios, "menores")
    if not ok:
        base, fuera = ruta_foto(proy, "foto_prearreglo"), proy / ".director" / "arreglo_descartado"
        for rel, p in archivos_texto(proy).items():
            antes = base / rel
            if not antes.exists() or antes.read_bytes() != p.read_bytes():
                (fuera / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(p), fuera / rel)  # nada se borra: lo descartado queda en .director
        for rel, p in archivos_texto(base).items():
            if not (proy / rel).exists():
                (proy / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, proy / rel)
        log(proy, "   el arreglo de menores rompia los criterios: se deja como estaba")
        return
    ids = {x.get("id") for x in menores}
    h["hallazgos"] = [x for x in h["hallazgos"] if x.get("id") not in ids]
    h["arreglados"] = [{**x, "comprobado": "pasan los criterios; sin segunda inspeccion"} for x in menores]
    ruta.write_text(json.dumps(h, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(proy / ".director" / "INSPECCION.md", "a", encoding="utf-8") as f:
        f.write("\n## Arreglados despues (pasan los criterios; sin segunda inspeccion)\n"
                + "\n".join(f"- {x.get('id')}: {str(x.get('problema'))[:160]}" for x in menores) + "\n")


def aplicar_arreglo(proy: Path, lista: list[dict], criterios: list[str], que: str) -> tuple[bool, str, str | None]:
    d = proy / ".director"
    shutil.rmtree(ruta_foto(proy, "foto_prearreglo"), ignore_errors=True)
    copia = ruta_foto(proy, "foto_prearreglo")
    for rel, p in archivos_texto(proy).items():
        (copia / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, copia / rel)
    paquete = d / "paquete_arreglo.md"
    paquete.write_text(
        "# PAQUETE · ARREGLAR HALLAZGOS DE LA INSPECCION (solo estos, cambios minimos)\n\n"
        + json.dumps(lista, ensure_ascii=False, indent=1)
        + "\n\nNo cambies nada mas. No modifiques tests. Cuando acabes deben pasar:\n"
        + "\n".join(f"- `{x}`" for x in criterios) + "\n", encoding="utf-8")
    log(proy, f"ARREGLO de {len(lista)} hallazgos {que} (Hydrogen)")
    r = llamar(proy, "ARREGLO HALLAZGOS", "obra", paquete)
    ok, informe = comprobar(proy, criterios)
    if not ok:  # 2o intento en la MISMA conversacion (cache), con el error
        (d / "paquete_arreglo.md").write_text(paquete.read_text(encoding="utf-8")
                                              + f"\n\n## TRAS TU ARREGLO FALLAN LOS CRITERIOS\n```\n{informe[-4000:]}\n```\n",
                                              encoding="utf-8")
        llamar(proy, "ARREGLO HALLAZGOS 2", "obra", paquete, r["conversacion"])
        ok, informe = comprobar(proy, criterios)
    log(proy, f"   criterios tras el arreglo: {'OK' if ok else 'FALLAN'}")
    return ok, informe, r["conversacion"]


def arreglar_hallazgos(proy: Path, graves: list[dict], criterios: list[str]) -> None:
    d = proy / ".director"
    ok, informe, _ = aplicar_arreglo(proy, graves, criterios, "critico/alto")
    rp = d / "paquete_reinspeccion.md"
    rp.write_text(
        "# PAQUETE · REINSPECCION CORTA\n\nComprueba SOLO si estos hallazgos quedaron arreglados sin romper nada.\n"
        "REGLAS DE GASTO: todo esta en este paquete (el diff del arreglo y los criterios ya ejecutados). NO ejecutes "
        "nada y lee como MAXIMO 2 archivos. No busques hallazgos nuevos.\n\n"
        + json.dumps(graves, ensure_ascii=False, indent=1)
        + f"\n\n## Diff del arreglo\n```diff\n{diff(proy, ruta_foto(proy, 'foto_prearreglo'), 40000)}\n```\n"
        f"## Criterios ({'todos OK' if ok else 'FALLAN'})\n```\n{informe[-4000:]}\n```\n\n"
        f"Reescribe `{d / 'hallazgos.json'}` (mismo formato: quita los arreglados, deja el resto tal cual, tambien `descartados`) y anade al "
        f"final de `{d / 'INSPECCION.md'}` una seccion '## Reinspeccion' (maximo 10 lineas).\n", encoding="utf-8")
    llamar(proy, "REINSPECCION", "reinspeccion", rp)


# -------------------------------------------------------------------------------------------- estado y modelos
def correr(proy: Path, script: Path, *args: str, tope: int = 600) -> tuple[int, str]:
    try:
        p = subprocess.run([os.environ.get("NOVA_PYTHON") or sys.executable, str(script), str(proy), *args],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=tope)
        return p.returncode, p.stdout + p.stderr
    except (OSError, subprocess.TimeoutExpired) as ex:
        return -1, f"no termino: {str(ex)[:150]}"


def auditoria(proy: Path) -> int:
    """ (22/12): lo ultimo antes de entregar, 0 tokens. No comprueba nada por su cuenta: lanza A LA VEZ lo que ya existe
    (criterios del plan, nova_seguridad, revisor_construccion, radiografia, revision visual y, solo si el proyecto tiene
    tamano, despliegue y produccion) y lo junta en UN mensaje. 0 = listo, 1 = no listo, 3 = listo pero con algo sin mirar."""
    d = proy / ".director"
    h = NOVA / "herramientas"
    fases = validar_fases(proy) if (d / "fases.json").exists() else []
    criterios = list(dict.fromkeys(x for f in fases if f.get("herramienta") != "pausa" for x in f["criterios"]))
    trabajos = {"seguridad": lambda: correr(proy, SEGURIDAD),
                "construccion": lambda: correr(proy, h / "construccion" / "revisor_construccion.py", "--json",
                                               "--sin-externas", "--informe", str(d / "REVISION_CONSTRUCCION.md")),
                "radiografia": lambda: radiografiar(proy),
                "despliegue": lambda: correr(proy, h / "proyecto" / "revisar_despliegue.py", tope=180),
                "produccion": lambda: correr(proy, h / "proyecto" / "revisar_produccion.py", tope=180),
                "visual": lambda: visual(proy),
                "criterios": lambda: comprobar(proy, criterios) if criterios else None}
    with ThreadPoolExecutor(max_workers=3) as pool:
        futuros = {k: pool.submit(v) for k, v in trabajos.items()}
        res = {}
        for k, fut in futuros.items():
            try:
                res[k] = fut.result()
            except Exception as ex:  # un revisor roto no cuenta como limpio
                res[k] = ex
    falta, mirar, sin, bien = juntar(proy, res)
    veredicto = ("NO LISTO" if falta else "LISTO, con cosas por mirar" if mirar or sin else "LISTO PARA ENTREGAR")
    bloque = lambda t, xs, n: [f"\n{t}"] + [f"- {x}" for x in xs[:n]] + (
        [f"- ... y {len(xs) - n} mas en AUDITORIA.md"] if len(xs) > n else []) if xs else []
    texto = lambda n: "\n".join([f"AUDITORIA de {proy.name}: {veredicto}"]
                                + bloque(f"Hay que arreglar ({len(falta)}):", falta, n)
                                + bloque(f"Conviene mirar ({len(mirar)}):", mirar, n)
                                + bloque(f"No se ha podido comprobar ({len(sin)}):", sin, n) + bloque("Bien:", bien, 20))
    (d / "AUDITORIA.md").write_text(texto(500) + "\n", encoding="utf-8")
    print(texto(8))
    anotar(proy, auditoria=veredicto)
    return 1 if falta else 3 if sin else 0


# Avisos de revisor_construccion que ya cubre nova_seguridad en la misma auditoria, y los que en una app local pequena solo
# importan el dia que se publique en internet (no se callan: van juntos en una linea y enteros en REVISION_CONSTRUCCION.md)
def clave_cand(x: dict) -> tuple[str, str]:
    return re.sub(r":\d+$", "", str(x.get("donde"))), str(x.get("que"))[:60]


def sin_descartados(proy: Path, altos: list[dict]) -> list[dict]:
    """Quita los candidatos que el inspector descarto CON motivo (mismo archivo e idea, y no mas de los que descarto)."""
    try:
        des = json.loads((proy / ".director" / "hallazgos.json").read_text(encoding="utf-8")).get("descartados") or {}
        antes = json.loads(Path(leer_estado(proy)["escaneo"]).read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError, AttributeError):
        return altos
    cupo: dict = {}
    for x in antes:
        if isinstance(des, dict) and len(str(des.get(x.get("id")) or "")) >= 8:
            cupo[clave_cand(x)] = cupo.get(clave_cand(x), 0) + 1
    quedan = []
    for x in altos:
        if cupo.get(clave_cand(x), 0) > 0:
            cupo[clave_cand(x)] -= 1
        else:
            quedan.append(x)
    return quedan


def agrupar(altos: list[dict]) -> list[str]:
    """29 avisos iguales = 1 linea con los sitios."""
    grupos: dict[str, list[dict]] = {}
    for x in altos:
        grupos.setdefault(re.split(r": (?=[A-Z]+ /)", x["que"])[0][:70], []).append(x)
    return [f"Seguridad {g[0]['sev'].lower()}, sin confirmar: {g[0]['que'][:130]} (`{g[0]['donde']}`"
            + (f" y {len(g) - 1} sitios mas)" if len(g) > 1 else ")") for g in grupos.values()]


YA_CUBIERTOS = {"DEPENDENCIAS", "SECRETO_HISTORIAL"}
SOLO_SI_SE_PUBLICA = {"CUERPO_SIN_LIMITE", "DOCS_EXPUESTOS", "SIN_CABECERAS", "SIN_RATE_LIMIT", "SIN_ARQUITECTURA", "SIN_CAPAS"}


def juntar(proy: Path, res: dict) -> tuple[list[str], list[str], list[str], list[str]]:
    """(hay que arreglar, conviene mirar, no comprobado, bien) a partir de lo que dijo cada revisor."""
    falta, mirar, sin, bien = [], [], [], []
    for k in [k for k, v in res.items() if isinstance(v, Exception)]:
        sin.append(f"{k}: {res.pop(k)!r}"[:200])
    if (c := res.get("criterios")) is not None:
        rotos = re.findall(r"^\$ (.+)\n-> FALLA", c[1], re.M)
        falta += [f"No pasa: `{x[:160]}`" for x in rotos]
        if c[0]:
            bien.append("pasan todas las comprobaciones del plan (tests incluidos)")
    elif "criterios" in res:
        sin.append("tests: este proyecto no tiene plan del director; pasalos aparte")
    graves = [x for x in (leer_graves(proy) if (proy / ".director" / "hallazgos.json").exists() else [])]
    falta += [f"Inspeccion {x.get('id')} ({x.get('gravedad')}): {str(x.get('problema'))[:180]}" for x in graves]
    try:
        arr = json.loads((proy / ".director" / "hallazgos.json").read_text(encoding="utf-8")).get("arreglados") or []
    except (OSError, ValueError):
        arr = []
    if arr:
        bien.append(f"{len(arr)} fallos menores de la inspeccion ya arreglados (pasan los tests; lista en INSPECCION.md)")
    if "seguridad" in res:
        rc, sal = res["seguridad"]
        paquete = next((ln.split("paquete:")[-1].strip() for ln in sal.splitlines() if "paquete:" in ln), "")
        if rc == 4 or not paquete:
            sin.append("seguridad: " + ("el proyecto no tiene git y el escaner no lo mira" if rc == 4 else sal.strip()[-200:]))
        else:
            carpeta = Path(paquete).parent
            cands = json.loads((carpeta / "candidatos.json").read_text(encoding="utf-8"))
            cands = [x for x in cands if not str(x.get("donde")).startswith(".director")]
            altos = [x for x in cands if x.get("sev") in ("CRITICA", "ALTA")]
            total, altos = len(altos), sin_descartados(proy, altos)
            if total > len(altos):
                bien.append(f"seguridad: el inspector descarto con motivo {total - len(altos)} de {total} avisos altos")
            mirar += agrupar(altos)
            esc = json.loads((carpeta / "estado.json").read_text(encoding="utf-8"))["escaneres"]
            sin += [f"{k}: {v[:140]}" for k, v in esc.items()
                    if v.startswith(("ERROR", "NO INSTALADO", "SIN REVISAR", "PARCIAL"))]
            if not total:
                bien.append(f"seguridad: nada critico ni alto ({len(cands)} menores, detalle en `{carpeta}`)")
    if "construccion" in res:
        rc, sal = res["construccion"]
        try:
            hs = json.loads(sal[sal.index("{"):sal.rindex("}") + 1])["hallazgos"]
            hs = [x for x in hs if not str(x["archivo"]).startswith(".director")]
            hs = [x for x in hs if x["grado"] == "BLOQUEA" or x.get("regla") not in YA_CUBIERTOS
                  and "sin variable sospechosa" not in x["mensaje"]]
            if leer_estado(proy).get("tamano") == "pequeno":
                luego = [x for x in hs if x["grado"] == "AVISA" and x.get("regla") in SOLO_SI_SE_PUBLICA]
                hs = [x for x in hs if x not in luego]
                if luego:
                    bien.append(f"uso local: hay {len(luego)} ajustes que solo hacen falta si algun dia se publica en "
                                "internet (.director/REVISION_CONSTRUCCION.md)")
            de = lambda g: [f"{x['mensaje'][:170]} (`{x['archivo']}:{x['linea']}`)" for x in hs if x["grado"] == g]
            falta += de("BLOQUEA")
            mirar += de("AVISA")
            if not de("BLOQUEA"):
                bien.append("construccion: sin bloqueos")
        except (ValueError, KeyError):
            sin.append(f"construccion: {sal.strip()[-200:]}")
    if "radiografia" in res:
        ruta, motivo = res["radiografia"]
        try:
            x = json.loads((ruta.parent / "datos.json").read_text(encoding="utf-8"))
            if x["ciclos"]:
                mirar.append(f"estructura: {len(x['ciclos'])} ciclo(s) entre piezas (`{ruta}`)")
            bien.append(f"radiografia: {len(x['piezas'])} pieza(s), {len(x['duplicados'])} duplicado(s) (`{ruta}`)")
        except (AttributeError, OSError, ValueError, KeyError):
            sin.append(f"radiografia: {motivo or 'sin datos'}")
    for k in ("despliegue", "produccion"):
        if k in res:
            rc, sal = res[k]
            if rc:
                mirar.append(f"{k}: " + " ".join(sal.split())[:300])
    if v := res.get("visual"):
        problemas = list(dict.fromkeys(ln.strip("- ").strip() for ln in v.splitlines()
                                       if re.match(r"- (?!externo|marco:|InternVL)\S|\[FALLA\]", ln)))
        if re.search(r"^# Revision visual: OK", v, re.M):
            bien.append("pantallas: se ven bien en ordenador y movil (revision automatica)")
        else:
            mirar.append("pantallas: la revision automatica no las da por buenas (.director/VISUAL.md)")
        mirar += [f"pantallas: {x[:160]}" for x in problemas[:6]]
        (proy / ".director" / "VISUAL.md").write_text(v, encoding="utf-8")
    return falta, mirar, sin, bien


def estado(proy: Path) -> None:
    e = leer_estado(proy)
    print(progreso(proy, e, vivo=bool(en_marcha(proy)) or e.get("etapa") in ("auditada", "pausa")) + "\n")
    print(f"Etapa: {e.get('etapa')} · fases: " + ", ".join(f"{k}={v.get('estado')}" for k, v in e["fases"].items()))
    por = {}
    for x in e["llamadas"]:
        m = por.setdefault(x["modelo"], {"llamadas": 0, "ponderado": 0, "segundos": 0})
        m["llamadas"] += 1
        m["ponderado"] += x["ponderado"]
        m["segundos"] += x["segundos"]
    for m, v in por.items():
        print(f"  {m:28} {v['llamadas']:3} llamadas · {v['ponderado']:>9} ponderados · {v['segundos']} s")
    print(f"  TOTAL {ponderado_total(e)} ponderados (presupuesto {cfg()['presupuesto_ponderado']})")


def modelos() -> None:
    c = cfg()
    try:
        p = subprocess.run(comando_agy(c) + ["models"], capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        raise SystemExit("[DIRECTOR] No encuentro 'agy'. Ver LEEME.md (instalacion).")
    print(p.stdout or p.stderr)
    for clave, slug in c["modelos"].items():
        print(f"{'OK ' if slug in p.stdout else 'NO '} {clave:13} {slug}")


# ------------------------------------------------------------------ desde NOVA: lanzar, avisar y resumir (26/11)
ULTIMO = NOVA / "memory" / "director_ultimo.json"  # el ultimo proyecto lanzado (para "resumen" sin carpeta)
CUPO_5H_1PC = 220_000  # ponderados por 1 % del 5h (calibrado 26/11 con 3 lecturas del visor)
VOZ = "http://127.0.0.1:5010"
CLIPS = NOVA / "voice_cache" / "marina"


def en_marcha(proy: Path) -> int | None:
    """PID del director que corre sobre este proyecto, o None."""
    try:
        pid = json.loads((proy / ".director" / "en_marcha.json").read_text(encoding="utf-8"))["pid"]
        return pid if _vivo(pid) else None
    except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
        return None


def lanzar(proy: Path, idea: Path | None, radiografia: Path | None, continuar: bool = False) -> None:
    """Lo que ejecuta NOVA: arranca 'todo' (o 'continuar' tras una pausa) en segundo plano, SIN ventana y fuera de su
    terminal (si no, Antigravity lo mata al acabar el comando), y vuelve en 2 s. Al terminar avisa Marina."""
    if (pid := en_marcha(proy)):
        print(f"[DIRECTOR] Ya hay un director trabajando en este proyecto (PID {pid}). No lances otro: espera el aviso.")
        return
    pyw = Path(sys.executable).with_name("pythonw.exe")
    exe = str(pyw if pyw.exists() else sys.executable)
    args = [exe, str(Path(__file__).resolve()), "continuar" if continuar else "todo", str(proy), "--avisar"]
    if idea:
        args += ["--idea", str(idea)]
    if radiografia:
        args += ["--radiografia", str(radiografia)]
    for k, v in os.environ.items():  # WMI no hereda el entorno: las variables de prueba van como argumentos
        if k.startswith("DIRECTOR_") or k.startswith("AGY_F2"):
            args += ["--entorno", f"{k}={v}"]
    linea = subprocess.list2cmdline(args)
    pid = None
    if not WIN:  # v3.3 macOS/Linux: sesion propia = no muere al cerrarse la terminal de Antigravity
        pid = subprocess.Popen(args, cwd=proy, start_new_session=True, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid
    try:  # WMI: el proceso nace fuera del "job" de la terminal de Antigravity (truco de session_guard)
        if not WIN:
            raise StopIteration
        ps = ("$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine=$env:DIR_CMD; "
              "CurrentDirectory=$env:DIR_CWD}; $r.ProcessId")
        p = subprocess.run(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps], capture_output=True,
                           text=True, timeout=60, env={**os.environ, "DIR_CMD": linea, "DIR_CWD": str(proy)})
        pid = int(p.stdout.strip().splitlines()[-1])
    except StopIteration:
        pass
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        flags = 0x00000008 | 0x08000000 | 0x00000200 | 0x01000000  # DETACHED, NO_WINDOW, NEW_GROUP, BREAKAWAY
        pid = subprocess.Popen(args, cwd=proy, creationflags=flags, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid
    (proy / ".director" / "en_marcha.json").write_text(
        json.dumps({"pid": pid, "desde": time.strftime("%Y-%m-%d %H:%M:%S")}), encoding="utf-8")
    ULTIMO.parent.mkdir(parents=True, exist_ok=True)
    ULTIMO.write_text(json.dumps({"proyecto": str(proy), "lanzado": time.strftime("%Y-%m-%d %H:%M:%S")},
                                 ensure_ascii=False), encoding="utf-8")
    print(f"[DIRECTOR] LANZADO en segundo plano (PID {pid}). Tarda ~20-40 min y trabaja solo con la CLI agy.\n"
          "NOVA: NO esperes, NO consultes el estado ni abras sus archivos ahora (gastarias tokens para nada). "
          "Dile al usuario, tal cual: 'Lanzado el director; Marina te avisa cuando acabe. Luego preguntame como "
          f"fue.' Cuando pregunte: {_python_txt()} \"{Path(__file__).resolve()}\" resumen")


def avisar(texto: str, tipo: str = "fin") -> None:
    """Marina por el servidor de voces; si no esta cargado, su clip grabado del tipo (fin | pausa | parado);
    si no hay clip, un pitido. Se apaga con "voz_marina": false en director.json (queda el aviso en el chat de Antigravity)."""
    if cfg().get("voz_marina", True) is False:
        return
    import urllib.request as ur
    try:
        with ur.urlopen(VOZ + "/", timeout=1.5) as r:
            listo = bool(json.loads(r.read().decode("utf-8") or "{}").get("modelo_cargado"))
        if listo:
            req = ur.Request(VOZ + "/hablar", headers={"Content-Type": "application/json"},
                             data=json.dumps({"voz": "marina", "estilo": "crudo", "texto": texto}).encode("utf-8"))
            with ur.urlopen(req, timeout=120):
                return
    except Exception:
        pass
    clips = sorted(CLIPS.glob(f"aviso_director_{tipo}_*.wav")) or sorted(CLIPS.glob("aviso_director_*.wav"))
    _sonar(clips[0] if clips else None)  # v3.3: Windows, macOS y Linux


def avisar_nova(texto: str, espera_max_s: int = 1800) -> bool:
    """26/11 noche (el usuario: "algo que haga que Nova me diga las preguntas; no voy a estar vigilando"): escribe un mensaje
    en el chat de Antigravity que este abierto y lo ENVIA (como Nova Voz, por el puerto de depuracion). Nova lo recibe,
    ejecuta 'resumen' y le pregunta/explica al usuario. Solo escribe si el cuadro de mensaje esta VACIO (no pisa lo que
    el usuario este escribiendo): si no, reintenta cada 30 s hasta espera_max_s. Sin Antigravity abierto: False."""
    import urllib.request
    try:
        import websocket
    except ImportError:
        return False
    fin = time.time() + espera_max_s
    while time.time() < fin:
        url = None
        for d in _devtools_port_dirs():
            try:
                puerto = (d / "DevToolsActivePort").read_text().split()[0]
                paginas = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{puerto}/json", timeout=2).read())
                paginas = [p for p in paginas if p.get("type") == "page" and not str(p.get("url", "")).startswith("data:")]
                paginas.sort(key=lambda p: p.get("title") != "Antigravity")
                if paginas:
                    url = paginas[0]["webSocketDebuggerUrl"]
                    break
            except Exception:
                continue
        if not url:
            return False
        try:
            ws = websocket.create_connection(url, suppress_origin=True, timeout=5)
            n = [0]

            def cdp(metodo, params=None):
                n[0] += 1
                ws.send(json.dumps({"id": n[0], "method": metodo, "params": params or {}}))
                while True:
                    r = json.loads(ws.recv())
                    if r.get("id") == n[0]:
                        return r

            def js(expr):
                return cdp("Runtime.evaluate", {"expression": expr, "returnByValue": True}).get(
                    "result", {}).get("result", {}).get("value")

            caja = "document.querySelector('[contenteditable=\"true\"]')"
            libre = js(f"(() => {{ const el = {caja}; return !!el && el.innerText.trim() === ''; }})()")
            if libre:
                js(f"{caja}.focus()")
                cdp("Emulation.setFocusEmulationEnabled", {"enabled": True})
                cdp("Input.insertText", {"text": texto})
                enviado = False
                for _ in range(10):
                    time.sleep(0.2)
                    enviado = js("(() => { const b = document.querySelector('button[aria-label=\"Send message\"]');"
                                 " if (b && !b.disabled) { b.click(); return true; } return false; })()")
                    if enviado:
                        break
                if not enviado:
                    cdp("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Enter", "code": "Enter",
                                                   "windowsVirtualKeyCode": 13})
                    cdp("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Enter", "code": "Enter",
                                                   "windowsVirtualKeyCode": 13})
                ws.close()
                return True
            ws.close()
        except Exception:
            pass
        time.sleep(30)  # el usuario esta escribiendo (o Antigravity ocupado): reintentar
    return False


def resumen(proy: Path) -> None:
    """Todo lo que Nova necesita para explicarle el resultado al usuario, en una sola salida corta."""
    d = proy / ".director"
    e = leer_estado(proy)
    pond = ponderado_total(e)
    print(f"PROYECTO: {proy}")
    if en_marcha(proy):
        print("ESTADO: TODAVIA TRABAJANDO (no ha terminado). Dile al usuario que espere el aviso de Marina.")
    print(progreso(proy, e, vivo=bool(en_marcha(proy)) or e.get("etapa") in ("auditada", "pausa")))
    if not (d / "PAUSA.md").exists():
        print(supuestos_texto(proy).strip())
    if (d / "PAUSA.md").exists():
        print("\n" + (d / "PAUSA.md").read_text(encoding="utf-8").strip() + "\n")
        print("NOVA: haz lo que pide la PAUSA (o preguntaselo al usuario) y luego lanza con --continuar.")
    fin = d / "fin.json"
    if fin.exists():
        f = json.loads(fin.read_text(encoding="utf-8"))
        print(f"TERMINO: {f.get('cuando')} · {f.get('resultado')}")
    print(f"GASTO: {pond} ponderados ~ {pond / CUPO_5H_1PC:.1f} % del cupo de 5 h de Gemini "
          f"({len(e['llamadas'])} llamadas)")
    try:
        h = json.loads((d / "hallazgos.json").read_text(encoding="utf-8"))
        print(f"VEREDICTO DE LA INSPECCION: {h.get('veredicto')}")
        for x in h.get("hallazgos", []):
            marca = " [CONTRADICE EL ENUNCIADO: decide el usuario]" if x.get("contradice_enunciado") else ""
            print(f"- {x.get('gravedad', '?').upper()} {x.get('id')}: {str(x.get('problema'))[:220]}{marca}")
    except (OSError, ValueError):
        print("INSPECCION: sin hallazgos.json (no llego a inspeccionar o fallo).")
    if (d / "AUDITORIA.md").exists():
        print("\n" + (d / "AUDITORIA.md").read_text(encoding="utf-8").strip()[:3500] + "\n")
    if (proy / ARRANCADOR).exists():
        print(f"PARA ABRIRLA: doble clic en {proy / ARRANCADOR}")
    print(f"INFORME COMPLETO PARA EL USUARIO: {d / 'INSPECCION.md'}")
    print("NOVA: explicaselo en corto (que se hizo, si pasa las pruebas, lo critico en palabras sencillas, lo que "
          "tiene que decidir el y cuanto gasto). No releas el codigo.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("accion", choices=["lanzar", "todo", "continuar", "planos", "obra", "inspeccion", "auditoria", "estado",
                                       "resumen", "modelos"])
    ap.add_argument("proyecto", nargs="?")
    ap.add_argument("--idea")
    ap.add_argument("--radiografia")
    ap.add_argument("--continuar", action="store_true", help="con 'lanzar': seguir tras una PAUSA")
    ap.add_argument("--inspeccion", choices=["completa", "ligera", "ninguna"],
                    help="cuanta inspeccion (por defecto 'inspeccion_modo' de director.json)")
    ap.add_argument("--avisar", action="store_true", help="al terminar, aviso de Marina (lo pone 'lanzar')")
    ap.add_argument("--entorno", action="append", default=[], help=argparse.SUPPRESS)
    try:  # 26/11: la consola de Windows (cp1252) rompia con caracteres como el de 'aprox.'
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, ValueError):
        pass
    a = ap.parse_args()
    for kv in a.entorno:
        k, _, v = kv.partition("=")
        os.environ[k] = v
    if a.accion == "modelos":
        return modelos()
    if not a.proyecto and a.accion in ("resumen", "estado") and ULTIMO.exists():
        a.proyecto = json.loads(ULTIMO.read_text(encoding="utf-8"))["proyecto"]
    if not a.proyecto:
        ap.error("falta la carpeta del proyecto")
    proy = Path(a.proyecto).resolve()
    (proy / ".director").mkdir(parents=True, exist_ok=True)
    if a.accion == "estado":
        return estado(proy)
    if a.accion == "resumen":
        return resumen(proy)
    if a.accion == "auditoria":
        raise SystemExit(auditoria(proy))
    d = proy / ".director"
    if a.inspeccion:  # se guarda en el estado: vale para 'lanzar' (proceso aparte) y para 'continuar'
        e = leer_estado(proy)
        e["inspeccion"] = a.inspeccion
        guardar_estado(proy, e)
    if a.accion == "continuar":  # tras una PAUSA: si era de preguntas, rehace los planos con las respuestas
        e = leer_estado(proy)
        if not (d / "fases.json").exists():
            a.idea = a.idea or e.get("idea")
            a.accion = "todo"
        (d / "PAUSA.md").unlink(missing_ok=True)
    if (a.accion in ("todo", "planos") or (a.accion == "lanzar" and not a.continuar)) and not a.idea:
        ap.error("necesita --idea <archivo con el enunciado>")
    if a.accion == "lanzar":
        return lanzar(proy, Path(a.idea).resolve() if a.idea else None,
                      Path(a.radiografia).resolve() if a.radiografia else None, a.continuar)
    resultado = "con error"
    # 26/11 noche (D2): la marca de "director trabajando" SIEMPRE (no solo con 'lanzar'): el hook la usa para saber
    # que la llamada es del director (sin ventana) y aplicar sus reglas (borrar en el proyecto, permisos.json, sin voz)
    (d / "en_marcha.json").write_text(json.dumps({"pid": os.getpid(), "desde": time.strftime("%Y-%m-%d %H:%M:%S")}),
                                      encoding="utf-8")
    git_excluir(proy)
    anotar(proy, parado="")
    try:
        if a.accion in ("todo", "planos"):
            e = leer_estado(proy)
            e["idea"] = str(Path(a.idea).resolve())
            guardar_estado(proy, e)
            planos(proy, Path(a.idea).resolve(), Path(a.radiografia).resolve() if a.radiografia else None)
        if a.accion in ("todo", "obra", "continuar"):
            obra(proy)
        if a.accion in ("todo", "inspeccion", "continuar"):
            inspeccion(proy)
            auditoria(proy)
            anotar(proy, etapa="auditada")
        estado(proy)
        resultado = "terminado"
    except Pausa as ex:
        resultado = f"en pausa: {ex}"
        print(f"[DIRECTOR] EN PAUSA: {ex}. Lee {d / 'PAUSA.md'}")
    except SystemExit as ex:
        resultado = f"parado: {ex}"
        anotar(proy, parado=str(ex).replace("[DIRECTOR]", "").strip()[:300])
        registrar_error(proy, "parado", motivo=str(ex))
        raise
    finally:
        (proy / ".director" / "en_marcha.json").unlink(missing_ok=True)
        if a.avisar:
            (proy / ".director" / "fin.json").write_text(
                json.dumps({"cuando": time.strftime("%Y-%m-%d %H:%M:%S"), "resultado": resultado},
                           ensure_ascii=False), encoding="utf-8")
            n = len(leer_graves(proy)) if resultado == "terminado" else 0
            avisar(f"El director necesita que decidas algo en {proy.name}. Preguntale a Nova."
                   if resultado.startswith("en pausa") else
                   f"El director ha terminado {proy.name}. "
                   + ("Todo listo, preguntale a Nova como fue." if resultado == "terminado" and not n else
                      f"Hay {n} avisos importantes, preguntale a Nova." if resultado == "terminado" else
                      "Se ha parado antes de acabar, preguntale a Nova que paso."),
                   "pausa" if resultado.startswith("en pausa") else "fin" if resultado == "terminado" else "parado")
            # 26/11 noche: ademas de la voz, Nova se entera SOLA en el chat y le habla al usuario
            que = ("esta EN PAUSA y necesita al usuario (preguntas, vale de diseno o un permiso)"
                   if resultado.startswith("en pausa") else "ha TERMINADO" if resultado == "terminado"
                   else "se ha PARADO antes de acabar")
            ok_chat = avisar_nova(f"[director] Nova: el director de '{proy.name}' {que}. Ejecuta `{_python_txt()} "
                                  f"\"{Path(__file__).resolve()}\" resumen \"{proy}\"` y haz lo que diga tu kit del carril "
                                  "proyecto (preguntale o explicale al usuario).")
            log(proy, f"aviso en el chat de Antigravity: {'enviado' if ok_chat else 'no se pudo (Antigravity cerrado)'}")


if __name__ == "__main__":
    main()
