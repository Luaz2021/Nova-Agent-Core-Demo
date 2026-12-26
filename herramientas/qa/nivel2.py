"""14/12 (QA en niveles, fase 2): QA NIVEL 2 = comprobar una PARTE del proyecto ("por partes"), al cerrarla.

Uso (normalmente via qa.py):
  python qa.py nivel2 --proyecto <ruta> [--parte <nombre>] [--json] [--sin-flujos]
Salida: 1a linea `QA NIVEL 2: OK|FALLA|INCOMPLETO` y una linea por parte. Codigos: 0 OK, 1 FALLA, 2 INCOMPLETO,
3 configuracion invalida (sin qa.json, sin `partes`, parte inexistente, secretos en el qa.json...),
4 EN CURSO (ya hay otra pasada de nivel 2 viva en ese proyecto: no se lanza una segunda; imprime
`QA NIVEL 2: EN CURSO (otra pasada desde HH:MM, partes ...)`).

Marcador de "en curso" (15/12, fase A6: Nova lo lanza en segundo plano): mientras corre se escribe
`.qa_sello_n2.en_curso.json` junto al sello (proyecto, pid, hora, ts, partes) y se quita al acabar (finally, tambien con
excepcion). Empieza por `.qa_sello` a proposito: el candado de sellos (nova_qa_candado.es_sello) impide que Nova lo escriba
o lo borre a mano. Esta vivo si el pid existe y la marca tiene menos de MAX_HORAS_EN_CURSO horas; uno muerto o caducado se
ignora y la siguiente pasada lo pisa.
  python qa.py nivel2 --proyecto <ruta> --estado   -> no ejecuta nada: `QA NIVEL 2: EN CURSO desde HH:MM (partes: a, b)`
  (codigo 4) o, si no hay pasada viva, el ultimo resultado de cada parte segun el sello (0 OK, 1 FALLA, 2 INCOMPLETO/SIN SELLO).

Por cada parte de `qa.json` ("partes": [{nombre, tipo: capa|servicio|pantalla, carpetas, flujos?, listas?}]):
  a) CONEXIONES: llamadas del front (declaradas en `llamadas` + detectadas en el codigo) contra el contrato de la API
     (OpenAPI en archivo / servido por el backend / app FastAPI importada / `backend.endpoints`); campos de la respuesta
     (esquema y, si el backend arranca, respuesta real por rol); capas e imports (`.importlinter`, con el comprobador de
     construccion/revisor_construccion.py).
  b) FLUJOS cortos por rol: `tipo: flet` -> humo_flet.py --flujo; `tipo: web` -> flujo_web.py (Playwright).
  c) PUNTOS DE NIVEL 2 de las listas (listas/*.md) en una tabla; los PENDIENTE no cambian el resultado.
Deja `INFORME_QA_N2_<parte>_<fecha>.md/.json` y el sello `.qa_sello_n2.json` (por parte) en la carpeta de QA del proyecto.
Formato de qa.json: QA_JSON.md, seccion "Nivel 2".

API para el hook (importar SIN efectos secundarios, sin subprocesos): ruta_sello_n2, leer_partes, partes_de_archivos,
partes_sin_sello, n2_en_curso (marcador vivo de este proyecto o None). Solo libreria estandar.
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
NOMBRE_SELLO_N2 = ".qa_sello_n2.json"
NOMBRE_EN_CURSO_N2 = ".qa_sello_n2.en_curso.json"
MAX_HORAS_EN_CURSO = 3
TIPOS_PARTE = ("capa", "servicio", "pantalla")
METODOS = ("GET", "POST", "PUT", "PATCH", "DELETE")
VERBOS_FLET = ("rellenar", "clic", "espera_texto")
VERBOS_WEB = ("ir", "rellenar", "clic", "espera_texto", "espera_url")
EXT_CODIGO_LLAMADAS = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs"}
MAX_ARCHIVOS_PARTE = 4000
MAX_ERRORES_CONSOLA = 15
T_FLUJO_WEB = 150
ORDEN = {"OK": 0, "INCOMPLETO": 1, "FALLA": 2}

_QA = None
_N3 = None
_REV = None


class ErrorConfig(Exception):
    """Configuracion invalida (sin qa.json, sin partes, parte inexistente, secretos...). Sale con codigo 3."""


class EnCurso(Exception):
    """Ya hay otra pasada de nivel 2 viva en el proyecto. Sale con codigo 4."""

    def __init__(self, marca: dict):
        super().__init__("QA nivel 2 en curso")
        self.marca = marca


# ------------------------------------------------------------------------------------------------ modulos hermanos
def _cargar(nombre: str, ruta: Path):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod  # los @dataclass del modulo cargado necesitan encontrarse en sys.modules
    spec.loader.exec_module(mod)
    return mod


def _qa():
    global _QA
    if _QA is None:
        _QA = _cargar("nova_qa_n2", AQUI / "qa.py")
    return _QA


def _n3():
    global _N3
    if _N3 is None:
        _N3 = _cargar("nova_nivel3_n2", AQUI / "nivel3.py")
    return _N3


def _revisor():
    """revisor_construccion.py (comprobador de capas). Se importa por ruta; no se reescribe."""
    global _REV
    if _REV is None:
        ruta = AQUI.parent / "construccion" / "revisor_construccion.py"
        if not ruta.is_file():
            raise FileNotFoundError(str(ruta))
        _REV = _cargar("nova_revisor_construccion_n2", ruta)
    return _REV


# ------------------------------------------------------------------------------------------------ partes (API del hook)
def _rel_posix(raiz, ruta) -> str:
    return os.path.relpath(os.path.realpath(str(ruta)), os.path.realpath(str(raiz))).replace("\\", "/")


def _carpeta_norm(c) -> str:
    c = str(c).replace("\\", "/").strip().strip("/")
    return "." if c in ("", ".") else c


def _en_carpetas(rel: str, carpetas: list[str]) -> bool:
    for c in carpetas:
        if c == "." or rel == c or rel.startswith(c + "/"):
            return True
    return False


def normalizar_partes(qa) -> list[dict]:
    """Partes de un qa.json ya cargado, normalizadas y sin lanzar (las invalidas se saltan; validar_n2 las reporta)."""
    out = []
    partes = qa.get("partes") if isinstance(qa, dict) else None
    for p in partes if isinstance(partes, list) else []:
        if not isinstance(p, dict) or not isinstance(p.get("nombre"), str) or not p["nombre"].strip():
            continue
        carpetas = [_carpeta_norm(c) for c in p.get("carpetas") or [] if isinstance(c, str)]
        flujos = [str(x) for x in p.get("flujos") or [] if isinstance(x, str)]
        listas = p.get("listas")
        out.append({"nombre": p["nombre"].strip(), "tipo": p.get("tipo") if p.get("tipo") in TIPOS_PARTE else "capa",
                    "carpetas": carpetas, "flujos": flujos,
                    "listas": [str(x) for x in listas if isinstance(x, str)] if isinstance(listas, list) else None})
    return out


def _qa_de_raiz(raiz):
    """(qa dict, ruta) o (None, None). No lanza."""
    try:
        ruta = _qa().buscar_qa_json(raiz)
        if not ruta:
            return None, None
        d = json.loads(Path(ruta).read_text(encoding="utf-8-sig"))
        return (d, ruta) if isinstance(d, dict) else (None, None)
    except Exception:
        return None, None


def ruta_sello_n2(raiz) -> Path:
    return _qa().carpeta_qa(raiz) / NOMBRE_SELLO_N2


def ruta_en_curso_n2(raiz) -> Path:
    return _qa().carpeta_qa(raiz) / NOMBRE_EN_CURSO_N2


def _pid_vivo(pid) -> bool:
    """True si el proceso existe. Sin efectos: en Windows NO se usa os.kill(pid, 0) (mata el proceso)."""
    try:
        pid = int(pid)
        if pid <= 0:
            return False
        if os.name == "nt":
            import ctypes
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenProcess.restype = ctypes.c_void_p
            k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
            k32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
            k32.CloseHandle.argtypes = [ctypes.c_void_p]
            h = k32.OpenProcess(0x1000, 0, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return False
            try:
                codigo = ctypes.c_uint32(0)
                if not k32.GetExitCodeProcess(h, ctypes.byref(codigo)):
                    return False
                return codigo.value == 259  # STILL_ACTIVE
            finally:
                k32.CloseHandle(h)
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True  # existe pero es de otro usuario
    except Exception:
        return False


def n2_en_curso(raiz) -> dict | None:
    """Marcador de una pasada de nivel 2 VIVA en este proyecto, o None. Sin efectos (no borra marcadores muertos)."""
    try:
        d = json.loads(ruta_en_curso_n2(raiz).read_text(encoding="utf-8-sig"))
        if not isinstance(d, dict):
            return None
        base = os.path.normcase(os.path.realpath(str(raiz)))
        if os.path.normcase(os.path.realpath(str(d.get("proyecto", "")))) != base:
            return None
        edad = time.time() - float(d.get("ts"))
        if edad >= MAX_HORAS_EN_CURSO * 3600:
            return None
        return d if _pid_vivo(d.get("pid")) else None
    except Exception:
        return None


def _escribir_en_curso(raiz, carpeta: Path, partes: list[str]) -> Path:
    ahora = time.time()
    ruta = carpeta / NOMBRE_EN_CURSO_N2
    tmp = ruta.with_name(NOMBRE_EN_CURSO_N2 + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps({"proyecto": str(raiz), "pid": os.getpid(), "hora": datetime.fromtimestamp(ahora).isoformat(timespec="seconds"),
                               "ts": ahora, "partes": partes}, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, ruta)
    return ruta


def _hhmm(marca: dict) -> str:
    try:
        return datetime.fromtimestamp(float(marca["ts"])).strftime("%H:%M")
    except (KeyError, TypeError, ValueError, OSError):
        return str(marca.get("hora", "?"))[11:16] or "?"


def leer_partes(raiz) -> list[dict]:
    """Partes declaradas en el qa.json del proyecto, normalizadas. [] si no hay qa.json o no declara partes."""
    qa, _ = _qa_de_raiz(raiz)
    return normalizar_partes(qa) if qa else []


def partes_de_archivos(raiz, archivos_abs: list[str]) -> dict[str, list[str]]:
    """{parte: [archivos]}: un archivo en varias partes cuenta en todas; fuera de toda parte no aparece."""
    res: dict[str, list[str]] = {}
    partes = leer_partes(raiz)
    for a in archivos_abs or []:
        try:
            rel = _rel_posix(raiz, a)
        except (OSError, ValueError):
            continue
        if rel.startswith(".."):
            continue
        for p in partes:
            if _en_carpetas(rel, p["carpetas"]):
                res.setdefault(p["nombre"], []).append(a)
    return res


def _leer_sello_n2(raiz) -> dict | None:
    try:
        d = json.loads(ruta_sello_n2(raiz).read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _sha1(p) -> str:
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def _sello_cubre_parte(raiz, sello: dict | None, parte: str, archivos_abs: list[str]) -> tuple[bool, str]:
    """Mismo criterio que qa.sello_cubre, con el sello de nivel 2 de ESA parte."""
    if not sello:
        return False, "sin sello de nivel 2"
    base = os.path.normcase(os.path.realpath(str(raiz)))
    if os.path.normcase(os.path.realpath(str(sello.get("proyecto", "")))) != base:
        return False, "el sello de nivel 2 es de otro proyecto"
    e = (sello.get("partes") or {}).get(parte)
    if not isinstance(e, dict):
        return False, "sin sello de nivel 2 de esta parte"
    if e.get("resultado") != "OK":
        return False, f"el ultimo QA nivel 2 dio {e.get('resultado', '?')}"
    try:
        ts = float(e.get("ts"))
    except (TypeError, ValueError):
        return False, "sello de nivel 2 sin hora"
    en_sello = {os.path.normcase(str(k).replace("/", os.sep)): v for k, v in (e.get("archivos") or {}).items()}
    for a in archivos_abs:
        try:
            if not os.path.isfile(a):
                continue  # borrado o movido: nada que probar
            rel = os.path.relpath(os.path.realpath(a), base)
            if en_sello.get(os.path.normcase(rel)) and en_sello[os.path.normcase(rel)] == _sha1(a):
                continue
            if os.path.getmtime(a) <= ts:
                continue
            return False, f"{Path(a).name} cambio despues del ultimo QA nivel 2"
        except OSError:
            return False, "no se pudo comprobar " + Path(a).name
    return True, "sello OK"


def partes_sin_sello(raiz, archivos_abs: list[str]) -> list[tuple[str, str]]:
    """[(parte, motivo corto)] por cada parte tocada sin sello de nivel 2 OK que cubra esos archivos."""
    archivos = [a for a in archivos_abs or [] if a]
    if not archivos:
        return []
    partes = leer_partes(raiz)
    if not partes:
        ext = _qa().EXT_LINT
        if any(Path(a).suffix.lower() in ext and os.path.isfile(a) for a in archivos):
            return [("(sin partes)", "qa.json no declara partes de nivel 2")]
        return []
    por_parte = partes_de_archivos(raiz, archivos)
    sello = _leer_sello_n2(raiz)
    res = []
    for p in partes:  # en el orden en que el qa.json declara las partes
        arch = por_parte.get(p["nombre"])
        if not arch:
            continue
        ok, motivo = _sello_cubre_parte(raiz, sello, p["nombre"], arch)
        if not ok:
            res.append((p["nombre"], motivo))
    return res


# ------------------------------------------------------------------------------------------------ validacion del qa.json
def validar_n2(raiz, qa) -> list[str]:
    """Errores de configuracion de nivel 2 (estructura y secretos). Nunca incluye un valor sospechoso."""
    q = _qa()
    errores = list(q.validar_qa(qa))
    partes = qa.get("partes")
    if not isinstance(partes, list) or not partes:
        errores.append('qa.json no declara "partes" (lista de {nombre, tipo, carpetas}); ver QA_JSON.md, seccion Nivel 2')
        partes = []
    nombres = set()
    flujos_decl = qa.get("flujos") if isinstance(qa.get("flujos"), list) else []
    nombres_flujo = {f.get("nombre") for f in flujos_decl if isinstance(f, dict)}
    for i, p in enumerate(partes):
        et = f"partes[{i}]"
        if not isinstance(p, dict):
            errores.append(f"{et}: debe ser un objeto")
            continue
        n = p.get("nombre")
        if not isinstance(n, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", n or ""):
            errores.append(f"{et}.nombre: obligatorio (letras, numeros, _ . -)")
        elif n in nombres:
            errores.append(f"{et}.nombre: repetido ({n})")
        else:
            nombres.add(n)
        if p.get("tipo") not in TIPOS_PARTE:
            errores.append(f"{et}.tipo: debe ser uno de {', '.join(TIPOS_PARTE)}")
        cs = p.get("carpetas")
        if not isinstance(cs, list) or not cs or not all(isinstance(c, str) and c.strip() for c in cs):
            errores.append(f"{et}.carpetas: lista no vacia de carpetas relativas a la raiz")
        else:
            for c in cs:
                cn = c.replace("\\", "/")
                if os.path.isabs(c) or cn.startswith("/") or re.match(r"^[A-Za-z]:", c) or ".." in cn.split("/"):
                    errores.append(f"{et}.carpetas: '{c}' debe ser relativa a la raiz y sin '..'")
        for campo in ("flujos", "listas"):
            v = p.get(campo)
            if v is not None and not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
                errores.append(f"{et}.{campo}: debe ser una lista de nombres")
        for fl in p.get("flujos") or []:
            if isinstance(fl, str) and fl not in nombres_flujo:
                errores.append(f"{et}.flujos: el flujo '{fl}' no esta definido en \"flujos\"")
        if isinstance(p.get("listas"), list):
            with contextlib.suppress(Exception):
                carpeta = _n3().carpeta_listas()
                for ln in p["listas"]:
                    if not (carpeta / f"{ln}.md").is_file():
                        errores.append(f"{et}.listas: la lista '{ln}' no existe ({carpeta / (ln + '.md')})")
    c = qa.get("contrato")
    if c is not None:
        if not isinstance(c, dict):
            errores.append('contrato: debe ser un objeto {openapi, openapi_url, app}')
        else:
            if c.get("openapi") is not None:
                if not isinstance(c["openapi"], str):
                    errores.append("contrato.openapi: debe ser una ruta de archivo o null")
                elif not (Path(raiz) / c["openapi"]).is_file() and not Path(c["openapi"]).is_file():
                    errores.append(f"contrato.openapi: no existe el archivo {c['openapi']}")
            if c.get("openapi_url") is not None and not (isinstance(c["openapi_url"], str) and c["openapi_url"].startswith("/")):
                errores.append("contrato.openapi_url: debe empezar por /")
            if c.get("app") is not None and not (isinstance(c["app"], str) and re.fullmatch(r"[\w.]+:[\w.]+", c["app"])):
                errores.append("contrato.app: formato paquete.modulo:app")
    ll = qa.get("llamadas")
    if ll is not None and not isinstance(ll, list):
        errores.append("llamadas: debe ser una lista")
        ll = []
    for i, x in enumerate(ll or []):
        et = f"llamadas[{i}]"
        if not isinstance(x, dict):
            errores.append(f"{et}: debe ser un objeto")
            continue
        if str(x.get("metodo", "")).upper() not in METODOS:
            errores.append(f"{et}.metodo: uno de {', '.join(METODOS)}")
        if not (isinstance(x.get("ruta"), str) and x["ruta"].startswith("/")):
            errores.append(f"{et}.ruta: debe empezar por /")
        if x.get("campos") is not None and not (isinstance(x["campos"], list) and all(isinstance(c, str) for c in x["campos"])):
            errores.append(f"{et}.campos: lista de nombres de campo")
        if x.get("parte") is not None and x["parte"] not in nombres:
            errores.append(f"{et}.parte: '{x['parte']}' no es una parte declarada")
    nomf = set()
    for i, f in enumerate(flujos_decl):
        et = f"flujos[{i}]"
        if not isinstance(f, dict):
            errores.append(f"{et}: debe ser un objeto")
            continue
        if not isinstance(f.get("nombre"), str) or not f.get("nombre"):
            errores.append(f"{et}.nombre: obligatorio")
        elif f["nombre"] in nomf:
            errores.append(f"{et}.nombre: repetido ({f['nombre']})")
        else:
            nomf.add(f["nombre"])
        tipo = f.get("tipo")
        if tipo not in ("flet", "web"):
            errores.append(f"{et}.tipo: flet o web")
        if tipo == "flet" and not (isinstance(f.get("vista"), str) and f["vista"]):
            errores.append(f"{et}.vista: obligatoria en un flujo flet")
        if tipo == "web" and not (isinstance(f.get("url"), str) and f["url"]):
            errores.append(f"{et}.url: obligatoria en un flujo web (ruta o URL)")
        pasos = f.get("pasos")
        if not isinstance(pasos, list) or not pasos:
            errores.append(f"{et}.pasos: lista no vacia")
            continue
        permitidos = VERBOS_WEB if tipo == "web" else VERBOS_FLET
        for j, p in enumerate(pasos):
            ep = f"{et}.pasos[{j}]"
            if not isinstance(p, dict):
                errores.append(f"{ep}: debe ser un objeto")
                continue
            verbos = [k for k in p if k in VERBOS_WEB]
            if len(verbos) != 1:
                errores.append(f"{ep}: un solo verbo de {', '.join(permitidos)}")
                continue
            v = verbos[0]
            if v not in permitidos:
                errores.append(f"{ep}: '{v}' no vale en un flujo {tipo}")
            if not isinstance(p[v], str) or not p[v]:
                errores.append(f"{ep}.{v}: debe ser un texto")
            if v == "rellenar":
                if ("valor" in p) == ("valor_env" in p):
                    errores.append(f"{ep}: pon exactamente uno de valor o valor_env")
                elif "valor_env" in p and not (isinstance(p["valor_env"], str) and q.RE_ENV.match(p["valor_env"])):
                    errores.append(f"{ep}.valor_env: debe ser el NOMBRE de una variable de entorno, no un valor")
                elif "valor" in p and q.RE_CLAVE_SECRETA.search(str(p.get("rellenar", ""))):
                    errores.append(f"{ep}: el campo parece una contrasena o secreto: usa valor_env, no un valor escrito")
    return list(dict.fromkeys(errores))


def leer_qa(proyecto) -> tuple[Path, dict, Path]:
    """(raiz, qa, ruta del qa.json) o ErrorConfig."""
    p = Path(str(proyecto))
    if not p.is_dir():
        raise ErrorConfig(f"el proyecto no existe o no es una carpeta: {proyecto}")
    q = _qa()
    raiz = q.raiz_de(p) or p.resolve()
    ruta = q.buscar_qa_json(raiz)
    if not ruta:
        raise ErrorConfig(f"el proyecto {raiz} no tiene qa.json (ver QA_JSON.md)")
    try:
        qa = json.loads(Path(ruta).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as ex:
        raise ErrorConfig(f"qa.json ilegible ({ruta}): {ex.__class__.__name__}")
    if not isinstance(qa, dict):
        raise ErrorConfig(f"qa.json mal formado ({ruta}): debe ser un objeto")
    errs = validar_n2(raiz, qa)
    if errs:
        raise ErrorConfig("; ".join(errs[:12]) + (f"; ... (+{len(errs) - 12})" if len(errs) > 12 else ""))
    qa["__ruta__"] = str(ruta)
    return raiz, qa, Path(ruta)


# ------------------------------------------------------------------------------------------------ contrato
def _segs(ruta: str) -> list[str]:
    return [s for s in str(ruta).split("?")[0].strip("/").split("/") if s]


def _seg_casa(a: str, b: str, pseudo: bool) -> bool:
    if a == b or "{" in a or "{" in b:
        return True
    return pseudo and a.isdigit() and b.isdigit()


class Contrato:
    def __init__(self, origen: str, spec: dict | None = None, endpoints: list[dict] | None = None):
        self.origen = origen
        self.spec = spec if isinstance(spec, dict) else None
        self.pseudo = self.spec is None  # contrato de qa.json (backend.endpoints): sin esquema
        self.eps: list[dict] = []
        self.bases: list[str] = []
        if self.spec:
            for ruta, ops in (self.spec.get("paths") or {}).items():
                if not isinstance(ops, dict):
                    continue
                for m, op in ops.items():
                    if m.upper() in METODOS:
                        self.eps.append({"metodo": m.upper(), "ruta": ruta, "segs": _segs(ruta), "op": op if isinstance(op, dict) else {}})
            for s in self.spec.get("servers") or []:
                with contextlib.suppress(Exception):
                    b = re.sub(r"^[a-z]+://[^/]+", "", str((s or {}).get("url", ""))).rstrip("/")
                    if b.startswith("/") and b not in self.bases:
                        self.bases.append(b)
            if self.spec.get("basePath") and str(self.spec["basePath"]).strip("/"):
                self.bases.append("/" + str(self.spec["basePath"]).strip("/"))
        for e in endpoints or []:
            if isinstance(e, dict) and e.get("ruta"):
                self.eps.append({"metodo": str(e.get("metodo", "GET")).upper(), "ruta": str(e["ruta"]), "segs": _segs(e["ruta"]),
                                 "op": {}, "roles": e.get("roles")})

    def buscar(self, metodo: str, ruta: str) -> dict | None:
        candidatas = [ruta] + [ruta[len(b):] for b in self.bases if ruta.startswith(b + "/")]
        for r in candidatas:
            segs = _segs(r)
            for e in self.eps:
                if e["metodo"] == metodo.upper() and len(e["segs"]) == len(segs) and all(
                        _seg_casa(a, b, self.pseudo) for a, b in zip(e["segs"], segs)):
                    return e
        return None

    # -- esquemas
    def _resolver(self, sch, prof=0):
        while isinstance(sch, dict) and "$ref" in sch and prof < 12:
            nodo = self.spec or {}
            for parte in str(sch["$ref"]).lstrip("#/").split("/"):
                nodo = nodo.get(parte) if isinstance(nodo, dict) else None
            sch, prof = nodo, prof + 1
        return sch if isinstance(sch, dict) else {}

    def _props(self, sch, prof=0) -> dict:
        sch = self._resolver(sch)
        if prof > 10 or not sch:
            return {}
        if sch.get("type") == "array" or "items" in sch:
            return self._props(sch.get("items") or {}, prof + 1)
        out = {}
        for k in ("allOf", "anyOf", "oneOf"):
            for sub in sch.get(k) or []:
                out.update(self._props(sub, prof + 1))
        out.update(sch.get("properties") or {})
        return out

    def esquema_respuesta(self, ep: dict) -> dict | None:
        resp = (ep.get("op") or {}).get("responses") or {}
        for codigo in sorted(resp, key=lambda c: (not str(c).startswith("2"), str(c))):
            r = self._resolver(resp[codigo])
            sch = r.get("schema")
            if sch is None:
                for mt, v in (r.get("content") or {}).items():
                    if "json" in mt and isinstance(v, dict) and v.get("schema") is not None:
                        sch = v["schema"]
                        break
            if sch is not None and str(codigo).startswith(("2", "d")):
                return sch
        return None

    def campos_faltan(self, ep: dict, campos: list[str]) -> tuple[bool, list[str]]:
        """(verificable, campos que faltan). No verificable si el endpoint no declara esquema de respuesta con propiedades."""
        sch = self.esquema_respuesta(ep)
        if sch is None or not self._props(sch):
            return False, []
        faltan = []
        for c in campos:
            props = self._props(sch)
            for k in c.split("."):
                if k not in props:
                    faltan.append(c)
                    break
                props = self._props(props[k])
        return True, faltan


def _spec_de_json(texto) -> dict | None:
    try:
        d = json.loads(texto)
    except (ValueError, TypeError):
        return None
    return d if isinstance(d, dict) and isinstance(d.get("paths"), dict) else None


# ------------------------------------------------------------------------------------------------ backend (reusa qa.py)
class Backend:
    """Arranca backend.arranque con las mismas piezas que qa.paso_backend (puerto libre, entorno, salud, _matar)."""

    def __init__(self, raiz: Path, qa: dict, py):
        self.raiz, self.qa, self.py = raiz, qa, py
        self.base = ""
        self.proc = None
        self.log = None
        self.error = ""

    def arrancar(self) -> bool:
        q = _qa()
        b = self.qa.get("backend") or {}
        if not b.get("arranque"):
            self.error = "qa.json no tiene backend.arranque"
            return False
        if self.py is None and any("{python}" in str(c) for c in b["arranque"]):
            self.error = "no encuentro el Python del proyecto (NOVA_QA_PYTHON, 'python' de qa.json o .venv)"
            return False
        puerto = q._puerto_libre()
        cmd = [q._expandir(c, python=self.py, puerto=puerto, proyecto=self.raiz) for c in b["arranque"]]
        self.log = tempfile.NamedTemporaryFile(prefix="nova_qa_n2_backend_", suffix=".log", delete=False)
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "PORT": str(puerto),
               **q._entorno(self.raiz, self.qa, puerto=puerto)}
        try:
            self.proc = subprocess.Popen(cmd, cwd=str(self.raiz / b.get("cwd", ".")), env=env, stdout=self.log,
                                         stderr=subprocess.STDOUT, **q.sistema.grupo_nuevo())
        except OSError as ex:
            self.error = f"no se pudo lanzar el backend: {ex}"
            return False
        base = f"http://127.0.0.1:{puerto}"
        fin = time.time() + q.T_BACKEND_ARRANQUE
        while time.time() < fin:
            if self.proc.poll() is not None:
                break
            try:
                with urllib.request.urlopen(base + b.get("health", "/health"), timeout=2) as resp:
                    listo = resp.status < 500
            except urllib.error.HTTPError as ex:
                listo = ex.code < 500
                ex.close()
            except (OSError, ValueError):
                listo = False
            if listo:
                self.base = base
                return True
            time.sleep(0.4)
        self.log.flush()
        cola = Path(self.log.name).read_text(encoding="utf-8", errors="replace")
        self.error = f"el backend no arranco/respondio en {q.T_BACKEND_ARRANQUE} s: {q._cola(cola, 250)}"
        return False

    def get(self, ruta: str, token: str = "", timeout=15) -> tuple[int, bytes]:
        cab = {"Authorization": f"Bearer {token}"} if token else {}
        req = urllib.request.Request(self.base + ruta, headers=cab)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as ex:
            try:
                return ex.code, ex.read()
            finally:
                ex.close()

    def parar(self):
        if self.proc is not None:
            with contextlib.suppress(Exception):
                _qa()._matar(self.proc)
        if self.log is not None:
            with contextlib.suppress(Exception):
                self.log.close()
            with contextlib.suppress(OSError):
                os.unlink(self.log.name)
        self.proc = None
        self.base = ""


# ------------------------------------------------------------------------------------------------ deteccion de llamadas
RE_ESQUEMA_HOST = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://[^/{?#]*")


def _normalizar_ruta(s: str | None) -> str | None:
    """Quita host/base y query. None si no queda una ruta que empiece por /."""
    if s is None:
        return None
    s = s.strip()
    s = RE_ESQUEMA_HOST.sub("", s)
    if s.startswith("{"):  # {BASE}/ruta -> /ruta (base de la API en una variable)
        fin = s.find("}")
        s = s[fin + 1:] if fin >= 0 else s
    s = re.split(r"[?#]", s)[0]
    if not s.startswith("/"):
        return None
    s = re.sub(r"/{2,}", "/", s)
    return s.rstrip("/") or "/"


def _texto_url(nodo, consts: dict, prof=0) -> str | None:
    if prof > 6 or nodo is None:
        return None
    if isinstance(nodo, ast.Constant):
        return nodo.value if isinstance(nodo.value, str) else None
    if isinstance(nodo, ast.JoinedStr):
        partes = []
        for v in nodo.values:
            if isinstance(v, ast.Constant):
                partes.append(str(v.value))
            elif isinstance(v, ast.FormattedValue):
                r = _texto_url(v.value, consts, prof + 1) if isinstance(v.value, ast.Name) and v.value.id in consts else None
                partes.append(r if r is not None else "{%s}" % (v.value.id if isinstance(v.value, ast.Name) else "p"))
        return "".join(partes)
    if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.Add):
        a, b = _texto_url(nodo.left, consts, prof + 1), _texto_url(nodo.right, consts, prof + 1)
        if a is None and b is None:
            return None
        return (a if a is not None else "{base}") + (b if b is not None else "{p}")
    if isinstance(nodo, ast.Name):
        return _texto_url(consts.get(nodo.id), consts, prof + 1) if nodo.id in consts else None
    return None


def _receptor(v) -> str:
    if isinstance(v, ast.Name):
        return v.id.lower()
    if isinstance(v, ast.Attribute):
        return v.attr.lower()
    if isinstance(v, ast.Call):
        return _receptor(v.func)
    return ""


def llamadas_en_python(texto: str, rel: str) -> tuple[list[dict], list[str]]:
    try:
        arbol = ast.parse(texto)
    except (SyntaxError, ValueError):
        return [], []
    consts = {}
    for n in ast.walk(arbol):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) \
                and isinstance(n.value, (ast.Constant, ast.JoinedStr, ast.BinOp)):
            consts.setdefault(n.targets[0].id, n.value)
    llamadas, avisos = [], []

    def anotar(metodo, nodo_url, linea, seguro):
        ruta = _normalizar_ruta(_texto_url(nodo_url, consts))
        crudo = _texto_url(nodo_url, consts)
        if ruta is None:
            if seguro and (crudo is None or "://" in (crudo or "")):
                avisos.append(f"{rel}:{linea}: llamada {metodo} cuya ruta no se puede deducir (se omite)")
            return
        llamadas.append({"metodo": metodo, "ruta": ruta, "archivo": rel, "linea": linea, "origen": "detectada"})

    for n in ast.walk(arbol):
        if not isinstance(n, ast.Call):
            continue
        f = n.func
        if isinstance(f, ast.Attribute):
            recep = _receptor(f.value)
            seguro = recep in ("requests", "httpx", "client", "asyncclient", "session") and (
                recep in ("requests", "httpx") or isinstance(f.value, ast.Call))
            probable = seguro or any(x in recep for x in ("client", "session", "http", "api", "request"))
            if f.attr in ("get", "post", "put", "patch", "delete") and probable and n.args:
                anotar(f.attr.upper(), n.args[0], n.lineno, seguro)
                continue
            if f.attr == "request" and probable and len(n.args) >= 2 and isinstance(n.args[0], ast.Constant) \
                    and str(n.args[0].value).upper() in METODOS:
                anotar(str(n.args[0].value).upper(), n.args[1], n.lineno, seguro)
                continue
        nombre = f.attr if isinstance(f, ast.Attribute) else (f.id if isinstance(f, ast.Name) else "")
        if nombre == "Request" and n.args:  # urllib.request.Request(url, data=..., method=...)
            metodo = next((str(k.value.value).upper() for k in n.keywords if k.arg == "method" and isinstance(k.value, ast.Constant)), None)
            if metodo is None:
                con_datos = any(k.arg == "data" for k in n.keywords) or len(n.args) > 1
                metodo = "POST" if con_datos else "GET"
            anotar(metodo, n.args[0], n.lineno, True)
        elif nombre == "urlopen" and n.args and isinstance(n.args[0], (ast.Constant, ast.JoinedStr, ast.BinOp)):
            con_datos = any(k.arg == "data" for k in n.keywords) or len(n.args) > 1
            anotar("POST" if con_datos else "GET", n.args[0], n.lineno, True)
    return llamadas, avisos


RE_FETCH = re.compile(r"""\bfetch\s*\(\s*(?P<q>[`'"])(?P<url>(?:\\.|(?!(?P=q)).)*)(?P=q)(?P<resto>.{0,300})""", re.S)
RE_FETCH_VAR = re.compile(r"""\bfetch\s*\(\s*(?![`'"\s])([A-Za-z_$][\w$.\[\]]*)""")
RE_AXIOS = re.compile(r"""\baxios\s*\.\s*(?P<m>get|post|put|patch|delete)\s*\(\s*(?P<q>[`'"])(?P<url>(?:\\.|(?!(?P=q)).)*)(?P=q)""", re.S)
RE_AXIOS_VAR = re.compile(r"""\baxios\s*\.\s*(?:get|post|put|patch|delete)\s*\(\s*(?![`'"\s])([A-Za-z_$][\w$.\[\]]*)""")
RE_METODO_JS = re.compile(r"""\bmethod\s*:\s*[`'"](\w+)[`'"]""", re.I)


def _sin_comentarios_js(t: str) -> str:
    def blanco(m):
        return re.sub(r"[^\n]", " ", m.group(0))
    t = re.sub(r"/\*.*?\*/", blanco, t, flags=re.S)
    return re.sub(r"(?m)(^|\s)//.*$", blanco, t)


def llamadas_en_js(texto: str, rel: str) -> tuple[list[dict], list[str]]:
    texto = _sin_comentarios_js(texto)
    llamadas, avisos = [], []

    def linea(pos):
        return texto.count("\n", 0, pos) + 1

    def reg(metodo, url, pos):
        ruta = _normalizar_ruta(re.sub(r"\$\{[^}]*\}", "{p}", url))
        if ruta is None:
            avisos.append(f"{rel}:{linea(pos)}: llamada {metodo} cuya ruta no se puede deducir (se omite)")
            return
        llamadas.append({"metodo": metodo, "ruta": ruta, "archivo": rel, "linea": linea(pos), "origen": "detectada"})

    for m in RE_FETCH.finditer(texto):
        resto = m.group("resto").split(");")[0]
        mm = RE_METODO_JS.search(resto)
        reg((mm.group(1) if mm else "GET").upper(), m.group("url"), m.start())
    for m in RE_AXIOS.finditer(texto):
        reg(m.group("m").upper(), m.group("url"), m.start())
    for rx in (RE_FETCH_VAR, RE_AXIOS_VAR):
        for m in rx.finditer(texto):
            avisos.append(f"{rel}:{linea(m.start())}: llamada con la ruta en la variable '{m.group(1)}' (no se puede deducir; se omite)")
    return [l for l in llamadas if l["metodo"] in METODOS], avisos


def archivos_de_parte(raiz: Path, carpetas: list[str], tope=MAX_ARCHIVOS_PARTE) -> list[Path]:
    """Archivos reales de las carpetas de la parte (sin carpetas ignoradas ni .pyc), en orden estable."""
    ign = _qa().IGNORAR
    vistos: dict[str, Path] = {}
    for c in carpetas:
        base = raiz if c == "." else raiz / c
        if base.is_file():
            vistos[str(base)] = base
            continue
        for dp, dirs, files in os.walk(base):
            dirs[:] = sorted(d for d in dirs if d not in ign)
            for f in sorted(files):
                if f.endswith((".pyc", ".pyo")):
                    continue
                p = Path(dp) / f
                vistos[str(p)] = p
                if len(vistos) >= tope:
                    return list(vistos.values())
    return list(vistos.values())


def _es_test_py(rel: str) -> bool:
    partes = rel.split("/")
    return "tests" in partes[:-1] or "test" in partes[:-1] or partes[-1].startswith("test_") or partes[-1].endswith("_test.py")


def detectar_llamadas(raiz: Path, archivos: list[Path]) -> tuple[list[dict], list[str]]:
    llamadas, avisos = [], []
    for p in archivos:
        ext = p.suffix.lower()
        if ext not in EXT_CODIGO_LLAMADAS:
            continue
        rel = _rel_posix(raiz, p)
        if _es_test_py(rel):
            continue
        try:
            texto = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        ll, av = llamadas_en_python(texto, rel) if ext == ".py" else llamadas_en_js(texto, rel)
        llamadas += ll
        avisos += av
    return llamadas, avisos


# ------------------------------------------------------------------------------------------------ resultado por parte
class ResParte:
    def __init__(self, parte: dict):
        self.parte = parte
        self.errores: list[dict] = []
        self.avisos: list[dict] = []
        self.no_cubierto: list[str] = []
        self.incompleto: list[str] = []
        self.pasos: list[str] = []
        self.flujos: list[dict] = []
        self.listas: list[dict] = []
        self.contrato = ""

    def error(self, paso, msg):
        self.errores.append({"paso": paso, "mensaje": str(msg)[:400]})

    def aviso(self, paso, msg):
        self.avisos.append({"paso": paso, "mensaje": str(msg)[:400]})

    @property
    def resultado(self) -> str:
        return "FALLA" if self.errores else ("INCOMPLETO" if self.incompleto else "OK")

    @property
    def pendientes(self) -> int:
        return sum(1 for f in self.listas if f["estado"] == "PENDIENTE")


class Contexto:
    """Estado compartido entre partes de una ejecucion: config, Python, contrato y backend (se arranca como mucho 1 vez)."""

    def __init__(self, raiz: Path, qa: dict, ruta_qa: Path, sin_flujos: bool):
        self.raiz, self.qa, self.ruta_qa, self.sin_flujos = raiz, qa, ruta_qa, sin_flujos
        self.py, _ = _qa().python_proyecto(raiz, qa)
        self.backend: Backend | None = None
        self.backend_error = ""
        self.contrato: Contrato | None = None
        self.contrato_error = ""
        self.contrato_resuelto = False
        self.flujos = {f["nombre"]: f for f in qa.get("flujos") or [] if isinstance(f, dict)}

    def backend_vivo(self) -> Backend | None:
        if self.backend is not None:
            return self.backend if self.backend.base else None
        self.backend = Backend(self.raiz, self.qa, self.py)
        if not (self.qa.get("backend") or {}).get("arranque"):
            self.backend_error = "qa.json no tiene backend.arranque"
        elif not self.backend.arrancar():
            self.backend_error = self.backend.error
            self.backend.parar()
        return self.backend if self.backend.base else None

    def cerrar(self):
        if self.backend is not None:
            self.backend.parar()

    def resolver_contrato(self, necesita_url: bool):
        if self.contrato_resuelto:
            return
        self.contrato_resuelto = True
        c = self.qa.get("contrato") or {}
        b = self.qa.get("backend") or {}
        if c.get("openapi"):
            ruta = Path(c["openapi"])
            ruta = ruta if ruta.is_absolute() else self.raiz / ruta
            spec = _spec_de_json(ruta.read_text(encoding="utf-8-sig", errors="replace"))
            if spec:
                self.contrato = Contrato(f"OpenAPI de {c['openapi']}", spec)
                return
            self.contrato_error = f"contrato.openapi ({c['openapi']}) no es un OpenAPI con paths"
        if c.get("app") and self.py:
            mod, _, attr = str(c["app"]).partition(":")
            codigo = ("import json,sys; sys.path.insert(0, sys.argv[1]); import importlib; m=importlib.import_module(sys.argv[2]); "
                      "a=getattr(m, sys.argv[3]); print('@@OPENAPI@@'+json.dumps(a.openapi()))")
            rc, out = _qa()._run([self.py, "-c", codigo, str(self.raiz), mod, attr], self.raiz, 60,
                                 {**_qa()._entorno(self.raiz, self.qa)})
            spec = _spec_de_json(out.split("@@OPENAPI@@", 1)[1]) if "@@OPENAPI@@" in out else None
            if spec:
                self.contrato = Contrato(f"app {c['app']}", spec)
                return
            self.contrato_error = f"contrato.app ({c['app']}) no dio un OpenAPI: {_qa()._cola(out, 160)}"
        if necesita_url or c.get("openapi_url"):
            be = self.backend_vivo() if b.get("arranque") else None
            if be:
                url = c.get("openapi_url") or "/openapi.json"
                try:
                    cod, cuerpo = be.get(url)
                except (OSError, ValueError):
                    cod, cuerpo = 0, b""
                spec = _spec_de_json(cuerpo.decode("utf-8", errors="replace")) if cod == 200 else None
                if spec:
                    self.contrato = Contrato(f"OpenAPI servido por el backend ({url})", spec)
                    return
                self.contrato_error = f"el backend no sirve un OpenAPI en {url} (codigo {cod})"
            elif b.get("arranque"):
                self.contrato_error = f"el backend no arranco: {self.backend_error}"
        if b.get("endpoints"):
            self.contrato = Contrato("backend.endpoints de qa.json (sin esquema de respuesta)", None, b["endpoints"])


# ------------------------------------------------------------------------------------------------ (a) conexiones
def _llamadas_declaradas(ctx: Contexto, parte: dict, todas: list[dict]) -> list[dict]:
    res = []
    for i, x in enumerate(ctx.qa.get("llamadas") or []):
        if not isinstance(x, dict):
            continue
        destino = x.get("parte")
        if destino is None:
            tipos_pantalla = [p["nombre"] for p in todas if p["tipo"] == "pantalla"]
            if parte["nombre"] not in (tipos_pantalla or [p["nombre"] for p in todas]):
                continue
        elif destino != parte["nombre"]:
            continue
        res.append({"metodo": str(x["metodo"]).upper(), "ruta": _normalizar_ruta(x["ruta"]) or x["ruta"], "archivo": "qa.json",
                    "linea": 0, "origen": f"llamadas[{i}] de qa.json", "campos": list(x.get("campos") or []),
                    "roles": x.get("roles"), "declarada": True})
    return res


def _donde(ll: dict) -> str:
    return f"{ll['archivo']}:{ll['linea']}" if ll.get("linea") else ll["origen"]


def _campos_de_json(obj, campo: str) -> bool:
    """campo (con puntos) presente en la respuesta real: en el objeto, o en el primer elemento si es una lista."""
    nodo = obj
    for k in campo.split("."):
        if isinstance(nodo, list):
            nodo = next((x for x in nodo if isinstance(x, dict)), None)
        if not isinstance(nodo, dict) or k not in nodo:
            return False
        nodo = nodo[k]
    return True


def paso_conexiones(ctx: Contexto, r: ResParte, todas: list[dict], rev_capas):
    parte = r.parte
    archivos = archivos_de_parte(ctx.raiz, parte["carpetas"])
    detectadas, avisos_det = detectar_llamadas(ctx.raiz, archivos)
    declaradas = _llamadas_declaradas(ctx, parte, todas)
    for a in avisos_det:
        r.aviso("conexiones", a)
    vistas = set()
    llamadas = []
    for ll in declaradas + detectadas:
        k = (ll["metodo"], ll["ruta"], ll["archivo"], ll["linea"])
        if k not in vistas:
            vistas.add(k)
            llamadas.append(ll)
    r.pasos.append(f"conexiones: {len(declaradas)} llamadas declaradas y {len(detectadas)} detectadas en el codigo de la parte")
    if llamadas:
        c = ctx.contrato
        if c is None:
            r.no_cubierto.append("conexiones: no hay contrato contra el que comprobar las llamadas "
                                 f"(contrato.openapi / openapi_url / app o backend.endpoints){': ' + ctx.contrato_error if ctx.contrato_error else ''}")
            r.incompleto.append("llamadas sin contrato que las compruebe")
        else:
            r.contrato = c.origen
            if ctx.contrato_error:
                r.no_cubierto.append(f"conexiones: {ctx.contrato_error} (se usa {c.origen})")
            for ll in llamadas:
                ep = c.buscar(ll["metodo"], ll["ruta"])
                if ep is None:
                    r.error("conexiones", f"{_donde(ll)}: llamada {ll['metodo']} {ll['ruta']} no existe en el contrato ({c.origen})")
                    continue
                campos = ll.get("campos") or []
                if campos:
                    verificable, faltan = c.campos_faltan(ep, campos)
                    if not verificable:
                        r.no_cubierto.append(f"{_donde(ll)}: {ll['metodo']} {ll['ruta']}: el contrato no declara esquema de respuesta; "
                                             "los campos solo se comprueban contra la respuesta real")
                    elif faltan:
                        r.error("conexiones", f"{_donde(ll)}: {ll['metodo']} {ll['ruta']}: el esquema de la respuesta no tiene el campo "
                                              f"{', '.join(faltan)}")
            # respuesta real (GET sin parametros de ruta con campos declarados)
            vivas = [l for l in declaradas if l["metodo"] == "GET" and l.get("campos") and "{" not in l["ruta"]]
            if vivas:
                be = ctx.backend_vivo()
                if be is None:
                    r.no_cubierto.append(f"conexiones: respuesta real de {len(vivas)} GET no comprobada: "
                                         f"{ctx.backend_error or 'no hay backend.arranque'}")
                    if (ctx.qa.get("backend") or {}).get("arranque"):  # sin arranque declarado no se esperaba comprobarla
                        r.incompleto.append("el backend no arranco: campos sin comprobar contra la respuesta real")
                else:
                    _comprobar_respuestas_reales(ctx, r, be, vivas, c)
    else:
        r.pasos.append("conexiones: la parte no hace llamadas a la API (nada que cruzar con el contrato)")
    # capas
    _paso_capas(ctx, r, rev_capas)


def _comprobar_respuestas_reales(ctx, r, be, vivas, contrato):
    q = _qa()
    n = 0
    for ll in vivas:
        ep = contrato.buscar("GET", ll["ruta"]) or {}
        roles = ll.get("roles") or ep.get("roles") or ["anonimo"]
        for rol in roles:
            token, motivo = q._token_de(ctx.qa, rol)
            etiqueta = f"GET {ll['ruta']} como {rol}"
            if token is None:
                r.no_cubierto.append(f"{etiqueta}: {motivo}")
                continue
            try:
                codigo, cuerpo = be.get(ll["ruta"], token)
            except (OSError, ValueError) as ex:
                r.error("conexiones", f"{etiqueta}: sin respuesta ({ex.__class__.__name__})")
                continue
            n += 1
            if codigo >= 500:
                r.error("conexiones", f"{etiqueta}: el backend dio {codigo}")
            elif not 200 <= codigo < 300:
                r.aviso("conexiones", f"{etiqueta}: dio {codigo}; los campos no se pueden comprobar con esa respuesta")
            else:
                try:
                    datos = json.loads(cuerpo.decode("utf-8", errors="replace"))
                except ValueError:
                    r.error("conexiones", f"{etiqueta}: la respuesta no es JSON")
                    continue
                if isinstance(datos, list) and not datos:
                    r.aviso("conexiones", f"{etiqueta}: lista vacia, campos sin verificar en la respuesta real")
                    continue
                faltan = [c for c in ll["campos"] if not _campos_de_json(datos, c)]
                if faltan:
                    r.error("conexiones", f"{etiqueta}: la respuesta real no trae el campo {', '.join(faltan)}")
    r.pasos.append(f"conexiones: {n} respuestas reales comprobadas contra el backend arrancado")


def _paso_capas(ctx: Contexto, r: ResParte, rev):
    """rev: (hallazgos CAPAS, no_comprobado, error) calculado una sola vez por ejecucion."""
    if not (ctx.raiz / ".importlinter").is_file():
        r.no_cubierto.append("capas: sin .importlinter (ejecuta arquitectura.py --existente)")
        r.pasos.append("capas: sin contrato (.importlinter)")
        return
    hall, no_comp, err = rev
    if err:
        r.no_cubierto.append(f"capas: no se pudo ejecutar el comprobador de construccion ({err})")
        r.incompleto.append("capas sin comprobar")
        return
    carpetas = r.parte["carpetas"]
    prefijos = ["" if c == "." else c.replace("/", ".") for c in carpetas]

    def modulo_en_parte(m):
        return any(p == "" or m == p or m.startswith(p + ".") for p in prefijos)

    nuevas = deuda = 0
    for h in hall:
        if h.archivo != ".importlinter" and _en_carpetas(h.archivo, carpetas) and h.mensaje.startswith("violacion"):
            r.error("capas", f"{h.archivo}:{h.linea}: {h.mensaje}")
            nuevas += 1
        elif h.mensaje.startswith("deuda conocida"):
            pares = re.findall(r"([\w.]+) -> ([\w.]+)", h.mensaje)
            if any(modulo_en_parte(a) or modulo_en_parte(b) for a, b in pares):
                r.aviso("capas", h.mensaje)
                deuda += 1
        elif h.archivo == ".importlinter" and h.mensaje.startswith("lint-imports"):
            r.aviso("capas", h.mensaje)
    if no_comp.get("CAPAS"):
        r.no_cubierto.append(f"capas: {no_comp['CAPAS']}")
    r.pasos.append(f"capas: {nuevas} violaciones nuevas y {deuda} avisos de deuda conocida que afectan a la parte")


def calcular_capas(raiz: Path):
    """(hallazgos CAPAS, no_comprobado, error) del revisor de construccion. Una vez por ejecucion."""
    if not (raiz / ".importlinter").is_file():
        return [], {}, ""
    try:
        rv = _revisor()
        rev = rv.Revision(raiz, externas=True)
        rev.r_capas()
        return [h for h in rev.hallazgos if h.regla == "CAPAS"], dict(rev.no_comprobado), ""
    except Exception as ex:
        return [], {}, f"{ex.__class__.__name__}: {str(ex)[:120]}"


# ------------------------------------------------------------------------------------------------ (b) flujos
def _variables_que_faltan(flujo: dict) -> list[str]:
    return sorted({str(p["valor_env"]) for p in flujo.get("pasos") or [] if isinstance(p, dict) and "valor_env" in p
                   and str(p["valor_env"]) not in os.environ})


def _anotar_pasos(r: ResParte, flujo: dict, datos: dict | None, tipo: str):
    """Vuelca el resultado del flujo en r (errores y tabla de pasos)."""
    nombre = flujo["nombre"]
    pasos = (datos or {}).get("pasos") or []
    r.flujos.append({"flujo": nombre, "rol": flujo.get("rol", ""), "tipo": tipo, "ok": bool((datos or {}).get("ok")), "pasos": pasos})
    for p in pasos:
        if p.get("ok") is False:
            r.error("flujo", f"flujo {nombre} ({flujo.get('rol', '')}), paso {p.get('n')} {p.get('paso')}: {p.get('detalle')}")
    for h in (datos or {}).get("hallazgos") or []:
        if h.get("gravedad") != "error":
            r.aviso("flujo", f"flujo {nombre}: {h.get('mensaje')} [{h.get('donde', '')}]")
    for e in (datos or {}).get("errores") or []:
        if not any(e in x["mensaje"] for x in r.errores):
            r.error("flujo", f"flujo {nombre}: {e}")
    for a in (datos or {}).get("avisos") or []:
        r.aviso("flujo", f"flujo {nombre}: {a}")


def _flujo_flet(ctx: Contexto, r: ResParte, flujo: dict, tmp: Path):
    q = _qa()
    if not ctx.py:
        r.no_cubierto.append(f"flujo {flujo['nombre']}: no encuentro el Python del proyecto (con flet)")
        r.incompleto.append(f"flujo {flujo['nombre']} sin ejecutar (sin Python del proyecto)")
        return
    script = Path(os.environ.get("NOVA_QA_HUMO_FLET") or q.HUMO_FLET)
    if not script.is_file():
        r.no_cubierto.append(f"flujo {flujo['nombre']}: no existe humo_flet.py")
        r.incompleto.append(f"flujo {flujo['nombre']} sin ejecutar (no existe humo_flet.py)")
        return
    ruta_f = tmp / f"flujo_{re.sub(r'[^A-Za-z0-9_.-]+', '_', flujo['nombre'])}.json"
    ruta_f.write_text(json.dumps(flujo, ensure_ascii=False), encoding="utf-8")
    salida = tmp / "humo_flujo.json"
    cmd = [ctx.py, script, "--qa", str(ctx.ruta_qa), "--proyecto", ctx.raiz, "--salida", salida, "--flujo", ruta_f]
    fx = (ctx.qa.get("flet") or {}).get("fixtures") or ctx.qa.get("fixtures")
    if fx:
        cmd += ["--fixtures", str(ctx.raiz / fx) if not os.path.isabs(str(fx)) else str(fx)]
    rc, out = q._run(cmd, ctx.raiz, q.T_HUMO)
    datos = None
    with contextlib.suppress(OSError, ValueError):
        datos = json.loads(salida.read_text(encoding="utf-8-sig"))
    with contextlib.suppress(OSError):
        salida.unlink()
    if rc is None or (rc == 2 and (datos is None or "flet no es importable" in str(datos.get("config_invalida", "")))):
        r.no_cubierto.append(f"flujo {flujo['nombre']}: no se pudo ejecutar (codigo {rc}): {q._cola(out, 200)}")
        r.incompleto.append(f"flujo {flujo['nombre']} no se pudo ejecutar")
        return
    if rc == 2:
        r.error("flujo", f"flujo {flujo['nombre']}: configuracion invalida: {datos.get('config_invalida')}")
        return
    if datos is None or not datos.get("flujos"):
        r.error("flujo", f"flujo {flujo['nombre']}: humo_flet termino con codigo {rc} sin dejar resultado: {q._cola(out, 200)}")
        return
    res = datos["flujos"][0]
    _anotar_pasos(r, flujo, res, "flet")
    r.no_cubierto += [f"flujo {flujo['nombre']}: {x}" for x in datos.get("no_cubierto") or []][:3]
    r.pasos.append(f"flujo flet {flujo['nombre']} ({flujo.get('rol')}): {sum(1 for p in res['pasos'] if p.get('ok'))}/{len(res['pasos'])} pasos OK")


def _flujo_web(ctx: Contexto, r: ResParte, flujo: dict, tmp: Path, carpeta_capturas: Path):
    q = _qa()
    base = (ctx.qa.get("web") or {}).get("url")
    if not base and re.match(r"^[a-z]+://", str(flujo.get("url", ""))):
        base = flujo["url"]
    if not base:
        be = ctx.backend_vivo() if (ctx.qa.get("backend") or {}).get("arranque") else None
        base = be.base if be else None
    if not base:
        r.no_cubierto.append(f"flujo {flujo['nombre']}: no hay web.url ni backend que sirva la web ({ctx.backend_error or 'sin backend.arranque'})")
        r.incompleto.append(f"flujo web {flujo['nombre']} sin ejecutar (sin URL base)")
        return
    script = Path(os.environ.get("NOVA_QA_FLUJO_WEB") or AQUI / "flujo_web.py")
    if not script.is_file():
        r.no_cubierto.append(f"flujo {flujo['nombre']}: no existe flujo_web.py")
        r.incompleto.append(f"flujo web {flujo['nombre']} sin ejecutar")
        return
    ruta_f = tmp / f"flujo_web_{re.sub(r'[^A-Za-z0-9_.-]+', '_', flujo['nombre'])}.json"
    ruta_f.write_text(json.dumps(flujo, ensure_ascii=False), encoding="utf-8")
    salida = tmp / "flujo_web_salida.json"
    cmd = [os.environ.get("NOVA_QA_PYTHON_WEB") or q._python_nova(), script, "--flujo", ruta_f, "--base", base, "--salida", salida,
           "--capturas", carpeta_capturas]
    rc, out = q._run(cmd, ctx.raiz, T_FLUJO_WEB)
    datos = None
    with contextlib.suppress(OSError, ValueError):
        datos = json.loads(salida.read_text(encoding="utf-8-sig"))
    if rc in (None, 2) or datos is None:
        motivo = (datos or {}).get("no_ejecutado") or q._cola(out, 200)
        r.no_cubierto.append(f"flujo web {flujo['nombre']}: no se pudo ejecutar (codigo {rc}): {motivo}")
        r.incompleto.append(f"flujo web {flujo['nombre']} no se pudo ejecutar")
        return
    _anotar_pasos(r, flujo, datos, "web")
    for c in datos.get("capturas") or []:
        r.pasos.append(f"captura: {c}")
    r.pasos.append(f"flujo web {flujo['nombre']} ({flujo.get('rol')}): {sum(1 for p in datos['pasos'] if p.get('ok'))}/{len(datos['pasos'])} pasos OK")


def paso_flujos(ctx: Contexto, r: ResParte, carpeta: Path):
    parte = r.parte
    flujos = [ctx.flujos[n] for n in parte["flujos"] if n in ctx.flujos]
    if ctx.sin_flujos:
        r.no_cubierto.append("flujos: omitidos con --sin-flujos")
        r.incompleto.append("flujos omitidos con --sin-flujos")
    if parte["tipo"] == "pantalla" and not flujos:
        r.no_cubierto.append("flujos: la parte es una pantalla y no declara ningun flujo")
        r.incompleto.append("pantalla sin flujo declarado")
    if ctx.sin_flujos or not flujos:
        return
    tmp = Path(tempfile.mkdtemp(prefix="nova_qa_n2_flujo_"))
    try:
        for f in flujos:
            faltan = _variables_que_faltan(f)
            if faltan:
                r.no_cubierto.append(f"flujo {f['nombre']} ({f.get('rol')}): falta la variable de entorno {', '.join(faltan)}; no se ejecuta")
                r.incompleto.append(f"flujo {f['nombre']} sin ejecutar (faltan variables de entorno)")
                continue
            if f.get("tipo") == "web":
                _flujo_web(ctx, r, f, tmp, carpeta / "capturas_n2")
            else:
                _flujo_flet(ctx, r, f, tmp)
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------------------------------------ (c) listas
def paso_listas(ctx: Contexto, r: ResParte, archivos: list[Path]):
    parte = r.parte
    n3 = _n3()
    avisos = []
    try:
        if parte["listas"] is not None:
            nombres = list(parte["listas"])
        else:
            nombres, avisos = n3.listas_del_proyecto(ctx.raiz)
    except n3.ErrorConfig as ex:
        r.no_cubierto.append(f"listas: no se pudieron determinar ({str(ex)[:160]})")
        return
    for a in avisos:
        r.aviso("listas", a)
    vistos: set[str] = set()
    filas = []
    for ln in nombres:
        try:
            for f in n3.leer_lista(ln):
                if f["id"] not in vistos:
                    vistos.add(f["id"])
                    filas.append(f)
        except n3.ErrorConfig as ex:
            r.no_cubierto.append(f"listas: {str(ex)[:160]}")
    q = _qa()
    cubre = None
    for f in filas:
        if f["nivel"] != 2:
            continue
        como = f["como"].strip()
        cmd = como.split(":", 1)[1].strip() if ":" in como else como
        if como.lower().startswith("manual:"):
            estado, detalle = "PENDIENTE", "prueba manual"
        elif re.fullmatch(r"(?i)qa\.py\s+nivel2", cmd):
            if r.errores:
                estado, detalle = "FALLA", f"{len(r.errores)} errores en esta parte (ver Errores)"
            elif r.incompleto:
                estado, detalle = "PENDIENTE", "la parte quedo INCOMPLETO: " + "; ".join(r.incompleto[:2])
            else:
                estado, detalle = "OK", "ejecutado en esta pasada"
        elif re.fullmatch(r"(?i)qa\.py\s+nivel1", cmd):
            if cubre is None:
                cubre = q.sello_cubre(ctx.raiz, [str(a) for a in archivos if a.suffix.lower() in q.EXT_LINT])
            if cubre[0]:
                estado, detalle = "OK", "sello de nivel 1 vigente para los archivos de la parte"
            else:
                estado, detalle = "PENDIENTE", f"pasa qa.py nivel1 ({cubre[1]})"
        else:
            estado, detalle = "PENDIENTE", f"auto no integrado: {cmd}"
        r.listas.append({"id": f["id"], "punto": f["punto"], "como": como, "estado": estado, "detalle": detalle, "lista": f["lista"]})
    r.pasos.append(f"listas {', '.join(nombres)}: {len(r.listas)} puntos de nivel 2, {r.pendientes} pendientes")


# ------------------------------------------------------------------------------------------------ informe y sello
def _celda(t) -> str:
    return str(t).replace("|", "/").replace("\n", " ").strip()


def _markdown(d: dict) -> str:
    L = [f"# QA nivel 2: parte {d['parte']}: {d['resultado']}", "",
         f"- Proyecto: {d['nombre']} (`{d['proyecto']}`)", f"- Hora: {d['hora']} ({d['segundos']} s)",
         f"- Tipo de parte: {d['tipo']}; carpetas: {', '.join(d['carpetas'])}",
         f"- Contrato de la API: {d['contrato'] or 'no usado'}", f"- Pendientes de las listas: {d['pendientes']}", "",
         "## Pasos", ""] + [f"- {p}" for p in d["pasos"]]
    L += ["", f"## Errores ({len(d['errores'])})", ""] + ([f"- [{e['paso']}] {e['mensaje']}" for e in d["errores"]] or ["- ninguno"])
    L += ["", f"## Avisos ({len(d['avisos'])})", ""] + ([f"- [{e['paso']}] {e['mensaje']}" for e in d["avisos"]] or ["- ninguno"])
    L += ["", "## Flujos", ""]
    if d["flujos"]:
        for f in d["flujos"]:
            L += [f"### {f['flujo']} ({f['tipo']}, rol {f['rol']}): {'OK' if f['ok'] else 'FALLA'}", "",
                  "| paso | accion | resultado | detalle |", "|---|---|---|---|"]
            for p in f["pasos"]:
                res = "OK" if p.get("ok") else ("omitido" if p.get("ok") is None else "FALLA")
                L.append(f"| {p.get('n')} | {_celda(p.get('paso'))} | {res} | {_celda(p.get('detalle', ''))[:300]} |")
            L.append("")
    else:
        L += ["- ninguno ejecutado", ""]
    L += ["## Puntos de nivel 2 de las listas", ""]
    if d["listas"]:
        L += ["| id | punto | como | estado | detalle |", "|---|---|---|---|---|"]
        L += [f"| {f['id']} | {_celda(f['punto'])} | {_celda(f['como'])} | {f['estado']} | {_celda(f['detalle'])} |" for f in d["listas"]]
    else:
        L += ["- sin puntos de nivel 2"]
    if d["incompleto"]:
        L += ["", "## Por que INCOMPLETO", ""] + [f"- {x}" for x in d["incompleto"]]
    L += ["", "## No cubierto", ""] + ([f"- {x}" for x in d["no_cubierto"]] or ["- nada declarado como no cubierto"])
    return "\n".join(L) + "\n"


def _hashes(raiz: Path, archivos: list[Path]) -> dict[str, str]:
    res = {}
    for p in archivos:
        with contextlib.suppress(OSError):
            res[_rel_posix(raiz, p)] = _sha1(p)
    return res


def _escribir_sello_parte(raiz: Path, carpeta: Path, nombre: str, entrada: dict):
    ruta = carpeta / NOMBRE_SELLO_N2
    actual = None
    with contextlib.suppress(OSError, ValueError):
        actual = json.loads(ruta.read_text(encoding="utf-8-sig"))
    if not isinstance(actual, dict) or os.path.normcase(os.path.realpath(str(actual.get("proyecto", "")))) != os.path.normcase(os.path.realpath(str(raiz))):
        actual = {"proyecto": str(raiz), "partes": {}}
    if not isinstance(actual.get("partes"), dict):
        actual["partes"] = {}
    actual["partes"][nombre] = entrada  # solo la parte ejecutada; las demas no se tocan
    tmp = ruta.with_name(NOMBRE_SELLO_N2 + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(actual, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, ruta)
    return ruta


# ------------------------------------------------------------------------------------------------ orquestacion
def nivel2(proyecto, parte: str | None = None, sin_flujos: bool = False) -> dict:
    t0 = time.time()
    raiz, qa, ruta_qa = leer_qa(proyecto)
    partes = normalizar_partes(qa)
    if parte and parte not in {p["nombre"] for p in partes}:
        raise ErrorConfig(f"la parte '{parte}' no existe en el qa.json (partes: {', '.join(p['nombre'] for p in partes)})")
    elegidas = [p for p in partes if not parte or p["nombre"] == parte]
    ctx = Contexto(raiz, qa, ruta_qa, sin_flujos)
    q = _qa()
    carpeta = q.carpeta_qa(raiz)
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre_p = q.nombre_proyecto(raiz)
    # que va a necesitar el backend (se arranca una sola vez y se apaga siempre)
    declaradas_vivas = any(isinstance(x, dict) and str(x.get("metodo", "")).upper() == "GET" and x.get("campos") and "{" not in str(x.get("ruta"))
                           for x in qa.get("llamadas") or [])
    flujos_web_sin_url = (not sin_flujos and not (qa.get("web") or {}).get("url") and any(
        (ctx.flujos.get(n) or {}).get("tipo") == "web" and not re.match(r"^[a-z]+://", str((ctx.flujos.get(n) or {}).get("url", "")))
        for p in elegidas for n in p["flujos"]))
    resultados: list[tuple[dict, ResParte, dict]] = []
    otra = n2_en_curso(raiz)
    if otra and otra.get("pid") != os.getpid():
        raise EnCurso(otra)
    ruta_en_curso = _escribir_en_curso(raiz, carpeta, [p["nombre"] for p in elegidas])
    try:
        hay_llamadas = bool(qa.get("llamadas")) or any(
            detectar_llamadas(raiz, archivos_de_parte(raiz, p["carpetas"]))[0] for p in elegidas)
        if hay_llamadas:
            c = qa.get("contrato") or {}
            ctx.resolver_contrato(necesita_url=not (c.get("openapi") or c.get("app")) and bool(c.get("openapi_url") or not (qa.get("backend") or {}).get("endpoints")))
        if (declaradas_vivas and hay_llamadas) or flujos_web_sin_url:
            ctx.backend_vivo()
        capas = calcular_capas(raiz)
        for p in elegidas:
            t1 = time.time()
            r = ResParte(p)
            archivos = archivos_de_parte(raiz, p["carpetas"])
            if not archivos:
                r.aviso("parte", f"las carpetas de la parte no contienen ningun archivo ({', '.join(p['carpetas'])})")
            try:
                paso_conexiones(ctx, r, partes, capas)
            except Exception as ex:  # una parte rota no tira las demas
                r.error("conexiones", f"fallo interno: {ex.__class__.__name__}: {str(ex)[:200]}")
            try:
                paso_flujos(ctx, r, carpeta)
            except Exception as ex:
                r.error("flujos", f"fallo interno: {ex.__class__.__name__}: {str(ex)[:200]}")
            try:
                paso_listas(ctx, r, archivos)
            except Exception as ex:
                r.aviso("listas", f"fallo interno: {ex.__class__.__name__}: {str(ex)[:200]}")
            r.no_cubierto.append("conexiones: las llamadas dinamicas (ruta en una variable que no es una constante del mismo archivo) "
                                 "se avisan pero no se comprueban; solo se llama de verdad a GET sin parametros de ruta")
            marca = datetime.fromtimestamp(t1)
            seg = f"{re.sub(r'[^A-Za-z0-9_.-]+', '_', p['nombre'])}_{marca:%Y%m%d-%H%M%S}"
            informe_md = carpeta / f"INFORME_QA_N2_{seg}.md"
            datos = {"proyecto": str(raiz), "nombre": nombre_p, "parte": p["nombre"], "tipo": p["tipo"], "carpetas": p["carpetas"],
                     "resultado": r.resultado, "hora": marca.isoformat(timespec="seconds"), "contrato": r.contrato,
                     "pasos": r.pasos, "errores": r.errores, "avisos": r.avisos, "flujos": r.flujos, "listas": r.listas,
                     "pendientes": r.pendientes, "incompleto": r.incompleto, "no_cubierto": list(dict.fromkeys(r.no_cubierto)),
                     "segundos": round(time.time() - t1, 1), "qa_json": str(ruta_qa)}
            informe_md.with_suffix(".json").write_text(json.dumps(datos, indent=1, ensure_ascii=False), encoding="utf-8")
            informe_md.write_text(_markdown(datos), encoding="utf-8")
            datos["informe"] = str(informe_md)
            ruta_s = _escribir_sello_parte(raiz, carpeta, p["nombre"], {
                "resultado": r.resultado, "hora": datos["hora"], "ts": t1, "archivos": _hashes(raiz, archivos),
                "pendientes": r.pendientes, "informe": str(informe_md)})
            datos["sello"] = str(ruta_s)
            resultados.append((p, r, datos))
    finally:
        try:
            ctx.cerrar()
        finally:
            ruta_en_curso.unlink(missing_ok=True)  # archivo temporal del propio script, no un dato
    peor = max((r.resultado for _, r, _ in resultados), key=lambda x: ORDEN[x], default="OK")
    return {"resultado": peor, "proyecto": str(raiz), "segundos": round(time.time() - t0, 1),
            "partes": {p["nombre"]: d for p, _, d in resultados}}


def estado(proyecto) -> tuple[int, list[str]]:
    """--estado: no ejecuta nada. (codigo, lineas). 4 en curso; si no, el ultimo sello: 0 OK, 1 FALLA, 2 INCOMPLETO / SIN SELLO."""
    p = Path(str(proyecto))
    q = _qa()
    raiz = (q.raiz_de(p) or p.resolve()) if p.is_dir() else p
    marca = n2_en_curso(raiz)
    if marca:
        partes = ", ".join(str(x) for x in marca.get("partes") or [])
        return 4, [f"QA NIVEL 2: EN CURSO desde {_hhmm(marca)} (partes: {partes})"]
    sello = _leer_sello_n2(raiz)
    base = os.path.normcase(os.path.realpath(str(raiz)))
    partes = (sello or {}).get("partes") if sello and os.path.normcase(os.path.realpath(str(sello.get("proyecto", "")))) == base else None
    filas = []
    for nombre, e in (partes.items() if isinstance(partes, dict) else []):
        if not isinstance(e, dict):
            continue
        try:
            hora = datetime.fromtimestamp(float(e["ts"]))
        except (KeyError, TypeError, ValueError, OSError):
            hora = None
        filas.append((nombre, str(e.get("resultado", "?")), hora))
    if not filas:
        return 2, ["QA NIVEL 2: SIN SELLO"]
    peor = max((f[1] for f in filas), key=lambda x: ORDEN.get(x, 1))
    if peor not in ORDEN:
        peor = "INCOMPLETO"
    horas = [f[2] for f in filas if f[2]]
    ult = max(horas).strftime("%H:%M") if horas else "?"
    lineas = [f"QA NIVEL 2: {peor} (ultimo sello {ult})"]
    lineas += [f"- {n}: {r} {h.strftime('%H:%M') if h else '?'}" for n, r, h in filas]
    return {"OK": 0, "FALLA": 1}.get(peor, 2), lineas


def main(argv=None) -> int:
    with contextlib.suppress(Exception):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="qa.py nivel2", description="QA nivel 2 (por partes) de Nova")
    ap.add_argument("--proyecto", required=True)
    ap.add_argument("--parte", default="")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--sin-flujos", action="store_true")
    ap.add_argument("--estado", action="store_true", help="no ejecuta nada: dice si hay una pasada en curso o el ultimo resultado")
    a = ap.parse_args(argv)
    if a.estado:
        rc, lineas = estado(a.proyecto)
        print("\n".join(lineas))
        return rc
    try:
        res = nivel2(a.proyecto, a.parte or None, a.sin_flujos)
    except EnCurso as ex:
        m = ex.marca
        if a.json:
            print(json.dumps({"resultado": "EN_CURSO", "desde": _hhmm(m), "partes": m.get("partes") or []}, ensure_ascii=False))
        else:
            print(f"QA NIVEL 2: EN CURSO (otra pasada desde {_hhmm(m)}, partes {', '.join(str(x) for x in m.get('partes') or [])})")
        return 4
    except ErrorConfig as ex:
        if a.json:
            print(json.dumps({"resultado": "CONFIG_INVALIDA", "error": str(ex)}, ensure_ascii=False))
        else:
            print("QA NIVEL 2: CONFIG INVALIDA")
            print(f"- {str(ex)[:600]}")
        return 3
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print(f"QA NIVEL 2: {res['resultado']}")
        for nombre, d in res["partes"].items():
            print(f"- {nombre}: {d['resultado']}" + (f" ({d['pendientes']} pendientes)" if d["pendientes"] else ""))
            for e in d["errores"][:MAX_ERRORES_CONSOLA]:
                print(f"    [{e['paso']}] {e['mensaje']}"[:300])
            if len(d["errores"]) > MAX_ERRORES_CONSOLA:
                print(f"    ... y {len(d['errores']) - MAX_ERRORES_CONSOLA} errores mas (en el informe)")
            if not d["errores"]:
                for m in d["incompleto"][:3]:
                    print(f"    incompleto: {m}")
            print(f"    Informe: {d['informe']}")
    return {"OK": 0, "FALLA": 1}.get(res["resultado"], 2)


if __name__ == "__main__":
    sys.exit(main())
