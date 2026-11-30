"""
Nova Bot (v3.4.3) - el ayudante interno de Nova para lo que Nova NO puede hacer sola.
=====================================================================================
Nova no puede tocar sus claves, sus reglas ni su instalacion (los hooks se lo impiden). Cuando hace falta, se lo
PIDE a este bot, y el bot se lo pide al USUARIO en una ventana fuera del chat: Nova nunca ve el valor y no puede
confirmar por el usuario.

    python nova_bot.py claves                  -> ventana con todas las claves
    python nova_bot.py claves --servicio groq  -> solo esa (gemini, groq, youtube, pexels, trello, gamma...)
    python nova_bot.py estado                  -> que claves hay puestas (sin mostrarlas) y que sabe hacer el bot

Lo que vuelve a Nova: una linea JSON con lo que cambio, NUNCA los valores.
Proximas fases del bot: instalar lo opcional (IA local, pack de voz) y reparar, siempre con permiso del usuario.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ACCIONES = {
    "claves": "Abrir al usuario la ventana de claves (comprobadas antes de guardar). Nova no ve los valores.",
    "estado": "Ver que claves estan configuradas, sin mostrarlas.",
}


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in ACCIONES:
        print("Nova Bot. Acciones:")
        for k, v in ACCIONES.items():
            print(f"  {k:8} {v}")
        return 2
    accion, resto = sys.argv[1], sys.argv[2:]
    claves = AQUI / "nova_claves.py"
    if accion == "estado":
        return subprocess.call([sys.executable, str(claves), "--estado"])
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
