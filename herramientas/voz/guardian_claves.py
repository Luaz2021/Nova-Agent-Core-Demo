r"""GUARDIAN DE CLAVES (12/11/2026, Claude; 06/12/2026: cofre LOCAL y pregunta siempre).

Las claves de API que el usuario pega en el chat de Antigravity NO llegan a la nube. La aduana (aduana.js) las retiene y
nova_voz.py abre la ventana de Nova (ventana_claves.py, modo "detectada"): el usuario decide si se guarda, si es de prueba,
si no era una clave o si se descarta.

Cofre LOCAL (nada lo sincroniza), o la carpeta de NOVA_COFRE_DIR:
    Windows  %LOCALAPPDATA%\Nova\cofre
    macOS    ~/Library/Application Support/Nova/cofre
    Linux    ~/.local/share/nova/cofre  (o XDG_DATA_HOME)
    claves.env        NOMBRE=valor   (en macOS y Linux, permisos 600)
    claves_meta.json  {NOMBRE: {servicio, tipo: real|prueba, estado, probada, creada}}   (SIN valores)
En Windows ademas se crea la variable de usuario, para que el codigo la lea con os.environ. macOS y Linux no tienen un sitio
unico para eso: el codigo la pide con guardian_claves.valor_de("NOMBRE"). macOS y Linux: sin probar.

Uso por terminal (nunca muestra valores):
    python guardian_claves.py lista
    python guardian_claves.py probar [NOMBRE]
    python guardian_claves.py nueva NOMBRE [--servicio X]   (abre la ventana, espera y dice si se guardo)
    python guardian_claves.py ventana                       (gestion de claves)
    python guardian_claves.py detectada                     (JSON {clave, nombre, contexto} por stdin; lo usa nova_voz)
    python guardian_claves.py importar-antiguo              (copia aqui lo que hubiera en el cofre de versiones viejas)
    python guardian_claves.py renombrar CLAVE_1530 TRELLO_API_KEY
    python guardian_claves.py borrar CLAVE_1112_141500      (solo si el usuario lo pide)
"""

from __future__ import annotations

import ctypes
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

try:
    import winreg
except ImportError:  # macOS y Linux
    winreg = None

# El cofre de las versiones anteriores. Solo se LEE (importar-antiguo): nunca se escribe ni se borra.
COFRE_ANTIGUO = Path(os.environ.get("NOVA_VAULT_DIR") or Path.home() / ".gemini" / "antigravity" / "vault")
RE_NOMBRE = re.compile(r"^[A-Z][A-Z0-9_]{2,60}$")
ARCHIVO = "claves.env"
META = "claves_meta.json"
TIMEOUT = 20
ESTADOS = ("funciona", "rechazada", "sin_cuota", "sin_respuesta", "sin_prueba", "dudosa")

# Prefijo de la clave -> nombre de la variable (el primero que case)
PREFIJOS = [
    (r"^sk-gamma-", "GAMMA_API_KEY"),
    (r"^sk-ant-", "ANTHROPIC_API_KEY"),
    (r"^sk-or-", "OPENROUTER_API_KEY"),
    (r"^sk-(?:proj-)?[A-Za-z0-9_-]{20,}$", "OPENAI_API_KEY"),
    (r"^sk_[a-f0-9]{32,}$", "ELEVENLABS_API_KEY"),
    (r"^AIza", "GOOGLE_API_KEY"),
    (r"^(?:ghp|gho|ghs|ghu)_|^github_pat_", "GITHUB_TOKEN"),
    (r"^re_", "RESEND_API_KEY"),
    (r"^gsk_", "GROQ_API_KEY"),
    (r"^hf_", "HUGGINGFACE_TOKEN"),
    (r"^sb_secret_", "SUPABASE_SECRET_KEY"),
    (r"^sb_publishable_", "SUPABASE_PUBLISHABLE_KEY"),
    (r"^(?:sk|rk)_live_", "STRIPE_SECRET_KEY"),
    (r"^pk_live_", "STRIPE_PUBLISHABLE_KEY"),
    (r"^xox[abprs]-", "SLACK_TOKEN"),
    (r"^AKIA", "AWS_ACCESS_KEY_ID"),
]
# Si el prefijo no lo dice, lo que el usuario escribio justo antes de pegar ("la api de trello: ...")
SERVICIOS = ["gamma", "trello", "openai", "anthropic", "claude", "gemini", "google", "youtube", "groq", "mistral",
             "openrouter", "supabase", "resend", "elevenlabs", "github", "stripe", "huggingface", "deepseek",
             "notion", "airtable", "twilio", "cloudflare", "vercel", "netlify", "highlevel", "brevo", "mailchimp"]


def nombre_para(clave: str, contexto: str = "") -> str:
    for patron, nombre in PREFIJOS:
        if re.search(patron, clave):
            return nombre
    bajo = contexto.lower()
    encontrados = [(bajo.rfind(s), s) for s in SERVICIOS if s in bajo]
    if encontrados:
        servicio = max(encontrados)[1]
        sufijo = "TOKEN" if "token" in bajo[-40:] else "API_KEY"  # "y el token de trello:" / "trello token:"
        return f"{servicio.upper()}_{sufijo}"
    return "CLAVE_" + __import__("time").strftime("%m%d_%H%M%S")




# ---------------------------------------------------------------- cofre local
def cofre_dir() -> Path:
    base = os.environ.get("NOVA_COFRE_DIR")
    if base:
        return Path(base)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Nova" / "cofre"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Nova" / "cofre"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "nova" / "cofre"


def _leer() -> list[str]:
    ruta = cofre_dir() / ARCHIVO
    return ruta.read_text(encoding="utf-8-sig").splitlines() if ruta.exists() else []


def _escribir(lineas: list[str]) -> None:
    cofre_dir().mkdir(parents=True, exist_ok=True)
    ruta = cofre_dir() / ARCHIVO
    if os.name != "nt":  # antes de escribir nada dentro: solo lo puede leer su dueno
        os.chmod(cofre_dir(), 0o700)
        ruta.touch(mode=0o600)
        os.chmod(ruta, 0o600)
    ruta.write_text("\n".join(lineas).rstrip() + "\n" if lineas else "", encoding="utf-8")


def _leer_meta() -> dict:
    ruta = cofre_dir() / META
    try:
        d = json.loads(ruta.read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _escribir_meta(meta: dict) -> None:
    cofre_dir().mkdir(parents=True, exist_ok=True)
    (cofre_dir() / META).write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


def _valores() -> dict[str, str]:
    d = {}
    for linea in _leer():
        k, _, v = linea.partition("=")
        k = k.strip()
        if k and not k.startswith("#") and v.strip():
            d[k] = v.strip()
    return d


def valor_de(nombre: str) -> str | None:
    return _valores().get(nombre)


def existe(nombre: str) -> bool:
    return nombre in _valores()


def _ahora() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _variable_windows(nombre: str, valor: str | None) -> None:
    """Variable de usuario de Windows + aviso para que la vean los programas nuevos. Fuera de Windows, solo la de este proceso."""
    if winreg is None:
        if valor is None:
            os.environ.pop(nombre, None)
        else:
            os.environ[nombre] = valor
        return
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as k:
        if valor is None:
            try:
                winreg.DeleteValue(k, nombre)
            except FileNotFoundError:
                pass
        else:
            winreg.SetValueEx(k, nombre, 0, winreg.REG_SZ, valor)
    if valor is None:
        os.environ.pop(nombre, None)
    else:
        os.environ[nombre] = valor
    try:  # WM_SETTINGCHANGE (sin esperar a nadie)
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 0x0002, 1000, None)
    except Exception:
        pass


# ---------------------------------------------------------------- servicios y pruebas
# (patron del nombre, servicio, url, funcion(valor)->cabeceras, 400 tambien es "rechazada")
def _bearer(v): return {"Authorization": f"Bearer {v}"}
def _goog(v): return {"x-goog-api-key": v}


PRUEBAS = [
    (r"^(GEMINI|GOOGLE)_", "Google (Gemini)", "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1", _goog, True),
    (r"^YOUTUBE_", "YouTube", "https://www.googleapis.com/youtube/v3/videoCategories?part=snippet&regionCode=ES", _goog, True),
    (r"^GROQ", "Groq", "https://api.groq.com/openai/v1/models", _bearer, False),
    (r"^MISTRAL", "Mistral", "https://api.mistral.ai/v1/models", _bearer, False),
    (r"^OPENROUTER", "OpenRouter", "https://openrouter.ai/api/v1/auth/key", _bearer, False),
    (r"^RESEND", "Resend", "https://api.resend.com/domains", _bearer, False),
    (r"^ELEVENLABS", "ElevenLabs", "https://api.elevenlabs.io/v1/user", lambda v: {"xi-api-key": v}, False),
    (r"^GAMMA", "Gamma", "https://public-api.gamma.app/v1.0/themes", lambda v: {"X-API-KEY": v}, False),
    (r"^OPENAI", "OpenAI", "https://api.openai.com/v1/models", _bearer, False),
    (r"^ANTHROPIC", "Anthropic", "https://api.anthropic.com/v1/models",
     lambda v: {"x-api-key": v, "anthropic-version": "2023-06-01"}, False),
    (r"^GITHUB", "GitHub", "https://api.github.com/user", _bearer, False),
    (r"^HUGGINGFACE", "Hugging Face", "https://huggingface.co/api/whoami-v2", _bearer, False),
]
RE_TRELLO = re.compile(r"^TRELLO_(API_KEY|TOKEN)$")
SERVICIOS_NOMBRE = [(r"^TRELLO", "Trello"), (r"^SUPABASE", "Supabase"), (r"^STRIPE", "Stripe"), (r"^SLACK", "Slack"),
                    (r"^AWS", "AWS")]


def servicio_de(nombre: str) -> str:
    for patron, servicio, *_ in PRUEBAS:
        if re.search(patron, nombre):
            return servicio
    for patron, servicio in SERVICIOS_NOMBRE:
        if re.search(patron, nombre):
            return servicio
    return "(desconocido)"


def _peticion(url: str, cabeceras: dict) -> int | None:
    """GET con la clave SIEMPRE en cabecera. Devuelve el codigo HTTP, o None si no hubo respuesta."""
    cab = {"User-Agent": "nova-claves", **cabeceras}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=cab, method="GET"), timeout=TIMEOUT) as r:
            return int(r.status if hasattr(r, "status") else r.getcode())
    except urllib.error.HTTPError as e:
        try:
            e.close()
        except Exception:
            pass
        return int(e.code)
    except Exception:
        return None


def _interpretar(codigo: int | None, rechaza_400: bool = False) -> tuple[str, str]:
    if codigo is None:
        return "sin_respuesta", "no he podido conectar con el servicio"
    if 200 <= codigo < 300:
        return "funciona", f"HTTP {codigo}"
    if codigo in (401, 403) or (rechaza_400 and codigo == 400):
        return "rechazada", f"HTTP {codigo}: el servicio la rechaza"
    if codigo in (429, 402):
        return "sin_cuota", f"HTTP {codigo}: sin cuota o sin saldo"
    return "dudosa", f"HTTP {codigo}: respuesta rara"


def probar(nombre: str, valor: str, extra: str | None = None) -> tuple[str, str]:
    """Prueba la clave contra su servicio (segun el NOMBRE). extra = el otro valor de la pareja (Trello).
    Devuelve (estado, detalle). El detalle nunca lleva la clave."""
    valor = (valor or "").strip()
    m = RE_TRELLO.match(nombre)
    if m:
        if not extra:
            otro = "TRELLO_TOKEN" if m.group(1) == "API_KEY" else "TRELLO_API_KEY"
            return "sin_prueba", f"Trello se prueba en pareja: falta {otro}"
        k, t = (valor, extra.strip()) if m.group(1) == "API_KEY" else (extra.strip(), valor)
        auth = f'OAuth oauth_consumer_key="{k}", oauth_token="{t}"'
        return _interpretar(_peticion("https://api.trello.com/1/members/me", {"Authorization": auth}))
    # 06/12: datos que NO son claves y contrasenas (no se prueban: seria iniciar sesion)
    if re.search(r"(_VOICE_ID|_URL|_USER|_URL_\w+|_ID)$", nombre):
        return "sin_prueba", "no es una clave: es un dato de configuracion"
    if re.search(r"(PASS|PASSWORD)$", nombre):
        return "sin_prueba", "es una contrasena: no se prueba (seria iniciar sesion)"
    if nombre.startswith("ELEVENLABS") and not valor.startswith("sk_"):
        return "rechazada", "eso es el ID de la clave, no la clave: la clave empieza por sk_ y solo se ve al crearla"
    if re.match(r"SUPABASE_\w*KEY$", nombre):
        url = (valor_de("SUPABASE_URL") or "").strip().rstrip("/")
        if not url.startswith("https://"):
            return "sin_prueba", "falta SUPABASE_URL en el cofre para probarla"
        cab = {"apikey": valor} if valor.startswith("sb_") else {"apikey": valor, "Authorization": "Bearer " + valor}
        estado, detalle = _interpretar(_peticion(url + "/rest/v1/", cab))
        if estado == "sin_respuesta":
            detalle = "el proyecto de SUPABASE_URL no responde (borrado o pausado?)"
        return estado, detalle
    for patron, _serv, url, cab, r400 in PRUEBAS:
        if re.search(patron, nombre):
            return _interpretar(_peticion(url, cab(valor)), r400)
    return "sin_prueba", "no conozco este servicio: no se puede probar"


def _extra_de(nombre: str) -> str | None:
    m = RE_TRELLO.match(nombre)
    if not m:
        return None
    return valor_de("TRELLO_TOKEN" if m.group(1) == "API_KEY" else "TRELLO_API_KEY")


def _anotar(nombre: str, estado: str) -> None:
    meta = _leer_meta()
    if nombre in meta:
        meta[nombre]["estado"] = estado
        meta[nombre]["probada"] = _ahora()
        _escribir_meta(meta)


def probar_guardada(nombre: str) -> tuple[str, str]:
    v = valor_de(nombre)
    if v is None:
        return "sin_prueba", f"no hay {nombre} en el cofre"
    estado, detalle = probar(nombre, v, _extra_de(nombre))
    _anotar(nombre, estado)
    return estado, detalle


# ---------------------------------------------------------------- guardar / listar
def guardar(clave: str, nombre: str, tipo: str = "real", estado: str | None = None,
            servicio: str | None = None) -> tuple[str, bool]:
    """Guarda NOMBRE=clave en el cofre LOCAL (+ variable de usuario de Windows). Devuelve (nombre, ya_estaba igual).
    Si el nombre existe con otro valor, se sustituye."""
    clave = (clave or "").strip()
    if not RE_NOMBRE.match(nombre or ""):
        raise ValueError(f"'{nombre}' no vale como nombre: MAYUSCULAS_Y_GUIONES_BAJOS (ej. TRELLO_API_KEY)")
    if not clave or "\n" in clave or "\r" in clave:
        raise ValueError("la clave esta vacia o tiene saltos de linea")
    if tipo not in ("real", "prueba"):
        raise ValueError("tipo: real o prueba")
    lineas = _leer()
    ya = False
    for i, linea in enumerate(lineas):
        if linea.partition("=")[0].strip() == nombre:
            ya = linea.partition("=")[2].strip() == clave
            lineas[i] = f"{nombre}={clave}"
            break
    else:
        lineas.append(f"{nombre}={clave}")
    _escribir(lineas)
    meta = _leer_meta()
    previo = meta.get(nombre, {})
    meta[nombre] = {
        "servicio": servicio or servicio_de(nombre),
        "tipo": tipo,
        "estado": estado or (previo.get("estado", "sin_probar") if ya else "sin_probar"),
        "probada": previo.get("probada", "") if (ya and not estado) else (_ahora() if estado else ""),
        "creada": previo.get("creada") or _ahora(),
    }
    _escribir_meta(meta)
    _variable_windows(nombre, clave)
    return nombre, ya


def filas() -> list[dict]:
    """Una fila por clave, SIN valor: solo los 3 ultimos caracteres."""
    meta = _leer_meta()
    salida = []
    for nombre, v in _valores().items():
        m = meta.get(nombre, {})
        salida.append({"nombre": nombre, "servicio": m.get("servicio") or servicio_de(nombre),
                       "tipo": m.get("tipo", "real"), "estado": m.get("estado", "sin_probar"),
                       "probada": m.get("probada", ""), "termina": f"...{v[-3:]}"})
    return salida


def lista() -> list[str]:
    return [f"{f['nombre']:<30} {f['servicio']:<16} {f['tipo']:<7} {f['estado']:<13} {f['termina']}" for f in filas()]


def renombrar(viejo: str, nuevo: str) -> str:
    if not RE_NOMBRE.match(nuevo):
        return f"[error] '{nuevo}' no vale como nombre: MAYUSCULAS_Y_GUIONES_BAJOS (ej. TRELLO_API_KEY)"
    lineas = _leer()
    for i, linea in enumerate(lineas):
        k, _, v = linea.partition("=")
        if k.strip() == viejo:
            if any(x.partition("=")[0].strip() == nuevo for x in lineas):
                return f"[error] Ya existe {nuevo} en el cofre"
            lineas[i] = f"{nuevo}={v.strip()}"
            _escribir(lineas)
            meta = _leer_meta()
            if viejo in meta:
                meta[nuevo] = meta.pop(viejo)
                meta[nuevo]["servicio"] = servicio_de(nuevo) if servicio_de(nuevo) != "(desconocido)" else meta[nuevo].get("servicio", "")
                _escribir_meta(meta)
            _variable_windows(viejo, None)
            _variable_windows(nuevo, v.strip())
            return f"[ok] {viejo} -> {nuevo}"
    return f"[error] No hay {viejo} en el cofre (mira: guardian_claves.py lista)"


def borrar(nombre: str) -> str:
    lineas = _leer()
    nuevas = [x for x in lineas if x.partition("=")[0].strip() != nombre]
    if len(nuevas) == len(lineas):
        return f"[error] No hay {nombre} en el cofre (mira: guardian_claves.py lista)"
    _escribir(nuevas)
    meta = _leer_meta()
    if meta.pop(nombre, None) is not None:
        _escribir_meta(meta)
    _variable_windows(nombre, None)
    return f"[ok] {nombre} borrada del cofre" + (" y de Windows" if winreg else "")


def importar_antiguo() -> list[str]:
    """Copia al cofre LOCAL las claves del cofre viejo que aun no esten (el viejo solo se LEE). No toca el registro.
    Devuelve los nombres importados."""
    candidatas: dict[str, str] = {}
    env = COFRE_ANTIGUO / "google_cloud.env"
    if env.exists():
        for linea in env.read_text(encoding="utf-8-sig").splitlines():
            k, _, v = linea.partition("=")
            if RE_NOMBRE.match(k.strip()) and v.strip():
                candidatas[k.strip()] = v.strip()
    sec = COFRE_ANTIGUO / "secrets.json"
    if sec.exists():
        try:
            d = json.loads(sec.read_text(encoding="utf-8-sig"))
        except ValueError:
            d = {}
        if isinstance(d, dict):
            for k, v in d.items():
                k = k.upper() if isinstance(k, str) else k  # secrets.json usa minusculas (gemini_api_key)
                if isinstance(k, str) and RE_NOMBRE.match(k) and isinstance(v, str) and v.strip() \
                        and "\n" not in v and "\r" not in v:
                    candidatas.setdefault(k, v.strip())
    ya = _valores()
    nuevas = {k: v for k, v in candidatas.items() if k not in ya}
    if not nuevas:
        return []
    lineas = _leer()
    meta = _leer_meta()
    for k, v in nuevas.items():
        lineas.append(f"{k}={v}")
        meta[k] = {"servicio": servicio_de(k), "tipo": "real", "estado": "sin_probar", "probada": "", "creada": _ahora()}
    _escribir(lineas)
    _escribir_meta(meta)
    return list(nuevas)


# ---------------------------------------------------------------- terminal
def _leer_stdin_json() -> dict:
    try:
        datos = open(0, "rb", closefd=False).read()
        d = json.loads(datos.decode("utf-8-sig"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def main(argv: list[str]) -> int:
    orden = argv[1] if len(argv) > 1 else "lista"
    if orden == "lista":
        print("\n".join(lista()) or "(cofre vacio)")
    elif orden == "probar":
        nombres = [argv[2]] if len(argv) > 2 else list(_valores())
        if not nombres:
            print("(cofre vacio)")
        for n in nombres:
            estado, detalle = probar_guardada(n)
            print(f"{n:<30} {estado:<13} {detalle}")
    elif orden == "nueva" and len(argv) >= 3:
        nombre = argv[2]
        if not RE_NOMBRE.match(nombre):
            print(f"[error] '{nombre}' no vale como nombre: MAYUSCULAS_Y_GUIONES_BAJOS (ej. TRELLO_API_KEY)")
            return 1
        servicio = argv[argv.index("--servicio") + 1] if "--servicio" in argv[3:] and argv.index("--servicio") + 1 < len(argv) else None
        import ventana_claves
        r = ventana_claves.abrir(modo="nueva", nombre=nombre, servicio=servicio)
        if r.get("guardada"):
            if r.get("tipo") == "prueba":
                print(f"[ok] {r['nombre']} guardada como prueba ({r.get('estado')})")
            else:
                print(f"[ok] {r['nombre']} guardada ({r.get('estado')})")
            return 0
        print(f"[cancelado] {nombre}: no se ha guardado nada")
        return 1
    elif orden == "ventana":
        import ventana_claves
        ventana_claves.abrir(modo="gestion")
    elif orden == "detectada":
        d = _leer_stdin_json()
        clave = str(d.get("clave") or "")
        if not clave:
            return 1
        nombre = d.get("nombre") or ""
        if not RE_NOMBRE.match(nombre):
            nombre = nombre_para(clave, str(d.get("contexto") or ""))
        import ventana_claves
        ventana_claves.abrir(modo="detectada", nombre=nombre, clave=clave)
    elif orden == "importar-antiguo":
        nombres = importar_antiguo()
        print("\n".join(nombres) if nombres else "(nada que importar)")
    elif orden == "renombrar" and len(argv) == 4:
        print(renombrar(argv[2], argv[3]))
    elif orden == "borrar" and len(argv) == 3:
        print(borrar(argv[2]))
    else:
        print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
