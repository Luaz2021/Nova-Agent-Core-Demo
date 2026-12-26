# -*- coding: utf-8 -*-
"""14/12 (QA nivel 3, fase 3b): engancha las herramientas de n3 (web y backend) al `qa.py nivel3`.

Las llama `nivel3.py --auto` y las ejecuta SIEMPRE con el Python del entorno qa-n3
(sistema.entornos_dir()/qa-n3; o el que diga QA_N3_PYTHON / QA_N3_ENTORNO), NUNCA con el de Nova: sin httpx,
playwright... fallan. Si el entorno no esta, no revienta: cada comprobacion queda "NO EJECUTADA" (nunca OK) y se dice
una vez como instalarlo (`qa/n3/instalar_entorno.py`).

Resultado: <carpeta qa>/n3_auto_<fecha>.json (lo lee nivel3.validar para la puerta "QA final OK") y los informes de cada
herramienta en <carpeta qa>/n3_<fecha>/<herramienta>/. Estados por herramienta:
  OK | FALLA | INCOMPLETO (la herramienta no pudo probarlo todo) | NO EJECUTADA (ni se llego a lanzar o no acabo).
Solo OK suma a favor; todo lo demas impide el "QA final OK"."""
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

N3 = Path(__file__).resolve().parent
INSTALAR = "qa/n3/instalar_entorno.py"
TOPE_DEF = 1800  # s por herramienta (Lighthouse y carga son lentos)
ESTADOS_MALOS = ("FALLA", "INCOMPLETO", "NO EJECUTADA")
CODIGO_A_ESTADO = {0: "OK", 1: "FALLA", 2: "INCOMPLETO", 3: "NO EJECUTADA"}

# area -> modulo que debe poder importar el entorno qa-n3 (las areas que no estan aqui corren con el Python de Nova)
AREAS = {"web": "playwright", "backend": "httpx", "flet": "playwright", "escritorio": "pywinauto"}
# 15/12 (A5): QA nivel 3 POR PLATAFORMA. app_flet -> Flet en modo web; movil -> Android (adb + Maestro, sin arrancar
# emuladores) e iOS (solo CI macOS: aqui siempre "no cubierto"); escritorio -> pywinauto.
LISTA_A_AREA = {"web": "web", "api_backend": "backend", "app_flet": "flet", "movil": "android", "escritorio": "escritorio"}
AREAS_NOVA = ("seguridad", "android", "ios")  # sin entorno qa-n3: Python de Nova (sys.executable) o nada que lanzar
PLANTILLA_IOS = "qa/plantillas/ios_maestro_github.yml"
# plataforma (qa.json "plataformas" o detectada en archivos) -> lista que la cubre
PLAT_A_LISTA = {"web": "web", "backend": "api_backend", "flet": "app_flet", "android": "movil", "apk": "movil",
                "ios": "movil", "escritorio": "escritorio", "windows": "escritorio"}
QA_DIR = N3.parent
sys.path.append(str(QA_DIR))
import sistema  # noqa: E402  (diferencias entre Windows, macOS y Linux)
SEGURIDAD_PY = QA_DIR / "seguridad_auto.py"  # 15/12 (F2): semgrep, gitleaks y osv-scanner; corre con el Python de Nova, sin entorno qa-n3


def _seguridad():
    """seguridad_auto.py por ruta (perezoso)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("nova_seguridad_auto", SEGURIDAD_PY)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ entorno
def python_qa_n3(entorno=None) -> tuple[str | None, str]:
    """(ruta al python del entorno qa-n3, "") o (None, motivo). Nunca cae al Python de Nova."""
    cands = []
    env = os.environ.get("QA_N3_PYTHON")
    if env:
        cands.append(Path(env))
    base = Path(entorno or os.environ.get("QA_N3_ENTORNO")
                or sistema.entornos_dir() / "qa-n3")
    cands.append(sistema.ruta_python(base))
    for c in cands:
        if c.is_file():
            return str(c), ""
    return None, (f"falta el entorno qa-n3 ({base}); se instala con `{INSTALAR}`")


def _importa(py: str, modulo: str) -> bool:
    try:
        r = subprocess.run([py, "-c", f"import {modulo}"], capture_output=True, timeout=60)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# ------------------------------------------------------------------ plan de herramientas
def _lista_rutas(web: dict) -> str:
    rutas = web.get("rutas") if isinstance(web, dict) else None
    if isinstance(rutas, list) and rutas:
        return ",".join(str(r) for r in rutas)
    return "/"


def _quiere_ios(cfg: dict) -> bool:
    movil = cfg.get("movil") if isinstance(cfg.get("movil"), dict) else {}
    plats = cfg.get("plataformas") if isinstance(cfg.get("plataformas"), list) else []
    return bool(movil.get("ios")) or "ios" in {str(p).lower() for p in plats}


def detectar_plataformas(raiz: Path, nombres_listas: list[str], cfg: dict) -> tuple[list[str], list[str]]:
    """15/12 (A5): (plataformas vistas, avisos). Mira "plataformas" del qa.json y los archivos (APK, gradle, pubspec,
    ejecutables en dist/). Una plataforma sin su lista en el qa.json da un AVISO (la puerta sigue mandando por listas)."""
    vistas: list[str] = []
    plats = cfg.get("plataformas") if isinstance(cfg.get("plataformas"), list) else []
    for p in plats:
        p = str(p).lower()
        if p in PLAT_A_LISTA and p not in vistas:
            vistas.append(p)
    raiz = Path(raiz)

    def hay(*patrones) -> bool:
        for pat in patrones:
            try:
                if next(iter(raiz.glob(pat)), None) is not None:
                    return True
            except OSError:
                continue
        return False
    if hay("build.gradle", "build.gradle.kts", "android/build.gradle", "android/build.gradle.kts", "build/**/*.apk") \
            and "android" not in vistas:
        vistas.append("android")
    if hay("ios/Runner.xcodeproj", "*.xcodeproj") and "ios" not in vistas:
        vistas.append("ios")
    if hay("dist/*.exe", "dist/*.app") and "escritorio" not in vistas:
        vistas.append("escritorio")
    avisos = []
    for p in vistas:
        lista = PLAT_A_LISTA[p]
        if lista not in nombres_listas:
            avisos.append(f"plataforma {p} detectada pero el qa.json no declara la lista \"{lista}\": anadela a \"listas\" "
                          f"para que el nivel 3 la pruebe")
    return vistas, avisos


def plan(raiz: Path, nombres_listas: list[str], cfg: dict, carpeta_qa: Path, salida: Path) -> list[dict]:
    """Herramientas que tocan segun las listas del proyecto. Cada una: nombre, area, script, args | omitida (motivo)."""
    res: list[dict] = []
    areas = []
    for n in nombres_listas:
        a = LISTA_A_AREA.get(n)
        if a and a not in areas:
            areas.append(a)
    web = cfg.get("web") if isinstance(cfg.get("web"), dict) else {}
    if "web" in areas:
        if web.get("url"):
            objetivo = ["--url", str(web["url"])]
        else:
            objetivo = ["--carpeta", str(raiz / web["carpeta"]) if web.get("carpeta") else str(raiz)]
        rutas = ["--rutas", _lista_rutas(web)]

        def h(nombre, script, args, omitida=""):
            res.append({"nombre": nombre, "area": "web", "script": script, "args": args + ["--salida", str(salida / nombre)],
                        "omitida": omitida})
        h("a11y", "a11y.py", objetivo + rutas)
        h("rendimiento", "rendimiento.py", objetivo + rutas)
        base = raiz / web["capturas_base"] if web.get("capturas_base") else carpeta_qa / "capturas_aprobadas"
        h("capturas", "capturas.py", ["comparar"] + objetivo + rutas + ["--base", str(base)],
          "" if (base / "manifiesto.json").is_file() else
          f"no hay capturas aprobadas ({base}); se crean con `capturas.py base` cuando el usuario apruebe la version")
        h("recorrido", "recorrido.py", ["--proyecto", str(raiz)])
        # 15/12 (A5): flujos E2E del qa.json a 390 (movil) y 1440 (escritorio) con captura por paso
        h("flujos", "flujos_web.py", ["--proyecto", str(raiz)])
    if "flet" in areas:
        flet = cfg.get("flet") if isinstance(cfg.get("flet"), dict) else {}
        fweb = flet.get("web") if isinstance(flet.get("web"), dict) else {}
        res.append({"nombre": "flet_web", "area": "flet", "script": "flet_web.py",
                    "args": ["--proyecto", str(raiz), "--salida", str(salida / "flet_web")],
                    "omitida": "" if fweb.get("main") else
                    "falta flet.web.main en el qa.json (archivo que arranca la app Flet, p. ej. src/main.py)"})
    if "android" in areas:
        res.append({"nombre": "android", "area": "android", "script": str(N3 / "android.py"),
                    "args": ["--proyecto", str(raiz), "--salida", str(salida / "android")], "omitida": ""})
        if _quiere_ios(cfg):
            res.append({"nombre": "ios", "area": "ios", "script": "", "args": [],
                        "omitida": f"no cubierto: iOS solo se prueba en la CI de GitHub con macOS (plantilla {PLANTILLA_IOS}); "
                                   f"en Windows no se puede"})
    if "escritorio" in areas:
        esc = cfg.get("escritorio") if isinstance(cfg.get("escritorio"), dict) else {}
        res.append({"nombre": "escritorio", "area": "escritorio", "script": "escritorio.py",
                    "args": ["--proyecto", str(raiz), "--salida", str(salida / "escritorio")],
                    "omitida": "" if esc.get("exe") else
                    "falta escritorio.exe en el qa.json (ejecutable de la app, p. ej. dist/app.exe)"})
    if "backend" in areas:
        for nombre, script in (("contrato", "contrato.py"), ("endpoints", "endpoints.py"), ("carga", "carga.py")):
            res.append({"nombre": nombre, "area": "backend", "script": script,
                        "args": ["--proyecto", str(raiz), "--salida", str(salida / nombre)], "omitida": ""})
    # 15/12 (F2): las listas que prometen "auto: semgrep | gitleaks | osv-scanner" (api_backend, web, movil, escritorio)
    try:
        pedidas = _seguridad().herramientas_en_listas(nombres_listas)
    except Exception:
        pedidas = {}
    for nombre in ("semgrep", "gitleaks", "osv-scanner"):
        if nombre in pedidas:
            res.append({"nombre": nombre, "area": "seguridad", "script": str(SEGURIDAD_PY),
                        "args": ["--proyecto", str(raiz), "--herramienta", nombre, "--salida", str(salida / nombre)], "omitida": ""})
    return res


def aplica(nombres_listas: list[str]) -> bool:
    """True si a un proyecto con estas listas le toca al menos una herramienta n3 (web, api_backend, app_flet, movil,
    escritorio o seguridad automatica)."""
    if any(n in LISTA_A_AREA for n in nombres_listas):
        return True
    try:
        return bool(_seguridad().herramientas_en_listas(nombres_listas))
    except Exception:
        return False


# ------------------------------------------------------------------ ejecucion
def _lanzar(cmd: list[str], cwd: str, tope: int) -> tuple[int | None, str]:
    """(codigo | None si timeout, salida). Se puede sustituir en tests."""
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=tope)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return None, f"supera el tope de {tope} s"
    except OSError as ex:
        return None, f"no se pudo lanzar: {ex}"


def _leer_json(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def ejecutar(raiz, nombres_listas, cfg, carpeta_qa, hoy=None, solo=None, saltar=None, tope=TOPE_DEF,
             entorno=None, lanzar=None, comprobar_entorno=True) -> dict:
    """Ejecuta las herramientas n3 que tocan y escribe n3_auto_<fecha>.json. Devuelve ese diccionario."""
    raiz, carpeta_qa = Path(raiz), Path(carpeta_qa)
    hoy = hoy or dt.date.today()
    lanzar = lanzar or _lanzar
    salida = carpeta_qa / f"n3_{hoy.isoformat()}"
    py, motivo_env = python_qa_n3(entorno)
    items = plan(raiz, nombres_listas, cfg, carpeta_qa, salida)
    solo = {s.strip() for s in (solo or []) if s.strip()}
    saltar = {s.strip() for s in (saltar or []) if s.strip()}
    items = [i for i in items if (not solo or i["nombre"] in solo)]
    out = {"fecha": hoy.isoformat(), "python": py or "", "entorno": "ok" if py else "AUSENTE", "avisos": [],
           "herramientas": []}
    try:
        out["plataformas"], av_plat = detectar_plataformas(raiz, nombres_listas, cfg)
        out["avisos"] += av_plat
    except Exception as ex:  # noqa: BLE001 - la deteccion nunca tumba el --auto
        out["avisos"].append(f"no se pudieron detectar las plataformas: {ex}")
    if not py and any(i["area"] not in AREAS_NOVA and not i["omitida"] for i in items):
        out["avisos"].append(motivo_env)
    areas_ok: dict[str, str] = {}  # area -> "" si el entorno sirve, o motivo
    for it in items:
        r = {"nombre": it["nombre"], "area": it["area"], "estado": "NO EJECUTADA", "codigo": None, "ids": {}, "fallos": [],
             "motivo": "", "salida": str(salida / it["nombre"])}
        out["herramientas"].append(r)
        if it["nombre"] in saltar:
            r["motivo"] = "saltada a peticion (--saltar)"
            continue
        if it["omitida"]:
            r["motivo"] = it["omitida"]
            continue
        if it["area"] in AREAS_NOVA:  # no usa el entorno qa-n3: lo lanza el Python de Nova (sys.executable)
            cmd = [sys.executable, it["script"]] + it["args"]
        elif not py:
            r["motivo"] = motivo_env
            continue
        if it["area"] not in AREAS_NOVA and comprobar_entorno:
            if it["area"] not in areas_ok:
                mod = AREAS[it["area"]]
                areas_ok[it["area"]] = "" if _importa(py, mod) else (
                    f"el entorno qa-n3 no tiene {mod}: se repara con `{INSTALAR}`")
            if areas_ok[it["area"]]:
                r["motivo"] = areas_ok[it["area"]]
                continue
        if it["area"] not in AREAS_NOVA:
            cmd = [py, str(N3 / it["script"])] + it["args"]
        cod, texto = lanzar(cmd, str(N3), tope)
        j = _leer_json(salida / it["nombre"] / f"{it['nombre']}.json")
        r["codigo"] = cod
        if cod is None:
            r["motivo"] = texto
        elif cod not in CODIGO_A_ESTADO:
            r["motivo"] = f"codigo de salida inesperado {cod}: {texto.strip()[-200:]}"
        else:
            r["estado"] = CODIGO_A_ESTADO[cod]
            if cod == 3:
                r["motivo"] = ("" if it["area"] == "seguridad" else "config invalida: ") + (texto.strip().splitlines() or ["?"])[-1][:200]
            elif cod == 2:
                r["motivo"] = "; ".join(str(x) for x in (j.get("no_cubierto") or [])[:3]) or "no pudo probarlo todo"
        r["no_cubierto"] = [str(x) for x in (j.get("no_cubierto") or [])][:10]
        r["ids"] = j.get("ids") or {}
        r["fallos"] = [f"[{f.get('id')}] {f.get('que')}" for f in (j.get("fallos") or [])][:20]
        # si el JSON no concuerda con el codigo (herramienta rota), manda lo peor
        if cod == 0 and j.get("resultado") in ("FALLA", "INCOMPLETO"):
            r["estado"] = j["resultado"]
    carpeta_qa.mkdir(parents=True, exist_ok=True)
    (carpeta_qa / f"n3_auto_{hoy.isoformat()}.json").write_text(json.dumps(out, ensure_ascii=False, indent=2),
                                                              encoding="utf-8")
    return out


# ------------------------------------------------------------------ lectura para la puerta
def leer_resultado(carpeta_qa: Path, hoy=None) -> tuple[dict | None, str]:
    """(resultado de hoy | None, aviso)."""
    hoy = hoy or dt.date.today()
    p = Path(carpeta_qa) / f"n3_auto_{hoy.isoformat()}.json"
    if p.is_file():
        d = _leer_json(p)
        return (d, "") if d.get("herramientas") is not None else (None, f"{p.name} ilegible")
    otros = sorted(Path(carpeta_qa).glob("n3_auto_*.json")) if Path(carpeta_qa).is_dir() else []
    if otros:
        return None, f"el ultimo resultado de herramientas n3 es de otro dia ({otros[-1].name}): ejecuta `nivel3 --auto`"
    return None, "no se han ejecutado las herramientas n3 (web/backend/plataformas): `qa.py nivel3 --proyecto <ruta> --auto`"


def juzgar(d: dict) -> tuple[list[str], list[str]]:
    """(problemas que impiden el OK, ids/herramientas que FALLAN)."""
    problemas, fallos = [], []
    for h in d.get("herramientas", []):
        e = h.get("estado")
        if e == "OK":
            continue
        if e == "FALLA":
            ids = sorted(k for k, v in (h.get("ids") or {}).items() if v == "FALLA")
            fallos += ids or [f"n3:{h['nombre']}"]
        else:
            problemas.append(f"n3 {h['nombre']}: {e or 'NO EJECUTADA'} ({h.get('motivo') or 'sin motivo'})")
    return problemas, fallos


def seccion_informe(d: dict) -> str:
    """Texto (solo vinetas, sin tablas: el validador del informe lee las filas con ids) para anadir al QA_N3_<fecha>.md."""
    L = ["## Herramientas n3 (automaticas)", "",
         f"- Fecha: {d.get('fecha')} · Python: {d.get('python') or 'AUSENTE (entorno qa-n3 no instalado)'}"]
    for a in d.get("avisos", []):
        L.append(f"- AVISO: {a}")
    for h in d.get("herramientas", []):
        ids = ", ".join(f"{k}={v}" for k, v in sorted((h.get("ids") or {}).items())) or "-"
        L.append(f"- {h['nombre']}: **{h['estado']}** · ids: {ids} · informe: {h.get('salida')}"
                 + (f" · {h['motivo']}" if h.get("motivo") else ""))
        L += [f"  - FALLA {f}" for f in h.get("fallos", [])[:10]]
    # 15/12 (A5): el informe SIEMPRE acaba con lo que no se cubrio (sin "### ": esas cabeceras son de ids)
    nc = []
    for h in d.get("herramientas", []):
        if h.get("estado") != "OK":
            nc.append(f"- {h['nombre']} ({h.get('estado')}): {h.get('motivo') or 'sin motivo'}")
        nc += [f"- {h['nombre']}: {x}" for x in h.get("no_cubierto", []) if x and x not in (h.get("motivo") or "")]
    L += ["", "#### No cubierto", ""] + (nc or ["- nada"])
    return "\n".join(L) + "\n"


MARCA = "## Herramientas n3 (automaticas)"


def anadir_a_informe(informe: Path, d: dict) -> bool:
    """Pone/reemplaza la seccion de n3 al FINAL del informe (nunca toca la tabla de ids)."""
    try:
        t = informe.read_text(encoding="utf-8-sig")
    except OSError:
        return False
    i = t.find(MARCA)
    base = t[:i].rstrip("\n") if i >= 0 else t.rstrip("\n")
    informe.write_text(base + "\n\n" + seccion_informe(d), encoding="utf-8")
    return True
