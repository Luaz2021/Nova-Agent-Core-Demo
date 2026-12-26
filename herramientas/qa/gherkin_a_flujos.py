#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""15/12 (F1 de las 7 capas): Gherkin de la capa 01 -> flujos del QA nivel 2.

Pasa los escenarios Gherkin de `docs/01-aceptacion.md` de un proyecto a la clave "flujos" del qa.json, con el
formato que ya usa `qa.py nivel2` (ver QA_JSON.md). Nunca inventa nada: lo que no entiende se salta y se lista.

Uso:
  python gherkin_a_flujos.py <raiz_proyecto> [--aceptacion docs/01-aceptacion.md] [--qa-json <ruta>]
                             [--tipo web|flet|movil] [--seco]
  python gherkin_a_flujos.py <raiz_proyecto> --maestro DIR [--app-id com.x.y] [--aceptacion ...] [--qa-json <ruta>]

Gramatica (el texto entre comillas dobles es el dato; mayusculas y tildes no importan al reconocer los verbos):
  Caracteristica: / Feature:      cabecera opcional, se ignora.
  Etiquetas (linea anterior al escenario): @web | @flet | @movil, @rol:admin, @parte:panel, @id:nombre
  Escenario: / Scenario: <titulo> nombre = slug del titulo (minusculas, sin tildes, [a-z0-9_]); con @id:xxx, ese.
  Dado que soy "admin" | Dado un usuario "admin" | Dado que entro como "admin"            -> rol
  Dado que estoy en "/login"          (web: url)   | Dado que estoy en la vista "login"   (flet: vista;
                                                      en flet tambien vale  estoy en "login")
  Cuando relleno "Correo" con la variable QA_ADMIN_USUARIO  (o con la variable "QA_...") -> rellenar + valor_env
  Cuando relleno "Nombre" con "Ana"                                                      -> rellenar + valor
      Si el campo parece secreto (clave, contrasena, password, token, secret, pin) y lleva valor literal, el
      escenario NO se convierte (usa una variable de entorno). Nunca se escribe un secreto.
  Cuando pulso "Entrar" | hago clic en "Entrar" | pincho en "Entrar"                      -> clic
  Cuando voy a "/reservas"                                                               -> ir (solo web)
  Entonces veo "Reservas" | aparece "Reservas"                                           -> espera_texto
  Entonces estoy en "/panel" | la url es "/panel"                                        -> espera_url (solo web)
  Y / Pero / And / But continuan el tipo del paso anterior. Tambien Given/When/Then en ingles
  (I am "admin", I am on "/login", I fill "A" with the variable X, I fill "A" with "b", I click "X",
  I go to "/x", I see "X", the url is "/x").
  Lineas vacias, comentarios # y texto fuera de escenarios se ignoran. Un Esquema del escenario / Scenario Outline
  no se admite: se avisa y se salta.

Tipo del flujo: etiqueta @web/@flet/@movil > --tipo > deducido del qa.json (clave "web" -> web; "flet" -> flet) > error.
Un escenario sin rol, sin punto de partida o con una linea que no se entiende se SALTA (con motivo y numero de linea).

Fusion NO destructiva: anade al final de "flujos" (la crea si falta). Un flujo con el mismo nombre no se toca. Con
@parte:X anade el nombre a partes[nombre==X].flujos si esa parte existe (si no, aviso; no se crea).

Maestro (--maestro DIR, 15/12, Claude): ademas del modo normal NO se mezcla con el: con --maestro SOLO se escriben YAML de
Maestro en DIR (un <nombre>.yaml por escenario @movil, mas un config.yaml si no existia) y NO se toca el qa.json (ni se
exige que exista si se da --app-id). El tipo por defecto con --maestro es "movil": los escenarios @web/@flet se omiten
(no cuentan como saltados). Sin --maestro, un escenario @movil se salta (solo se convierte con --maestro). El appId sale de
--app-id o de movil.paquete del qa.json; sin ninguno -> error de config (codigo 3). Traduccion:
  (cabecera)  appId: <app-id>  +  ---  +  - launchApp (clearState: true)
  rellenar "X" con la variable V -> - tapOn: "X" + - inputText: ${V}   (el valor NUNCA se escribe; Maestro lo lee con -e V=...)
  rellenar "X" con "lit"         -> - tapOn: "X" + - inputText: "lit"  (campos secretos con literal: ya se saltan)
  clic "X" -> - tapOn: "X"  |  espera_texto "X" -> - assertVisible: "X"  |  al final - takeScreenshot: <nombre>
  ir / espera_url (solo web)     -> escenario saltado con motivo. El punto de partida "estoy en ..." se ignora (launchApp).
Los selectores (tapOn/assertVisible) son regex en Maestro: se escapan los metacaracteres para que el texto sea literal.
Un <nombre>.yaml existente que no lleve la marca de "generado" no se pisa (se avisa); config.yaml existente tampoco.

Salida: 1a linea `GHERKIN->FLUJOS: N añadidos, M ya existían, K saltados`, luego una linea por saltado.
Codigos: 0 todo bien, 1 hubo saltados, 3 error de configuracion.
Solo libreria estandar.
"""
import argparse
import copy
import json
import os
import re
import sys
import unicodedata

CODIGO_OK, CODIGO_SALTADOS, CODIGO_CONFIG = 0, 1, 3


class Flujo(dict):
    """Un flujo del qa.json (dict normal al serializar). `.parte` guarda la etiqueta @parte para fusionar."""
    parte = None
    titulo = ""


def _plegar(s):
    """Minusculas y sin tildes, conservando la longitud (permite usar posiciones sobre el original)."""
    return "".join(unicodedata.normalize("NFD", c)[0] for c in s).lower()


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "_", _plegar(s)).strip("_")


_SECRETO = re.compile(r"clave|contrasena|password|token|secret|\bpin\b")
_VAR_OK = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_PALABRA = re.compile(r"^(dado|cuando|entonces|pero|given|when|then|and|but|y)\b\s*(.*)$")
_ESQUEMA = re.compile(r"^(esquema del escenario|scenario outline|scenario template)\b")
_ESCENARIO = re.compile(r"^(escenario|scenario)\s*:")
_CABECERA = re.compile(r"^(caracteristica|feature|antecedentes|background|ejemplos|examples|reglas?|rule)\b\s*:")

_PREF = r"(?:el campo |the field |the )?"
_RELLENAR = r"(?:relleno|escribo|introduzco|i fill in|i fill|i type|i enter)"
_RE_ROL = re.compile(r'^(?:soy|un usuario|el usuario|entro como|me identifico como|i am logged in as|i log in as|'
                     r'i login as|i am a|i am|a user|the user)\s+""$')
_RE_INICIO = re.compile(r'^(?:estoy en|i am on|i am at|i am in)\s+(la vista |la pantalla |the view |the screen |'
                        r'la pagina |the page )?""$')
_RE_URL = re.compile(r'^(estoy en|i am on|la url es|la url contiene|la url deberia ser|the url is|the url should be|'
                     r'the url contains|the url should contain|the current url is)\s+(?:la pagina |the page )?""$')
_RE_VAR = re.compile(r'^' + _RELLENAR + r'\s+' + _PREF + r'""\s+(?:con|with)\s+(?:la variable de entorno|la variable|'
                     r'the environment variable|the env variable|the variable|variable)\s+(""|\S+)$')
_RE_LIT = re.compile(r'^' + _RELLENAR + r'\s+' + _PREF + r'""\s+(?:con|with)\s+""$')
_RE_CLIC = re.compile(r'^(?:pulso sobre|pulso|hago clic en|hago click en|hago clic sobre|pincho en|pincho sobre|'
                      r'clico en|i click on|i click|i press|i tap)\s+(?:el |la |the )?(?:boton |enlace |button |link )?""$')
_RE_IR = re.compile(r'^(?:voy a|navego a|i go to|i navigate to|i visit)\s+(?:la pagina |the page )?""$')
_RE_TEXTO = re.compile(r'^(?:veo|aparece|aparecen|se muestra|debo ver|deberia ver|i see|i should see|should see|'
                       r'i can see)\s+(?:el texto |the text )?""(?:\s+(?:en pantalla|on screen))?$')


class _Esc:
    def __init__(self, titulo, linea, tags):
        self.titulo, self.linea = titulo, linea
        self.tipo_tag = self.rol_tag = self.parte = self.id = None
        self.error = None            # (linea, motivo): el primero que aparezca
        for t in tags:
            k, _, v = t[1:].partition(":")
            k = _plegar(k)
            if k in ("web", "flet", "movil"):
                if self.tipo_tag and self.tipo_tag != k:
                    self.error = (linea, "etiquetas de tipo incompatibles (@web, @flet, @movil) a la vez")
                self.tipo_tag = k
            elif k == "rol" and v:
                self.rol_tag = v
            elif k == "parte" and v:
                self.parte = v
            elif k == "id" and v:
                self.id = v
        self.rol = None
        self.inicio = None           # (valor, vista_explicita, linea)
        self.pasos = []              # (clave, dato_paso, linea)
        self.ctx = None
        self.hay_pasos = False

    def fallo(self, linea, motivo):
        if self.error is None:
            self.error = (linea, motivo)


def _reconocer(tpl, args, rest, ctx):
    """Devuelve (clase, datos) o None. tpl: texto plegado con los datos entre comillas sustituidos por \"\"."""
    if _RE_ROL.match(tpl):
        return "rol", args[0]
    m = _RE_URL.match(tpl)
    if m and (ctx == "then" or not m.group(1) in ("estoy en", "i am on")):
        return "url", args[0]
    if ctx != "then":
        m = _RE_INICIO.match(tpl)
        if m:
            vista = bool(m.group(1)) and _plegar(m.group(1)).strip() in (
                "la vista", "la pantalla", "the view", "the screen")
            return "inicio", (args[0], vista)
    m = _RE_VAR.match(tpl)
    if m:
        if m.group(1) == '""':
            var = args[1]
        else:
            var = rest.split()[-1].strip(".,;:\"'")
        return "var", (args[0], var)
    if _RE_LIT.match(tpl):
        return "lit", (args[0], args[1])
    if _RE_CLIC.match(tpl):
        return "clic", args[0]
    if _RE_IR.match(tpl):
        return "ir", args[0]
    if _RE_TEXTO.match(tpl):
        return "texto", args[0]
    return None


def _procesar_paso(esc, n, palabra, rest):
    p = _plegar(palabra)
    if p in ("dado", "given"):
        esc.ctx = "given"
    elif p in ("cuando", "when"):
        esc.ctx = "when"
    elif p in ("entonces", "then"):
        esc.ctx = "then"
    elif esc.ctx is None:
        esc.fallo(n, "línea %d: «%s» sin un paso anterior (Dado/Cuando/Entonces) del que continuar" % (n, palabra))
        return
    esc.hay_pasos = True
    args = re.findall(r'"([^"]*)"', rest)
    tpl = re.sub(r'"[^"]*"', '""', rest)
    tpl = re.sub(r"\s+", " ", _plegar(tpl)).strip().rstrip(".").strip()
    tpl = re.sub(r"^(?:que|that) ", "", tpl)
    if '"' in tpl.replace('""', ""):
        esc.fallo(n, "línea %d: comillas sin cerrar en «%s»" % (n, rest))
        return
    r = _reconocer(tpl, args, rest, esc.ctx)
    if r is None:
        esc.fallo(n, "línea %d: no se entiende «%s %s»" % (n, palabra, rest))
        return
    clase, d = r
    datos = [d] if isinstance(d, str) else list(d)
    if any(isinstance(x, str) and not x.strip() for x in datos):
        esc.fallo(n, "línea %d: dato vacío en «%s %s»" % (n, palabra, rest))
        return
    if clase == "rol":
        esc.rol = d
    elif clase in ("inicio", "url") and clase == "inicio":
        if esc.inicio is not None:
            esc.fallo(n, "línea %d: punto de partida repetido" % n)
        else:
            esc.inicio = (d[0], d[1], n)
    elif clase == "url":
        esc.pasos.append(("espera_url", {"espera_url": d}, n))
    elif clase == "var":
        if not _VAR_OK.match(d[1]):
            esc.fallo(n, "línea %d: nombre de variable de entorno no válido «%s»" % (n, d[1]))
        else:
            esc.pasos.append(("rellenar", {"rellenar": d[0], "valor_env": d[1]}, n))
    elif clase == "lit":
        if _SECRETO.search(_plegar(d[0])):
            esc.fallo(n, "línea %d: el campo «%s» parece secreto y lleva valor literal; usa una variable de entorno "
                         "(con la variable QA_...)" % (n, d[0]))
        else:
            esc.pasos.append(("rellenar", {"rellenar": d[0], "valor": d[1]}, n))
    elif clase == "clic":
        esc.pasos.append(("clic", {"clic": d}, n))
    elif clase == "ir":
        esc.pasos.append(("ir", {"ir": d}, n))
    elif clase == "texto":
        esc.pasos.append(("espera_texto", {"espera_texto": d}, n))


def _cerrar(esc, tipo_defecto, flujos, saltados, nombres):
    def salta(linea, motivo):
        saltados.append((esc.titulo, linea, motivo))

    if esc.error:
        return salta(*esc.error)
    tipo = esc.tipo_tag or tipo_defecto
    if tipo is None:
        return salta(esc.linea, "tipo indeterminado: usa @web/@flet/@movil o --tipo")
    rol = esc.rol or esc.rol_tag
    if not rol:
        return salta(esc.linea, 'sin rol: falta «Dado que soy "rol"» o la etiqueta @rol:xxx')
    inicio = None
    if tipo != "movil":     # en movil el punto de partida es launchApp: el «estoy en» se ignora
        if esc.inicio is None:
            return salta(esc.linea, 'sin punto de partida: falta «Dado que estoy en "/ruta"» (web) o «en la vista "x"» (flet)')
        inicio, vista_expl, linea_ini = esc.inicio
        if tipo == "web" and vista_expl:
            return salta(linea_ini, "«la vista» solo vale en flet; en web usa la url")
    for clave, _, n in esc.pasos:
        if tipo == "flet" and clave in ("ir", "espera_url"):
            return salta(n, "línea %d: «%s» solo existe en web (en flet son rellenar, clic, espera_texto)" % (n, clave))
        if tipo == "movil" and clave in ("ir", "espera_url"):
            return salta(n, "línea %d: «%s» es un paso solo-web, no existe en móvil (Maestro)" % (n, clave))
    if not esc.pasos:
        return salta(esc.linea, "sin pasos")
    nombre = _slug(esc.id) if esc.id else _slug(esc.titulo)
    if not nombre:
        return salta(esc.linea, "no se puede sacar un nombre del título (usa @id:xxx)")
    if nombre in nombres:
        return salta(esc.linea, "nombre repetido «%s» (usa @id:xxx)" % nombre)
    nombres.add(nombre)
    f = Flujo()
    f["nombre"] = nombre
    f["rol"] = rol
    f["tipo"] = tipo
    if tipo != "movil":
        f["vista" if tipo == "flet" else "url"] = inicio
    f["pasos"] = [dict(p) for _, p, _ in esc.pasos]
    f.parte = esc.parte
    f.titulo = esc.titulo
    flujos.append(f)


def parsear(texto, tipo_defecto=None):
    """Gherkin -> (flujos, saltados). saltados = lista de (titulo, linea, motivo)."""
    flujos, saltados, nombres = [], [], set()
    esc, tags, en_bloque = None, [], False
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    # 15/12: es Markdown. Comentarios HTML <!-- --> fuera (conservando los numeros de linea) y bloques ``` ignorados.
    texto = re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), texto, flags=re.S)
    for n, crudo in enumerate(texto.split("\n"), 1):
        linea = crudo.replace("“", '"').replace("”", '"').strip()
        if linea.startswith("```") or linea.startswith("~~~"):
            en_bloque = not en_bloque
            continue
        if en_bloque or not linea or linea.startswith("#"):
            continue
        pl = _plegar(linea)
        if linea.startswith("@"):
            if esc:
                _cerrar(esc, tipo_defecto, flujos, saltados, nombres)
                esc = None
            tags += [t for t in linea.split() if t.startswith("@")]
            continue
        if _ESQUEMA.match(pl):
            if esc:
                _cerrar(esc, tipo_defecto, flujos, saltados, nombres)
            esc, tags = None, []
            titulo = linea.split(":", 1)[1].strip() if ":" in linea else linea
            saltados.append((titulo, n, "Esquema del escenario / Scenario Outline no se admite"))
            continue
        if _ESCENARIO.match(pl):
            if esc:
                _cerrar(esc, tipo_defecto, flujos, saltados, nombres)
            esc = _Esc(linea.split(":", 1)[1].strip(), n, tags)
            tags = []
            continue
        if _CABECERA.match(pl):
            if esc:
                _cerrar(esc, tipo_defecto, flujos, saltados, nombres)
            esc, tags = None, []
            continue
        if esc is None:
            continue
        m = _PALABRA.match(pl)
        if m:
            _procesar_paso(esc, n, linea[:m.end(1)], linea[m.start(2):].strip())
        elif esc.hay_pasos:
            esc.fallo(n, "línea %d: no se entiende «%s» (se espera Dado/Cuando/Entonces/Y/Pero)" % (n, linea))
        # si aun no hay pasos, es la descripcion del escenario: se ignora
    if esc:
        _cerrar(esc, tipo_defecto, flujos, saltados, nombres)
    return flujos, saltados


def fusionar(qa, flujos):
    """Anade los flujos nuevos sin tocar nada. Devuelve (qa_nuevo, añadidos, existentes, avisos)."""
    nuevo = copy.deepcopy(qa)
    lista = nuevo.get("flujos")
    if lista is None:
        lista = nuevo["flujos"] = []
    if not isinstance(lista, list):
        raise ValueError('"flujos" del qa.json no es una lista')
    existentes_n = {f.get("nombre") for f in lista if isinstance(f, dict)}
    anadidos, existentes, avisos = [], [], []
    for f in flujos:
        nombre = f["nombre"]
        if nombre in existentes_n:
            existentes.append(nombre)
            continue
        lista.append(dict(copy.deepcopy(dict(f))))
        existentes_n.add(nombre)
        anadidos.append(nombre)
        parte = getattr(f, "parte", None)
        if parte:
            partes = nuevo.get("partes")
            p = next((x for x in partes if isinstance(x, dict) and x.get("nombre") == parte), None) \
                if isinstance(partes, list) else None
            if p is None:
                avisos.append("flujo «%s»: la parte «%s» no existe en el qa.json (no se crea)" % (nombre, parte))
            else:
                pf = p.setdefault("flujos", [])
                if nombre not in pf:
                    pf.append(nombre)
    return nuevo, anadidos, existentes, avisos


MARCA_MAESTRO = "# Generado por gherkin_a_flujos.py --maestro"
_APP_ID_OK = re.compile(r"^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)+$")
_META_REGEX = re.compile(r"([.^$*+?()\[\]{}|\\])")


def _yaml_str(s):
    """Escalar YAML entre comillas dobles (JSON es YAML valido); los separadores raros de linea van escapados."""
    return json.dumps(s, ensure_ascii=False).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def _yaml_selector(s):
    """tapOn/assertVisible de Maestro interpretan el texto como regex: se escapa para que sea literal."""
    return _yaml_str(_META_REGEX.sub(r"\\\1", s))


def a_maestro(flujo, app_id):
    """Flujo @movil -> (texto_yaml, None) o (None, motivo). Nunca escribe el valor de una variable de entorno."""
    L = [MARCA_MAESTRO + " (no edites: se regenera)", "# Escenario: " + (getattr(flujo, "titulo", "") or flujo["nombre"]).replace("\n", " "),
         "# Rol: " + str(flujo.get("rol", "")).replace("\n", " "), "appId: " + app_id, "---",
         "- launchApp:", "    clearState: true"]
    for p in flujo["pasos"]:
        if "rellenar" in p:
            L.append("- tapOn: " + _yaml_selector(p["rellenar"]))
            if "valor_env" in p:
                L.append("- inputText: ${%s}" % p["valor_env"])
            else:
                if "${" in p["valor"]:
                    return None, "el valor literal «%s» contiene «${» (Maestro lo evaluaría como variable)" % p["valor"]
                L.append("- inputText: " + _yaml_str(p["valor"]))
        elif "clic" in p:
            L.append("- tapOn: " + _yaml_selector(p["clic"]))
        elif "espera_texto" in p:
            L.append("- assertVisible: " + _yaml_selector(p["espera_texto"]))
        else:
            return None, "paso sin traducción a Maestro: %s" % list(p)
    L.append("- takeScreenshot: " + flujo["nombre"])
    return "\n".join(L) + "\n", None


CONFIG_MAESTRO = (MARCA_MAESTRO + "\n# Workspace de Maestro: ejecuta todos los flujos de esta carpeta (maestro test <carpeta>).\n"
                  'flows:\n  - "*"\n')


def _main_maestro(a, ruta_ac, texto):
    destino = a.maestro
    app_id = a.app_id
    if not app_id:
        ruta_qa = a.qa_json or os.path.join(a.raiz, "qa.json")
        if os.path.isfile(ruta_qa):
            try:
                with open(ruta_qa, "rb") as fh:
                    qa = json.loads(fh.read().decode("utf-8-sig"))
                mov = qa.get("movil") if isinstance(qa, dict) else None
                app_id = mov.get("paquete") if isinstance(mov, dict) else None
            except (OSError, UnicodeDecodeError, ValueError) as e:
                print("ERROR: qa.json ilegible (%s): %s" % (ruta_qa, e))
                return CODIGO_CONFIG
    if not app_id or not isinstance(app_id, str):
        print('ERROR: sin appId: usa --app-id com.x.y o pon "movil": {"paquete": "..."} en el qa.json')
        return CODIGO_CONFIG
    if not _APP_ID_OK.match(app_id):
        print("ERROR: appId no válido (esperado com.empresa.app): %s" % app_id)
        return CODIGO_CONFIG
    flujos, saltados = parsear(texto, a.tipo or "movil")
    omitidos = [f["nombre"] for f in flujos if f["tipo"] != "movil"]
    flujos = [f for f in flujos if f["tipo"] == "movil"]
    escritos, existentes = [], []
    try:
        os.makedirs(destino, exist_ok=True)
        for f in flujos:
            if f["nombre"] == "config":
                saltados.append((getattr(f, "titulo", f["nombre"]), 0, "el nombre «config» está reservado en Maestro (usa @id:xxx)"))
                continue
            y, motivo = a_maestro(f, app_id)
            if y is None:
                saltados.append((getattr(f, "titulo", f["nombre"]), 0, motivo))
                continue
            ruta = os.path.join(destino, f["nombre"] + ".yaml")
            if os.path.exists(ruta):
                with open(ruta, "rb") as fh:
                    previo = fh.read(len(MARCA_MAESTRO.encode()) + 4).decode("utf-8", "replace").lstrip("\ufeff")
                if not previo.startswith(MARCA_MAESTRO):
                    existentes.append(f["nombre"])
                    continue
            _escribir_atomico(ruta, y.encode("utf-8"))
            escritos.append(f["nombre"])
        cfg = os.path.join(destino, "config.yaml")
        cfg_nota = None
        if escritos:
            if os.path.exists(cfg):
                cfg_nota = "config.yaml ya existe, no se cambia"
            else:
                _escribir_atomico(cfg, CONFIG_MAESTRO.encode("utf-8"))
                cfg_nota = "config.yaml creado"
    except OSError as e:
        print("ERROR: no se puede escribir en %s: %s" % (destino, e))
        return CODIGO_CONFIG
    print("GHERKIN->MAESTRO: %d escritos, %d ya existían (no se pisan), %d saltados" % (len(escritos), len(existentes), len(saltados)))
    for titulo, linea, motivo in saltados:
        print('- SALTADO «%s»%s: %s' % (titulo, " (línea %d)" % linea if linea else "", motivo))
    for n in existentes:
        print("- %s.yaml: ya existe y no es generado, no se pisa" % n)
    if omitidos:
        print("- omitidos (no son @movil): %s" % ", ".join(omitidos))
    if cfg_nota:
        print("- " + cfg_nota)
    print("- el qa.json no se toca; variables: pásalas a Maestro con -e NOMBRE=valor (nunca están en los YAML)")
    return CODIGO_SALTADOS if saltados else CODIGO_OK


def _escribir_atomico(ruta, datos):
    tmp = ruta + ".tmp_gherkin"
    with open(tmp, "wb") as fh:
        fh.write(datos)
    os.replace(tmp, ruta)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Gherkin de docs/01-aceptacion.md -> flujos del qa.json")
    ap.add_argument("raiz")
    ap.add_argument("--aceptacion", default=os.path.join("docs", "01-aceptacion.md"))
    ap.add_argument("--qa-json", dest="qa_json")
    ap.add_argument("--tipo", choices=["web", "flet", "movil"])
    ap.add_argument("--seco", action="store_true")
    ap.add_argument("--maestro", metavar="DIR", help="escribe YAML de Maestro (escenarios @movil) en DIR; no toca el qa.json")
    ap.add_argument("--app-id", dest="app_id", help="appId de Maestro (si no, movil.paquete del qa.json)")
    a = ap.parse_args(argv)

    if not os.path.isdir(a.raiz):
        print("ERROR: la raíz del proyecto no existe: %s" % a.raiz)
        return CODIGO_CONFIG
    ruta_ac = a.aceptacion if os.path.isabs(a.aceptacion) else os.path.join(a.raiz, a.aceptacion)
    if not os.path.isfile(ruta_ac):
        print("ERROR: no existe el archivo de aceptación: %s" % ruta_ac)
        return CODIGO_CONFIG
    ruta_qa = a.qa_json or os.path.join(a.raiz, "qa.json")
    if a.app_id and not a.maestro:
        print("ERROR: --app-id solo tiene sentido con --maestro")
        return CODIGO_CONFIG
    if not a.maestro and not os.path.isfile(ruta_qa):
        print("ERROR: no existe el qa.json (no se crea): %s" % ruta_qa)
        return CODIGO_CONFIG
    try:
        with open(ruta_ac, "rb") as fh:
            texto = fh.read().decode("utf-8-sig")
    except (OSError, UnicodeDecodeError) as e:
        print("ERROR: no se puede leer %s: %s" % (ruta_ac, e))
        return CODIGO_CONFIG
    if a.maestro:
        return _main_maestro(a, ruta_ac, texto)
    try:
        with open(ruta_qa, "rb") as fh:
            crudo = fh.read()
        con_bom = crudo.startswith(b"\xef\xbb\xbf")
        txt_qa = crudo.decode("utf-8-sig")
        qa = json.loads(txt_qa)
        if not isinstance(qa, dict):
            raise ValueError("la raíz del JSON no es un objeto")
    except (OSError, UnicodeDecodeError, ValueError) as e:
        print("ERROR: qa.json ilegible (%s): %s" % (ruta_qa, e))
        return CODIGO_CONFIG
    crlf = "\r\n" in txt_qa
    termina_nl = txt_qa.endswith("\n")

    tipo = a.tipo
    if tipo is None:
        tipo = "web" if "web" in qa else ("flet" if "flet" in qa else None)
    flujos, saltados = parsear(texto, tipo)
    moviles = [f for f in flujos if f["tipo"] == "movil"]
    if moviles:     # los @movil solo se convierten con --maestro
        flujos = [f for f in flujos if f["tipo"] != "movil"]
        saltados += [(getattr(f, "titulo", f["nombre"]), 0, "escenario @movil: solo se convierte con --maestro DIR") for f in moviles]
    if tipo is None and any(s[2].startswith("tipo indeterminado") for s in saltados):
        print("ERROR: tipo indeterminado: el qa.json no tiene clave \"web\" ni \"flet\"; usa --tipo o etiquetas @web/@flet")
        return CODIGO_CONFIG
    try:
        nuevo, anadidos, existentes, avisos = fusionar(qa, flujos)
    except ValueError as e:
        print("ERROR: %s" % e)
        return CODIGO_CONFIG

    print("GHERKIN->FLUJOS: %d añadidos, %d ya existían, %d saltados" % (len(anadidos), len(existentes), len(saltados)))
    for titulo, linea, motivo in saltados:
        print('- SALTADO «%s» (línea %d): %s' % (titulo, linea, motivo))
    for n in existentes:
        print("- %s: ya existe, no se cambia" % n)
    for av in avisos:
        print("- AVISO: %s" % av)
    if a.seco:
        print("(--seco: no se escribe nada) flujos nuevos:")
        print(json.dumps([f for f in nuevo.get("flujos", []) if f.get("nombre") in set(anadidos)],
                         indent=2, ensure_ascii=False))
    elif anadidos or avisos:
        if anadidos:
            salida = json.dumps(nuevo, indent=2, ensure_ascii=False)
            if termina_nl:
                salida += "\n"
            if crlf:
                salida = salida.replace("\n", "\r\n")
            datos = salida.encode("utf-8")
            if con_bom:
                datos = b"\xef\xbb\xbf" + datos
            try:
                _escribir_atomico(ruta_qa, datos)
            except OSError as e:
                print("ERROR: no se puede escribir %s: %s" % (ruta_qa, e))
                return CODIGO_CONFIG
    return CODIGO_SALTADOS if saltados else CODIGO_OK


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
