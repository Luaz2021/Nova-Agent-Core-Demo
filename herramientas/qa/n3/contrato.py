# -*- coding: utf-8 -*-
"""QA n3 - contrato: Schemathesis 4.x contra el OpenAPI del backend (API-06, API-08, API-09, API-11).

  python contrato.py --url http://127.0.0.1:8000 --salida <dir>
  python contrato.py --proyecto <dir con qa.json> --salida <dir>      (arranca y apaga el backend)

Sin OpenAPI (404 o no JSON): NO APLICA en API-06/08/11 e INCOMPLETO ("sin OpenAPI: usar endpoints.py").
Solo URLs locales salvo --permitir-remoto; contra remoto nunca se envian metodos que escriben.
Codigos: 0 OK, 1 FALLA, 2 INCOMPLETO, 3 config invalida.
"""
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402
import comun_api as ca  # noqa: E402

NOMBRE = "contrato"
T_TOTAL = 900
# codigo de Schemathesis -> (check, [(id lista, FALLA|aviso)])
CLASES = {
    "ST101": ("not_a_server_error", [("API-08", "FALLA"), ("API-11", "FALLA")]),
    "ST102": ("not_a_server_error", [("API-08", "FALLA"), ("API-11", "FALLA")]),
    "ST121": ("not_a_server_error", [("API-08", "FALLA"), ("API-11", "FALLA")]),
    "ST103": ("status_code_conformance", [("API-08", "FALLA")]),
    "ST104": ("content_type_conformance", [("API-06", "FALLA")]),
    "ST105": ("content_type_conformance", [("API-06", "FALLA")]),
    "ST109": ("content_type_conformance", [("API-06", "FALLA")]),
    "ST110": ("content_type_conformance", [("API-06", "FALLA")]),
    "ST108": ("response_schema_conformance", [("API-06", "FALLA")]),
    "ST201": ("negative_data_rejection", [("API-11", "FALLA")]),
    "ST202": ("positive_data_acceptance", [("API-11", "aviso")]),
    "ST401": ("ignored_auth", [("API-09", "FALLA")]),
    "ST402": ("object_level_authorization", [("API-10", "FALLA")]),
}
RE_ST = re.compile(r"-\s+(ST\d{3})\s+(.+)")


def sin_openapi(inf, motivo):
    for i in ("API-06", "API-08", "API-11"):
        inf.marcar(i, "NO APLICA")
    inf.incompleto = True
    inf.notas.append(f"sin OpenAPI: usar endpoints.py ({motivo})")
    inf.no_cubierto.append("contrato (API-06/08/11): el servidor no publica un OpenAPI utilizable; cubre endpoints.py")
    inf.terminar("sin OpenAPI: nada que contrastar")


def traer_esquema(url, remoto=False):
    """(dict|None, motivo)."""
    try:
        r = httpx.get(url, timeout=15, follow_redirects=True)
    except httpx.HTTPError as e:
        return None, f"no responde ({e.__class__.__name__})"
    if r.status_code != 200:
        return None, f"{r.status_code} en {url.split('/', 3)[-1]}"
    try:
        d = r.json()
    except ValueError:
        return None, "la respuesta no es JSON"
    if not isinstance(d, dict) or not ("openapi" in d or "swagger" in d) or not isinstance(d.get("paths"), dict):
        return None, "el JSON no es un esquema OpenAPI"
    return d, ""


def declara_seguridad(esq):
    if (esq.get("components") or {}).get("securitySchemes") or esq.get("securityDefinitions"):
        return True
    return any(isinstance(op, dict) and op.get("security") for p in esq["paths"].values() if isinstance(p, dict) for op in p.values())


def parsear_junit(ruta):
    """[(operacion, [codigos], texto)] por cada fallo/error de Schemathesis."""
    out = []
    for tc in ET.parse(ruta).getroot().iter("testcase"):
        for tag in ("failure", "error"):
            for f in tc.findall(tag):
                texto = (f.text or "")
                codigos = [c.strip() for c in (f.get("message") or "").split(",") if re.match(r"ST\d{3}$", c.strip())]
                if not codigos:
                    codigos = [m.group(1) for m in RE_ST.finditer(texto)]
                out.append((tc.get("name", "?"), codigos or [f.get("type") or tag], texto, tag))
    return out


def curl_de(texto):
    m = re.search(r"Reproduce with:\s*\n+\s*(curl .+)", texto)
    c = m.group(1).strip() if m else ""
    c = comun.limpiar(c)
    return c if len(c) <= 320 else c[:300] + "...[recortado]"


def titulo_de(texto, codigo):
    for m in RE_ST.finditer(texto):
        if m.group(1) == codigo:
            return m.group(2).strip()
    return codigo


def main():
    ap = ca.parser_base("QA n3: contrato OpenAPI con Schemathesis")
    ap.add_argument("--openapi", help="Ruta del esquema (def. backend.openapi de qa.json o /openapi.json)")
    ap.add_argument("--max-ejemplos", type=int, default=30, help="Casos por operacion (def. 30)")
    ap.add_argument("--seed", type=int, default=12345, help="Semilla fija (def. 12345)")
    ap.add_argument("--rol-auth", help="Rol cuyo token se manda a Schemathesis (def. admin si hay, si no el primero con token)")
    ap.add_argument("--timeout-peticion", type=float, default=10, help="Segundos por peticion (def. 10)")
    ap.add_argument("--permitir-remoto", action="store_true", help="Probar una URL no local (solo metodos de lectura)")
    args = ap.parse_args()
    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)

    with ca.abrir_objetivo(args, NOMBRE, permitir_remoto=args.permitir_remoto, config_opcional=True) as obj:
        inf = comun.Informe(NOMBRE, salida, objetivo=obj.base or "(backend sin arrancar)")
        inf.no_cubierto.append("negative_data_rejection/positive_data_acceptance solo valen lo que valga el esquema declarado")
        if obj.error_arranque:
            ca.terminar_sin_backend(inf, obj)
        ruta = args.openapi or obj.backend.get("openapi") or "/openapi.json"
        url_esq = obj.base + (ruta if ruta.startswith("/") else "/" + ruta)
        esq, motivo = traer_esquema(url_esq)
        if esq is None:
            sin_openapi(inf, motivo)
        remoto = not obj.local
        if remoto:
            inf.notas.append("servidor NO local: se excluyen los metodos que escriben (POST/PUT/PATCH/DELETE)")
        rol = args.rol_auth if args.rol_auth in obj.tokens else None
        if rol is None:
            toks = [r for r in obj.roles() if obj.tokens.get(r)]
            rol = "admin" if "admin" in toks else (toks[0] if toks else None)
        seguridad = declara_seguridad(esq)
        informe_dir = salida / "contrato_schemathesis"
        informe_dir.mkdir(exist_ok=True)
        for viejo in informe_dir.glob("*.xml"):
            viejo.unlink()
        cmd = [comun.python_n3(), "-m", "schemathesis.cli", "run", url_esq, "--url", obj.base,
               "--checks", "all", "--max-examples", str(args.max_ejemplos), "--seed", str(args.seed), "--workers", "1",
               "--request-timeout", str(args.timeout_peticion), "--no-color", "--generation-database", "none",
               "--suppress-health-check", "all", "--report", "junit", "--report-dir", str(informe_dir)]
        if remoto:
            cmd += ["--exclude-method-regex", "^(POST|PUT|PATCH|DELETE)$"]
        if rol:
            cmd += ["-H", f"Authorization: Bearer {obj.tokens[rol]}"]
        elif seguridad:
            inf.no_cubierto.append("el esquema declara seguridad pero no hay token de ningun rol: ignored_auth no es fiable")
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1"}
        try:
            r = subprocess.run(cmd, cwd=str(salida.resolve()), env=env, capture_output=True, timeout=T_TOTAL)
            rc, cola = r.returncode, (r.stdout or b"").decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            rc, cola = -1, f"schemathesis no acabo en {T_TOTAL} s"

    xmls = sorted(informe_dir.glob("*.xml"))
    if not xmls:
        inf.incompleto = True
        inf.notas.append(f"schemathesis no dejo informe JUnit (codigo {rc}): " + comun.limpiar(cola[-400:]))
        inf.terminar("schemathesis no produjo resultados")
    try:
        casos = parsear_junit(xmls[-1])
    except ET.ParseError:
        inf.incompleto = True
        inf.notas.append("el informe JUnit de schemathesis no se puede leer")
        inf.terminar("informe ilegible")
    n_ops = len(ET.parse(xmls[-1]).getroot().findall(".//testcase"))
    vistos = set()
    for op, codigos, texto, tag in casos:
        for c in codigos:
            if (op, c) in vistos:
                continue
            vistos.add((op, c))
            check, ids = CLASES.get(c, (None, []))
            titulo = titulo_de(texto, c)
            ej = curl_de(texto)
            msg = f"{op}: {titulo} [{check or c}]" + (f". Reproducir: {ej}" if ej else "")
            if tag == "error" and not check:
                inf.incompleto = True
                inf.notas.append(f"{op}: error de schemathesis ({c})")
                continue
            if not ids:
                inf.aviso("API-08" if c.startswith("ST1") else "API-11", msg, operacion=op, check=check or c)
            for id_, sev in ids:
                if sev == "FALLA":
                    inf.fallo(id_, msg, operacion=op, check=check)
                else:
                    inf.aviso(id_, msg, operacion=op, check=check)
    for i in ("API-06", "API-08", "API-11"):
        inf.marcar(i, "OK")
    if seguridad and rol:
        inf.marcar("API-09", "OK")
    elif not seguridad:
        inf.no_cubierto.append("API-09 (ignored_auth): el esquema no declara esquemas de seguridad; lo cubre endpoints.py")
    if rc not in (0, 1):
        inf.incompleto = True
        inf.notas.append(f"schemathesis termino con codigo {rc}: " + comun.limpiar(cola[-300:]))
    inf.datos["schemathesis"] = {"operaciones": n_ops, "max_ejemplos": args.max_ejemplos, "seed": args.seed, "rol_auth": rol,
                                 "codigo": rc, "informe_junit": str(xmls[-1])}
    inf.terminar(f"{n_ops} operaciones, {args.max_ejemplos} ejemplos cada una, semilla {args.seed}; "
                 f"{len(inf.fallos)} fallos, {len(inf.avisos)} avisos")


if __name__ == "__main__":
    main()
