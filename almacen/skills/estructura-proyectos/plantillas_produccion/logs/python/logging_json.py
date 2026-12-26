"""Logs estructurados (capa 06). Copiar a la app (p. ej. app/logging_json.py). Sin dependencias (solo libreria estandar).

Una linea JSON por peticion con: ts, level, msg, correlation_id, method, path, status, duration_ms.
El correlation_id sale de la cabecera X-Request-ID (si es valida) o se genera, y se devuelve en la respuesta.
Un filtro tacha datos personales y secretos conocidos (emails, DNI, IBAN, tarjetas, tokens, claves).

FastAPI:
    from logging_json import configure_logging, LoggingJsonMiddleware
    configure_logging()
    app = FastAPI()
    app.add_middleware(LoggingJsonMiddleware)
En cualquier otro log de la app el correlation_id se anade solo:  logging.getLogger("app").info("pedido creado")
"""
from __future__ import annotations

import contextvars
import json
import logging
import re
import sys
import time
import uuid
from datetime import datetime, timezone

CABECERA = "X-Request-ID"
TACHADO = "[REDACTADO]"
_correlation_id: contextvars.ContextVar[str] = contextvars.ContextVar("correlation_id", default="")
_ID_VALIDO = re.compile(r"^[A-Za-z0-9._-]{8,128}$")  # evita inyectar saltos de linea o basura en los logs

# Claves cuyo valor se tacha siempre (comparacion en minusculas, por fragmento).
CLAVES_SECRETAS = ("password", "passwd", "contrasena", "secret", "token", "authorization", "api_key", "apikey",
                   "cookie", "credential", "private_key", "dni", "iban", "card", "tarjeta", "cvv")
# Patrones que se tachan dentro de cualquier texto.
PATRONES = [
    re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),                                   # email
    re.compile(r"\b\d{8}[A-Za-z]\b"),                                              # DNI
    re.compile(r"\b[XYZxyz]\d{7}[A-Za-z]\b"),                                      # NIE
    re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?\d{4}){5}\b"),                              # IBAN espanol
    re.compile(r"\b(?:\d[ -]?){13,19}\b"),                                         # tarjeta
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+"),                             # Authorization: Bearer ...
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*"),     # JWT
    re.compile(r"\b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{16,}"),                           # claves tipo sk-...
    re.compile(r"\b(?:ghp|gho|ghs|github_pat)_[A-Za-z0-9_]{20,}"),                 # GitHub
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),                                           # AWS
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"),                                       # Google
    re.compile(r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key)\s*[=:]\s*\S+"),  # clave=valor
    re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)"),                                # usuario:clave@ en URLs
]


def tachar(valor):
    """Devuelve el valor con los datos personales y secretos tachados (recursivo en dict/list/tuple)."""
    if isinstance(valor, str):
        for p in PATRONES:
            valor = p.sub(TACHADO, valor)
        return valor
    if isinstance(valor, dict):
        return {k: (TACHADO if any(s in str(k).lower() for s in CLAVES_SECRETAS) else tachar(v))
                for k, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [tachar(v) for v in valor]
    return valor


def id_actual() -> str:
    return _correlation_id.get()


class FiltroTachar(logging.Filter):
    """Tacha el mensaje y los campos extra y anade el correlation_id del contexto."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = tachar(record.getMessage())
        record.args = ()
        if not getattr(record, "correlation_id", ""):
            record.correlation_id = id_actual()
        for k in ("method", "path", "status", "duration_ms"):
            if hasattr(record, k):
                setattr(record, k, tachar(getattr(record, k)))
        return True


class FormatoJson(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        d = {"ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
             "level": record.levelname, "logger": record.name, "msg": record.getMessage(),
             "correlation_id": getattr(record, "correlation_id", "") or id_actual()}
        for k in ("method", "path", "status", "duration_ms"):
            if hasattr(record, k):
                d[k] = getattr(record, k)
        if record.exc_info:
            d["exc"] = tachar(self.formatException(record.exc_info))
        return json.dumps(d, ensure_ascii=False)


def configure_logging(nivel: int = logging.INFO, flujo=None) -> logging.Handler:
    """Deja el logger raiz escribiendo JSON por linea en stdout (o en `flujo`). Devuelve el handler."""
    h = logging.StreamHandler(flujo or sys.stdout)
    h.setFormatter(FormatoJson())
    h.addFilter(FiltroTachar())
    raiz = logging.getLogger()
    raiz.handlers = [h]
    raiz.setLevel(nivel)
    # uvicorn pone sus propios handlers de texto: sus mensajes pasan al JSON del raiz, y el log de acceso se apaga
    # porque sale en texto y CON la query string (emails, tokens...); el middleware ya registra cada peticion.
    for nombre in ("uvicorn", "uvicorn.error"):
        lg = logging.getLogger(nombre)
        lg.handlers = []
        lg.propagate = True
    acceso = logging.getLogger("uvicorn.access")
    acceso.handlers = []
    acceso.propagate = False
    acceso.disabled = True
    return h


def _id_de_cabeceras(scope) -> str:
    for k, v in scope.get("headers") or []:
        if k.lower() == CABECERA.lower().encode():
            valor = v.decode("latin-1")
            if _ID_VALIDO.match(valor):
                return valor
    return uuid.uuid4().hex


class LoggingJsonMiddleware:
    """Middleware ASGI puro (vale para FastAPI/Starlette): lee o genera X-Request-ID, lo devuelve y loguea la peticion."""

    def __init__(self, app, logger: logging.Logger | None = None):
        self.app = app
        self.log = logger or logging.getLogger("app.request")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        cid = _id_de_cabeceras(scope)
        token = _correlation_id.set(cid)
        inicio = time.perf_counter()
        estado = {"status": 500}

        async def send_con_id(msg):
            if msg["type"] == "http.response.start":
                estado["status"] = msg["status"]
                msg = dict(msg)
                msg["headers"] = [*msg.get("headers", []), (CABECERA.lower().encode(), cid.encode())]
            await send(msg)

        try:
            await self.app(scope, receive, send_con_id)
        except Exception:
            self._log(scope, cid, 500, inicio, exc=True)
            raise
        else:
            self._log(scope, cid, estado["status"], inicio)
        finally:
            _correlation_id.reset(token)

    def _log(self, scope, cid, status, inicio, exc=False):
        nivel = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
        # Solo la ruta, nunca la query string (puede llevar tokens o datos personales).
        extra = {"correlation_id": cid, "method": scope.get("method", ""), "path": scope.get("path", ""),
                 "status": status, "duration_ms": round((time.perf_counter() - inicio) * 1000, 1)}
        self.log.log(nivel, "request", extra=extra, exc_info=sys.exc_info() if exc else None)
