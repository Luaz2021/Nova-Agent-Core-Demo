"""Tests de recortar_producto.py con imagenes sinteticas (sin BiRefNet: se pasa la mascara).
Ejecutar con el venv de fotos: <python del entorno de fotos> -m pytest test_recortar_producto.py -q
"""
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("scipy")
from PIL import Image  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recortar_producto as rp  # noqa: E402

AZUL = np.array([0.18, 0.18, 0.37], np.float32)      # fondo azul marino (como p4)
MORADO = np.array([0.47, 0.20, 0.35], np.float32)    # batido opaco


def escena(h=240, w=320):
    """Fondo azul liso; vaso = disco morado opaco + aro de plastico (fondo + 40 % de blanco) que toca el contorno;
    una mancha clara dentro del liquido (brillo) que NO toca el contorno; un arandano suelto."""
    yy, xx = np.mgrid[0:h, 0:w]
    rgb = np.broadcast_to(AZUL, (h, w, 3)).copy()
    r = np.hypot(yy - 120, xx - 150)
    liquido = r < 77
    aro = (r >= 77) & (r < 82)
    rgb[liquido] = MORADO
    rgb[aro] = 0.6 * AZUL + 0.4 * 1.0
    brillo = np.hypot(yy - 120, xx - 150) < 10
    rgb[brillo] = 0.6 * AZUL + 0.4 * 1.0          # mismo color que el aro, pero en el interior
    fruta = np.hypot(yy - 30, xx - 285) < 14
    rgb[fruta] = 0.5 * AZUL + 0.5 * 0.9           # suelto: tambien 'fondo + gris', pero no es el objeto principal
    mascara = (liquido | aro | fruta).astype(np.float32)
    return rgb, mascara, {"liquido": liquido, "aro": aro, "brillo": brillo, "fruta": fruta}


def test_diagnostico():
    assert "textura" in rp.diagnostico(np.ones((50, 50), np.float32))
    assert "vacia" in rp.diagnostico(np.zeros((50, 50), np.float32))
    m = np.zeros((50, 50), np.float32)
    m[10:30, 10:30] = 1
    assert rp.diagnostico(m) == ""


def test_alisar_alfa_respeta_interior_y_fondo():
    m = np.zeros((60, 60), np.float32)
    m[15:45, 15:45] = 1
    a = rp.alisar_alfa(m)
    assert a[30, 30] == 1.0 and a[2, 2] == 0.0
    assert a.min() >= 0 and a.max() <= 1
    # el borde queda suave pero no se ensancha: fuera a 2 px ya es 0
    assert a[30, 12] == 0.0


def test_ajuste_gris_recupera_mezcla_y_rechaza_color():
    bg = np.broadcast_to(AZUL, (1, 2, 3)).copy()
    pix = np.zeros((1, 2, 3), np.float32)
    pix[0, 0] = 0.7 * AZUL + 0.3 * 0.9          # fondo visto a traves de plastico
    pix[0, 1] = MORADO                           # liquido de color: no encaja en el modelo
    a, g, r = rp.ajuste_gris(pix, bg)
    assert abs(a[0, 0] - 0.3) < 0.03 and abs(g[0, 0] - 0.9) < 0.05 and r[0, 0] < 0.01
    assert r[0, 1] > 0.1


def test_es_fondo_liso():
    rgb, _, _ = escena()
    liso, bg = rp.es_fondo_liso(rgb)
    assert liso and np.allclose(bg[0, 0], AZUL, atol=0.02)
    ruido = np.random.default_rng(0).random(rgb.shape).astype(np.float32)
    assert not rp.es_fondo_liso(ruido)[0]


def test_vidrio_solo_el_aro():
    rgb, m, z = escena()
    _, bg = rp.es_fondo_liso(rgb)
    alfa, peso, F_gris, aviso = rp.vidrio(rgb, m, bg)
    assert aviso == ""
    nucleo_aro = z["aro"] & (np.hypot(*np.mgrid[0:240, 0:320] - np.array([120, 150])[:, None, None]) > 78) \
        & (np.hypot(*np.mgrid[0:240, 0:320] - np.array([120, 150])[:, None, None]) < 81)
    assert abs(float(np.median(alfa[nucleo_aro])) - 0.4) < 0.08          # el aro pasa a ~40 % opaco
    assert float(np.median(F_gris[nucleo_aro][:, 0])) > 0.9              # y su color es gris claro, no azul
    assert alfa[z["brillo"]].min() > 0.99                                # el brillo interior NO se toca
    assert alfa[z["fruta"]].min() > 0.99                                 # la fruta suelta NO se toca
    assert alfa[120, 150 - 40] == 1.0                                    # el liquido sigue opaco


def test_vidrio_caja_limita():
    rgb, m, z = escena()
    _, bg = rp.es_fondo_liso(rgb)
    alfa, _, _, _ = rp.vidrio(rgb, m, bg, caja=(0, 0, 150, 240))        # solo la mitad izquierda
    assert alfa[120, 150 + 79] == 1.0 and alfa[120, 150 - 79] < 0.6


def test_vidrio_se_apaga_si_el_producto_es_del_tono_del_fondo():
    h, w = 200, 200
    rgb = np.broadcast_to(AZUL, (h, w, 3)).copy()
    yy, xx = np.mgrid[0:h, 0:w]
    disco = np.hypot(yy - 100, xx - 100) < 60
    rgb[disco] = 0.5 * AZUL + 0.5 * 0.95           # todo el producto es 'fondo + blanco' (leche sobre crema)
    m = disco.astype(np.float32)
    _, bg = rp.es_fondo_liso(rgb)
    alfa, peso, _, aviso = rp.vidrio(rgb, m, bg)
    assert "desactivado" in aviso and np.array_equal(alfa, m) and not peso.any()


def test_procesar_y_hoja():
    pytest.importorskip("pymatting")
    rgb, m, _ = escena()
    r = rp.procesar(rgb, m)                       # por defecto: sin vidrio y sin luz de borde
    assert r["rgba"].size == (320, 240) and r["rgba"].mode == "RGBA"
    assert not r["zona_vidrio"].any()
    np.testing.assert_allclose(np.asarray(r["rgba"])[120, 110, :3] / 255, MORADO, atol=0.02)
    rv = rp.procesar(rgb, m, con_vidrio=True)
    assert rv["zona_vidrio"].any()
    colores = [("claro", (245, 245, 245)), ("oscuro", (20, 20, 24))]
    hj = rp.hoja([("final", rv["rgba"])], rv["alfa"], colores, extra=rp.puntos_de_vidrio(rv["zona_vidrio"]))
    assert hj.width > 0 and hj.height > 0
    assert r["sombra"].shape == (240, 320) and r["sombra"].max() <= 0.28 + 1e-6


def test_cli_con_mascara(tmp_path):
    pytest.importorskip("pymatting")
    rgb, m, _ = escena()
    foto = tmp_path / "vaso.png"
    Image.fromarray((rgb * 255).astype(np.uint8)).save(foto)
    mas = tmp_path / "mascara.png"
    Image.fromarray((m * 255).astype(np.uint8)).save(mas)
    out = tmp_path / "salida"
    assert rp.main([str(foto), "--mascara", str(mas), "--salida", str(out), "--vidrio", "--recorta"]) == 0
    for f in ("vaso.png", "vaso_sombra.png", "vaso_hoja.png"):
        assert (out / f).exists()
    assert Image.open(out / "vaso.png").size[0] < 320            # --recorta lo ha recortado al objeto


def test_freno_ram():
    assert rp.freno_ram(None, True) == "" and rp.freno_ram(3.5, True) == ""
    assert "0.8 GB" in rp.freno_ram(0.8, True)
    assert "sin CUDA" in rp.freno_ram(3.5, False) and rp.freno_ram(9, False) == ""
    libre = rp.ram_libre_gb()
    assert libre is None or 0 < libre < 1024


def test_cli_sin_ram_no_carga_el_modelo(tmp_path, monkeypatch):
    import types
    monkeypatch.setitem(sys.modules, "onnxruntime", types.SimpleNamespace(get_available_providers=lambda: []))
    monkeypatch.setattr(rp, "ram_libre_gb", lambda: 0.8)
    monkeypatch.setattr(rp, "mascara_birefnet", lambda *a: pytest.fail("no debe cargar el modelo"))
    assert rp.main([str(tmp_path / "foto.jpg"), "--salida", str(tmp_path / "o")]) == 3
    assert not (tmp_path / "o").exists()


def test_cuda_que_no_arranca_avisa_y_frena(monkeypatch, capsys):
    import types
    ses = types.SimpleNamespace(inner_session=types.SimpleNamespace(get_providers=lambda: ["CPUExecutionProvider"]))
    monkeypatch.setitem(sys.modules, "onnxruntime", types.SimpleNamespace(preload_dlls=lambda: None))
    monkeypatch.setitem(sys.modules, "rembg", types.SimpleNamespace(
        new_session=lambda *a, **k: ses, remove=lambda im, **k: im.convert("L")))
    monkeypatch.setattr(rp, "_SESIONES", {})
    monkeypatch.setattr(rp, "ram_libre_gb", lambda: 4.0)
    with pytest.raises(rp.SinMemoria):
        rp.mascara_birefnet(np.zeros((8, 8, 3), np.uint8))
    assert "CPU" in capsys.readouterr().out
    monkeypatch.setattr(rp, "ram_libre_gb", lambda: 9.0)
    assert rp.mascara_birefnet(np.zeros((8, 8, 3), np.uint8)).shape == (8, 8)


def test_cli_rechaza_textura(tmp_path):
    foto = tmp_path / "cortina.png"
    Image.fromarray(np.full((80, 80, 3), 200, np.uint8)).save(foto)
    mas = tmp_path / "m.png"
    Image.fromarray(np.full((80, 80), 255, np.uint8)).save(mas)
    assert rp.main([str(foto), "--mascara", str(mas), "--salida", str(tmp_path / "o")]) == 1
    assert not (tmp_path / "o" / "cortina.png").exists()
