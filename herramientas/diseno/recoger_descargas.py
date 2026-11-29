"""Recoge las fotos que el usuario descarga a mano de Flow y las coloca en su web, en el orden de PROMPTS_FLOW_cafes.html.
Vigila la carpeta Descargas: cada imagen NUEVA (png/jpg/jpeg/webp) se convierte a webp y va al siguiente hueco de la lista.
Uso: & $env:NOVA_PYTHON recoger_descargas.py [--minutos 90]
28/11 (Claude): Flow no permite extensiones de generacion -> El usuario genera a mano, Claude hace el resto."""
import json
import sys
import time
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import retirar_de_descargas  # noqa: E402

# carpeta de las webs de prueba (variable NOVA_ZONA_PRUEBAS; por defecto ~/zona_pruebas)
Z = Path(__import__("os").environ.get("NOVA_ZONA_PRUEBAS") or (Path.home() / "zona_pruebas"))
CARPETA = {"chill": Z / "cafe2_claude_chill", "pro": Z / "cafe1_claude_pro", "top": Z / "cafe3_claude_top"}
DESC = Path.home() / "Downloads"
orden = json.loads((Z / "_orden_fotos.json").read_text(encoding="utf-8"))
minutos = float(sys.argv[sys.argv.index("--minutos") + 1]) if "--minutos" in sys.argv else 90
vistos = {p.name for p in DESC.iterdir()}
fin = time.time() + minutos * 60
print(f"[recoger] vigilando {DESC} · {len(orden)} fotos en cola", flush=True)
while orden and time.time() < fin:
    time.sleep(3)
    nuevas = sorted((p for p in DESC.iterdir() if p.name not in vistos and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")),
                    key=lambda p: p.stat().st_mtime)
    for p in nuevas:
        try:
            if time.time() - p.stat().st_mtime < 1.5:  # aun escribiendose
                continue
            im = Image.open(p).convert("RGB")
        except OSError:
            continue
        vistos.add(p.name)
        sitio, nombre = orden.pop(0)
        dst = CARPETA[sitio] / "assets" / f"{nombre}.webp"
        dst.parent.mkdir(parents=True, exist_ok=True)
        im.save(dst, "WEBP", quality=88, method=6)
        retirar_de_descargas(p)  # 29/11: guardada en la web -> Descargas a la papelera
        (Z / "_orden_fotos.json").write_text(json.dumps(orden, ensure_ascii=False), encoding="utf-8")
        print(f"[ok] {p.name} -> {sitio}/{nombre}.webp {im.size} · quedan {len(orden)}", flush=True)
        if not orden:
            break
print("[recoger] fin", flush=True)
