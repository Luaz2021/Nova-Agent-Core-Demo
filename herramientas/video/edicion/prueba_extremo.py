"""Prueba de punta a punta: clip de prueba (testsrc + tono) -> recetas -> proyecto MLT -> melt -> revisor.

  python prueba_extremo.py [--carpeta SALIDA]
Sin melt instalado, salta el render de melt (lo dice claro) y verifica el resto.
"""
import argparse
import sys
from datetime import datetime
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kdenlive_mlt  # noqa: E402
import nivel1_basico as n1  # noqa: E402
import nivel2_intermedio as n2  # noqa: E402
import revisor_video  # noqa: E402
from _comun import ff, melt  # noqa: E402


def generar_clip_prueba(ruta, seg=6, freq=440, color_testsrc=True):
    """Clip 1280x720 30 fps con testsrc2 y un tono (sin archivos externos)."""
    ff("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=%s" % seg,
       "-f", "lavfi", "-i", "sine=frequency=%s:sample_rate=48000:duration=%s" % (freq, seg),
       "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(ruta))
    return ruta


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--carpeta")
    x = ap.parse_args(argv)
    # Regla del usuario (07/12): Nova genera en su scratch salvo que le den una carpeta concreta.
    scratch = Path(__file__).resolve().parents[3] / "scratch"
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
        import nova_rutas

        scratch = nova_rutas.scratch_dir(crear=False)
    except Exception:
        pass
    if x.carpeta:
        base = Path(x.carpeta)
    elif scratch.is_dir():
        base = scratch / "video_edicion" / datetime.now().strftime("prueba_%Y-%m-%d_%H%M")
    else:
        base = Path(tempfile.mkdtemp(prefix="nova_video_"))
    base.mkdir(parents=True, exist_ok=True)
    print("carpeta:", base)
    a, b = generar_clip_prueba(base / "a.mp4", 6, 440), generar_clip_prueba(base / "b.mp4", 6, 660)
    n1.cortar(str(a), str(base / "a_corte.mp4"), 1, 4)
    n2.lut(str(base / "a_corte.mp4"), str(base / "a_lut.mp4"), n2.crear_cube(str(base / "calido.cube"), "calido"))
    n1.normalizar(str(base / "a_lut.mp4"), str(base / "a_norm.mp4"), -16)
    mlt = base / "proyecto.mlt"
    dur = kdenlive_mlt.escribir_mlt(mlt, [(str(base / "a_norm.mp4"), None, None), (str(b), 0.0, 3.0)])
    kdenlive_mlt.escribir_edl(base / "proyecto.edl", [(str(base / "a_norm.mp4"), None, None), (str(b), 0.0, 3.0)])
    print("proyecto MLT: %s (%.1f s)" % (mlt, dur))
    final = base / "final.mp4"
    if melt():
        kdenlive_mlt.renderizar(mlt, str(final))
        origen = "melt"
    else:
        print("AVISO: melt NO instalado; render de respaldo con ffmpeg (unir). Instala Kdenlive para el real.")
        n1.cortar(str(b), str(base / "b_corte.mp4"), 0, 3)
        n1.unir(str(final), [str(base / "a_norm.mp4"), str(base / "b_corte.mp4")])
        origen = "ffmpeg (sin melt)"
    ok, informe, _ = revisor_video.revisar(final, base / "fotogramas", dur_esperada=dur, tol=0.6, res="1280x720")
    print("render por:", origen)
    print(informe)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
