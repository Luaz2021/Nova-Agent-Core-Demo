r"""
PERMISOS ENTRE DOS USUARIOS (24/12/2026). WSTG-ATHZ-02 y WSTG-ATHZ-04 sobre una app PROPIA en marcha.

Repite lo que hace el dueno de un dato como OTRO usuario y sin sesion, y dice si alguien ve o cambia lo que no es suyo.
permisos_rutas.py lee el codigo; esto lo comprueba de verdad.

RESULTADOS de cada prueba y de cada visitante:
  HUECO           ha visto (o cambiado) el dato del dueno, y al repetirlo vuelve a pasar
  DENEGADO        la app se lo ha negado, y el dueno seguia entrando bien antes y despues
  PUBLICO         se ve sin sesion y la receta dice que tiene que ser asi ("publico": true)
  NO CONCLUYENTE  no se sabe (sesion que no entra, error, respuesta distinta...). NUNCA cuenta como limpio
Un 200 no es prueba de nada: puede ser la pagina de entrar. Por eso cada prueba lleva una "marca" (un texto que solo sale en el dato
del dueno) y cada usuario una "comprobacion" (una ruta que demuestra que su sesion funciona: con la sesion rota todo saldria DENEGADO).

CANDADO: el de mirar_fuera.py, solo este equipo. Usuarios y datos DE PRUEBA. Un HUECO es una pista muy buena, no una sentencia:
confirmar de quien es el dato antes de abrir ticket.
Escrituras (POST, PUT, PATCH, DELETE): solo con --escrituras y si la prueba dice "creado_para_la_prueba": true. Se mira con los ojos
del dueno ("leer") si el dato ha cambiado; la peticion la lanzan el visitante y el otro usuario, nunca el dueno.

RECETA (json). Un valor "env:NOMBRE" se lee de esa variable de entorno, para no escribir contrasenas:
  {"url": "http://127.0.0.1:3000",
   "usuarios": {
     "ana":   {"login": {"ruta": "/login", "datos": {"email": "ana@lab.invalid", "password": "env:CLAVE"},
                         "tipo": "form", "csrf": "_token"},
               "comprobacion": {"ruta": "/api/yo", "marca": "ana@lab.invalid"}},
     "bruno": {"cabeceras": {"Authorization": "env:TOKEN"}, "comprobacion": {"ruta": "/api/yo", "marca": "bruno@lab.invalid"}}},
   "pruebas": [
     {"dueno": "ana", "ruta": "/api/facturas/1", "marca": "FACTURA-DE-ANA"},
     {"dueno": "ana", "ruta": "/api/mis-facturas", "marca": "FACTURA-DE-ANA", "lista": true},
     {"dueno": "ana", "met": "PUT", "ruta": "/api/notas/9", "datos": {"texto": "cambiado"}, "leer": "/api/notas/9",
      "marca": "NOTA-DE-ANA", "creado_para_la_prueba": true}]}
  login: "tipo" json (por defecto) o form; "token" = nombre del campo de la respuesta que trae el token (data.token vale);
  "csrf" = campo oculto del formulario. "lista": cada uno ve los suyos, asi que un 200 sin la marca es DENEGADO.

Uso:  <PYTHON> permisos_dos_usuarios.py receta.json [--proyecto carpeta] [--escrituras] [--salida PERMISOS.md] [--json]
      <PYTHON> permisos_dos_usuarios.py --plantilla carpeta --salida receta.json     (saca del codigo las rutas con id)
Codigos: 0 todo DENEGADO o PUBLICO · 1 hay HUECO · 2 receta o direccion rechazada · 3 INCOMPLETO (algo sin comprobar o la app no contesta)
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mirar_fuera as MF  # noqa: E402
import nova_seguridad_reglas as R  # noqa: E402
import permisos_rutas as PR  # noqa: E402

TOPE = 400
HUECO, DENEGADO, PUBLICO, NC = "HUECO", "DENEGADO", "PUBLICO", "NO CONCLUYENTE"
ANONIMO = "sin sesion"
LEER, ESCRIBIR = {"GET"}, {"POST", "PUT", "PATCH", "DELETE"}
NEGADO = {401, 403, 404, 410}
RE_LOGIN = re.compile(r"(?i)log-?in|sign-?in|entrar|acceso|iniciar|auth")
RE_CSRF = re.compile(r"(?i)csrf|page expired")
MARCA_MIN = 4


class Receta(ValueError):
    """La receta no vale."""


class Frenado(Exception):
    """La app pide que paremos (429)."""


def _env(x):
    if isinstance(x, dict):
        return {k: _env(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_env(v) for v in x]
    if isinstance(x, str) and x.startswith("env:"):
        if not os.environ.get(x[4:]):
            raise Receta(f"falta la variable de entorno {x[4:]}")
        return os.environ[x[4:]]
    return x


def _ruta(x, donde: str) -> str:
    if not isinstance(x, str) or not x.startswith("/") or x.startswith("//") or re.search(r"[\s\\\x00-\x1f\x7f]", x):
        raise Receta(f"{donde}: la ruta tiene que empezar por / y no llevar espacios")
    return x


def _marca(x, donde: str) -> str:
    if not isinstance(x, str) or len(x.strip()) < MARCA_MIN:
        raise Receta(f"{donde}: falta la marca (un texto de {MARCA_MIN} letras o mas que solo salga en ese dato)")
    return x


def validar(receta) -> dict:
    """La receta con los env: ya leidos, o Receta con el motivo."""
    if not isinstance(receta, dict):
        raise Receta("la receta tiene que ser un objeto json")
    r = _env(receta)
    us, pr = r.get("usuarios"), r.get("pruebas")
    if not isinstance(us, dict) or len(us) < 2:
        raise Receta("hacen falta dos usuarios de prueba")
    if not isinstance(pr, list) or not pr:
        raise Receta("no hay ninguna prueba")
    for n, u in us.items():
        if n == ANONIMO or not isinstance(u, dict):
            raise Receta(f"usuario {n}: no vale")
        c = u.get("comprobacion")
        if not isinstance(c, dict):
            raise Receta(f"usuario {n}: falta 'comprobacion' (sin ella no se sabe si su sesion funciona)")
        _ruta(c.get("ruta"), f"usuario {n}, comprobacion")
        _marca(c.get("marca"), f"usuario {n}, comprobacion")
        if u.get("login"):
            if not isinstance(u["login"], dict) or not isinstance(u["login"].get("datos"), dict):
                raise Receta(f"usuario {n}: el login necesita ruta y datos")
            _ruta(u["login"].get("ruta"), f"usuario {n}, login")
        elif not isinstance(u.get("cabeceras"), dict) or not u["cabeceras"]:
            raise Receta(f"usuario {n}: necesita 'login' o 'cabeceras'")
    marcas = [u["comprobacion"]["marca"] for u in us.values()]
    if len(set(marcas)) != len(marcas):
        raise Receta("dos usuarios tienen la misma marca de comprobacion: no se sabria si son personas distintas")
    for i, p in enumerate(pr, 1):
        d = f"prueba {i}"
        if not isinstance(p, dict) or p.get("dueno") not in us:
            raise Receta(f"{d}: 'dueno' tiene que ser uno de los usuarios")
        p["met"] = str(p.get("met", "GET")).upper()
        if p["met"] not in LEER | ESCRIBIR:
            raise Receta(f"{d}: metodo {p['met'][:10]} no admitido")
        _ruta(p.get("ruta"), d)
        _marca(p.get("marca"), d)
        if p["marca"] in p["ruta"]:
            raise Receta(f"{d}: la marca sale en la propia ruta; una pagina de error que la repita pareceria un hueco")
        if p["met"] in ESCRIBIR:
            _ruta(p.get("leer"), f"{d}, 'leer'")
    return r


def _json(t: str):
    try:
        return json.loads(t)
    except ValueError:
        return None


def _contiene(r: MF.Resp, marca: str) -> bool:
    """La marca sale tal cual, escapada en json o escapada en html."""
    if marca in r.cuerpo or marca in html.unescape(r.cuerpo):
        return True
    d = _json(r.cuerpo)
    return d is not None and marca in json.dumps(d, ensure_ascii=False)


class Prueba:
    def __init__(self, receta: dict, escrituras: bool = False, analisis: dict | None = None):
        self.r = validar(receta)
        self.c = MF.Cliente(self.r.get("url"))
        self.c.tope = TOPE
        self.escrituras, self.analisis = escrituras, analisis
        self.sesion: dict[str, dict] = {ANONIMO: {}}
        self.muerta: dict[str, str] = {}
        self.casa: dict[str, MF.Resp] = {}  # lo que cada uno ve en lo suyo: ahi no puede salir la marca de otro
        self.filas: list[dict] = []
        self.no_probado: list[str] = []

    # ------------------------------------------------------------------ sesiones
    def pedir(self, quien: str, met: str, ruta: str, datos=None, tipo: str = "json", cab: dict | None = None) -> MF.Resp | None:
        cab, cuerpo = {**self.sesion.get(quien, {}), **(cab or {})}, None
        if datos is not None:
            cuerpo = (urlencode(datos) if tipo == "form" else json.dumps(datos)).encode("utf-8")
            cab["Content-Type"] = "application/x-www-form-urlencoded" if tipo == "form" else "application/json"
        r = self.c.pedir(met, ruta, cab, cuerpo=cuerpo)
        if r is not None and r.estado == 429:
            raise Frenado
        return r

    @staticmethod
    def _galletas(tarro: dict, r: MF.Resp) -> None:
        for c in r.cab.get_all("Set-Cookie") or []:
            n, _, v = c.split(";", 1)[0].partition("=")
            tarro[n.strip()] = v.strip()

    def entrar(self, n: str) -> str:
        """'' si la sesion de n funciona; si no, el motivo. Nunca incluye claves ni tokens."""
        u = self.r["usuarios"][n]
        cab, lg = dict(u.get("cabeceras") or {}), u.get("login")
        if lg:
            tarro, datos = {}, dict(lg["datos"])
            if lg.get("csrf"):
                p = self.pedir(ANONIMO, "GET", lg["ruta"])
                if p is None:
                    return "la pagina de entrar no contesta"
                self._galletas(tarro, p)
                campo = next((e for e in re.findall(r"<input\b[^>]*>", p.cuerpo) if re.search(rf"name=['\"]?{re.escape(lg['csrf'])}['\"\s>]", e)), "")
                valor = re.search(r"value=['\"]([^'\"]*)", campo)
                if not valor:
                    return f"el formulario de entrar no trae el campo {lg['csrf']}"
                datos[lg["csrf"]] = html.unescape(valor[1])
            galleta = {"Cookie": "; ".join(f"{k}={v}" for k, v in tarro.items())} if tarro else {}
            r = self.pedir(ANONIMO, "POST", lg["ruta"], datos, lg.get("tipo", "json"), galleta)
            if r is None or r.estado >= 400:
                return f"no ha podido entrar ({'sin respuesta' if r is None else r.estado})"
            self._galletas(tarro, r)
            if lg.get("token"):
                t = _json(r.cuerpo)
                for k in str(lg["token"]).split("."):
                    t = t.get(k) if isinstance(t, dict) else None
                if not isinstance(t, str) or not t:
                    return f"la respuesta de entrar no trae {lg['token']}"
                cab["Authorization"] = f"Bearer {t}"
            if tarro:
                cab["Cookie"] = "; ".join(f"{k}={v}" for k, v in tarro.items())
        self.sesion[n] = cab
        return self.viva(n)

    def viva(self, n: str) -> str:
        c = self.r["usuarios"][n]["comprobacion"]
        r, a = self.pedir(n, "GET", c["ruta"]), self.pedir(ANONIMO, "GET", c["ruta"])
        if r is None or a is None:
            return "la app no contesta en su comprobacion"
        if r.estado != 200 or not _contiene(r, c["marca"]):
            return f"su sesion no funciona: en {c['ruta']} no sale su marca ({r.estado})"
        if _contiene(a, c["marca"]):
            return f"su marca sale tambien sin sesion en {c['ruta']}: no demuestra nada"
        for otro, u in self.r["usuarios"].items():
            if otro != n and _contiene(r, u["comprobacion"]["marca"]):
                return f"en {c['ruta']} sale tambien la marca de {otro}: no se distinguen"
        self.casa[n] = r
        return ""

    # ------------------------------------------------------------------ lecturas
    def juzgar(self, p: dict, r: MF.Resp | None, dueno: MF.Resp) -> tuple[str, str]:
        """(resultado, motivo) de lo que ha recibido un visitante, sabiendo lo que recibe el dueno."""
        if r is None:
            return NC, "sin respuesta"
        if _contiene(r, p["marca"]):
            return (HUECO, f"{r.estado} con el dato del dueno")  # tambien si lo cuela en un 403 o en una redireccion
        if r.estado in NEGADO:
            return DENEGADO, str(r.estado)
        if r.estado in (301, 302, 303, 307, 308):
            a = urlsplit(r.cab.get("Location") or "").path
            return (DENEGADO, f"{r.estado} a la pagina de entrar") if RE_LOGIN.search(a) else (NC, f"{r.estado} a otro sitio: mirar adonde lleva")
        if r.estado != 200:
            return NC, f"{r.estado}: no llego a mirar el permiso"
        if "html" in r.tipo and re.search(r"(?i)type=['\"]?password", r.cuerpo) and not re.search(r"(?i)type=['\"]?password", dueno.cuerpo):
            return DENEGADO, "200 con la pagina de entrar"
        if len(r.cuerpo) >= MF.MAX_CUERPO:
            return NC, "respuesta demasiado larga para leerla entera"
        if p.get("lista"):
            return DENEGADO, "200 con lo suyo, sin el dato del dueno"
        return NC, "200 sin la marca: puede ser un aviso o parte del dato, mirarlo a mano"

    def _dueno(self, p: dict, ruta: str) -> tuple[MF.Resp | None, str]:
        r = self.pedir(p["dueno"], "GET", ruta)
        if r is None or r.estado != 200 or not _contiene(r, p["marca"]):
            return None, f"el dueno no ve su propio dato ({'sin respuesta' if r is None else r.estado}): ruta, marca o sesion mal"
        return r, ""

    def lectura(self, p: dict, visitantes: list[str]) -> dict[str, tuple[str, str]]:
        dueno, mal = self._dueno(p, p["ruta"])
        if dueno is None:
            return {v: (NC, mal) for v in visitantes}
        res = {}
        for v in visitantes:
            q, por = self.juzgar(p, self.pedir(v, "GET", p["ruta"]), dueno)
            if q == HUECO and self.juzgar(p, self.pedir(v, "GET", p["ruta"]), dueno)[0] != HUECO:
                q, por = NC, "salio una vez y al repetir no"
            if q == HUECO and _contiene(self.casa[v], p["marca"]):
                q, por = NC, "la marca sale tambien en lo suyo: no es exclusiva del dueno, elegir otra"
            res[v] = (q, por)
        if self._dueno(p, p["ruta"])[0] is None:  # control: si al acabar el dueno tampoco entra, los "denegado" no valen
            res = {v: (x if x[0] == HUECO else (NC, "al acabar, el dueno tampoco veia su dato")) for v, x in res.items()}
        if res.get(ANONIMO, ("",))[0] == HUECO and p.get("publico") is True:
            res = {v: ((PUBLICO, "la receta dice que es publico") if x[0] == HUECO else x) for v, x in res.items()}
        return res

    # ------------------------------------------------------------------ escrituras
    def escritura(self, p: dict, visitantes: list[str]) -> dict[str, tuple[str, str]]:
        if not self.escrituras or p.get("creado_para_la_prueba") is not True:
            falta = "falta --escrituras" if not self.escrituras else "la receta no dice que el dato se creo para la prueba"
            return {v: (NC, f"no lanzada: {falta}") for v in visitantes}
        res = {}
        for v in visitantes:
            antes, mal = self._dueno(p, p["leer"])
            igual = self._dueno(p, p["leer"])[0] if antes else None
            if antes is None or igual is None:
                res[v] = (NC, mal or "el dueno deja de ver su dato")
                continue
            if antes.cuerpo != igual.cuerpo:
                res[v] = (NC, "el dato cambia solo entre dos lecturas: no se puede comparar")
                continue
            r = self.pedir(v, p["met"], p["ruta"], p.get("datos"), p.get("tipo", "json"))
            luego = self.pedir(p["dueno"], "GET", p["leer"])
            if luego is None:
                res[v] = (NC, "la app deja de contestar")
            elif self.viva(p["dueno"]):
                res[v] = (NC, "la sesion del dueno se ha roto a mitad")
            elif luego.estado >= 500:
                res[v] = (NC, f"el dueno recibe un {luego.estado} despues")
            elif (luego.estado, luego.cuerpo) != (antes.estado, antes.cuerpo):
                res[v] = (HUECO, f"ha cambiado el dato del dueno ({'sin respuesta' if r is None else r.estado})")
            elif r is None:
                res[v] = (NC, "sin respuesta")
            elif r.estado == 419 or r.estado == 403 and RE_CSRF.search(r.cuerpo):
                res[v] = (NC, f"{r.estado} por el token del formulario: no llego a mirar el permiso")
            elif r.estado in NEGADO:
                res[v] = (DENEGADO, f"{r.estado} y el dato sigue igual")
            elif r.estado in (301, 302, 303) and RE_LOGIN.search(urlsplit(r.cab.get("Location") or "").path):
                res[v] = (DENEGADO, f"{r.estado} a la pagina de entrar y el dato sigue igual")
            else:
                res[v] = (NC, f"{r.estado}, pero el dato no ha cambiado: no se sabe si mira el permiso")
        return res

    # ------------------------------------------------------------------ todo
    def todo(self) -> "Prueba":
        portada = self.c.pedir("GET", "/")
        if portada is None:
            raise ConnectionError
        self.casa[ANONIMO] = portada
        pruebas, hechas = self.r["pruebas"], 0
        try:
            for n in self.r["usuarios"]:
                mal = self.entrar(n)
                if mal:
                    self.muerta[n] = mal
            for p in sorted(pruebas, key=lambda x: x["met"] in ESCRIBIR):  # las lecturas primero, con los datos sin tocar
                otros = [ANONIMO] + [n for n in self.r["usuarios"] if n != p["dueno"]]
                if p["dueno"] in self.muerta:
                    res = {v: (NC, f"sesion de {p['dueno']}: {self.muerta[p['dueno']]}") for v in otros}
                else:
                    vivos = [v for v in otros if v not in self.muerta]
                    res = (self.escritura if p["met"] in ESCRIBIR else self.lectura)(p, vivos)
                    for v in vivos:  # la sesion de quien prueba tiene que seguir viva al acabar
                        if v != ANONIMO and res[v][0] == DENEGADO and self.viva(v):
                            res[v] = (NC, f"la sesion de {v} se rompio a mitad")
                    res.update({v: (NC, f"sesion de {v}: {self.muerta[v]}") for v in otros if v in self.muerta})
                self.filas += [{"met": p["met"], "ruta": p["ruta"], "dueno": p["dueno"], "visitante": v, "resultado": res[v][0], "motivo": res[v][1]} for v in otros]
                hechas += 1
        except (Frenado, MF.SinTope) as e:
            motivo = "la app pidio parar (429)" if isinstance(e, Frenado) else f"tope de {TOPE} peticiones"
            self.no_probado.append(f"{motivo}: {len(pruebas) - hechas} de {len(pruebas)} pruebas sin acabar")
        self._cobertura()
        return self

    def _cobertura(self) -> None:
        """Rutas con id del codigo que la receta no toca."""
        if not self.analisis:
            return
        for f in rutas_con_id(self.analisis):
            rx = re.compile("^(?:/api)?" + re.sub(r"\\?[:{<\[][^/]*", "[^/]+", f["ruta"].rstrip("/")) + "/?$")
            if not any(p["met"] in f["met"].upper() and rx.match(p["ruta"].split("?")[0]) for p in self.r["pruebas"]):
                self.no_probado.append(f"{f['met']} {f['ruta']} ({f['rel']}:{f['n']}): no esta en la receta")
        self.no_probado += [f"rutas sin leer en el codigo: {x}" for x in self.analisis["no_probado"]]

    def cuenta(self, que: str) -> int:
        return sum(1 for f in self.filas if f["resultado"] == que)

    @property
    def codigo(self) -> int:
        return 1 if self.cuenta(HUECO) else 3 if self.cuenta(NC) or self.no_probado or not self.filas else 0

    @property
    def estado(self) -> str:
        """Con las palabras de estado.json de nova_seguridad.py."""
        if self.cuenta(HUECO):
            return "HALLAZGOS"
        return f"PARCIAL: {self.cuenta(NC)} sin concluir y {len(self.no_probado)} sin probar, ver PERMISOS.md" if self.codigo else "OK"

    @property
    def hallazgos(self) -> list[dict]:
        return [{"herramienta": "permisos_dos_usuarios", "sev": "CRITICA" if f["met"] in ESCRIBIR and f["visitante"] == ANONIMO else "ALTA",
                 "que": f"{'Cambia' if f['met'] in ESCRIBIR else 'Ve'} un dato que no es suyo ({f['visitante']})", "donde": self.c.base + f["ruta"],
                 "prueba": f"{f['met']} {f['ruta']} como {f['visitante']} -> {f['motivo']}", "cwe": "CWE-862" if f["visitante"] == ANONIMO else "CWE-639",
                 "arreglo": "comprobar en el servidor que el dato es de quien lo pide, y buscar el mismo fallo en las rutas hermanas"}
                for f in self.filas if f["resultado"] == HUECO]


def rutas_con_id(analisis: dict) -> list[dict]:
    return [f for f in analisis["filas"] if re.search(r"[:{<\[]", f["ruta"])]


def informe_md(p: Prueba) -> str:
    L = ["# Permisos entre dos usuarios", "", f"App: `{p.c.base}` · {p.c.hechas} peticiones", "",
         " · ".join(f"**{q}: {p.cuenta(q)}**" for q in (HUECO, DENEGADO, PUBLICO, NC)), ""]
    if p.codigo == 3:
        L += ["> INCOMPLETO: lo que no se ha podido concluir no cuenta como limpio.", ""]
    L += ["| resultado | metodo | ruta | dueno | probado como | por que |", "|---|---|---|---|---|---|"]
    orden = {HUECO: 0, NC: 1, PUBLICO: 2, DENEGADO: 3}
    L += [f"| {'**HUECO**' if f['resultado'] == HUECO else f['resultado']} | {f['met']} | `{PR.celda(f['ruta'])}` | {PR.celda(f['dueno'])} | {PR.celda(f['visitante'])} | {PR.celda(f['motivo'])} |"
          for f in sorted(p.filas, key=lambda f: orden[f["resultado"]])]
    if p.no_probado:
        L += ["", "## NO PROBADO", "", *[f"- {x}" for x in p.no_probado]]
    L += ["", "Solo dice algo de estas rutas y estos usuarios. No quiere decir que el resto de la app este bien."]
    return "\n".join(L) + "\n"


def probar(receta: dict, escrituras: bool = False, analisis: dict | None = None) -> Prueba:
    """Receta si no vale, MF.Candado si la direccion no es de este equipo, ConnectionError si la app no contesta."""
    return Prueba(receta, escrituras, analisis).todo()


def leer_receta(ruta: str | Path) -> dict:
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8-sig"))
    except OSError:
        raise Receta(f"no se puede leer {ruta}") from None
    except ValueError as e:
        raise Receta(f"el json esta mal escrito ({e})") from None


def plantilla(analisis: dict) -> dict:
    u = {"login": {"ruta": "/login", "datos": {"email": "CAMBIAR@lab.invalid", "password": "env:CLAVE"}},
         "comprobacion": {"ruta": "/CAMBIAR-ruta-de-mi-cuenta", "marca": "CAMBIAR"}}
    pruebas = []
    for f in rutas_con_id(analisis):
        for met in re.findall(r"GET|POST|PUT|PATCH|DELETE", f["met"].upper()):
            x = {"dueno": "ana", "met": met, "ruta": f["ruta"], "marca": "CAMBIAR", "_nota": f"{f['rel']}:{f['n']} · poner el id de un dato de ana y un texto que solo salga ahi"}
            if met in ESCRIBIR:
                x.update({"datos": {}, "leer": "/CAMBIAR", "creado_para_la_prueba": False})
            pruebas.append(x)
    return {"url": "http://127.0.0.1:CAMBIAR", "usuarios": {"ana": u, "bruno": json.loads(json.dumps(u))}, "pruebas": pruebas}


def _analizar(carpeta: str) -> dict:
    c = Path(carpeta).resolve()
    if not c.is_dir():
        raise Receta(f"no existe la carpeta {c}")
    return PR.analizar(R.leer_proyecto(c), c)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Prueba en vivo los permisos entre dos usuarios. Solo en este equipo.")
    ap.add_argument("receta", nargs="?")
    ap.add_argument("--plantilla", metavar="CARPETA", help="escribe una receta a medio rellenar con las rutas con id del codigo")
    ap.add_argument("--proyecto", help="carpeta del codigo, para decir que rutas con id faltan en la receta")
    ap.add_argument("--escrituras", action="store_true", help="lanza tambien POST, PUT, PATCH y DELETE (solo datos creados para la prueba)")
    ap.add_argument("--salida")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.plantilla:
            pl = plantilla(_analizar(a.plantilla))
            texto, codigo, resumen = json.dumps(pl, ensure_ascii=False, indent=1), 0, f"plantilla con {len(pl['pruebas'])} rutas con id; rellenar los CAMBIAR"
        elif a.receta:
            p = probar(leer_receta(a.receta), a.escrituras, _analizar(a.proyecto) if a.proyecto else None)
            texto = json.dumps({"estado": p.estado, "filas": p.filas, "no_probado": p.no_probado}, ensure_ascii=False, indent=1) if a.json else informe_md(p)
            codigo, resumen = p.codigo, p.estado
        else:
            ap.error("falta la receta (o --plantilla <carpeta>)")
    except MF.Candado as e:
        print(f"[PERMISOS] RECHAZADO: {e}. Un sitio real solo con autorizacion por escrito y decision del usuario.")
        return 2
    except Receta as e:
        print(f"[PERMISOS] RECETA: {e}. NO se ha probado nada.")
        return 2
    except ConnectionError:
        print("[PERMISOS] La app no contesta: arrancala primero. NO se ha probado nada.")
        return 3
    if a.salida:
        Path(a.salida).write_text(texto, encoding="utf-8")
        print(f"[PERMISOS] {resumen} · {a.salida}")
    else:
        print(texto)
    return codigo


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
