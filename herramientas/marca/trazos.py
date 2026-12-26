r"""Letras de un logo -> trazos (24/12/2026). Para imprenta y bordado el logo no puede llevar <text>.

Sin dependencias nuevas: el navegador (Playwright) dice DONDE cae cada letra (interletrado y espaciado incluidos) y aqui se
leen las CURVAS del .ttf de marca/fuentes\. Al final se comparan las dos imagenes: si no coinciden, se dice y no se da por bueno.
No sabe con: .otf con curvas CFF, .woff/.woff2 ni variables en un grosor distinto del suyo. En esos casos LANZA ErrorTrazos.
"""

from __future__ import annotations

import base64
import io
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)  # sin esto sale ns0:svg y el navegador no lo pinta
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")


class ErrorTrazos(Exception):
    pass


class Fuente:
    """Lector minimo de TrueType (tablas head, maxp, loca, glyf, cmap, name, OS/2, fvar)."""

    def __init__(self, ruta: Path):
        self.ruta = ruta
        self.b = ruta.read_bytes()
        if self.b[:4] not in (b"\x00\x01\x00\x00", b"true"):
            raise ErrorTrazos(f"{ruta.name}: solo se admiten fuentes .ttf con curvas TrueType (esta no lo es)")
        self.t = {}
        for i in range(self._u16(4)):
            p = 12 + i * 16
            self.t[self.b[p:p + 4].decode("latin1")] = struct.unpack(">II", self.b[p + 8:p + 16])
        for n in ("head", "maxp", "loca", "glyf", "cmap", "name"):
            if n not in self.t:
                raise ErrorTrazos(f"{ruta.name}: le falta la tabla {n}")
        h = self.t["head"][0]
        self.upm = self._u16(h + 18)
        self.loca_larga = self._i16(h + 50) == 1
        self.glifos = self._u16(self.t["maxp"][0] + 4)
        self.familias = self._nombres()
        self.peso = self._u16(self.t["OS/2"][0] + 4) if "OS/2" in self.t else 400
        self.cursiva = bool(self._u16(h + 44) & 2)
        self.variable = "fvar" in self.t
        self.mapa = self._cmap()

    def _u16(self, p):
        return struct.unpack(">H", self.b[p:p + 2])[0]

    def _i16(self, p):
        return struct.unpack(">h", self.b[p:p + 2])[0]

    def _u32(self, p):
        return struct.unpack(">I", self.b[p:p + 4])[0]

    def _nombres(self) -> set[str]:
        base = self.t["name"][0]
        textos = base + self._u16(base + 4)
        out = set()
        for i in range(self._u16(base + 2)):
            p = base + 6 + i * 12
            plat, _, _, nid, largo, off = struct.unpack(">6H", self.b[p:p + 12])
            if nid in (1, 4, 16):
                crudo = self.b[textos + off:textos + off + largo]
                out.add(crudo.decode("latin1" if plat == 1 else "utf-16-be", "ignore").strip().lower())
        return out

    def _cmap(self) -> dict[int, int]:
        base = self.t["cmap"][0]
        subs = [(self._u16(base + 4 + i * 8), self._u16(base + 6 + i * 8), base + self._u32(base + 8 + i * 8))
                for i in range(self._u16(base + 2))]
        m: dict[int, int] = {}
        for plat, enc, p in subs:
            if not (plat == 0 or (plat == 3 and enc in (1, 10))):
                continue
            f = self._u16(p)
            if f == 12:
                for g in range(self._u32(p + 12)):
                    a, z, gl = struct.unpack(">III", self.b[p + 16 + g * 12:p + 28 + g * 12])
                    for c in range(a, min(z, a + 70000) + 1):
                        m[c] = gl + c - a
            elif f == 4:
                n = self._u16(p + 6) // 2
                fin, ini = p + 14, p + 16 + n * 2
                delta, rango = ini + n * 2, ini + n * 4
                for s in range(n):
                    a, z, ro = self._u16(ini + s * 2), self._u16(fin + s * 2), self._u16(rango + s * 2)
                    for c in range(a, z + 1):
                        if c == 0xFFFF:
                            continue
                        g = c if ro == 0 else self._u16(rango + s * 2 + ro + (c - a) * 2)
                        if ro == 0 or g:
                            g = (g + self._u16(delta + s * 2)) & 0xFFFF
                        if g:
                            m.setdefault(c, g)
        if not m:
            raise ErrorTrazos(f"{self.ruta.name}: no se entiende su tabla de letras (cmap)")
        return m

    def _contornos(self, gid: int, hondo: int = 0) -> list[list[tuple[float, float, bool]]]:
        if hondo > 6 or gid >= self.glifos:
            raise ErrorTrazos(f"{self.ruta.name}: letra mal formada")
        lo = self.t["loca"][0]
        a, z = ((self._u32(lo + gid * 4), self._u32(lo + gid * 4 + 4)) if self.loca_larga
                else (self._u16(lo + gid * 2) * 2, self._u16(lo + gid * 2 + 2) * 2))
        if a == z:
            return []
        p = self.t["glyf"][0] + a
        nc = self._i16(p)
        p += 10
        if nc < 0:
            return self._compuesto(p, hondo)
        fines = [self._u16(p + i * 2) for i in range(nc)]
        p += nc * 2
        p += 2 + self._u16(p)
        total = fines[-1] + 1 if fines else 0
        marcas: list[int] = []
        while len(marcas) < total:
            m = self.b[p]
            p += 1
            marcas.append(m)
            if m & 8:
                marcas += [m] * self.b[p]
                p += 1
        ejes = []
        for corto, igual in ((2, 16), (4, 32)):
            v, fila = 0, []
            for m in marcas[:total]:
                if m & corto:
                    v += self.b[p] if m & igual else -self.b[p]
                    p += 1
                elif not m & igual:
                    v += self._i16(p)
                    p += 2
                fila.append(v)
            ejes.append(fila)
        out, ini = [], 0
        for f in fines:
            out.append([(ejes[0][i], ejes[1][i], bool(marcas[i] & 1)) for i in range(ini, f + 1)])
            ini = f + 1
        return out

    def _compuesto(self, p: int, hondo: int):
        out = []
        while True:
            fl, gid = self._u16(p), self._u16(p + 2)
            p += 4
            if not fl & 2:
                raise ErrorTrazos(f"{self.ruta.name}: letra compuesta que no se sabe colocar")
            if fl & 1:
                dx, dy = self._i16(p), self._i16(p + 2)
                p += 4
            else:
                dx, dy = struct.unpack(">bb", self.b[p:p + 2])
                p += 2
            a, b, c, d = 1.0, 0.0, 0.0, 1.0
            if fl & 8:
                a = d = self._i16(p) / 16384
                p += 2
            elif fl & 0x40:
                a, d = self._i16(p) / 16384, self._i16(p + 2) / 16384
                p += 4
            elif fl & 0x80:
                a, b, c, d = (self._i16(p + k) / 16384 for k in (0, 2, 4, 6))
                p += 8
            for cont in self._contornos(gid, hondo + 1):
                out.append([(x * a + y * c + dx, x * b + y * d + dy, on) for x, y, on in cont])
            if not fl & 0x20:
                return out

    def trazo(self, letra: str) -> str:
        """Atributo `d` de la letra en unidades de la fuente (eje Y hacia arriba)."""
        gid = self.mapa.get(ord(letra))
        if gid is None:
            raise ErrorTrazos(f"{self.ruta.name} no tiene la letra «{letra}»")
        d = []
        for c in self._contornos(gid):
            if len(c) < 2:
                continue
            pts = []
            for i, (x, y, on) in enumerate(c):
                x0, y0, on0 = c[i - 1]
                if not on and not on0:  # dos puntos de control seguidos: el de en medio va implicito
                    pts.append(((x + x0) / 2, (y + y0) / 2, True))
                pts.append((x, y, on))
            k = next(i for i, q in enumerate(pts) if q[2])
            pts = pts[k:] + pts[:k + 1]
            d.append(f"M{pts[0][0]:g} {pts[0][1]:g}")
            i = 1
            while i < len(pts):
                if pts[i][2]:
                    d.append(f"L{pts[i][0]:g} {pts[i][1]:g}")
                    i += 1
                else:
                    d.append(f"Q{pts[i][0]:g} {pts[i][1]:g} {pts[i + 1][0]:g} {pts[i + 1][1]:g}")
                    i += 2
            d.append("Z")
        return "".join(d)


def cargar_fuentes(carpeta: Path) -> list[Fuente]:
    return [Fuente(p) for p in sorted(carpeta.glob("*.ttf"))] if carpeta.is_dir() else []


def _limpia(familia: str) -> str:
    return familia.split(",")[0].strip().strip("'\"").lower()


def elegir(fuentes: list[Fuente], familia: str, peso: int, cursiva: bool) -> Fuente:
    fam = _limpia(familia)
    mias = [f for f in fuentes if fam in f.familias and f.cursiva == cursiva]
    if not mias:
        raise ErrorTrazos(f"falta en marca/fuentes/ el .ttf de «{fam}»" + (" en cursiva" if cursiva else ""))
    f = min(mias, key=lambda q: abs(q.peso - peso))
    if abs(f.peso - peso) > 50:
        extra = " (es variable: exporta ese grosor como .ttf fijo)" if f.variable else ""
        raise ErrorTrazos(f"«{fam}» se pide en grosor {peso} y en marca/fuentes/ esta el {f.peso}{extra}")
    return f


def css_fuentes(fuentes: list[Fuente]) -> str:
    out = []
    for f in fuentes:
        uri = base64.b64encode(f.b).decode()
        for fam in sorted(f.familias):
            out.append(f"@font-face{{font-family:'{fam}';font-weight:{f.peso};font-style:{'italic' if f.cursiva else 'normal'};"
                       f"src:url(data:font/ttf;base64,{uri})}}")
    return "".join(out)


JS = """async () => { await Promise.all([...document.fonts].map(f => f.load().catch(() => 0))); await document.fonts.ready;
 return [...document.querySelectorAll('svg text')].map(t => { const out = []; let i = 0;
  const w = document.createTreeWalker(t, NodeFilter.SHOW_TEXT);
  const nodos = []; while (w.nextNode()) nodos.push(w.currentNode);
  const n = t.getNumberOfChars(); const plano = [];
  for (const nd of nodos) { const cs = getComputedStyle(nd.parentElement);
   for (let k = 0; k < nd.data.length; k++)
     plano.push({ch: nd.data[k], cs, espacio: nd.data[k] === ' '}); }
  const vis = plano;
  if (vis.length !== n) return {error: 'no cuadran las letras (' + vis.length + ' y ' + n + ')'};
  for (const c of vis) { const p = t.getStartPositionOfChar(i);
   if (!c.espacio) out.push({ch: c.ch, x: p.x, y: p.y, giro: t.getRotationOfChar(i), tam: parseFloat(c.cs.fontSize),
     fam: c.cs.fontFamily, peso: +c.cs.fontWeight, cur: c.cs.fontStyle !== 'normal', fill: c.cs.fill, op: c.cs.fillOpacity,
     stroke: c.cs.stroke, sw: c.cs.strokeWidth}); i++; }
  return {letras: out}; }); }"""


def _pagina(svg: str, css: str, ancho: int = 900) -> str:
    return (f"<html><head><meta charset='utf-8'><style>{css}body{{margin:0;background:#fff}}svg{{display:block;width:{ancho}px;"
            f"height:auto}}text{{font-variant-ligatures:none;text-rendering:geometricPrecision}}</style></head><body>{svg}</body></html>")


def _junta_espacios(texto) -> None:
    """Espacios y saltos de linea como los pinta el navegador (uno solo, ninguno al principio ni al final)."""
    huecos = []  # (elemento, "text" | "tail") en el orden en que se leen

    def recorre(el):
        huecos.append((el, "text"))
        for h in el:
            recorre(h)
            huecos.append((h, "tail"))

    recorre(texto)
    previo, ultimo = " ", None
    for el, cual in huecos:
        out = ""
        for ch in getattr(el, cual) or "":
            ch = " " if ch in "\n\t\r " else ch
            if not (ch == " " and previo == " "):
                out += ch
                previo = ch
        setattr(el, cual, out)
        if out:
            ultimo = (el, cual)
    if ultimo:
        setattr(*ultimo, getattr(*ultimo).rstrip(" "))


def _hex(c: str) -> str:
    n = [x.strip() for x in c[c.find("(") + 1:c.rfind(")")].split(",")] if c.startswith("rgb") else []
    return "#%02x%02x%02x" % tuple(int(float(x)) for x in n[:3]) if len(n) >= 3 else c


def convertir(svg: str, fuentes: list[Fuente], navegador) -> tuple[str, float]:
    """(svg con las letras en trazos, % de pixeles distintos frente al original). Sin <text> lo devuelve igual."""
    raiz = ET.fromstring(svg)
    textos = [e for e in raiz.iter(f"{{{SVG}}}text")]
    if not textos:
        return svg, 0.0
    if next(raiz.iter(f"{{{SVG}}}script"), None) is not None:
        raise ErrorTrazos("el SVG lleva <script>")
    for t in textos:
        _junta_espacios(t)
    css = css_fuentes(fuentes)
    limpio = ET.tostring(raiz, encoding="unicode")
    pag = navegador.new_page(viewport={"width": 900, "height": 900})
    pag.set_default_timeout(10000)
    try:
        pag.set_content(_pagina(limpio, css))
        datos = pag.evaluate(JS)
        antes = pag.locator("svg").first.screenshot()
        padres = {h: p for p in raiz.iter() for h in p}
        for el, info in zip(textos, datos, strict=True):
            if info.get("error"):
                raise ErrorTrazos(info["error"])
            g = ET.Element(f"{{{SVG}}}g", {k: v for k, v in el.attrib.items() if k in ("id", "transform", "opacity", "clip-path", "mask")})
            for c in info["letras"]:
                f = elegir(fuentes, c["fam"], int(c["peso"]), c["cur"])
                e = c["tam"] / f.upm
                giro = f" rotate({c['giro']:g})" if c["giro"] else ""
                at = {"d": f.trazo(c["ch"]), "transform": f"translate({c['x']:.4g} {c['y']:.4g}){giro} scale({e:.6g} {-e:.6g})",
                      "fill": _hex(c["fill"])}
                if float(c["op"]) < 1:
                    at["fill-opacity"] = c["op"]
                if c["stroke"] != "none":
                    at |= {"stroke": _hex(c["stroke"]), "stroke-width": f"{float(c['sw'].replace('px', '')) / e:.4g}"}
                ET.SubElement(g, f"{{{SVG}}}path", at)
            g.tail = el.tail
            padre = padres[el]
            padre[list(padre).index(el)] = g
        nuevo = ET.tostring(raiz, encoding="unicode")
        pag.set_content(_pagina(nuevo, ""))
        despues = pag.locator("svg").first.screenshot()
    finally:
        pag.close()
    from PIL import Image, ImageChops
    x, y = (Image.open(io.BytesIO(q)).convert("L") for q in (antes, despues))
    if x.size != y.size:
        raise ErrorTrazos("el logo cambia de tamaño al convertirlo")
    h = ImageChops.difference(x, y).histogram()
    return nuevo, 100 * sum(h[90:]) / (x.size[0] * x.size[1])
