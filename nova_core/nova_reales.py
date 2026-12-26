"""14/12 (Claude, OK del usuario): registro de PROYECTOS REALES por repositorio remoto (o por ruta si no hay remoto).

Los proyectos reales del usuario viven en GitHub y en carpetas distintas en cada equipo, y no siempre tienen AGENTS.md.
Aqui se guardan por la url normalizada del remoto (github.com/usuario/repo), que es igual en todos los equipos.
Solo libreria estandar. Nunca lanza git: lee .git/config como texto. Nunca imprime credenciales.

Formato de proyectos_reales.json:
  {"repos": [{"repo": "github.com/a/b", "nombre": "B", "tipo": "cliente", "desde": "2026-12-14", "origen": "usuario"}],
   "rutas": []}   # rutas: plan B para repos sin remoto (ruta absoluta en minusculas, por equipo)

  20/12 (Claude, modos de trabajo): cada repo puede llevar "modo" (ver MODOS); la lista "modos" guarda el modo de repos
  que NO son proyectos reales (p. ej. un ticket en un repo de un tercero) y NO cuenta para es_real.

CLI: python nova_reales.py lista | marca <ruta> [--nombre X] [--tipo cliente|trabajo|propio] [--modo M] | quita <repo_o_ruta> | es <ruta> | modo <ruta> [<modo>]
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

import nova_sistema

CASA_NOVA = Path(__file__).resolve().parent
_CACHE: dict = {"mtime": None, "ruta": None, "datos": {"repos": [], "rutas": []}, "raices": {}}


def archivo() -> Path:
    """Se resuelve en cada llamada para que las pruebas puedan cambiar NOVA_REALES_PATH."""
    return Path(os.environ.get("NOVA_REALES_PATH") or (Path(__file__).parent / "proyectos_reales.json"))


# 20/12 (Claude, modos de trabajo): contrato comun con nova_capas / hooks.
MODOS = ("nuevo", "propio_en_marcha", "repo_compartido", "ticket", "arreglo_urgente", "prueba")
MODOS_EXISTENTE = ("propio_en_marcha", "repo_compartido", "ticket", "arreglo_urgente")

ARCHIVO = archivo()  # valor al importar (informativo); las funciones usan archivo()

# 22/12 (Claude, casos reales): un repo con remoto de un dueño propio cuenta solo como proyecto real propio.
# Las cuentas propias las pone cada usuario en nova_hooks_config.json (mis_cuentas_git); vacio = no se adivina.
SEGMENTOS_NO_PROPIOS = ("zona_pruebas", "scratch", "temporal", "temporales", "temp", "tmp", "_backups", ".gemini")
ZONA_CLIENTES = "mis_proyectos"  # por defecto; se cambia con "carpetas_proyectos" en nova_hooks_config.json


def conf(clave: str, defecto=True):
    """Interruptor de nova_hooks_config.json (si no se puede leer: el valor por defecto)."""
    try:
        return json.loads((CASA_NOVA / "nova_hooks_config.json").read_text(encoding="utf-8")).get(clave, defecto)
    except (OSError, ValueError):
        return defecto


def es_propio(raiz) -> bool:
    """Repo git con remoto de un dueño propio y fuera de pruebas/temporales/copias/arnes. Sin red: solo .git/config."""
    try:
        if conf("propios_reales") is False or _prohibida(Path(str(raiz))):
            return False
        partes = _ruta_norm(raiz).split(os.sep)
        if any(p in SEGMENTOS_NO_PROPIOS for p in partes):
            return False
        rem = remoto_de(raiz).split("/")
        return len(rem) >= 3 and rem[0] == "github.com" and rem[1] in nova_sistema.mis_cuentas()
    except Exception:
        return False


def hijo_zona(ruta) -> Path | None:
    """Carpeta de proyecto (<...>/MIS_PROYECTOS/<nombre>) que contiene 'ruta', o None."""
    try:
        p = Path(os.path.normpath(str(ruta)))
        if not p.is_absolute():
            return None
        partes = p.parts
        zonas = [str(z).lower() for z in (conf("carpetas_proyectos", None) or [ZONA_CLIENTES])]
        for i in range(len(partes) - 1):
            if partes[i].lower() in zonas:
                nombre = partes[i + 1]
                h = Path(*partes[:i + 2])
                if len(partes) == i + 2 and h.suffix and not h.is_dir():  # un archivo suelto en MIS_PROYECTOS
                    return None
                return None if nombre.startswith((".", "_")) else h
    except (OSError, ValueError):
        pass
    return None


def carpeta_registrada(ruta, d: dict | None = None) -> Path | None:
    """Proyecto SIN git apuntado en "rutas" que contiene 'ruta' (o None)."""
    try:
        d = d or _datos_cacheados()
        claves = _rutas_set(d)
        p = Path(os.path.normpath(str(ruta)))
        if not claves or not p.is_absolute():
            return None
        for c in [p, *p.parents]:
            if _ruta_norm(c) in claves:
                return None if _prohibida(c) else c
    except (OSError, ValueError):
        pass
    return None


# ------------------------------------------------------------------------------------------------ remotos
def normalizar_remoto(url: str) -> str:
    """https://github.com/A/B.git, https://user:tok@github.com/A/B, git@github.com:A/B.git, ssh://git@github.com/A/B
    -> github.com/a/b. '' si no se entiende."""
    try:
        u = str(url or "").strip()
        if not u:
            return ""
        m = re.match(r"^[a-z][a-z0-9+.-]*://(?:[^/@]*@)?([^/:]+)(?::\d+)?/(.+)$", u, re.I)
        if m:
            host, resto = m.group(1), m.group(2)
        else:
            m = re.match(r"^(?:[^/@\s]+@)?([^/:\s]+):(?!//)(.+)$", u)  # scp-like: git@host:A/B.git
            if not m:
                return ""
            host, resto = m.group(1), m.group(2)
        resto = resto.split("?")[0].split("#")[0].strip("/")
        if resto.lower().endswith(".git"):
            resto = resto[:-4]
        resto = resto.strip("/")
        if not host or not resto or "/" not in resto:
            return ""
        return f"{host}/{resto}".lower()
    except Exception:
        return ""


def _ruta_norm(p) -> str:
    return os.path.normpath(str(p)).lower().rstrip("\\/")


def _prohibida(raiz: Path) -> bool:
    """Nunca una raiz que contenga nova_core ni el home del usuario."""
    try:
        r = _ruta_norm(raiz)
        casa = _ruta_norm(CASA_NOVA)
        home = _ruta_norm(Path.home())
        return r == home or casa == r or casa.startswith(r + os.sep) or home.startswith(r + os.sep)
    except Exception:
        return True


def raiz_git(ruta) -> Path | None:
    try:
        d = Path(str(ruta))
        if not d.is_absolute():
            return None
        for c in [d, *d.parents]:
            if (c / ".git").exists():
                return None if _prohibida(c) else c
    except (OSError, ValueError):
        pass
    return None


def _config_de(raiz: Path) -> Path | None:
    g = raiz / ".git"
    if g.is_dir():
        return g / "config"
    txt = g.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"gitdir:\s*(.+)", txt)
    if not m:
        return None
    gd = Path(m.group(1).strip())
    if not gd.is_absolute():
        gd = (raiz / gd).resolve()
    cd = gd / "commondir"
    if cd.is_file():
        rel = cd.read_text(encoding="utf-8", errors="replace").strip()
        comun = Path(rel)
        if not comun.is_absolute():
            comun = (gd / comun).resolve()
        return comun / "config"
    return gd / "config"


def remoto_de(raiz) -> str:
    try:
        cfg = _config_de(Path(str(raiz)))
        if not cfg or not cfg.is_file():
            return ""
        origin, primero, actual = "", "", None
        for linea in cfg.read_text(encoding="utf-8", errors="replace").splitlines():
            s = linea.strip()
            m = re.match(r'^\[remote\s+"([^"]+)"\]$', s, re.I)
            if m:
                actual = m.group(1)
                continue
            if s.startswith("["):
                actual = None
                continue
            m = re.match(r"^url\s*=\s*(.+)$", s, re.I)
            if m and actual is not None:
                if actual == "origin" and not origin:
                    origin = m.group(1).strip()
                elif not primero:
                    primero = m.group(1).strip()
        return normalizar_remoto(origin or primero)
    except Exception:
        return ""


# ------------------------------------------------------------------------------------------------ json
def _leer() -> dict:
    f = archivo()
    try:
        d = json.loads(f.read_text(encoding="utf-8-sig"))
        if not isinstance(d, dict):
            raise ValueError
    except (OSError, ValueError):
        d = {}
    d["repos"] = [x for x in (d.get("repos") or []) if isinstance(x, dict) and x.get("repo")]
    d["rutas"] = [x for x in (d.get("rutas") or []) if isinstance(x, (str, dict))]
    d["modos"] = [x for x in (d.get("modos") or []) if isinstance(x, dict) and (x.get("repo") or x.get("ruta"))]
    return d


def _escribir(d: dict) -> None:
    f = archivo()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(f.name + f".tmp{os.getpid()}")
    # 20/12 (Claude, modos): conserva el final de linea (y el salto final) que tenia el archivo.
    eol, final = ("\r\n" if os.name == "nt" else "\n"), False
    try:
        previo = f.read_bytes()
        if b"\r\n" in previo:
            eol = "\r\n"
        elif b"\n" in previo:
            eol = "\n"
        final = previo.endswith(b"\n")
    except OSError:
        pass
    txt = json.dumps(d, indent=1, ensure_ascii=False).replace("\n", eol) + (eol if final else "")
    tmp.write_bytes(txt.encode("utf-8"))
    os.replace(tmp, f)
    _CACHE["mtime"] = None


def _rutas_set(d: dict) -> set:
    out = set()
    for x in d.get("rutas") or []:
        r = x.get("ruta") if isinstance(x, dict) else x
        if r:
            out.add(_ruta_norm(r))
    return out


def _datos_cacheados() -> dict:
    """Lee el json solo si cambio (mtime) o cambio la ruta del archivo."""
    f = archivo()
    try:
        mt = f.stat().st_mtime_ns
    except OSError:
        mt = -1
    if _CACHE["mtime"] != mt or _CACHE["ruta"] != str(f):
        _CACHE.update(mtime=mt, ruta=str(f), datos=_leer(), raices={})
    return _CACHE["datos"]


# ------------------------------------------------------------------------------------------------ API
def es_real(ruta) -> str:
    """Raiz (str) del proyecto real que contiene 'ruta', o ''."""
    try:
        raiz = raiz_git(ruta)
        if not raiz:
            c = carpeta_registrada(ruta)
            return str(c) if c else ""
        d = _datos_cacheados()
        k = _ruta_norm(raiz)
        if k in _CACHE["raices"]:
            return _CACHE["raices"][k]
        res = ""
        repos = {str(x.get("repo", "")).lower() for x in d["repos"]}
        rem = remoto_de(raiz)
        if (rem and rem in repos) or k in _rutas_set(d) or es_propio(raiz):
            res = str(raiz)
        _CACHE["raices"][k] = res
        return res
    except Exception:
        return ""


def es_real_estricto(ruta) -> str:
    """Como es_real, pero si no se puede decidir (registro roto, error) LANZA en vez de devolver ''.
    14/12 (Claude, F5): para quien deba bloquear ante la duda (p. ej. antes de mandar algo a un modelo de fuera)."""
    raiz = raiz_git(ruta)
    if not raiz:
        c = carpeta_registrada(ruta)
        return str(c) if c else ""
    f = archivo()
    if f.exists():  # _leer() convierte un json roto en registro vacio: aqui eso es un error
        bruto = json.loads(f.read_text(encoding="utf-8-sig"))
        if not isinstance(bruto, dict):
            raise ValueError("registro de proyectos reales ilegible")
    d = _datos_cacheados()
    repos = {str(x.get("repo", "")).lower() for x in d["repos"]}
    rem = remoto_de(raiz)
    return str(raiz) if (rem and rem in repos) or _ruta_norm(raiz) in _rutas_set(d) or es_propio(raiz) else ""


def es_ajeno_estricto(ruta) -> str:
    """Raiz del proyecto real que NO es del usuario (cliente, trabajo o repo de otro dueno), o ''. LANZA si no puede decidir.
    22/12 (Claude, decision del usuario): los modelos gratis valen en sus proyectos reales propios, no en los ajenos."""
    real = es_real_estricto(ruta)
    if not real:
        return ""
    raiz = Path(real)
    ent = _entrada_de(raiz, _datos_cacheados())
    x = ent[2] if ent else None
    tipo = str(x.get("tipo", "")).lower() if isinstance(x, dict) else ""
    if tipo in ("cliente", "trabajo"):
        return real
    rem = remoto_de(raiz)
    if rem:
        return "" if any(f"/{d}/" in f"/{rem.lower()}/" for d in nova_sistema.mis_cuentas()) else real
    return "" if tipo in ("propio", "personal") else real


# ------------------------------------------------------------------------------------------------ modos
def _entrada_de(raiz: Path, d: dict):
    """(lista, indice, entrada_dict) del registro real (repos o rutas) que corresponde a 'raiz', o None."""
    rem = remoto_de(raiz)
    if rem:
        for i, x in enumerate(d["repos"]):
            if str(x.get("repo", "")).lower() == rem:
                return "repos", i, x
    k = _ruta_norm(raiz)
    for i, x in enumerate(d["rutas"]):
        r = x.get("ruta") if isinstance(x, dict) else x
        if r and _ruta_norm(r) == k:
            return "rutas", i, x
    return None


def _entrada_modos(raiz: Path, d: dict):
    rem = remoto_de(raiz)
    k = _ruta_norm(raiz)
    for i, x in enumerate(d.get("modos") or []):
        if rem and str(x.get("repo", "")).lower() == rem:
            return i, x
        if x.get("ruta") and _ruta_norm(x["ruta"]) == k:
            return i, x
    return None


def _modo_por_tipo(tipo: str, raiz) -> str:
    if tipo == "propio":
        return "propio_en_marcha"
    if tipo == "trabajo":
        return "ticket"
    try:  # cliente: nuevo si no tiene historia (codigo), propio_en_marcha si la tiene
        import nova_capas

        return "propio_en_marcha" if nova_capas.es_existente(raiz) else "nuevo"
    except Exception:
        return "propio_en_marcha"


def _resolver(ruta) -> tuple[str, str, str, str]:
    """(modo, origen, tipo, raiz) de la ruta; origen = registro | tipo | frase | ''."""
    d = _datos_cacheados()
    raiz = raiz_git(ruta) or carpeta_registrada(ruta, d)
    if not raiz:
        return "", "", "", ""
    e = _entrada_de(raiz, d)
    if e:
        x = e[2]
        tipo = str(x.get("tipo") or "cliente") if isinstance(x, dict) else "cliente"
        if tipo not in ("cliente", "trabajo", "propio"):
            tipo = "cliente"
        if isinstance(x, dict) and x.get("modo") in MODOS:
            return x["modo"], "registro", tipo, str(raiz)
        return _modo_por_tipo(tipo, raiz), "tipo", tipo, str(raiz)
    m = _entrada_modos(raiz, d)
    propio = es_propio(raiz)
    if m and m[1].get("modo") in MODOS:
        return m[1]["modo"], "frase", "propio" if propio else "", str(raiz)
    if propio:  # sin codigo todavia = proyecto nuevo (con sus capas); con codigo = propio en marcha
        return _modo_por_tipo("cliente", raiz), "remoto_propio", "propio", str(raiz)
    return "", "", "", str(raiz)


def modo_de(ruta) -> str:
    """Modo de trabajo del repo que contiene 'ruta' ('' si no se sabe)."""
    try:
        return _resolver(ruta)[0]
    except Exception:
        return ""


def perfil_de(ruta) -> dict:
    try:
        modo, origen, tipo, raiz = _resolver(ruta)
        return {"raiz": raiz, "real": bool(es_real(ruta)), "tipo": tipo, "modo": modo, "modo_origen": origen}
    except Exception:
        return {"raiz": "", "real": False, "tipo": "", "modo": "", "modo_origen": ""}


def fijar_modo(ruta, modo: str, origen: str = "usuario") -> tuple[bool, str]:
    """Fija el modo del repo: en su entrada si esta registrado como real; si no, en la lista "modos" (que no lo hace real)."""
    try:
        if modo not in MODOS:
            return False, f"modo no valido ({modo}); validos: {', '.join(MODOS)}"
        raiz = raiz_git(ruta)
        if not raiz:
            return False, "la carpeta no es un repo git (o es una zona prohibida): no se fija el modo"
        d = _leer()
        e = _entrada_de(raiz, d)
        if e:
            lista, i, x = e
            if isinstance(x, dict) and x.get("modo") == modo:
                return False, f"ya era {modo}"
            if not isinstance(x, dict):
                x = {"ruta": x}
                d[lista][i] = x
            x["modo"] = modo
        else:
            m = _entrada_modos(raiz, d)
            if m and m[1].get("modo") == modo:
                return False, f"ya era {modo}"
            if m:
                m[1].update(modo=modo, desde=time.strftime("%Y-%m-%d"), origen=origen)
            else:
                rem = remoto_de(raiz)
                nuevo = {"repo": rem} if rem else {"ruta": _ruta_norm(raiz)}
                nuevo.update(modo=modo, desde=time.strftime("%Y-%m-%d"), origen=origen)
                d["modos"].append(nuevo)
        _escribir(d)
        return True, f"modo {modo} en {raiz.name}"
    except Exception as ex:
        return False, f"no se pudo fijar el modo: {type(ex).__name__}"


def registrar(ruta, *, nombre: str = "", tipo: str = "cliente", origen: str = "usuario", modo: str = "") -> tuple[bool, str]:
    try:
        raiz = raiz_git(ruta)
        if not raiz:
            return False, "la carpeta no es un repo git (o es una zona prohibida): no se registra"
        nombre = nombre.strip() or raiz.name
        tipo = tipo if tipo in ("cliente", "trabajo", "propio") else "cliente"  # 20/12: propio = del usuario
        d = _leer()
        rem = remoto_de(raiz)
        if rem:
            if rem in {str(x.get("repo", "")).lower() for x in d["repos"]}:
                return False, f"ya estaba registrado {nombre} ({rem})"
            nueva = {"repo": rem, "nombre": nombre, "tipo": tipo, "desde": time.strftime("%Y-%m-%d"), "origen": origen}
            if modo in MODOS:
                nueva["modo"] = modo
            d["repos"].append(nueva)
            dest = rem
        else:
            k = _ruta_norm(raiz)
            if k in _rutas_set(d):
                return False, f"ya estaba registrado {nombre} ({k})"
            if modo in MODOS or tipo != "cliente":  # el tipo (y el modo) viajan en una entrada dict; si no, ruta suelta
                d["rutas"].append({"ruta": k, "tipo": tipo, **({"modo": modo} if modo in MODOS else {})})
            else:
                d["rutas"].append(k)
            dest = k
        _escribir(d)
        return True, f"Registrado {nombre} ({dest}) como proyecto real"
    except Exception as ex:
        return False, f"no se pudo registrar: {type(ex).__name__}"


def registrar_carpeta(ruta, *, modo: str = "nuevo", tamano: str = "", nombre: str = "") -> tuple[bool, str]:
    """22/12: proyecto nuevo, con o sin git, confirmado por el usuario. Sin remoto va a "rutas"."""
    try:
        p = Path(os.path.normpath(str(ruta)))
        if not p.is_absolute() or _prohibida(p):
            return False, "zona no valida"
        if remoto_de(p):
            return registrar(p, nombre=nombre, tipo="propio" if es_propio(p) else "cliente", modo=modo)
        d = _leer()
        k = _ruta_norm(p)
        if k in _rutas_set(d):
            return False, f"ya estaba registrado {p.name}"
        d["rutas"].append({"ruta": k, "tipo": "cliente", "modo": modo if modo in MODOS else "nuevo",
                           "nombre": nombre or p.name, "desde": time.strftime("%Y-%m-%d"), "origen": "usuario",
                           **({"tamano": tamano} if tamano else {})})
        _escribir(d)
        return True, f"Registrado {p.name} como proyecto real"
    except Exception as ex:
        return False, f"no se pudo registrar: {type(ex).__name__}"


def quitar(repo_o_ruta) -> tuple[bool, str]:
    try:
        v = str(repo_o_ruta or "").strip()
        d = _leer()
        objetivo = normalizar_remoto(v) or v.lower()
        nuevos = [x for x in d["repos"] if str(x.get("repo", "")).lower() != objetivo]
        rn = _ruta_norm(v) if v else ""
        nuevas = [x for x in d["rutas"] if _ruta_norm(x.get("ruta") if isinstance(x, dict) else x) != rn]
        if len(nuevos) == len(d["repos"]) and len(nuevas) == len(d["rutas"]):
            return False, "no estaba registrado"
        d["repos"], d["rutas"] = nuevos, nuevas
        _escribir(d)
        return True, f"Quitado {objetivo}"
    except Exception as ex:
        return False, f"no se pudo quitar: {type(ex).__name__}"


# ------------------------------------------------------------------------------------------------ CLI
def _cli(argv: list[str]) -> int:
    if not argv:
        print(__doc__.split("CLI:")[1].strip())
        return 2
    cmd, resto = argv[0], argv[1:]
    if cmd == "lista":
        d = _leer()
        for x in d["repos"]:
            modo = x.get("modo") if x.get("modo") in MODOS else {"propio": "propio_en_marcha", "trabajo": "ticket"}.get(
                x.get("tipo"), "nuevo|propio_en_marcha segun historia")
            print(f"{x.get('repo')}  [{x.get('tipo', '')}] {x.get('nombre', '')} desde {x.get('desde', '')}  modo: {modo}")
        for x in d["rutas"]:
            print(f"ruta: {x.get('ruta') if isinstance(x, dict) else x}" + (f"  modo: {x.get('modo')}" if isinstance(x, dict) and x.get("modo") else ""))
        for x in d["modos"]:
            print(f"modo fijado (no real): {x.get('repo') or x.get('ruta')}  modo: {x.get('modo')}")
        if not d["repos"] and not d["rutas"] and not d["modos"]:
            print("(ninguno)")
        return 0
    if cmd == "marca" and resto:
        nombre, tipo, modo, pos = "", "cliente", "", []
        i = 0
        while i < len(resto):
            if resto[i] == "--nombre" and i + 1 < len(resto):
                nombre = resto[i + 1]; i += 2
            elif resto[i] == "--tipo" and i + 1 < len(resto):
                tipo = resto[i + 1]; i += 2
            elif resto[i] == "--modo" and i + 1 < len(resto):
                modo = resto[i + 1]; i += 2
            else:
                pos.append(resto[i]); i += 1
        if not pos:
            print("Falta la ruta")
            return 2
        if modo and modo not in MODOS:
            print(f"Modo no valido ({modo}); validos: {', '.join(MODOS)}")
            return 2
        ok, msg = registrar(pos[0], nombre=nombre, tipo=tipo, origen="cli", modo=modo)
        if not ok and modo and msg.startswith("ya estaba"):
            ok2, msg2 = fijar_modo(pos[0], modo, origen="cli")
            msg = f"{msg}; {msg2}"
            ok = ok2
        print(msg)
        return 0 if ok else 1
    if cmd == "modo" and resto:
        if len(resto) == 1:
            p = perfil_de(resto[0])
            print(f"modo: {p['modo'] or '(sin modo)'}  (origen: {p['modo_origen'] or '-'}, tipo: {p['tipo'] or '-'}, real: {p['real']})")
            return 0 if p["modo"] else 1
        ok, msg = fijar_modo(resto[0], resto[1], origen="cli")
        print(msg)
        return 0 if ok else 1
    if cmd == "quita" and resto:
        ok, msg = quitar(resto[0])
        print(msg)
        return 0 if ok else 1
    if cmd == "es" and resto:
        r = es_real(resto[0])
        print(f"Proyecto real: {r}" if r else "No es proyecto real")
        return 0 if r else 1
    print("Uso: python nova_reales.py lista | marca <ruta> [--nombre X] [--tipo cliente|trabajo|propio] [--modo M] | quita <repo_o_ruta> | es <ruta> | modo <ruta> [<modo>]")
    return 2


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
