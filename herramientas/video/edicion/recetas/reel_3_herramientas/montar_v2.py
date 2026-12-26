"""Montaje del reel v2 (copia fiel del formato del reel de referencia, personajes y guion propios).

  python montar_v2.py                 # montaje final con render/v2_*.mp4  -> montaje/reel_v2.mp4
  python montar_v2.py --provisional   # fondos de prueba (v1)             -> montaje/reel_v2_provisional.mp4
  python montar_v2.py --provisional --probar 5,9.5,27   # solo guarda PNG de esos instantes en montaje/pruebas_v2/
Opciones: --reusar-base (no vuelve a renderizar la base con melt), --sin-audio (se queda en el vídeo con rótulos).

Pasos: 1) base con kdenlive_mlt + melt (partido 0-2,5 | gris 2,5-8,6 | set 8,6-41)  2) rótulos animados por fotograma
(rotulos_v2.py, PIL -> ffmpeg rawvideo -> libx264 crf 18)  3) voz (adelay) + música -> multipista -> -14 LUFS -> revisor.
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

R = Path(__file__).resolve().parents[1]
# Carpeta de herramientas de edición (kdenlive_mlt, nivel1..3, revisor): se busca hacia arriba desde este archivo y,
# si la receta se copió a un proyecto fuera del arnés, en el .gemini del usuario (sin rutas de un equipo concreto).
ED = next((p for p in Path(__file__).resolve().parents if (p / "kdenlive_mlt.py").is_file()),
          Path.home() / ".gemini" / "antigravity" / "herramientas" / "video" / "edicion")
sys.path.insert(0, str(ED))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kdenlive_mlt  # noqa: E402
import nivel1_basico as n1  # noqa: E402
import nivel3_avanzado as n3  # noqa: E402
import revisor_video  # noqa: E402
import rotulos_v2  # noqa: E402
from _comun import sonda  # noqa: E402

W, H, FPS = 1080, 1920, 30
T_TOTAL = 41.0
T_GRIS, T_SET = 2.5, 8.6
M = R / "montaje"
REN = R / "render"
TMP = M / "tmp_v2"


def ff(*a):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, a)], check=True)


def duracion(p):
    return sonda(str(p))["duracion"]


def alargar(src, dur, destino):
    """Devuelve un archivo con al menos `dur` segundos: si la fuente es más corta, la repite en bucle."""
    if duracion(src) >= dur + 0.05:
        return Path(src)
    ff("-stream_loop", "-1", "-i", src, "-t", "%.3f" % (dur + 0.3), "-vf", "scale=%d:%d:force_original_aspect_ratio=increase,"
       "crop=%d:%d,fps=%d" % (W, H, W, H, FPS), "-an", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", destino)
    return Path(destino)


def preparar_fondos(prov):
    TMP.mkdir(exist_ok=True)
    if prov:
        arriba, abajo = REN / "gris.mp4", REN / "set_media.mp4"
        gris, set_ = REN / "gris.mp4", REN / "set_media.mp4"
    else:
        arriba, abajo = REN / "v2_sin_nada.mp4", REN / "v2_con_las_3.mp4"
        gris, set_ = REN / "v2_gris.mp4", REN / "v2_set.mp4"
        for p in (arriba, abajo, gris, set_):
            if not p.exists():
                raise SystemExit("falta %s (usa --provisional mientras no estén los renders v2)" % p)
    # plano partido: dos mitades 1080x960 apiladas
    partido = TMP / "partido_v2.mp4"
    mitad = "scale=%d:960:force_original_aspect_ratio=increase,crop=%d:960,fps=%d,setsar=1" % (W, W, FPS)
    ff("-stream_loop", "-1", "-i", arriba, "-stream_loop", "-1", "-i", abajo, "-filter_complex",
       "[0:v]%s[a];[1:v]%s[b];[a][b]vstack[v]" % (mitad, mitad), "-map", "[v]", "-t", "%.3f" % (T_GRIS + 0.3), "-an",
       "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", partido)
    gris = alargar(gris, T_SET - T_GRIS, TMP / "gris_largo.mp4")
    set_ = alargar(set_, T_TOTAL - T_SET, TMP / "set_largo.mp4")
    for nombre, p, need in (("gris", gris, T_SET - T_GRIS), ("set", set_, T_TOTAL - T_SET)):
        d = duracion(p)
        if d < need:
            print("AVISO: %s dura %.2f s y hacen falta %.2f" % (nombre, d, need))
    return partido, gris, set_


def base_video(prov, reusar):
    base = TMP / ("base_melt_prov.mp4" if prov else "base_melt.mp4")
    if reusar and base.exists():
        return base
    partido, gris, set_ = preparar_fondos(prov)
    clips = [(str(partido), 0.0, T_GRIS), (str(gris), 0.0, T_SET - T_GRIS), (str(set_), 0.0, T_TOTAL - T_SET)]
    mlt = M / ("reel_v2_prov.mlt" if prov else "reel_v2.mlt")
    dur = kdenlive_mlt.escribir_mlt(mlt, clips, ancho=W, alto=H, fps=FPS)
    kdenlive_mlt.escribir_edl(M / "reel_v2.edl", clips, fps=FPS)
    kdenlive_mlt.renderizar(mlt, str(base))
    print("base melt: %.2f s (esperado %.2f), real %.2f s" % (dur, T_TOTAL, duracion(base)))
    return base


def lector(base, ss=None):
    args = ["ffmpeg", "-hide_banner", "-loglevel", "error"]
    if ss is not None:
        args += ["-ss", "%.3f" % ss]
    args += ["-i", str(base), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    return subprocess.Popen(args, stdout=subprocess.PIPE, bufsize=W * H * 3 * 2)


def leer(p):
    n = W * H * 3
    buf = bytearray()
    while len(buf) < n:
        c = p.stdout.read(n - len(buf))
        if not c:
            return None
        buf += c
    return Image.frombuffer("RGB", (W, H), bytes(buf), "raw", "RGB", 0, 1)


def probar(base, tiempos, caps):
    out = M / "pruebas_v2"
    out.mkdir(exist_ok=True)
    for t in tiempos:
        p = lector(base, ss=t)
        img = leer(p)
        p.kill()
        img = img.copy()
        rotulos_v2.componer(img, t, caps)
        f = out / ("t_%05.2f.png" % t)
        img.save(f)
        print(f)


def con_rotulos(base, caps, destino):
    n = int(round(T_TOTAL * FPS))
    dec = lector(base)
    enc = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                            "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-crf", "18",
                            "-preset", "medium", "-pix_fmt", "yuv420p", str(destino)], stdin=subprocess.PIPE)
    t0 = time.time()
    for i in range(n):
        img = leer(dec)
        if img is None:
            raise SystemExit("la base se acabó en el fotograma %d de %d" % (i, n))
        img = img.copy()
        rotulos_v2.componer(img, i / float(FPS), caps)
        enc.stdin.write(img.tobytes())
        if i % 150 == 0:
            print("  fotograma %d/%d (%.0f s)" % (i, n, time.time() - t0), flush=True)
    enc.stdin.close()
    enc.wait()
    dec.kill()
    if enc.returncode != 0:
        raise SystemExit("ffmpeg (codificación) falló")


def audio(video_sin_audio, final):
    segs = sorted((R / "audio" / "ayla_v2").glob("seg_*.wav"))
    if len(segs) != len(rotulos_v2.INICIOS):
        raise SystemExit("hay %d wav y %d frases" % (len(segs), len(rotulos_v2.INICIOS)))
    ent, fs = [], []
    for i, (w, a) in enumerate(zip(segs, rotulos_v2.INICIOS)):
        ent += ["-i", w]
        ms = int(a * 1000)
        fs.append("[%d:a]aresample=48000,adelay=%d|%d[v%d]" % (i, ms, ms, i))
    voz = TMP / "voz_v2.wav"
    n = len(segs)
    ff(*ent, "-filter_complex", ";".join(fs) + ";" + "".join("[v%d]" % i for i in range(n))
       + "amix=inputs=%d:normalize=0,apad,atrim=0:%.3f[a]" % (n, T_TOTAL), "-map", "[a]", voz)
    musica = TMP / "musica_v2.wav"
    ff("-f", "lavfi", "-i",
       "aevalsrc='0.10*(sin(2*PI*220*t)+0.7*sin(2*PI*277.2*t)+0.6*sin(2*PI*329.6*t)+0.4*sin(2*PI*415.3*t))"
       "*(0.6+0.4*sin(2*PI*0.25*t))+0.25*sin(2*PI*55*t)*exp(-12*mod(t,0.6))':s=48000:d=%.3f" % T_TOTAL,
       "-af", "lowpass=f=1800,afade=t=in:d=1,afade=t=out:st=%.3f:d=1.2" % (T_TOTAL - 1.2), musica)
    mezcla = TMP / "mezcla_v2.mp4"
    n3.multipista(str(mezcla), str(video_sin_audio), [(str(voz), 0, 1.0), (str(musica), 0, 0.3)])
    n1.normalizar(str(mezcla), str(final), -14)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provisional", action="store_true")
    ap.add_argument("--probar", help="instantes (s) separados por comas: guarda PNG y termina")
    ap.add_argument("--reusar-base", action="store_true")
    ap.add_argument("--sin-audio", action="store_true")
    a = ap.parse_args()
    marcas = [("inicio", time.time())]

    def marca(n):
        marcas.append((n, time.time()))
        print("[%s] %.1f s" % (n, marcas[-1][1] - marcas[-2][1]), flush=True)

    caps = rotulos_v2.construir()
    marca("guion y capas")
    base = base_video(a.provisional, a.reusar_base or bool(a.probar))
    marca("base melt")
    if a.probar:
        probar(base, [float(x) for x in a.probar.split(",")], caps)
        marca("pruebas")
        return 0
    TMP.mkdir(exist_ok=True)
    sin_audio = TMP / ("con_rotulos_prov.mp4" if a.provisional else "con_rotulos.mp4")
    con_rotulos(base, caps, sin_audio)
    marca("rótulos por fotograma + codificación")
    final = M / ("reel_v2_provisional.mp4" if a.provisional else "reel_v2.mp4")
    if a.sin_audio:
        return 0
    audio(sin_audio, final)
    marca("audio")
    ok, informe, _ = revisor_video.revisar(final, M / "fotogramas_v2", dur_esperada=T_TOTAL, tol=0.5, res="1080x1920",
                                           lufs_obj=-14)
    print(informe)
    marca("revisor")
    print("TOTAL %.1f s" % (time.time() - marcas[0][1]))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
