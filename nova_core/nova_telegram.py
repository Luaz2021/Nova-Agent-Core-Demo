"""nova_telegram: envio de alertas de produccion por Telegram (16/12/2026).

Token y chat_id SOLO desde el cofre (nova_claves): TELEGRAM_BOT_TOKEN y TELEGRAM_CHAT_ID. Nunca se imprimen ni se
guardan. Si faltan, `enviar` lo dice y devuelve False: quien llama sigue sin alertar, nunca falla por eso.
Para pruebas: NOVA_TELEGRAM_FALSO=<ruta> anade el texto como linea a ese archivo en vez de enviar.

CLI:  python nova_telegram.py prueba
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

AQUI = Path(__file__).resolve().parent
LIB = AQUI.parent / "antigravity" / "scripts"
PREFIJO = "[Nova · produccion]"
SIN_CONFIGURAR = ("Telegram sin configurar: faltan TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID en el cofre "
                  "(guardian_claves.py nueva ...)")
MAX_TEXTO = 3900


def _clave(nombre: str) -> str | None:
    try:
        if str(LIB) not in sys.path:
            sys.path.insert(0, str(LIB))
        import nova_claves
        return nova_claves.clave(nombre)
    except Exception:
        return None


def configurado() -> tuple[bool, str]:
    if os.environ.get("NOVA_TELEGRAM_FALSO"):
        return True, "modo prueba (NOVA_TELEGRAM_FALSO)"
    if _clave("TELEGRAM_BOT_TOKEN") and _clave("TELEGRAM_CHAT_ID"):
        return True, "Telegram configurado"
    return False, SIN_CONFIGURAR


def texto_alerta(proyecto: str, mensaje: str) -> str:
    return f"{PREFIJO} {proyecto}: {mensaje}"


def _sanear(texto: str, *secretos: str | None) -> str:
    """Quita token y cualquier URL del mensaje de error (las excepciones de urllib incluyen la URL completa)."""
    t = str(texto)
    for s in secretos:
        if s:
            t = t.replace(s, "***")
    t = re.sub(r"https?://\S+", "<url>", t)
    t = re.sub(r"bot\d+:[\w-]+", "bot***", t)
    return t[:200]


def enviar(texto: str, abrir=None) -> tuple[bool, str]:
    """Manda `texto`. `abrir` (opcional) sustituye a urllib.request.urlopen: abrir(request, timeout=10)."""
    texto = str(texto)[:MAX_TEXTO]
    falso = os.environ.get("NOVA_TELEGRAM_FALSO")
    if falso:
        try:
            with open(falso, "a", encoding="utf-8") as f:
                f.write(texto.replace("\n", " ⏎ ") + "\n")
            return True, "alerta registrada en el archivo de prueba"
        except OSError as e:
            return False, f"No se pudo escribir el archivo de prueba: {type(e).__name__}"
    token = _clave("TELEGRAM_BOT_TOKEN")
    chat = _clave("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return False, SIN_CONFIGURAR
    try:
        datos = urllib.parse.urlencode({"chat_id": chat, "text": texto, "disable_web_page_preview": "true"}).encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=datos, method="POST")
        with (abrir or urllib.request.urlopen)(req, timeout=10) as r:
            cuerpo = r.read().decode("utf-8", "replace")
        try:
            ok = bool(json.loads(cuerpo).get("ok"))
        except ValueError:
            ok = False
        return (True, "alerta enviada por Telegram") if ok else (False, "Telegram no aceptó el mensaje")
    except urllib.error.HTTPError as e:
        return False, f"No se pudo enviar a Telegram: HTTP {e.code}"
    except Exception as e:
        return False, f"No se pudo enviar a Telegram: {type(e).__name__}: {_sanear(e, token, chat)}"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] != ["prueba"]:
        print("Uso: python nova_telegram.py prueba   (manda 'Prueba de alertas de Nova')")
        return 2
    ok, msg = enviar("Prueba de alertas de Nova")
    print(msg)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
