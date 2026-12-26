# -*- coding: utf-8 -*-
"""QA n3 - flujos de punta a punta de la web, en movil y escritorio, con una captura por paso (WEB-12).

  python flujos_web.py --proyecto DIR --salida SALIDA [--url URL] [--solo flujo1,flujo2] [--tope 300] [--permitir-remoto]

Lee los `flujos` de tipo web de DIR/qa.json (formato en QA\\QA_JSON.md; los genera gherkin_a_flujos.py desde
docs/01-aceptacion.md) y por cada flujo x {movil, escritorio} lanza ..\\flujo_web.py (subproceso, mismo Python) con
--viewport y --captura-por-paso. Objetivo: --url > web.url > se sirve web.carpeta (o la raiz) con ServidorEstatico.
Los flujos RELLENAN FORMULARIOS: se niega (codigo 3) si la URL no es local salvo --permitir-remoto.

Ids (listas/web.md): WEB-12 "tras enviar un formulario se ve confirmacion clara o error": es el punto que un flujo de
punta a punta comprueba de verdad (rellenar + clic + espera_texto/espera_url). Se puntua OK si pasa algun flujo con
formulario y confirmacion, FALLA si un flujo falla en algun viewport, y NO APLICA si los flujos no tienen formulario.
WEB-10/11 (campo vacio, camino no feliz) son manuales y WEB-06/08 (maquetacion a 390/1440) las juzga Nova mirando las
capturas: aqui solo se dejan como notas, no se puntuan.
Codigos: 0 OK, 1 FALLA, 2 INCOMPLETO, 3 config invalida o accion negada.
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402
import comun_plat as cp  # noqa: E402
import comun_web as cw  # noqa: E402

NOMBRE = "flujos_web"
ID_FLUJO = "WEB-12"
VIEWPORTS = ("movil", "escritorio")
FLUJO_WEB = comun.QA / "flujo_web.py"

EXPLORATORIA = [
    "Abre la web en el navegador aislado del agente y recorre a mano los flujos que NO estan en el qa.json.",
    "Prueba cada formulario con campo vacio, solo espacios, texto larguisimo, emoji y n con tilde, y doble clic en enviar (WEB-10, WEB-11).",
    "Recarga a mitad de un flujo y vuelve atras: la pantalla no debe quedar rota ni duplicar el envio.",
    "Con el teclado solo: orden del tabulador y foco visible en los controles del flujo (WEB-18).",
    "En movil, objetivos tactiles de 44 px y teclado virtual que no tape el boton de enviar (WEB-19).",
    "Mira las capturas por paso de movil y escritorio: textos cortados, solapes, scroll horizontal (WEB-06, WEB-08).",
]


def ejecutar(flujo, viewport, base, dir_trabajo, dir_caps, tope_s):
    """Lanza flujo_web.py. Devuelve (datos|None, motivo_si_no_hay_datos)."""
    nom = cp.nombre_seguro(flujo["nombre"])
    f_json = dir_trabajo / f"{nom}.json"
    f_json.write_text(json.dumps(flujo, ensure_ascii=False), encoding="utf-8")
    sal = dir_trabajo / f"{nom}__{viewport}__salida.json"
    sal.unlink(missing_ok=True)
    cmd = [sys.executable, str(FLUJO_WEB), "--flujo", str(f_json), "--base", base, "--salida", str(sal),
           "--capturas", str(dir_caps), "--viewport", viewport, "--captura-por-paso"]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                errors="replace", cwd=str(comun.QA))
    except Exception as e:
        return None, f"no se pudo lanzar flujo_web.py: {e}"
    t0, listo = time.time(), None
    while proc.poll() is None:
        time.sleep(0.5)
        if listo is None and sal.is_file():
            listo = time.time()
        if listo and time.time() - listo > 8:       # resultado escrito pero el Chromium tarda en salir
            cp.matar_arbol(proc.pid)
            break
        if time.time() - t0 > tope_s:
            cp.matar_arbol(proc.pid)
            return None, f"supera el tope de {tope_s} s"
    try:
        proc.communicate(timeout=10)
    except Exception:
        pass
    if not sal.is_file():
        return None, f"flujo_web.py termino (codigo {proc.returncode}) sin resultado"
    try:
        return json.loads(sal.read_text(encoding="utf-8-sig")), None
    except ValueError as e:
        return None, f"resultado ilegible: {e}"


def tiene_confirmacion(flujo):
    p = [x for x in flujo.get("pasos", []) if isinstance(x, dict)]
    return any("rellenar" in x for x in p) and any(("espera_texto" in x or "espera_url" in x) for x in p)


def main():
    ap = cw.parser_objetivo("Flujos web de punta a punta en movil y escritorio (WEB-12)")
    ap.add_argument("--proyecto", required=True, help="Carpeta del proyecto con qa.json (clave flujos)")
    ap.add_argument("--solo", default="", help="Nombres de flujos separados por comas")
    ap.add_argument("--tope", type=int, default=300, help="Segundos maximos por flujo y viewport (def. 300)")
    ap.add_argument("--permitir-remoto", action="store_true", help="Permite una URL no local (los flujos rellenan formularios)")
    args = ap.parse_args()
    if args.carpeta or args.rutas != "/":
        comun.config_invalida(NOMBRE, "esta herramienta toma el objetivo del qa.json; usa --url para cambiarlo")
    if args.tope < 10:
        comun.config_invalida(NOMBRE, "--tope debe ser >= 10")
    proyecto = Path(args.proyecto)
    if not proyecto.is_dir():
        comun.config_invalida(NOMBRE, f"no existe el proyecto {args.proyecto}")
    try:
        qa = comun.leer_qa_json(proyecto)
        if qa is None:
            raise ValueError(f"no hay qa.json en {args.proyecto}")
        solo = cw.lista_csv(args.solo)
        flujos = cp.flujos_de(qa, "web", solo)
    except ValueError as e:
        comun.config_invalida(NOMBRE, str(e))
    web = qa.get("web") if isinstance(qa.get("web"), dict) else {}
    url = args.url or web.get("url")
    carpeta = None
    if not url:
        carpeta = proyecto / web["carpeta"] if web.get("carpeta") else proyecto
        if not carpeta.is_dir():
            comun.config_invalida(NOMBRE, f"la carpeta web no existe: {carpeta}")
    if url and not comun.es_local(url) and not args.permitir_remoto:
        comun.config_invalida(NOMBRE, f"La URL {url} no es local: los flujos rellenan formularios de verdad. "
                                      "Usa --permitir-remoto si es tu entorno de pruebas.")
    if url and not str(url).startswith(("http://", "https://")):
        comun.config_invalida(NOMBRE, f"URL no valida: {url}")

    salida = Path(args.salida)
    inf = cp.InformeExt(NOMBRE, salida, url or f"carpeta {carpeta}")
    inf.no_cubierto.append("pasada exploratoria con el navegador del agente: manual, no la hace el script")
    inf.no_cubierto.append("solo se ejecutan los flujos declarados en el qa.json; lo que no este en un flujo no se recorre aqui")
    inf.no_cubierto.append("las capturas por paso las mira Nova (nivel 3): el script no juzga maquetacion (WEB-06, WEB-08) ni camino no feliz (WEB-10, WEB-11)")
    inf.secciones.append(("Pasada exploratoria (opcional, Nova con su navegador aislado)", [f"- {x}" for x in EXPLORATORIA]))
    if not flujos:
        inf.incompleto = True
        inf.marcar(ID_FLUJO, "INCOMPLETO")
        inf.no_cubierto.insert(0, "sin flujos web en el qa.json (gherkin_a_flujos.py los genera desde docs/01-aceptacion.md)")
        inf.secciones.append(("Flujos x viewport", ["- (ningun flujo web que ejecutar)"]))
        inf.terminar("sin flujos web en el qa.json")
    if not FLUJO_WEB.is_file() or not cw.hay_playwright():
        inf.incompleto = True
        inf.marcar(ID_FLUJO, "INCOMPLETO")
        inf.no_cubierto.insert(0, "no se pudo ejecutar: " + ("falta flujo_web.py" if not FLUJO_WEB.is_file() else
                                                              "playwright no es importable con este Python (usa el del entorno qa-n3)"))
        inf.terminar("no se pudo ejecutar")

    dir_caps = salida / "capturas"
    dir_caps.mkdir(parents=True, exist_ok=True)
    dir_trabajo = Path(tempfile.mkdtemp(prefix="n3_flujos_web_"))
    filas, todas, t0 = [], [], time.time()
    form_ok = False

    def correr(base):
        nonlocal form_ok
        for fl in flujos:
            faltan = cp.variables_que_faltan(fl)
            if faltan:
                inf.incompleto = True
                inf.marcar(ID_FLUJO, "INCOMPLETO")
                inf.no_cubierto.append(f"flujo {fl['nombre']}: falta la variable de entorno {', '.join(faltan)}; no se ejecuta")
                filas.append(f"- {fl['nombre']}: NO EJECUTADO (faltan variables de entorno)")
                continue
            pasa_todo = True
            for vp in VIEWPORTS:
                datos, motivo = ejecutar(fl, vp, base, dir_trabajo, dir_caps, args.tope)
                if datos is None or datos.get("no_ejecutado"):
                    inf.incompleto = True
                    inf.marcar(ID_FLUJO, "INCOMPLETO")
                    m = motivo or datos.get("no_ejecutado")
                    inf.no_cubierto.append(f"flujo {fl['nombre']} ({vp}): no se pudo ejecutar: {m}")
                    filas.append(f"- {fl['nombre']} / {vp}: NO EJECUTADO ({m})")
                    pasa_todo = False
                    continue
                caps = [str(Path(c)) for c in datos.get("capturas") or []]
                todas.extend(caps)
                for a in datos.get("avisos") or []:
                    inf.aviso(ID_FLUJO, f"{fl['nombre']} / {vp}: {a}")
                n_ok = sum(1 for p in datos.get("pasos", []) if p.get("ok"))
                n = len(datos.get("pasos", []))
                if datos.get("ok"):
                    filas.append(f"- {fl['nombre']} / {vp}: OK ({n_ok}/{n} pasos)")
                else:
                    pasa_todo = False
                    malos = [p for p in datos.get("pasos", []) if p.get("ok") is False]
                    que = "; ".join(f"paso {p['n']} {p['paso']}: {p['detalle']}" for p in malos[:2]) or "; ".join(datos.get("errores", [])[:2])
                    inf.fallo(ID_FLUJO, f"flujo {fl['nombre']} ({vp}) falla: {que}"[:600], flujo=fl["nombre"], viewport=vp,
                              capturas=caps)
                    filas.append(f"- {fl['nombre']} / {vp}: FALLA ({n_ok}/{n} pasos) - {que[:200]}")
                for c in caps:
                    filas.append(f"    - captura: {c}")
            if pasa_todo and tiene_confirmacion(fl):
                form_ok = True

    if url:
        correr(str(url).rstrip("/"))
    else:
        with comun.ServidorEstatico(carpeta) as base:
            correr(base)
    if not inf.fallos and not inf.incompleto:
        inf.marcar(ID_FLUJO, "OK" if form_ok else "NO APLICA")
        if not form_ok:
            inf.notas.append("WEB-12 NO APLICA: ningun flujo rellena un formulario y espera confirmacion")
    inf.notas.append("capturas WEB-06/WEB-08: para que Nova las mire (no puntuan aqui)")
    inf.secciones.insert(0, ("Flujos x viewport", filas or ["- (ninguno)"]))
    inf.datos["capturas"] = todas
    inf.datos["flujos"] = [f["nombre"] for f in flujos]
    inf.datos["viewports"] = list(VIEWPORTS)
    inf.terminar(f"{len(flujos)} flujo(s) x {len(VIEWPORTS)} viewport(s), {len(inf.fallos)} fallos, {len(todas)} capturas, "
                 f"{round(time.time() - t0)} s")


if __name__ == "__main__":
    main()
