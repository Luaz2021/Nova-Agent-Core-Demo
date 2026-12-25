# -*- coding: utf-8 -*-
"""QA n3 - carga: carga ligera y proporcional con locust (API-21, API-22) y prueba opcional de rate limit (API-17).

  python carga.py --url http://127.0.0.1:8000 --proyecto <dir con qa.json> --salida <dir>
  python carga.py --proyecto <dir con qa.json> --salida <dir> [--usuarios 5] [--segundos 15] [--p95-ms 500]
                  [--rate-limit [RUTA]] [--exigir-rate-limit] [--con-escritura] [--motor locust|propio]

SOLO contra localhost: con cualquier otra URL sale con codigo 3, siempre, sin opcion para saltarselo (nunca produccion).
Tope duro: 20 usuarios y 60 s (si piden mas se recorta con aviso). Solo GET de los endpoints declarados salvo --con-escritura.
Codigos: 0 OK, 1 FALLA, 2 INCOMPLETO, 3 config invalida / URL no local.
"""
import csv
import json
import math
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402
import comun_api as ca  # noqa: E402

NOMBRE = "carga"
MAX_USUARIOS, MAX_SEGUNDOS = 20, 60
RAFAGA = 40
LOCUSTFILE = '''# -*- coding: utf-8 -*-
# Generado por carga.py (QA n3). No lleva secretos: los tokens llegan por variables de entorno QA_N3_TOK_*.
import json
import os
import collections
from locust import HttpUser, task, constant, events

CFG = json.load(open(os.environ["QA_N3_CFG"], encoding="utf-8"))
CODIGOS = collections.defaultdict(lambda: collections.Counter())


class Usuario(HttpUser):
    wait_time = constant(CFG["pausa_s"])

    @task
    def recorrer(self):
        for p in CFG["peticiones"]:
            h = {}
            if p.get("tok_env") and os.environ.get(p["tok_env"]):
                h["Authorization"] = "Bearer " + os.environ[p["tok_env"]]
            kw = {"json": p["cuerpo"]} if p.get("cuerpo") is not None else {}
            with self.client.request(p["metodo"], p["ruta"], name=p["nombre"], headers=h, catch_response=True, **kw) as r:
                CODIGOS[p["nombre"]][str(r.status_code)] += 1
                if r.status_code in p["espera"]:
                    r.success()
                else:
                    r.failure("HTTP %s" % r.status_code)


@events.quitting.add_listener
def _volcar(environment, **kw):
    json.dump({k: dict(v) for k, v in CODIGOS.items()}, open(CFG["codigos"], "w", encoding="utf-8"))
'''


def p95(valores):
    if not valores:
        return 0.0
    v = sorted(valores)
    return v[max(0, math.ceil(0.95 * len(v)) - 1)]


def peticiones(obj, con_escritura, inf):
    """[{metodo, ruta, nombre, espera, cuerpo, tok_env}] deterministas a partir de los endpoints declarados."""
    out = []
    for e in obj.endpoints:
        m = e["metodo"]
        if m != "GET" and not (con_escritura and m in ("POST", "PUT", "PATCH") and e.get("cuerpo") is not None):
            continue
        roles = e.get("roles") or ["anonimo"]
        rol = next((r for r in roles if r in ca.ANONIMOS or obj.tokens.get(r)), None)
        if rol is None:
            inf.no_cubierto.append(f"{m} {e['ruta']}: ningun rol con token ({'; '.join(obj.motivos.get(r, '?') for r in roles)})")
            continue
        out.append({"metodo": m, "ruta": e["ruta"], "nombre": f"{m} {e['ruta']}", "espera": ca.esperados(e),
                    "cuerpo": e.get("cuerpo") if m != "GET" else None,
                    "tok_env": None if rol in ca.ANONIMOS else ca.nombre_env_rol(rol), "rol": rol})
    return out


# ------------------------------------------------------------------ motores
def correr_locust(cfg, ruta_cfg, salida, env, usuarios, segundos, base):
    """-> (stats por nombre, texto de error|None). stats: {n, p95, codigos}"""
    lf = salida / "carga_locustfile.py"
    lf.write_text(LOCUSTFILE, encoding="utf-8")
    prefijo = salida / "carga"
    for f in salida.glob("carga_*.csv"):
        f.unlink()
    if Path(cfg["codigos"]).exists():
        Path(cfg["codigos"]).unlink()
    cmd = [comun.python_n3(), "-m", "locust", "-f", str(lf), "--headless", "-u", str(usuarios), "-r", str(usuarios),
           "-t", f"{segundos}s", "--host", base, "--csv", str(prefijo), "--only-summary", "--exit-code-on-error", "0",
           "--stop-timeout", "5"]
    try:
        r = subprocess.run(cmd, cwd=str(salida.resolve()), env={**env, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"},
                           capture_output=True, timeout=segundos + 90)
        cola = (r.stderr or b"").decode("utf-8", "replace")[-400:] + (r.stdout or b"").decode("utf-8", "replace")[-200:]
        rc = r.returncode
    except subprocess.TimeoutExpired:
        return None, "locust no acabo a tiempo"
    except OSError as e:
        return None, f"locust no se pudo lanzar ({e})"
    csv_stats = Path(str(prefijo) + "_stats.csv")
    if rc != 0 or not csv_stats.is_file() or not Path(cfg["codigos"]).is_file():
        return None, f"locust termino con codigo {rc} sin resultados: {comun.limpiar(cola)}"
    codigos = json.loads(Path(cfg["codigos"]).read_text(encoding="utf-8"))
    stats = {}
    with open(csv_stats, encoding="utf-8", newline="") as f:
        for fila in csv.DictReader(f):
            if fila["Name"] == "Aggregated":
                continue
            stats[fila["Name"]] = {"n": int(fila["Request Count"]), "p95": float(fila["95%"] or 0), "codigos": codigos.get(fila["Name"], {})}
    return stats, None


def correr_propio(cfg, env, usuarios, segundos, base):
    """Generador de respaldo: usuarios hilos con httpx, cada uno recorre las peticiones en orden hasta el plazo."""
    lat, cods, cerrojo = {}, {}, threading.Lock()
    fin = time.time() + segundos

    def hilo():
        with httpx.Client(base_url=base, timeout=15) as cli:
            while time.time() < fin:
                for p in cfg["peticiones"]:
                    h = {}
                    if p.get("tok_env") and env.get(p["tok_env"]):
                        h["Authorization"] = "Bearer " + env[p["tok_env"]]
                    kw = {"json": p["cuerpo"]} if p.get("cuerpo") is not None else {}
                    t0 = time.perf_counter()
                    try:
                        code = str(cli.request(p["metodo"], p["ruta"], headers=h, **kw).status_code)
                    except httpx.HTTPError:
                        code = "0"
                    ms = (time.perf_counter() - t0) * 1000
                    with cerrojo:
                        lat.setdefault(p["nombre"], []).append(ms)
                        cods.setdefault(p["nombre"], {})
                        cods[p["nombre"]][code] = cods[p["nombre"]].get(code, 0) + 1
                time.sleep(cfg["pausa_s"])

    hs = [threading.Thread(target=hilo, daemon=True) for _ in range(usuarios)]
    for h in hs:
        h.start()
    for h in hs:
        h.join(segundos + 30)
    return {k: {"n": len(v), "p95": round(p95(v), 1), "codigos": cods.get(k, {})} for k, v in lat.items()}


def calentar(cfg, env, base):
    """Dos pasadas sin medir (primera peticion fria, imports perezosos...) para que el p95 no dependa del arranque."""
    with httpx.Client(base_url=base, timeout=15) as cli:
        for _ in range(2):
            for p in cfg["peticiones"]:
                h = {"Authorization": "Bearer " + env[p["tok_env"]]} if p.get("tok_env") and env.get(p["tok_env"]) else {}
                kw = {"json": p["cuerpo"]} if p.get("cuerpo") is not None else {}
                try:
                    cli.request(p["metodo"], p["ruta"], headers=h, **kw)
                except httpx.HTTPError:
                    pass


def rafaga_login(obj, ruta, cuerpo_txt):
    """RAFAGA peticiones seguidas con credenciales malas. -> dict codigo->n"""
    login = obj.backend.get("login") or {}
    if cuerpo_txt:
        cuerpo = json.loads(cuerpo_txt)
    else:
        cuerpo = ca.cuerpo_login(login, "qa-no-existe", "clave-incorrecta-qa") if login else {"usuario": "qa-no-existe", "clave": "clave-incorrecta-qa"}
    cods = {}
    with httpx.Client(base_url=obj.base, timeout=10) as cli:
        for _ in range(RAFAGA):
            try:
                c = str(cli.post(ruta, json=cuerpo).status_code)
            except httpx.HTTPError:
                c = "0"
            cods[c] = cods.get(c, 0) + 1
    return cods


def main():
    ap = ca.parser_base("QA n3: carga ligera con locust (solo localhost)")
    ap.add_argument("--usuarios", type=int, help=f"Usuarios simultaneos (def. backend.carga.usuarios o 5; tope {MAX_USUARIOS})")
    ap.add_argument("--segundos", type=int, help=f"Duracion (def. backend.carga.segundos o 15; tope {MAX_SEGUNDOS})")
    ap.add_argument("--p95-ms", type=float, help="Objetivo de p95 por endpoint (def. backend.carga.p95_ms o 500)")
    ap.add_argument("--con-escritura", action="store_true", help="Incluir POST/PUT/PATCH con cuerpo (por defecto solo GET)")
    ap.add_argument("--rate-limit", nargs="?", const="__login__", metavar="RUTA", help="Rafaga de 40 logins con credenciales malas (RUTA o backend.login.ruta)")
    ap.add_argument("--rate-limit-cuerpo", help="JSON del cuerpo de la rafaga si no hay backend.login")
    ap.add_argument("--exigir-rate-limit", action="store_true", help="Sin 429 en la rafaga = FALLA (si no, solo aviso)")
    ap.add_argument("--motor", choices=("locust", "propio"), default="locust", help="locust (def.) o generador propio httpx+hilos")
    ap.add_argument("--pausa-s", type=float, default=0.2, help="Pausa de cada usuario entre vueltas (def. 0.2)")
    args = ap.parse_args()
    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)

    with ca.abrir_objetivo(args, NOMBRE, solo_local=True) as obj:
        inf = comun.Informe(NOMBRE, salida, objetivo=obj.base or "(backend sin arrancar)")
        inf.no_cubierto.append("API-22: fugas de conexiones y de memoria del servidor no se miden")
        if obj.error_arranque:
            ca.terminar_sin_backend(inf, obj)
        cb = obj.backend.get("carga") or {}
        usuarios = args.usuarios if args.usuarios is not None else int(cb.get("usuarios", 5))
        segundos = args.segundos if args.segundos is not None else int(cb.get("segundos", 15))
        objetivo = args.p95_ms if args.p95_ms is not None else float(cb.get("p95_ms", 500))
        if usuarios > MAX_USUARIOS:
            inf.notas.append(f"usuarios recortados de {usuarios} a {MAX_USUARIOS} (tope duro)")
            inf.aviso("API-22", f"se pidieron {usuarios} usuarios: recortado a {MAX_USUARIOS}")
            usuarios = MAX_USUARIOS
        if segundos > MAX_SEGUNDOS:
            inf.notas.append(f"duracion recortada de {segundos} s a {MAX_SEGUNDOS} s (tope duro)")
            inf.aviso("API-22", f"se pidieron {segundos} s: recortado a {MAX_SEGUNDOS}")
            segundos = MAX_SEGUNDOS
        usuarios, segundos = max(1, usuarios), max(2, segundos)
        ca.avisos_tokens(inf, obj)
        pets = peticiones(obj, args.con_escritura, inf)
        if not pets:
            inf.incompleto = True
            inf.no_cubierto.append("sin endpoints que cargar (declara backend.endpoints con GET o usa --con-escritura)")
            inf.terminar("nada que cargar")
        cfg = {"peticiones": pets, "pausa_s": args.pausa_s, "codigos": str(salida / "carga_codigos.json")}
        ruta_cfg = salida / "carga_config.json"
        ruta_cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
        env = {**os.environ, "QA_N3_CFG": str(ruta_cfg.resolve()), **obj.entorno_tokens()}
        calentar(cfg, env, obj.base)
        stats, err = (None, None)
        motor = args.motor
        if motor == "locust":
            stats, err = correr_locust(cfg, ruta_cfg, salida, env, usuarios, segundos, obj.base)
            if stats is None:
                inf.notas.append(f"locust no funciono ({err}); se uso el generador propio httpx+hilos, que mide lo mismo")
                motor = "propio"
        if stats is None:
            stats = correr_propio(cfg, env, usuarios, segundos, obj.base)
        rafaga = None
        if args.rate_limit or args.exigir_rate_limit:
            ruta_rl = args.rate_limit if args.rate_limit not in (None, "__login__") else (obj.backend.get("login") or {}).get("ruta")
            if not ruta_rl:
                inf.incompleto = True
                inf.no_cubierto.append("rate limit: no hay ruta (usa --rate-limit RUTA o backend.login.ruta)")
            else:
                rafaga = rafaga_login(obj, ruta_rl, args.rate_limit_cuerpo)
                inf.datos["rafaga_login"] = {"ruta": ruta_rl, "peticiones": RAFAGA, "codigos": rafaga}

    # ------------------------------------------------------------------ veredicto
    esperado = {p["nombre"]: p["espera"] for p in pets}
    total = fallos_t = limitadas = s5xx = 0
    por_ep = {}
    for nombre, s in sorted(stats.items()):
        cods = {int(k): v for k, v in s["codigos"].items()}
        n = sum(cods.values()) or s["n"]
        lim = cods.get(429, 0)
        malos = sum(v for c, v in cods.items() if c not in esperado.get(nombre, [200]) and c != 429)
        c5 = sum(v for c, v in cods.items() if c >= 500)
        total, fallos_t, limitadas, s5xx = total + n, fallos_t + malos, limitadas + lim, s5xx + c5
        por_ep[nombre] = {"peticiones": n, "p95_ms": s["p95"], "fallos": malos, "limitadas_429": lim, "5xx": c5, "codigos": cods}
        if n < 5:
            inf.aviso("API-21", f"{nombre}: solo {n} peticiones; el p95 no es fiable (sube --segundos o --usuarios)")
        if s["p95"] > 4 * objetivo:
            inf.fallo("API-21", f"{nombre}: p95 {s['p95']:.0f} ms, mas de 4x el objetivo de {objetivo:.0f} ms", endpoint=nombre)
        elif s["p95"] > objetivo:
            inf.aviso("API-21", f"{nombre}: p95 {s['p95']:.0f} ms supera el objetivo de {objetivo:.0f} ms", endpoint=nombre)
            inf.marcar("API-21", "OK")
        else:
            inf.marcar("API-21", "OK")
    inf.datos["carga"] = {"motor": motor, "usuarios": usuarios, "segundos": segundos, "p95_objetivo_ms": objetivo,
                          "peticiones_total": total, "endpoints": por_ep}
    if total == 0:
        inf.incompleto = True
        inf.notas.append("no se registro ninguna peticion")
    else:
        tasa = fallos_t / total
        inf.datos["carga"]["tasa_error"] = round(tasa, 4)
        if s5xx:
            inf.fallo("API-22", f"{s5xx} respuestas 5xx durante la carga")
        if tasa > 0.01:
            inf.fallo("API-22", f"tasa de error {tasa * 100:.1f} % ({fallos_t} de {total}), por encima del 1 %")
        if limitadas:
            inf.aviso("API-22", f"{limitadas} respuestas 429 (rate limit del propio servidor): la carga no es concluyente")
            inf.marcar("API-22", "INCOMPLETO")
        else:
            inf.marcar("API-22", "OK")
    if rafaga is not None:
        if rafaga.get("429"):
            inf.marcar("API-17", "OK")
        elif set(rafaga) == {"0"}:
            inf.marcar("API-17", "INCOMPLETO")
            inf.notas.append("rate limit: el servidor no respondio a la rafaga")
        else:
            msg = f"sin rate limit: {RAFAGA} intentos seguidos de login con credenciales malas y ninguno dio 429 (codigos {rafaga})"
            if rafaga.get("401") and (rafaga.get("403") or rafaga.get("423")):
                msg += ": hay un bloqueo tras los primeros intentos fallidos pero responde 403/423 en vez de 429"
            if args.exigir_rate_limit:
                inf.fallo("API-17", msg)
            else:
                inf.aviso("API-17", msg)
    inf.terminar(f"{usuarios} usuarios, {segundos} s, motor {motor}: {total} peticiones, {len(por_ep)} endpoints; "
                 f"{len(inf.fallos)} fallos, {len(inf.avisos)} avisos")


if __name__ == "__main__":
    main()
