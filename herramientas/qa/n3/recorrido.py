# -*- coding: utf-8 -*-
"""QA n3 - recorrido completo por roles reutilizando ../qa_cliente.py (WEB-09 y RECORRIDO).

  python recorrido.py --proyecto DIR --salida SALIDA          # lee DIR/qa.json (bloque "web")
  python recorrido.py --carpeta DIR --rutas "/" --salida S    # web estatica
  python recorrido.py --url http://localhost:8000 --rol-estado admin=sesion_admin.json --rutas-privadas /admin

Ejecuta qa_cliente.py una vez como "anonimo" y una por rol con estado (storage_state de Playwright), cada
una en <salida>/recorrido_<rol>/. qa_cliente ENVIA formularios de verdad: se niega (codigo 3) si la URL no es
local salvo --permitir-remoto, y aun asi con --sin-formularios forzado.
Codigos: 0 OK, 1 FALLA, 2 INCOMPLETO, 3 config invalida o accion negada.
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402
import comun_web as cw  # noqa: E402

NOMBRE = "recorrido"
QA_CLIENTE = comun.QA / "qa_cliente.py"
ID_ENLACES = "WEB-09"
ID_GENERICO = "RECORRIDO"
CAT_ENLACES = {"enlace_roto", "enlace_externo_dudoso"}
# categorias de qa_cliente que son fallos de RED sobre un recurso; si el recurso es externo bajan a aviso
CAT_RED = {"recurso_falla", "recurso_4xx", "http_5xx", "error_consola", "enlace_roto", "imagen_rota"}
URL_RE = re.compile(r"https?://[^\s\"'<>)\]]+")
MAX_AVISOS_INFORME = 60


_matar_arbol = comun.sistema.matar_arbol


def es_fallo_externo(f, origen):
    """True si es un fallo de red cuyo recurso (todas las URL que cita) es de otro host."""
    if f.get("categoria") not in CAT_RED:
        return False
    el = f.get("elemento") or {}
    textos = [str(el.get("selector", "")), str(el.get("href", "")), str(el.get("texto", "")), str(f.get("ocurrio", ""))]
    urls = [u.rstrip(".,;") for t in textos for u in URL_RE.findall(t)]
    return bool(urls) and all(comun.es_externo(u, origen) for u in urls)


def lanzar_qa_cliente(url, rutas, salida, anchos, estado, rol, privadas, sin_formularios, tope_s, extra):
    """Devuelve (informe_dict | None, error | None, codigo)."""
    salida.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(QA_CLIENTE), "--url", url, "--rutas", ",".join(rutas), "--salida", str(salida),
           "--anchos", ",".join(map(str, anchos))] + extra
    if estado:
        cmd += ["--estado", str(estado)]
    if rol:
        cmd += ["--rol", rol]
    if privadas:
        cmd += ["--rutas-privadas", ",".join(privadas)]
    if sin_formularios:
        cmd.append("--sin-formularios")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    axe = comun.ruta_axe()
    if axe:
        env["QA_AXE_PATH"] = str(axe)
    t0 = time.time()
    try:
        proc = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", cwd=str(comun.QA))
    except Exception as e:
        return None, f"no se pudo lanzar qa_cliente.py: {e}", None
    ip = salida / "informe.json"
    ip.unlink(missing_ok=True)
    (salida / "informe_qa_cliente.md").unlink(missing_ok=True)
    listo = None
    while proc.poll() is None:
        time.sleep(1)
        if listo is None and ip.is_file() and (salida / "informe_qa_cliente.md").is_file():
            listo = time.time()
        if listo and time.time() - listo > 5:     # informe escrito pero el Chromium tarda en salir: se corta
            _matar_arbol(proc.pid)
            break
        if time.time() - t0 > tope_s:
            _matar_arbol(proc.pid)
            return None, f"qa_cliente.py superó el tope de {tope_s} s", None
    try:
        proc.communicate(timeout=10)
    except Exception:
        pass
    if not ip.is_file():
        return None, f"qa_cliente.py terminó (código {proc.returncode}) sin informe.json", proc.returncode
    try:
        d = json.loads(ip.read_text(encoding="utf-8"))
    except Exception as e:
        return None, f"informe.json ilegible: {e}", proc.returncode
    d["_duracion_s"] = round(time.time() - t0, 1)
    return d, None, proc.returncode


def leer_proyecto(proyecto):
    """(url|None, rutas, privadas, roles{rol: ruta_estado}, carpeta a servir) desde <proyecto>/qa.json. Lanza ValueError.
    15/12 (prueba en real): la carpeta es `web.carpeta` (relativa al proyecto), como en integracion.py; antes se servia
    SIEMPRE la raiz y, con la web en web/, el recorrido rastreaba los informes de QA del proyecto (2_versiones/pruebas/...)."""
    p = Path(proyecto)
    if not p.is_dir():
        raise ValueError(f"no existe el proyecto {proyecto}")
    qa = comun.leer_qa_json(p)
    if qa is None:
        raise ValueError(f"no hay qa.json en {proyecto}")
    web = qa.get("web")
    if not isinstance(web, dict):
        raise ValueError("qa.json no tiene bloque 'web'")
    rutas = [cw.normaliza_ruta(r) for r in (web.get("rutas") or ["/"])]
    privadas = [cw.normaliza_ruta(r) for r in (web.get("rutas_privadas") or [])]
    roles = {}
    for rol, cfg in (web.get("roles") or {}).items():
        est = cfg.get("estado") if isinstance(cfg, dict) else None
        roles[str(rol)] = (p / est) if est and not Path(est).is_absolute() else (Path(est) if est else None)
    carpeta = p / web["carpeta"] if web.get("carpeta") else p
    if not web.get("url") and not carpeta.is_dir():
        raise ValueError(f"no existe la carpeta web.carpeta del qa.json: {carpeta}")
    return web.get("url"), rutas, privadas, roles, carpeta


def main():
    ap = cw.parser_objetivo("Recorrido por roles con qa_cliente.py (WEB-09 y RECORRIDO)")
    ap.add_argument("--proyecto", help="Carpeta del proyecto con qa.json (bloque web)")
    ap.add_argument("--rutas-privadas", dest="rutas_privadas", default="", help="Rutas que no deben verse sin sesion")
    ap.add_argument("--rol-estado", action="append", default=[], metavar="ROL=ESTADO.json",
                    help="Rol con su storage_state de Playwright (repetible)")
    ap.add_argument("--anchos", default="390,768,1440")
    ap.add_argument("--sin-formularios", action="store_true", help="No enviar formularios")
    ap.add_argument("--permitir-remoto", action="store_true", help="Permite una URL no local (fuerza --sin-formularios)")
    ap.add_argument("--tope", type=int, default=900, help="Segundos maximos por pasada de qa_cliente (def. 900)")
    ap.add_argument("--max-acciones", type=int, default=300)
    ap.add_argument("--max-paginas", type=int, default=25)
    ap.add_argument("--max-enlaces", type=int, default=150)
    args = ap.parse_args()
    anchos = cw.anchos_de(args.anchos, (390, 768, 1440))
    if anchos is None:
        comun.config_invalida(NOMBRE, "--anchos invalido")

    url_cfg, rutas, privadas, roles = None, cw.rutas_de(args.rutas), [], {}
    carpeta_serv = args.carpeta
    if args.proyecto:
        if args.carpeta or args.url:
            comun.config_invalida(NOMBRE, "--proyecto no se combina con --carpeta ni --url")
        try:
            url_cfg, rutas, privadas, roles, carpeta_cfg = leer_proyecto(args.proyecto)
        except ValueError as e:
            comun.config_invalida(NOMBRE, str(e))
        if args.rutas != "/":
            rutas = cw.rutas_de(args.rutas)
        if url_cfg:
            args.url = url_cfg
        else:
            carpeta_serv = str(carpeta_cfg)
            args.carpeta = str(carpeta_cfg)
    privadas += [cw.normaliza_ruta(r) for r in cw.lista_csv(args.rutas_privadas)]
    for it in args.rol_estado:
        rol, _, est = it.partition("=")
        if not rol or not est:
            comun.config_invalida(NOMBRE, f"--rol-estado debe ser ROL=ARCHIVO (recibido {it!r})")
        roles[rol] = Path(est)
    # negativa a webs que no son locales: qa_cliente envia formularios de verdad
    if args.url and not comun.es_local(args.url):
        if not args.permitir_remoto:
            comun.config_invalida(NOMBRE, f"La URL {args.url} no es local: qa_cliente envia formularios de verdad. "
                                          "Usa --permitir-remoto (se fuerza --sin-formularios) si es tu entorno de pruebas.")
        args.sin_formularios = True
    if not QA_CLIENTE.is_file():
        comun.config_invalida(NOMBRE, f"no existe {QA_CLIENTE}")

    with cw.objetivo(args, NOMBRE) as base:
        inf = comun.Informe(NOMBRE, args.salida, base if args.url else f"carpeta {carpeta_serv}")
        inf.no_cubierto += [
            "Solo lo que qa_cliente.py recorre: enlaces, clics, formularios (si no se usa --sin-formularios) y rutas privadas; topes --max-*",
            "No se comprueba que la sesion siga activa si el sitio redirige a un login sin error (se ve solo que la ruta carga)",
            "Flujos de negocio concretos (eso lo cubren los flujos de qa.json en nivel 2)",
        ]
        if args.sin_formularios:
            inf.no_cubierto.append("Formularios: NO se han enviado (--sin-formularios)")
        inf.ids[ID_ENLACES] = "OK"
        inf.ids[ID_GENERICO] = "OK"
        pasadas = [("anonimo", None)] + sorted(roles.items())
        extra = ["--max-acciones", str(args.max_acciones), "--max-paginas", str(args.max_paginas),
                 "--max-enlaces", str(args.max_enlaces)]
        vistos = {}      # (categoria, pagina, selector) -> dict
        resumen_roles = {}
        t_total = time.time()
        for rol, estado in pasadas:
            if rol != "anonimo":
                if not estado or not Path(estado).is_file():
                    inf.incompleto = True
                    inf.marcar(ID_GENERICO, "INCOMPLETO")
                    inf.aviso(ID_GENERICO, f"Rol {rol}: falta el archivo de estado ({estado}); no se ha recorrido con ese rol", rol=rol)
                    inf.no_cubierto.append(f"Rol {rol}: sin archivo de estado, no recorrido")
                    resumen_roles[rol] = {"resultado": "INCOMPLETO", "motivo": "sin archivo de estado"}
                    continue
            rutas_pasada = rutas if rol == "anonimo" else list(dict.fromkeys(rutas + privadas))
            d, err, cod = lanzar_qa_cliente(base, rutas_pasada, inf.salida / f"recorrido_{rol}", anchos,
                                            estado, None if rol == "anonimo" else rol, privadas,
                                            args.sin_formularios, args.tope, extra)
            if d is None:
                inf.incompleto = True
                inf.marcar(ID_GENERICO, "INCOMPLETO")
                inf.aviso(ID_GENERICO, f"Rol {rol}: {err}", rol=rol)
                resumen_roles[rol] = {"resultado": "INCOMPLETO", "motivo": err}
                continue
            lims = d.get("limitaciones", [])
            interno = any("error interno" in x for x in lims)
            if interno:
                inf.incompleto = True
                inf.marcar(ID_GENERICO, "INCOMPLETO")
            for x in dict.fromkeys(lims):
                inf.notas.append(f"[{rol}] {x}")
            # el rol con sesion tiene que llegar a sus rutas
            if rol != "anonimo":
                rastreadas = {urlparse(u).path.rstrip("/") or "/" for u in d.get("paginas_rastreadas", [])}
                for r in rutas_pasada:
                    if (urlparse(r).path.rstrip("/") or "/") not in rastreadas:
                        inf.fallo(ID_GENERICO, f"Rol {rol}: no llega a la ruta {r} (no carga o se corta el recorrido)",
                                  rol=rol, ruta=r)
            n_f = n_a = 0
            for tipo, lista in (("fallo", d.get("fallos", [])), ("aviso", d.get("avisos", []))):
                for f in lista:
                    cat = f.get("categoria", "")
                    ident = ID_ENLACES if cat in CAT_ENLACES else ID_GENERICO
                    el = f.get("elemento") or {}
                    clave = (cat, f.get("pagina"), el.get("selector"), tipo)
                    if clave in vistos:
                        if rol not in vistos[clave]["roles"]:
                            vistos[clave]["roles"].append(rol)
                        continue
                    externo = tipo == "fallo" and es_fallo_externo(f, base)
                    nivel = "fallo" if (tipo == "fallo" and not externo) else "aviso"
                    txt = (f"[{rol}] {cat} en {f.get('pagina')}: {el.get('selector', '')} - {f.get('ocurrio', '')}"
                           + (" (recurso EXTERNO: solo aviso)" if externo else ""))
                    reg = {"roles": [rol]}
                    vistos[clave] = reg
                    cap = f.get("captura")
                    extra_d = dict(categoria=cat, pagina=f.get("pagina"), gravedad=f.get("gravedad"),
                                   captura=(f"recorrido_{rol}/{cap}" if cap else None))
                    if nivel == "fallo":
                        inf.fallo(ident, txt[:500], **extra_d)
                        n_f += 1
                    else:
                        if len(inf.avisos) < MAX_AVISOS_INFORME:
                            inf.aviso(ident, txt[:500], **extra_d)
                        n_a += 1
            resumen_roles[rol] = {"resultado": "INCOMPLETO" if interno else ("FALLA" if n_f else "OK"),
                                  "codigo_qa_cliente": cod, "fallos": n_f, "avisos": n_a,
                                  "acciones": (d.get("resumen") or {}).get("acciones"),
                                  "paginas": len(d.get("paginas_rastreadas", [])), "duracion_s": d.get("_duracion_s"),
                                  "informe": f"recorrido_{rol}/informe_qa_cliente.md"}
        inf.datos["roles"] = resumen_roles
        inf.datos["rutas"] = rutas
        inf.datos["rutas_privadas"] = privadas
        inf.datos["anchos"] = anchos
        inf.terminar(f"{len(pasadas)} pasada(s) ({', '.join(r for r, _ in pasadas)}), {len(inf.fallos)} fallos, "
                     f"{len(inf.avisos)} avisos, {round(time.time() - t_total)} s")


if __name__ == "__main__":
    main()
