r"""
NOVA · CEREBRO DE DISENO · utilidades comunes (28/11/2026, Claude).
Rutas, JSON, color (contraste, distancia), Google Fonts y la MEMORIA UNICA anti-repeticion (D8): lee las 3 memorias
viejas (biblioteca, estudio) + la nueva y escribe solo en la nueva (herramientas/diseno/datos/memoria.json).
"""

from __future__ import annotations

import colorsys
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

NOVA = Path.home() / ".gemini"
AG = NOVA / "antigravity"
DATOS = AG / "herramientas" / "diseno" / "datos"
BANCO = DATOS / "banco_medios"
try:  # si el usuario eligio otra carpeta de trabajo (NOVA_TRABAJO), el banco va alli
    sys.path.insert(0, str(AG / "scripts"))
    import nova_rutas as _rutas
    if _rutas.trabajo_aparte():
        BANCO = _rutas.banco_medios_dir(crear=False)
except Exception:  # noqa: BLE001 - sin nova_rutas se queda la carpeta local
    pass
BIBLIOTECA = AG / "almacen" / "biblioteca_web"
MEMORIA = DATOS / "memoria.json"
MEMORIAS_VIEJAS = [BIBLIOTECA / "memoria_disenos.json", AG / "herramientas" / "datos" / "estudio_web" / "memoria.json"]
MODELOS = AG / "scripts" / "nova_modelos.json"
UA = "NovaDiseno/1.0 (open source; uso local)"


def leer_json(ruta: Path, defecto=None):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return defecto


def escribir_json(ruta: Path, datos) -> None:
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")


def datos(nombre: str) -> dict:
    return leer_json(DATOS / nombre, {}) or {}


def carpeta_diseno(carpeta: Path) -> Path:
    d = Path(carpeta) / "diseno"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------------------------------------------ color
def hex_rgb(valor: str):
    v = str(valor or "").strip().lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", v[:6]):
        return None
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)


def rgb_hex(rgb) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(max(0, min(255, round(x))) for x in rgb[:3]))


def css_rgb(valor: str):
    m = re.match(r"rgba?\(\s*([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:[,\s/]+([\d.]+%?))?", valor or "")
    if not m:
        return None
    a = m[4]
    alfa = 1.0 if a is None else (float(a[:-1]) / 100 if a.endswith("%") else float(a))
    return round(float(m[1])), round(float(m[2])), round(float(m[3])), alfa


def luminancia(rgb) -> float:
    c = [x / 255 for x in rgb[:3]]
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contraste(a, b) -> float:
    la, lb = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _lab(rgb):
    def f(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (f(x) for x in rgb[:3])
    x, y, z = (r * 0.4124 + g * 0.3576 + b * 0.1805) / 0.95047, r * 0.2126 + g * 0.7152 + b * 0.0722, (r * 0.0193 + g * 0.1192 + b * 0.9505) / 1.08883

    def h(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    return 116 * h(y) - 16, 500 * (h(x) - h(y)), 200 * (h(y) - h(z))


def delta_e(a, b) -> float:
    """Distancia de color perceptual (CIE76). < 10 = casi el mismo color."""
    la, lb = _lab(a), _lab(b)
    return sum((p - q) ** 2 for p, q in zip(la, lb, strict=False)) ** 0.5


def hls(rgb):
    h, l, s = colorsys.rgb_to_hls(*(x / 255 for x in rgb[:3]))
    return h * 360, l, s


def mejor_tinta(fondo, opciones=("#FFFFFF", "#111111")) -> str:
    return max(opciones, key=lambda o: contraste(hex_rgb(o), fondo))


def mezclar(a, b, t: float):
    return tuple(x + (y - x) * t for x, y in zip(a[:3], b[:3], strict=False))


# ------------------------------------------------------------------------------------------------ fuentes
def url_google_fonts(familias: list[str]) -> tuple[str, list[str]]:
    """URL de Google Fonts que funciona para esas familias (comprobada) y las que no existen."""
    partes, fallos = [], []
    for fam in dict.fromkeys(f for f in familias if f):
        base = urllib.parse.quote_plus(fam)
        hecha = ""
        for pesos in (":ital,wght@0,400;0,500;0,600;0,700;1,400", ":wght@400;500;600;700", ":wght@400;700", ":wght@400", ""):
            u = f"https://fonts.googleapis.com/css2?family={base}{pesos}&display=swap"
            try:
                with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=8) as r:
                    if r.status == 200:
                        hecha = f"family={base}{pesos}"
                        break
            except Exception:
                continue
        (partes.append(hecha) if hecha else fallos.append(fam))
    url = "https://fonts.googleapis.com/css2?" + "&".join(partes) + "&display=swap" if partes else ""
    return url, fallos


# ------------------------------------------------------------------------------------------------ memoria unica (D8)
def memoria() -> list[dict]:
    """Todas las webs recientes de Nova, vengan de la puerta que vengan, en un formato comun:
    {fecha, proyecto, puerta, categoria, bg, accent, display, texto, esqueleto, sensacion}."""
    filas = []
    paletas = {}
    for p in (leer_json(BIBLIOTECA / "general" / "paletas.json", {}) or {}).get("paletas", []) if isinstance(
            leer_json(BIBLIOTECA / "general" / "paletas.json", {}), dict) else []:
        if isinstance(p, dict) and p.get("id"):
            paletas[p["id"]] = p
    for m in leer_json(MEMORIAS_VIEJAS[0], []) or []:  # biblioteca: guarda el id de la paleta, no los colores
        pal = paletas.get(str(m.get("paleta", "")).split("+")[0], {})
        filas.append({"fecha": m.get("fecha", ""), "proyecto": m.get("proyecto") or m.get("negocio", ""), "puerta": "biblioteca",
                      "categoria": m.get("categoria", ""), "bg": pal.get("bg"), "accent": pal.get("accent"),
                      "display": m.get("display"), "texto": m.get("texto"), "esqueleto": m.get("esqueleto"), "paleta": m.get("paleta")})
    for m in leer_json(MEMORIAS_VIEJAS[1], []) or []:  # estudio
        filas.append({"fecha": m.get("fecha", ""), "proyecto": m.get("proyecto", ""), "puerta": "estudio", "categoria": "",
                      "bg": m.get("bg"), "accent": m.get("accent"), "display": m.get("display"), "texto": m.get("texto")})
    filas += leer_json(MEMORIA, []) or []
    filas = [f for f in filas if f.get("proyecto") or f.get("accent")]
    return sorted(filas, key=lambda f: str(f.get("fecha", "")))


def apuntar(fila: dict) -> None:
    fila = {"fecha": time.strftime("%Y-%m-%d %H:%M"), **fila}
    mem = [m for m in (leer_json(MEMORIA, []) or []) if m.get("proyecto") != fila.get("proyecto")]
    escribir_json(MEMORIA, (mem + [fila])[-60:])


def se_parece(paleta: dict, fuentes: tuple[str, str], ultimas: int = 8, proyecto: str = "") -> list[str]:
    """Avisos si la paleta o las fuentes se parecen a las ultimas webs (otro proyecto)."""
    avisos = []
    ac, bg = hex_rgb(paleta.get("accent")), hex_rgb(paleta.get("bg"))
    for m in [m for m in memoria() if m.get("proyecto") != proyecto][-ultimas:]:
        mac, mbg = hex_rgb(m.get("accent") or ""), hex_rgb(m.get("bg") or "")
        if ac and mac and bg and mbg and delta_e(ac, mac) < 12 and delta_e(bg, mbg) < 12:
            avisos.append(f"paleta casi igual a '{m.get('proyecto')}' ({m.get('fecha', '')[:10]}): acento {m.get('accent')}, fondo {m.get('bg')}")
        if fuentes[0] and str(m.get("display") or "").lower() == fuentes[0].lower():
            avisos.append(f"misma fuente de titulares que '{m.get('proyecto')}': {fuentes[0]}")
    return avisos


def modelos() -> dict:
    return leer_json(MODELOS, {}) or {}


def normal(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFD", str(t or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


# ---------------------------------------------------------------------------------------------------------------------
# 29/11 (Claude, el usuario: "tengo todos los videos en Descargas y se carga mi PC con dos videos"): lo que llega a Descargas
# (Flow, Brave) y ya esta guardado en el banco o en la web se manda a la PAPELERA (reversible, sin ventanas).
DESCARGAS = Path.home() / "Downloads"
MEDIOS_EXT = {".mp4", ".webm", ".mov", ".png", ".jpg", ".jpeg", ".webp"}


def a_papelera(ruta: Path) -> bool:
    """Manda un archivo a la papelera (reversible, sin dialogos). Si el sistema no tiene, devuelve False y no borra nada."""
    ruta = Path(ruta).resolve()
    if sys.platform == "darwin":
        destino = Path.home() / ".Trash" / ruta.name
        if destino.exists():
            destino = destino.with_name(f"{ruta.stem} {time.strftime('%H-%M-%S')}{ruta.suffix}")
        try:
            shutil.move(str(ruta), str(destino))
        except OSError:
            return False
        return not ruta.exists()
    if sys.platform != "win32":
        gio = shutil.which("gio")
        return bool(gio) and subprocess.run([gio, "trash", str(ruta)], capture_output=True).returncode == 0 and not ruta.exists()
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL), ("hNameMappings", ctypes.c_void_p),
                    ("lpszProgressTitle", wintypes.LPCWSTR)]
    FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 0x4, 0x10, 0x40, 0x400
    op = SHFILEOPSTRUCTW(None, FO_DELETE, str(Path(ruta).resolve()) + "\0", None,
                         FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI, False, None, None)
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0 and not Path(ruta).exists()


def hash_archivo(ruta: Path) -> str:
    import hashlib
    h = hashlib.md5()
    with open(ruta, "rb") as f:
        for trozo in iter(lambda: f.read(1 << 20), b""):
            h.update(trozo)
    return h.hexdigest()


def retirar_de_descargas(origen: Path) -> bool:
    """Si 'origen' esta en Descargas, lo manda a la papelera (ya se guardo en otro sitio). Fuera de Descargas no toca nada."""
    try:
        origen = Path(origen).resolve()
        if origen.parent != DESCARGAS.resolve() or not origen.exists():
            return False
        return a_papelera(origen)
    except OSError:
        return False


def limpiar_descargas(carpetas_guardadas: list[Path], hashes_extra: set[str] | None = None, simular: bool = False) -> list[str]:
    """Manda a la papelera los medios de Descargas que son COPIA EXACTA (mismo hash) de algo ya guardado en esas carpetas
    (o cuyo hash este en hashes_extra). Solo copias exactas: lo demas de Descargas no se toca."""
    guardados = set(hashes_extra or set())
    for c in carpetas_guardadas:
        for p in Path(c).rglob("*"):
            if p.is_file() and p.suffix.lower() in MEDIOS_EXT:
                guardados.add(hash_archivo(p))
    hechos = []
    for p in sorted(DESCARGAS.iterdir()):
        if p.is_file() and p.suffix.lower() in MEDIOS_EXT and hash_archivo(p) in guardados:
            if simular or a_papelera(p):
                hechos.append(p.name)
    return hechos
