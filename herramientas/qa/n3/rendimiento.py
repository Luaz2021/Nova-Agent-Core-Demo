# -*- coding: utf-8 -*-
"""QA n3 - rendimiento, imagenes y SEO con Lighthouse local (WEB-20, WEB-21, WEB-22).

  python rendimiento.py --carpeta DIR --rutas "/" --salida SALIDA [--pasadas 3]
  python rendimiento.py --url https://staging.ejemplo.com

Usa `node n3/node_modules/lighthouse/cli/index.js` (nunca npx de red) con el Chromium de Playwright.
Codigos: 0 OK, 1 FALLA, 2 INCOMPLETO (no hay lighthouse/node/chromium o fallo la ejecucion), 3 config invalida.
"""
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402
import comun_web as cw  # noqa: E402

NOMBRE = "rendimiento"
TIMEOUT_LH_S = 240
CATEGORIAS = "performance,seo,accessibility"
# auditorias de imagenes (WEB-20): id -> "fallo" (grave) o "aviso"
AUD_IMG = {"image-alt": "fallo", "modern-image-formats": "aviso", "uses-responsive-images": "aviso",
           "offscreen-images": "aviso", "unsized-images": "aviso"}
AUD_SEO = ["document-title", "meta-description", "is-crawlable", "canonical", "hreflang", "robots-txt",
           "structured-data", "http-status-code", "viewport", "link-text"]
UMBRAL = {"score_aviso": 90, "score_fallo": 50, "lcp_aviso": 2500, "lcp_fallo": 4000, "cls_aviso": 0.1, "cls_fallo": 0.25}


# ------------------------------------------------------------------ chromium / lighthouse
def ruta_chromium():
    env = os.environ.get("CHROME_PATH")
    if env and Path(env).is_file():
        return env
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            p = pw.chromium.executable_path
        if p and Path(p).is_file():
            return p
    except Exception:
        pass
    return None


def _json_valido(p):
    try:
        d = json.loads(Path(p).read_text(encoding="utf-8"))
        return isinstance(d, dict) and bool(d.get("audits"))
    except Exception:
        return False


_matar_arbol = comun.sistema.matar_arbol


def ejecutar_lighthouse(url, destino, chrome, nombre_tmp):
    """Devuelve (json, error). Si el JSON existe y es valido se ignora un EPERM al borrar el perfil de Chrome."""
    cli = comun.node_modulo("lighthouse", "cli", "index.js")
    node = shutil.which("node")
    if not cli:
        return None, "no esta lighthouse en n3/node_modules (ejecuta instalar_entorno.py)"
    if not node:
        return None, "no se encuentra node en el PATH"
    destino.unlink(missing_ok=True)
    env = dict(os.environ, CHROME_PATH=chrome)
    cmd = [node, str(cli), url, "--output=json", f"--output-path={destino}", "--quiet",
           "--chrome-flags=--headless=new --no-sandbox", "--form-factor=mobile", f"--only-categories={CATEGORIAS}"]
    r = None
    try:
        proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", cwd=str(comun.N3))
        t0, listo_en = time.time(), None
        while proc.poll() is None:
            time.sleep(1)
            if listo_en is None and _json_valido(destino):
                listo_en = time.time()
            # El JSON ya esta escrito pero lighthouse tarda minutos en cerrar Chrome: se corta tras unos segundos.
            if listo_en and time.time() - listo_en > 5:
                _matar_arbol(proc.pid)
                break
            if time.time() - t0 > TIMEOUT_LH_S:
                _matar_arbol(proc.pid)
                break
        try:
            salida = proc.communicate(timeout=10)[0] or ""
        except Exception:
            salida = ""
        if not _json_valido(destino) and time.time() - t0 > TIMEOUT_LH_S:
            salida = f"timeout de {TIMEOUT_LH_S} s"
    except Exception as e:
        salida = f"{type(e).__name__}: {e}"
    if _json_valido(destino):
        return json.loads(destino.read_text(encoding="utf-8")), None
    motivo = salida.strip().splitlines()[-1][:200] if salida.strip() else "sin salida"
    return None, f"lighthouse fallo: {comun.limpiar(motivo)}"


def metricas(d):
    a = d.get("audits", {})
    cat = d.get("categories", {})

    def v(i):
        x = a.get(i, {}).get("numericValue")
        return None if x is None else float(x)
    sc = cat.get("performance", {}).get("score")
    return {"rendimiento": None if sc is None else round(sc * 100), "lcp_ms": v("largest-contentful-paint"),
            "cls": v("cumulative-layout-shift"), "tbt_ms": v("total-blocking-time"), "fcp_ms": v("first-contentful-paint")}


def mediana(valores):
    vs = [x for x in valores if x is not None]
    return statistics.median(vs) if vs else None


# ------------------------------------------------------------------ SEO propio
class _Meta(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonical = None
        self.og = {}
        self.ld = []
        self._ld = False
        self._buf = []

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonical = a.get("href", "")
        elif tag == "meta" and a.get("property", "").startswith("og:"):
            self.og[a["property"]] = a.get("content", "")
        elif tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self._ld, self._buf = True, []

    def handle_data(self, data):
        if self._ld:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self._ld:
            self.ld.append("".join(self._buf))
            self._ld = False


def http_get(url, limite=2_000_000):
    """(status, texto) o (None, error). Timeout acotado."""
    req = urllib.request.Request(url, headers={"User-Agent": "nova-qa-n3"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read(limite).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        e.close()
        return e.code, ""
    except Exception as e:
        return None, f"{type(e).__name__}: {str(e)[:100]}"


def seo_propio(inf, base, ruta, url, vistos):
    # robots.txt y sitemap.xml: una sola vez por origen
    for arch in ("robots.txt", "sitemap.xml"):
        if arch in vistos:
            continue
        st, _ = http_get(base.rstrip("/") + "/" + arch)
        vistos.add(arch)
        if st is None or st >= 400:
            inf.aviso("WEB-22", f"Falta /{arch} ({'sin respuesta' if st is None else 'HTTP %s' % st})", recurso=arch)
    st, html = http_get(url)
    if st is None or st >= 400:
        inf.aviso("WEB-22", f"{ruta}: no se pudo leer el HTML para las comprobaciones de SEO propias")
        return
    m = _Meta()
    try:
        m.feed(html)
    except Exception:
        pass
    if not m.canonical:
        inf.aviso("WEB-22", f"{ruta}: falta <link rel=canonical>", ruta=ruta)
    for p in ("og:title", "og:description", "og:image"):
        if not m.og.get(p):
            inf.aviso("WEB-22", f"{ruta}: falta {p}", ruta=ruta)
    for i, bloque in enumerate(m.ld, 1):
        try:
            json.loads(bloque)
        except Exception as e:
            inf.fallo("WEB-22", f"{ruta}: JSON-LD #{i} no se puede parsear ({str(e)[:80]})", ruta=ruta)


# ------------------------------------------------------------------ evaluacion
def evaluar_auditoria(a):
    """True si la auditoria falla. None si no aplica."""
    sc, modo = a.get("score"), a.get("scoreDisplayMode")
    if sc is None or modo in ("notApplicable", "manual", "informative", "error"):
        return None
    return sc < (1 if modo == "binary" else 0.9)


def poco_fiable(jsons):
    """True si Lighthouse avisa de que esta maquina es mas lenta de lo que espera (cifras de rendimiento no fiables)."""
    for d in jsons:
        if (d.get("environment") or {}).get("benchmarkIndex", 9999) < 1000:
            return True
        if any("slower CPU" in str(w) for w in d.get("runWarnings", [])):
            return True
    return False


def evaluar_ruta(inf, ruta, d_medio, jsons):
    m = d_medio
    pre = f"{ruta}: "
    lento = poco_fiable(jsons)
    fallo_perf = inf.aviso if lento else inf.fallo
    sufijo = " [CPU de esta maquina mas lenta de lo que Lighthouse espera: cifra poco fiable, se queda en aviso]" if lento else ""
    s, lcp, cls = m["rendimiento"], m["lcp_ms"], m["cls"]
    if s is not None:
        if s < UMBRAL["score_fallo"]:
            fallo_perf("WEB-21", f"{pre}rendimiento {s} (< 50, grave){sufijo}", ruta=ruta)
        elif s < UMBRAL["score_aviso"]:
            inf.aviso("WEB-21", f"{pre}rendimiento {s} (objetivo >= 90)", ruta=ruta)
    if lcp is not None:
        if lcp > UMBRAL["lcp_fallo"]:
            fallo_perf("WEB-21", f"{pre}LCP {lcp / 1000:.1f} s (> 4 s, grave){sufijo}", ruta=ruta)
        elif lcp >= UMBRAL["lcp_aviso"]:
            inf.aviso("WEB-21", f"{pre}LCP {lcp / 1000:.1f} s (objetivo < 2.5 s)", ruta=ruta)
    if cls is not None:
        if cls > UMBRAL["cls_fallo"]:
            fallo_perf("WEB-21", f"{pre}CLS {cls:.3f} (> 0.25, grave)", ruta=ruta)
        elif cls >= UMBRAL["cls_aviso"]:
            inf.aviso("WEB-21", f"{pre}CLS {cls:.3f} (objetivo < 0.1)", ruta=ruta)
    # auditorias de la ultima pasada (las de contenido no varian entre pasadas)
    aud = jsons[-1].get("audits", {})
    for i, grav in AUD_IMG.items():
        a = aud.get(i)
        if a and evaluar_auditoria(a):
            det = a.get("displayValue") or a.get("title", "")
            n = len((a.get("details") or {}).get("items") or [])
            txt = f"{pre}{i} no se cumple: {a.get('title', '')} {det} ({n} elementos)".strip()
            (inf.fallo if grav == "fallo" else inf.aviso)("WEB-20", txt, ruta=ruta, auditoria=i)
    for i in AUD_SEO:
        a = aud.get(i)
        if a and evaluar_auditoria(a):
            inf.aviso("WEB-22", f"{pre}Lighthouse {i}: {a.get('title', '')}", ruta=ruta, auditoria=i)


def main():
    ap = cw.parser_objetivo("Lighthouse local: rendimiento, imagenes y SEO (WEB-20, WEB-21, WEB-22)")
    ap.add_argument("--pasadas", type=int, default=1, help="Pasadas de Lighthouse por ruta (con N>1 se usa la mediana)")
    args = ap.parse_args()
    if not 1 <= args.pasadas <= 9:
        comun.config_invalida(NOMBRE, "--pasadas debe estar entre 1 y 9")
    rutas = cw.rutas_de(args.rutas)
    with cw.objetivo(args, NOMBRE) as base:
        inf = comun.Informe(NOMBRE, args.salida, base if args.url else f"carpeta {args.carpeta}")
        inf.no_cubierto += [
            "Lighthouse simulado en movil (una maquina cargada da cifras variables: los umbrales de FALLA son solo los graves)",
            "Rendimiento en escritorio, con red real o con datos de campo (CrUX)",
            "Datos estructurados: solo se comprueba que el JSON-LD se parsee, no el esquema de schema.org",
            "Imagenes cargadas solo tras interaccion o scroll profundo",
        ]
        inf.datos.update({"rutas": rutas, "pasadas": args.pasadas, "umbrales": UMBRAL})
        for i in ("WEB-20", "WEB-21", "WEB-22"):
            inf.ids.setdefault(i, "OK")

        def incompleto(motivo):
            inf.incompleto = True
            for i in ("WEB-20", "WEB-21", "WEB-22"):
                inf.marcar(i, "INCOMPLETO")
            inf.aviso("WEB-21", motivo)
            inf.terminar(f"INCOMPLETO: {motivo}")
        if not comun.node_modulo("lighthouse", "cli", "index.js"):
            incompleto("no esta lighthouse en n3/node_modules (ejecuta instalar_entorno.py)")
        if not shutil.which("node"):
            incompleto("no se encuentra node en el PATH")
        chrome = ruta_chromium()
        if not chrome:
            incompleto("no se encuentra Chromium (playwright install chromium, o variable CHROME_PATH)")
        tmp = Path(tempfile.mkdtemp(prefix="n3lh_"))
        resultados = {}
        vistos = set()
        try:
            for ruta in rutas:
                url = cw.url_ruta(base, ruta)
                jsons, ms = [], []
                for n in range(args.pasadas):
                    d, err = ejecutar_lighthouse(url, tmp / "lh.json", chrome, "lh")
                    if d is None:
                        incompleto(f"{ruta}: {err}")
                    if d.get("runtimeError"):
                        incompleto(f"{ruta}: Lighthouse no pudo medir ({d['runtimeError'].get('code')}: "
                                   f"{str(d['runtimeError'].get('message', ''))[:120]})")
                    jsons.append(d)
                    ms.append(metricas(d))
                    # archivo de prueba: el JSON completo de la ultima pasada (por ruta)
                    (inf.salida / f"lighthouse_{cw.nombre_ruta(ruta)}.json").write_text(
                        json.dumps(d, ensure_ascii=False), encoding="utf-8")
                medio = {k: mediana([x[k] for x in ms]) for k in ms[0]}
                if medio["rendimiento"] is not None:
                    medio["rendimiento"] = round(medio["rendimiento"])
                resultados[ruta] = {"medio": medio, "pasadas": ms, "archivo": f"lighthouse_{cw.nombre_ruta(ruta)}.json"}
                evaluar_ruta(inf, ruta, medio, jsons)
                seo_propio(inf, base, ruta, url, vistos)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        inf.datos["lighthouse"] = resultados
        for ruta, r in resultados.items():
            m = r["medio"]
            inf.notas.append(f"{ruta}: rendimiento {m['rendimiento']}, LCP {m['lcp_ms'] and round(m['lcp_ms'])} ms, "
                             f"CLS {m['cls'] and round(m['cls'], 3)}, TBT {m['tbt_ms'] and round(m['tbt_ms'])} ms, "
                             f"FCP {m['fcp_ms'] and round(m['fcp_ms'])} ms ({r['archivo']})")
        inf.terminar(f"{len(rutas)} rutas, {args.pasadas} pasada(s): " +
                     "; ".join(f"{r} perf {v['medio']['rendimiento']}" for r, v in resultados.items()))


if __name__ == "__main__":
    main()
