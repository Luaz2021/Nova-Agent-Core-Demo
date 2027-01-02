"""
NOVA REPARAR (v3.4) · el mini bot que deja Nova funcionando "a toda costa"
==========================================================================
Creado por Saul Alexander Martinez Rivas (@Luaz2021)

Uso:   python ~/.gemini/antigravity/scripts/nova_reparar.py          (o en el chat: "Nova, reparate" / /reparar)
       python nova_reparar.py --informe    (solo revisa y escribe el informe, sin reparar)

Hasta 3 rondas de:
  1. COTEJO CON GITHUB: cada archivo instalado contra manifest_master.json (SHA-256). Lo que falte o este cambiado se
     vuelve a bajar y se verifica (actualizar_nova.py --force). Lo que hayas retocado se guarda antes en una copia.
     Nunca toca memory/, tu perfil ni tus claves.
  2. DOCTOR con escalera de reparacion: Python propio de Nova (nova_env) y sus librerias; si una pide compilar, busca en
     internet la ultima version ya compilada; si aun falla, libreria por libreria.
  3. COMPROBACIONES DE VERDAD: las librerias se importan, los hooks estan registrados y RESPONDEN, el guardian de sesion
     esta en el Inicio de Windows y en marcha y, con Antigravity abierto, viven el guardian de tokens, el puente de
     adjuntos y la voz (aduana de claves).
Entre rondas sube la apuesta: 2a ronda reinstala las librerias desde cero; 3a monta el Python de Nova de nuevo.
Al final deja memory/registros/reparacion_<fecha>.md (sin rutas, nombres ni claves) para enviarlo si algo no se pudo.
Salida: 0 = todo funciona · 1 = queda algo (esta en el informe).
"""
from __future__ import annotations

import datetime
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

WIN = os.name == "nt"
HOME = Path.home()
GEMINI = HOME / ".gemini"
AG = GEMINI / "antigravity"
SCRIPTS = AG / "scripts"
CORE = GEMINI / "nova_core"
MEM = AG / "memory"
REG = MEM / "registros"
ENV = GEMINI / "nova_env"
RONDAS = 3
PRUEBA = bool(os.environ.get("NOVA_DOCTOR_SIN_PS") or os.environ.get("NOVA_PRUEBAS"))  # pruebas en casa falsa: no toca servicios ni el Inicio de Windows
MODULOS = ["sounddevice", "numpy", "speech_recognition", "websocket", "edge_tts", "vosk", "PIL", "pystray", "pymupdf",
           "docx", "openpyxl", "pptx", "playwright", "aiohttp", "psutil", "imageio_ffmpeg", "watchdog"]
MODULOS_VOZ = {"sounddevice", "speech_recognition", "edge_tts", "vosk", "pystray"}  # opcionales (igual que el Doctor)
SIN_VENTANA = 0x08000000 if WIN else 0
res: list[dict] = []


def nota(paso: str, estado: str, texto: str) -> None:
    res.append({"paso": paso, "estado": estado, "texto": texto})
    color = {"OK": "\033[92m", "ARREGLADO": "\033[96m", "AVISO": "\033[93m"}.get(estado, "\033[91m")
    print(f"  {color}[{estado}]\033[0m {paso}: {texto}")


def corre(cmd: list[str], timeout: int = 1800) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           creationflags=SIN_VENTANA)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, f"tiempo agotado ({timeout} s)"
    except OSError as ex:
        return 127, str(ex)


def py_nova() -> Path | None:
    p = ENV / ("Scripts/python.exe" if WIN else "bin/python")
    return p if p.exists() else None


def anonimo(t: str) -> str:
    """Quita la carpeta del usuario (lleva su nombre) de lo que va al informe."""
    for x in {str(HOME), str(HOME).replace("\\", "/"), os.environ.get("USERNAME", "") or "-", os.environ.get("USER", "") or "-"}:
        if x and x != "-" and len(x) > 2:
            t = t.replace(x, "~")
    return t


# ------------------------------------------------------------------ 1. cotejo con GitHub
def paso_cotejo() -> bool:
    act = SCRIPTS / "actualizar_nova.py"
    if not act.exists():
        nota("cotejo", "FALLA", "falta scripts/actualizar_nova.py: vuelve a ejecutar el instalador")
        return False
    code, out = corre([sys.executable, str(act), "--force"])
    if code == 0:
        res_act = leer_resultado()
        if res_act.get("retocado"):  # reparar = volver a lo oficial, pero lo del usuario se guarda y se dice
            nota("cotejo", "ARREGLADO", f"{len(res_act['retocado'])} archivos retocados por ti han vuelto a la version oficial; "
                 f"los tuyos estan en backups/{res_act.get('copia')}/tus_cambios")
        else:
            nota("cotejo", "OK", "todos los archivos coinciden con GitHub (SHA-256)")
        return True
    motivo = next((l[len("[ALTO] "):] for l in out.splitlines() if l.startswith("[ALTO] ")), "ver informe")
    nota("cotejo", "FALLA", motivo[:300])
    return False


def leer_resultado() -> dict:
    """Lo que hizo el actualizador, solo si ha sido ahora."""
    f = MEM / "actualizacion_resultado.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if time.time() - f.stat().st_mtime < 120 else {}
    except (OSError, ValueError):
        return {}


# ------------------------------------------------------------------ 2. Doctor
def paso_doctor() -> bool:
    ps = SCRIPTS / "nova_doctor.ps1"
    if WIN and ps.exists():  # en Windows el que monta el Python de Nova es el Doctor de PowerShell
        corre(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps),
               *(["-CasaFalsa"] if PRUEBA else ["-SinServicios", "-SinAviso"])])
    else:
        corre([sys.executable, str(SCRIPTS / "nova_doctor.py"), "--reparar"])
    try:
        est = json.loads((MEM / "doctor_estado.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        nota("doctor", "AVISO", "el Doctor no dejo su estado (doctor_estado.json)")
        return True
    if est.get("ok"):
        nota("doctor", "OK", "Doctor sin fallos")
        return True
    nota("doctor", "FALLA", " | ".join(est.get("fallos", []))[:400])
    return False


# ------------------------------------------------------------------ 3. comprobaciones de verdad
def paso_python() -> bool:
    py = py_nova()
    if not py:
        nota("python", "FALLA", "no existe el Python propio de Nova (nova_env)")
        return False
    code, out = corre([str(py), "-c", "import sys\nm=[]\nfor x in sys.argv[1:]:\n    try: __import__(x)\n"
                       "    except Exception: m.append(x)\nprint(','.join(m))", *MODULOS], 300)
    if code != 0:
        faltan = MODULOS
    else:  # la ultima linea lista las que fallan; vacia = ninguna
        ultima = out.strip().splitlines()[-1] if out.strip() else ""
        faltan = [m for m in ultima.split(",") if m]
    # v3.4.2: sin las librerias SOLO de voz Nova funciona (voz del sistema; aduana, guardianes y hooks intactos): AVISO
    voz = [m for m in faltan if m in MODULOS_VOZ]
    base = [m for m in faltan if m not in MODULOS_VOZ]
    if base:
        nota("python", "FALLA", f"librerias que no se importan: {', '.join(base)}")
        return False
    nota("python", "OK", "Python de Nova con sus librerias imprescindibles")
    if voz:
        nota("voz", "AVISO", f"sin librerias de voz ({', '.join(voz)}): Nova habla con la voz del sistema")
    return True


def paso_hooks() -> bool:
    hj = GEMINI / "config" / "hooks.json"
    try:
        txt = hj.read_text(encoding="utf-8-sig")
    except OSError:
        nota("hooks", "FALLA", "no existe config/hooks.json (reglas automaticas sin registrar)")
        return False
    if "nova_hook.py" not in txt:
        nota("hooks", "FALLA", "hooks.json no tiene las reglas de Nova")
        return False
    py = py_nova() or Path(sys.executable)
    prueba = {"toolCall": {"name": "read_file", "args": {"Path": str(AG / "memory" / "tasks.md")}},
              "transcriptPath": "", "conversationId": "nova-reparar-0000", "workspacePaths": []}
    try:
        r = subprocess.run([str(py), str(CORE / "nova_hook.py")], input=json.dumps(prueba).encode(), capture_output=True,
                           timeout=60, creationflags=SIN_VENTANA)
        dec = json.loads(r.stdout.decode("utf-8", "replace")).get("decision")
    except Exception as ex:  # noqa: BLE001
        nota("hooks", "FALLA", f"el hook no responde bien: {type(ex).__name__}")
        return False
    nota("hooks", "OK", f"reglas registradas y el hook responde ({dec})")
    return True


def procesos(patron: str) -> int:
    if not WIN:
        code, out = corre(["pgrep", "-f", patron], 20)
        return len(out.split()) if code == 0 else 0
    code, out = corre(["powershell.exe", "-NoProfile", "-Command",
                       f"@(Get-CimInstance Win32_Process | Where-Object {{ $_.CommandLine -like '*{patron}*' }}).Count"], 60)
    try:
        return int(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return 0


def paso_guardian() -> bool:
    if not WIN:
        nota("guardian", "OK", "en macOS/Linux los servicios los lanza el instalador de tu sistema")
        return True
    if PRUEBA:
        nota("guardian", "AVISO", "modo prueba: no se tocan servicios ni el Inicio de Windows")
        return True
    ok = True
    inicio = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup" / "Nova_SessionGuard.vbs"
    vbs = SCRIPTS / "start_session_guard.vbs"
    if inicio.parent.is_dir() and not inicio.exists() and vbs.exists():
        shutil.copy2(vbs, inicio)
        nota("guardian", "ARREGLADO", "guardian de sesion puesto en el Inicio de Windows")
    if procesos("session_guard.ps1") == 0 and vbs.exists():
        subprocess.Popen(["wscript.exe", str(vbs)], creationflags=SIN_VENTANA)
        time.sleep(5)
        nota("guardian", "ARREGLADO" if procesos("session_guard.ps1") else "FALLA", "guardian de sesion arrancado"
             if procesos("session_guard.ps1") else "el guardian de sesion no arranca")
        ok = procesos("session_guard.ps1") > 0
    if procesos("Antigravity") == 0:
        nota("servicios", "AVISO", "Antigravity esta cerrado: el guardian de tokens, la voz y la aduana arrancan al abrirlo")
        return ok
    vivos = {}
    for _ in range(15):  # hasta ~45 s: el guardian los lanza al detectar la ventana
        vivos = {n: procesos(n) for n in ("nova_buffer_guardian.py", "nova_puente_capturas.py", "nova_voz")}
        if all(vivos.values()):
            break
        time.sleep(3)
    nombres = {"nova_buffer_guardian.py": "guardian de tokens", "nova_puente_capturas.py": "puente de adjuntos",
               "nova_voz": "voz y aduana de claves"}
    caidos = [nombres[n] for n, v in vivos.items() if not v]
    if caidos:
        nota("servicios", "FALLA", f"no arrancan: {', '.join(caidos)} (mira memory/registros/doctor.log)")
        return False
    nota("servicios", "OK", "guardian de tokens, puente de adjuntos y voz en marcha")
    return ok


# ------------------------------------------------------------------ escalada entre rondas
def subir_apuesta(ronda: int, python_mal: bool) -> None:
    """Solo se toca el Python de Nova si la comprobacion de Python FALLO (antes, un fallo de otra cosa acababa
    desmontando un Python que estaba bien)."""
    if not python_mal:
        nota("escalada", "AVISO", f"ronda {ronda}: el Python de Nova esta bien, se repiten cotejo y Doctor")
        return
    if ronda == 2 and (ENV / ".huella_nova").exists():
        (ENV / ".huella_nova").unlink()
        nota("escalada", "AVISO", "ronda 2: se reinstalan todas las librerias de Nova")
    elif ronda == 3 and ENV.exists():
        destino = ENV.with_name(f"nova_env.apartado-{datetime.datetime.now():%Y%m%d-%H%M}")
        try:
            ENV.rename(destino)
            nota("escalada", "AVISO", "ronda 3: el Python de Nova se monta de nuevo desde cero (el viejo queda apartado)")
        except OSError as ex:
            nota("escalada", "AVISO", f"no se pudo apartar nova_env ({ex.__class__.__name__}): cierra Antigravity y repite")


def informe(final_ok: bool) -> Path:
    REG.mkdir(parents=True, exist_ok=True)
    try:
        ver = json.loads((AG / "manifest_master.json").read_text(encoding="utf-8")).get("Version", "?")
    except (OSError, ValueError):
        ver = "?"
    py = py_nova()
    lineas = [f"# Nova Reparar · {datetime.datetime.now():%Y-%m-%d %H:%M}", "",
              f"- Resultado: {'TODO FUNCIONA' if final_ok else 'QUEDAN FALLOS'}",
              f"- Nova v{ver} · {platform.system()} {platform.release()} · Python del sistema {platform.python_version()}",
              f"- Python de Nova: {'si' if py else 'no'}", "", "| Paso | Estado | Detalle |", "|---|---|---|"]
    lineas += [f"| {r['paso']} | {r['estado']} | {anonimo(r['texto']).replace('|', '/')} |" for r in res]
    if not final_ok:
        lineas += ["", "Envia ESTE archivo al creador (/reportar-fallo, con --archivo): no lleva tu nombre, rutas ni claves."]
    f = REG / f"reparacion_{datetime.datetime.now():%Y%m%d_%H%M}.md"
    f.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return f


def main() -> int:
    solo = "--informe" in sys.argv
    if WIN:
        os.system("")  # activa los colores en la consola clasica de Windows
    try:
        sys.stdout.reconfigure(line_buffering=True, encoding="utf-8", errors="replace")  # progreso en vivo
    except (AttributeError, ValueError):
        pass
    print("[NOVA REPARAR] Cotejo con GitHub, Doctor y comprobaciones (hasta 3 rondas)...")
    ok = False
    python_mal = False
    for ronda in range(1, (1 if solo else RONDAS) + 1):
        print(f"--- ronda {ronda} ---")
        if ronda > 1:
            subir_apuesta(ronda, python_mal)
        pasos = [paso_python, paso_hooks, paso_guardian] if solo else \
                [paso_cotejo, paso_doctor, paso_python, paso_hooks, paso_guardian]
        resultados = {p.__name__: p() for p in pasos}
        python_mal = not resultados["paso_python"]
        if all(resultados.values()):
            ok = True
            break
    f = informe(ok)
    print(("\033[92m[NOVA REPARAR] Todo funciona.\033[0m" if ok else
           f"\033[91m[NOVA REPARAR] Quedan fallos tras {RONDAS} rondas.\033[0m Envia el informe al creador:") + f" {f}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
