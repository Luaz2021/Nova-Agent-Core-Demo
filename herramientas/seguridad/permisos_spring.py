r"""
PERMISOS POR RUTA EN SPRING BOOT (24/12/2026). Lo usa permisos_rutas.py: no se lanza solo.

Lee los controladores Java (@GetMapping...), las reglas de SecurityFilterChain (la primera que encaja manda, como en Spring), las
anotaciones @PreAuthorize/@Secured/@RolesAllowed y sigue la llamada del controlador al servicio y al repositorio para ver si alguien
mira de quien es el dato. Casos que se vigilan a proposito:
  - @PreAuthorize sin @EnableMethodSecurity: la anotacion NO hace nada, asi que no cuenta;
  - el id del usuario viene en la peticion (parametro, ruta o cuerpo) y no de la sesion: no demuestra de quien es el dato;
  - el id del dato viaja en el cuerpo (vehicleId en un DTO): tambien es un IDOR;
  - lo que no se entiende (reglas con variables, varias cadenas, metodo que no aparece) sale "no se sabe", nunca como protegido.
Kotlin, WebFlux funcional, Spring Data REST y controladores que heredan las rutas de una interfaz: NO PROBADO.
"""

from __future__ import annotations

import re

VERBOS = {"Get": "GET", "Post": "POST", "Put": "PUT", "Patch": "PATCH", "Delete": "DELETE"}
RX_MAPEO = re.compile(r"@(Get|Post|Put|Patch|Delete|Request)Mapping\b")
RX_CLASE = re.compile(r"\b(class|interface|record)\s+(\w+)")
RX_METODO = re.compile(r"(?:[\w<>\[\],.?&]+\s+)+(\w+)\s*\(")
RX_REGLA = re.compile(r"\.\s*(requestMatchers|antMatchers|mvcMatchers|regexMatchers|anyRequest)\s*\(")
RX_FINAL = re.compile(r"\s*\.\s*(permitAll|authenticated|fullyAuthenticated|denyAll|hasRole|hasAnyRole|hasAuthority|hasAnyAuthority|hasAllRoles|"
                      r"hasAllAuthorities|access|anonymous|rememberMe|not)\s*\(")
RX_SESION = re.compile(r"@AuthenticationPrincipal\b|\bSecurityContextHolder\b|\b(?:Principal|Authentication|JwtAuthenticationToken|Jwt|UserDetails)\s+\w+|"
                       r"\b(?:get)?(?:current|authenticated|logged)User\w*\s*\(|\busuario(?:Actual|Autenticado)\s*\(", re.I)
DUENO = r"(?:User|Usuario|Owner|Dueno|Propietario|Account|Cuenta|Cliente|Customer|CreatedBy|Email|Username)"
RX_REPO_DUENO = re.compile(rf"\.\s*(?:find|get|exists|delete|remove|count|read)\w*By\w*{DUENO}\w*\s*\(")
RX_CAMPO_DUENO = rf"(?:get)?(?:\w*{DUENO}(?:Id)?|user(?:Id)?|owner(?:Id)?|usuario(?:Id)?|dueno(?:Id)?|propietario(?:Id)?)\s*\(\s*\)"
RX_COMPARA = re.compile(rf"(?:{RX_CAMPO_DUENO}[^;{{}}]{{0,60}}(?:\.\s*equals\s*\(|[!=]=)|(?:\.\s*equals\s*\(|[!=]=|Objects\s*\.\s*equals\s*\()[^;{{}}]{{0,60}}{RX_CAMPO_DUENO})")
RX_CORTE = re.compile(r"\bthrow\b|\bor(?:Else|ElseThrow)\b|\bfilter\s*\(|\bstatus\s*\(|\bnotFound\s*\(|\breturn\s+(?:false|null|Optional\.empty)")
RX_POR_ID = re.compile(r"\.\s*(?:findById|getReferenceById|getById|getOne|deleteById|existsById|findAllById|find\w*ById\w*|delete\w*ById\w*)\s*\(")
RX_ID = re.compile(r"^(?:id|uuid|\w+(?:Id|ID|Uuid|UUID))$")
RX_ANOTA_ROL = re.compile(r"@(PreAuthorize|PostAuthorize|Secured|RolesAllowed|DenyAll)\b")


def limpiar(t: str) -> tuple[str, str]:
    """(sin comentarios, sin comentarios ni contenido de cadenas), del mismo largo que el original."""
    cod, mudo, i, n = list(t), list(t), 0, len(t)

    def tapa(a, b, *listas):
        for x in listas:
            for k in range(a, min(b, n)):
                if x[k] != "\n":
                    x[k] = " "
    while i < n:
        if t.startswith("//", i):
            j = t.find("\n", i)
            j = n if j < 0 else j
            tapa(i, j, cod, mudo)
        elif t.startswith("/*", i):
            j = t.find("*/", i + 2)
            j = n if j < 0 else j + 2
            tapa(i, j, cod, mudo)
        elif t.startswith('"""', i):
            j = t.find('"""', i + 3)
            j = n if j < 0 else j + 3
            tapa(i + 1, j - 1, mudo)
        elif t[i] in "\"'":
            j = i + 1
            while j < n and t[j] != t[i] and t[j] != "\n":
                j += 2 if t[j] == "\\" else 1
            j += 1
            tapa(i + 1, j - 1, mudo)
        else:
            j = i + 1
        i = j
    return "".join(cod), "".join(mudo)


def cierra(mudo: str, abre: int) -> int:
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


def patron(p: str) -> re.Pattern:
    """Patron de rutas de Spring a expresion regular: ** varias partes, * una, {x} una."""
    out, i = "", 0
    p = "/" + p.lstrip("/")
    while i < len(p):
        if p.startswith("/**", i):
            out, i = out + "(?:/.*)?", i + 3
        elif p[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif p[i] == "?":
            out, i = out + "[^/]", i + 1
        elif p[i] == "{" and "}" in p[i:]:
            j = p.index("}", i)
            out, i = out + (".*" if p[i + 1] == "*" else "[^/]+"), j + 1
        else:
            out, i = out + re.escape(p[i]), i + 1
    return re.compile(f"^{out}$")


class Clase:
    def __init__(self, rel, tipo, nombre, cod, mudo, ini, abre, fin):
        self.rel, self.tipo, self.nombre, self.cod, self.mudo = rel, tipo, nombre, cod, mudo
        self.ini, self.abre, self.fin = ini, abre, fin
        self.cabecera = cod[ini:abre]
        self.campos = {m[2]: m[1] for m in re.finditer(r"\b([A-Z]\w*)(?:<[^;=(){}]*>)?\s+(\w+)\s*(?=[;=,)])", mudo[ini:fin])}
        self.metodos: dict[str, list[tuple[int, str, str, str]]] = {}
        self._metodos()

    def _metodos(self) -> None:
        """nombre -> [(posicion, anotaciones, firma, cuerpo)] de los metodos directos de la clase."""
        i, marca = self.abre + 1, self.abre + 1
        while i < self.fin:
            c = self.mudo[i]
            if c in ";}":
                trozo = self.mudo[marca:i]
                m = self._firma(trozo) if c == ";" else None
                if m:
                    self.metodos.setdefault(m[0], []).append((marca + m[1], self.cod[marca:marca + m[1]], self.cod[marca + m[2]:marca + m[3] + 1], ""))
                marca = i + 1
            elif c in "({[":
                j = cierra(self.mudo, i)
                if j < 0:
                    return
                if c == "{":
                    m = self._firma(self.mudo[marca:i])
                    if m:
                        self.metodos.setdefault(m[0], []).append((marca + m[1], self.cod[marca:marca + m[1]], self.cod[marca + m[2]:marca + m[3] + 1], self.cod[i:j + 1]))
                    if not re.search(r"=\s*$|@\w+\s*$", self.mudo[marca:i]):
                        marca = j + 1
                i = j
            i += 1

    @staticmethod
    def _firma(trozo: str):
        """(nombre, inicio de la firma, parentesis que abre, parentesis que cierra). Salta las anotaciones del principio."""
        i = 0
        while True:
            m = re.compile(r"\s*@[\w.]+\s*").match(trozo, i)
            if not m or re.match(r"\s*@interface\b", trozo[i:]):
                break
            i = m.end()
            if i < len(trozo) and trozo[i] == "(":
                j = cierra(trozo, i)
                if j < 0:
                    return None
                i = j + 1
        m = RX_METODO.search(trozo, i)
        if not m or "=" in trozo[i:m.end()] or re.search(r"\b(?:class|interface|record|enum|new|return)\b", trozo[i:m.end()]):
            return None
        j = cierra(trozo, m.end() - 1)
        return (m[1], i + len(trozo[i:]) - len(trozo[i:].lstrip()), m.end() - 1, j) if j > 0 else None


class Spring:
    def __init__(self, archivos, fila, es_test):
        self.fila = fila
        self.java, self.clases, self.consts, self.avisos = {}, {}, {}, []
        self.otros = [(rel, ext, t) for rel, ext, t in archivos if ext in (".yml", ".yaml")]
        for rel, ext, t in archivos:
            if ext == ".java" and not es_test(rel):
                self.java[rel] = limpiar(t)
        for rel, (cod, mudo) in self.java.items():
            for m in RX_CLASE.finditer(mudo):
                abre = mudo.find("{", m.end())
                fin = cierra(mudo, abre) if abre > 0 else -1
                if fin > 0 and ";" not in mudo[m.end():abre]:
                    ini = max(mudo.rfind(";", 0, m.start()), mudo.rfind("}", 0, m.start()), 0)
                    self.clases.setdefault(m[2], Clase(rel, m[1], m[2], cod, mudo, ini, abre, fin))
            for m in re.finditer(r"\bString(\[\])?\s+(\w+)\s*(?:\[\])?\s*=\s*([^;]*);", cod):
                self.consts.setdefault(m[2], re.findall(r'"([^"\n]*)"', m[3]) if m[1] or "{" in m[3] else
                                       [re.fullmatch(r'\s*"([^"\n]*)"\s*', m[3])[1]] if re.fullmatch(r'\s*"([^"\n]*)"\s*', m[3]) else None)
        todo = "\n".join(c for c, _ in self.java.values())
        self.metodo_seguro = bool(re.search(r"@Enable(?:Global)?MethodSecurity\b", todo))
        self.jsr = bool(re.search(r"jsr250Enabled\s*=\s*true", todo))
        self.secured = bool(re.search(r"securedEnabled\s*=\s*true", todo))
        self.es_spring = bool(re.search(r"@SpringBootApplication\b|@(?:Rest)?Controller\b|\borg\.springframework\b", todo))
        self.base = self._base()
        self.reglas, self.regla_donde, self.regla_mal = self._cadena()

    # ------------------------------------------------------------------ configuracion
    def _base(self) -> str:
        for rel, _, t in self.otros:
            if re.search(r"(?:^|/)application\.ya?ml$", rel):
                m = re.search(r"(?m)^\s*(?:context-path|server\.servlet\.context-path)\s*:\s*['\"]?(/[\w/.-]*)", t)
                if m:
                    return m[1].rstrip("/")
        return ""

    def _textos(self, args: str) -> tuple[list[str], bool]:
        """Textos de unos argumentos (con constantes resueltas) y si algo no se ha entendido."""
        res, mal = re.findall(r'"([^"\n]*)"', args), False
        resto = re.sub(r'"[^"\n]*"', "", args)
        if re.search(r'"[^"\n]*"\s*\+|\+\s*"[^"\n]*"', args):
            return res, True
        for x in re.findall(r"(?<![\w.(@])(?:\w+\.)*([A-Za-z_]\w*)(?![\w(.])", re.sub(r"\b(?:HttpMethod|RequestMethod)\s*\.\s*\w+", "", resto)):
            if x in ("new", "String"):
                continue
            v = self.consts.get(x)
            if v is None:
                mal = True
            else:
                res += v
        return res, mal

    def _cadena(self):
        """([(metodo, [patrones] o None = cualquiera, final, entendido)], archivo:linea, motivo si no se puede fiar)."""
        cadenas = []
        for rel, (cod, mudo) in self.java.items():
            for m in re.finditer(r"\bSecurityFilterChain\s+\w+\s*\(", mudo):
                abre = mudo.find("{", cierra(mudo, m.end() - 1))
                fin = cierra(mudo, abre) if abre > 0 else -1
                if fin > 0:
                    cadenas.append((rel, cod, mudo, abre, fin))
        if not cadenas:
            return None, "", ""
        rel, cod, mudo, ini, fin = cadenas[0]
        donde = f"{rel}:{cod.count(chr(10), 0, ini) + 1}"
        if len(cadenas) > 1:
            return [], donde, "hay varias SecurityFilterChain y no se sabe cual manda"
        if re.search(r"\bsecurityMatchers?\s*\(", mudo[ini:fin]):
            return [], donde, "la SecurityFilterChain solo cubre parte de las rutas (securityMatcher)"
        reglas = []
        for m in RX_REGLA.finditer(mudo, ini, fin):
            j = cierra(mudo, m.end() - 1)
            f = RX_FINAL.match(mudo, j + 1) if j > 0 else None
            if j < 0:
                continue
            args = cod[m.end():j]
            met = re.search(r"\bHttpMethod\s*\.\s*(\w+)", args)
            if m[1] == "anyRequest":
                reglas.append((None, None, f[1] if f else "?", bool(f)))
                continue
            pats, mal = self._textos(args)
            if met and not pats and not mal:
                pats = ["/**"]
            reglas.append((met[1] if met else None, pats, f[1] if f else "?", bool(f) and bool(pats) and not mal and m[1] != "regexMatchers" and f[1] not in ("access", "not")))
        for m in re.finditer(r"\bignoring\s*\(\s*\)", "".join(x[1] for x in self.java.values())):
            return reglas, donde, "hay rutas fuera de la seguridad con web.ignoring()"
        if not reglas:
            return [], donde, "no se han entendido las reglas de la SecurityFilterChain"
        return reglas, donde, ""

    def _portero(self, met: str, ruta: str) -> tuple[str, str]:
        """('publica' | 'sesion' | 'rol' | '?', motivo) segun la primera regla que encaja."""
        if self.reglas is None:
            return "?", "no hay SecurityFilterChain en el codigo: comprobar si el proyecto lleva spring-boot-starter-security"
        if self.regla_mal:
            return "?", self.regla_mal
        prueba = re.sub(r"\{[^}]*\}", "x1", ruta)
        for m, pats, final, claro in self.reglas:
            if m and m != met:
                continue
            if not claro:
                return "?", "una regla anterior de la SecurityFilterChain no se entiende"
            if pats is None or any(patron(p).match(prueba) for p in pats):
                return ("publica" if final in ("permitAll", "anonymous") else "sesion" if final in ("authenticated", "fullyAuthenticated", "rememberMe") else "rol"), ""
        return "?", "ninguna regla de la SecurityFilterChain cubre esta ruta"

    # ------------------------------------------------------------------ anotaciones
    def _anotaciones(self, texto: str, sitio: str) -> dict:
        """Lo que piden @PreAuthorize y compania. Solo cuenta si estan encendidas."""
        r = {"sesion": False, "rol": False, "dueno": False, "nota": ""}
        for m in RX_ANOTA_ROL.finditer(texto):
            abre = m.end() + len(texto[m.end():]) - len(texto[m.end():].lstrip())
            fin = cierra(limpiar(texto)[1], abre) if texto[abre:abre + 1] == "(" else -1
            arg = texto[abre + 1:fin] if fin > 0 else ""
            activa = self.metodo_seguro and (m[1] in ("PreAuthorize", "PostAuthorize") or (m[1] == "Secured" and self.secured) or (m[1] in ("RolesAllowed", "DenyAll") and self.jsr))
            if not activa:
                r["nota"] = f"@{m[1]} no hace nada: falta encenderla con @EnableMethodSecurity"
                continue
            if re.search(r"permitAll|isAnonymous", arg):
                continue
            r["sesion"] = True
            if re.search(r"#\w+|returnObject", arg) and re.search(r"authentication|principal|@\w+\.", arg):
                r["dueno"] = True
            elif m[1] != "PostAuthorize" and (re.search(r"has(?:Any|All)?(?:Role|Authorit|Permission)", arg) or m[1] in ("Secured", "RolesAllowed", "DenyAll")) and " or " not in arg:
                r["rol"] = True
        return r

    # ------------------------------------------------------------------ seguir la llamada
    def _implementa(self, tipo: str) -> list[Clase]:
        c = self.clases.get(tipo)
        if c and c.tipo != "interface":
            return [c]
        return [x for x in self.clases.values() if re.search(rf"\bimplements\b[^{{]*\b{re.escape(tipo)}\b", x.cabecera)] or ([c] if c else [])

    def _seguir(self, clase: Clase, cuerpo: str, hondo: int, vistos: set) -> tuple[list[tuple[Clase, str]], bool]:
        """Cuerpos que se ejecutan de verdad desde aqui, y si se ha perdido alguna llamada a una pieza del proyecto."""
        out, perdido = [(clase, cuerpo)], False
        if hondo > 4:
            return out, True
        mudo = limpiar(cuerpo)[1]
        for m in re.finditer(r"(?:\b(\w+)\s*(?:\.|::)\s*|(?<![\w.:]))(\w+)\s*(?=\(|[),;])", mudo):
            objeto, met = m[1], m[2]
            if objeto in (None, "this"):
                destinos = [clase] if met in clase.metodos and mudo[m.end():m.end() + 1] == "(" else []
            else:
                tipo = clase.campos.get(objeto)
                if not tipo or tipo not in self.clases:
                    continue
                destinos = self._implementa(tipo)
                if re.search(r"Repository|Dao\b|JpaRepository|CrudRepository", tipo + destinos[0].cabecera):
                    q = next((x[1] for x in destinos[0].metodos.get(met, [])), "")
                    if "@Query" in q:
                        out.append((destinos[0], q))
                    continue
                if not any(met in d.metodos for d in destinos):
                    perdido |= destinos[0].tipo != "record" and not re.match(r"(?:get|set|is)[A-Z]|builder$", met)
                    continue
            for d in destinos:
                for _, _, firma, cu in d.metodos.get(met, []):
                    if cu and (d.nombre, met, firma) not in vistos:
                        vistos.add((d.nombre, met, firma))
                        mas, p = self._seguir(d, cu, hondo + 1, vistos)
                        out += mas
                        perdido |= p
        return out, perdido

    def _es_del_dueno(self, cuerpos: list[tuple[Clase, str]]) -> bool:
        for _, c in cuerpos:
            mudo = limpiar(c)[1]
            if RX_REPO_DUENO.search(mudo) or ("@Query" in c and re.search(rf"(?i)(?:\.|\b)(?:{DUENO[3:-1]})(?:_?id|\.id)?\s*=\s*[:?]", c)):
                return True
            for m in RX_COMPARA.finditer(mudo):
                if RX_CORTE.search(mudo[max(0, m.start() - 60):m.end() + 160]):
                    return True
        return False

    def _ids_cuerpo(self, firma: str) -> list[str]:
        """Campos con pinta de id en el DTO del @RequestBody / @ModelAttribute."""
        ids = []
        for m in re.finditer(r"@(?:RequestBody|ModelAttribute)\b(?:\([^)]*\))?((?:\s*@\w+(?:\([^)]*\))?)*)\s*(?:final\s+)?(\w+)", firma):
            c = self.clases.get(m[2])
            if c:
                zona = c.cabecera[c.cabecera.find("("):] if c.tipo == "record" else c.cod[c.abre:c.fin]
                ids += [x for x in re.findall(r"\b(?:Long|long|Integer|int|UUID|String)\s+(\w+)\s*(?=[,;)=])", zona) if RX_ID.match(x) and x != "id"]
        return ids

    # ------------------------------------------------------------------ rutas
    def _rutas_de(self, anota: str, pos: int) -> tuple[list[str], list[str], bool]:
        """(rutas, metodos de RequestMapping, entendido) de la anotacion que empieza en pos."""
        m = RX_MAPEO.match(anota, pos)
        i = m.end()
        while i < len(anota) and anota[i].isspace():
            i += 1
        if anota[i:i + 1] != "(":
            return [""], [], True
        args = anota[i + 1:cierra(limpiar(anota)[1], i)]
        mets = re.findall(r"\bRequestMethod\s*\.\s*(\w+)", args) or ([x for x in re.findall(r"\b(GET|POST|PUT|PATCH|DELETE)\b", args)] if m[1] == "Request" else [])
        zona = args
        mudo = limpiar(args)[1]
        con_nombre = re.search(r"\b(?:value|path)\s*=\s*", mudo)
        if con_nombre:
            j = con_nombre.end()
            fin = cierra(mudo, j) + 1 if mudo[j:j + 1] == "{" else mudo.find(",", j)
            zona = args[j:fin if fin > 0 else len(args)]
        elif re.search(r"\b\w+\s*=", re.sub(r'"[^"]*"', "", args)):
            zona = ""
        rutas, mal = self._textos(re.sub(r"\b(?:GET|POST|PUT|PATCH|DELETE)\b", "", zona))
        return rutas or [""], mets, not mal

    def rutas(self) -> list[dict]:
        out = []
        for c in self.clases.values():
            es_ctrl = re.search(r"@(?:Rest)?Controller\b", c.cabecera)
            if not es_ctrl:
                if c.tipo == "interface" and any(RX_MAPEO.search(a) for ms in c.metodos.values() for _, a, _, _ in ms) and "@FeignClient" not in c.cabecera:
                    self.avisos.append(f"Spring: rutas declaradas en una interfaz ({c.rel}: {c.nombre})")
                continue
            mc = RX_MAPEO.search(c.cabecera)
            prefijos, _, claro_c = self._rutas_de(c.cabecera, mc.start()) if mc else ([""], [], True)
            de_clase = self._anotaciones(c.cabecera, c.rel)
            con_ruta = 0
            for nombre, versiones in c.metodos.items():
                for pos, anota, firma, cuerpo in versiones:
                    m = RX_MAPEO.search(anota)
                    if not m:
                        continue
                    con_ruta += 1
                    rutas, mets, claro = self._rutas_de(anota, m.start())
                    verbos = [VERBOS[m[1]]] if m[1] in VERBOS else mets or ["GET", "POST", "PUT", "PATCH", "DELETE"]
                    propia = self._anotaciones(anota, c.rel)
                    guarda = propia if RX_ANOTA_ROL.search(anota) else de_clase  # la del metodo sustituye a la de la clase
                    n = c.cod.count("\n", 0, pos) + 1
                    for pre in prefijos:
                        for r in rutas:
                            for v in verbos:
                                out.append(self._una(c, v, "/" + "/".join(x.strip("/") for x in (pre, r) if x.strip("/")), n, firma, cuerpo, guarda, claro and claro_c))
            if not con_ruta and re.search(r"\bimplements\b|\bextends\b", c.cabecera):
                self.avisos.append(f"Spring: controlador que hereda sus rutas ({c.rel}: {c.nombre})")
        return out

    def _una(self, c: Clase, met: str, ruta: str, n: int, firma: str, cuerpo: str, guarda: dict, claro: bool) -> dict:
        f = self.fila(met, (self.base + ruta) or "/", c.rel, n, "Spring")
        portero, motivo = self._portero(met, ruta) if claro else ("?", "la ruta lleva una constante que no se ha podido leer")
        f["sesion"] = portero in ("sesion", "rol") or guarda["sesion"]
        f["rol"] = f["rol_duro"] = portero == "rol" or guarda["rol"]
        f["perdido"] = portero == "?" and not guarda["sesion"]
        f["nota"] = guarda["nota"] or (motivo if f["perdido"] else "")
        f["donde"] = (f"{c.rel}:{n}" if guarda["sesion"] else self.regla_donde) if f["sesion"] else ""
        cuerpos, perdido = self._seguir(c, cuerpo, 0, set())
        params = [x for x in re.findall(r"@RequestParam\b(?:\([^)]*\))?\s*(?:final\s+)?[\w<>]+\s+(\w+)", firma) if RX_ID.match(x)]
        en_ruta = [x for x in re.findall(r"\{\*?(\w+)[^}]*\}", ruta) if x.lower() not in ("page", "slug", "lang", "version", "token", "code", "hash", "firma", "signature")]
        extra = params + self._ids_cuerpo(firma)
        f["ids"] = list(dict.fromkeys(en_ruta + extra))
        texto = "\n".join(limpiar(x)[1] for _, x in cuerpos)
        f["usa_id"] = bool(f["ids"]) and bool(RX_POR_ID.search(texto) or extra or re.search(r"\.\s*find\w*By\w*\(", texto))
        f["directo"] = bool(RX_POR_ID.search(texto))
        de_sesion = bool(RX_SESION.search(limpiar(firma)[1]) or RX_SESION.search(texto) or any("@AuthenticationPrincipal" in x for x in (firma,)))
        if guarda["dueno"] or (f["sesion"] and de_sesion and f["ids"] and self._es_del_dueno(cuerpos)):
            f["dueno"], f["donde"] = True, f"{c.rel}:{n}"
        elif f["sesion"] and f["ids"] and perdido:
            f["perdido"], f["nota"] = True, f["nota"] or "hay una llamada que no se ha podido seguir"
        elif f["sesion"] and f["ids"] and not de_sesion and self._es_del_dueno(cuerpos):
            f["nota"] = "el id del usuario viene en la peticion, no de la sesion"
        return f

    def no_probado(self) -> list[str]:
        out = list(dict.fromkeys(self.avisos))
        todo = "\n".join(c for c, _ in self.java.values())
        for nombre, rx in (("Spring WebFlux funcional", r"\bRouterFunction\s*<"), ("Spring Data REST", r"@(?:Repository|BasePath)?RestResource\b|@RepositoryRestResource\b")):
            if re.search(rx, todo):
                out.append(nombre)
        if self.es_spring and not any(re.search(r"@(?:Rest)?Controller\b", c.cabecera) for c in self.clases.values()):
            out.append("Spring: todavia no hay ningun controlador, no hay rutas que mirar")
        return out
