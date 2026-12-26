"""REVISOR DE VIDEO (sin modelos locales): duracion, resolucion, audio, LUFS, negros, silencios y
fotogramas en cada corte. Informe en texto. Codigo de salida 0 = OK, 1 = hay fallos.

  python revisor_video.py VIDEO [--carpeta SALIDA] [--dur-esperada 10 --tol 0.5] [--res 1280x720]
                          [--lufs -14 --tol-lufs 2] [--max-negro 0.5] [--max-silencio 2]
Los fotogramas se guardan como JPG para que Nova los mire (view_file) y el usuario los vea.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _comun import ejecutar, ffmpeg, ff, sonda  # noqa: E402


def _stderr(args):
    return ejecutar([ffmpeg(), "-hide_banner", "-nostats", *args]).stderr


def tramos_negros(video, umbral_dur=0.1):
    txt = _stderr(["-i", video, "-vf", "blackdetect=d=%s:pix_th=0.10" % umbral_dur, "-an", "-f", "null", "-"])
    return [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", txt)]


def tramos_silencio(video, db=-50, dur=0.5):
    txt = _stderr(["-i", video, "-vn", "-af", "silencedetect=noise=%ddB:d=%s" % (db, dur), "-f", "null", "-"])
    ini = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", txt)]
    fin = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", txt)]
    total = None
    if len(ini) > len(fin):  # silencio hasta el final
        total = sonda(video)["duracion"]
        fin.append(total)
    return list(zip([max(0.0, i) for i in ini], fin))


def cortes_escena(video, umbral=0.3):
    """Instantes (s) donde cambia la escena = los cortes del montaje."""
    txt = _stderr(["-i", video, "-vf", "select='gt(scene,%s)',showinfo" % umbral, "-an", "-f", "null", "-"])
    return [float(t) for t in re.findall(r"pts_time:([\d.]+)", txt)]


def lufs(video):
    txt = _stderr(["-i", video, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"])
    i = re.findall(r"I:\s+(-?[\d.]+) LUFS", txt)
    return float(i[-1]) if i else None


def sacar_fotogramas(video, carpeta, cortes, dur):
    """JPG de: inicio, medio, final y un fotograma justo antes y despues de cada corte."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    marcas = [("inicio", 0.05), ("medio", dur / 2), ("final", max(0.0, dur - 0.1))]
    for n, c in enumerate(cortes, start=1):
        marcas += [("corte%02d_antes" % n, max(0.0, c - 0.08)), ("corte%02d_despues" % n, min(dur - 0.05, c + 0.08))]
    salida = []
    for nombre, t in marcas:
        ruta = carpeta / ("%s_%.2fs.jpg" % (nombre, t))
        ff("-ss", "%.3f" % t, "-i", video, "-frames:v", "1", "-vf", "scale=640:-2:out_range=full,format=yuvj420p", "-q:v", "4", str(ruta))
        if ruta.exists():
            salida.append(str(ruta))
    return salida


def revisar(video, carpeta=None, dur_esperada=None, tol=0.5, res=None, lufs_obj=None, tol_lufs=2.0,
            max_negro=0.5, max_silencio=2.0, escena=0.3):
    """Devuelve (ok, informe_texto, datos)."""
    fallos, avisos, v = [], [], str(video)
    inf = sonda(v)
    d = {"info": inf}
    if inf["duracion"] <= 0:
        fallos.append("duracion 0")
    if dur_esperada is not None and abs(inf["duracion"] - dur_esperada) > tol:
        fallos.append("duracion %.2fs, esperada %.2fs (+-%.2f)" % (inf["duracion"], dur_esperada, tol))
    if res and "%dx%d" % (inf["ancho"], inf["alto"]) != res:
        fallos.append("resolucion %sx%s, esperada %s" % (inf["ancho"], inf["alto"], res))
    if inf["ancho"] is None:
        fallos.append("no tiene pista de video")
    negros = tramos_negros(v) if inf["ancho"] else []
    d["negros"] = negros
    mal = [(a, b) for a, b in negros if b - a > max_negro]
    if mal:
        fallos.append("tramos negros largos: " + ", ".join("%.2f-%.2fs" % t for t in mal))
    elif negros:
        avisos.append("negros cortos (<= %.1fs): " % max_negro + ", ".join("%.2f-%.2fs" % t for t in negros))
    if inf["tiene_audio"]:
        L = lufs(v)
        d["lufs"] = L
        if L is None:
            fallos.append("audio sin nivel medible")
        elif lufs_obj is not None and abs(L - lufs_obj) > tol_lufs:
            fallos.append("LUFS %.1f, objetivo %.1f (+-%.1f)" % (L, lufs_obj, tol_lufs))
        sil = tramos_silencio(v)
        d["silencios"] = sil
        largo = [(a, b) for a, b in sil if b - a > max_silencio]
        if largo:
            fallos.append("silencios largos: " + ", ".join("%.2f-%.2fs" % t for t in largo))
        elif sil:
            avisos.append("silencios cortos: " + ", ".join("%.2f-%.2fs" % t for t in sil))
    else:
        avisos.append("el video no tiene audio")
        if lufs_obj is not None:
            fallos.append("se pidio LUFS pero no hay audio")
    cortes = cortes_escena(v, escena) if inf["ancho"] else []
    d["cortes"] = cortes
    fotos = []
    if carpeta and inf["ancho"]:
        fotos = sacar_fotogramas(v, carpeta, cortes[:20], inf["duracion"])
    d["fotogramas"] = fotos
    L = ["REVISION DE VIDEO: %s" % v,
         "Duracion: %.2f s | Resolucion: %sx%s | FPS: %s | Audio: %s" % (
             inf["duracion"], inf["ancho"], inf["alto"], inf["fps"], "si" if inf["tiene_audio"] else "NO"),
         "LUFS integrado: %s" % (("%.1f" % d["lufs"]) if d.get("lufs") is not None else "n/a"),
         "Cortes detectados: %d %s" % (len(cortes), ["%.2f" % c for c in cortes[:20]]),
         "Fotogramas: %d en %s" % (len(fotos), carpeta or "(no pedidos)")]
    L += ["AVISO: " + a for a in avisos] + ["FALLO: " + f for f in fallos]
    L.append("RESULTADO: " + ("OK" if not fallos else "FALLA (%d)" % len(fallos)))
    return (not fallos), "\n".join(L), d


def main(argv=None):
    ap = argparse.ArgumentParser(prog="revisor_video")
    ap.add_argument("video"), ap.add_argument("--carpeta")
    ap.add_argument("--dur-esperada", type=float), ap.add_argument("--tol", type=float, default=0.5)
    ap.add_argument("--res"), ap.add_argument("--lufs", type=float), ap.add_argument("--tol-lufs", type=float, default=2.0)
    ap.add_argument("--max-negro", type=float, default=0.5), ap.add_argument("--max-silencio", type=float, default=2.0)
    x = ap.parse_args(argv)
    ok, informe, _ = revisar(x.video, x.carpeta, x.dur_esperada, x.tol, x.res, x.lufs, x.tol_lufs,
                             x.max_negro, x.max_silencio)
    print(informe)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
