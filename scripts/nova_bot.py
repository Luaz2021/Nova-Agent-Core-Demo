"""
Nova Bot (v3.4.3) - el ayudante interno de Nova para lo que Nova NO puede hacer sola.
=====================================================================================
Nova no puede tocar sus claves, sus reglas ni su instalacion (los hooks se lo impiden). Cuando hace falta, se lo
PIDE a este bot, y el bot se lo pide al USUARIO fuera del chat (una ventana o su propia consola): Nova nunca ve una
clave y no puede confirmar por el usuario.

    python nova_bot.py claves [--servicio groq]   -> ventana de claves (comprobadas antes de guardar)
    python nova_bot.py extras                     -> que opcionales hay ya (claves, IA local, pack de voz)
    python nova_bot.py instalar ia-local          -> IA local (Ollama + modelos), con confirmacion del usuario
    python nova_bot.py instalar voz               -> pack de voz (Ayla y Marina): el usuario acepta la licencia el mismo
    python nova_bot.py verificar [--desde <ts>]   -> el INSTALADOR lo usa: hook que frena de verdad + Antigravity que
                                                     carga a Nova (cerrarlo, abrirlo y esperar el primer mensaje)
    python nova_bot.py estado                     -> que claves hay (sin mostrarlas)

Lo que vuelve a Nova: lineas de texto y un JSON final, NUNCA valores de claves.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
GEMINI = Path.home() / ".gemini"
AG = GEMINI / "antigravity"
LATIDO = AG / "memory" / "registros" / "latido_nova.json"
PERFIL = AG / "memory" / "perfil_usuario.json"
WIN, MAC = os.name == "nt", sys.platform == "darwin"
ACCIONES = {
    "claves": "Abrir al usuario la ventana de claves (comprobadas antes de guardar). Nova no ve los valores.",
    "extras": "Ver que opcionales hay instalados (claves, IA local, pack de voz).",
    "instalar": "Instalar 'ia-local' o 'voz', siempre con la confirmacion del usuario.",
    "verificar": "Comprobar de punta a punta que Antigravity carga a Nova (lo usa el instalador).",
    "estado": "Ver que claves estan configuradas, sin mostrarlas.",
}


def resultado(**datos) -> None:
    print(json.dumps(datos, ensure_ascii=False), flush=True)


# ------------------------------------------------------------------------------ confirmacion del usuario
def confirmar(titulo: str, texto: str) -> bool:
    """Pregunta AL USUARIO en una ventana fuera del chat. Sin pantalla no se hace nada (Nova no puede contestar por el)."""
    try:
        import tkinter as tk
        from tkinter import messagebox
        if WIN:
            try:
                import ctypes
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except Exception:  # noqa: BLE001
                pass
        raiz = tk.Tk()
        raiz.withdraw()
        raiz.attributes("-topmost", True)
        si = messagebox.askyesno(titulo, texto, parent=raiz)
        raiz.destroy()
        return bool(si)
    except Exception:  # noqa: BLE001
        print("[BOT] No puedo abrir una ventana para pedirte permiso. Ejecutalo tu a mano (te digo la orden abajo).")
        return False


# ------------------------------------------------------------------------------ extras
def ollama_listo() -> bool:
    return shutil.which("ollama") is not None


def voz_lista() -> bool:
    base = Path.home() / "nova_voz_clon"
    return (base / "licencia_voces_aceptada.json").exists() and any((base / "voces").glob("*/voz.json"))


def extras() -> int:
    claves = []
    try:
        for linea in (GEMINI / "config" / "secrets.env").read_text(encoding="utf-8-sig").splitlines():
            if "=" in linea and not linea.lstrip().startswith("#") and linea.split("=", 1)[1].strip():
                claves.append(linea.split("=", 1)[0].strip())
    except OSError:
        pass
    resultado(claves=claves, ia_local=ollama_listo(), pack_voz=voz_lista(),
              ofrecer=[x for x, falta in (("claves", not claves), ("ia-local", not ollama_listo()),
                                          ("voz", not voz_lista())) if falta])
    return 0


# ------------------------------------------------------------------------------ instalar
def tier_del_perfil() -> str:
    try:
        return json.loads(PERFIL.read_text(encoding="utf-8-sig")).get("hardware", {}).get("tier") or "GAMA_MEDIA"
    except (OSError, ValueError):
        return "GAMA_MEDIA"


def instalar(que: str) -> int:
    if que == "ia-local":
        tier = tier_del_perfil()
        if tier == "BASICO_CLOUD_ONLY":
            print("[BOT] Tu equipo no tiene RAM o disco suficiente para la IA local: Nova trabaja solo en la nube.")
            resultado(instalar="ia-local", hecho=False, motivo="equipo_justo")
            return 1
        tam = "~12 GB" if tier == "OPTIMO_GPU" else "~6,5 GB"
        if not confirmar("Nova quiere instalar la IA local",
                         f"Nova te propone instalar la IA local (Ollama y 2 modelos, {tam} de descarga).\n"
                         "Sirve para tareas privadas y baratas en tu equipo. Puedes usar Nova igual sin ella.\n\n"
                         "¿Instalarla ahora?"):
            resultado(instalar="ia-local", hecho=False, motivo="el usuario dijo que no")
            return 1
        code = subprocess.call([sys.executable, str(AQUI / "nova_instalar_ia_local.py"), "--perfil", tier],
                               stdin=subprocess.DEVNULL)
        resultado(instalar="ia-local", hecho=code == 0)
        return code
    if que == "voz":
        script = AG / "herramientas" / "voz_clon" / ("instalar.ps1" if WIN else "instalar.sh")
        if not script.exists():
            resultado(instalar="voz", hecho=False, motivo="no esta el instalador del pack de voz")
            return 1
        orden = (["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)] if WIN
                 else ["sh", str(script)])
        if not WIN:  # la licencia la acepta el usuario escribiendo ACEPTO en SU terminal: Nova no puede hacerlo
            print("[BOT] El pack de voz pide que TU aceptes su licencia. Abre una terminal y ejecuta:\n   " + " ".join(orden))
            resultado(instalar="voz", hecho=False, motivo="lo lanza el usuario en su terminal")
            return 1
        if not confirmar("Nova quiere instalar el pack de voz",
                         "Se abrira una ventana con el instalador de las voces de Nova (Ayla y Marina, ~9 GB, GPU NVIDIA).\n"
                         "Alli tendras que leer y aceptar TU su licencia escribiendo ACEPTO.\n\n¿Abrirla?"):
            resultado(instalar="voz", hecho=False, motivo="el usuario dijo que no")
            return 1
        subprocess.Popen(orden, creationflags=subprocess.CREATE_NEW_CONSOLE)  # su propia ventana: la ve y escribe el usuario
        resultado(instalar="voz", hecho=None, nota="ventana abierta para el usuario; comprueba luego con: nova_bot.py extras")
        return 0
    print("[BOT] Puedo instalar: ia-local, voz")
    return 2


# ------------------------------------------------------------------------------ verificar (instalador)
def antigravity_abierto() -> bool:
    try:
        if WIN:
            out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Antigravity.exe", "/NH"], capture_output=True,
                                 text=True, timeout=20).stdout
            return "antigravity.exe" in out.lower()
        # por NOMBRE exacto de proceso (-x), nunca -f: el propio bot vive en ~/.gemini/antigravity/scripts y se
        # encontraria a si mismo en la linea de comandos
        return subprocess.run(["pgrep", "-ix", "antigravity"], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def hook_frena() -> tuple[bool, str]:
    """El hook instalado tiene que BLOQUEAR que Nova se reescriba a si misma (y no fallar en silencio)."""
    hook = GEMINI / "nova_core" / "nova_hook.py"
    if not hook.exists():
        return False, "no esta instalado el hook (nova_core/nova_hook.py)"
    prueba = {"toolCall": {"name": "write_to_file", "args": {"TargetFile": str(hook), "CodeContent": "x"}},
              "conversationId": "instalador-verificar", "workspacePaths": []}
    try:
        r = subprocess.run([sys.executable, str(hook)], input=json.dumps(prueba).encode(), capture_output=True, timeout=60)
        dec = json.loads(r.stdout.decode("utf-8", "replace") or "{}").get("decision")
    except Exception as ex:  # noqa: BLE001
        return False, f"el hook no contesta ({type(ex).__name__})"
    return (dec == "deny"), f"el hook contesta '{dec}' a una orden peligrosa" + ("" if dec == "deny" else " (deberia ser 'deny')")


def latido_desde(desde: float) -> bool:
    try:
        return float(json.loads(LATIDO.read_text(encoding="utf-8")).get("hora", 0)) >= desde
    except (OSError, ValueError):
        return False


def esperar(cond, minutos: float, aviso: str) -> bool:
    fin, ultimo = time.time() + minutos * 60, 0.0
    while time.time() < fin:
        if cond():
            return True
        if time.time() - ultimo > 20:
            print(f"   ... {aviso}", flush=True)
            ultimo = time.time()
        time.sleep(2)
    return cond()


def verificar(desde: float, minutos: float) -> int:
    ok_hook, msg_hook = hook_frena()
    print(f"[{'OK' if ok_hook else 'FALLA'}] Reglas de Nova: {msg_hook}", flush=True)
    if antigravity_abierto():
        print("\n[1/2] Antigravity esta ABIERTO. Para que cargue a Nova hay que reiniciarlo:\n"
              "      guarda lo que tengas y CIERRALO del todo (yo espero aqui).", flush=True)
        if not esperar(lambda: not antigravity_abierto(), 5, "esperando a que cierres Antigravity"):
            print("[AVISO] Antigravity sigue abierto. Cierralo y vuelve a abrirlo cuando puedas.")
            resultado(hook=ok_hook, antigravity="sigue_abierto")
            return 3
    print("\n[2/2] Ahora ABRE Antigravity desde su acceso directo, abre un chat y escribe:  hola Nova\n"
          "      (yo espero aqui hasta ver que Nova recibe tu mensaje)", flush=True)
    ok_nova = esperar(lambda: latido_desde(desde), minutos, "esperando tu primer mensaje a Nova en Antigravity")
    if ok_nova:
        print("[OK] Antigravity ya es Nova: ha recibido tu mensaje con sus reglas cargadas.")
    else:
        print("[SIN COMPROBAR] No he visto llegar tu mensaje a Nova. Si no has abierto Antigravity, hazlo y escribe "
              "'hola Nova'. Si lo has hecho y Nova no responde como Nova, di 'Nova, reparate'.")
    resultado(hook=ok_hook, antigravity="nova_ok" if ok_nova else "sin_comprobar")
    return 0 if (ok_hook and ok_nova) else (1 if not ok_hook else 3)


# ------------------------------------------------------------------------------ main
def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in ACCIONES:
        print("Nova Bot. Acciones:")
        for k, v in ACCIONES.items():
            print(f"  {k:10} {v}")
        return 2
    accion, resto = sys.argv[1], sys.argv[2:]
    claves = AQUI / "nova_claves.py"
    if accion == "estado":
        return subprocess.call([sys.executable, str(claves), "--estado"])
    if accion == "extras":
        return extras()
    if accion == "instalar":
        return instalar(resto[0] if resto else "")
    if accion == "verificar":
        desde = float(resto[resto.index("--desde") + 1]) if "--desde" in resto else time.time()
        minutos = float(resto[resto.index("--minutos") + 1]) if "--minutos" in resto else 10
        return verificar(desde, minutos)
    # claves: solo se aceptan --servicio y --consola. Un valor de clave NUNCA entra por aqui (ni por la linea de
    # comandos ni por stdin): lo escribe el usuario en la ventana.
    permitidos = []
    i = 0
    while i < len(resto):
        if resto[i] == "--servicio" and i + 1 < len(resto) and resto[i + 1].replace("-", "_").replace("_", "").isalnum():
            permitidos += resto[i:i + 2]
            i += 2
        elif resto[i] == "--consola":
            permitidos.append(resto[i])
            i += 1
        else:
            print(f"[BOT] Argumento no permitido: {resto[i][:20]!r}. Las claves solo las escribe el usuario en la ventana.")
            return 2
    print("[BOT] Abro al usuario la ventana de claves. Espera a que la cierre.", flush=True)
    return subprocess.call([sys.executable, str(claves), *permitidos], stdin=subprocess.DEVNULL)


if __name__ == "__main__":
    sys.exit(main())
