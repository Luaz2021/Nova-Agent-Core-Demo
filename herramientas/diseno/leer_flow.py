"""Lee (solo lectura) las imagenes YA generadas en el proyecto de Flow y las guarda en una carpeta, sin duplicados.
No genera nada ni pulsa nada: Flow no permite extensiones de GENERACION, asi que el usuario genera y Claude solo recoge.
Uso: python leer_flow.py <carpeta_salida> [--tab ID] [--scroll N]   (N = cuantas veces baja la cuadricula para cargar mas)"""
import base64
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

PUENTE = "http://127.0.0.1:5005/execute"


def orden(accion, args, t=90):
    body = json.dumps({"action": accion, "args": args}).encode()
    r = json.loads(urllib.request.urlopen(urllib.request.Request(PUENTE, data=body, headers={"Content-Type": "application/json"}), timeout=t).read())
    if not r.get("ok", True):
        raise RuntimeError(r.get("error"))
    return r.get("data") or r


args = sys.argv[1:]
salida = Path(args[0]); salida.mkdir(parents=True, exist_ok=True)
tab = int(args[args.index("--tab") + 1]) if "--tab" in args else 87926457
vueltas = int(args[args.index("--scroll") + 1]) if "--scroll" in args else 0
vistos = {p.stem.split("_", 1)[1] for p in salida.glob("*.webp") if "_" in p.stem}
n = len(list(salida.glob("*.webp")))
for vuelta in range(vueltas + 1):
    lista = orden("GET_MEDIA", {"tabId": tab, "min": 700}).get("media", [])
    for i, m in enumerate(lista):
        clave = hashlib.md5(m["src"].split("=")[0].encode()).hexdigest()[:10]
        if clave in vistos or m["tipo"] != "foto":
            continue
        d = (orden("GET_MEDIA", {"tabId": tab, "min": 700, "base64": True, "index": i}).get("media") or [{}])[0]
        if not d.get("base64") or d.get("src", "").split("=")[0] != m["src"].split("=")[0]:
            continue
        vistos.add(clave); n += 1
        (salida / f"{n:03d}_{clave}.webp").write_bytes(base64.b64decode(d["base64"]))
        print(f"[ok] {n:03d}_{clave} {d.get('w')}x{d.get('h')} {(m.get('alt') or '')[:70]}", flush=True)
    if vuelta < vueltas:
        orden("SCROLL", {"tabId": tab, "selector": "[class*=scroll]", "direction": "down", "pixels": 900})
        time.sleep(2.5)
print(f"[fin] {n} imagenes en {salida}")
