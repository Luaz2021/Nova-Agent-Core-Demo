r"""Recoge de Descargas el vídeo (o imagen) que Nova acaba de bajar de Google Flow y lo mueve a la carpeta del proyecto.

06/12/2026 (pruebas reales del usuario): Nova ya no le pide al usuario que descargue los mp4 de Flow. Pulsa ella el botón de
descarga de Flow con el puente de Brave (GUIA_FLOW.md, sección 3.G) y este script espera a que el archivo termine de bajar
(sin .crdownload/.part y con el tamaño quieto), lo elige por fecha (posterior a la marca) y, si se le da, por nombre, y lo mueve.

Uso (PowerShell de Nova):
  $desde = <PYTHON> flow_descargas.py marca             # ANTES de pulsar «Descargar»
  <PYTHON> flow_descargas.py recoger "<proyecto>\media\p11_giro.mp4" --desde $desde [--contiene vinyl] [--espera 180]
Salida: una línea JSON. Código 0 = movido; 3 = no llegó nada nuevo a tiempo (dice qué vio); 2 = argumentos mal.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

EXT_VIDEO = {".mp4", ".webm", ".mov"}
EXT_IMG = {".png", ".jpg", ".jpeg", ".webp"}
PARCIALES = (".crdownload", ".part", ".tmp", ".download")
HOLGURA_S = 5          # el reloj del archivo puede ir un poco por detrás de la marca
QUIETO_S = 1.5         # el tamaño no cambia en este tiempo = descarga terminada


def carpeta_descargas() -> Path:
    env = os.environ.get("NOVA_DESCARGAS")
    return Path(env) if env else Path.home() / "Downloads"


def tipo_real(p: Path) -> str:
    """Extensión según los primeros bytes ('' si no es imagen/vídeo). 12/12/2026 (prueba real): con la descarga
    directa de Brave, Flow dejó la foto como `<uuid>.tmp` (JPEG de 2720x1530 completo, sin diálogo): el nombre miente."""
    try:
        with open(p, "rb") as f:
            h = f.read(16)
    except OSError:
        return ""
    if h[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if h[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if h[:4] == b"RIFF" and h[8:12] == b"WEBP":
        return ".webp"
    if h[4:8] == b"ftyp":
        return ".mp4"
    if h[:4] == b"\x1a\x45\xdf\xa3":
        return ".webm"
    return ""


def descargando(carpeta: Path) -> list[str]:
    """Archivos a medio bajar (Brave/Chrome .crdownload, Firefox .part). Un .tmp que ya es imagen/vídeo válido es una
    descarga terminada con nombre feo (se recoge por contenido), no una a medias."""
    try:
        return sorted(p.name for p in carpeta.iterdir()
                      if p.suffix.lower() in PARCIALES and not (p.suffix.lower() == ".tmp" and tipo_real(p)))
    except OSError:
        return []


def candidatos(carpeta: Path, desde: float, exts: set[str], contiene: str = "") -> list[Path]:
    """Archivos con extensión válida y fecha posterior a `desde`, el más nuevo primero. `contiene`: palabras (todas) del nombre."""
    pals = [p for p in contiene.lower().replace("_", " ").split() if p]
    res = []
    try:
        for p in carpeta.iterdir():
            if not p.is_file():
                continue
            if p.suffix.lower() == ".tmp":
                # nombre ilegible (uuid): se decide por el contenido y por la fecha, sin mirar `contiene`
                t = tipo_real(p)
                if not t or not (t in exts or (t in EXT_IMG and exts & EXT_IMG) or (t in EXT_VIDEO and exts & EXT_VIDEO)):
                    continue
            else:
                if p.suffix.lower() not in exts:
                    continue
                nombre = p.name.lower().replace("_", " ")
                if pals and not all(w in nombre for w in pals):
                    continue
            try:
                mt = p.stat().st_mtime
            except OSError:
                continue
            if mt >= desde - HOLGURA_S:
                res.append((mt, p))
    except OSError:
        return []
    return [p for _, p in sorted(res, key=lambda x: x[0], reverse=True)]


def quieto(p: Path, espera: float = QUIETO_S) -> bool:
    try:
        a = p.stat().st_size
        time.sleep(espera)
        return a > 0 and p.stat().st_size == a
    except OSError:
        return False


def recoger(destino: Path, desde: float, contiene: str = "", espera: float = 180, carpeta: Path | None = None,
            exts: set[str] | None = None, intervalo: float = 2.0) -> dict:
    carpeta = carpeta or carpeta_descargas()
    exts = exts or (EXT_VIDEO | EXT_IMG if destino.suffix.lower() not in EXT_VIDEO | EXT_IMG else {destino.suffix.lower()})
    limite = time.time() + espera
    while True:
        for p in candidatos(carpeta, desde, exts, contiene):
            if not descargando(carpeta) and quieto(p):
                final = destino / p.name if (destino.is_dir() or not destino.suffix) else destino
                real = tipo_real(p)
                if real and (p.suffix.lower() == ".tmp" or final.suffix.lower() != real):
                    # extensión según el contenido (un JPEG no se guarda como .png, un .tmp no se queda como .tmp)
                    if not (final.suffix.lower() in (".jpg", ".jpeg") and real == ".jpg"):
                        final = final.with_suffix(real)
                final.parent.mkdir(parents=True, exist_ok=True)
                if final.exists():
                    return {"ok": False, "error": f"Ya existe {final}: elige otro nombre (no se pisa nada)", "origen": str(p)}
                shutil.move(str(p), str(final))
                return {"ok": True, "origen": str(p), "destino": str(final), "bytes": final.stat().st_size}
        if time.time() >= limite:
            break
        time.sleep(intervalo)
    vistos = [f"{p.name} ({time.strftime('%H:%M:%S', time.localtime(p.stat().st_mtime))})"
              for p in sorted((x for x in carpeta.glob("*") if x.suffix.lower() in exts), key=lambda x: x.stat().st_mtime, reverse=True)[:5]]
    return {"ok": False, "error": f"No llegó a {carpeta} ningún archivo nuevo ({', '.join(sorted(exts))}) en {espera:g} s",
            "a_medio_bajar": descargando(carpeta), "ultimos_vistos": vistos,
            "siguiente": "Comprueba con SCREENSHOT si Flow abrió un menú de calidad (720p/1080p) o un aviso; pulsa la opción y vuelve a recoger"}


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("marca", help="Imprime la hora actual (segundos) para usarla en --desde")
    r = sub.add_parser("recoger", help="Espera el archivo nuevo en Descargas y lo mueve al destino")
    r.add_argument("destino", help="Archivo final (p. ej. <proyecto>\\media\\p11_giro.mp4) o carpeta")
    r.add_argument("--desde", type=float, required=True, help="Marca tomada con `marca` antes de pulsar Descargar")
    r.add_argument("--contiene", default="", help="Palabras que debe llevar el nombre del archivo (Flow lo nombra con el prompt)")
    r.add_argument("--espera", type=float, default=180)
    r.add_argument("--descargas", default="", help="Carpeta de descargas (por defecto ~/Downloads o NOVA_DESCARGAS)")
    a = ap.parse_args(argv)
    if a.cmd == "marca":
        print(f"{time.time():.0f}")
        return 0
    res = recoger(Path(a.destino), a.desde, a.contiene, a.espera, Path(a.descargas) if a.descargas else None)
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 3


if __name__ == "__main__":
    sys.exit(main())
