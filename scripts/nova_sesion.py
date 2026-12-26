"""Guardian de sesion de Nova en macOS y Linux: lo mismo que session_guard.ps1 en Windows.

  Al ABRIR Antigravity    pasa el Doctor y, si Nova Sync esta configurado, "sincroniza" (bajar).
  Mientras esta abierto   mantiene en marcha adjuntos, memoria y voz, y atiende los pedidos de sync (memory/pedir_sync.json).
  Al CERRARLO             apaga esas piezas, guarda la conversacion y, si Nova Sync esta configurado, sube los cambios.

    python nova_sesion.py                     se queda vigilando (uno solo por equipo)
    python nova_sesion.py --instalar          lo deja puesto al iniciar sesion (launchd / systemd de usuario); LO EJECUTA EL USUARIO
    python nova_sesion.py --quitar
    python nova_sesion.py --guardar           solo guarda la sesion (lo usa tambien session_guard.ps1 en Windows)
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

SCRIPTS = Path(__file__).resolve().parent
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS.parents[1] / "nova_core")]
import nova_comun  # noqa: E402
import nova_lanzar  # noqa: E402
import nova_rutas  # noqa: E402

AG = nova_comun.ANTIGRAVITY
MEM = AG / "memory"
PEDIDO, RESULTADO = MEM / "pedir_sync.json", MEM / "sync_resultado.txt"
VOZ_APAGADA = AG / "voice_cache" / "voz_apagada.flag"
MODOS = ("bajar", "subir", "espejo", "estado", "configurar")
FALLOS_MAX = 3  # una pieza que no arranca en este equipo no se reintenta sin fin
TAREA = nova_comun.Tarea("sesion", (nova_comun.python_nova(False), Path(__file__).resolve()), al_iniciar=True)


def corre(script: Path, *args: str, limite: int = 900) -> str:
    if not script.is_file():
        return ""
    try:
        r = subprocess.run([str(nova_comun.python_nova()), str(script), *args], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=limite, env={**os.environ, "PYTHONIOENCODING": "utf-8"}, **nova_comun.sin_ventana())
        return (r.stdout + r.stderr).strip()
    except (OSError, subprocess.SubprocessError) as e:
        return f"no ha terminado: {e}"


# ------------------------------------------------------------------ Antigravity
def es_antigravity(nombre: str, orden: list[str]) -> bool:
    """El programa principal. Sus auxiliares (--type=..., sidecar) pueden quedarse vivos al cerrarlo: no cuentan."""
    if nombre.lower() not in ("antigravity", "antigravity-ide", "antigravity ide"):
        return False
    return not any(a.startswith("--type=") or "sidecar_sdk" in a for a in orden)


def antigravity_abierto() -> bool:
    try:
        import psutil
    except ImportError:
        return subprocess.run(["pgrep", "-ix", "antigravity"], capture_output=True, timeout=20).returncode == 0
    return any(es_antigravity(p.info["name"] or "", p.info["cmdline"] or []) for p in psutil.process_iter(["name", "cmdline"]))


def actualizando() -> bool:
    try:
        import nova_actualizando
        return bool(nova_actualizando.en_marcha())
    except ImportError:
        return False


# ------------------------------------------------------------------ piezas
def hay_clave_gemini() -> bool:
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        return True
    try:
        import nova_claves
        return bool(nova_claves.clave("GEMINI_API_KEY", "GOOGLE_API_KEY"))
    except (ImportError, OSError):
        return False


def piezas_que_tocan() -> list[str]:
    """La aduana (adjuntos y claves) va SIEMPRE, aunque la voz este apagada o no se pueda usar."""
    piezas, apagada = ["adjuntos", "memoria"], VOZ_APAGADA.exists()
    live = nova_lanzar.PIEZAS["voz_live"][1].is_file() and hay_clave_gemini()
    if nova_lanzar.PIEZAS["voz"][1].is_file():
        piezas.append("aduana" if live or apagada else "voz")
    if live and not apagada:
        piezas.append("voz_live")
    return piezas


def mantener(fallos: dict[str, int]) -> None:
    tocan = piezas_que_tocan()
    for p in {"voz", "aduana"} - set(tocan):  # son el mismo programa: al cambiar de una a otra se para la que sobra
        nova_lanzar.parar(p)
    for p in tocan:
        if fallos.get(p, 0) < FALLOS_MAX and not nova_lanzar.en_marcha(p) and not nova_lanzar.lanzar(p)["ok"]:
            fallos[p] = fallos.get(p, 0) + 1


def apagar() -> None:
    for p in ("voz_live", "voz", "aduana", "adjuntos", "memoria"):
        nova_lanzar.parar(p)
    VOZ_APAGADA.unlink(missing_ok=True)
    corre(SCRIPTS / "nova_mcp.py", "apagar", limite=60)


# ------------------------------------------------------------------ sync
def sync_configurado() -> bool:
    return (nova_comun.NOVA_HOME / "config" / "nova_sync.json").is_file()


def sincronizar(modo: str, extra: list[str] | None = None) -> None:
    texto = corre(SCRIPTS / "nova_sync.py", modo, *(extra or []))
    MEM.mkdir(parents=True, exist_ok=True)
    RESULTADO.write_text(texto + "\n[FIN]", encoding="utf-8")


def leer_pedido() -> tuple[str, list[str]] | None:
    """Lista blanca: lo pide Nova desde el chat, asi que --forzar y desconectar no pasan nunca."""
    if not PEDIDO.is_file():
        return None
    try:
        d = json.loads(PEDIDO.read_text(encoding="utf-8-sig"))
        modo, args = d.get("modo"), [str(a) for a in d.get("args") or []]
    except (OSError, ValueError, AttributeError, TypeError):
        modo, args = None, []
    PEDIDO.unlink(missing_ok=True)
    extra, i = [], 0
    while i < len(args):
        if args[i] in ("--carpeta", "--nombre") and i + 1 < len(args):
            extra += args[i:i + 2]
            i += 1
        elif args[i] in ("--si", "--simular"):
            extra.append(args[i])
        i += 1
    return (modo, extra) if modo in MODOS else None


def atender_pedido() -> None:
    if pedido := leer_pedido():
        sincronizar(*pedido)


# ------------------------------------------------------------------ guardado al cerrar
def guardar_sesion() -> str:
    """Puente de contexto, resumen semanal y copia en crudo de la ultima conversacion."""
    corre(SCRIPTS / "nova_buffer_guardian.py", "--silent", limite=120)
    corre(SCRIPTS / "nova_revisor.py", "--recolectar", "--si-toca", limite=300)
    crudos = [f for f in (AG / "brain").glob("*/.system_generated/logs/transcript.jsonl") if f.is_file()]
    if not crudos:
        return "sin conversaciones que guardar"
    ultima = max(crudos, key=lambda f: f.stat().st_mtime)
    conv = ultima.parents[2].name
    nota = ("# Checkpoint de rescate automatico (cierre de sesion)\n"
            f"- **Fecha de guardado:** {datetime.datetime.now():%Y-%m-%d %H:%M:%S}\n- **Equipo:** {platform.node()}\n"
            f"- **ID de la conversacion:** {conv}\n- **Copia en crudo:** last_session_raw.jsonl (en esta carpeta)\n")
    for carpeta, nombre in ((AG / "emergency_backup", "checkpoint_sesion_actual.md"),
                            (nova_rutas.memoria_viva_dir() / "emergency_checkpoints", "last_session_checkpoint.md")):
        carpeta.mkdir(parents=True, exist_ok=True)
        nuevo = carpeta / "last_session_raw.jsonl.nuevo"  # primero entero y luego el cambio: un corte no deja media copia
        shutil.copyfile(ultima, nuevo)
        os.replace(nuevo, carpeta / "last_session_raw.jsonl")
        (carpeta / nombre).write_text(nota, encoding="utf-8")
    return f"guardada la conversacion {conv}"


# ------------------------------------------------------------------ vigilancia
def candado():
    """Un solo guardian. El sistema lo suelta solo si el proceso muere. None = ya hay otro."""
    f = AG / "nova_sesion.lock"
    f.parent.mkdir(parents=True, exist_ok=True)
    h = f.open("a+")
    try:
        if sys.platform == "win32":
            import msvcrt
            h.seek(0)
            msvcrt.locking(h.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(h, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        h.close()
        return None
    return h


def una_sesion(abierto=antigravity_abierto, pausa: float = 3.0) -> None:
    """Desde que Antigravity se abre hasta que se cierra (3 miradas seguidas sin verlo)."""
    if not actualizando():
        nova_comun.lanzar_fondo([nova_comun.python_nova(), SCRIPTS / "nova_doctor.py", "--reparar"], nova_lanzar.registro("doctor_al_abrir"))
        if sync_configurado():
            sincronizar("bajar")
    fallos: dict[str, int] = {}
    ausente = vuelta = 0
    while ausente < 3:
        ausente = 0 if abierto() else ausente + 1
        if not ausente:
            if vuelta % 5 == 0 and not actualizando():  # el actualizador cambia estos archivos: mientras, no se relanzan
                mantener(fallos)
            atender_pedido()
            vuelta += 1
        time.sleep(pausa)
    apagar()
    guardar_sesion()
    if sync_configurado() and not actualizando():
        sincronizar("subir")


def vigilar() -> int:
    h = candado()
    if h is None:
        return 0
    with h:
        apagar_restos = True
        while True:
            if antigravity_abierto():
                try:
                    una_sesion()
                except OSError as e:  # disco lleno, un archivo ocupado...: se apunta y se sigue vigilando
                    with nova_lanzar.registro("sesion").open("a", encoding="utf-8") as f:
                        f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {e}\n")
                apagar_restos = True
            elif apagar_restos:  # piezas que quedaron de una sesion anterior
                apagar()
                apagar_restos = False
            time.sleep(2)


def main(argv: list[str]) -> int:
    if argv == ["--guardar"]:
        print(f"[SESION] {guardar_sesion()}")
        return 0
    if sys.platform == "win32":
        print("[SESION] En Windows esto lo hace session_guard.ps1 (lo pone el instalador). Aqui solo vale --guardar.")
        return 2
    if argv == ["--instalar"]:
        bien, detalle = nova_comun.instalar_tarea(TAREA)
        print(f"[SESION] {'Guardian puesto al iniciar sesion' if bien else f'No se pudo poner: {detalle}'}")
        return 0 if bien else 1
    if argv == ["--quitar"]:
        nova_comun.quitar_tarea(TAREA)
        print("[SESION] Guardian quitado")
        return 0
    if argv:
        print(__doc__)
        return 2
    return vigilar()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
