"""NIVEL 1 - basico: cortar, unir, normalizar audio a LUFS, subtitulos quemados.

Uso: python nivel1_basico.py <receta> ... (ver LEEME.md)
  cortar     ENTRADA SALIDA --desde 5 --hasta 12 [--copiar]
  unir       SALIDA ENTRADA1 ENTRADA2 ... (reencodea a 1280x720 30fps para que casen)
  normalizar ENTRADA SALIDA [--lufs -14]   (loudnorm en 2 pasadas)
  subtitulos ENTRADA SRT SALIDA            (quema el .srt)
"""
import argparse
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _comun import (CODEC_WEB, audio_o_silencio, esc_filtro, ff, ffmpeg, ejecutar, main_cli,  # noqa: E402
                    salida_ok, sonda)


def cortar(entrada, salida, desde, hasta, copiar=False):
    """Corta [desde, hasta] segundos. copiar=True = sin reencodear (corta en keyframe)."""
    if hasta <= desde:
        raise ValueError("hasta debe ser mayor que desde")
    cod = ["-c", "copy"] if copiar else CODEC_WEB
    ff("-ss", desde, "-to", hasta, "-i", entrada, *cod, salida)
    return salida_ok(salida)


def unir(salida, entradas, ancho=1280, alto=720, fps=30):
    """Une clips (reencodeando a la misma resolucion/fps/audio para que casen siempre)."""
    if len(entradas) < 2:
        raise ValueError("hacen falta 2 o mas clips")
    args, filtros, partes = [], [], []
    for i, e in enumerate(entradas):
        args += ["-i", e]
        filtros.append("[%d:v]scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2,"
                       "setsar=1,fps=%d,format=yuv420p[v%d]" % (i, ancho, alto, ancho, alto, fps, i))
        inf = sonda(e)  # sin pista de audio -> silencio de la duracion del clip
        filtros.append(audio_o_silencio(i, "a%d" % i, inf["tiene_audio"], inf["duracion"]))
        partes.append("[v%d][a%d]" % (i, i))
    fc = ";".join(filtros) + ";" + "".join(partes) + "concat=n=%d:v=1:a=1[v][a]" % len(entradas)
    ff(*args, "-filter_complex", fc, "-map", "[v]", "-map", "[a]", *CODEC_WEB, salida)
    return salida_ok(salida)


def medir_lufs(ruta):
    """Devuelve (integrado LUFS, true peak dBTP) medidos con ebur128."""
    p = ejecutar([ffmpeg(), "-hide_banner", "-nostats", "-i", ruta, "-af", "ebur128=peak=true",
                  "-f", "null", "-"])
    txt = p.stderr
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", txt)
    tp = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", txt)
    if not i:
        raise RuntimeError("no se pudo medir LUFS (el archivo no tiene audio?)")
    return float(i[-1]), (float(tp[-1]) if tp else None)


def normalizar(entrada, salida, lufs=-14.0, tp=-1.5, lra=11.0):
    """Normaliza a `lufs` con loudnorm en 2 pasadas (lineal, sin bombeo)."""
    p = ejecutar([ffmpeg(), "-hide_banner", "-nostats", "-i", entrada, "-af",
                  "loudnorm=I=%s:TP=%s:LRA=%s:print_format=json" % (lufs, tp, lra), "-f", "null", "-"])
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", p.stderr, re.S)
    if not m:
        raise RuntimeError("loudnorm no devolvio medidas (sin audio?)")
    d = json.loads(m.group(0))
    af = ("loudnorm=I=%s:TP=%s:LRA=%s:measured_I=%s:measured_TP=%s:measured_LRA=%s:"
          "measured_thresh=%s:offset=%s:linear=true" % (lufs, tp, lra, d["input_i"], d["input_tp"],
                                                       d["input_lra"], d["input_thresh"], d["target_offset"]))
    ff("-i", entrada, "-af", af, "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", salida)
    return salida_ok(salida)


def subtitulos(entrada, srt, salida, tam=22):
    """Quema un .srt en el video (estilo legible: blanco con borde negro, abajo)."""
    estilo = "FontSize=%d,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BorderStyle=1,Outline=2,Alignment=2,MarginV=40" % tam
    vf = "subtitles='%s':force_style='%s'" % (esc_filtro(srt), estilo)
    ff("-i", entrada, "-vf", vf, "-c:v", "libx264", "-crf", "20", "-preset", "fast",
       "-pix_fmt", "yuv420p", "-c:a", "copy", salida)
    return salida_ok(salida)


def _cli_cortar(a):
    p = argparse.ArgumentParser(prog="cortar")
    p.add_argument("entrada"), p.add_argument("salida")
    p.add_argument("--desde", type=float, required=True), p.add_argument("--hasta", type=float, required=True)
    p.add_argument("--copiar", action="store_true")
    x = p.parse_args(a)
    print(cortar(x.entrada, x.salida, x.desde, x.hasta, x.copiar))


def _cli_unir(a):
    p = argparse.ArgumentParser(prog="unir")
    p.add_argument("salida"), p.add_argument("entradas", nargs="+")
    x = p.parse_args(a)
    print(unir(x.salida, x.entradas))


def _cli_norm(a):
    p = argparse.ArgumentParser(prog="normalizar")
    p.add_argument("entrada"), p.add_argument("salida"), p.add_argument("--lufs", type=float, default=-14.0)
    x = p.parse_args(a)
    print(normalizar(x.entrada, x.salida, x.lufs))
    print("LUFS final: %s" % (medir_lufs(x.salida),))


def _cli_sub(a):
    p = argparse.ArgumentParser(prog="subtitulos")
    p.add_argument("entrada"), p.add_argument("srt"), p.add_argument("salida")
    x = p.parse_args(a)
    print(subtitulos(x.entrada, x.srt, x.salida))


TABLA = {"cortar": _cli_cortar, "unir": _cli_unir, "normalizar": _cli_norm, "subtitulos": _cli_sub}

if __name__ == "__main__":
    sys.exit(main_cli(__doc__, TABLA))
