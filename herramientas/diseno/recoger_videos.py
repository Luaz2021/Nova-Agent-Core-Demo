"""Recoge los videos que el usuario descarga de Flow (mp4) y los coloca en la web, en el orden de _orden_videos.json.
Flow no deja leer el video desde la pagina (CORS), asi que el usuario pulsa Descargar y esto hace el resto.
Uso: python recoger_videos.py <carpeta_assets_video> [--minutos 90]"""
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from comun import retirar_de_descargas  # noqa: E402

# carpeta de las webs de prueba (variable NOVA_ZONA_PRUEBAS; por defecto ~/zona_pruebas)
Z = Path(__import__("os").environ.get("NOVA_ZONA_PRUEBAS") or (Path.home() / "zona_pruebas"))
dst_dir = Path(sys.argv[1]); dst_dir.mkdir(parents=True, exist_ok=True)
minutos = float(sys.argv[sys.argv.index("--minutos") + 1]) if "--minutos" in sys.argv else 90
orden = json.loads((Z / "_orden_videos.json").read_text(encoding="utf-8"))
desc = Path.home() / "Downloads"
vistos = {p.name for p in desc.iterdir()}
fin = time.time() + minutos * 60
print(f"[videos] vigilando {desc} · cola: {orden}", flush=True)
while orden and time.time() < fin:
    time.sleep(3)
    for p in sorted((p for p in desc.iterdir() if p.name not in vistos and p.suffix.lower() in (".mp4", ".webm", ".mov")), key=lambda p: p.stat().st_mtime):
        if time.time() - p.stat().st_mtime < 3 or p.stat().st_size < 50_000:
            continue
        vistos.add(p.name)
        nombre = orden.pop(0)
        shutil.copy2(p, dst_dir / f"{nombre}.mp4")
        retirar_de_descargas(p)  # 29/11: copiado a la web -> Descargas a la papelera
        (Z / "_orden_videos.json").write_text(json.dumps(orden), encoding="utf-8")
        print(f"[ok] {p.name} -> {nombre}.mp4 ({p.stat().st_size // 1024} KB) · quedan {orden}", flush=True)
        if not orden:
            break
print("[videos] fin", flush=True)
