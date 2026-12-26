# -*- coding: utf-8 -*-
"""QA n3 - app Flet en MODO WEB con Playwright: pantalla inicial, flujos de punta a punta y capturas (FLT-15).

  python flet_web.py --proyecto DIR --salida SALIDA [--tope 600]

Config nueva en DIR/qa.json:  "flet": {"web": {"main": "src/main.py", "espera_s": 40}}   (main relativo a la raiz).
Python de la app: NOVA_QA_PYTHON > "python" del qa.json (relativo a la raiz) > .venv del proyecto > el actual. Ese Python
necesita flet Y flet-web (el servidor web de Flet); si falta, INCOMPLETO con la orden de instalacion.

Como arranca (verificado en flet 0.28.3, flet/app.py): se ejecuta `python <main>` (que llama a ft.app) con
FLET_FORCE_WEB_SERVER=1 (fuerza view=WEB_BROWSER y NO abre el navegador), FLET_SERVER_PORT=<puerto libre> y
FLET_SERVER_IP=127.0.0.1. No se usa `flet run --web` porque exige ademas flet-cli.
Despues: espera a que el puerto responda, abre Chromium (comun_web.Navegador), ACTIVA la semantica de Flutter (pulsa
flt-semantics-placeholder, como qa_cliente.py), y ejecuta los `flujos` de tipo flet (rellenar por etiqueta, clic por rol button
o texto, espera_texto). Si la semantica no se activa, INCOMPLETO (nunca OK). Siempre mata el arbol de procesos de la app.
`vista` del flujo: la web no puede abrir una vista concreta; el flujo empieza en la pantalla inicial (aviso).
Capturas: pantalla inicial y un PNG por paso, a 390 y 1440 px de ancho.
Codigos: 0 OK, 1 FALLA, 2 INCOMPLETO, 3 config invalida.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402
import comun_plat as cp  # noqa: E402
import comun_web as cw  # noqa: E402

NOMBRE = "flet_web"
ID_FLUJO = "FLT-15"
VIEWPORTS = {"movil": (390, 844), "escritorio": (1440, 900)}
ESPERA_PASO_MS = 8000


def python_del_proyecto(raiz, qa):
    env = os.environ.get("NOVA_QA_PYTHON")
    if env and Path(env).is_file():
        return env
    p = qa.get("python")
    if p:
        c = comun.sistema.elegir_python(Path(raiz) / p)
        if c.is_file():
            return str(c)
    for c in (Path(raiz) / ".venv" / "Scripts" / "python.exe", Path(raiz) / ".venv" / "bin" / "python"):
        if c.is_file():
            return str(c)
    return sys.executable


def leer_config(raiz, qa):
    """(main_abs, espera_s). Lanza ValueError con el motivo."""
    flet = qa.get("flet")
    web = flet.get("web") if isinstance(flet, dict) else None
    if not isinstance(web, dict) or not web.get("main"):
        raise ValueError("falta flet.web.main en el qa.json (p. ej. \"flet\": {\"web\": {\"main\": \"src/main.py\"}})")
    main = str(web["main"])
    if Path(main).is_absolute() or ".." in Path(main).parts:
        raise ValueError("flet.web.main debe ser relativo a la raiz y sin '..'")
    ruta = Path(raiz) / main
    if not ruta.is_file():
        raise ValueError(f"flet.web.main no existe: {main}")
    try:
        espera = int(web.get("espera_s", 40))
    except (TypeError, ValueError):
        raise ValueError("flet.web.espera_s debe ser un numero de segundos")
    if not 5 <= espera <= 600:
        raise ValueError("flet.web.espera_s debe estar entre 5 y 600")
    return ruta, espera


def comprobar_modulos(py):
    """None si el Python tiene flet y flet_web; si no, el motivo."""
    try:
        r = subprocess.run([py, "-c", "import flet, flet_web"], capture_output=True, text=True, timeout=120,
                           encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError) as e:
        return f"no se pudo ejecutar {py}: {e}"
    if r.returncode == 0:
        return None
    falta = "flet-web" if "flet_web" in r.stderr else "flet"
    return (f"el Python de la app ({py}) no tiene {falta}; el modo web de Flet necesita flet y flet-web de la misma version "
            f"(`<ese python> -m pip install flet-web`)")


def responde(url):
    try:
        with urllib.request.urlopen(url, timeout=3) as r:
            return 200 <= r.status < 400
    except Exception:
        return False


def etiquetas(page, n=15):
    try:
        return page.evaluate("""(n) => { const o = new Set();
            document.querySelectorAll('flt-semantics, input, textarea, [aria-label]').forEach(e => {
              const t = (e.getAttribute('aria-label') || e.innerText || e.value || '').trim().replace(/\\s+/g, ' ');
              if (t) o.add(t.slice(0, 40)); });
            return Array.from(o).slice(0, n); }""", n)
    except Exception:
        return []


def n_semantics(page):
    try:
        return page.evaluate("document.querySelectorAll('flt-semantics').length")
    except Exception:
        return 0


def activar_semantica(page):
    """Pulsa flt-semantics-placeholder (como qa_cliente.py). Devuelve cuantos nodos flt-semantics hay despues."""
    for _ in range(3):
        if n_semantics(page) > 0:
            return n_semantics(page)
        try:
            page.evaluate("(()=>{const b=document.querySelector('flt-semantics-placeholder'); if(b){b.click();return 1} return 0})()")
        except Exception:
            pass
        page.wait_for_timeout(1200)
        if n_semantics(page) > 0:
            break
        try:
            b = page.locator("flt-semantics-placeholder")
            if b.count():
                b.first.dispatch_event("click")
            else:
                b = page.get_by_role("button", name=re.compile("accessib|accesibilidad", re.I))
                if b.count():
                    b.first.dispatch_event("click")
        except Exception:
            pass
        page.wait_for_timeout(1500)
    return n_semantics(page)


def primero(page, localizadores):
    for loc in localizadores:
        try:
            if loc.count() > 0:
                return loc.first
        except Exception:
            continue
    return None


# Punto de un elemento donde un clic le llega a EL: ni tapado por un aviso ni encima de un boton que lleve dentro.
JS_PUNTO = """(et) => {
  const lim = [innerWidth, innerHeight], txt = e => ((e.getAttribute('aria-label') || '') + ' ' + (e.innerText || '')).replace(/\\s+/g, ' ').toLowerCase();
  const busca = et.replace(/\\s+/g, ' ').toLowerCase();
  const todos = [...document.querySelectorAll('[flt-tappable]')].filter(e => txt(e).includes(busca));
  for (const e of todos.filter(a => !todos.some(b => b !== a && a.contains(b)))) {
    const r = e.getBoundingClientRect();
    for (const fy of [0.5, 0.25, 0.1, 0.75, 0.9]) for (const fx of [0.5, 0.25, 0.1, 0.75, 0.9]) {
      const x = r.x + r.width * fx, y = r.y + r.height * fy;
      if (x < 1 || y < 1 || x >= lim[0] - 1 || y >= lim[1] - 1) continue;
      const d = document.elementFromPoint(x, y);
      if (d && d.closest('[flt-tappable]') === e) return [x, y];
    }
  }
  return null; }"""


def pulsar(page, et, notas):
    """Pulsa «et»: boton o enlace; si no, algo pulsable que lo contenga (una tarjeta), bajando y subiendo por la pantalla si hace
    falta. Un texto que NO se puede pulsar (el aviso «X terminada») queda para el final y se apunta: antes se pulsaba el primero."""
    def directo():
        return primero(page, (page.get_by_role("button", name=et, exact=False), page.get_by_role("link", name=et, exact=False)))
    vp = page.viewport_size or {"width": 1440, "height": 900}
    ruedas = [0, 0, 0] + [400] * 12 + [-400] * 14
    for i, dy in enumerate(ruedas):
        if dy:
            # columnas distintas: en escritorio la lista puede no estar en el centro
            page.mouse.move(vp["width"] * (0.5, 0.3, 0.75)[i % 3], vp["height"] * 0.6)
            page.mouse.wheel(0, dy)
        page.wait_for_timeout(300)
        c = directo()
        if c is not None:
            c.click()
            return True
        punto = page.evaluate(JS_PUNTO, et)
        if punto:
            page.mouse.click(*punto)
            return True
    c = primero(page, (page.locator(f'flt-semantics[aria-label*={json.dumps(et, ensure_ascii=False)}]'), page.get_by_text(et, exact=False)))
    if c is None:
        return False
    c.click()
    notas.append(f"«{et}» solo aparece como texto que no se puede pulsar; se ha pulsado igualmente")
    return True


# Windows: al cerrar el navegador, asyncio escribe este traceback. No es un error de la app.
CIERRE_WINDOWS = re.compile(r"Exception in callback _ProactorBasePipeTransport\._call_connection_lost(?:(?!Exception in callback).)*?"
                            r"^ConnectionResetError: \[WinError 10054\][^\n]*", re.S | re.M)


def error_en_log(txt):
    """True si el log de la app tiene un error no controlado que no sea el corte de conexion de Windows."""
    return bool(re.search(r"Traceback \(most recent call last\)|Unhandled error processing page session", CIERRE_WINDOWS.sub("", txt)))


def ejecutar_paso(page, p, notas=None):
    """Devuelve (detalle_error, descripcion). En `notas` deja avisos del paso."""
    notas = [] if notas is None else notas
    clave = next((k for k in ("rellenar", "clic", "espera_texto", "espera_url", "ir") if k in p), None)
    desc = f"{clave} «{p[clave]}»"
    if clave == "rellenar":
        if "valor_env" in p:
            valor = os.environ.get(str(p["valor_env"]))
            if valor is None:
                return f"la variable de entorno {p['valor_env']} no esta definida", desc
            desc += f" (valor de la variable {p['valor_env']})"
        else:
            valor = str(p.get("valor", ""))
        et = str(p["rellenar"])
        c = None
        t_fin = time.time() + ESPERA_PASO_MS / 1000
        while c is None and time.time() < t_fin:
            c = primero(page, (page.get_by_label(et, exact=False), page.get_by_role("textbox", name=et),
                               page.get_by_placeholder(et, exact=False), page.locator(f'flt-semantics[aria-label*="{et}"] input, '
                                                                                      f'flt-semantics[aria-label*="{et}"] textarea')))
            if c is None:
                page.wait_for_timeout(300)
        if c is None:
            return f"no encuentro el campo «{et}» en la semantica (hay: {', '.join(etiquetas(page, 8)) or 'nada'})", desc
        c.click()
        c.fill(valor)
    elif clave == "clic":
        et = str(p["clic"])
        if not pulsar(page, et, notas):
            return f"no encuentro un boton o texto «{et}» (hay: {', '.join(etiquetas(page, 8)) or 'nada'})", desc
        page.wait_for_timeout(600)
    elif clave == "espera_texto":
        et = str(p["espera_texto"])
        t_fin = time.time() + ESPERA_PASO_MS / 1000
        while time.time() < t_fin:
            if primero(page, (page.get_by_text(et, exact=False), page.locator(f'[aria-label*="{et}"]'),
                              page.locator(f'input[value*="{et}"]'))) is not None:
                return "", desc
            page.wait_for_timeout(300)
        return f"el texto «{et}» no aparece en {ESPERA_PASO_MS // 1000} s (hay: {', '.join(etiquetas(page, 8)) or 'nada'})", desc
    elif clave == "espera_url":
        t_fin = time.time() + ESPERA_PASO_MS / 1000
        while time.time() < t_fin:
            if str(p["espera_url"]) in page.url:
                return "", desc
            page.wait_for_timeout(300)
        return f"la URL no contiene «{p['espera_url']}» (esta en {page.url[:100]})", desc
    elif clave == "ir":
        return "paso 'ir' no soportado en Flet web (la app es una sola pagina)", desc
    return "", desc


def main():
    import argparse
    ap = argparse.ArgumentParser(description="App Flet en modo web con Playwright (FLT-15)")
    ap.add_argument("--proyecto", required=True, help="Carpeta del proyecto con qa.json (flet.web.main)")
    ap.add_argument("--salida", default="salida_qa_n3", help="Carpeta de salida del informe")
    ap.add_argument("--tope", type=int, default=600, help="Segundos maximos de toda la pasada (def. 600)")
    args = ap.parse_args()
    if args.tope < 30:
        comun.config_invalida(NOMBRE, "--tope debe ser >= 30")
    raiz = Path(args.proyecto).resolve()  # la app se lanza desde su carpeta: una ruta relativa se rompia
    if not raiz.is_dir():
        comun.config_invalida(NOMBRE, f"no existe el proyecto {args.proyecto}")
    try:
        qa = comun.leer_qa_json(raiz)
        if qa is None:
            raise ValueError(f"no hay qa.json en {args.proyecto}")
        main_abs, espera_s = leer_config(raiz, qa)
        flujos = cp.flujos_de(qa, "flet")
    except ValueError as e:
        comun.config_invalida(NOMBRE, str(e))

    salida = Path(args.salida)
    inf = cp.InformeExt(NOMBRE, salida, f"{main_abs} (modo web)")
    inf.no_cubierto += [
        "pasada exploratoria con el navegador del agente: manual, no la hace el script",
        "el modo web de Flet no es la app movil ni la de escritorio: gestos, permisos, almacenamiento y ventanas nativas no se prueban",
        "la app se reinicia antes de cada pasada, pero lo que guarde en disco o en una base de datos si pasa de una a otra",
        "una `vista` concreta del flujo no se abre: todos los flujos empiezan en la pantalla inicial",
        "las capturas (pantalla inicial y por paso, 390 y 1440) las mira Nova: no se juzgan maquetacion ni adaptativo (FLT-17, FLT-18)",
        "estados vacio/cargando/error, tema claro y oscuro y recarga a mitad de flujo (FLT-19, FLT-23, FLT-26): manual",
    ]
    py = python_del_proyecto(raiz, qa)
    t0 = time.time()

    def incompleto(motivo):
        inf.incompleto = True
        inf.marcar(ID_FLUJO, "INCOMPLETO")
        inf.no_cubierto.insert(0, motivo)
        inf.terminar(motivo)

    if not cw.hay_playwright():
        incompleto("playwright no es importable con este Python (se lanza con el del entorno qa-n3)")
    motivo = comprobar_modulos(py)
    if motivo:
        incompleto(motivo)

    dir_caps = salida / "capturas"
    dir_caps.mkdir(parents=True, exist_ok=True)
    log_app = salida / "flet_web_app.log"
    env = dict(os.environ, FLET_FORCE_WEB_SERVER="1", FLET_SERVER_IP="127.0.0.1",
               PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    for k, v in (qa.get("entorno") or {}).items():
        if isinstance(v, str) and "{" not in v:
            env[str(k)] = v
    logf = open(log_app, "wb")
    app = {"proc": None, "base": ""}

    def parar():
        if app["proc"] is not None:
            cp.matar_arbol(app["proc"].pid)
            app["proc"] = None

    def arrancar():
        """(Re)arranca la app en un puerto nuevo. Devuelve '' si responde, 'termina' si se cae o 'no responde'."""
        parar()
        puerto = comun.puerto_libre()
        app["base"] = f"http://127.0.0.1:{puerto}"
        app["proc"] = subprocess.Popen([py, str(main_abs)], cwd=str(main_abs.parent), env=dict(env, FLET_SERVER_PORT=str(puerto)),
                                       stdout=logf, stderr=subprocess.STDOUT, **comun.sistema.grupo_nuevo())
        fin = time.time() + espera_s
        while time.time() < fin:
            if app["proc"].poll() is not None:
                return "termina"
            if responde(app["base"] + "/"):
                return ""
            time.sleep(0.5)
        return "no responde"

    capturas, filas = [], []
    try:
        estado = arrancar()
        logf.flush()
        cola = log_app.read_text(encoding="utf-8", errors="replace")[-600:]
        if estado == "termina":
            inf.fallo(ID_FLUJO, f"la app Flet termina al arrancar en modo web (codigo {app['proc'].returncode}): {cola.strip()[-300:]}")
            inf.terminar("la app no arranca")
        if estado:
            incompleto(f"la app no responde en {app['base']} tras {espera_s} s (flet.web.espera_s); ultimo log: {cola.strip()[-200:]}")

        sin_semantica = False
        with cw.Navegador(viewport={"width": 1440, "height": 900}) as ctx:
            page = ctx.new_page()
            page.set_default_timeout(ESPERA_PASO_MS)
            errores_js = []
            page.on("pageerror", lambda e: errores_js.append(str(e)[:150]))

            def cargar(vp):
                w, h = VIEWPORTS[vp]
                page.set_viewport_size({"width": w, "height": h})
                page.goto(app["base"] + "/", wait_until="domcontentloaded", timeout=30000)
                try:
                    page.wait_for_selector("flt-glass-pane, flutter-view, flt-semantics-placeholder", state="attached",
                                           timeout=espera_s * 1000)
                except Exception:
                    return 0, "Flutter no se carga en la pagina"
                page.wait_for_timeout(1500)
                return activar_semantica(page), ""

            def foto(nombre):
                ruta = dir_caps / f"{nombre}.png"
                try:
                    page.screenshot(path=str(ruta))
                    capturas.append(str(ruta))
                    return str(ruta)
                except Exception as e:
                    inf.aviso(ID_FLUJO, f"captura {nombre} no hecha: {str(e)[:100]}")
                    return None

            # pantalla inicial (siempre) a movil y escritorio
            for vp in VIEWPORTS:
                n, err = cargar(vp)
                foto(f"inicio__{vp}")
                if err:
                    inf.incompleto = True
                    inf.marcar(ID_FLUJO, "INCOMPLETO")
                    inf.no_cubierto.insert(0, f"{err} ({vp})")
                    sin_semantica = True
                    filas.append(f"- pantalla inicial / {vp}: NO CARGA ({err})")
                elif n == 0:
                    sin_semantica = True
                    inf.no_cubierto.insert(0, f"no se pudo activar la semantica de Flutter ({vp}): no se pueden ejecutar flujos por etiqueta")
                    filas.append(f"- pantalla inicial / {vp}: cargada, SEMANTICA NO ACTIVA (solo captura)")
                else:
                    filas.append(f"- pantalla inicial / {vp}: cargada, semantica activa ({n} nodos)")
            if sin_semantica:
                inf.incompleto = True
                inf.marcar(ID_FLUJO, "INCOMPLETO")
            if not flujos:
                inf.incompleto = True
                inf.marcar(ID_FLUJO, "INCOMPLETO")
                inf.no_cubierto.insert(0, "sin flujos flet en el qa.json (gherkin_a_flujos.py los genera desde docs/01-aceptacion.md): solo pantalla inicial y capturas")
            elif not sin_semantica:
                usada = False
                for fl in flujos:
                    faltan = cp.variables_que_faltan(fl)
                    if faltan:
                        inf.incompleto = True
                        inf.marcar(ID_FLUJO, "INCOMPLETO")
                        inf.no_cubierto.append(f"flujo {fl['nombre']}: falta la variable de entorno {', '.join(faltan)}; no se ejecuta")
                        filas.append(f"- {fl['nombre']}: NO EJECUTADO (faltan variables de entorno)")
                        continue
                    if fl.get("vista"):
                        inf.aviso(ID_FLUJO, f"flujo {fl['nombre']}: la vista «{fl['vista']}» no se abre en modo web; empieza en la pantalla inicial")
                    nom = cp.nombre_seguro(fl["nombre"])
                    for vp in VIEWPORTS:
                        if time.time() - t0 > args.tope:
                            inf.incompleto = True
                            inf.marcar(ID_FLUJO, "INCOMPLETO")
                            inf.no_cubierto.append(f"flujo {fl['nombre']} ({vp}): no se ejecuta, se agoto el tope de {args.tope} s")
                            continue
                        # cada pasada empieza con la app recien arrancada: si no, la de escritorio hereda lo que dejo la de movil
                        estado = arrancar() if usada else ""
                        usada = True
                        n, err = (0, f"la app no vuelve a arrancar ({estado})") if estado else cargar(vp)
                        if err or n == 0:
                            inf.incompleto = True
                            inf.marcar(ID_FLUJO, "INCOMPLETO")
                            inf.no_cubierto.append(f"flujo {fl['nombre']} ({vp}): {err or 'semantica no activa'}")
                            continue
                        mal, n_ok, notas = None, 0, []
                        caps_f = []
                        for i, p in enumerate(fl["pasos"], 1):
                            try:
                                det, desc = ejecutar_paso(page, p, notas)
                            except Exception as e:
                                det, desc = f"{type(e).__name__}: {(str(e).splitlines() or [''])[0][:160]}", "paso"
                            c = foto(f"{nom}__{vp}__p{i:02d}")
                            if c:
                                caps_f.append(c)
                            if det:
                                mal = f"paso {i} {desc}: {det}"
                                break
                            n_ok += 1
                        for nota in notas:
                            inf.aviso(ID_FLUJO, f"flujo {fl['nombre']} ({vp}): {nota}")
                        if mal:
                            inf.fallo(ID_FLUJO, f"flujo {fl['nombre']} ({vp}) falla: {mal}"[:600], flujo=fl["nombre"], viewport=vp,
                                      capturas=caps_f)
                            filas.append(f"- {fl['nombre']} / {vp}: FALLA ({n_ok}/{len(fl['pasos'])} pasos) - {mal[:200]}")
                        else:
                            filas.append(f"- {fl['nombre']} / {vp}: OK ({n_ok}/{len(fl['pasos'])} pasos)")
                        filas += [f"    - captura: {c}" for c in caps_f]
            for e in dict.fromkeys(errores_js):
                inf.aviso(ID_FLUJO, f"excepcion en la pagina: {e}")
        logf.flush()
        log_txt = log_app.read_text(encoding="utf-8", errors="replace")
        if error_en_log(log_txt):
            inf.fallo(ID_FLUJO, "el log de la app Flet tiene un error no controlado (ver flet_web_app.log)")
    finally:
        parar()
        try:
            logf.close()
        except Exception:
            pass
    if not inf.fallos and not inf.incompleto:
        inf.marcar(ID_FLUJO, "OK")
    for vp in VIEWPORTS:
        filas.append(f"- capturas {vp}: " + ", ".join(Path(c).name for c in capturas if f"__{vp}" in Path(c).name))
    inf.secciones.append(("Pantalla inicial y flujos x viewport", filas))
    inf.secciones.append(("Pasada exploratoria (opcional, Nova con su navegador aislado)", [
        "- Abre la app en modo web con el navegador aislado y comprueba que la navegacion adaptativa cambia entre 390 y 1440 (FLT-17).",
        "- Mira las capturas: desbordes, recortes y texto cortado (FLT-18).",
        "- Prueba formularios con vacio, espacios, texto largo, emoji y coma decimal (FLT-21).",
    ]))
    inf.notas.append(f"app arrancada con {py} en {app['base']} (FLET_FORCE_WEB_SERVER); log: {log_app}")
    inf.datos["capturas"] = capturas
    inf.datos["flujos"] = [f["nombre"] for f in flujos]
    inf.terminar(f"{len(flujos)} flujo(s), {len(inf.fallos)} fallos, {len(capturas)} capturas, {round(time.time() - t0)} s")


if __name__ == "__main__":
    main()
