r"""
RECORTAR CAPAS (02/12/2026, Claude; sale de la web de Navidad "Cacao & Nieve", 10/10 del usuario).

Quita el FONDO LISO de fotos de producto "explotado" (hechas en Flow sobre un color plano) y separa cada PIEZA SUELTA en su
propia capa, para que en la web floten por separado (plantilla_escaparate_capas). Cero puntos: no genera nada.

  <PYTHON> recortar_capas.py <carpeta_web> <id> [<id> ...]            # capas: principal + piezas sueltas
  <PYTHON> recortar_capas.py <carpeta_web> <id> ... --silueta          # objeto del MISMO color que el fondo
                                                                                 # (caja roja sobre granate): una sola capa

Lee   <carpeta_web>\assets\flow\<id>.webp
Crea  <carpeta_web>\assets\capas\<id>\principal.webp (+ pieza_NN.webp) y <carpeta_web>\js\capas.js (window.CAPAS)
La foto tiene que venir con fondo LISO de un color y el objeto centrado ocupando la mitad del encuadre (receta en
GUIA_FLOW.md, seccion 7). Revisa el resultado sobre un fondo de contraste antes de darlo por bueno.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


def fondo_modelo(a):
    """Fondo como superficie suave (cuadratica) ajustada a los bordes: algunas fotos traen un degradado leve."""
    h, w, _ = a.shape
    m = 24
    ys, xs = np.mgrid[0:h, 0:w]
    borde = np.zeros((h, w), bool)
    borde[:m, :] = borde[-m:, :] = True
    borde[:, :m] = borde[:, -m:] = True
    X, Y = xs[borde] / w, ys[borde] / h
    A = np.stack([np.ones_like(X), X, Y, X * X, Y * Y, X * Y], 1)
    Xf, Yf = xs / w, ys / h
    Af = np.stack([np.ones_like(Xf), Xf, Yf, Xf * Xf, Yf * Yf, Xf * Yf], -1)
    out = np.zeros_like(a)
    for c in range(3):
        coef, *_ = np.linalg.lstsq(A, a[..., c][borde], rcond=None)
        out[..., c] = Af @ coef
    return out


def _smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def matte(im, bg, d0=None, d1=None, suave=0.7):
    """Matting por diferencia con el modelo de fondo + descontaminacion de color.
    Devuelve (alfa float 0-1, F float HxWx3). Compuesto sobre bg: alfa*F + (1-alfa)*bg ~= im."""
    d = np.sqrt(((im - bg) ** 2).sum(-1))
    if d0 is None:   # umbral de ruido adaptado al fondo: fotos con fondo "sucio" (cacao) necesitan mas
        ruido = d[d < 30]   # el fondo "sucio" (facetas JPEG) es una meseta de d bajos: p90 la capta y no la cola de la leche
        d0 = min(18.0, max(6.0, float(np.percentile(ruido, 90)) + 2.0)) if ruido.size else 6.0
    if d1 is None:
        d1 = max(32.0, d0 + 26.0)
    a_s = _smooth((d - d0) / (d1 - d0))
    # alfa refinado en el borde: proyeccion sobre el color solido mas cercano (si se aleja bastante del fondo)
    solido = a_s >= 0.97
    alfa = a_s
    if solido.any():
        idx = ndimage.distance_transform_edt(~solido, return_distances=False, return_indices=True)
        Fn = im[idx[0], idx[1]]
        v = Fn - bg
        n2 = (v * v).sum(-1)
        proj = ((im - bg) * v).sum(-1) / np.maximum(n2, 1e-3)
        banda = (a_s > 0) & (~solido) & (n2 > 30.0 ** 2)
        alfa = np.where(banda, np.clip(proj, 0, 1), a_s)
        alfa = np.where(banda, np.minimum(np.maximum(alfa, a_s * 0.5), 1), alfa)
        alfa[d < d0] = 0
    if suave > 0:
        alfa = ndimage.gaussian_filter(alfa, suave)
    c = 0.28 if bg.mean() < 90 else 0.10   # fondo oscuro: el borde arrastra mas oscuro, se contrae mas\n    alfa = np.clip((alfa - c) / (0.95 - c), 0, 1)   # contrae el alfa ~0,3 px: el halo vive en el tramo bajo
    a3 = np.maximum(alfa, 1e-3)[..., None]
    F = np.clip(bg + (im - bg) / a3, 0, 255)
    # donde alfa es pequeno (ruido) o ya es solido, usa el color del vecino interior mas cercano / el original
    fiable = alfa >= 0.15
    if fiable.any():
        idx = ndimage.distance_transform_edt(~fiable, return_distances=False, return_indices=True)
        vecino = F[idx[0], idx[1]]
        F = np.where(fiable[..., None], F, vecino)
    F = np.where((alfa >= 0.97)[..., None], im, F)
    return alfa, F


def tapa_huecos(alfa, im, F, max_area=2500):
    """Huecos pequenos dentro de un objeto (puntos donde la foto se parece al fondo): se rellenan opacos."""
    base = alfa > 0.5
    hueco = ndimage.binary_fill_holes(ndimage.binary_closing(base, iterations=3)) & ~base
    etq, n = ndimage.label(hueco)
    if n:
        tam = ndimage.sum(hueco, etq, range(1, n + 1))
        peq = np.isin(etq, [k for k, t in enumerate(tam, 1) if t <= max_area])
        peq = ndimage.binary_dilation(peq, iterations=2) & ~(alfa > 0.97)
        alfa = np.maximum(alfa, ndimage.gaussian_filter(peq.astype(np.float32), 0.6) * peq)
        F = np.where(peq[..., None], im, F)
    return alfa, F


def quita_manchas(alfa, lejos=14, grosor=3):
    """Quita zonas parciales anchas y alejadas de todo lo solido: son manchas/facetas del fondo (JPEG) mas claras u oscuras
    que el modelo, no el objeto. El borde fino y el plastico transparente (pegado a lo solido) se conservan."""
    solido = alfa >= 0.9
    if not solido.any():
        return alfa
    dist = ndimage.distance_transform_edt(~solido)
    ancha = ndimage.binary_opening((alfa > 0.03) & (alfa < 0.9), iterations=grosor)
    etq, n = ndimage.label(ancha)
    if not n:
        return alfa
    maxd = ndimage.maximum(dist, etq, index=range(1, n + 1))
    malas = np.isin(etq, [k for k, m in enumerate(maxd, 1) if m > lejos])
    malas = ndimage.binary_dilation(malas, iterations=grosor + 1) & (alfa < 0.9)
    return np.where(malas, 0.0, alfa)


def suelo_solido(im, bg, alfa, F):
    """Para frutas opacas: en la banda del borde mezcla F con el color solido mas cercano (sin rastro del fondo)."""
    solido = alfa >= 0.97
    if not solido.any():
        return F
    idx = ndimage.distance_transform_edt(~solido, return_distances=False, return_indices=True)
    Fn = im[idx[0], idx[1]]
    lejos = (((Fn - bg) ** 2).sum(-1) > 30.0 ** 2) & (alfa < 0.97)
    return np.where(lejos[..., None], 0.35 * F + 0.65 * Fn, F)


def _guarda(F, alfa, mask, dest, nombre, id_, w, h, margen=8, relleno=None):
    """Guarda un recorte RGBA webp q90 con margen; 'mask' acota la pieza (se ensancha un poco para no cortar el alfa suave)."""
    zona = ndimage.binary_dilation(mask, iterations=3)
    ys, xs = np.where(zona)
    y0, y1 = max(0, ys.min() - margen), min(h, ys.max() + margen)
    x0, x1 = max(0, xs.min() - margen), min(w, xs.max() + margen)
    a = alfa if relleno is None else np.maximum(alfa, relleno)
    a = a * zona
    if y0 == 0 and nombre == "principal":   # el chorro sale por el borde superior de la foto: se funde en vez de acabar en corte recto
        n = int(0.09 * (y1 - y0))
        rampa = np.ones(h)
        rampa[:n] = np.linspace(0, 1, n) ** 1.3
        a = a * rampa[:, None]
    trozo = np.dstack([F, a * 255])[y0:y1, x0:x1]
    Image.fromarray(np.clip(trozo + 0.5, 0, 255).astype(np.uint8), "RGBA").save(dest / f"{nombre}.webp", "WEBP", quality=90, method=6)
    return {"src": f"assets/capas/{id_}/{nombre}.webp", "x": round(x0 / w * 100, 2), "y": round(y0 / h * 100, 2),
            "w": round((x1 - x0) / w * 100, 2), "h": round((y1 - y0) / h * 100, 2)}


def recorta(raiz, id_, max_piezas=14):
    im = np.asarray(Image.open(raiz / "assets" / "flow" / f"{id_}.webp").convert("RGB")).astype(np.float32)
    h, w, _ = im.shape
    bg = fondo_modelo(im)
    alfa, F = matte(im, bg)
    dd = np.sqrt(((im - bg) ** 2).sum(-1))
    if np.percentile(dd[dd < 30], 90) > 7.0:   # solo fondos "sucios" (facetas JPEG); en los limpios el plastico transparente se perderia
        alfa = quita_manchas(alfa)
    alfa, F = tapa_huecos(alfa, im, F)
    # componentes: alfa>0.15 tras un cierre ligero
    nucleo = ndimage.binary_closing(alfa > 0.15, iterations=1)
    etq, n = ndimage.label(nucleo)
    if n == 0:
        raise SystemExit(f"{id_}: no se encontro ningun objeto")
    tam = ndimage.sum(np.ones_like(etq), etq, index=range(1, n + 1))
    mayor = tam.max()
    principal = np.zeros((h, w), bool)
    piezas = []
    for k, t in enumerate(tam, 1):
        if t >= 0.12 * mayor or t < 400:   # el polvo muy pequeno se une a la principal (salpicaduras diminutas)
            principal |= etq == k
        else:
            piezas.append((t, k))
    piezas = sorted(piezas, reverse=True)
    for _, k in piezas[max_piezas:]:
        principal |= etq == k
    piezas = piezas[:max_piezas]
    # el cuerpo principal conserva huecos y reflejos pero el interior cerrado es opaco (el batido no es transparente)
    P = 12   # relleno de borde para que el cierre no coma el chorro que sale por el borde de la foto
    cierre = ndimage.binary_closing(np.pad(principal, P, mode="edge"), iterations=6)[P:-P, P:-P]
    dentro = ndimage.binary_fill_holes(cierre | principal)
    # cuerpo del vaso: entre su borde izquierdo y derecho, por filas (el vaso blanco sobre fondo crema deja zonas casi iguales al fondo)
    nuc = ndimage.binary_opening(principal, iterations=20)
    if nuc.any():
        ys_, _ = np.where(principal)
        fila0 = int(ys_.min() + 0.4 * (ys_.max() - ys_.min()))
        filas, izq, der = [], [], []
        for r in range(fila0, h):
            xs_ = np.flatnonzero(nuc[r])
            if xs_.size:
                filas.append(r); izq.append(xs_.min()); der.append(xs_.max())
        if len(filas) > 20:
            filas, izq, der = np.array(filas, float), np.array(izq, float), np.array(der, float)
            # los bordes del vaso son casi rectos: ajuste lineal robusto (descarta frutas o salpicaduras pegadas a su costado)
            ancho = np.median(der - izq)
            ok = np.ones(len(filas), bool)
            for _ in range(4):
                pi = np.polyfit(filas[ok], izq[ok], 1)
                pd_ = np.polyfit(filas[ok], der[ok], 1)
                ok = (np.abs(np.polyval(pi, filas) - izq) < 0.05 * ancho) & (np.abs(np.polyval(pd_, filas) - der) < 0.05 * ancho)
                if ok.sum() < 20:
                    break
            if ok.sum() >= 20:
                for r, l_, d_ in zip(filas.astype(int), izq, der):
                    li, ld = int(round(max(l_, np.polyval(pi, r)))), int(round(min(d_, np.polyval(pd_, r))))
                    if ld > li:
                        dentro[r, li:ld + 1] = True
    interior = ndimage.binary_erosion(dentro, iterations=3)
    relleno = ndimage.gaussian_filter(interior.astype(np.float32), 1.0)
    dest = raiz / "assets" / "capas" / id_
    dest.mkdir(parents=True, exist_ok=True)
    for f in dest.glob("*.webp"):
        f.unlink()
    F2 = np.where((relleno > 0.5)[..., None] & (alfa[..., None] < 0.97), im, F)
    capas = [_guarda(F2, alfa, principal | dentro, dest, "principal", id_, w, h, 10, relleno)]
    Fp = suelo_solido(im, bg, alfa, F)
    # las frutas son opacas: su interior se cierra (si no, un arandano azul sobre fondo azul sale translucido)
    alfa_p = alfa.copy()
    for _, k in piezas:
        z = etq == k
        inte = ndimage.binary_erosion(ndimage.binary_fill_holes(ndimage.binary_closing(ndimage.binary_dilation(z, iterations=1) & (alfa > 0.25), iterations=4)), iterations=2) & z
        alfa_p = np.where(inte, 1.0, alfa_p)
        Fp = np.where(inte[..., None], im, Fp)
    capas += [_guarda(Fp, alfa_p, etq == k, dest, f"pieza_{i:02d}", id_, w, h) for i, (_, k) in enumerate(piezas)]
    print(f"{id_}: principal + {len(piezas)} piezas")
    return capas

def silueta(raiz, id_):
    """Objeto de color parecido al fondo: cierra la forma, rellena huecos y se queda con la pieza mayor."""
    im = np.asarray(Image.open(raiz / "assets" / "flow" / f"{id_}.webp").convert("RGB")).astype(np.float32)
    h, w, _ = im.shape
    d = ndimage.gaussian_filter(np.sqrt(((im - fondo_modelo(im)) ** 2).sum(-1)), 1.5)
    m = ndimage.binary_fill_holes(ndimage.binary_closing(d > 14, iterations=10))
    etq, n = ndimage.label(m)
    if n > 1:
        m = etq == (int(np.argmax(ndimage.sum(m, etq, range(1, n + 1)))) + 1)
    m = ndimage.binary_opening(m, iterations=2)
    alfa = ndimage.gaussian_filter(m.astype(np.float32), 1.1)
    ys, xs = np.where(m)
    y0, y1, x0, x1 = max(0, ys.min() - 6), min(h, ys.max() + 6), max(0, xs.min() - 6), min(w, xs.max() + 6)
    dest = raiz / "assets" / "capas" / id_
    dest.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.dstack([im, alfa * 255]).astype(np.uint8)[y0:y1, x0:x1], "RGBA").save(dest / "principal.webp", "WEBP", quality=90, method=6)
    print(f"{id_}: silueta {x1 - x0}x{y1 - y0}")
    return [{"src": f"assets/capas/{id_}/principal.webp", "x": round(x0 / w * 100, 2), "y": round(y0 / h * 100, 2),
             "w": round((x1 - x0) / w * 100, 2), "h": round((y1 - y0) / h * 100, 2)}]


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__)
        return 1
    raiz, modo_sil = Path(a[0]).resolve(), "--silueta" in a
    ids = [x for x in a[1:] if not x.startswith("--")]
    js = raiz / "js" / "capas.js"
    todas = {}
    if js.exists():  # conserva lo ya recortado (otras fotos)
        try:
            todas = json.loads(js.read_text(encoding="utf-8").split("window.CAPAS = ", 1)[1].rsplit(";", 1)[0])
        except Exception:
            todas = {}
    for i in ids:
        todas[i] = silueta(raiz, i) if modo_sil else recorta(raiz, i)
    js.parent.mkdir(parents=True, exist_ok=True)
    js.write_text("// Generado por herramientas/diseno/recortar_capas.py: capa principal + piezas sueltas (% del encuadre de la foto).\n"
                  "window.CAPAS = " + json.dumps(todas, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"OK -> {js}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

