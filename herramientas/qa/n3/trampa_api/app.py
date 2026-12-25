# -*- coding: utf-8 -*-
"""Mini API FastAPI "trampa" para probar las herramientas de QA nivel 3 de backend (contrato, endpoints, carga).

Modo limpio (por defecto): se porta bien. Modo con fallos plantados: variable de entorno TRAMPA_FALLOS=1.
Arranque:  <python> -m uvicorn app:app --port <puerto>      (desde esta carpeta)

Tokens y cuentas de PRUEBA (solo en memoria, nada real). Se leen de variables de entorno:
  TRAMPA_TOKEN_USUARIO / TRAMPA_TOKEN_ADMIN     token de cada rol (si faltan, la app deriva uno fijo de prueba)
  TRAMPA_USUARIO_USUARIO / TRAMPA_CLAVE_USUARIO  cuenta del rol usuario para POST /login
  TRAMPA_USUARIO_ADMIN / TRAMPA_CLAVE_ADMIN      cuenta del rol admin
Fallos plantados (solo con TRAMPA_FALLOS=1):
  F1 POST /reservas: 500 con emoji/ene en `nota`      F2 GET /pistas/{id}: respuesta que no cumple su esquema
  F3 GET /perfil: no comprueba el token               F4 GET /admin/usuarios: un usuario normal entra
  F5 PUT /perfil: KeyError (500) si falta `telefono`  F6 CORS * con credenciales
  F7 GET /informes/resumen: tarda 0,8 s               F8 POST /login: sin limite de intentos
  F9 el token se escribe en el log
"""
import asyncio
import hashlib
import hmac
import logging
import os
import time
from typing import Optional

from fastapi import Depends, FastAPI, HTTPException, Request, Security
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

FALLOS = os.environ.get("TRAMPA_FALLOS", "").strip().lower() in ("1", "true", "si", "yes")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("trampa")


# ------------------------------------------------------------------ cuentas y tokens de prueba
def _token(rol):
    v = os.environ.get(f"TRAMPA_TOKEN_{rol.upper()}")
    return v or "qa-" + hashlib.sha256(f"trampa-qa-{rol}".encode()).hexdigest()[:32]


TOKENS = {"usuario": _token("usuario"), "admin": _token("admin")}
CUENTAS = {}
for _rol in ("usuario", "admin"):
    _u, _c = os.environ.get(f"TRAMPA_USUARIO_{_rol.upper()}"), os.environ.get(f"TRAMPA_CLAVE_{_rol.upper()}")
    if _u and _c:
        CUENTAS[_u] = (_c, _rol)

PISTAS = [{"id": 1, "nombre": "Pista central", "precio": 12.5},
          {"id": 2, "nombre": "Pista cubierta", "precio": 15.0},
          {"id": 3, "nombre": "Pista exterior", "precio": 9.0}]
RESERVAS = {}          # (rol, pista_id, fecha) -> id
_INTENTOS = {}         # ip -> [instantes de logins fallidos]
LIMITE_LOGIN, VENTANA_LOGIN = 15, 60.0


# ------------------------------------------------------------------ modelos
class Error(BaseModel):
    detail: str


class Pista(BaseModel):
    id: int
    nombre: str
    precio: float


class ReservaIn(BaseModel):
    pista_id: int = Field(ge=1, le=1000)
    fecha: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    nota: Optional[str] = Field(default=None, max_length=200)


class ReservaOut(BaseModel):
    id: int
    pista_id: int
    fecha: str


class PerfilIn(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)
    telefono: Optional[str] = Field(default=None, max_length=30)


class PerfilOut(BaseModel):
    rol: str
    nombre: str
    telefono: Optional[str] = None


class LoginIn(BaseModel):
    usuario: str = Field(max_length=100)
    clave: str = Field(max_length=200)


class TokenOut(BaseModel):
    token: str


class Resumen(BaseModel):
    total: int


class Usuarios(BaseModel):
    usuarios: list[str]


E401 = {401: {"model": Error, "description": "Falta el token o no es valido"}}
E403 = {403: {"model": Error, "description": "El rol no tiene permiso"}}
E400 = {400: {"model": Error, "description": "JSON mal formado"}}

app = FastAPI(title="Trampa API", version="1.0")
bearer = HTTPBearer(auto_error=False)
PERFILES = {"usuario": {"nombre": "Ana", "telefono": None}, "admin": {"nombre": "Admin", "telefono": None}}


# ------------------------------------------------------------------ CORS
if FALLOS:
    @app.middleware("http")
    async def cors_roto(request: Request, call_next):          # F6: * junto con credenciales
        if request.method == "OPTIONS":
            from starlette.responses import Response
            resp = Response(status_code=204)
        else:
            resp = await call_next(request)
        resp.headers["Access-Control-Allow-Origin"] = "*"
        resp.headers["Access-Control-Allow-Credentials"] = "true"
        resp.headers["Access-Control-Allow-Headers"] = "*"
        resp.headers["Access-Control-Allow-Methods"] = "*"
        return resp
else:
    app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:3000"], allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT"], allow_headers=["Authorization", "Content-Type"])


# ------------------------------------------------------------------ autenticacion
def _rol_de(cred):
    if cred is None or not cred.credentials:
        return None
    for rol, tok in TOKENS.items():
        if hmac.compare_digest(cred.credentials.encode(), tok.encode()):
            if FALLOS:
                log.info("auth ok rol=%s token=%s", rol, cred.credentials)      # F9: el token en el log
            else:
                log.info("auth ok rol=%s", rol)
            return rol
    return None


def requiere(*roles):
    def dep(cred: Optional[HTTPAuthorizationCredentials] = Security(bearer)):
        rol = _rol_de(cred)
        if rol is None:
            raise HTTPException(401, "token ausente o invalido")
        if rol not in roles:
            raise HTTPException(403, "sin permiso")
        return rol
    return dep


# ------------------------------------------------------------------ rutas
@app.get("/health")
def health():
    return {"estado": "ok"}


@app.post("/login", response_model=TokenOut,
          responses={**E400, **E401, 429: {"model": Error, "description": "Demasiados intentos fallidos"}})
def login(datos: LoginIn, request: Request):
    ip = request.client.host if request.client else "?"
    ahora = time.monotonic()
    recientes = [t for t in _INTENTOS.get(ip, []) if ahora - t < VENTANA_LOGIN]
    if not FALLOS and len(recientes) >= LIMITE_LOGIN:                           # F8: en modo limpio hay limite
        _INTENTOS[ip] = recientes
        return JSONResponse({"detail": "demasiados intentos"}, status_code=429, headers={"Retry-After": "60"})
    cuenta = CUENTAS.get(datos.usuario)
    if cuenta is None or not hmac.compare_digest(cuenta[0].encode(), datos.clave.encode()):
        recientes.append(ahora)
        _INTENTOS[ip] = recientes
        log.warning("login fallido ip=%s", ip)
        raise HTTPException(401, "credenciales incorrectas")
    return {"token": TOKENS[cuenta[1]]}


@app.get("/pistas", response_model=list[Pista])
def listar_pistas():
    return PISTAS


@app.get("/pistas/{pista_id}", responses={200: {"model": Pista}, 404: {"model": Error}})
def ver_pista(pista_id: int):
    for p in PISTAS:
        if p["id"] == pista_id:
            if FALLOS:                                                           # F2: tipos distintos a los documentados
                return JSONResponse({"id": str(p["id"]), "nombre": p["nombre"], "precio": f"{p['precio']}"})
            return JSONResponse(p)
    return JSONResponse({"detail": "no existe"}, status_code=404)


if FALLOS:
    @app.get("/perfil", response_model=PerfilOut, dependencies=[Security(bearer)], responses={**E401, **E403})
    def ver_perfil(cred: Optional[HTTPAuthorizationCredentials] = Security(bearer)):   # F3: no comprueba el token
        rol = _rol_de(cred) or "usuario"
        return {"rol": rol, **PERFILES[rol]}
else:
    @app.get("/perfil", response_model=PerfilOut, responses={**E401, **E403})
    def ver_perfil(rol: str = Depends(requiere("usuario", "admin"))):
        return {"rol": rol, **PERFILES[rol]}


@app.put("/perfil", response_model=PerfilOut, responses={**E400, **E401, **E403})
def actualizar_perfil(datos: PerfilIn, rol: str = Depends(requiere("usuario", "admin"))):
    d = datos.model_dump(exclude_none=True)
    if FALLOS:
        telefono = d["telefono"]                                                  # F5: KeyError si falta el opcional
    else:
        telefono = d.get("telefono")
    PERFILES[rol] = {"nombre": d["nombre"], "telefono": telefono}
    return {"rol": rol, **PERFILES[rol]}


@app.post("/reservas", status_code=201, response_model=ReservaOut,
          responses={**E400, **E401, **E403, 409: {"model": Error, "description": "Ya existe esa reserva"}})
def crear_reserva(datos: ReservaIn, rol: str = Depends(requiere("usuario", "admin"))):
    if datos.nota is not None:
        nota = datos.nota.encode("ascii") if FALLOS else datos.nota.encode("utf-8")   # F1: 500 con emoji / ene
        log.info("reserva con nota de %d bytes", len(nota))
    clave = (rol, datos.pista_id, datos.fecha)
    if clave in RESERVAS:
        raise HTTPException(409, "reserva duplicada")
    RESERVAS[clave] = len(RESERVAS) + 1
    return {"id": RESERVAS[clave], "pista_id": datos.pista_id, "fecha": datos.fecha}


@app.get("/informes/resumen", response_model=Resumen, responses={**E401, **E403})
async def resumen(rol: str = Depends(requiere("usuario", "admin"))):
    if FALLOS:
        await asyncio.sleep(0.8)                                                  # F7: endpoint lento
    return {"total": len(RESERVAS)}


@app.get("/admin/usuarios", response_model=Usuarios, responses={**E401, **E403})
def usuarios(rol: str = Depends(requiere("usuario", "admin") if FALLOS else requiere("admin"))):   # F4
    return {"usuarios": sorted(PERFILES)}
