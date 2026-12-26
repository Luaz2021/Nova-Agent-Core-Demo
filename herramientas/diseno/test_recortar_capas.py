"""Tests de recortar_capas.py con una imagen sintetica: PY -m pytest test_recortar_capas.py  (o PY test_recortar_capas.py)."""
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import recortar_capas as rc


def abre(p):
    with Image.open(p) as f:
        return f.convert("RGBA")

BG = np.array([241, 184, 198], np.float32)


def escena(w=480, h=270, ruido=1.0, semilla=1):
    """Fondo rosa con ruido + degradado suave, un 'vaso' grande con borde suave, una 'fruta' roja y una mota."""
    rng = np.random.default_rng(semilla)
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float32)
    bg = BG + (xs / w - 0.5)[..., None] * 6
    im = bg.copy()
    def disco(cx, cy, rx, ry):
        r = np.sqrt(((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2)
        return np.clip((1 - r) * min(rx, ry) / 1.2 + 0.5, 0, 1)   # borde con ~1,2 px de transicion
    a_vaso = disco(240, 150, 60, 100)
    a_fruta = disco(100, 70, 22, 22)
    a_mota = disco(400, 60, 8, 8)
    for a, col in ((a_vaso, (200, 90, 110)), (a_fruta, (200, 20, 30)), (a_mota, (60, 60, 150))):
        im = im * (1 - a[..., None]) + np.array(col, np.float32) * a[..., None]
    return np.clip(im + rng.normal(0, ruido, im.shape), 0, 255).astype(np.uint8)


def web_sintetica(tmp):
    raiz = Path(tmp)
    (raiz / "assets" / "flow").mkdir(parents=True)
    Image.fromarray(escena()).save(raiz / "assets" / "flow" / "prueba.webp", "WEBP", quality=100)
    return raiz


def test_matte_reproduce_la_foto():
    im = escena().astype(np.float32)
    bg = rc.fondo_modelo(im)
    alfa, F = rc.matte(im, bg)
    comp = alfa[..., None] * F + (1 - alfa[..., None]) * bg
    assert np.abs(comp - im).mean() < 3.0
    assert alfa.min() >= 0 and alfa.max() <= 1


def test_fondo_es_transparente_y_objeto_opaco():
    im = escena().astype(np.float32)
    alfa, _ = rc.matte(im, rc.fondo_modelo(im))
    assert alfa[5:30, 5:30].max() < 0.02            # fondo limpio
    assert alfa[150, 240] > 0.99                    # centro del vaso


def test_sin_halo_de_fondo_en_el_borde():
    """El color del borde de la fruta no debe arrastrar el rosa del fondo: su F debe parecerse a la fruta (rojo)."""
    im = escena().astype(np.float32)
    alfa, F = rc.matte(im, rc.fondo_modelo(im))
    ys, xs = np.mgrid[0:270, 0:480]
    r = np.hypot(xs - 100, ys - 70)
    borde = (r > 19) & (r < 24) & (alfa > 0.3)
    assert borde.any()
    # el verde/azul de F en el borde (rosa tiene G alto): el G medio debe ser bajo como en el rojo (20), no ~180 como el rosa
    assert F[borde][:, 1].mean() < 70


def test_recorta_genera_capas_y_formato(tmp_path=None):
    with tempfile.TemporaryDirectory() as tmp:
        raiz = web_sintetica(tmp)
        capas = rc.recorta(raiz, "prueba")
        assert len(capas) >= 2                      # principal + al menos la fruta
        for c in capas:
            assert set(c) == {"src", "x", "y", "w", "h"}
            assert 0 <= c["x"] <= 100 and 0 <= c["y"] <= 100 and c["w"] > 0 and c["h"] > 0
            im = abre(raiz / c["src"])
            assert im.size[0] > 0
        # compuesta sobre el fondo reproduce la foto
        foto = np.asarray(abre(raiz / "assets" / "flow" / "prueba.webp").convert("RGB")).astype(np.float32)
        W, H = 480, 270
        base = Image.new("RGBA", (W, H), tuple(int(v) for v in rc.fondo_modelo(foto)[10, 10]) + (255,))
        for c in capas:
            base.alpha_composite(abre(raiz / c["src"]), (round(c["x"] / 100 * W), round(c["y"] / 100 * H)))
        assert np.abs(np.asarray(base.convert("RGB")).astype(np.float32) - foto).mean() < 3.0


def test_main_conserva_otros_ids():
    with tempfile.TemporaryDirectory() as tmp:
        raiz = web_sintetica(tmp)
        (raiz / "js").mkdir()
        (raiz / "js" / "capas.js").write_text('window.CAPAS = {"otro": [{"src": "x.webp", "x": 1, "y": 2, "w": 3, "h": 4}]};\n', encoding="utf-8")
        sys.argv = ["recortar_capas.py", str(raiz), "prueba"]
        assert rc.main() == 0
        datos = json.loads((raiz / "js" / "capas.js").read_text(encoding="utf-8").split("window.CAPAS = ", 1)[1].rsplit(";", 1)[0])
        assert "otro" in datos and "prueba" in datos


if __name__ == "__main__":
    import traceback
    fallos = 0
    for nombre, fn in sorted(globals().items()):
        if nombre.startswith("test_") and callable(fn):
            try:
                fn(); print("OK  ", nombre)
            except Exception:
                fallos += 1; print("FALLA", nombre); traceback.print_exc()
    sys.exit(1 if fallos else 0)
