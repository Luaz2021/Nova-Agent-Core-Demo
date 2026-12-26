# -*- coding: utf-8 -*-
"""QA n3 - estres: sube usuarios por escalones y para solo cuando la app se ahoga (24/12/2026, Claude con el usuario).

  python estres.py --proyecto <dir con qa.json> [--hasta 120 | --escalones 10,20,40,80,120] [--segundos-escalon 15]
                   [--p95-ms 500] [--errores-max 5] [--ram-min-mb 2048] [--pico N] [--con-escritura] [--salida DIR]
  python estres.py --url http://127.0.0.1:8000 --rutas "/,/reservas" --salida <dir>

SOLO contra localhost: con cualquier otra URL sale con codigo 3, sin opcion para saltarselo, y no sigue redirecciones.
Hazla en una copia con datos falsos. Para en el primer escalon que se pasa de tiempo de respuesta o de errores, y al
momento si queda poca RAM. Cada usuario hace una peticion y espera alrededor de 1 s, como una persona navegando rapido.
El pico sale de --pico o del plan de pruebas del anteproyecto; por defecto se prueba hasta el doble.
Reutiliza la config, los tokens y las peticiones de carga.py (la carga ligera sigue igual, con sus topes).
Codigos: 0 aguanta, 1 no aguanta lo previsto, 2 INCOMPLETO (RAM, limite de peticiones...), 3 config invalida / URL no local.
"""
import importlib.util
import json
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import carga  # noqa: E402
import comun  # noqa: E402
import comun_api as ca  # noqa: E402

NOMBRE = "estres"
MAX_USUARIOS, MIN_SEG, MAX_SEG = 500, 10, 60
RAM_MINIMA_MB = 1024  # --ram-min-mb no puede bajar de aqui
HASTA_DEF = 100
RAMPA_S = 3           # arranque de cada escalon que no se mide

LOCUSTFILE = '''# -*- coding: utf-8 -*-
# Generado por estres.py (QA n3). No lleva secretos: los tokens llegan por variables de entorno QA_N3_TOK_*.
import json
import math
import os
import random
import time

import psutil
from locust import HttpUser, LoadTestShape, between, task

CFG = json.load(open(os.environ["QA_N3_CFG"], encoding="utf-8"))
YO = psutil.Process()
E = {"muestras": [], "midiendo": False, "en_vuelo": {}}


def p95(v):
    v = sorted(v)
    return v[max(0, math.ceil(0.95 * len(v)) - 1)] if v else 0.0


class Usuario(HttpUser):
    wait_time = between(0.5, 1.5)

    def on_start(self):
        self.i = random.randrange(len(CFG["peticiones"]))

    @task
    def pedir(self):
        p = CFG["peticiones"][self.i % len(CFG["peticiones"])]
        self.i += 1
        h = {}
        if p.get("tok_env") and os.environ.get(p["tok_env"]):
            h["Authorization"] = "Bearer " + os.environ[p["tok_env"]]
        kw = {"json": p["cuerpo"]} if p.get("cuerpo") is not None else {}
        t0 = time.perf_counter()
        E["en_vuelo"][id(self)] = (t0, p["nombre"])
        try:
            r = self.client.request(p["metodo"], p["ruta"], name=p["nombre"], headers=h, allow_redirects=False,
                                    timeout=10, **kw)
            cod = r.status_code or 0
        finally:
            E["en_vuelo"].pop(id(self), None)
        if E["midiendo"]:
            bien = cod in p["espera"] or 300 <= cod < 400
            E["muestras"].append((p["nombre"], (time.perf_counter() - t0) * 1000, cod, bien))


class Escalones(LoadTestShape):
    def __init__(self):
        super().__init__()
        self.n, self.t0, self.hechos, self.ram = 0, None, [], None

    def cerrar(self, motivo):
        """Guarda el escalon en curso. Las peticiones que aun esperan cuentan con lo que llevan esperando."""
        ahora = time.perf_counter()
        ms = list(E["muestras"])
        esperando = [(n, (ahora - t) * 1000) for t, n in E["en_vuelo"].values()
                     if (ahora - t) * 1000 > CFG["p95_ms"]] if E["midiendo"] else []
        por = {}
        for n, x, _, _ in ms:
            por.setdefault(n, []).append(x)
        for n, x in esperando:
            por.setdefault(n, []).append(x)
        fiables = {n: v for n, v in por.items() if len(v) >= 5} or por
        peor = max(fiables, key=lambda n: p95(fiables[n])) if fiables else ""
        lim = sum(1 for m in ms if m[2] == 429)
        malas = sum(1 for m in ms if not m[3] and m[2] != 429)
        self.hechos.append({"usuarios": CFG["escalones"][self.n], "peticiones": len(ms), "p95_ms": round(p95(fiables.get(peor, [])), 1),
                            "peor": peor, "errores_pct": round(100 * malas / len(ms), 1) if ms else 0.0, "limitadas_429": lim,
                            "sin_acabar": len(esperando), "ram_libre_mb": self.ram, "cpu_generador": round(YO.cpu_percent())})
        self.guardar(motivo)

    def guardar(self, motivo):
        with open(CFG["resultado"], "w", encoding="utf-8") as f:
            json.dump({"escalones": self.hechos, "motivo": motivo}, f)

    def tick(self):
        ahora = time.perf_counter()
        libre = psutil.virtual_memory().available // 2 ** 20
        self.ram = libre if self.ram is None else min(self.ram, libre)
        if self.t0 is None:
            self.t0 = ahora
            YO.cpu_percent()
        if libre < CFG["ram_min_mb"]:
            self.cerrar("ram")
            return None
        dt = ahora - self.t0
        if not E["midiendo"] and dt >= CFG["rampa_s"]:
            E["muestras"], E["midiendo"] = [], True
        if dt >= CFG["rampa_s"] + CFG["segundos"]:
            self.cerrar("")
            u = self.hechos[-1]
            motivo = ""
            if u["limitadas_429"] > 0.05 * max(1, u["peticiones"]):
                motivo = "429"
            elif not u["peticiones"] or u["errores_pct"] > CFG["errores_max"]:
                motivo = "errores"
            elif u["p95_ms"] > CFG["p95_ms"]:
                motivo = "tiempo"
            elif self.n + 1 >= len(CFG["escalones"]):
                motivo = "fin"
            if motivo:
                self.guardar(motivo)
                return None
            self.n, self.t0, self.ram = self.n + 1, ahora, None
            E["midiendo"] = False
        n = CFG["escalones"][self.n]
        return n, max(10, n)
'''


# ------------------------------------------------------------------ piezas puras
def escalones(hasta, texto=None):
    """Lista creciente de usuarios. Con texto ("10,20,40") manda esa; si no, seis pasos hasta `hasta`."""
    if texto:
        xs = [int(x) for x in str(texto).split(",") if x.strip()]
    else:
        xs = [round(hasta * f) for f in (0.1, 0.25, 0.5, 0.65, 0.8, 1)]
    if any(x < 0 for x in xs):
        raise ValueError("los escalones no pueden ser negativos")
    return sorted({min(max(1, x), MAX_USUARIOS) for x in xs})


def _s(ms):
    return f"{ms / 1000:.1f} s".replace(".", ",") if ms >= 1000 else f"{ms:.0f} ms"


def resumir(esc, motivo, pico=None):
    """(frase para el usuario, OK|FALLA|INCOMPLETO). El ultimo escalon es el malo si el motivo no es 'fin'."""
    if not esc:
        return "No he podido medir nada.", "INCOMPLETO"
    bien = esc if motivo == "fin" else esc[:-1]
    hasta = bien[-1]["usuarios"] if bien else 0
    u = esc[-1]
    n = u["usuarios"]
    ini = f"Va bien hasta {hasta} usuarios a la vez" if bien else ""
    if motivo == "fin":
        frase = ini + "; no he probado con más."
    elif motivo in ("tiempo", "errores"):
        if motivo == "tiempo":
            que = f"empieza a ir lenta (tarda {_s(u['p95_ms'])})" if bien else f"va lenta (tarda {_s(u['p95_ms'])})"
        elif not u["peticiones"]:
            que = "deja de responder"
        else:
            que = f"{'empieza a fallar' if bien else 'falla'} ({u['errores_pct']:g} % de errores)".replace(".", ",")
        frase = f"{ini}; con {n} {que}." if bien else f"Ya con {n} usuarios a la vez {que}."
    else:
        por = {"ram": "a este ordenador le quedaba poca memoria",
               "429": "la propia app limita las peticiones seguidas"}.get(motivo, "la prueba se cortó")
        frase = (ini + "; " if bien else "") + f"{'he' if bien else 'He'} parado con {n} porque {por}, no porque la app llegara a su límite."
    if pico:
        if hasta >= pico:
            return frase + f" El peor momento previsto son {pico}: aguanta.", "OK"
        if motivo in ("tiempo", "errores") and n <= pico:
            return frase + f" El peor momento previsto son {pico}: NO aguanta.", "FALLA"
        return frase + f" El peor momento previsto son {pico}: falta comprobarlo.", "INCOMPLETO"
    if not bien and motivo in ("tiempo", "errores"):
        return frase, "FALLA"
    return frase, "OK" if bien and motivo in ("fin", "tiempo", "errores") else "INCOMPLETO"


def tabla(esc):
    L = ["| Usuarios a la vez | Peticiones | Tiempo de respuesta (95 %) | Errores | Memoria libre |", "|---|---|---|---|---|"]
    return L + [f"| {e['usuarios']} | {e['peticiones']} | {_s(e['p95_ms'])} | {e['errores_pct']:g} % | {e['ram_libre_mb']} MB |"
                for e in esc]


# ------------------------------------------------------------------ entorno
def _por_ruta(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pico_del_plan(raiz):
    """Usuarios del peor momento segun el plan de pruebas del anteproyecto, o None."""
    for doc in (Path(raiz) / "docs" / "ANTEPROYECTO.md", Path(raiz) / "ANTEPROYECTO.md"):
        if doc.is_file():
            try:
                pp = _por_ruta("nova_plan_pruebas", comun.QA.parent / "construccion" / "plan_pruebas.py")
                ap = pp.leer_apartado(doc.read_text(encoding="utf-8-sig", errors="replace"))
                return pp.leer_numero(ap["datos"].get("pico")) if ap else None
            except Exception:  # noqa: BLE001 - sin plan legible se sigue sin pico
                return None
    return None


def salida_por_defecto(raiz):
    """La carpeta del QA nivel 3, para que el plan de pruebas encuentre el informe."""
    qa = _por_ruta("nova_qa_estres", comun.QA / "qa.py")
    return qa.carpeta_qa(raiz) / f"n3_{date.today().isoformat()}" / NOMBRE


def correr(cfg, salida, env, base, tope):
    """Lanza locust y devuelve (datos, error). Si se corta, valen los escalones ya guardados."""
    lf = salida / "estres_locustfile.py"
    lf.write_text(LOCUSTFILE, encoding="utf-8")
    ruta_cfg, res = salida / "estres_config.json", Path(cfg["resultado"])
    ruta_cfg.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
    if res.exists():
        res.unlink()
    cmd = [comun.python_n3(), "-m", "locust", "-f", str(lf), "--headless", "--host", base, "--only-summary",
           "--exit-code-on-error", "0", "--stop-timeout", "2"]
    env = {**env, "QA_N3_CFG": str(ruta_cfg.resolve()), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "NO_PROXY": "*"}
    err = ""
    proc = None
    try:
        proc = subprocess.Popen(cmd, cwd=str(salida.resolve()), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out, _ = proc.communicate(timeout=tope)
        err = out.decode("utf-8", "replace")[-400:]
    except subprocess.TimeoutExpired:
        err = "locust no acabo a tiempo"
    except OSError as e:
        err = f"locust no se pudo lanzar ({e})"
    finally:
        ca.matar_arbol(proc)
    try:
        return json.loads(res.read_text(encoding="utf-8")), err
    except (OSError, ValueError):
        return {"escalones": [], "motivo": "corte"}, err


def main():
    ap = ca.parser_base("QA n3: prueba de estres por escalones (solo localhost)")
    ap.set_defaults(salida=None)
    ap.add_argument("--rutas", help='Con --url y sin qa.json: rutas publicas a pedir, "/,/reservas"')
    ap.add_argument("--hasta", type=int, help=f"Ultimo escalon (def. el doble del pico, o {HASTA_DEF}; tope {MAX_USUARIOS})")
    ap.add_argument("--escalones", help="Lista exacta de usuarios: 10,20,40,80")
    ap.add_argument("--segundos-escalon", type=int, default=15, help=f"Segundos por escalon ({MIN_SEG}-{MAX_SEG}, def. 15)")
    ap.add_argument("--p95-ms", type=float, help="Tiempo de respuesta maximo (def. backend.carga.p95_ms o 500)")
    ap.add_argument("--errores-max", type=float, default=5, help="Porcentaje de errores que la para (def. 5)")
    ap.add_argument("--ram-min-mb", type=int, default=2048, help=f"RAM libre a la que para (def. 2048, minimo {RAM_MINIMA_MB})")
    ap.add_argument("--pico", type=int, help="Usuarios a la vez en el peor momento (def. el del plan de pruebas)")
    ap.add_argument("--con-escritura", action="store_true", help="Incluir POST/PUT/PATCH (solo en una copia con datos falsos)")
    args = ap.parse_args()
    pico = args.pico or (pico_del_plan(args.proyecto) if args.proyecto else None)
    try:
        pasos = escalones(args.hasta or (2 * pico if pico else HASTA_DEF), args.escalones)
    except ValueError as e:
        comun.config_invalida(NOMBRE, f"escalones no validos: {e}")
    seg = min(MAX_SEG, max(MIN_SEG, args.segundos_escalon))
    ram_min = max(RAM_MINIMA_MB, args.ram_min_mb)

    with ca.abrir_objetivo(args, NOMBRE, solo_local=True, config_opcional=bool(args.rutas)) as obj:
        if args.rutas:
            obj.endpoints = [{"metodo": "GET", "ruta": r.strip(), "roles": ["anonimo"]} for r in args.rutas.split(",")
                             if r.strip().startswith("/")]
        salida = Path(args.salida) if args.salida else (salida_por_defecto(obj.raiz) if obj.raiz else Path("salida_n3"))
        inf = comun.Informe(NOMBRE, salida, objetivo=obj.base or "(backend sin arrancar)")
        inf.no_cubierto.append("la app y quien la carga comparten este ordenador: en el servidor real el numero sera otro")
        if obj.error_arranque:
            ca.terminar_sin_backend(inf, obj)
        objetivo = args.p95_ms or float((obj.backend.get("carga") or {}).get("p95_ms", 500))
        pets = carga.peticiones(obj, args.con_escritura, inf)
        if not pets:
            inf.incompleto = True
            inf.terminar("no hay ninguna peticion que hacer (declara endpoints GET en el qa.json o usa --rutas)")
        env = {**os.environ, **obj.entorno_tokens()}
        carga.calentar({"peticiones": pets}, env, obj.base)
        cfg = {"peticiones": pets, "escalones": pasos, "segundos": seg, "rampa_s": RAMPA_S, "p95_ms": objetivo,
               "errores_max": args.errores_max, "ram_min_mb": ram_min,
               "resultado": str((salida / "estres_escalones.json").resolve())}
        d, err = correr(cfg, salida, env, obj.base, len(pasos) * (seg + RAMPA_S) + 60)

    esc, motivo = d["escalones"], d["motivo"] or "corte"
    frase, res = resumir(esc, motivo, pico)
    inf.datos["estres"] = {"frase": frase, "pico": pico, "escalones": esc, "motivo_parada": motivo, "p95_objetivo_ms": objetivo,
                           "errores_max_pct": args.errores_max, "ram_min_mb": ram_min}
    if res == "FALLA":
        inf.fallo("ESTRES", frase)
    inf.incompleto = res == "INCOMPLETO"
    if motivo == "corte" or not esc:
        inf.notas.append("la prueba no acabo: " + (err or "sin detalle"))
    if any(e["cpu_generador"] > 90 for e in esc):
        inf.notas.append("quien carga la app iba al maximo de CPU: el limite puede ser suyo y no de la app")
    if not args.con_escritura:
        inf.no_cubierto.append("solo se han pedido paginas y consultas; guardar o reservar a la vez no (--con-escritura, en una copia)")
    d = inf.escribir(frase)
    md = salida / f"{NOMBRE}.md"
    md.write_text(md.read_text(encoding="utf-8") + "\n## Escalones\n\n" + "\n".join(tabla(esc)) + "\n", encoding="utf-8")
    print(f"QA-N3 ESTRES: {d['resultado']}\n{frase}\n")
    print("\n".join(tabla(esc)))
    for n in inf.notas:
        print("nota: " + comun.limpiar(n))
    print(f"Informe: {md}")
    sys.exit(d["codigo"])


if __name__ == "__main__":
    main()
