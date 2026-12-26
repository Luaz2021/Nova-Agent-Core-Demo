"""
Nova External Shield (Blindaje de Capa 1: OpenRouter / Mistral / Fallback)
========================================================================
Regla Sagrada:
- Cero fugas de GitHub, secretos (.env, vault), Trello o codigo interno.
- Si el contexto es privado, sensible o de produccion -> BLOQUEO EXTERNO.
- Si es generico (mock, front basico, boilerplate, dataset) -> OPENROUTER / MISTRAL.
- Si el proveedor externo falla (429, 5xx, timeout) -> AUTO-FAILOVER A NOVA LOCAL.
"""

import os
import json
import re
import urllib.request
import urllib.error

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
MISTRAL_URL = "https://api.mistral.ai/v1/chat/completions"

# Palabras prohibidas que activan el bloqueo estricto hacia terceros
FORBIDDEN_KEYWORDS = [
    r"\.env",
    r"vault[\\/]",
    r"github",
    r"git\s+",
    r"ghp_[a-zA-Z0-9]+",
    r"trello",
    r"api[_-]?key",
    r"bearer\s+[a-zA-Z0-9_\-\.]+",
    r"password",
    r"connection[_-]?string",
    r"database[_-]?url",
    r"sk-[a-zA-Z0-9]{20,}",
    # 26/11 (Claude, auditoria de Carbon): datos personales y rutas de los equipos tampoco salen
    r"[a-z]:[\\/]+users[\\/]",
    r"[\w.+-]+@[\w-]+\.[\w.]+",            # correos
    r"\b\d{8}[a-z]\b|\b[xyz]\d{7}[a-z]\b",  # DNI / NIE
    r"(\+34|\+51)?[\s-]?\b[6-9]\d{2}[\s-]?\d{3}[\s-]?\d{3}\b",  # telefonos ES / PE
    r"\b(AIza|xox[bp]-|gsk_|ghs_|github_pat_)\w{10,}",
]


def _palabras_privadas() -> list[str]:
    """v3.4: nombres y proyectos PRIVADOS de cada usuario (antes iban escritos a mano los del autor). Salen de
    ~/.gemini/antigravity/memory/perfil_usuario.json ("nombre" y la lista opcional "palabras_privadas") y de la
    variable NOVA_PALABRAS_PRIVADAS (separadas por comas). Ninguna de esas palabras sale hacia una IA externa."""
    palabras = os.environ.get("NOVA_PALABRAS_PRIVADAS", "").split(",")
    ruta = os.path.join(os.path.expanduser("~"), ".gemini", "antigravity", "memory", "perfil_usuario.json")
    try:
        with open(ruta, encoding="utf-8-sig") as f:
            perfil = json.load(f)
        palabras += str(perfil.get("nombre", "")).split() + [str(p) for p in perfil.get("palabras_privadas", [])]
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return [r"\b" + re.escape(p.strip()) + r"\b" for p in palabras if len(p.strip()) >= 3]


FORBIDDEN_KEYWORDS += _palabras_privadas()
# Modelo gratis por defecto: 'openrouter/free' (el router de OpenRouter elige uno gratis que este vivo). El anterior,
# cohere/north-mini-code:free, ya no existe (comprobado en /api/v1/models el 26/11). Cambiable con OPENROUTER_MODEL.
MODELO_OPENROUTER = os.environ.get("OPENROUTER_MODEL", "openrouter/free")


def _entropia(s: str) -> float:
    import math
    from collections import Counter
    n = len(s)
    return -sum(c / n * math.log2(c / n) for c in Counter(s).values()) if n else 0.0


def es_contenido_sensible(texto: str) -> tuple[bool, str]:
    """Verifica si el texto contiene rutas, credenciales, datos personales o proyectos protegidos."""
    for pattern in FORBIDDEN_KEYWORDS:
        if re.search(pattern, texto, re.IGNORECASE):
            return True, f"Patron sensible detectado: {pattern}"
    for trozo in re.findall(r"[A-Za-z0-9_\-+/=]{32,}", texto):  # claves SIN prefijo: cadena larga y muy aleatoria
        if _entropia(trozo) > 4.2 and re.search(r"\d", trozo) and re.search(r"[A-Za-z]", trozo):
            return True, "Cadena con pinta de clave (entropia alta)"
    return False, ""


# Los modelos gratis valen tambien en tus proyectos, pero claves, accesos y datos
# personales NO salen nunca. es_contenido_sensible salta con la simple palabra ("password", "github"): casi todo el codigo
# caia. secreto_real busca el VALOR, no la palabra. Ante la duda bloquea: ese trozo lo hace Nova.
_MARCADORES = re.compile(r"(?i)^(?:password|contrase\w*|passwd|string|text|required|undefined|null|none|true|false|bearer|x{3,}|\*{3,}|\.{3,})$|"
                         r"[<{$]|example|ejemplo|changeme|placeholder|your[_-]|^tu[_-]|pendiente")
_VALORES = [
    ("clave con prefijo", re.compile(r"\b(?:sk|pk|rk)[-_](?:live|test|or|ant|proj)?[-_]?[A-Za-z0-9_\-]{16,}|\bAIza[\w\-]{20,}|\b(?:gh[oprsu]_|github_pat_|"
                                     r"gsk_|glpat-|npm_|xox[abprs]-|SG\.|hf_|whsec_|re_)[\w\-.]{16,}|\bAKIA[0-9A-Z]{16}\b")),
    ("clave privada", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY")),
    ("token JWT", re.compile(r"\beyJ[\w\-]{8,}\.eyJ[\w\-]{8,}")),
    ("token bearer", re.compile(r"(?i)\bbearer\s+[a-z0-9_\-.]{20,}")),
    ("DNI o NIE", re.compile(r"(?i)\b\d{8}-?[a-z]\b|\b[xyz]-?\d{7}-?[a-z]\b")),
    ("telefono", re.compile(r"(?:\+34|\+51)[\s-]?\d{3}[\s-]?\d{3}[\s-]?\d{3}\b|(?<![\w.#-])[6-9]\d{2}[\s-]?\d{3}[\s-]?\d{3}(?![\w.-])")),
    ("IBAN", re.compile(r"\bES\d{2}(?:[\s-]?\d{4}){5}\b")),
]
_URL_CON_CLAVE = re.compile(r"\b[a-z][a-z0-9+.\-]*://[^\s:/@\"']+:([^\s@/\"']+)@", re.I)
_CORREO = re.compile(r"[\w.+-]+@([\w-]+\.[\w.-]+)")
_CORREO_FALSO = re.compile(r"(?i)(?:^|\.)(?:example|ejemplo|test|localhost|invalid)(?:\.|$)|^(?:users\.noreply\.github\.com|\d[\w.\-]*)$|\.(?:png|jpe?g|svg|webp)$")
_NOMBRE_CLAVE = r"[\w\-]*(?:passw(?:or)?d|pwd|contrase[nñ]a|clave|secret|token|api[_-]?key|credential)[\w\-]*"
_ASIGNADA = re.compile(r"(?i)\b" + _NOMBRE_CLAVE + r"[\"']?\s*(?::=|=>|[:=])\s*[\"'`]([^\"'`\s]{6,})[\"'`]")
_ASIGNADA_ENV = re.compile(r"(?m)^\s*(?:export\s+)?[A-Z0-9_]*(?:PASSWORD|PASS|PWD|CLAVE|SECRET|TOKEN|KEY)[A-Z0-9_]*[ \t]*=[ \t]*([^\s\"'#(]{6,})[ \t]*(?:#.*)?$")
_ARCHIVO_VETADO = re.compile(r"(?i)^\.env(?!\.example$|\.sample$|\.template$)|^secrets?\b|credential|service[_-]?account|recovery[_-]?codes|^id_(?:rsa|ed25519|ecdsa)|"
                             r"^google-services\.json$|\.(?:pem|key|p12|pfx|jks|keystore|kdbx|sqlite3?|db|dump|bak|npmrc|netrc)$")


def archivo_vetado(nombre: str) -> bool:
    """True si por el NOMBRE ya no debe salir (.env, claves, volcados de base de datos...)."""
    return bool(_ARCHIVO_VETADO.search(os.path.basename(str(nombre).replace("\\", "/"))))


def secreto_real(texto: str) -> tuple[bool, str]:
    """(True, motivo) si el texto lleva una clave, un acceso o un dato personal. El motivo NUNCA incluye el valor."""
    t = texto or ""
    for nombre, rx in _VALORES:
        if rx.search(t):
            return True, nombre
    for m in _URL_CON_CLAVE.finditer(t):
        if not _MARCADORES.search(m.group(1)):
            return True, "acceso con clave en una URL"
    for rx in (_ASIGNADA, _ASIGNADA_ENV):
        for m in rx.finditer(t):
            if not _MARCADORES.search(m.group(1)) and not (rx is _ASIGNADA_ENV and re.match(r"[A-Za-z_][\w]*[.\[]", m.group(1))):
                return True, "clave o contrasena escrita en el texto"
    if any(not _CORREO_FALSO.search(m.group(1)) for m in _CORREO.finditer(t)):
        return True, "correo electronico"
    for trozo in re.findall(r"[A-Za-z0-9_\-+/=]{32,}", t):
        if _entropia(trozo) > 4.2 and re.search(r"\d", trozo) and re.search(r"[A-Za-z]", trozo):
            return True, "cadena con pinta de clave"
    return False, ""


def anonimizar(texto: str) -> str:
    """Quita el usuario del equipo de las rutas y tus palabras privadas (perfil) antes de mandar nada fuera."""
    t = re.sub(r"(?i)\b[a-z]:[\\/]+users[\\/]+[^\\/\"'`<>|\r\n]+", "~", texto or "")
    t = re.sub(r"(?i)(?<![\w])/(?:c/users|home|Users)/[^/\"'`<>|\r\n]+", "~", t)
    casa = os.path.basename(os.path.expanduser("~"))
    for patron in ([r"\b" + re.escape(casa) + r"\b"] if len(casa) >= 3 else []) + _palabras_privadas():
        t = re.sub(patron, "usuario", t, flags=re.IGNORECASE)
    return t


def invocar_openrouter(prompt: str, system_prompt: str = "", model: str = MODELO_OPENROUTER, timeout: int = 15):
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        return None, "OPENROUTER_API_KEY no encontrada"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "HTTP-Referer": "https://nova-agent.local",
        "X-Title": "Nova Core Shield",
        "Content-Type": "application/json",
    }
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
    }
    try:
        req = urllib.request.Request(OPENROUTER_URL, data=json.dumps(payload).encode("utf-8"), headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"], None
    except Exception as e:
        return None, f"Error OpenRouter: {str(e)}"


def invocar_mistral(prompt: str, system_prompt: str = "", model: str = "codestral-latest", timeout: int = 15):
    api_key = os.environ.get("MISTRAL_API_KEY", "").strip()
    if not api_key:
        return None, "MISTRAL_API_KEY no encontrada"

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
    }
    try:
        req = urllib.request.Request(MISTRAL_URL, data=json.dumps(payload).encode("utf-8"), headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"], None
    except Exception as e:
        return None, f"Error Mistral: {str(e)}"


def ejecutar_con_blindaje(prompt: str, system_prompt: str = "", es_privado: bool = False, prefer_provider: str = "openrouter"):
    """
    Punto de entrada maestro:
    1. Audita privacidad.
    2. Si es seguro, prueba OpenRouter / Mistral.
    3. Si falla o es privado, auto-failover a Nova interna.
    """
    # 1. Filtro estricto
    if es_privado:
        return {
            "status": "BLOCKED_LOCAL",
            "provider": "NOVA_INTERNA",
            "reason": "Marcado explicitamente como privado",
            "content": None,
        }

    sensible, motivo = es_contenido_sensible(prompt + " " + system_prompt)
    if sensible:
        return {
            "status": "BLOCKED_LOCAL",
            "provider": "NOVA_INTERNA",
            "reason": f"Cortafuegos activo: {motivo}",
            "content": None,
        }

    # 2. Despacho a Capa 1 externa
    content, err = None, None
    if prefer_provider == "mistral":
        content, err = invocar_mistral(prompt, system_prompt)
        provider_used = "MISTRAL_CODESTRAL"
    else:
        content, err = invocar_openrouter(prompt, system_prompt)
        provider_used = "OPENROUTER"

    # Si el preferido falla, intenta el alternativo externo
    if not content and prefer_provider != "mistral":
        content, err = invocar_mistral(prompt, system_prompt)
        if content:
            provider_used = "MISTRAL_FALLBACK"

    if content:
        return {
            "status": "SUCCESS",
            "provider": provider_used,
            "reason": "Generado con exito en Capa 1 externa (0 tokens propios)",
            "content": content,
        }

    # 3. Fallback de rescate
    return {
        "status": "FAILOVER_LOCAL",
        "provider": "NOVA_INTERNA",
        "reason": f"Proveedores externos no disponibles ({err}). Rescate local activado.",
        "content": None,
    }


if __name__ == "__main__":
    test_privado = "Genera codigo con mi clave ghp_1234567890abcdef y revisa el .env"
    res1 = ejecutar_con_blindaje(test_privado)
    print("Test 1 (Privado/Sensible):", res1["status"], "->", res1["reason"])

    test_publico = "Escribe una funcion helper en TypeScript para formatear fechas en formato DD/MM/YYYY"
    res2 = ejecutar_con_blindaje(test_publico)
    print("Test 2 (Publico/Generico):", res2["status"], "-> Proveedor:", res2["provider"])
