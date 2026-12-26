"""NIVEL 2 - intermedio: cortar al beat, punch-in/zoom, transiciones, LUT.

  al_beat    SALIDA ENTRADA1 [ENTRADA2 ...] --bpm 120 --beats 4 --cortes 8
  punch_in   ENTRADA SALIDA --desde 2 --hasta 4 [--zoom 1.3]
  transicion SALIDA CLIP1 CLIP2 [--tipo fade] [--dur 1]   (xfade + acrossfade)
  lut        ENTRADA SALIDA --cube archivo.cube | --estilo calido|frio|contraste
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _comun import CODEC_WEB, audio_o_silencio, esc_filtro, ff, main_cli, salida_ok, sonda  # noqa: E402

TIPOS_XFADE = ("fade", "wipeleft", "wiperight", "slideleft", "slideright", "dissolve",
               "circleopen", "fadeblack", "smoothleft", "zoomin", "pixelize")


def al_beat(salida, entradas, bpm, beats=4, cortes=8, ancho=1280, alto=720, fps=30):
    """Monta `cortes` trozos de `beats` beats cada uno (duracion = beats*60/bpm), rotando clips.
    Cada trozo empieza donde acabo el anterior de ese mismo clip (o vuelve a 0 si no queda)."""
    if bpm <= 0 or beats <= 0 or cortes <= 0:
        raise ValueError("bpm, beats y cortes deben ser positivos")
    seg = beats * 60.0 / bpm
    infos = [sonda(e) for e in entradas]
    durs = [x["duracion"] for x in infos]
    for e, d in zip(entradas, durs):
        if d < seg:
            raise ValueError("el clip %s dura %.2fs y un corte pide %.2fs" % (e, d, seg))
    pos = [0.0] * len(entradas)
    args, filtros, partes = [], [], []
    for k in range(cortes):
        i = k % len(entradas)
        if pos[i] + seg > durs[i] + 1e-6:
            pos[i] = 0.0
        args += ["-ss", "%.4f" % pos[i], "-t", "%.4f" % seg, "-i", entradas[i]]
        pos[i] += seg
        filtros.append("[%d:v]scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2,"
                       "setsar=1,fps=%d,format=yuv420p[v%d]" % (k, ancho, alto, ancho, alto, fps, k))
        filtros.append(audio_o_silencio(k, "r%d" % k, infos[i]["tiene_audio"], seg))
        filtros.append("[r%d]atrim=0:%.4f,asetpts=N/SR/TB[a%d]" % (k, seg, k))
        partes.append("[v%d][a%d]" % (k, k))
    fc = ";".join(filtros) + ";" + "".join(partes) + "concat=n=%d:v=1:a=1[v][a]" % cortes
    ff(*args, "-filter_complex", fc, "-map", "[v]", "-map", "[a]", *CODEC_WEB, salida)
    return salida_ok(salida)


def punch_in(entrada, salida, desde, hasta, zoom=1.3):
    """Acerca el plano (zoom centrado) solo entre `desde` y `hasta` segundos."""
    if zoom <= 1 or hasta <= desde:
        raise ValueError("zoom > 1 y hasta > desde")
    inf = sonda(entrada)
    w, h = inf["ancho"], inf["alto"]
    fc = ("[0:v]split[b][z];[z]crop=iw/%.4f:ih/%.4f,scale=%d:%d:flags=lanczos[zz];"
          "[b][zz]overlay=enable='between(t,%.3f,%.3f)'[v]" % (zoom, zoom, w, h, desde, hasta))
    ff("-i", entrada, "-filter_complex", fc, "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-crf", "20",
       "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "copy", salida)
    return salida_ok(salida)


def transicion(salida, clip1, clip2, tipo="fade", dur=1.0, fps=30):
    """Une dos clips con una transicion xfade (+ acrossfade de audio)."""
    if tipo not in TIPOS_XFADE:
        raise ValueError("tipo no soportado: %s (%s)" % (tipo, ", ".join(TIPOS_XFADE)))
    i1, i2 = sonda(clip1), sonda(clip2)
    d1, d2 = i1["duracion"], i2["duracion"]
    if dur >= min(d1, d2):
        raise ValueError("la transicion no puede durar mas que un clip")
    off = d1 - dur
    norm = "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=%d,format=yuv420p" % fps
    fc = ("[0:v]%s[a];[1:v]%s[b];[a][b]xfade=transition=%s:duration=%s:offset=%.3f[v];"
          "%s;%s;[x][y]acrossfade=d=%s[au]"
          % (norm, norm, tipo, dur, off, audio_o_silencio(0, "x", i1["tiene_audio"], d1),
             audio_o_silencio(1, "y", i2["tiene_audio"], d2), dur))
    ff("-i", clip1, "-i", clip2, "-filter_complex", fc, "-map", "[v]", "-map", "[au]", *CODEC_WEB, salida)
    return salida_ok(salida)


def crear_cube(ruta, estilo="calido", n=17):
    """Genera un LUT .cube sencillo (calido/frio/contraste) para no depender de descargas."""
    def f(r, g, b):
        if estilo == "calido":
            return min(1, r * 1.08 + 0.02), g, max(0, b * 0.90)
        if estilo == "frio":
            return max(0, r * 0.92), g, min(1, b * 1.08 + 0.02)
        if estilo == "contraste":
            c = lambda x: min(1, max(0, (x - 0.5) * 1.2 + 0.5))  # noqa: E731
            return c(r), c(g), c(b)
        raise ValueError("estilo: calido|frio|contraste")
    lineas = ['TITLE "nova_%s"' % estilo, "LUT_3D_SIZE %d" % n]
    for bi in range(n):
        for gi in range(n):
            for ri in range(n):
                r, g, b = f(ri / (n - 1), gi / (n - 1), bi / (n - 1))
                lineas.append("%.5f %.5f %.5f" % (r, g, b))
    Path(ruta).write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return ruta


def lut(entrada, salida, cube):
    """Aplica un LUT 3D (.cube) a todo el video."""
    ff("-i", entrada, "-vf", "lut3d='%s'" % esc_filtro(cube), "-c:v", "libx264", "-crf", "20",
       "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "copy", salida)
    return salida_ok(salida)


def _cli_beat(a):
    p = argparse.ArgumentParser(prog="al_beat")
    p.add_argument("salida"), p.add_argument("entradas", nargs="+")
    p.add_argument("--bpm", type=float, required=True), p.add_argument("--beats", type=int, default=4)
    p.add_argument("--cortes", type=int, default=8)
    x = p.parse_args(a)
    print(al_beat(x.salida, x.entradas, x.bpm, x.beats, x.cortes))


def _cli_punch(a):
    p = argparse.ArgumentParser(prog="punch_in")
    p.add_argument("entrada"), p.add_argument("salida")
    p.add_argument("--desde", type=float, required=True), p.add_argument("--hasta", type=float, required=True)
    p.add_argument("--zoom", type=float, default=1.3)
    x = p.parse_args(a)
    print(punch_in(x.entrada, x.salida, x.desde, x.hasta, x.zoom))


def _cli_trans(a):
    p = argparse.ArgumentParser(prog="transicion")
    p.add_argument("salida"), p.add_argument("clip1"), p.add_argument("clip2")
    p.add_argument("--tipo", default="fade"), p.add_argument("--dur", type=float, default=1.0)
    x = p.parse_args(a)
    print(transicion(x.salida, x.clip1, x.clip2, x.tipo, x.dur))


def _cli_lut(a):
    p = argparse.ArgumentParser(prog="lut")
    p.add_argument("entrada"), p.add_argument("salida")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--cube"), g.add_argument("--estilo", choices=("calido", "frio", "contraste"))
    x = p.parse_args(a)
    cube = x.cube or crear_cube(str(Path(x.salida).with_suffix(".cube")), x.estilo)
    print(lut(x.entrada, x.salida, cube))


TABLA = {"al_beat": _cli_beat, "punch_in": _cli_punch, "transicion": _cli_trans, "lut": _cli_lut}

if __name__ == "__main__":
    sys.exit(main_cli(__doc__, TABLA))
