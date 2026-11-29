r"""
NOVA · GOOGLE FLOW POR EL BRAVE DEL USUARIO (28/11/2026, Claude).
Fotos (Nano Banana 2.1, 0 puntos) y videos (Veo 3.1 / Gemini Omni, gastan creditos) con la suscripcion Google AI Pro de
El usuario, usando SU Brave a traves de la extension "Nova Agent para Brave" (scripts\brave_extension + nova_brave_bridge_v3.py,
puerto 5005). Decision del usuario: su propio navegador (ve todo lo que hace), en una VENTANA APARTE que no le quita el foco.
Requisitos:
  - el puente encendido y Brave conectado (http://127.0.0.1:5005/status);
  - Brave arrancado con --disable-backgrounding-occluded-windows (acceso de la barra de tareas, 28/11): asi el raton real
    llega a la ventana de Flow aunque este tapada (Flow solo acepta clics reales);
  - El usuario con la sesion de Google abierta en su Brave.
Todo lo generado va al banco de medios (generar.py) y se reutiliza en otras webs.
  foto  "<que se ve>" [--ratio 16:9] [--n 2] [--carpeta <web>] [--nombre hero] [--tema heladeria]
  video "<que pasa>"  [--ratio 16:9] [--max-puntos 100] [--carpeta <web>] [--nombre hero_video] [--tema ...]
  estado
Uso: & $env:NOVA_PYTHON "<NOVA_HOME>\antigravity\herramientas\diseno\flow.py" <orden> ...
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import BANCO, leer_json, escribir_json  # noqa: E402

PUENTE = "http://127.0.0.1:5005"
FLOW = "https://flow.google.com/"
ESTADO = BANCO / "_flow.json"  # pestaña/ventana de Flow y proyecto usados por Nova (no lleva datos personales)
RATIOS = {"16:9": "crop_16_9", "4:3": "crop_landscape", "1:1": "crop_square", "3:4": "crop_portrait", "9:16": "crop_9_16"}
CIERRE = ("Fotografia profesional realista para la web de un pequeno negocio, luz natural creible, detalles reales. "
          "Sin textos, sin letras, sin logos, sin marcas de agua.")


class FlowError(RuntimeError):
    pass


def orden(accion: str, args: dict | None = None, timeout: float = 30) -> dict:
    cuerpo = json.dumps({"action": accion, "args": args or {}, "timeout": min(timeout, 60)}).encode("utf-8")
    req = urllib.request.Request(f"{PUENTE}/execute", data=cuerpo, headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=timeout + 10) as r:
            d = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        d = json.loads(e.read().decode("utf-8") or "{}")
    except OSError as e:
        raise FlowError(f"el puente de Brave no responde ({e}): arranca Antigravity/Nova o nova_brave_bridge_v3.py") from e
    if not d.get("ok"):
        raise FlowError(f"{accion}: {d.get('error') or d}")
    return d.get("data") or {}


def disponible() -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(f"{PUENTE}/status", timeout=4) as r:
            s = json.loads(r.read())
        return bool(s.get("brave_connected")), "" if s.get("brave_connected") else "Brave no esta conectado al puente"
    except OSError:
        return False, "el puente de Brave (5005) no esta encendido"


def pestana_flow() -> int:
    """La pestaña de Flow de Nova: la guardada si sigue abierta; si no, una VENTANA nueva sin quitar el foco."""
    est = leer_json(ESTADO, {}) or {}
    tabs = orden("LIST_TABS").get("tabs", [])
    ids = {t["tabId"]: t for t in tabs}
    tid = est.get("tabId")
    if tid in ids and "flow.google.com" in ids[tid]["url"]:
        return tid
    destino = est.get("proyecto") or FLOW
    d = orden("NEW_WINDOW", {"url": destino}, 45)
    tid = d["tabId"]
    time.sleep(4)
    if "/project/" not in d.get("url", "") and "/project/" not in destino:  # sin proyecto: crear uno para Nova
        clic(tid, "Nuevo proyecto")
        time.sleep(5)
        url = next((t["url"] for t in orden("LIST_TABS").get("tabs", []) if t["tabId"] == tid), "")
        if "/project/" in url:
            est["proyecto"] = url
    est["tabId"] = tid
    escribir_json(ESTADO, est)
    return tid


def elementos(tid: int) -> list[dict]:
    return orden("SNAPSHOT", {"tabId": tid, "max": 160}).get("elements", [])


def ref_de(tid: int, texto: str, rol: str | None = None) -> int:
    for e in elementos(tid):
        if texto.lower() in str(e.get("name", "")).lower() and (rol is None or e.get("role") == rol):
            return e["ref"]
    raise FlowError(f"no encuentro '{texto}' en Flow (¿ha cambiado la web? usa flow.py estado y mira la ventana)")


def clic(tid: int, texto: str, rol: str | None = None) -> None:
    orden("CLICK", {"tabId": tid, "ref": ref_de(tid, texto, rol), "activar": False})  # raton real sin traer la ventana


def abrir_ajustes(tid: int) -> None:
    """29/11 (Claude): en HALTER la 1a foto fallo con "no encuentro 'Activador de ajustes'" y la siguiente fue bien: el
    boton aun no estaba pintado. Reintenta 3 veces (Escape + espera) y acepta otros nombres por si Google lo renombra."""
    ultimo = None
    for intento in range(3):
        for nombre in ("Activador de ajustes", "ajustes", "Settings", "Configuración"):
            try:
                clic(tid, nombre)
                return
            except FlowError as ex:
                ultimo = ex
        orden("PRESS_KEY", {"tabId": tid, "key": "Escape", "activar": False})
        time.sleep(2 + 2 * intento)
    raise ultimo or FlowError("no encuentro el boton de ajustes de Flow")


def ajustar(tid: int, tipo: str, ratio: str, n: int) -> str:
    abrir_ajustes(tid)
    time.sleep(0.8)
    clic(tid, "Imagen" if tipo == "foto" else "Vídeo", "radio")
    time.sleep(0.5)
    clic(tid, RATIOS.get(ratio, "crop_16_9"), "radio")
    if tipo == "foto":
        clic(tid, f"x{max(1, min(4, n))}", "radio")
    time.sleep(0.5)
    texto = orden("GET_TEXT", {"tabId": tid, "selector": "body", "maxChars": 20000}).get("text", "")
    m = re.search(r"consumir[aá]\s+(\d+)\s+puntos", texto)
    orden("PRESS_KEY", {"tabId": tid, "key": "Escape", "activar": False})
    return m.group(1) if m else "?"


def media(tid: int, base64_: bool = False, index: int | None = None) -> dict:
    a = {"tabId": tid, "min": 256, "base64": base64_}
    if index is not None:
        a["index"] = index
    return orden("GET_MEDIA", a, 60 if base64_ else 30)


def _de_flow(tid: int) -> list[tuple[int, dict]]:
    """(indice, medio) de lo generado en Flow, en orden de la pagina (lo nuevo arriba). Fuera avatares e iconos."""
    return [(i, m) for i, m in enumerate(media(tid).get("media", [])) if "/asb/" in m.get("src", "")]


def generar(que: str, tipo: str = "foto", ratio: str = "16:9", n: int = 2, max_puntos: int = 100, espera: int = 0,
            cierre: str | None = None) -> list[dict]:
    """cierre: sustituye la coletilla por defecto (CIERRE, foto sobria de pequeno negocio). Para premium pasa la tuya."""
    """Genera en Flow y devuelve [{tipo, mime, datos(bytes), w, h}] SOLO de lo nuevo."""
    ok, motivo = disponible()
    if not ok:
        raise FlowError(motivo)
    tid = pestana_flow()
    # 28/11 (Claude): cada archivo se llevaba la foto del prompt ANTERIOR. Causa: al pasar de miniatura a version grande
    # Flow cambia la URL de esa foto, y parecia "nueva" antes de que terminara la de verdad. Ahora: esperar a que el
    # progreso ("NN %") desaparezca y coger lo de ARRIBA (Flow pone lo nuevo primero) que no estaba antes.
    antes = {m["src"] for _, m in _de_flow(tid)}
    antes_n = len(antes)
    puntos = ajustar(tid, tipo, ratio, n)
    if puntos != "?" and int(puntos) > max_puntos:
        raise FlowError(f"esta generacion cuesta {puntos} puntos (> {max_puntos}): sube --max-puntos si el usuario lo aprueba")
    prompt = f"{que.rstrip('.')}. {CIERRE if cierre is None else cierre}" if tipo == "foto" else que
    orden("TYPE", {"tabId": tid, "ref": ref_de(tid, "quieres crear", "textbox"), "text": prompt, "activar": False})
    time.sleep(0.5)
    arranco = False
    for _ in range(3):  # 28/11: comprobar que de verdad empezo (con la ventana MINIMIZADA el clic real no llega)
        clic(tid, "Iniciar generación")
        for _ in range(5):
            time.sleep(2)
            texto = orden("GET_TEXT", {"tabId": tid, "selector": "body", "maxChars": 30000}).get("text", "")
            if re.search(r"\n\d{1,3} %\n", texto) or len(_de_flow(tid)) > antes_n:  # progreso o ya hay algo nuevo
                arranco = True
                break
        if arranco:
            break
    if not arranco:
        raise FlowError("el clic de 'generar' no llega: la ventana de Flow esta MINIMIZADA (dejala abierta, aunque sea detras de otra)")
    limite = time.time() + (espera or (240 if tipo == "foto" else 900))
    quiero = n if tipo == "foto" else 1
    nuevos: list[int] = []
    while time.time() < limite:
        time.sleep(6)
        texto = orden("GET_TEXT", {"tabId": tid, "selector": "body", "maxChars": 30000}).get("text", "")
        if re.search(r"\n\d{1,3} %\n", texto):
            continue  # aun generando: no mirar todavia
        time.sleep(3)  # que pinte la version grande
        items = _de_flow(tid)
        arriba = []
        for i, m in items:  # lo de arriba hasta topar con algo que ya estaba
            if m["src"] in antes:
                break
            arriba.append((i, m))
        nuevos = [i for i, m in arriba if m["tipo"] == tipo][:quiero]
        if len(nuevos) >= quiero:
            break
    if not nuevos:
        raise FlowError("Flow no devolvio nada a tiempo (mira la ventana de Flow: aviso, cola o limite)")
    salida = []
    for i in nuevos:
        m = (media(tid, True, i).get("media") or [{}])[0]
        if m.get("tipo") != tipo:
            print(f"[FLOW] la cuadricula se movio (esperaba {tipo} en {i}); salto ese")
            continue
        if not m.get("base64") and m.get("src"):  # videos: los descarga el fondo de la extension (CORS)
            try:
                f = orden("FETCH_URL", {"url": m["src"]}, 60)
                m = {**m, "base64": f.get("base64"), "mime": f.get("mime")}
            except FlowError as ex:
                print(f"[FLOW] no se pudo descargar {m.get('tipo')}: {ex}")
        if m.get("base64"):
            salida.append({"tipo": m["tipo"], "mime": m.get("mime", ""), "datos": base64.b64decode(m["base64"]), "w": m.get("w"), "h": m.get("h")})
    return salida


def al_banco(items: list[dict], que: str, tema: str, ratio: str, carpeta: Path | None, nombre: str) -> list[Path]:
    import generar as G
    rutas = []
    for k, it in enumerate(items):
        fid = time.strftime("%Y%m%d_%H%M%S") + f"_flow{k}"
        if it["tipo"] == "foto":
            arch = Path("fotos") / f"{fid}.webp"
            w, h = G.a_webp(it["datos"], BANCO / arch)
        else:
            arch = Path("videos") / f"{fid}.mp4"
            (BANCO / arch).parent.mkdir(parents=True, exist_ok=True)
            (BANCO / arch).write_bytes(it["datos"])
            w, h = it.get("w"), it.get("h")
        item = G.registrar({"id": fid, "tipo": it["tipo"], "archivo": arch.as_posix(), "ancho": w, "alto": h, "ratio": ratio,
                            "que": que, "prompt": que, "temas": [t for t in [tema] if t], "etiquetas": G.etiquetas(f"{que} {tema}"),
                            "origen": "Google Flow (Nano Banana 2.1)" if it["tipo"] == "foto" else "Google Flow (Veo)",
                            "licencia": "generada con la suscripcion Google AI Pro del autor", "fecha": time.strftime("%Y-%m-%d %H:%M"), "usos": []})
        rutas.append(G.usar(item, carpeta, f"{nombre}{'' if k == 0 else f'_{k}'}") if carpeta else BANCO / arch)
        try:  # 29/11: si Brave dejo la misma descarga en Descargas, ya esta en el banco -> papelera
            import hashlib
            from comun import limpiar_descargas
            limpiar_descargas([], {hashlib.md5(it["datos"]).hexdigest()})
        except Exception:  # noqa: BLE001
            pass
    return rutas


def main() -> int:
    ap = argparse.ArgumentParser(description="Google Flow por el Brave del usuario (fotos y videos al banco de medios)")
    sub = ap.add_subparsers(dest="orden", required=True)
    for nombre in ("foto", "video"):
        p = sub.add_parser(nombre)
        p.add_argument("que")
        p.add_argument("--ratio", default="16:9", choices=list(RATIOS))
        p.add_argument("--n", type=int, default=2)
        p.add_argument("--max-puntos", type=int, default=100)
        p.add_argument("--carpeta", default="")
        p.add_argument("--nombre", default="flow")
        p.add_argument("--tema", default="")
    sub.add_parser("estado")
    a = ap.parse_args()
    if a.orden == "estado":
        ok, motivo = disponible()
        print(f"[FLOW] {'Listo: puente y Brave conectados' if ok else motivo}")
        return 0 if ok else 1
    try:
        items = generar(a.que, a.orden, a.ratio, a.n, a.max_puntos)
    except FlowError as e:
        print(f"[FLOW] {e}")
        return 1
    rutas = al_banco(items, a.que, a.tema, a.ratio, Path(a.carpeta).resolve() if a.carpeta else None, a.nombre)
    for r in rutas:
        print(f"[FLOW] guardado: {r}")
    return 0 if rutas else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
