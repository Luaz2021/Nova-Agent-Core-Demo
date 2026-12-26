r"""
PERMISOS POR RUTA (22/12/2026). Sin red, solo lectura: lee el codigo, no arranca nada.

Saca la tabla de rutas y, para cada una, QUIEN puede entrar y DONDE se comprueba:
  publica (no comprueba nada) | sesion | rol | dueno (del dato) | no se sabe | no probado
y marca las que no comprueban nada y las que cogen un id sin mirar de quien es (IDOR).

Mira: Flask, FastAPI, aiohttp, Express, Next (app/**/route y pages/api), Laravel y Spring Boot en Java (permisos_spring.py). Todo lo demas sale como NO PROBADO, nunca OK.
Red general (senales_servidor): si algo tiene pinta de servidor web y no se han entendido sus rutas, se dice, sea el marco que sea.
Es una lectura del codigo con reglas: acierta lo normal y puede equivocarse. "no se sabe" = hay que mirarlo a mano.

Uso:  <PYTHON> permisos_rutas.py <carpeta> [--json] [--salida RUTAS.md]
      (nova_seguridad.py lo llama solo: tabla del nivel 3, RUTAS.md, rutas.json y candidatos)
Codigos: 0 sin candidatos CRITICA/ALTA · 1 los hay · 2 la carpeta no existe
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
for _p in (AQUI, AQUI.parent / "construccion"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
import nova_seguridad_reglas as R  # noqa: E402
import permisos_spring as SP  # noqa: E402
import revisor_php as PHP  # noqa: E402  (misma vara de medir Laravel que el revisor de construccion)

PUBLICA, SESION, ROL, DUENO, NO_SE_SABE, NO_PROBADO = "publica", "sesion", "rol", "dueno", "no se sabe", "no probado"
ESCRIBE = {"POST", "PUT", "PATCH", "DELETE"}


# ----------------------------------------------------------------------------------------------------------------------
# Vocabulario comun
# ----------------------------------------------------------------------------------------------------------------------
def _palabras(lista: str) -> re.Pattern:
    return re.compile(rf"(?i)(?<![a-z])(?:{lista})(?:e?s)?(?![a-z])")


RE_PERSONAL = _palabras("usuario|user|cliente|customer|client|paciente|patient|pedido|order|factura|invoice|reserva|booking|cita|"
                        "appointment|mensaje|message|chat|documento|document|perfil|profile|cuenta|account|pago|payment|nomina|"
                        "contrato|contract|direccion|address|empleado|employee|alumno|student|expediente|historial|informe|ticket|"
                        "tarjeta|card|presupuesto|suscripcion|subscription|carrito|cart")
RE_COMPARTIDO = _palabras("producto|product|categoria|categor(?:y|ie)|articulo|article|post|blog|noticia|new|catalogo|catalog|curso|"
                          "course|evento|event|faq|pagina|page|tag|etiqueta|servicio|service|marca|brand|imagen|image|static|asset|"
                          "media|receta|recipe|plato|menu|libro|book|pelicula|movie|tienda|ciudad|city|pais|country|idioma")
RE_ADMIN = _palabras("admin|administrador|administrator|administracion|backoffice|superadmin|root")
RE_EXENTA = _palabras("login|logout|signin|signup|sign-in|sign-up|register|registro|registrar|entrar|salir|password|contrasena|forgot|"
                      "reset|recuperar|olvide|webhook|callback|oauth|auth|csrf|contacto|contact|newsletter|boletin|health|healthz|"
                      "ping|status|robots|sitemap|favicon|verify|verificar|public|publico|publica|refresh|manifest")
RE_PARAM = re.compile(r":(\w+)|<(?:\w+(?:\([^)]*\))?:)?(\w+)>|\[+(?:\.\.\.)?(\w+)\]+|\{(\w+)\??(?::[^}]*)?\}")
NO_ID = {"page", "pagina", "lang", "locale", "idioma", "year", "anio", "month", "mes", "dia", "day", "slug", "version", "nextauth", "archivo"}
CON_TOKEN = {"token", "firma", "signature", "hash", "code", "codigo", "secret", "key"}
RX_NOMBRE_ID = re.compile(r"^(?:id|uuid|pk|\w+_(?:id|uuid|pk)|\w+(?:Id|ID|Uuid))$")

RX_AUTH_NOMBRE = re.compile(r"(?i)auth|login|logged|logue|sesion|session|jwt|token|protect|protege|current_?user|usuario_?(?:actual|requerid)|"
                            r"(?:require|need|verif\w*|check|comprobar|exigir|solo)_?(?:user|usuario|cuenta)|bearer|identity|passport")
RX_ROL_NOMBRE = re.compile(r"(?i)admin|(?<![a-z])rol(?:e?s)?(?![a-z])|(?-i:(?<=[a-z])Rol(?:e?s)?(?![a-z]))|permission|permiso|staff|superuser|has_?role|scope|"
                           r"authorize\w*\(\s*['\"\[]|gestor|moderador")
RX_NO_GUARDA = re.compile(r"(?i)limit|optional|opcional|router$|routes?$|rutas$|controller$|csrf|throttle|logger|service$|repo$|^get_db$")
SALIDAS = re.compile(r"(?i)^(?:render\w*|jsonify|json|print|log\w*|info|debug|warning|warn|error|flash|redirect|url_for|TemplateResponse|"
                     r"audit\w*|registrar_\w+|notificar\w*|enviar\w*|send\w*|make_response|dict|str|int|len)$")


def params_de(ruta: str) -> list[str]:
    return [next(g for g in m.groups() if g) for m in RE_PARAM.finditer(ruta)]


def ids_de(ruta: str) -> list[str]:
    return [p for p in params_de(ruta) if p.lower() not in NO_ID | CON_TOKEN]


def unir(*trozos: str) -> str:
    r = "/" + "/".join(t.strip("/") for t in trozos if t and t.strip("/"))
    return r


def fila(met: str, ruta: str, rel: str, n: int, marco: str, **extra) -> dict:
    base = {"met": met, "ruta": ruta, "rel": rel, "n": n, "marco": marco, "sesion": False, "rol": False, "dueno": False,
            "usa_id": False, "directo": False, "perdido": False, "rls": False, "ids": [], "donde": "", "nota": ""}
    base.update(extra)
    return base


def juzgar(f: dict) -> dict:
    """Pone acceso, sev, que, cwe y arreglo a una fila ya analizada."""
    ruta, mets = f["ruta"], set(f["met"].split("/"))
    f["ids"] = f["ids"] or ids_de(ruta)
    pers = bool(RE_PERSONAL.search(ruta) or any(RE_PERSONAL.search(i.replace("_", " ")) or RE_PERSONAL.search(re.sub(r"Id$", "", i)) for i in f["ids"]))
    comp = bool(RE_COMPARTIDO.search(ruta) or any(RE_COMPARTIDO.search(i.replace("_", " ")) or RE_COMPARTIDO.search(re.sub(r"Id$", "", i))
                                                  for i in f["ids"])) and not pers
    escribe, admin, id_ruta = bool(mets & ESCRIBE), bool(RE_ADMIN.search(ruta)), bool(ids_de(ruta))
    sev = que = cwe = arreglo = ""
    if f["marco"] == NO_PROBADO:
        acceso = NO_PROBADO
    elif not (f["sesion"] or f["rol"] or f["dueno"]):
        acceso = NO_SE_SABE if f["perdido"] else PUBLICA
        if any(p.lower() in CON_TOKEN for p in params_de(ruta)):
            f["nota"] = f["nota"] or "publica, entra con un token en la direccion: comprobar que es aleatorio y caduca"
        elif f["perdido"]:
            if id_ruta or escribe or admin:
                sev, que, cwe = "MEDIA", "No se ha podido saber quien entra en esta ruta: mirarla a mano", "CWE-862"
        elif admin and not re.search(r"(?i)log-?in|sign-?in|entrar", ruta):
            sev, que, cwe = "ALTA", "Ruta de administracion sin comprobar quien entra", "CWE-862"
        elif RE_EXENTA.search(ruta):
            f["nota"] = f["nota"] or "publica por su nombre (entrar, registro, contacto, webhook...)"
        elif escribe and (f["ids"] or mets & {"PUT", "PATCH", "DELETE"}):
            sev, que, cwe = "ALTA", "Ruta que cambia datos sin comprobar quien llama", "CWE-306"
        elif escribe:
            sev, que, cwe = "BAJA", "Ruta publica que escribe: confirmar que es a proposito", "CWE-306"
        elif id_ruta and pers:
            sev, que, cwe = "ALTA", "Datos de una persona por id y sin sesion (IDOR)", "CWE-639"
        elif pers:
            sev, que, cwe = "MEDIA", "Ruta de datos personales sin sesion a la vista", "CWE-862"
        elif id_ruta and not comp:
            sev, que, cwe = "MEDIA", "Dato por id sin sesion a la vista (posible IDOR)", "CWE-639"
        arreglo = "exigir sesion en el servidor y comprobar que el dato es de quien lo pide (o que tiene el rol)"
    else:
        acceso = ROL if f.get("rol_duro") else DUENO if f["dueno"] else ROL if f["rol"] else SESION
        if admin and not f["rol"]:
            sev, que, cwe = "ALTA", "Ruta de administracion que solo pide sesion: entra cualquier usuario", "CWE-862"
            arreglo = "exigir el rol de administrador en el servidor"
        elif not f["dueno"] and not f["rol"] and f["ids"] and (f["usa_id"] or f["perdido"]):
            if comp:
                if escribe:
                    sev, que, cwe = "MEDIA", "Cualquier usuario con cuenta puede cambiar este dato (no se ve ningun rol)", "CWE-862"
            elif f["directo"] and id_ruta and not f["rls"] and (pers or escribe):
                sev, que, cwe = "ALTA", "Coge un id y no mira de quien es (IDOR)", "CWE-639"
            else:
                sev, que, cwe = "MEDIA", "Coge un id y no se ve de quien es (posible IDOR)", "CWE-639"
            arreglo = "buscar el dato filtrando tambien por el usuario de la sesion, o comparar su dueno y responder 403/404"
    f.update(acceso=acceso, sev=sev, que=que, cwe=cwe, arreglo=arreglo if sev else "")
    return f


# ----------------------------------------------------------------------------------------------------------------------
# Python: Flask y FastAPI (con ast)
# ----------------------------------------------------------------------------------------------------------------------
METODOS_PY = {"route", "get", "post", "put", "patch", "delete", "api_route"}
RX_CORTE = re.compile(r"\b40[13]\b|\babort\(|\braise\b|redirect\(|Unauthorized|Forbidden")
RX_FN_USUARIO = re.compile(r"(?i)^(?:validar|verificar|comprobar|validate|verify|check)_(?:la_)?(?:sesion|session|token|jwt)$|^authorized_userid$|^(?:get_)?(?:current|jwt|auth\w*|logged)_?(?:user|identity|usuario)\w*$|^usuario_(?:actual|sesion|de_sesion)$|^get_jwt")
RX_CONSULTA_PY = re.compile(r"(?i)\.(?:get|get_or_404|filter|filter_by|first_or_404|execute|where|find_one|delete|update|query|scalar\w*|pop)\(|\[")


def _txt(n: ast.AST) -> str:
    try:
        return ast.unparse(n)
    except Exception:
        return ""


def _nombre(n: ast.AST) -> str:
    if isinstance(n, ast.Call):
        return _nombre(n.func)
    return n.id if isinstance(n, ast.Name) else n.attr if isinstance(n, ast.Attribute) else ""


def _objeto(n: ast.AST) -> str:
    """'x.router' -> 'x.router' ; Name -> id."""
    return _txt(n) if isinstance(n, (ast.Name, ast.Attribute)) else ""


def _literales(n: ast.AST) -> list[str]:
    return [x.value for x in ast.walk(n) if isinstance(x, ast.Constant) and isinstance(x.value, str)]


RX_CLAVE_USR = re.compile(r"(?i)^(?:\w+_)?(?:user|usuario|usr|sesion|session|identity|identidad|auth|current_user|user_id|uid|claims)$")
RX_DATO_PET = re.compile(r"request\.(?:args|form|json|values|get_json\(\)|query|rel_url\.query|query_params|match_info|path_params)(?:\.get\(|\[)\s*['\"](\w+)['\"]")
RX_SERVIDOR_PY = re.compile(r"(?i)\b(?:flask|fastapi|aiohttp|starlette|tornado|bottle|sanic|falcon|quart|litestar|django|cherrypy|pyramid|http\.server)\b")
AIO_VERBOS = {"get", "post", "put", "patch", "delete", "head", "options"}


class Python:
    def __init__(self, archivos):
        self.arboles, self.rotos = {}, []
        for rel, ext, texto in archivos:
            if ext != ".py" or R._es_test(rel):
                continue
            try:
                self.arboles[rel] = ast.parse(texto)
            except (SyntaxError, ValueError):
                if RX_SERVIDOR_PY.search(texto):
                    self.rotos.append(rel)
        self.metodos: dict[int, str] = {}  # id(funcion) -> clase, si es un metodo
        self.sin_seguir: list[str] = []
        self.funcs: dict[str, list] = {}
        self.clases: dict[str, list] = {}
        self.consts: dict[tuple, ast.AST] = {}
        self.imports: dict[str, dict[str, tuple]] = {}
        for rel, arbol in self.arboles.items():
            for n in ast.walk(arbol):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self.funcs.setdefault(n.name, []).append((rel, n))
                elif isinstance(n, ast.ClassDef):
                    self.clases.setdefault(n.name, []).append((rel, n))
                    self.metodos.update({id(x): n.name for x in n.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef))})
            imp = self.imports[rel] = {}
            for n in ast.walk(arbol):
                if isinstance(n, ast.ImportFrom):
                    for a in n.names:
                        imp[a.asname or a.name] = (n.module or "", a.name)
                elif isinstance(n, ast.Import):
                    for a in n.names:
                        imp[a.asname or a.name] = (a.name, "")
            for n in arbol.body:
                if isinstance(n, ast.Assign):
                    for t in n.targets:
                        if isinstance(t, ast.Name):
                            self.consts[(rel, t.id)] = n.value

    def _archivo_modulo(self, modulo: str) -> str | None:
        cola = modulo.strip(".").replace(".", "/")
        if not cola:
            return None
        for rel in self.arboles:
            if ("/" + rel).endswith(("/" + cola + ".py", "/" + cola + "/__init__.py")):
                return rel
        return None

    def resolver(self, rel: str, expr: str) -> tuple[str, str]:
        """(archivo, variable) al que apunta 'router', 'x.router'... desde `rel`."""
        base, _, attr = expr.partition(".")
        if (rel, base) in self.consts and not attr:
            return rel, base
        if base in self.imports.get(rel, {}):
            mod, nom = self.imports[rel][base]
            if attr:
                f = self._archivo_modulo(f"{mod}.{nom}" if nom else mod) or self._archivo_modulo(nom)
                return (f or rel), attr
            f = self._archivo_modulo(mod)
            if f and (f, nom) not in self.consts and nom in self.imports.get(f, {}):
                return self.resolver(f, nom)
            return (f or rel), nom
        return rel, expr

    def funcion(self, rel: str, nombre: str):
        c = self.funcs.get(nombre, [])
        propias = [x for x in c if x[0] == rel]
        return propias[0] if propias else c[0] if len(c) == 1 else None

    def destino(self, rel: str, llamada: ast.Call, desde):
        """La funcion del proyecto a la que va una llamada. `srv.usuarios.crear(...)` va al metodo, no a la vista que se llama igual."""
        nombre, f = _nombre(llamada), llamada.func
        c = [x for x in self.funcs.get(nombre, []) if x[1] is not desde]
        if isinstance(f, ast.Name):
            c = [x for x in c if id(x[1]) not in self.metodos]
            return next((x for x in c if x[0] == rel), c[0] if len(c) == 1 else None)
        if not isinstance(f, ast.Attribute):
            return None
        if _txt(f.value) in ("self", "cls"):
            clase = self.metodos.get(id(desde))
            return next((x for x in c if x[0] == rel and self.metodos.get(id(x[1])) == clase), None)
        if _txt(f.value) == "request":
            return None
        c = [x for x in c if id(x[1]) in self.metodos] or c
        if len(c) > 1:  # varios metodos con ese nombre: el de la clase o el archivo que se llama como el objeto
            pista = _nombre(f.value).lower().strip("_")
            c = [x for x in c if pista and (pista in self.metodos.get(id(x[1]), "").lower() or pista in x[0].lower())]
        return c[0] if len(c) == 1 else None

    def guarda(self, rel: str, nodo: ast.AST, hondo: int = 0) -> tuple[bool, bool, str]:
        """(sesion, rol, nota) de un decorador o de lo que va dentro de Depends()."""
        nombre, texto = _nombre(nodo), _txt(nodo)
        if not nombre or RX_NO_GUARDA.search(nombre):
            return False, False, ""
        parece, rol = bool(RX_AUTH_NOMBRE.search(nombre)), bool(RX_ROL_NOMBRE.search(texto))
        fn = self.funcion(rel, nombre)
        if fn is None:
            return parece or rol, rol, ""
        cuerpo = "\n".join(_txt(x) for x in fn[1].body)
        dentro = [self.guarda(fn[0], d, hondo + 1) for d in self._depends(fn[1])] if hondo < 3 else []
        habla = parece or rol or any(d[0] for d in dentro) or bool(RX_AUTH_NOMBRE.search(cuerpo))
        corta = bool(RX_CORTE.search(cuerpo) or re.search(r"(?i)decode|verif", cuerpo) or any(d[0] for d in dentro))
        if habla and not corta:
            return False, False, f"{nombre} ({fn[0]}:{fn[1].lineno}) parece proteger pero no corta el paso a nadie"
        rol = rol or any(d[1] for d in dentro) or bool(RX_ROL_NOMBRE.search(cuerpo) and habla)
        return habla and corta, rol and habla and corta, ""

    def _depends(self, fn) -> list[ast.AST]:
        a = fn.args
        out = []
        for x in [*a.defaults, *a.kw_defaults, *[p.annotation for p in a.posonlyargs + a.args + a.kwonlyargs]]:
            out += self._de_depends(x)
        return out

    def _de_depends(self, x) -> list[ast.AST]:
        if x is None:
            return []
        if isinstance(x, ast.Name):  # alias: CurrentUser = Annotated[User, Depends(get_current_user)]
            v = next((v for (r, n), v in self.consts.items() if n == x.id and "Depends" in _txt(v)), None)
            x = v or x
        return [c.args[0] for c in ast.walk(x) if isinstance(c, ast.Call) and _nombre(c) in ("Depends", "Security") and c.args]

    # ---- cuerpo de una ruta
    def cuerpo(self, rel: str, fn, ids: set[str], usuarios: set[str], hondo: int = 0) -> dict:
        r = {"sesion": False, "rol": False, "dueno": False, "usa_id": False, "directo": False, "perdido": False, "rol_duro": False, "donde": "", "dueno_en": "", "rol_en": "", "ids": set()}
        cuerpos: set[str] = set()
        usr, obj = {"current_user", "usuario_actual"} | usuarios, set(ids)

        def es_usr(n) -> bool:
            for x in ast.walk(n):
                if isinstance(x, ast.Name) and x.id in usr:
                    return True
                if isinstance(x, ast.Attribute) and re.fullmatch(r"(?:request|g|request\.state)\.(?:user|usuario|user_id|current_user)", _txt(x)):
                    return True
                if isinstance(x, ast.Subscript) and _txt(x.value) in ("session", "flask.session", "request.session"):
                    return True
                if isinstance(x, ast.Subscript) and _txt(x.value) == "request" and isinstance(x.slice, ast.Constant) and RX_CLAVE_USR.match(str(x.slice.value)):
                    return True
                if isinstance(x, ast.Compare) and any(_txt(c) == "session" for c in x.comparators):
                    return True
                if isinstance(x, ast.Call):
                    if RX_FN_USUARIO.search(_nombre(x)):
                        return True
                    if (m := re.match(r"request\.get\(\s*['\"](\w+)", _txt(x))) and RX_CLAVE_USR.match(m.group(1)):
                        return True
                    if re.match(r"(?:flask\.|request\.)?session\.get\(\s*['\"]", _txt(x)):
                        return True
            return False

        def es_obj(n) -> bool:
            for x in ast.walk(n):
                if isinstance(x, ast.Name) and x.id in obj:
                    return True
                if isinstance(x, ast.Attribute) and x.attr.endswith("_id") and isinstance(x.value, ast.Name) and x.value.id in cuerpos:
                    r["ids"].add(x.attr)
                    return True
                if isinstance(x, (ast.Subscript, ast.Call)) and (m := re.match(RX_DATO_PET, _txt(x))) \
                        and ("match_info" in _txt(x) or "path_params" in _txt(x) or RX_NOMBRE_ID.match(m.group(1))):
                    r["ids"].add(m.group(1))
                    return True
            return False

        def pon(clave: str, n, sitio: str = "") -> None:
            r[clave] = True
            if clave in ("dueno", "rol"):  # el sitio de verdad: si la comprobacion esta en un servicio, la linea del servicio
                r[clave + "_en"] = r[clave + "_en"] or sitio or f"{rel}:{n.lineno}"
            r["donde"] = r["donde"] or f"{rel}:{n.lineno}"

        nodos = sorted((n for n in ast.walk(fn) if hasattr(n, "lineno") and n is not fn), key=lambda n: (n.lineno, n.col_offset))
        for n in nodos:
            if isinstance(n, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and n.value is not None:
                dianas = {x.id for t in (n.targets if isinstance(n, ast.Assign) else [n.target]) for x in ast.walk(t) if isinstance(x, ast.Name)}
                if "request" in _txt(n.value) and "json" in _txt(n.value).lower():
                    cuerpos |= dianas
                if es_obj(n.value):
                    obj |= dianas
                elif es_usr(n.value):
                    usr |= dianas
            if isinstance(n, ast.If):
                corta = any(RX_CORTE.search(_txt(x)) for x in n.body + n.orelse)
                if corta and es_usr(n.test):
                    pon("sesion", n)
                if corta and RX_ROL_NOMBRE.search(_txt(n.test)):
                    pon("rol", n)
                    r["rol_duro"] |= not es_obj(n.test)
                # if no es admin: return lo_mio(usuario) -> quien no es admin solo ve lo suyo
                if RX_ROL_NOMBRE.search(_txt(n.test)) and re.search(r"!=|\bnot\b", _txt(n.test)) and isinstance(n.body[-1], ast.Return) and not corta \
                        and any(isinstance(x, ast.Call) and es_usr(x) and not SALIDAS.match(_nombre(x)) for x in ast.walk(n.body[-1])):
                    pon("dueno", n)
            if isinstance(n, ast.Compare) and es_usr(n) and es_obj(n):
                pon("dueno", n)
            if isinstance(n, ast.Call) and not SALIDAS.match(_nombre(n)):
                partes = [*n.args, *[k.value for k in n.keywords], n.func]
                con_obj = any(es_obj(p) for p in partes)
                dest = self.destino(rel, n, fn) if hondo < 3 else None
                if con_obj and any(es_usr(p) for p in partes) and (dest is None or any(es_usr(p) and es_obj(p) for p in partes[:-1])):  # si el codigo esta a mano, se mira dentro en vez de fiarse
                    pon("dueno", n)
                if con_obj:
                    r["usa_id"] = True
                    if RX_CONSULTA_PY.search(_txt(n)):
                        r["directo"] = True
                if dest:
                    nombres = [a.arg for a in dest[1].args.posonlyargs + dest[1].args.args]
                    if id(dest[1]) in self.metodos and nombres[:1] in (["self"], ["cls"]):
                        nombres = nombres[1:]
                    pares = [*zip(nombres, n.args), *((k.arg, k.value) for k in n.keywords if k.arg)]
                    s = self.cuerpo(dest[0], dest[1], {a for a, v in pares if es_obj(v)}, {a for a, v in pares if es_usr(v)}, hondo + 1)
                    for k in ("sesion", "rol"):
                        if s[k]:
                            pon(k, n, s["rol_en"] if k == "rol" else "")
                    r["rol_duro"] |= s["rol_duro"]
                    if s["dueno"]:
                        pon("dueno", n, s["dueno_en"])
                    r["directo"] |= con_obj and s["directo"]
            if isinstance(n, ast.Subscript) and es_obj(n.slice):
                r["usa_id"] = r["directo"] = True
        return r

    # ---- guardas globales: before_request (Flask) y @app.middleware (FastAPI)
    def _globales(self) -> list[dict]:
        out = []
        for rel, var, nodo in self._middlewares_aio():
            fn = self.destino(rel, ast.Call(func=nodo, args=[], keywords=[]), None) if isinstance(nodo, (ast.Name, ast.Attribute)) else self.destino(rel, nodo, None) if isinstance(nodo, ast.Call) else None
            nombre = _nombre(nodo)
            if fn is None:
                if nombre and RX_AUTH_NOMBRE.search(nombre) and nombre not in ("session_middleware", "setup"):
                    out.append({"de": (rel, var), "sesion": False, "rol": False, "libres": set(), "cubre": set(), "donde": "", "duda": f"{nombre}: no se ha encontrado su codigo"})
                continue
            c = self.cuerpo(fn[0], fn[1], set(), set())
            duda = "" if c["sesion"] or c["rol"] else f"{nombre} habla de usuarios pero no se ve que corte el paso" if re.search(r"(?i)token|usuario|user|jwt|sesion|authoriz", _txt(fn[1])) else None
            if duda is not None:
                libres, cubre = self._que_rutas(*fn)
                out.append({"de": (rel, var), "sesion": c["sesion"], "rol": c["rol"], "libres": libres, "cubre": cubre, "donde": f"{fn[0]}:{fn[1].lineno}", "duda": duda})
        for lista in self.funcs.values():
            for rel, fn in lista:
                for d in fn.decorator_list:
                    f = d.func if isinstance(d, ast.Call) else d
                    if not isinstance(f, ast.Attribute) or f.attr not in ("before_request", "before_app_request", "middleware"):
                        continue
                    c = self.cuerpo(rel, fn, set(), set())
                    if not (c["sesion"] or c["rol"]):
                        if not (RX_CORTE.search(_txt(fn)) and RX_AUTH_NOMBRE.search(_txt(fn))):
                            continue
                        c["sesion"] = True
                    var = _objeto(f.value)
                    dueno = self.resolver(rel, var)
                    solo_suyo = f.attr == "before_request" and "Blueprint" in _txt(self.consts.get(dueno, ast.Constant(0)))
                    libres, cubre = self._que_rutas(rel, fn)
                    out.append({"de": dueno if solo_suyo else None, "sesion": c["sesion"], "rol": c["rol"], "libres": libres, "cubre": cubre,
                                "donde": f"{rel}:{fn.lineno}"})
        return out

    def _que_rutas(self, rel: str, fn) -> tuple[set, set]:
        """(libres, cubre): direcciones que la guarda deja pasar, o las unicas que mira."""
        libres, cubre = set(), set()
        for i in (x for x in ast.walk(fn) if isinstance(x, ast.If)):
            lits = set(_literales(i.test))
            t, partes = _txt(i.test), [i.test]
            for x in ast.walk(i.test):  # es_publica = request.path in PUBLICAS ; if not es_publica: ...
                v = next((y.value for y in ast.walk(fn) if isinstance(y, ast.Assign) and isinstance(x, ast.Name) and _txt(y.targets[0]) == x.id), None)
                if v is not None and "request." in _txt(v):
                    partes.append(v)
                    t = re.sub(rf"\b{x.id}\b", lambda _, v=v: f"({_txt(v)})", t)
            t = re.sub(r"not \((?=request\.)", "not request.path.startswith (", t)
            for x in (y for q in partes for y in ast.walk(q)):
                if isinstance(x, ast.Constant) and isinstance(x.value, str):
                    lits.add(x.value)
                if isinstance(x, ast.Name) and (rel, x.id) in self.consts:
                    lits |= set(_literales(self.consts[(rel, x.id)]))
            if not re.search(r"request\.(?:path|endpoint|url|blueprint)", t):
                continue
            corta = any(RX_CORTE.search(_txt(b)) for b in i.body)
            if re.search(r"\bnot in\b|not request\.\w+(?:\.path)?\.startswith|!=", t):
                libres |= lits if corta else set()
            elif not corta:
                if isinstance(i.body[-1], (ast.Return, ast.Pass)):  # sale antes de comprobar; un if que solo pone cabeceras no libra a nadie
                    libres |= lits
            elif RX_AUTH_NOMBRE.search(_txt(i)) or RX_ROL_NOMBRE.search(_txt(i)):
                cubre |= lits
        return libres, cubre

    # ---- aiohttp
    def _middlewares_aio(self) -> list[tuple[str, str, ast.AST]]:
        """(archivo, variable de la app, middleware) de web.Application(middlewares=[...]) y app.middlewares.append(...)."""
        out = []
        for rel, arbol in self.arboles.items():
            if not self._usa(rel, "aiohttp"):
                continue
            for n in ast.walk(arbol):
                if isinstance(n, (ast.Assign, ast.AnnAssign)) and isinstance(n.value, ast.Call) and _nombre(n.value) == "Application":
                    var = _txt(n.targets[0] if isinstance(n, ast.Assign) else n.target)
                    lista = next((k.value for k in n.value.keywords if k.arg == "middlewares"), None)
                    if isinstance(lista, ast.Name):
                        nom = lista.id
                        lista = next((y.value for y in ast.walk(arbol) if isinstance(y, ast.Assign) and _txt(y.targets[0]) == nom), None)
                    out += [(rel, var, x) for x in getattr(lista, "elts", [])]
                if isinstance(n, ast.Call) and re.search(r"\.middlewares\.(?:append|insert)$", _txt(n.func)) and n.args:
                    out.append((rel, _txt(n.func).rsplit(".middlewares", 1)[0], n.args[-1]))
        return out

    def _usa(self, rel: str, modulo: str) -> bool:
        return any(m.split(".")[0] == modulo or n == modulo for m, n in self.imports[rel].values())

    def _apps_aio(self) -> set[tuple]:
        return {(rel, _txt(n.targets[0] if isinstance(n, ast.Assign) else n.target)) for rel, a in self.arboles.items() if self._usa(rel, "aiohttp") for n in ast.walk(a)
                if isinstance(n, (ast.Assign, ast.AnnAssign)) and isinstance(n.value, ast.Call) and _nombre(n.value) == "Application"}

    def _aio(self, montajes: dict, globales: list[dict]) -> list[dict]:
        out, apps = [], self._apps_aio()

        def una(rel, clave, met, ruta, manejador, n):
            f = None
            if isinstance(manejador, ast.Lambda) or manejador is None:  # add_static o una lambda: sin comprobacion propia
                fn = ast.FunctionDef(name="", args=ast.arguments([], [], None, [], [], None, []), body=[ast.Expr(manejador.body)] if manejador else [], decorator_list=[], lineno=n.lineno)
            else:
                d = self.destino(rel, ast.Call(func=manejador, args=[], keywords=[]), None) if isinstance(manejador, (ast.Name, ast.Attribute)) else None
                fn = d[1] if d else None
                if d is None:
                    fn = ast.FunctionDef(name="", args=ast.arguments([], [], None, [], [], None, []), body=[], decorator_list=[], lineno=n.lineno)
                    f = "no se ha encontrado el codigo de " + (_txt(manejador)[:40] or "la ruta")
                else:
                    rel_fn = d[0]
                    out.append(self._ruta(rel_fn, fn, -1, n, ruta, met, {}, "aiohttp", montajes, globales, False, rel, clave, apps))
                    out[-1].update(rel=rel, n=n.lineno)
                    return
            x = self._ruta(rel, fn, -1, n, ruta, met, {}, "aiohttp", montajes, globales, False, rel, clave, apps)
            if f:
                x["perdido"], x["nota"] = True, x["nota"] or f
            out.append(x)

        for rel, arbol in self.arboles.items():
            if not self._usa(rel, "aiohttp") and ".router.add_" not in _txt(arbol):
                continue
            for n in ast.walk(arbol):
                if not (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)):
                    continue
                at, base = n.func.attr, _txt(n.func.value)
                cad = [x.value if isinstance(x, ast.Constant) and isinstance(x.value, str) else None for x in n.args]
                man = lambda i, n=n: n.args[i] if len(n.args) > i else next((k.value for k in n.keywords if k.arg == "handler"), ast.Constant(0))  # noqa: E731
                if base.endswith(("router", "resource")) and at.startswith("add_"):
                    app = self.resolver(rel, base.rsplit(".router", 1)[0]) if ".router" in base else (rel, base)
                    verbo = at[4:]
                    if verbo in AIO_VERBOS and cad and cad[0] is not None:
                        una(rel, app, verbo.upper(), cad[0], man(1), n)
                    elif verbo == "route" and len(cad) > 1 and cad[1] is not None:
                        una(rel, app, (cad[0] or "ANY").upper().replace("*", "ANY"), cad[1], man(2), n)
                    elif verbo == "static" and cad and cad[0] is not None:
                        una(rel, app, "GET", cad[0].rstrip("/") + "/{archivo}", None, n)
                    elif verbo not in ("routes", "resource", "subapp"):
                        self.sin_seguir.append(f"aiohttp: ruta que no se entiende ({rel}:{n.lineno})")
                    elif verbo == "resource":
                        self.sin_seguir.append(f"aiohttp: add_resource, mirar sus rutas a mano ({rel}:{n.lineno})")
                elif base in ("web", "aiohttp.web") and cad and at in AIO_VERBOS | {"route", "view", "static"}:
                    padre = next((c for c in ast.walk(arbol) if isinstance(c, ast.Call) and _nombre(c) == "add_routes" and any(x is n for x in ast.walk(c))), None)
                    app = self.resolver(rel, re.sub(r"\.router$", "", _txt(padre.func.value))) if padre else (rel, "?")
                    i = 1 if at == "route" else 0
                    if len(cad) <= i or cad[i] is None or at == "view":
                        self.sin_seguir.append(f"aiohttp: ruta con clase o direccion calculada ({rel}:{n.lineno})")
                        if at != "view" or cad[0] is None:
                            continue
                        una(rel, app, "ANY", cad[0], ast.Constant(0), n)
                        continue
                    una(rel, app, (cad[0] or "ANY").upper().replace("*", "ANY") if i else "GET" if at == "static" else at.upper(), cad[i].rstrip("/") + "/{archivo}" if at == "static" else cad[i], None if at == "static" else man(i + 1), n)
        return out

    @staticmethod
    def _casa(ruta: str, nombre: str, lits: set[str]) -> bool:
        return any(x == ruta or x == nombre or x.rpartition(".")[2] == nombre and "/" not in x or
                   (x.startswith("/") and len(x) > 1 and ruta.startswith(x)) for x in lits if x)

    def _montajes(self) -> dict[tuple, list[dict]]:
        """(archivo, var) del router hijo -> [{padre, prefijo, guardas}] segun register_blueprint / include_router."""
        out: dict[tuple, list[dict]] = {}
        for rel, arbol in self.arboles.items():
            for n in ast.walk(arbol):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("add_subapp", "add_routes"):  # aiohttp
                    sub = n.func.attr == "add_subapp"
                    hijo = n.args[1] if sub and len(n.args) > 1 else n.args[0] if n.args else None
                    if isinstance(hijo, (ast.Name, ast.Attribute)):
                        clave = self.resolver(rel, _objeto(hijo))
                        if sub and clave not in self._apps_aio():
                            self.sin_seguir.append(f"aiohttp: subaplicacion {clave[1]} montada en {rel}:{n.lineno}, sus permisos heredados no se han seguido")
                        out.setdefault(clave, []).append({"padre": self.resolver(rel, re.sub(r"\.router$", "", _txt(n.func.value))), "guardas": [],
                                                          "prefijo": n.args[0].value if sub and isinstance(n.args[0], ast.Constant) else ""})
                    elif sub:
                        self.sin_seguir.append(f"aiohttp: subaplicacion montada en {rel}:{n.lineno}, sin seguir")
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("register_blueprint", "include_router") and n.args:
                    kw = {k.arg: k.value for k in n.keywords}
                    p = kw.get("url_prefix") or kw.get("prefix")
                    out.setdefault(self.resolver(rel, _objeto(n.args[0])), []).append({
                        "padre": self.resolver(rel, _objeto(n.func.value)), "prefijo": p.value if isinstance(p, ast.Constant) and isinstance(p.value, str) else None,
                        "guardas": [(rel, g) for g in self._de_depends(kw.get("dependencies"))]})
        return out

    def _contexto(self, clave: tuple, montajes: dict, visto=()) -> tuple[str, list]:
        """(prefijo completo, guardas heredadas) de un router/blueprint/app."""
        prefijo, guardas = "", []
        v = self.consts.get(clave)
        propio = ""
        if isinstance(v, ast.Call):
            kw = {k.arg: k.value for k in v.keywords}
            p = kw.get("url_prefix") or kw.get("prefix")
            propio = p.value if isinstance(p, ast.Constant) and isinstance(p.value, str) else ""
            guardas += [(clave[0], g) for g in self._de_depends(kw.get("dependencies"))]
        for m in montajes.get(clave, [])[:1]:
            if m["padre"] in visto:
                break
            arriba, g = self._contexto(m["padre"], montajes, (*visto, clave))
            es_flask = "Blueprint" in _txt(v) if v is not None else False
            # Flask: el prefijo de register_blueprint sustituye al del Blueprint. FastAPI: se suman.
            propio = (m["prefijo"] if m["prefijo"] is not None else propio) if es_flask else (m["prefijo"] or "") + propio
            prefijo, guardas = arriba, guardas + g + m["guardas"]
        return prefijo + propio, guardas

    def rutas(self) -> list[dict]:
        montajes, globales, out = self._montajes(), self._globales(), []
        clase_mw = any(isinstance(n, ast.Call) and _nombre(n) == "add_middleware" and n.args and RX_AUTH_NOMBRE.search(_nombre(n.args[0]))
                       and _nombre(n.args[0]) != "SessionMiddleware" for a in self.arboles.values() for n in ast.walk(a))
        for rel, arbol in self.arboles.items():
            fuente = " ".join(m for m, _ in self.imports[rel].values()).lower()
            marco = "FastAPI" if "fastapi" in fuente else "Flask" if "flask" in fuente else "aiohttp"
            if not re.search("flask|fastapi|aiohttp", fuente):
                continue
            for fn in (n for n in ast.walk(arbol) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
                for i, d in enumerate(fn.decorator_list):
                    if not (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and d.func.attr in METODOS_PY):
                        continue
                    kw = {k.arg: k.value for k in d.keywords}
                    r = d.args[0] if d.args else kw.get("path") or kw.get("rule")
                    if not (isinstance(r, ast.Constant) and isinstance(r.value, str)) or (r.value and not r.value.startswith("/")):
                        continue
                    met = d.func.attr.upper()
                    if met in ("ROUTE", "API_ROUTE"):
                        met = "/".join(x.upper() for x in _literales(kw["methods"])) if "methods" in kw else "GET"
                    out.append(self._ruta(rel, fn, i, d, r.value, met or "GET", kw, marco, montajes, globales, clase_mw))
            for n in ast.walk(arbol):  # app.add_url_rule("/x", view_func=f)
                if isinstance(n, ast.Call) and _nombre(n) == "add_url_rule" and n.args and isinstance(n.args[0], ast.Constant):
                    kw = {k.arg: k.value for k in n.keywords}
                    vista = kw.get("view_func") or (n.args[2] if len(n.args) > 2 else None)
                    dest = self.funcion(rel, _nombre(vista)) if isinstance(vista, (ast.Name, ast.Attribute)) else None
                    met = "/".join(x.upper() for x in _literales(kw["methods"])) if "methods" in kw else "GET"
                    if dest:
                        f = self._ruta(dest[0], dest[1], -1, n, str(n.args[0].value), met, kw, marco, montajes, globales, clase_mw, rel)
                    else:
                        f = fila(met, str(n.args[0].value), rel, n.lineno, marco, perdido=True, nota="vista hecha con una clase: no se ha seguido")
                    out.append(f)
        return out + self._aio(montajes, globales)

    def _ruta(self, rel, fn, i, d, ruta, met, kw, marco, montajes, globales, clase_mw, rel_reg=None, clave=None, apps=None) -> dict:
        reg = rel_reg or rel
        clave = clave or self.resolver(reg, _objeto(d.func.value))
        cadena = [clave]  # la app y las que la montan: los middlewares del padre tambien valen para la hija
        while cadena[-1] in montajes and montajes[cadena[-1]][0]["padre"] not in cadena:
            cadena.append(montajes[cadena[-1]][0]["padre"])
        if marco == "aiohttp":
            apps = apps if apps is not None else self._apps_aio()
            if not set(cadena) & apps and len(apps) == 1:  # def rutas(app): la app viene de fuera y solo hay una
                cadena += list(apps)
        prefijo, heredadas = self._contexto(clave, montajes)
        ruta = unir(prefijo, ruta)
        f = fila(met, ruta, rel, fn.lineno if i < 0 else d.lineno, marco)

        def suma(s, rol, donde):
            f["sesion"] |= s
            f["rol"] |= rol
            if (s or rol) and not f["donde"]:
                f["donde"] = donde

        for j, x in enumerate(fn.decorator_list):
            es_ruta = isinstance(x, ast.Call) and isinstance(x.func, ast.Attribute) and x.func.attr in METODOS_PY
            if x is d or es_ruta:
                continue
            s, rol, nota = self.guarda(rel, x)
            if (s or rol) and i >= 0 and j < i:  # por encima de @app.route: el servidor registra la funcion sin proteger
                f["nota"] = f"@{_nombre(x)} esta por encima de la ruta y no protege: ponerlo debajo"
                continue
            f["nota"] = f["nota"] or nota
            suma(s, rol, f"{rel}:{x.lineno}")
        usuarios = set()
        a = fn.args
        pos = a.posonlyargs + a.args
        defs = [None] * (len(pos) - len(a.defaults)) + list(a.defaults)
        for arg, df in [*zip(pos, defs), *zip(a.kwonlyargs, a.kw_defaults)]:
            for dep in self._de_depends(df) + self._de_depends(arg.annotation):
                s, rol, nota = self.guarda(rel, dep)
                f["nota"] = f["nota"] or nota
                if s or rol:
                    usuarios.add(arg.arg)
                suma(s, rol, f"{rel}:{arg.lineno}")
        for g_rel, dep in [(reg, x) for x in self._de_depends(kw.get("dependencies"))] + heredadas:
            s, rol, nota = self.guarda(g_rel, dep)
            f["nota"] = f["nota"] or nota
            suma(s, rol, f"{g_rel}:{dep.lineno}")
        ids = set(ids_de(ruta))
        if marco == "FastAPI":
            ids |= {x.arg for x in pos + a.kwonlyargs if RX_NOMBRE_ID.match(x.arg) and x.arg not in usuarios}
        c = self.cuerpo(rel, fn, ids, usuarios)
        for g in globales:
            if g["de"] and g["de"] not in cadena:
                if marco == "aiohttp" and not set(cadena) & apps:
                    f["perdido"], f["nota"] = True, "no se sabe a que app pertenece, y alguna lleva middleware de sesion"
                continue
            if self._casa(ruta, fn.name, g["libres"]) or (g["cubre"] and not self._casa(ruta, fn.name, g["cubre"])):
                continue
            if g.get("duda"):
                f["perdido"], f["nota"] = True, f["nota"] or f"middleware {g['duda']}"
            suma(g["sesion"], g["rol"], g["donde"])
        suma(c["sesion"], c["rol"], c["donde"])
        f.update(dueno=c["dueno"], rol_duro=c["rol_duro"], usa_id=c["usa_id"], directo=c["directo"], ids=sorted(ids | c["ids"]))
        if c["dueno"] and not c["rol_duro"]:
            f["donde"] = c["dueno_en"]
        elif c["rol"]:
            f["donde"] = c["rol_en"]
        if clase_mw and not (f["sesion"] or f["rol"] or f["dueno"]):
            f["perdido"], f["nota"] = True, f["nota"] or "hay un middleware de sesion hecho con una clase: no se ha seguido"
        return f


# ----------------------------------------------------------------------------------------------------------------------
# JavaScript / TypeScript: Express y Next (texto con parentesis casados; no hay analizador de JS en la libreria estandar)
# ----------------------------------------------------------------------------------------------------------------------
def limpiar_js(t: str) -> tuple[str, str]:
    """(sin comentarios, sin comentarios ni textos), las dos con las mismas posiciones que el original."""
    cod, mudo = list(t), list(t)
    i, n, ant = 0, len(t), ""

    def borra(lista, a, b):
        for k in range(a, min(b, n)):
            if lista[k] != "\n":
                lista[k] = " "

    while i < n:
        c = t[i]
        if t.startswith("//", i) or t.startswith("/*", i):
            j = t.find("\n", i) if t[i + 1] == "/" else t.find("*/", i) + 2
            j = n if j < 2 else j
            borra(cod, i, j)
            borra(mudo, i, j)
            i = j
            continue
        if c in "'\"`" or (c == "/" and (ant in "(,=:[!&|?{};" or re.search(r"\breturn\s*$", t[max(0, i - 8):i]))):
            j, clase = i + 1, False
            while j < n and (t[j] != c or clase):
                if t[j] == "\\":
                    j += 1
                elif c == "/" and t[j] in "[]":
                    clase = t[j] == "["
                elif t[j] == "\n" and c != "`":
                    break
                j += 1
            borra(mudo, i + 1, j)
            i, ant = j + 1, c
            continue
        if not c.isspace():
            ant = c
        i += 1
    return "".join(cod), "".join(mudo)


def _cierra(mudo: str, abre: int) -> int:
    par, pila = {"(": ")", "[": "]", "{": "}"}, []
    for i in range(abre, len(mudo)):
        c = mudo[i]
        if c in par:
            pila.append(par[c])
        elif pila and c == pila[-1]:
            pila.pop()
            if not pila:
                return i
    return -1


def _args(mudo: str, abre: int) -> list[tuple[int, int]]:
    fin = _cierra(mudo, abre)
    if fin < 0:
        return []
    out, ini, i = [], abre + 1, abre + 1
    while i < fin:
        if mudo[i] in "([{":
            i = _cierra(mudo, i)
            if i < 0:
                return []
        elif mudo[i] == ",":
            out.append((ini, i))
            ini = i + 1
        i += 1
    out.append((ini, fin))
    return [(a, b) for a, b in out if mudo[a:b].strip()]


def _sentencias(cod: str, mudo: str, ini: int, fin: int) -> list[tuple[int, str]]:
    out, pila, a, i = [], [], ini, ini

    def corta(b):
        nonlocal a
        if mudo[a:b].strip():
            p = a + len(cod[a:b]) - len(cod[a:b].lstrip())
            out.append((p, cod[a:b].strip()))
        a = b + 1

    while i < fin:
        c = mudo[i]
        if c == "{":
            antes = mudo[max(ini, i - 40):i].rstrip()
            bloque = antes.endswith((")", "=>", "else", "try", "finally", "do", "{", "}", ";")) or not antes
            pila.append("b" if bloque else "o")
            if bloque:
                corta(i)
        elif c in "([":
            pila.append("p")
        elif c in ")]}" and pila:
            if pila.pop() == "b":
                corta(i)
        elif c == ";" or (c == "\n" and (not pila or pila[-1] == "b") and not re.match(r"\s*[.?:&|]", mudo[i:i + 60])
                          and not mudo[a:i].rstrip().endswith(("=", "=>", "&&", "||", ",", "(", "+", "?"))):
            corta(i)
        i += 1
    corta(fin)
    return out


RX_USR_JS = re.compile(r"\breq(?:uest)?\.(?:user|usuario|auth|session|userId|usuarioId|uid)\b|\b(?:session|sesion)\??\.(?:user|uid|userId|usuario|id)\b|"
                       r"\bctx\.state\.user\b|\bres\.locals\.(?:user|usuario)\b|\bcurrentUser\b|\busuarioActual\b")
RX_DA_USR_JS = re.compile(r"\b(?:auth|getServerSession|getSession\w*|get\w*User\w*|verifyToken|requireUser|requireAuth|currentUser|getToken|getCurrentUser|"
                          r"verifyIdToken|usuarioActual|obtenerSesion|leerSesion|verifySession)\s*\(|\bjwt\.verify\s*\(")
RX_ID_JS = re.compile(r"\b(?:req(?:uest)?|ctx|context|c)\.params\b(?:\.\w+)?|\(await\s+params\)\.\w+|\bparams\.\w+|"
                      r"\b(?:req|request)\.(?:query|body)\.(?:id|uuid|\w+(?:_id|Id))\b|searchParams\.get\(\s*['\"](?:id|uuid|\w+(?:_id|Id))['\"]\s*\)")
RX_CORTE_JS = re.compile(r"\b40[134]\b|\bthrow\b|redirect\(|(?i:forbidden|unauthorized|notFound)\s*\(|\bsendStatus\(")
RX_ASIGNA = re.compile(r"^(?:const|let|var)\s+(\{[^=]*\}|\[[^=]*\]|\w+)(?:\s*:\s*[^=]+)?\s*=\s*(.*)", re.S)
RX_CONSULTA_JS = re.compile(r"(?i)\.(?:find\w*|query|execute|eq|get|delete\w*|update\w*|destroy|remove|where|select|all|run|one|doc|set)\s*[(`]|\w\[")
RX_SALIDA_JS = re.compile(r"\b(?:res|reply)\.(?:json|send|render|status|end|redirect)\(|\bconsole\.|\blog(?:ger)?\.|\b(?:NextResponse|Response)\.(?:json|redirect)\(")
RX_FUNCION_JS = re.compile(r"\bfunction\s+(\w+)\s*\(|\b(?:const|let|var|exports\.|module\.exports\.)\s*(\w+)\s*(?::[^=\n]+)?=\s*(?:async\s*)?(?:function\s*\w*\s*)?(?=\(|\w+\s*=>)|"
                           r"(?m:^\s*(?:(?:static|public|private|readonly)\s+)*(?:async\s+)?(\w+)\s*(?:=\s*(?:async\s*)?(?=\([^()\n]*\)\s*(?::[^=\n]+)?=>)|(?=\([^()\n]*\)\s*(?::[^{\n]+)?\{)))")
PALABRAS_JS = {"if", "for", "while", "switch", "catch", "return", "function"}
RX_ROUTER = re.compile(r"\b(?:const|let|var)\s+(\w+)(?:\s*:\s*[\w.]+)?\s*=\s*(?:new\s+)?(?:\w*[eE]xpress\w*(?:\.Router)?|\w*Router)\s*\(")
RX_VERBO = re.compile(r"\b(\w+)\s*\.\s*(get|post|put|patch|delete|all)\s*(\()")
RX_OTRO_JS = re.compile(r"""(?:from\s+|require\(\s*)['"](hono|fastify|koa|@koa/router|koa-router|elysia|itty-router|@hapi/hapi)\b""")


class Js:
    def __init__(self, archivos):
        self.f = {rel: limpiar_js(t) for rel, ext, t in archivos if ext in R.JS_ and ext not in (".vue", ".svelte") and not R._es_test(rel)}
        self.funcs: dict[str, list] = {}
        self.alias: dict[str, dict[str, str]] = {}
        for rel, (cod, mudo) in self.f.items():
            for m in RX_FUNCION_JS.finditer(mudo):
                nom = m.group(1) or m.group(2) or m.group(3)
                if nom in PALABRAS_JS:
                    continue
                tramo = self._tramo_funcion(mudo, m.end() - 1 if m.group(1) else m.end())
                if tramo:
                    self.funcs.setdefault(nom, []).append((rel, m.start(), *tramo))
            al = self.alias[rel] = {}
            for m in re.finditer(r"""(?:const|let|var)\s+(\{[^}]*\}|\w+)\s*=\s*require\(\s*['"]([^'"]+)['"]\s*\)|import\s+([\w*{},\s]+?)\s+from\s+['"]([^'"]+)['"]""", cod):
                destino = self._archivo(rel, m.group(2) or m.group(4))
                if destino:
                    for x in re.findall(r"\w+", re.sub(r"\w+\s+as\s+|\w+\s*:\s*", "", m.group(1) or m.group(3))):
                        al[x] = destino

    def _archivo(self, rel: str, mod: str) -> str | None:
        if mod.startswith("@/") or mod.startswith("~/"):
            bases = [mod[2:], "src/" + mod[2:]]
        elif mod.startswith("."):
            bases = [os.path.normpath(os.path.join(os.path.dirname(rel), mod)).replace("\\", "/")]
        else:
            return None
        for b in bases:
            b = re.sub(r"\.(?:js|ts|mjs|cjs)$", "", b)
            for cola in (".js", ".ts", ".mjs", ".cjs", ".tsx", ".jsx", "/index.js", "/index.ts"):
                if b + cola in self.f:
                    return b + cola
        return None

    @staticmethod
    def _tramo_funcion(mudo: str, pos: int) -> tuple[int, int, str] | None:
        """(ini, fin, parametros) del cuerpo de la funcion cuyos parametros empiezan en pos (o 'x =>')."""
        m = re.compile(r"\s*(?:async\s+)?(?:function\s*\w*\s*)?").match(mudo, pos)
        p = m.end()
        if p < len(mudo) and mudo[p] == "(":
            c = _cierra(mudo, p)
            if c < 0:
                return None
            pars, q = mudo[p + 1:c], c + 1
        else:
            m = re.compile(r"\w+").match(mudo, p)
            if not m:
                return None
            pars, q = m.group(), m.end()
        m = re.compile(r"\s*(?::[^={]*(?:\{[^}]*\}[^={]*)?)?\s*(=>)?\s*").match(mudo, q)
        q = m.end()
        if q < len(mudo) and mudo[q] == "{":
            fin = _cierra(mudo, q)
            return (q + 1, fin, pars) if fin > 0 else None
        if m.group(1):
            fin = q
            while fin < len(mudo) and mudo[fin] not in ",;)\n":
                fin = _cierra(mudo, fin) + 1 if mudo[fin] in "([{" else fin + 1
                if fin <= 0:
                    return None
            return q, fin, pars
        return None

    def funcion(self, rel: str, nombre: str):
        c = self.funcs.get(nombre, [])
        dest = self.alias.get(rel, {}).get(nombre)
        for sitio in (rel, dest):
            for x in c:
                if x[0] == sitio:
                    return x
        return c[0] if len(c) == 1 else None

    def linea(self, rel: str, pos: int) -> int:
        return self.f[rel][0].count("\n", 0, pos) + 1

    def guarda(self, rel: str, texto: str, hondo: int = 0) -> dict:
        """Que comprueba un middleware escrito como `auth`, `requireRole('admin')`, `x.auth` o una funcion en el sitio."""
        nada = {"sesion": False, "rol": False, "nota": "", "libres": set(), "cubre": set()}
        t = texto.strip()
        m = re.match(r"([\w.]+)\s*(\()?", t)
        if not m or t.startswith(("async", "function", "(")):
            return nada
        nombre = m.group(1).split(".")[-1]
        if re.match(r"(?:express|cors|helmet|session|cookieSession|cookieParser|bodyParser|morgan|passport\.(?:session|initialize)|multer|upload)\b", t) or RX_NO_GUARDA.search(nombre):
            return nada
        parece, rol = bool(RX_AUTH_NOMBRE.search(nombre)), bool(RX_ROL_NOMBRE.search(t))
        fn = self.funcion(rel, nombre)
        if fn is None:
            return {**nada, "sesion": parece or rol, "rol": rol}
        cuerpo, mudo = self.f[fn[0]][0][fn[2]:fn[3]], self.f[fn[0]][1][fn[2]:fn[3]]
        habla = parece or rol or bool(RX_USR_JS.search(cuerpo) or RX_DA_USR_JS.search(cuerpo) or re.search(r"(?i)authorization|\bjwt\b", cuerpo))
        corta = bool(RX_CORTE_JS.search(cuerpo) or re.search(r"\bnext\(\s*[^\s)]", mudo) or re.search(r"\.(?:end|protect)\(", cuerpo))
        if habla and not corta:
            return {**nada, "nota": f"{nombre} ({fn[0]}:{self.linea(fn[0], fn[1])}) parece proteger pero no corta el paso a nadie"}
        libres, cubre = self._excepciones(fn[0], fn[2], fn[3])
        return {"sesion": habla and corta, "rol": habla and corta and (rol or bool(RX_ROL_NOMBRE.search(cuerpo))), "nota": "", "libres": libres, "cubre": cubre}

    def _excepciones(self, rel: str, ini: int, fin: int) -> tuple[set, set]:
        """Rutas que una guarda global deja pasar (libres) o las unicas que mira (cubre)."""
        cod, mudo = self.f[rel]
        libres, cubre = set(), set()
        ss = _sentencias(cod, mudo, ini, fin)
        for i, (_, s) in enumerate(ss):
            if not s.startswith(("if", "else if")) or not re.search(r"\.(?:path|pathname|originalUrl|url)\b|\bpath(?:name)?\b|is\w*Route\(", s):
                continue
            lits = set(re.findall(r"['\"`](/[^'\"`]*)['\"`]", s))
            for v in set(re.findall(r"\b\w+\b", s)):
                m = re.search(rf"\b(?:const|let|var)\s+{v}\s*=\s*(?:new\s+Set\()?(?:createRouteMatcher\()?\s*\[([^\]]*)\]", cod)
                if m:
                    lits |= set(re.findall(r"['\"`]([^'\"`]+)['\"`]", m.group(1)))
            negado = re.search(r"!\s*(?:\w+\.)*\w*(?:includes|has|some|startsWith|Public\w*|Publica\w*)\b|!\s*\w+\.(?:includes|has|some)\(|!\s*[\w.]+\.startsWith|!==|!=", s)
            corta = RX_CORTE_JS.search(" ".join(x for _, x in ss[i:i + 3])) and not re.search(r"next\(\s*\)", " ".join(x for _, x in ss[i:i + 2]))
            (libres if negado or not corta else cubre).update(lits)
        return libres, cubre

    @staticmethod
    def _casa(ruta: str, lits: set[str]) -> bool:
        for x in lits:
            base = re.sub(r"\(\.\*\)|/?:path\*|\*+$", "", x).rstrip("/")
            if x == ruta or (base and (ruta == base or ruta.startswith(base + "/"))):
                return True
        return False

    def cuerpo(self, rel: str, ini: int, fin: int, pars: str, ids: set[str], hondo: int = 0) -> dict:
        cod, mudo = self.f[rel]
        r = {"sesion": False, "rol": False, "dueno": False, "usa_id": False, "directo": False, "rls": False, "donde": "", "dueno_en": "", "ids": set()}
        usr, obj = set(), set(ids)
        ss = _sentencias(cod, mudo, ini, fin)

        def toca(s, nombres, rx):
            return bool(rx.search(s) or any(re.search(rf"(?<![.\w]){re.escape(x)}\b(?!\s*:(?!:))", s) for x in nombres))

        def pon(k, pos):
            r[k] = True
            sitio = f"{rel}:{self.linea(rel, pos)}"
            if k == "dueno":
                r["dueno_en"] = r["dueno_en"] or sitio
            r["donde"] = r["donde"] or sitio

        for i, (pos, s) in enumerate(ss):
            con_usr, con_obj = toca(s, usr, RX_USR_JS), toca(s, obj, RX_ID_JS)
            for m in re.finditer(r"\b(?:query|body)\.(\w+)|searchParams\.get\(\s*['\"](\w+)", s):
                if RX_NOMBRE_ID.match(m.group(1) or m.group(2)):
                    r["ids"].add(m.group(1) or m.group(2))
            m = RX_ASIGNA.match(s)
            if m:
                diana, valor = m.group(1), m.group(2)
                nombres = re.findall(r"\w+", re.sub(r"\w+\s*:\s*(?=[\w{])", "", diana))
                usr.difference_update(nombres)
                obj.difference_update(nombres)
                da_id = toca(valor, obj, RX_ID_JS) or re.match(r"(?:await\s+)?(?:(?:req|request|ctx|context|props)\.)?params\b", valor)
                if re.match(r"(?:await\s+)?(?:req|request)\.(?:query|body|json\(\))", valor) and diana.startswith("{"):
                    nombres = [x for x in nombres if RX_NOMBRE_ID.match(x)]
                    da_id = bool(nombres)
                    r["ids"].update(nombres)
                if da_id:
                    obj.update(x for x in nombres if x.lower() not in NO_ID | CON_TOKEN)
                elif con_usr or RX_DA_USR_JS.search(valor):
                    usr.update(nombres)
                    con_usr = True
            luego = " ; ".join(x for _, x in ss[i:i + 3])
            if s.startswith(("if", "else if")) or "&&" in s or "||" in s or "??" in s:
                if RX_CORTE_JS.search(luego):
                    if con_usr or RX_DA_USR_JS.search(s):
                        pon("sesion", pos)
                    if RX_ROL_NOMBRE.search(re.sub(r"['\"`]/[^'\"`]*['\"`]", "", s)):
                        pon("rol", pos)
            if re.search(r"\bauth\.protect\(|\brequire(?:User|Auth|Session)\(", s) and not m:
                pon("sesion", pos)
            es_salida = RX_SALIDA_JS.search(s) and not re.search(r"\bawait\b", s)
            if con_usr and con_obj and not es_salida:
                pon("dueno", pos)
            if con_obj and not (m and re.match(r"(?:await\s+)?(?:(?:req|request|ctx|context)\.)?(?:params|query|body)\b[\w.]*$", m.group(2))):
                r["usa_id"] = True
                if RX_CONSULTA_JS.search(re.sub(RX_ID_JS, "ID", s)):
                    r["directo"] = True
                    r["rls"] |= bool(re.search(r"(?i)\bsupabase\w*\s*\n?\s*\.from\(", s)) and "admin" not in s.lower()
            if hondo == 0:
                for mm in re.finditer(r"\b(\w+)\s*\(", s):
                    if mm.group(1) in PALABRAS_JS or RX_SALIDA_JS.match(s[max(0, mm.start() - 4):]):
                        continue
                    dest = self.funcion(rel, mm.group(1))
                    if not dest or (dest[0] == rel and dest[2] <= pos <= dest[3]):
                        continue
                    sub = self.cuerpo(dest[0], dest[2], dest[3], dest[4], set(re.findall(r"\w+", dest[4])) - {"req", "res", "db", "next"} if con_obj else set(), 1)
                    for k in ("sesion", "rol"):
                        if sub[k]:
                            pon(k, pos)
                    if con_obj and sub["dueno"]:
                        pon("dueno", pos)
                    r["directo"] |= con_obj and sub["directo"]
        return r

    def _aplica(self, f: dict, c: dict) -> None:
        f["sesion"] |= c["sesion"]
        f["rol"] |= c["rol"]
        f["donde"] = c["dueno_en"] or f["donde"] or c["donde"]
        f["ids"] = sorted(set(ids_de(f["ruta"])) | c["ids"])
        for k in ("dueno", "usa_id", "directo", "rls"):
            f[k] |= c[k]

    def _manejador(self, f: dict, rel: str, a: int, b: int) -> None:
        """Analiza el ultimo argumento de la ruta: funcion en el sitio, nombre, o envoltorio(handler)."""
        cod, mudo = self.f[rel]
        a += len(mudo[a:b]) - len(mudo[a:b].lstrip())
        t = mudo[a:b].strip()
        if re.match(r"(?:async\s+)?function\b|(?:async\s*)?\(|(?:async\s+)?\w+\s*=>", t):
            tr = self._tramo_funcion(mudo, a)
            if tr:
                self._aplica(f, self.cuerpo(rel, tr[0], tr[1], tr[2], set()))
                return
        m = re.match(r"([\w.]+)\.bind\s*\(", t) or re.match(r"([\w.]+)\s*(\()?", t)
        if m and m.lastindex == 2:  # asyncHandler(fn), withAuth(fn)
            g = self.guarda(rel, cod[a:a + m.end(1)])
            f["sesion"] |= g["sesion"]
            f["rol"] |= g["rol"]
            if g["sesion"] or g["rol"]:
                f["donde"] = f["donde"] or f"{rel}:{self.linea(rel, a)}"
            dentro = _args(mudo, a + m.end() - 1)
            if dentro:
                tramo = next((x for x in dentro if re.match(r"\s*(?:async\b|function\b|\()", mudo[x[0]:x[1]])), dentro[-1])
                self._manejador(f, rel, *tramo)
            return
        nombre = m.group(1) if m else ""
        fn = self.funcion(rel, nombre.split(".")[-1])
        obj = self.alias.get(rel, {}).get(nombre.split(".")[0])
        if obj:
            fn = next((x for x in self.funcs.get(nombre.split(".")[-1], []) if x[0] == obj), fn)
        if fn:
            self._aplica(f, self.cuerpo(fn[0], fn[2], fn[3], fn[4], set()))
        else:
            f["perdido"], f["nota"] = True, f["nota"] or f"no se ha encontrado el codigo de {nombre[:40] or 'la ruta'}"

    # ---- Express
    def _uso(self, rel: str) -> list[dict]:
        """Cada X.use(...): {var, pos, ruta, args:[texto]}"""
        cod, mudo = self.f[rel]
        out = []
        for m in re.finditer(r"\b(\w+)\s*\.\s*use\s*(\()", mudo):
            args = [cod[a:b].strip() for a, b in _args(mudo, m.start(2))]
            ruta = ""
            if args and args[0][:1] in "'\"`":
                ruta = args.pop(0)[1:-1]
            planos = []
            for x in args:
                planos += [y.strip() for y in x[1:-1].split(",")] if x.startswith("[") else [x]
            out.append({"var": m.group(1), "pos": m.start(), "ruta": ruta, "args": planos})
        return out

    def _guardas_de(self, rel: str, textos: list[str], ruta: str, donde: str) -> list[dict]:
        out = []
        for t in textos:
            g = self.guarda(rel, t)
            if g["libres"] and self._casa(ruta, g["libres"]) or g["cubre"] and not self._casa(ruta, g["cubre"]):
                continue
            if g["sesion"] or g["rol"] or g["nota"]:
                out.append({**g, "donde": donde})
        return out

    def express(self) -> list[dict]:
        routers, usos, montado = {}, {}, {}
        for rel, (cod, mudo) in self.f.items():
            if RX_OTRO_JS.search(cod):
                continue
            conocidos = {m.group(1) for m in RX_ROUTER.finditer(mudo)}
            conocidos |= set(re.findall(r"[(,]\s*(app|router|server)\s*(?=[,):])", mudo)) if not conocidos else set()
            if conocidos:
                routers[rel], usos[rel] = conocidos, self._uso(rel)
        for rel, lista in usos.items():
            for u in lista:
                for t in u["args"]:
                    m = re.match(r"require\(\s*['\"]([^'\"]+)", t)
                    base = re.match(r"\w+", t)
                    dest = self._archivo(rel, m.group(1)) if m else self.alias[rel].get(base.group()) if base else None
                    if dest in routers:
                        montado.setdefault((dest, None), []).append((rel, u))
                    elif base and base.group() in routers[rel] and t == base.group() and t != u["var"]:
                        montado.setdefault((rel, t), []).append((rel, u))

        def contextos(rel, var, pos, ruta, visto=()) -> list[tuple[str, list]]:
            """[(ruta completa, guardas)] subiendo por los app.use()."""
            propias = []
            for u in usos[rel]:
                if u["var"] == var and u["pos"] < pos and (not u["ruta"] or self._casa(ruta, {u["ruta"]})):
                    propias.append(u)
            arriba = montado.get((rel, var)) or [x for x in montado.get((rel, None), []) if x[0] != rel]
            res = []
            for r2, u in ([] if (rel, var) in visto else arriba[:3]):
                for completa, gs in contextos(r2, u["var"], u["pos"], unir(u["ruta"], ruta), (*visto, (rel, var))):
                    sitio = f"{r2}:{self.linea(r2, u['pos'])}"
                    res.append((completa, gs + self._guardas_de(r2, u["args"], completa, sitio)))
            res = res or [(ruta, [])]
            return [(c, gs + [g for u in propias for g in self._guardas_de(rel, u["args"], c, f"{rel}:{self.linea(rel, u['pos'])}")]) for c, gs in res]

        out = []
        for rel, vars_ in routers.items():
            cod, mudo = self.f[rel]
            sitios = []
            for m in RX_VERBO.finditer(mudo):
                if m.group(1) not in vars_:
                    continue
                args = _args(mudo, m.start(3))
                if len(args) >= 2 and cod[args[0][0]:args[0][1]].strip()[:1] in "'\"`":
                    sitios.append((m.group(1), m.group(2), m.start(), cod[args[0][0]:args[0][1]].strip()[1:-1], args[1:]))
            for m in re.finditer(r"\b(\w+)\s*\.\s*route\s*(\()", mudo):  # router.route('/x').get(auth, h).post(h)
                if m.group(1) not in vars_:
                    continue
                p = _cierra(mudo, m.start(2))
                ruta = cod[m.start(2) + 1:p].strip()[1:-1]
                while mm := re.compile(r"\s*\.\s*(get|post|put|patch|delete|all)\s*(\()").match(mudo, p + 1):
                    sitios.append((m.group(1), mm.group(1), mm.start(1), ruta, _args(mudo, mm.start(2))))
                    p = _cierra(mudo, mm.start(2))
            for var, met, pos, ruta, args in sitios:
                for completa, gs in contextos(rel, var, pos, unir(ruta)):
                    f = fila("ANY" if met == "all" else met.upper(), completa, rel, self.linea(rel, pos), "Express")
                    medio = []
                    for a, b in args[:-1]:
                        t = cod[a:b].strip()
                        medio += [y.strip() for y in t[1:-1].split(",")] if t.startswith("[") else [t]
                    for g in self._guardas_de(rel, medio, completa, f"{rel}:{f['n']}") + gs:
                        f["sesion"] |= g["sesion"]
                        f["rol"] |= g["rol"]
                        f["nota"] = f["nota"] or g["nota"]
                        f["donde"] = f["donde"] or (g["donde"] if g["sesion"] or g["rol"] else "")
                    if args:
                        self._manejador(f, rel, *args[-1])
                    out.append(f)
        return out

    # ---- Next
    def next(self) -> list[dict]:
        out, global_ = [], None
        for rel, (cod, mudo) in self.f.items():
            if re.fullmatch(r"(?:src/)?(?:middleware|proxy)\.(?:ts|js|mjs)", rel):
                protege = re.search(r"\bwithAuth\b|export\s+default\s+auth\b|\.protect\(", cod)
                habla = RX_AUTH_NOMBRE.search(cod) and RX_CORTE_JS.search(cod)
                if protege or habla:
                    m = re.search(r"matcher\s*:\s*(\[[^\]]*\]|['\"`][^'\"`]*['\"`])", cod)
                    libres, cubre = self._excepciones(rel, 0, len(cod))
                    global_ = {"donde": f"{rel}:1", "matcher": re.findall(r"['\"`]([^'\"`]+)['\"`]", m.group(1)) if m else [], "libres": libres, "cubre": cubre}
        for rel, (cod, mudo) in self.f.items():
            app, pages = R.RE_NEXT_APP.search(rel), R.RE_NEXT_PAGES.search(rel)
            if app:
                ruta = "/" + "/".join(t for t in app.group(1).split("/") if t and not re.fullmatch(r"\(.*\)|@.*", t))
                sitios = []
                for m in re.finditer(r"\bexport\s+(?:(?:async\s+)?function\s+(GET|POST|PUT|PATCH|DELETE)\s*(?=\()|const\s+(GET|POST|PUT|PATCH|DELETE)\s*(?::[^=\n]+)?=\s*)", mudo):
                    sitios.append((m.group(1) or m.group(2), m.start(), m.end(), bool(m.group(1))))
                for m in re.finditer(r"\bexport\s*\{([^}]*)\}", mudo):
                    for x, y in re.findall(r"(\w+)\s+as\s+(GET|POST|PUT|PATCH|DELETE)", m.group(1)):
                        sitios.append((y, m.start(), x, None))
            elif pages:
                ruta = "/api/" + re.sub(r"(?:^|/)index$", "", pages.group(1))
                mets = sorted(set(re.findall(r"['\"](GET|POST|PUT|PATCH|DELETE)['\"]", cod))) or ["ANY"]
                m = re.search(r"\bexport\s+default\s+|\bmodule\.exports\s*=\s*", mudo)
                sitios = [("/".join(mets), m.start(), m.end(), False)] if m else []
            else:
                continue
            for met, pos, ini, es_fn in sitios:
                f = fila(met, ruta.rstrip("/") or "/", rel, self.linea(rel, pos), "Next")
                tr = self._tramo_funcion(mudo, ini) if es_fn else None
                if tr:
                    self._aplica(f, self.cuerpo(rel, *tr, set()))
                elif isinstance(ini, str):
                    fn = self.funcion(rel, ini)
                    if fn:
                        self._aplica(f, self.cuerpo(fn[0], fn[2], fn[3], fn[4], set()))
                    else:
                        f["perdido"], f["nota"] = True, f"no se ha encontrado el codigo de {ini}"
                else:
                    self._manejador(f, rel, ini, len(mudo))
                if global_ and self._matcher(f["ruta"], global_["matcher"]) and not self._casa(f["ruta"], global_["libres"]) \
                        and (not global_["cubre"] or self._casa(f["ruta"], global_["cubre"])):
                    f["sesion"], f["donde"] = True, f["donde"] or global_["donde"]
                out.append(f)
        return out

    @staticmethod
    def _matcher(ruta: str, patrones: list[str]) -> bool:
        if not patrones:
            return True
        for p in patrones:
            rx = re.sub(r"/:\w+\*", "(?:/.*)?", p)
            rx = re.sub(r"/:\w+\+", "/.+", rx)
            rx = re.sub(r"(?<![?(]):\w+", "[^/]+", rx)
            try:
                if re.fullmatch(rx, ruta):
                    return True
            except re.error:
                return True  # patron raro: se da por cubierta la ruta solo si ademas la guarda corta (lo dice la nota)
        return False


# ----------------------------------------------------------------------------------------------------------------------
# Laravel (con las mismas piezas que el revisor de construccion)
# ----------------------------------------------------------------------------------------------------------------------
RX_VERBO_L = re.compile(r"(?:Route::|->)(get|post|put|patch|delete|any|match|resource|apiResource|view|options)\s*(\()")
RX_BUSCA_L = re.compile(r"(?:where|find\w*|firstWhere)\s*\(\s*(?:['\"]id['\"]\s*,\s*)?\$\w+", re.I)
RECURSO = [("index", "GET", ""), ("create", "GET", "/create"), ("store", "POST", ""), ("show", "GET", "/{id}"), ("edit", "GET", "/{id}/edit"),
           ("update", "PUT", "/{id}"), ("destroy", "DELETE", "/{id}")]


class Laravel(PHP.ReglasPHP):
    def __init__(self, archivos):
        self.textos = {rel: t for rel, ext, t in archivos if ext == ".php"}
        self.archivos = sorted(self.textos)

    def leer(self, rel: str) -> str:
        return self.textos.get(rel, "")

    def nombre(self, rel: str) -> str:
        return rel.rsplit("/", 1)[-1]

    def _mw(self, s: str) -> str:
        return self._mw_de(s) + " " + " ".join(re.findall(r"['\"]middleware['\"]\s*=>\s*(\[[^\]]*\]|['\"][^'\"]*['\"])", s))

    def _metodo(self, ctrl: str, met: str) -> tuple[str, str, str, str]:
        """(archivo:linea, cuerpo, firma, middleware del constructor que le toca)."""
        txt = self._controladores().get(ctrl, "")
        rel = next((r for r in self._php_ficheros(blade=False) if Path(r).stem == ctrl and "/controllers/" in "/" + r.lower()), "")
        mw = ""
        for m in re.finditer(r"\$this->middleware\s*\(|new\s+Middleware\s*\(", txt):
            s = txt[m.start():PHP._fin_sentencia(txt, m.start())] if m.group().startswith("$") else txt[m.start():PHP._cierre(txt, m.end() - 1) + 1]
            solo = re.search(r"\bonly\b\W*(\[[^\]]*\]|\(?['\"]\w+['\"])", s)
            menos = re.search(r"\bexcept\b\W*(\[[^\]]*\]|\(?['\"]\w+['\"])", s)
            if (solo and not re.search(rf"\b{met}\b", solo.group(1))) or (menos and re.search(rf"\b{met}\b", menos.group(1))):
                continue
            mw += " " + s
        if "authorizeResource" in txt:
            mw += " can:policy"
        for m in self.RX_METODO.finditer(txt):
            if m.group(1) == met:
                fin = PHP._cierre(txt, m.end() - 1)
                return f"{rel}:{PHP._linea(txt, m.start())}", txt[m.end():fin], m.group(2), mw
        return "", "", "", mw

    def rutas(self) -> list[dict]:
        out = []
        for rel in self._php_ficheros(blade=False):
            if not re.search(r"(?:^|/)routes/", rel) or self.nombre(rel) in ("console.php", "channels.php"):
                continue
            txt = self._php_limpio(rel)
            grupos = self._rangos_grupo(txt)
            for ini in (m.start() for m in re.finditer(r"\bRoute::", txt)):
                sent = txt[ini:PHP._fin_sentencia(txt, ini)]
                if re.search(r"->group\s*\(|^Route::group\s*\(", sent):
                    continue
                m = RX_VERBO_L.search(sent)
                if not m:
                    continue
                args = sent[m.end():]
                verbo = m.group(1)
                mets = "ANY" if verbo == "any" else "GET" if verbo == "view" else verbo.upper()
                if verbo == "match":
                    mets = "/".join(re.findall(r"['\"](\w+)['\"]", args.split("]")[0])).upper()
                    args = args.partition("]")[2].lstrip(" ,")
                p = re.match(r"\s*['\"]([^'\"]*)['\"]", args)
                if not p:
                    continue
                dentro = [g for g in grupos if g[0] < ini < g[1]]
                cadena = " ".join(g[2] for g in dentro)
                pref = [x for g in dentro for x in re.findall(r"(?:prefix\(\s*|['\"]prefix['\"]\s*=>\s*)['\"]([^'\"]*)['\"]", g[2])]
                pref += re.findall(r"(?:Route::|->)prefix\(\s*['\"]([^'\"]*)['\"]", sent)
                ruta = unir("api" if self.nombre(rel) == "api.php" else "", *pref, p.group(1))
                mw = self._mw(cadena) + " " + self._mw(sent)
                fuera = " ".join(re.findall(r"withoutMiddleware\(([^)]*)\)", sent))
                if fuera and PHP.RX_AUTH_MW.search(fuera):
                    mw = self._mw(sent)
                can = " can:ruta" if re.search(r"->can\(", sent) else ""
                ln, ctrl = PHP._linea(txt, ini), self._controlador_de(sent) or self._controlador_de(cadena)
                if verbo in ("resource", "apiResource"):
                    solo = re.search(r"->only\(([^)]*)\)", sent)
                    menos = re.search(r"->except\(([^)]*)\)", sent)
                    for met, http, cola in RECURSO:
                        if (verbo == "apiResource" and met in ("create", "edit")) or (solo and met not in solo.group(1)) or (menos and met in menos.group(1)):
                            continue
                        out.append(self._una(http, ruta + cola, rel, ln, mw + can, ctrl, met, ""))
                else:
                    mm = re.search(r"Controller::class\s*,\s*['\"](\w+)['\"]|Controller@(\w+)", sent) or \
                        (re.match(r"\s*['\"][^'\"]*['\"]\s*,\s*['\"](\w+)['\"]", args) if ctrl else None)
                    met = next((g for g in mm.groups() if g), "") if mm else "__invoke"
                    cierre = sent if not ctrl else ""
                    out.append(self._una(mets, ruta, rel, ln, mw + can, ctrl, met, cierre))
        return out

    def _una(self, http, ruta, rel, ln, mw, ctrl, met, cierre) -> dict:
        f = fila(http, ruta, rel, ln, "Laravel")
        sitio, cuerpo, firma, mw_c = (f"{rel}:{ln}", cierre, cierre.partition(")")[0], "") if cierre else self._metodo(ctrl or "", met)
        todo = mw + " " + mw_c
        if PHP.RX_AUTH_MW.search(todo):
            f["sesion"], f["donde"] = True, f"{rel}:{ln}" if PHP.RX_AUTH_MW.search(mw) else sitio
        if RX_ROL_NOMBRE.search(todo) or re.search(r"\bcan:", todo):
            f["sesion"] = f["rol"] = True
            f["donde"] = f["donde"] or f"{rel}:{ln}"
        if not cuerpo and ctrl:
            f["perdido"], f["nota"] = True, f"no se ha encontrado {ctrl}::{met}"
            return f
        permiso = re.search(r"authorize\(|Gate::|->can\(|->cannot\(|Policy", cuerpo) or any(
            self._form_request_autoriza(x) for x in re.findall(r"([A-Z]\w*Request)\s+\$\w+", firma))
        if permiso or PHP.RX_PROPIETARIO.search(cuerpo):
            f["dueno"], f["donde"] = bool(ids_de(ruta)), sitio or f["donde"]
            f["rol"] |= bool(permiso)
            f["sesion"] |= bool(permiso)
        modelo = re.search(r"(?<![\w\\])([A-Z]\w*)\s+\$\w+", re.sub(r"\w*Request\s+\$\w+", "", firma))
        f["usa_id"] = f["directo"] = bool(self.RX_FIND_ID.search(cuerpo) or RX_BUSCA_L.search(cuerpo) or (modelo and ids_de(ruta)))
        return f


# ----------------------------------------------------------------------------------------------------------------------
# Lo que NO se mira (se dice siempre)
# ----------------------------------------------------------------------------------------------------------------------
OTROS_TEXTO = [("Django", {".py"}, r"\burlpatterns\s*="), ("Flask con clases (MethodView / RESTful)", {".py"}, r"\badd_resource\(|\(\s*(?:MethodView|Resource)\s*\)"),
               ("NestJS", {".ts"}, r"^\s*@Controller\("), ("Hono / Fastify / Koa", R.JS_, RX_OTRO_JS.pattern),
               ("Spring (Kotlin)", {".kt"}, r"@(?:Rest)?Controller\b|@(?:Get|Post|Put|Delete|Request)Mapping\b"),
               ("Symfony", {".php"}, r"#\[Route\("), ("GraphQL", R.JS_ | {".py"}, r"\btypeDefs\b|\bgql`|graphene\.|strawberry\."),
               ("Next: acciones de servidor ('use server')", R.JS_, r"^\s*['\"]use server['\"]"),
               ("Remix / React Router (loader, action)", {".ts", ".tsx", ".js", ".jsx"}, r"\bexport\s+(?:async\s+)?(?:function|const)\s+(?:loader|action)\b"),
               ("WebSocket", R.JS_ | {".py"}, r"\bio\.on\(\s*['\"]connection|new\s+WebSocketServer\(|@\w+\.websocket\("),
               ("Firebase Functions", R.JS_, r"functions\.https\.|\bon(?:Request|Call)\s*\(")]
OTROS_EXT = {".go": "Go", ".rs": "Rust", ".rb": "Ruby", ".cs": ".NET / C#", ".ex": "Elixir"}


RX_ARRANCA = re.compile(r"\.listen\s*\(|\bcreateServer\s*\(|\b(?:Deno|Bun)\.serve\b|\bserve_forever\b|\bHTTPServer\b|\bmake_server\s*\(|\brun_app\s*\(|\bTCPSite\s*\(|"
                        r"\b(?:uvicorn|hypercorn|waitress|gunicorn|wsgiref|daphne|granian)\b|\bdef\s+\w+\s*\(\s*environ\s*,|\basync\s+def\s+\w+\s*\(\s*scope\s*,|"
                        r"\b(?:HttpServer|ServerSocket)\b|\bstart_server\s*\(|@SpringBootApplication|\bembeddedServer\s*\(")
RX_RUTA_RARA = re.compile(r"\bdef\s+do_(?:GET|POST|PUT|DELETE|PATCH)\b|\bcreateServer\s*\(\s*(?:\{[^}]*\}\s*,\s*)?(?:async\s*)?(?:\(|function|\w+\s*=>)|"
                          r"@\w+(?:\.\w+)*\s*\(\s*[rf]?['\"]/[^'\"\n]*['\"]|\(\s*r?['\"]/[^'\"\n]*['\"]\s*,\s*(?:\w+\.)*[A-Z]\w*(?:Handler|View|Resource|Endpoint)\b|"
                          r"\b(?:Web)?(?:Socket)?(?:Route|Mount)\s*\(\s*['\"]/|\.(?:add_(?:api_)?(?:url_rule|route|get|post|put|patch|delete|resource|view|handler)|route|handle|registerRoute)\s*\(\s*['\"][/\w]|"
                          r"\b(?:url|path|pathname|PATH_INFO)\b['\"\])]*\s*={2,3}\s*['\"]/")
RX_DEPENDE = re.compile(r"(?im)^\s*['\"]?(aiohttp|tornado|bottle|starlette|sanic|falcon|quart|litestar|django|flask|fastapi|cherrypy|pyramid|robyn|blacksheep|microdot|express|fastify|koa|hono|"
                        r"@hapi/hapi|polka|restify|h3|nitropack|@nestjs/core|@adonisjs/core|laravel/framework|symfony/[\w-]*http-kernel|slim/slim)['\"]?\s*(?:[=<>~!:\[;]|$)")


def senales_servidor(archivos, filas: list[dict], carpeta: Path | None = None) -> list[str]:
    """Red general, sin depender del marco: sitios con pinta de servidor web cuyas rutas NO han salido en la tabla."""
    con_filas = {f["rel"] for f in filas if f["marco"] != NO_PROBADO} | {f["donde"].rpartition(":")[0] for f in filas}
    out = []
    for rel, ext, texto in archivos:
        if R._es_test(rel) or ext not in R.JS_ | {".py", ".php", ".java", ".kt"} or rel in con_filas:
            continue
        limpio = re.sub(r"(?m)^\s*(?:#|//|\*).*$", "", texto)
        m = RX_RUTA_RARA.search(limpio) or (RX_ARRANCA.search(limpio) if not filas else None)
        if m and not ("createServer" in m.group() and re.search(r"['\"](?:node:)?net['\"]", texto)):
            out.append(f"{'Rutas' if RX_RUTA_RARA.search(limpio) else 'Servidor web'} que no se han entendido ({rel}: {' '.join(m.group().split())[:50]})")
    if carpeta and not filas:
        for nombre in ("requirements.txt", "pyproject.toml", "package.json", "composer.json", "Pipfile"):
            for p in [carpeta / nombre, *carpeta.glob(f"*/{nombre}")]:
                if p.is_file() and not set(p.relative_to(carpeta).parts) & R.IGNORAR:
                    t = p.read_text(encoding="utf-8", errors="replace")
                    if nombre == "pyproject.toml":
                        t = re.sub(r"[\[,]\s*(?=['\"])", "\n", t)
                    if m := RX_DEPENDE.search(t):
                        out.append(f"El proyecto depende de {m.group(1)} (servidor web) y no se ha entendido ninguna ruta ({p.relative_to(carpeta).as_posix()})")
    return out[:15] + ([f"... y {len(out) - 15} sitios mas con pinta de servidor"] if len(out) > 15 else [])


def no_probado(archivos, carpeta: Path | None = None) -> list[str]:
    out: dict[str, str] = {}
    for rel, ext, texto in archivos:
        if R._es_test(rel):
            continue
        for nombre, exts, rx in OTROS_TEXTO:
            if nombre not in out and ext in exts and re.search(rx, texto, re.M):
                out[nombre] = rel
        if re.search(r"(?:^|/)app/.*\[[^\]]+\].*/page\.(?:tsx|jsx|js|ts)$", rel):
            out.setdefault("Next: paginas con id en la direccion (page.tsx)", rel)
        if ext == ".php" and re.search(r"\$_(?:GET|POST|REQUEST)\b", texto):
            out.setdefault("PHP sin framework", rel)
    if carpeta:
        for dp, dirs, files in os.walk(carpeta):
            dirs[:] = [d for d in dirs if d not in R.IGNORAR]
            for x in files:
                nombre = OTROS_EXT.get(Path(x).suffix.lower())
                if nombre:
                    out.setdefault(nombre, (Path(dp) / x).relative_to(carpeta).as_posix())
    return [f"{k} (p. ej. {v})" for k, v in out.items()]


# ----------------------------------------------------------------------------------------------------------------------
# Entrada
# ----------------------------------------------------------------------------------------------------------------------
def analizar(archivos, carpeta: Path | None = None) -> dict:
    """{'filas': [...], 'no_probado': [...]}. Un motor que falle no se lleva por delante a los demas: queda como NO PROBADO."""
    filas, faltan = [], []
    py = js = None
    try:
        py = Python(archivos)
        filas += py.rutas()
        faltan += [f"Python con errores de sintaxis ({r})" for r in py.rotos] + sorted(set(py.sin_seguir))
    except Exception as e:
        faltan.append(f"Flask/FastAPI/aiohttp: fallo al leerlo ({type(e).__name__})")
    for nombre, fn in (("Express", "express"), ("Next", "next")):
        try:
            js = js or Js(archivos)
            filas += getattr(js, fn)()
        except Exception as e:
            faltan.append(f"{nombre}: fallo al leerlo ({type(e).__name__})")
    try:
        filas += Laravel(archivos).rutas()
    except Exception as e:
        faltan.append(f"Laravel: fallo al leerlo ({type(e).__name__})")
    try:
        sp = SP.Spring(archivos, fila, R._es_test)
        filas += sp.rutas()
        faltan += sp.no_probado()
    except Exception as e:
        faltan.append(f"Spring: fallo al leerlo ({type(e).__name__})")
    vistas = {(f["rel"], f["n"]) for f in filas}
    clientes = {rel for rel, _, t in archivos if re.search(r"""['"](?:axios|ky|react|vue)['"]|['"]use client['"]""", t)}
    for r in R.rutas_proyecto(archivos):  # lo que veia el detector sencillo y aqui no se ha entendido: a la vista, como NO PROBADO
        if (r["rel"], r["n"]) not in vistas and not R._es_test(r["rel"]) and r["rel"] not in clientes and r["met"] not in ("HEAD", "OPTIONS"):
            filas.append(fila(r["met"], r["ruta"], r["rel"], r["n"], NO_PROBADO, nota="ruta vista, permisos sin mirar"))
    filas = [juzgar(f) for f in filas]
    filas.sort(key=lambda f: ({"CRITICA": 0, "ALTA": 1, "MEDIA": 2, "BAJA": 3}.get(f["sev"], 4), f["rel"], f["n"]))
    return {"filas": filas, "no_probado": faltan + no_probado(archivos, carpeta) + senales_servidor(archivos, filas, carpeta)}


def candidatos(analisis: dict) -> list[dict]:
    out, vistos = [], set()
    for f in analisis["filas"]:
        if not f["sev"] or (f["rel"], f["n"], f["met"], f["ruta"]) in vistos:
            continue
        vistos.add((f["rel"], f["n"], f["met"], f["ruta"]))
        c = R._c(f["sev"], f"{f['que']}: {f['met']} {f['ruta']}", f"{f['rel']}:{f['n']}", f"{f['met']} {f['ruta']}" + (f" · {f['nota']}" if f["nota"] else ""),
                 (f["nota"] + ". " if f["nota"] else "") + f["arreglo"] + (". Si la base de datos ya lo filtra (RLS), descartarlo con la politica como prueba" if f["rls"] else ""),
                 f["cwe"])
        c["ruta"] = f"{f['met']} {f['ruta']}"
        if f.get("fuera"):
            c["fuera"] = f["fuera"]
        out.append(c)
    return out


ETIQUETA = {PUBLICA: "Cualquiera", SESION: "Con sesion", ROL: "Solo con rol", DUENO: "Dueno del dato", NO_SE_SABE: "No se sabe", NO_PROBADO: "NO PROBADO"}


def celda(t: str) -> str:
    return str(t).replace("|", "/").replace("\n", " ")


def resumen(analisis: dict) -> str:
    n = {}
    for f in analisis["filas"]:
        n[f["acceso"]] = n.get(f["acceso"], 0) + 1
    return " · ".join(f"{ETIQUETA[k]}: {n[k]}" for k in ETIQUETA if k in n) or "ninguna ruta encontrada"


def tabla_md(analisis: dict, titulo: str = "") -> str:
    filas = analisis["filas"]
    L = [f"# Quien puede entrar en cada ruta{' · ' + titulo if titulo else ''}", "",
         "Sale de leer el codigo, sin arrancar nada. \"Cualquiera\" no es un fallo por si solo (la portada es publica): lo que hay que "
         "mirar es la columna Aviso. \"No se sabe\" y \"NO PROBADO\" no significan que este bien.", "",
         f"**{len(filas)} rutas** · {resumen(analisis)}", "",
         "| metodo | ruta | quien entra | donde se comprueba | aviso | codigo |", "|---|---|---|---|---|---|"]
    for f in filas:
        aviso = f"**{f['sev']}**: {f['que']}" if f["sev"] else ""
        aviso += (" · " if aviso and f["nota"] else "") + f["nota"]
        donde = f"`{f['donde']}`" if f["donde"] else "-" if f["acceso"] == NO_PROBADO else "en ningun sitio" if f["acceso"] == PUBLICA else "?"
        L.append(f"| {f['met']} | `{celda(f['ruta'])}` | {ETIQUETA[f['acceso']]} | {donde} | {celda(aviso) or '-'} | `{f['rel']}:{f['n']}` |")
    L += ["", "## NO PROBADO", ""]
    L += [f"- {x}" for x in analisis["no_probado"]] or \
        (["- Todas las rutas que se han visto se han leido. Aun asi, esto no sustituye a probarlo con dos usuarios."] if filas else
         ["- No se ha visto ninguna ruta ni nada con pinta de servidor web. Si este proyecto tiene uno, esta revision NO VALE: hay que mirarlo a mano."])
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Tabla de rutas con quien puede entrar en cada una (solo lee el codigo)")
    ap.add_argument("carpeta")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--salida", help="guarda la tabla en este .md")
    a = ap.parse_args(argv)
    carpeta = Path(a.carpeta).resolve()
    if not carpeta.is_dir():
        print(f"[RUTAS] No existe {carpeta}")
        return 2
    an = analizar(R.leer_proyecto(carpeta), carpeta)
    texto = json.dumps(an, ensure_ascii=False, indent=1) if a.json else tabla_md(an, carpeta.name)
    if a.salida:
        Path(a.salida).write_text(texto, encoding="utf-8")
        print(f"[RUTAS] {len(an['filas'])} rutas · {resumen(an)} · {a.salida}")
    else:
        print(texto)
    return 1 if any(f["sev"] in ("CRITICA", "ALTA") for f in an["filas"]) else 0


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
