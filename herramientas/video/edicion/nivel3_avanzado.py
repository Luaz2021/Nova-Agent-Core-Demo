"""NIVEL 3 - avanzado: composicion, multipista de audio, croma, exportar linea de tiempo.

  composicion SALIDA BASE SUPERPUESTO [--pos br|tr|bl|tl|centro] [--escala 0.3]   (picture-in-picture)
  multipista  SALIDA VIDEO --pista voz.wav:0:1.0 --pista musica.mp3:0:0.25 [...]  (ruta:retraso_s:volumen)
  croma       SALIDA FONDO CLIP_VERDE [--color 0x00FF00] [--sim 0.15]
  linea_tiempo SALIDA.mlt CLIP1 CLIP2 ... [--edl SALIDA.edl]   -> proyecto Kdenlive/MLT (ver kdenlive_mlt.py)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _comun import CODEC_WEB, ff, main_cli, salida_ok, sonda  # noqa: E402

POS = {"br": "W-w-30:H-h-30", "tr": "W-w-30:30", "bl": "30:H-h-30", "tl": "30:30",
       "centro": "(W-w)/2:(H-h)/2"}


def composicion(salida, base, sup, pos="br", escala=0.3):
    """Pone `sup` (reducido a `escala` del ancho de la base) encima de `base`. Audio de la base."""
    if pos not in POS or not 0 < escala < 1:
        raise ValueError("pos en %s y 0 < escala < 1" % list(POS))
    w = sonda(base)["ancho"]
    sw = int(w * escala) // 2 * 2
    fc = "[1:v]scale=%d:-2[p];[0:v][p]overlay=%s:shortest=1[v]" % (sw, POS[pos])
    ff("-i", base, "-i", sup, "-filter_complex", fc, "-map", "[v]", "-map", "0:a?", *CODEC_WEB, salida)
    return salida_ok(salida)


def multipista(salida, video, pistas):
    """Mezcla el audio del video con N pistas [(ruta, retraso_s, volumen)]. Video sin recodificar."""
    if not pistas:
        raise ValueError("al menos una pista")
    args = ["-i", video]
    filtros, etiquetas = [], []
    inf = sonda(video)
    tiene = inf["tiene_audio"]
    if tiene:
        filtros.append("[0:a]aresample=48000[a0]")
        etiquetas.append("[a0]")
    for i, (ruta, retraso, vol) in enumerate(pistas, start=1):
        args += ["-i", ruta]
        ms = int(float(retraso) * 1000)
        filtros.append("[%d:a]aresample=48000,adelay=%d|%d,volume=%s[a%d]" % (i, ms, ms, vol, i))
        etiquetas.append("[a%d]" % i)
    if tiene:
        mezcla = "amix=inputs=%d:duration=first:normalize=0[a]" % len(etiquetas)
    else:
        # sin audio propio, la salida dura lo que el video (no lo que la musica): apad + atrim
        mezcla = ("amix=inputs=%d:duration=longest:normalize=0,apad,atrim=0:%.4f[a]"
                  % (len(etiquetas), inf["duracion"]))
    fc = ";".join(filtros) + ";" + "".join(etiquetas) + mezcla
    ff(*args, "-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", salida)
    return salida_ok(salida)


def croma(salida, fondo, clip, color="0x00FF00", sim=0.15, mezcla=0.1):
    """Quita el color `color` del clip y lo pone sobre el fondo."""
    w, h = sonda(fondo)["ancho"], sonda(fondo)["alto"]
    fc = ("[1:v]chromakey=%s:%s:%s,scale=%d:%d[k];[0:v][k]overlay=shortest=1[v]" % (color, sim, mezcla, w, h))
    ff("-i", fondo, "-i", clip, "-filter_complex", fc, "-map", "[v]", "-map", "0:a?", *CODEC_WEB, salida)
    return salida_ok(salida)


def _cli_comp(a):
    p = argparse.ArgumentParser(prog="composicion")
    p.add_argument("salida"), p.add_argument("base"), p.add_argument("sup")
    p.add_argument("--pos", default="br"), p.add_argument("--escala", type=float, default=0.3)
    x = p.parse_args(a)
    print(composicion(x.salida, x.base, x.sup, x.pos, x.escala))


def _cli_multi(a):
    p = argparse.ArgumentParser(prog="multipista")
    p.add_argument("salida"), p.add_argument("video"), p.add_argument("--pista", action="append", required=True)
    x = p.parse_args(a)
    pistas = []
    for t in x.pista:
        partes = t.rsplit(":", 2)  # ruta con "C:\" dentro: separamos desde la derecha
        pistas.append((partes[0], float(partes[1]), float(partes[2])))
    print(multipista(x.salida, x.video, pistas))


def _cli_croma(a):
    p = argparse.ArgumentParser(prog="croma")
    p.add_argument("salida"), p.add_argument("fondo"), p.add_argument("clip")
    p.add_argument("--color", default="0x00FF00"), p.add_argument("--sim", type=float, default=0.15)
    x = p.parse_args(a)
    print(croma(x.salida, x.fondo, x.clip, x.color, x.sim))


def _cli_linea(a):
    import kdenlive_mlt
    return kdenlive_mlt.main(a)


TABLA = {"composicion": _cli_comp, "multipista": _cli_multi, "croma": _cli_croma, "linea_tiempo": _cli_linea}

if __name__ == "__main__":
    sys.exit(main_cli(__doc__, TABLA))
