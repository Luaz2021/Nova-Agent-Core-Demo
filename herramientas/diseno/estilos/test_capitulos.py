"""Tests de capitulos.py. Uso: python test_capitulos.py  (imprime N/N)."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capitulos as C  # noqa: E402

MEDIOS = {"montado": "medios/montado_1.webp", "claro": "medios/estudio_claro.webp", "macro_1": "medios/macro_1.webp",
          "macro_2": "medios/macro_2.webp", "macro_3": "medios/macro_3.webp", "uso": "medios/muneca_1.webp",
          "video": "medios/video_agua_1.mp4"}
SIN = {k: None for k in MEDIOS}
M = C.MUESTRAS["reloj"]
REALES = ["Rolex", "Submariner", "Oyster", "Cerachrom", "Chromalight", "Triplock"]

tests = []


def t(f):
    tests.append(f)
    return f


@t
def lujo_positivos():
    for txt, esperado in [("quiero una web para mi relojería artesanal en Sevilla", "reloj"), ("relojeria", "reloj"),
                          ("un relojero de Madrid", "reloj"), ("Joyería en Bilbao", "joya"), ("joyeria", "joya"),
                          ("vendo joyas", "joya"), ("venta de coches de lujo", "coche"), ("coches de lujo", "coche"),
                          ("un superdeportivo", "coche"), ("concesionario de deportivos de lujo", "coche")]:
        assert C.es_lujo(txt) == esperado, (txt, C.es_lujo(txt))


@t
def lujo_negativos():
    for txt in ["taller de coches", "venta de coches", "heladería", "", "quiero un coche", None]:
        assert C.es_lujo(txt) == "", txt


@t
def render_completo():
    h = C.render(M, MEDIOS, 188, True)
    assert '<canvas id="lienzo"' in h and "<video" in h and 'name="robots" content="noindex"' in h
    assert 'data-fotogramas="188"' in h and "cap--despiece" in h and 'id="joya"' in h


@t
def render_sin_fotos():
    h = C.render(M, SIN, 188, True)
    assert not re.search(r'src=""|src="None"', h) and "None" not in h
    assert "<img" not in h and "<video" not in h and 'id="agua"' not in h


@t
def render_sin_video_usa_foto():
    h = C.render(M, {**MEDIOS, "video": None}, 188, True)
    assert "<video" not in h and 'class="agua__video"' in h and 'id="agua"' in h


@t
def render_reutiliza_fotos():
    h = C.render(M, {"montado": "a.webp", "video": None}, 0, False)
    assert h.count("<img") >= 6 and "None" not in h and 'src=""' not in h
    assert all(s == "a.webp" for s in re.findall(r'<img[^>]* src="([^"]+)"', h))


@t
def sin_fotogramas():
    h = C.render(M, MEDIOS, 0, True)
    assert "cap--despiece" not in h and "canvas" not in h and 'data-fotogramas="0"' in h
    assert "Por dentro" in h and 'class="ficha' in h


@t
def muestra_false():
    h = C.render(M, MEDIOS, 188, False)
    assert "noindex" not in h and "No es una web oficial" not in h


@t
def muestra_true_nota():
    assert "Página de muestra. No es una web oficial." in C.render(M, MEDIOS, 188, True)


@t
def escape():
    c = json.loads(json.dumps(M))
    c["marca"] = "<script>alert(1)</script>"
    h = C.render(c, MEDIOS, 188, True)
    assert "<script>alert" not in h and "&lt;script&gt;" in h


@t
def sin_marcas_reales():
    todo = json.dumps(C.MUESTRAS, ensure_ascii=False)
    plantilla = (C.PLANTILLA / "index.html").read_text(encoding="utf-8")
    for m in REALES:
        assert m.lower() not in todo.lower(), ("MUESTRAS", m)
        assert m.lower() not in plantilla.lower(), ("index.html", m)


@t
def todas_las_muestras_renderizan():
    for k, c in C.MUESTRAS.items():
        h = C.render(c, MEDIOS, 10, True)
        assert c["marca"].upper() in h and len(c["dentro"]["ficha"]) == 5 and len(c["macros"]) == 3, k
        assert len(c["manifiesto"]) == 2, k



@t
def huecos_solo_en_muestra_sin_fotos():
    sin = {k: None for k in MEDIOS}
    h = C.render(M, sin, 0, True)
    assert 'class="hueco' in h and "Foto pendiente" in h and "<img" not in h
    h2 = C.render(M, sin, 0, False)
    assert "hueco" not in h2 and "<img" not in h2
    assert "hueco" not in C.render(M, MEDIOS, 188, True)

@t
def plantilla_igual_a_render():
    esperado = C.render(M, MEDIOS, 188, True)
    real = (C.PLANTILLA / "index.html").read_text(encoding="utf-8")
    assert real == esperado


@t
def montar_y_contar():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        av = C.montar(d, M, SIN, 0, True)
        p = Path(d)
        assert (p / "index.html").exists() and (p / "css" / "estilo.css").exists() and (p / "js" / "app.js").exists()
        assert (p / "servir.py").exists() and (p / "ABRIR_WEB.cmd").exists() and (p / "CERRAR_WEB.cmd").exists()
        assert av and C.contar_fotogramas(d) == 0
        (p / "fotogramas").mkdir()
        (p / "fotogramas" / "f_001.webp").write_bytes(b"x")
        assert C.contar_fotogramas(d) == 1


if __name__ == "__main__":
    ok = 0
    for f in tests:
        try:
            f()
            ok += 1
        except Exception as ex:
            print(f"FALLA {f.__name__}: {type(ex).__name__}: {ex}")
    print(f"{ok}/{len(tests)}")
    sys.exit(0 if ok == len(tests) else 1)
