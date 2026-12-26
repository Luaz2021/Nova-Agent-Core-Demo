"""
Test de la comprobacion "tarjetas hermanas" del detector de cara de IA (20/12, Claude, modos de trabajo).
Crea html minimos en una carpeta temporal, los abre en Chromium (Playwright) y comprueba:
  - 3 tarjetas iguales con icono: en perfil panel NO hay falla de hermanas y las gemelas solo AVISAN.
  - 3 tarjetas 5/4/3 con object-fit mezclado: en panel es FALLA; en web solo AVISO.
Si no hay Playwright o navegador el test se salta (codigo de salida 0, con mensaje).
Ejecutar:  python test_detector_hermanos.py
"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as _pw:
        _pw.chromium.launch().close()
except Exception as exc:  # noqa: BLE001
    print(f"SALTADO: no hay Playwright/Chromium utilizable ({str(exc)[:80]})")
    sys.exit(0)

import detector_ia  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="t_hermanas_"))
IMG = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='300' height='200'><rect width='300' height='200' fill='%23999'/></svg>"
res = []


def check(nombre: str, cond: bool) -> None:
    res.append(cond)
    print(("OK  " if cond else "FALLA  ") + nombre)


def pagina(nombre: str, columnas: str, fits: list[str], icono: bool) -> str:
    tarjetas = "".join(
        f'<article class="tj"><div class="im"><img src="{IMG}" alt="" style="object-fit:{f}"></div>'
        f'<h3>{("🔧 " if icono else "")}Equipo {i}</h3><p>Pie de la tarjeta {i}</p></article>' for i, f in enumerate(fits, 1))
    html = (f'<!doctype html><meta charset="utf-8"><title>t</title><style>body{{margin:0;font:16px Georgia;background:#fafafa}}'
            f'.rej{{display:grid;grid-template-columns:{columnas};gap:16px;padding:16px}}'
            f'.tj{{background:#fff;border:1px solid #ccc;border-radius:8px;overflow:hidden;min-height:220px}}'
            f'.im{{height:150px;background:#eee}}.im img{{width:100%;height:100%}}h3,p{{margin:8px}}</style>'
            f'<main><h1>Panel de prueba</h1><section class="rej">{tarjetas}</section></main>')
    p = TMP / nombre
    p.mkdir()
    (p / "index.html").write_text(html, encoding="utf-8")
    return str(p / "index.html")


def ids(lista) -> list[str]:
    return [x["id"] for x in lista]


# 1. tres tarjetas iguales con icono
iguales = pagina("iguales", "repeat(3, minmax(0, 1fr))", ["cover", "cover", "cover"], True)
r = detector_ia.revisar(iguales, "panel")
check("iguales (panel): sin falla de hermanas", "tarjetas_hermanas_desiguales" not in ids(r["fallas"]))
check("iguales (panel): sin falla de gemelas", "tarjetas_gemelas_icono" not in ids(r["fallas"]))
check("iguales (panel): gemelas con icono como AVISO", "tarjetas_gemelas_icono" in ids(r["avisos"]))
rw = detector_ia.revisar(iguales, "web")
check("iguales (web): las gemelas siguen siendo FALLA", "tarjetas_gemelas_icono" in ids(rw["fallas"]))

# 2. 5/4/3 con object-fit mezclado
desiguales = pagina("desiguales", "5fr 4fr 3fr", ["contain", "cover", "cover"], False)
r = detector_ia.revisar(desiguales, "panel")
check("5/4/3 (panel): FALLA de hermanas desiguales", "tarjetas_hermanas_desiguales" in ids(r["fallas"]))
det = next((x["donde"] for x in r["fallas"] if x["id"] == "tarjetas_hermanas_desiguales"), "")
check("5/4/3: el mensaje lleva anchos y object-fit", "anchos" in det and "contain" in det and "cover" in det)
rw = detector_ia.revisar(desiguales, "web")
check("5/4/3 (web): solo AVISO", "tarjetas_hermanas_desiguales" in ids(rw["avisos"]) and "tarjetas_hermanas_desiguales" not in ids(rw["fallas"]))

# 3. mismo ancho y mismo object-fit en mixto de alto: solo object-fit distinto con cajas iguales no marca
mixto = pagina("mixto", "repeat(3, minmax(0, 1fr))", ["contain", "contain", "cover"], False)
r = detector_ia.revisar(mixto, "panel")
check("cajas iguales aunque cambie object-fit: no es falla", "tarjetas_hermanas_desiguales" not in ids(r["fallas"]))

print(f"{sum(res)}/{len(res)}")
sys.exit(0 if all(res) else 1)
