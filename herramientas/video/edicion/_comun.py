"""Utilidades comunes de las recetas de edicion (gratis, local, sin modelos)."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

CODEC_WEB = ["-c:v", "libx264", "-crf", "20", "-preset", "fast", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k"]


def _buscar(nombre):
    ruta = shutil.which(nombre)
    if ruta:
        return ruta
    return None


def ffmpeg():
    r = _buscar("ffmpeg")
    if not r:
        raise SystemExit("FALTA ffmpeg en el PATH (Windows: winget install Gyan.FFmpeg; macOS: brew install ffmpeg; Linux: el paquete ffmpeg)")
    return r


def ffprobe():
    r = _buscar("ffprobe")
    if not r:
        raise SystemExit("FALTA ffprobe en el PATH")
    return r


def melt():
    """Devuelve la ruta de melt (motor MLT de Kdenlive) o None si no esta instalado."""
    r = _buscar("melt")
    if r:
        return r
    if sys.platform == "darwin":
        p = Path("/Applications/kdenlive.app/Contents/MacOS/melt")
        return str(p) if p.exists() else None
    if sys.platform != "win32":
        return _buscar("mlt-melt") or _buscar("melt-7")
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("LOCALAPPDATA", "")):
        if not base:
            continue
        for sub in ("kdenlive", "Kdenlive", "Programs/kdenlive"):
            for exe in ("bin/melt.exe", "melt.exe"):
                p = Path(base) / sub / exe
                if p.exists():
                    return str(p)
    return None


def ejecutar(args, quiet=True):
    """Ejecuta ffmpeg/ffprobe; lanza RuntimeError con el final del stderr si falla."""
    p = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if p.returncode != 0:
        raise RuntimeError("fallo (%s): %s" % (p.returncode, p.stderr[-1500:]))
    return p


def ff(*args):
    return ejecutar([ffmpeg(), "-hide_banner", "-y", "-loglevel", "error", *args])


def sonda(ruta):
    """ffprobe en JSON: duracion, resolucion, fps, audio."""
    p = ejecutar([ffprobe(), "-v", "error", "-print_format", "json", "-show_format",
                  "-show_streams", ruta])
    d = json.loads(p.stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    info = {"duracion": float(d["format"].get("duration", 0)), "tiene_audio": a is not None,
            "ancho": None, "alto": None, "fps": None}
    if v:
        info["ancho"], info["alto"] = int(v["width"]), int(v["height"])
        n, _, dnm = v.get("r_frame_rate", "0/1").partition("/")
        info["fps"] = round(float(n) / float(dnm or 1), 3) if float(dnm or 1) else None
    return info


def audio_o_silencio(idx, etiqueta, tiene_audio, dur):
    """Fragmento de filter_complex que deja en [etiqueta] el audio de la entrada idx
    (48 kHz estereo) o, si no tiene pista de audio, `dur` segundos de silencio."""
    if tiene_audio:
        return "[%d:a]aresample=48000,aformat=channel_layouts=stereo[%s]" % (idx, etiqueta)
    return "anullsrc=r=48000:cl=stereo,atrim=0:%.4f,asetpts=N/SR/TB[%s]" % (dur, etiqueta)


def salida_ok(ruta, min_dur=0.1):
    """Comprueba que el archivo existe, dura algo y se puede leer."""
    if not Path(ruta).exists() or Path(ruta).stat().st_size == 0:
        raise RuntimeError("no se creo la salida: %s" % ruta)
    inf = sonda(str(ruta))
    if inf["duracion"] < min_dur:
        raise RuntimeError("duracion 0 en %s" % ruta)
    return inf


def esc_filtro(ruta):
    """Escapa una ruta de Windows para usarla dentro de un filtro de ffmpeg."""
    s = str(Path(ruta).resolve()).replace("\\", "/")
    return s.replace(":", r"\:").replace("'", r"\'")


def main_cli(modulo_doc, tabla, argv=None):
    """Mini CLI: <receta> [args...]; cada receta tiene .__doc__ y .cli(argv)."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help") or argv[0] not in tabla:
        print(modulo_doc)
        print("Recetas:", ", ".join(tabla))
        return 0 if (argv and argv[0] in ("-h", "--help")) else 2
    return tabla[argv[0]](argv[1:]) or 0
