# -*- coding: utf-8 -*-
"""QA n3 - endpoints: suite generica (pytest + httpx) sobre los endpoints declarados en qa.json.

  python endpoints.py --url http://127.0.0.1:8000 --proyecto <dir con qa.json> --salida <dir>
  python endpoints.py --proyecto <dir con qa.json> --salida <dir>        (arranca y apaga el backend)
  python endpoints.py --url URL --endpoints archivo.json --salida <dir>

Por endpoint y rol: respuesta esperada y nunca 5xx (API-02/07), sin token / token manipulado / basura (API-09), entradas
malas (API-11) y campos quitados (API-12), autorizacion por rol (API-10), doble envio (API-13), CORS (API-18) y, si la
herramienta arranco el servidor, secretos en su log (API-20). Codigos: 0 OK, 1 FALLA, 2 INCOMPLETO, 3 config invalida.
"""
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402
import comun_api as ca  # noqa: E402

NOMBRE = "endpoints"
SUITE = Path(__file__).resolve().parent / "suite_endpoints.py"
T_PYTEST = 900
RE_CLAVE_LOG = re.compile(r"(?i)\b(password|passwd|pwd|clave|contrase[ñn]a)\b[\"']?\s*[=:]\s*[\"']?(?!\[oculto\]|\*+|<|none\b|null\b)[^\s\"',}&]{3,}")
RE_BEARER_LOG = re.compile(r"(?i)\bbearer\s+(?!\[oculto\])[A-Za-z0-9._\-]{16,}")


def leer_hallazgos(ruta):
    out = []
    if Path(ruta).is_file():
        for linea in Path(ruta).read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(linea))
            except ValueError:
                pass
    return out


def volcar(inf, hallazgos):
    """Hallazgos de la suite -> Informe (ids, fallos, avisos, no cubierto, tiempos)."""
    tiempos, vistos = {}, set()
    for h in hallazgos:
        id_, res, que = h.get("id"), h.get("res"), h.get("que", "")
        extra = {k: v for k, v in h.items() if k in ("endpoint", "rol", "variante", "codigo")}
        if res == "tiempo":
            tiempos.setdefault(h["endpoint"], {})[h.get("rol", "")] = h["ms"]
        elif res == "ok":
            inf.marcar(id_, "OK")
        elif res == "falla":
            clave = (id_, que)
            if clave not in vistos:
                vistos.add(clave)
                inf.fallo(id_, que, **extra)
        elif res == "aviso":
            clave = (id_, que)
            if clave not in vistos:
                vistos.add(clave)
                inf.aviso(id_, que, **extra)
        elif res == "nocubierto":
            if que not in inf.no_cubierto:
                inf.no_cubierto.append(que)
            if id_ != "API-13":              # un doble envio no concluyente no invalida el resto
                inf.marcar(id_, "INCOMPLETO")
    inf.datos["tiempos_ms"] = tiempos
    return tiempos


def revisar_log(inf, obj):
    """API-20: tokens/claves usados en las pruebas o patrones de contrasena dentro del log del servidor."""
    log = obj.leer_log()
    if not obj.arrancado:
        inf.no_cubierto.append("logs (API-20): el servidor ya estaba arrancado; la herramienta no ve su salida (usa --proyecto)")
        return
    inf.marcar("API-20", "OK")
    lineas = log.splitlines()
    for etiqueta, valor in obj.secretos.items():
        if len(valor) >= 6:
            n = [i + 1 for i, l in enumerate(lineas) if valor in l]
            if n:
                inf.fallo("API-20", f"el log del servidor contiene el {etiqueta} (lineas {', '.join(map(str, n[:5]))}); el valor no se muestra")
    for i, l in enumerate(lineas, 1):
        if RE_CLAVE_LOG.search(l):
            inf.fallo("API-20", f"el log del servidor tiene algo con pinta de contrasena en la linea {i} (no se muestra)")
            break
    for i, l in enumerate(lineas, 1):
        if RE_BEARER_LOG.search(l):
            inf.fallo("API-20", f"el log del servidor tiene una cabecera Bearer con token en la linea {i} (no se muestra)")
            break
    inf.datos["log_lineas"] = len(lineas)


def main():
    ap = ca.parser_base("QA n3: suite generica de endpoints (pytest + httpx)")
    ap.add_argument("--permitir-remoto", action="store_true", help="Probar una URL no local (solo lectura: no se llama a endpoints que escriben)")
    ap.add_argument("--timeout", type=float, default=15, help="Segundos maximos por peticion (def. 15)")
    args = ap.parse_args()
    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)

    with ca.abrir_objetivo(args, NOMBRE, permitir_remoto=args.permitir_remoto) as obj:
        inf = comun.Informe(NOMBRE, salida, objetivo=obj.base or "(backend sin arrancar)")
        inf.no_cubierto += ["API-14 (BD temporal), API-15 (arquitectura), API-16 (inyecciones), API-24, API-25 y API-26: otras herramientas o a mano"]
        if obj.error_arranque:
            ca.terminar_sin_backend(inf, obj)
        if not obj.endpoints:
            inf.incompleto = True
            inf.no_cubierto.append("qa.json sin backend.endpoints: nada que probar")
            inf.terminar("sin endpoints declarados")
        if not obj.local:
            inf.notas.append("servidor NO local: solo lecturas; los endpoints que escriben no se llaman")
        if ca.avisos_tokens(inf, obj):
            inf.marcar("API-02", "INCOMPLETO")
        hall = salida / "endpoints_hallazgos.jsonl"
        hall.write_text("", encoding="utf-8")
        cfg = {"base": obj.base, "local": obj.local, "endpoints": obj.endpoints, "privadas": sorted(obj.privadas),
               "roles_cuentas": [r for r in obj.cuentas if r not in ca.ANONIMOS], "hallazgos": str(hall), "timeout": args.timeout}
        ruta_cfg = salida / "endpoints_config.json"
        ruta_cfg.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
        junit = salida / "endpoints_junit.xml"
        if junit.exists():
            junit.unlink()
        env = {**os.environ, "QA_N3_CFG": str(ruta_cfg), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", **obj.entorno_tokens()}
        cmd = [comun.python_n3(), "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--rootdir={salida.resolve()}",
               f"--junitxml={junit}", str(SUITE)]
        try:
            r = subprocess.run(cmd, cwd=str(salida.resolve()), env=env, capture_output=True, timeout=T_PYTEST)
            rc, cola = r.returncode, (r.stdout or b"").decode("utf-8", "replace")[-600:]
        except subprocess.TimeoutExpired:
            rc, cola = -1, f"pytest no acabo en {T_PYTEST} s"
        ca.matar_arbol(obj.proc)         # se apaga ya para que el log este completo
        revisar_log_obj = obj

    hallazgos = leer_hallazgos(hall)
    tiempos = volcar(inf, hallazgos)
    tot = {"tests": 0, "fallos": 0, "errores": 0, "saltados": 0}
    if junit.is_file():
        try:
            for ts in ET.parse(junit).getroot().iter("testsuite"):
                tot["tests"] += int(ts.get("tests", 0))
                tot["fallos"] += int(ts.get("failures", 0))
                tot["errores"] += int(ts.get("errors", 0))
                tot["saltados"] += int(ts.get("skipped", 0))
        except ET.ParseError:
            pass
    inf.datos["pytest"] = {**tot, "codigo": rc}
    if rc not in (0, 1) or tot["errores"]:
        inf.incompleto = True
        inf.notas.append(f"pytest termino con codigo {rc} y {tot['errores']} errores: {comun.limpiar(cola)}")
    elif rc == 1 and not inf.fallos:
        inf.incompleto = True
        inf.notas.append("pytest fallo sin hallazgos registrados (excepcion en la suite): " + comun.limpiar(cola))
    revisar_log(inf, revisar_log_obj)
    if tot["tests"] == 0 and not inf.fallos:
        inf.incompleto = True
    lentos = sorted(((max(v.values()), k) for k, v in tiempos.items()), reverse=True)[:3]
    inf.datos["mas_lentos_ms"] = [{"endpoint": k, "ms": ms} for ms, k in lentos]
    resumen = (f"{tot['tests']} pruebas ({tot['saltados']} saltadas) sobre {len(tiempos)} endpoints; "
               f"{len(inf.fallos)} fallos, {len(inf.avisos)} avisos")
    inf.terminar(resumen)


def obj_endpoints(hallazgos):
    return {h["endpoint"] for h in hallazgos if h.get("endpoint")}


if __name__ == "__main__":
    main()
