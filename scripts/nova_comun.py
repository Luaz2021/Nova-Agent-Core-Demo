"""
Nova Comun - utilidades compartidas multiplataforma (Windows / macOS / Linux)
=============================================================================
- nombre_usuario(): lee el nombre de ~/.gemini/antigravity/memory/perfil_usuario.json (lo crea el instalador).
- notificar(titulo, mensaje): aviso de escritorio (toast en Windows, osascript en macOS, notify-send en Linux).
- pitido(): aviso sonoro corto (winsound en Windows, campana de terminal en el resto).
- hablar(texto): voz del sistema (SAPI en Windows, say en macOS, spd-say / espeak-ng / espeak en Linux).
- v4.0: rutas (NOVA_HOME, datos_locales, datos_antigravity), Python del entorno (python_entorno, python_nova), procesos sin
  ventana (sin_ventana, lanzar_fondo, pid_vivo, matar_arbol, abrir) y tareas en segundo plano (instalar_tarea,
  quitar_tarea, tarea_instalada): Programador de tareas / Inicio en Windows, launchd en macOS y systemd de usuario en Linux.
Todo es "mejor esfuerzo": si algo no existe en el equipo, se ignora sin romper a quien lo llama.
"""

from __future__ import annotations

import json
import os
import plistlib
import re
import shutil
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

NOVA_HOME = Path(os.environ.get("NOVA_HOME", "").strip() or Path.home() / ".gemini")
ANTIGRAVITY = NOVA_HOME / "antigravity"
PERFIL = ANTIGRAVITY / "memory" / "perfil_usuario.json"
_SIN_VENTANA = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW


def nombre_usuario(defecto: str = "") -> str:
    """Nombre con el que Nova llama al usuario ('' si no hay perfil)."""
    try:
        nombre = str(json.loads(PERFIL.read_text(encoding="utf-8-sig")).get("nombre", "")).strip()
        return nombre or defecto
    except (OSError, ValueError, AttributeError):
        return defecto


def _lanzar(cmd: list[str]) -> None:
    try:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=_SIN_VENTANA)
    except OSError:
        pass


def _ps_texto(t: str) -> str:
    """Texto seguro para meterlo entre comillas simples de PowerShell."""
    return t.replace("'", "''").replace("\n", " ")


def notificar(titulo: str, mensaje: str) -> None:
    if sys.platform == "win32":
        t, m = _ps_texto(titulo), _ps_texto(mensaje)
        ps = (
            "try { "
            "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null; "
            "$tpl = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02); "
            "$n = $tpl.GetElementsByTagName('text'); "
            f"$n.Item(0).AppendChild($tpl.CreateTextNode('{t}')) > $null; "
            f"$n.Item(1).AppendChild($tpl.CreateTextNode('{m}')) > $null; "
            "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Google.AntigravityIDE').Show("
            "[Windows.UI.Notifications.ToastNotification]::new($tpl)) "
            "} catch { "
            "Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing; "
            "$i = New-Object System.Windows.Forms.NotifyIcon; $i.Icon = [System.Drawing.SystemIcons]::Warning; $i.Visible = $true; "
            f"$i.ShowBalloonTip(7000, '{t}', '{m}', [System.Windows.Forms.ToolTipIcon]::Warning); Start-Sleep -Seconds 7; $i.Dispose() }}"
        )
        _lanzar(["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps])
    elif sys.platform == "darwin":
        # json.dumps da una cadena con comillas dobles y escapes validos para AppleScript
        _lanzar(["osascript", "-e", f"display notification {json.dumps(mensaje)} with title {json.dumps(titulo)}"])
    elif shutil.which("notify-send"):
        _lanzar(["notify-send", "-u", "normal", titulo, mensaje])


def pitido() -> None:
    if sys.platform == "win32":
        try:
            import winsound
            winsound.Beep(880, 180)
            winsound.Beep(1175, 240)
            return
        except (ImportError, RuntimeError):
            pass
    try:
        sys.stdout.write("\a")
        sys.stdout.flush()
    except (OSError, ValueError):
        pass


# ------------------------------------------------------------------ v3.2: pack de voz (Ayla / Marina)
VOZ_SERVIDOR = "http://127.0.0.1:5010"
VOZ_BASE = Path.home() / "nova_voz_clon"
CLONADOR = Path.home() / ".gemini" / "antigravity" / "herramientas" / "voz_clon" / "clonador.py"


def pack_voz_instalado() -> bool:
    """Pack de voz montado en este equipo Y licencia de las voces aceptada (LICENCIA_VOCES.md)."""
    py = VOZ_BASE / "env_fq" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    return py.exists() and (VOZ_BASE / "licencia_voces_aceptada.json").exists() and CLONADOR.exists()


def _servidor_voz_vivo() -> bool:
    import urllib.request
    try:
        with urllib.request.urlopen(VOZ_SERVIDOR + "/", timeout=0.6) as r:
            return r.status == 200
    except Exception:
        return False


def arrancar_servidor_voz() -> None:
    """Un SOLO servidor de voces (si hubiera dos se pisarian la GPU). Tarda 1-2 min en cargar el modelo."""
    import time
    marca = VOZ_BASE / "servidor_arrancando.txt"
    try:
        if marca.exists() and time.time() - marca.stat().st_mtime < 180:
            return  # ya se esta arrancando
        marca.write_text(str(time.time()), encoding="utf-8")
    except OSError:
        return
    if sys.platform == "win32":
        pyw = VOZ_BASE / "env_fq" / "Scripts" / "pythonw.exe"
        _lanzar([str(pyw if pyw.exists() else VOZ_BASE / "env_fq" / "Scripts" / "python.exe"), str(CLONADOR),
                 "servidor", "--inactivo", "900"])
    else:
        try:
            subprocess.Popen([str(VOZ_BASE / "env_fq" / "bin" / "python"), str(CLONADOR), "servidor", "--inactivo", "900"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        except OSError:
            pass


def _hablar_con_pack(texto: str, rol: str) -> bool:
    """Ayla (rol 'nova') o Marina (roles 'guardian' y 'videos') por el servidor local. False = usar la voz del sistema."""
    if not pack_voz_instalado():
        return False
    if not _servidor_voz_vivo():
        arrancar_servidor_voz()
        return False
    import threading
    import urllib.request

    def pedir():
        try:
            datos = json.dumps({"voz": rol, "texto": texto}).encode("utf-8")
            req = urllib.request.Request(VOZ_SERVIDOR + "/hablar", data=datos, headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=180).read()
        except Exception:
            pass
    threading.Thread(target=pedir).start()  # no bloquea a quien llama; el proceso espera a que termine de hablar
    return True


def hablar(texto: str, rol: str = "nova") -> None:
    """v3.2: con el pack de voz, Ayla (rol 'nova') o Marina ('guardian', 'videos'); si no, la voz del sistema. No bloquea."""
    texto = (texto or "").strip()[:300]
    if not texto:
        return
    if _hablar_con_pack(texto, rol):
        return
    if sys.platform == "win32":
        ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              f"$s.Speak('{_ps_texto(texto)}')")
        _lanzar(["powershell.exe", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps])
    elif sys.platform == "darwin":
        _lanzar(["say", texto])
    else:
        for prog, args in (("spd-say", ["-l", "es"]), ("espeak-ng", ["-v", "es"]), ("espeak", ["-v", "es"])):
            if shutil.which(prog):
                _lanzar([prog, *args, texto])
                return


# ------------------------------------------------------------------ v4.0: rutas de cada sistema
def casa_real() -> Path:
    """La carpeta del usuario segun el SISTEMA, aunque HOME o USERPROFILE digan otra cosa."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes
        nucleo, avanzado, perfil = (ctypes.WinDLL(x) for x in ("kernel32", "advapi32", "userenv"))
        nucleo.GetCurrentProcess.restype = wintypes.HANDLE
        ficha = wintypes.HANDLE()
        if avanzado.OpenProcessToken(wintypes.HANDLE(nucleo.GetCurrentProcess()), 0x0008, ctypes.byref(ficha)):  # TOKEN_QUERY
            largo = wintypes.DWORD(1024)
            texto = ctypes.create_unicode_buffer(largo.value)
            bien = perfil.GetUserProfileDirectoryW(ficha, texto, ctypes.byref(largo))
            nucleo.CloseHandle(ficha)
            if bien:
                return Path(texto.value)
        return Path.home()
    import pwd
    try:
        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError:  # usuario sin ficha (algunos contenedores)
        return Path.home()


def casa_de_pruebas() -> bool:
    """True con un HOME de mentira o en modo pruebas. Ahi no se tocan variables de usuario, tareas ni el inicio del
    sistema: son del equipo, no del HOME, y un test los cambiaria de verdad."""
    if os.environ.get("NOVA_PRUEBAS") or os.environ.get("NOVA_DOCTOR_SIN_PS"):
        return True
    try:
        return os.path.normcase(Path.home().resolve()) != os.path.normcase(casa_real().resolve())
    except OSError:
        return True


def datos_locales() -> Path:
    """Carpeta de datos de Nova que nunca se sincroniza (compilaciones, caches). No la crea."""
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "Nova"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Nova"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "nova"


def datos_antigravity() -> Path:
    """Carpeta de datos de la aplicacion Antigravity (perfil, DevToolsActivePort)."""
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "Antigravity"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Antigravity"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "Antigravity"


def python_entorno(entorno: Path | str, ventana: bool = True) -> Path | None:
    """Python de un entorno virtual: Scripts\\python.exe en Windows, bin/python en el resto. None si no esta.
    ventana=False pide pythonw.exe (solo existe en Windows; si falta, el python normal)."""
    base = Path(entorno)
    if sys.platform == "win32":
        nombres = ["Scripts/python.exe"] if ventana else ["Scripts/pythonw.exe", "Scripts/python.exe"]
    else:
        nombres = ["bin/python3", "bin/python"]
    return next((base / n for n in nombres if (base / n).is_file()), None)


def python_nova(ventana: bool = True) -> Path:
    """El Python propio de Nova; sin entorno montado, el que ejecuta esto (nunca "python" del PATH)."""
    propio = python_entorno(NOVA_HOME / "nova_env", ventana)
    if propio:
        return propio
    yo = Path(sys.executable)
    if sys.platform == "win32":
        otro = yo.with_name("python.exe" if ventana else "pythonw.exe")
        if otro.is_file():
            return otro
    return yo


# ------------------------------------------------------------------ v4.0: procesos
def sin_ventana() -> dict:
    """Argumentos de subprocess para que no salga una consola: subprocess.run(cmd, **sin_ventana())."""
    return {"creationflags": _SIN_VENTANA} if sys.platform == "win32" else {}


def lanzar_fondo(cmd: list, registro: Path | str | None = None, cwd: Path | str | None = None,
                 entorno: dict | None = None) -> subprocess.Popen:
    """Proceso suelto que sigue vivo al cerrarse quien lo lanza. Con `registro`, su salida y sus errores van a ese
    archivo (si no, un fallo al arrancar no deja rastro). Lanza OSError si el programa no existe."""
    extra: dict = {}
    if sys.platform == "win32":
        extra["creationflags"] = _SIN_VENTANA | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        extra["start_new_session"] = True
    salida = subprocess.DEVNULL
    if registro is not None:
        registro = Path(registro)
        registro.parent.mkdir(parents=True, exist_ok=True)
        salida = registro.open("ab")
    try:
        return subprocess.Popen([str(c) for c in cmd], stdin=subprocess.DEVNULL, stdout=salida, stderr=salida,
                                cwd=str(cwd) if cwd else None, env=entorno, close_fds=True, **extra)
    finally:
        if registro is not None:
            salida.close()  # el hijo ya tiene su copia


def pid_vivo(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = ctypes.c_void_p
        h = k.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ctypes.get_last_error() == 5  # acceso denegado = existe
        codigo = ctypes.c_ulong()
        k.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(codigo))
        k.CloseHandle(ctypes.c_void_p(h))
        return codigo.value == 259  # STILL_ACTIVE
    try:  # si lo lanzo este mismo programa y ya acabo, sigue saliendo como vivo hasta que se recoge
        if os.waitpid(int(pid), os.WNOHANG)[0] == int(pid):
            return False
    except OSError:
        pass
    try:
        os.kill(int(pid), 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def matar_arbol(pid: int) -> None:
    """Para un proceso y sus hijos. En macOS/Linux el proceso tiene que venir de lanzar_fondo (grupo propio): si comparte
    grupo con quien llama, se para solo ese proceso."""
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(int(pid))], capture_output=True, timeout=20, **sin_ventana())
        return
    try:
        grupo = os.getpgid(int(pid))
        if grupo != os.getpgrp():
            os.killpg(grupo, signal.SIGKILL)
        else:
            os.kill(int(pid), signal.SIGKILL)
    except OSError:
        pass


def abrir(ruta: Path | str) -> bool:
    """Abre un archivo, carpeta o enlace con el programa del sistema."""
    try:
        if sys.platform == "win32":
            os.startfile(str(ruta))  # type: ignore[attr-defined]
            return True
        programa = "open" if sys.platform == "darwin" else shutil.which("xdg-open")
        if not programa:
            return False
        subprocess.Popen([programa, str(ruta)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError:
        return False


# ------------------------------------------------------------------ v4.0: tareas en segundo plano
@dataclass(frozen=True)
class Tarea:
    """Que se lanza y cuando: al iniciar sesion, cada N minutos o a una hora fija. Hace falta exactamente uno."""
    nombre: str
    cmd: tuple
    al_iniciar: bool = False
    cada_min: int = 0
    hora: str = ""  # "HH:MM"

    def __post_init__(self):
        if not re.fullmatch(r"[a-z0-9_-]{1,40}", self.nombre):
            raise ValueError("nombre de tarea: solo minusculas, numeros, - y _")
        if sum((bool(self.al_iniciar), bool(self.cada_min), bool(self.hora))) != 1:
            raise ValueError("elige solo uno: al_iniciar, cada_min u hora")
        if self.hora and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", self.hora):
            raise ValueError("hora con formato HH:MM")
        if self.cada_min and not 1 <= self.cada_min <= 1439:
            raise ValueError("cada_min entre 1 y 1439")


def _vbs_oculto(cmd: tuple) -> str:
    linea = subprocess.list2cmdline([str(c) for c in cmd]).replace('"', '""')
    return f'CreateObject("WScript.Shell").Run "{linea}", 0, False\r\n'


def archivos_tarea(t: Tarea, sistema: str | None = None) -> dict[Path, bytes]:
    """Los archivos que describen la tarea en cada sistema (sin escribir nada: asi se puede probar desde cualquiera)."""
    sistema = sistema or sys.platform
    cmd = [str(c) for c in t.cmd]
    if sistema == "win32":
        if t.al_iniciar:  # carpeta Inicio: no pide administrador (una tarea ONLOGON si)
            inicio = Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming") / "Microsoft/Windows/Start Menu/Programs/Startup"
            return {inicio / f"Nova_{t.nombre}.vbs": _vbs_oculto(t.cmd).encode("utf-16")}
        return {datos_locales() / "tareas" / f"{t.nombre}.vbs": _vbs_oculto(t.cmd).encode("utf-16")}
    if sistema == "darwin":
        plist: dict = {"Label": f"nova.{t.nombre}", "ProgramArguments": cmd, "ProcessType": "Background"}
        if t.al_iniciar:
            plist["RunAtLoad"] = True
        elif t.cada_min:
            plist["StartInterval"] = t.cada_min * 60
        else:
            plist["StartCalendarInterval"] = {"Hour": int(t.hora[:2]), "Minute": int(t.hora[3:])}
        return {Path.home() / "Library/LaunchAgents" / f"nova.{t.nombre}.plist": plistlib.dumps(plist)}
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd/user"
    # systemd: % es especial en las unidades y $ en ExecStart
    orden = " ".join('"' + c.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$") + '"' for c in cmd)
    servicio = f"[Unit]\nDescription=Nova: {t.nombre}\n\n[Service]\nType={'simple' if t.al_iniciar else 'oneshot'}\nExecStart={orden}\n"
    if t.al_iniciar:
        return {base / f"nova-{t.nombre}.service": (servicio + "\n[Install]\nWantedBy=default.target\n").encode()}
    cuando = f"OnActiveSec={t.cada_min}min\nOnUnitActiveSec={t.cada_min}min" if t.cada_min else f"OnCalendar=*-*-* {t.hora}:00\nPersistent=true"
    reloj = f"[Unit]\nDescription=Nova: {t.nombre}\n\n[Timer]\n{cuando}\n\n[Install]\nWantedBy=timers.target\n"
    return {base / f"nova-{t.nombre}.service": servicio.encode(), base / f"nova-{t.nombre}.timer": reloj.encode()}


def _ordenes_tarea(t: Tarea, quitar: bool = False, sistema: str | None = None) -> list[list[str]]:
    sistema = sistema or sys.platform
    archivos = list(archivos_tarea(t, sistema))
    if sistema == "win32":
        if t.al_iniciar:
            return []
        if quitar:
            return [["schtasks", "/Delete", "/TN", f"Nova\\{t.nombre}", "/F"]]
        cuando = ["/SC", "MINUTE", "/MO", str(t.cada_min)] if t.cada_min else ["/SC", "DAILY", "/ST", t.hora]
        return [["schtasks", "/Create", "/TN", f"Nova\\{t.nombre}", "/TR", f'wscript.exe "{archivos[0]}"', *cuando, "/F"]]
    if sistema == "darwin":
        dominio = f"gui/{os.getuid() if hasattr(os, 'getuid') else 0}"
        fuera = ["launchctl", "bootout", f"{dominio}/nova.{t.nombre}"]
        return [fuera] if quitar else [fuera, ["launchctl", "bootstrap", dominio, str(archivos[0])]]
    unidad = archivos[-1].name
    if quitar:
        return [["systemctl", "--user", "disable", "--now", unidad]]
    ordenes = [["systemctl", "--user", "daemon-reload"], ["systemctl", "--user", "enable", "--now", unidad]]
    # enable --now no reinicia lo que ya corria: tras una actualizacion seguiria el programa viejo (launchd si lo cambia)
    return [*ordenes, ["systemctl", "--user", "restart", unidad]] if t.al_iniciar else ordenes


def instalar_tarea(t: Tarea) -> tuple[bool, str]:
    """Deja la tarea puesta en ESTE equipo (la reemplaza si ya estaba). Devuelve (bien, detalle)."""
    if casa_de_pruebas():
        return False, "casa de pruebas: no se tocan las tareas del equipo"
    try:
        for ruta, datos in archivos_tarea(t).items():
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_bytes(datos)
        for orden in _ordenes_tarea(t):
            r = subprocess.run(orden, capture_output=True, text=True, timeout=30, **sin_ventana())
            if r.returncode != 0 and "bootout" not in orden:  # bootout falla si aun no estaba: es normal
                return False, (r.stderr or r.stdout or f"codigo {r.returncode}").strip()[:300]
    except (OSError, subprocess.SubprocessError) as e:
        return False, str(e)
    return True, "puesta"


def quitar_tarea(t: Tarea) -> None:
    if casa_de_pruebas():
        return
    for orden in _ordenes_tarea(t, quitar=True):
        try:
            subprocess.run(orden, capture_output=True, timeout=30, **sin_ventana())
        except (OSError, subprocess.SubprocessError):
            pass
    for ruta in archivos_tarea(t):
        ruta.unlink(missing_ok=True)


def tarea_instalada(t: Tarea) -> bool:
    return all(r.is_file() for r in archivos_tarea(t))
