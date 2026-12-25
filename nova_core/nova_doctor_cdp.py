"""Nova Doctor - comprobacion de la aduana de adjuntos y la mascota DENTRO de Antigravity (11/11/2026, Claude).

Lo usa antigravity/scripts/nova_doctor.ps1. Habla con Antigravity por CDP (el mismo canal que usa nova_voz.py) y mira
si la ventana del chat tiene window.novaAduana (la aduana) y la mascota inyectadas.
Imprime UNA linea JSON: {"antigravity": bool, "aduana": bool, "mascota": bool, "ventanas": n, "estado": "...",
"error": "..."}
15/12 (Claude, Antigravity 2.41.1): "estado" dice POR QUE no esta la aduana, para que el Doctor lo cuente:
  ok             la aduana esta inyectada en el chat
  sin_puerto     Antigravity cerrado o abierto SIN --remote-debugging-port (no hay DevToolsActivePort o no escucha)
  puerto_colgado el puerto existe pero no contesta: Antigravity colgado o a medio cerrar (le queda 1 proceso zombi)
  sin_chat       Antigravity contesta pero no hay ventana del chat cargada (pagina en blanco: la carga fallo)
  no_evalua      hay ventana pero no ejecuta nada (Runtime.evaluate no responde)
  sin_aduana     la ventana evalua pero no tiene la aduana (nova_voz.py --solo-aduana no corre o no se engancho)
Solo lee: no cambia nada en Antigravity.
"""
from __future__ import annotations

import json
import os
import socket
import sys
import time
import urllib.request
from pathlib import Path

EXPR = ("JSON.stringify({aduana: typeof window.novaAduana === 'function', "
        "mascota: !!document.querySelector('[id*=nova],[class*=nova-mascota]')})")


def evaluar(ws_url: str, websocket) -> dict:
    """Runtime.evaluate en una pagina, esperando SU respuesta (no un evento) como mucho 5 s."""
    ws = websocket.create_connection(ws_url, timeout=5, suppress_origin=True)
    try:
        ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {"expression": EXPR, "returnByValue": True}}))
        fin = time.time() + 5
        while time.time() < fin:
            r = json.loads(ws.recv())
            if r.get("id") == 1:
                return json.loads(r.get("result", {}).get("result", {}).get("value") or "{}")
        raise TimeoutError("sin respuesta")
    finally:
        ws.close()


def _datos_antigravity() -> Path:
    import nova_sistema
    nova_sistema.importar_comun()
    import nova_comun
    return nova_comun.datos_antigravity()


def main() -> None:
    out = {"antigravity": False, "aduana": False, "mascota": False, "ventanas": 0, "estado": "sin_puerto", "error": ""}
    puerto_f = _datos_antigravity() / "DevToolsActivePort"
    try:
        puerto = puerto_f.read_text(encoding="utf-8").split()[0]
    except Exception as e:  # nunca se abrio con --remote-debugging-port
        out["error"] = f"sin DevToolsActivePort: {e.__class__.__name__}"
        print(json.dumps(out))
        return
    try:
        paginas = json.load(urllib.request.urlopen(f"http://127.0.0.1:{puerto}/json", timeout=3))
    except Exception as e:
        motivo = getattr(e, "reason", e)
        if isinstance(motivo, (socket.timeout, TimeoutError)) or "timed out" in str(motivo):
            # 15/12: el socket sigue abierto pero nadie lo atiende = Antigravity colgado al cerrarse (zombi)
            out["estado"] = "puerto_colgado"
            out["error"] = f"el puerto {puerto} no contesta: Antigravity colgado o a medio cerrar"
        else:  # conexion rechazada: Antigravity cerrado (el archivo es de una sesion vieja)
            out["error"] = f"sin CDP en {puerto}: {motivo.__class__.__name__}"
        print(json.dumps(out))
        return
    out["antigravity"] = True
    try:
        import websocket
    except ImportError:
        out["estado"], out["error"] = "no_evalua", "falta websocket-client"
        print(json.dumps(out))
        return
    out["estado"] = "sin_chat"
    errores = []
    for p in paginas:
        url = str(p.get("url", ""))
        if p.get("type") != "page" or "webSocketDebuggerUrl" not in p or url.startswith("data:"):
            continue
        out["ventanas"] += 1
        try:
            v = evaluar(p["webSocketDebuggerUrl"], websocket)
        except Exception as e:
            out["estado"] = "no_evalua"  # pesa mas que sin_aduana: la que no evalua puede ser justo el chat
            if not url:  # 15/12: sin url ni titulo y sin evaluar = la carga del chat fallo (ERR_FAILED en main.log)
                errores.append("ventana del chat en blanco que no evalua (su carga fallo: mira logs\\main.log de Antigravity)")
            else:
                errores.append(f"{url[:60]} no evalua ({e.__class__.__name__}: {e})"[:200])
            continue
        if out["estado"] == "sin_chat":
            out["estado"] = "sin_aduana"
        out["aduana"] = out["aduana"] or bool(v.get("aduana"))
        out["mascota"] = out["mascota"] or bool(v.get("mascota"))
    if out["aduana"]:
        out["estado"] = "ok"
    elif out["estado"] == "sin_aduana":  # (con no_evalua ya va el motivo de la ventana que no evalua)
        errores.append("el chat evalua pero no tiene la aduana: nova_voz.py --solo-aduana no corre o no se engancho")
    elif out["estado"] == "sin_chat" and not errores:
        errores.append("no hay ventana del chat en el puerto")
    out["error"] = "; ".join(errores)[:300]
    print(json.dumps(out))


if __name__ == "__main__":
    sys.exit(main())
