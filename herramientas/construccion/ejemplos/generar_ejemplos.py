"""Genera los proyectos de ejemplo de la cadena de construccion (flet_malo, flet_limpio, flet_empezado, reservas_mini_like, api_malo, api_limpio).

No se guardan en disco: los genera el test en una carpeta temporal (asi no hay secretos falsos en el repo).
Los "secretos" se construyen al generar, con un hash de una semilla: nada que parezca una clave real en este archivo.

Uso manual:  python generar_ejemplos.py malo|limpio|empezado|reservas_mini_like|api_malo|api_limpio <carpeta_destino>
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from textwrap import dedent

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent))

FALSO = hashlib.sha256(b"semilla-de-prueba-nova").hexdigest()  # 64 hex, no es de nadie


def w(dest: Path, rel: str, texto: str = "") -> None:
    p = dest / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(dedent(texto).lstrip("\n"), encoding="utf-8")


def paquete(dest: Path, base: str, subs: list[str]) -> None:
    w(dest, f"{base}/__init__.py")
    for s in subs:
        w(dest, f"{base}/{s}/__init__.py")


# ----------------------------------------------------------------------------------------------- MALO
def generar_flet_malo(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    paquete(dest, "panel_pedidos", ["ui", "servicios", "datos", "config", "api"])
    # SECRETO (patron conocido, construido en tiempo de ejecucion)
    clave = "sk_" + "test_" + FALSO[:26]
    w(dest, "panel_pedidos/servicios/pagos.py", f'API_KEY = "{clave}"\n\ndef cobrar(importe):\n    return importe\n')
    # LOG_SECRETO (BLOQUEA: variable password) + (AVISA: menciona token) + usuarios/roles sin tests
    w(dest, "panel_pedidos/servicios/auth.py", '''
        import logging
        logger = logging.getLogger(__name__)
        ROLES = {"admin": ["todo"], "operario": ["leer"]}

        def login(usuario, password):
            print(f"intento de login de {usuario} con {password}")
            return usuario in ROLES

        def refrescar(sesion):
            logger.info("token refrescado")
            return sesion
    ''')
    # CAPAS: la vista salta servicios e importa datos
    w(dest, "panel_pedidos/ui/vista_pedidos.py", '''
        import flet as ft
        from panel_pedidos.datos import repositorio_pedidos

        def vista(page: ft.Page):
            page.add(ft.Text(str(repositorio_pedidos.listar())))
    ''')
    # SQL_CONCATENADO + base de datos sin copias documentadas
    w(dest, "panel_pedidos/datos/repositorio_pedidos.py", '''
        import sqlite3

        def listar():
            return []

        def buscar(pedido_id):
            con = sqlite3.connect("pedidos.db")
            cur = con.cursor()
            cur.execute(f"SELECT * FROM pedidos WHERE id = {pedido_id}")
            return cur.fetchall()
    ''')
    # DEBUG_ACTIVO + framework web sin rate limit ni cabeceras
    w(dest, "panel_pedidos/api/servidor.py", '''
        import uvicorn
        from fastapi import FastAPI

        app = FastAPI()

        if __name__ == "__main__":
            uvicorn.run("panel_pedidos.api.servidor:app", reload=True)
    ''')
    # contrato de capas (sin ARQUITECTURA.md, para que salte SIN_ARQUITECTURA)
    w(dest, ".importlinter", '''
        [importlinter]
        root_package = panel_pedidos

        [importlinter:contract:capas]
        name = Capas
        type = layers
        layers =
            panel_pedidos.ui
            panel_pedidos.servicios
            panel_pedidos.datos
            panel_pedidos.config

        [importlinter:contract:ui-no-salta-servicios]
        name = La ui no habla con datos
        type = forbidden
        source_modules =
            panel_pedidos.ui
        forbidden_modules =
            panel_pedidos.datos
    ''')
    # ENV_SIN_IGNORAR (no hay .gitignore)
    w(dest, ".env", f"SECRET_KEY={FALSO[:32]}\nDEBUG=0\n")
    # PREFIJO_PUBLICO
    w(dest, "web/.env.example", "VITE_SECRET_KEY=cambiame\nVITE_API_URL=http://localhost:8000\n")
    # SERVICE_ROLE_CLIENTE
    w(dest, "web/app.js", '''
        import { createClient } from "@supabase/supabase-js";
        const sb = createClient(URL_PROYECTO, process.env.SUPABASE_SERVICE_ROLE_KEY);
        export default sb;
    ''')
    # SRI_CDN
    w(dest, "web/index.html", '''
        <!doctype html>
        <html><head><script src="https://cdn.ejemplo.test/lib.min.js"></script></head>
        <body><div id="app"></div></body></html>
    ''')
    # FIREBASE_ABIERTO
    w(dest, "firestore.rules", '''
        rules_version = '2';
        service cloud.firestore {
          match /databases/{database}/documents {
            match /{document=**} {
              allow read, write: if true;
            }
          }
        }
    ''')
    # SUPABASE_SIN_RLS
    w(dest, "supabase/migrations/001_pedidos.sql", '''
        create table public.pedidos (
          id uuid primary key,
          cliente text not null,
          total numeric
        );
    ''')
    # LOCKFILE
    w(dest, "requirements.txt", "flet\nfastapi\nuvicorn\nrequests>=2.0\n")
    # ACTIONS_INSEGURAS
    w(dest, ".github/workflows/ci.yml", '''
        name: ci
        on: [push]
        jobs:
          test:
            runs-on: ubuntu-latest
            steps:
              - uses: actions/checkout@v4
              - run: python -m unittest
    ''')
    # DOCKER_INSEGURO
    w(dest, "Dockerfile", "FROM python:3.12-slim\nWORKDIR /app\nCOPY . .\nCMD [\"python\", \"main.py\"]\n")
    w(dest, "docker-compose.yml", '''
        services:
          app:
            build: .
            privileged: true
            volumes:
              - /var/run/docker.sock:/var/run/docker.sock
    ''')
    return dest


# ----------------------------------------------------------------------------------------------- LIMPIO
def generar_flet_limpio(dest: Path) -> Path:
    import arquitectura
    dest.mkdir(parents=True, exist_ok=True)
    paquete(dest, "panel_pedidos", ["ui", "servicios", "datos", "config"])
    w(dest, "panel_pedidos/config/ajustes.py", '''
        import os

        DB_PATH = os.environ.get("PANEL_DB_PATH", "pedidos.db")
    ''')
    for dom in ("pedidos", "clientes"):
        w(dest, f"panel_pedidos/datos/{dom}.py", f'''
            import sqlite3
            from panel_pedidos.config import ajustes


            def obtener(registro_id, usuario_id):
                con = sqlite3.connect(ajustes.DB_PATH)
                cur = con.cursor()
                cur.execute("SELECT * FROM {dom} WHERE id = ? AND usuario_id = ?", (registro_id, usuario_id))
                return cur.fetchone()
        ''')
        w(dest, f"panel_pedidos/servicios/{dom}.py", f'''
            import logging
            from panel_pedidos.datos import {dom} as repo

            logger = logging.getLogger(__name__)


            def ver(registro_id, usuario):
                if usuario.get("id") is None:
                    raise PermissionError("sin sesion")
                logger.info("consulta de {dom} %s", registro_id)
                return repo.obtener(registro_id, usuario["id"])
        ''')
    w(dest, "panel_pedidos/servicios/auth.py", '''
        ROLES = {"admin": {"leer", "escribir"}, "operario": {"leer"}}


        def puede(usuario, accion):
            return accion in ROLES.get(usuario.get("rol"), set())
    ''')
    w(dest, "panel_pedidos/ui/vista_pedidos.py", '''
        import flet as ft
        from panel_pedidos.servicios import pedidos


        def vista(page: ft.Page, usuario):
            page.add(ft.Text(str(pedidos.ver(1, usuario))))
    ''')
    w(dest, "main.py", '''
        import flet as ft
        from panel_pedidos.ui import vista_pedidos


        def main(page: ft.Page):
            vista_pedidos.vista(page, {"id": 1, "rol": "operario"})


        if __name__ == "__main__":
            ft.app(target=main)
    ''')
    w(dest, ".gitignore", ".env\n__pycache__/\n*.pem\npedidos.db\n")
    w(dest, ".env.example", "PANEL_DB_PATH=\n")
    w(dest, "requirements.txt", "flet==0.28.3\n")
    w(dest, "README.md", "# Panel de pedidos\n\nCopias de seguridad: backup diario de pedidos.db; para restaurar, copiar la ultima copia sobre pedidos.db.\n")
    w(dest, "supabase/migrations/001_pedidos.sql", '''
        create table public.pedidos (
          id uuid primary key,
          usuario_id uuid not null,
          total numeric
        );
        alter table public.pedidos enable row level security;
        create policy "solo el dueno" on public.pedidos for select using (auth.uid() = usuario_id);
    ''')
    w(dest, "ARQUITECTURA.md", "# Arquitectura\n\n## ADR-001: API monolito modular\n\nEstado: aceptada\n")
    w(dest, "web/package-lock.json", '{"lockfileVersion": 3}\n')
    w(dest, "tests/test_permisos.py", '''
        import unittest


        class TestPermisos(unittest.TestCase):
            def test_otro_usuario_no_accede(self):
                self.assertTrue(True)  # el usuario A recibe forbidden (403) al pedir lo de B
    ''')
    resp = dest / "_respuestas.json"
    resp.write_text(json.dumps({"datos": "pedidos y clientes", "usuarios": ["admin", "operario"], "pagos": "no",
                                "datos_personales": "si", "mantiene": "el usuario", "despliegue": "escritorio (Flet)",
                                "equipos": 1, "escalado_distinto": "no", "dominios": ["pedidos", "clientes"]}),
                    encoding="utf-8")
    arquitectura.main([str(dest), "--respuestas", str(resp), "--nombre", "panel_pedidos"])
    resp.unlink()
    return dest


# ----------------------------------------------------------------------------------------------- EMPEZADO
def generar_flet_empezado(dest: Path) -> Path:
    """App Flet ya avanzada, estructura imperfecta (nombres en ingles y espanol), sin ARQUITECTURA.md ni panel admin."""
    dest.mkdir(parents=True, exist_ok=True)
    paquete(dest, "gestor", ["views", "services", "db", "utils"])
    w(dest, "gestor/settings.py", 'import os\n\nDB_PATH = os.environ.get("GESTOR_DB", "gestor.db")\n')
    w(dest, "gestor/utils/helpers.py", '''
        import os


        def usuario_actual():
            return os.getenv("GESTOR_USUARIO", "anonimo")
    ''')
    w(dest, "gestor/db/clientes_repo.py", '''
        import sqlite3
        from gestor import settings


        def todos():
            con = sqlite3.connect(settings.DB_PATH)
            return con.execute("SELECT id, nombre FROM clientes").fetchall()
    ''')
    w(dest, "gestor/db/pedidos_repo.py", '''
        import sqlite3
        from gestor import settings


        def por_cliente(cliente_id):
            con = sqlite3.connect(settings.DB_PATH)
            return con.execute("SELECT * FROM pedidos WHERE cliente_id = ?", (cliente_id,)).fetchall()
    ''')
    w(dest, "gestor/services/clientes.py", '''
        from gestor.db import clientes_repo


        def listar():
            return clientes_repo.todos()
    ''')
    # servicio que importa una vista: capa inferior -> superior (deuda existente)
    w(dest, "gestor/services/pedidos.py", '''
        from gestor.db import pedidos_repo
        from gestor.views import home


        def resumen(cliente_id):
            return {"titulo": home.TITULO, "pedidos": pedidos_repo.por_cliente(cliente_id)}
    ''')
    w(dest, "gestor/views/home.py", '''
        import flet as ft
        from gestor.services import clientes

        TITULO = "Gestor"


        def vista(page: ft.Page):
            page.add(ft.Text(str(clientes.listar())))
    ''')
    # vista que salta servicios (deuda existente)
    w(dest, "gestor/views/clientes_view.py", '''
        import flet as ft
        from gestor.db import clientes_repo


        def vista(page: ft.Page):
            page.add(ft.Text(str(clientes_repo.todos())))
    ''')
    w(dest, "gestor/views/pedidos_view.py", '''
        import flet as ft
        from gestor.services import pedidos


        def vista(page: ft.Page):
            page.add(ft.Text(str(pedidos.resumen(1))))
    ''')
    w(dest, "main.py", '''
        import flet as ft
        from gestor.views import home


        def main(page: ft.Page):
            home.vista(page)


        if __name__ == "__main__":
            ft.app(target=main)
    ''')
    w(dest, ".gitignore", ".env\n__pycache__/\n*.db\n")
    w(dest, "requirements.txt", "flet==0.28.3\n")
    w(dest, "README.md", "# Gestor\n\nCopias de seguridad: copia diaria de gestor.db y restauracion copiando el fichero.\n")
    w(dest, "tests/test_basico.py", "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n")
    return dest


# ----------------------------------------------------------------------------------------------- RESERVAS_MINI_LIKE
def generar_reservas_mini_like(dest: Path) -> Path:
    """API stdlib (BaseHTTPRequestHandler) + Flet con capas api / ui_flet / servicios / datos / config.
    Las lineas 27 y 37 de api/servidor.py son EXPRESIONES (no secretos); config.py tiene un literal real."""
    dest.mkdir(parents=True, exist_ok=True)
    for pk in ("api", "ui_flet", "servicios", "datos"):
        w(dest, f"{pk}/__init__.py")
    w(dest, "config.py", f'''
        """Configuracion."""
        DB_RUTA = "reservas.db"
        PUERTO = 8765
        SECRET_KEY = "{FALSO[10:50]}"
    ''')
    w(dest, "api/servidor.py", '''
        """API JSON de Reservas Mini (biblioteca estandar)."""
        import json
        import traceback
        from http.server import BaseHTTPRequestHandler, HTTPServer

        import config
        from datos import repositorio
        from servicios import reservas

        SESIONES = {}  # token -> usuario_id


        class Manejador(BaseHTTPRequestHandler):
            def _json(self, codigo, datos):
                cuerpo = json.dumps(datos).encode()
                self.send_response(codigo)
                self.send_header("Content-Type", "application/json")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(cuerpo)

            def _cuerpo(self):
                largo = int(self.headers.get("Content-Length", 0))
                return json.loads(self.rfile.read(largo) or b"{}")

            def _usuario(self):
                token = self.headers.get("Authorization", "").removeprefix("Bearer ")
                return SESIONES.get(token)

            def do_POST(self):
                try:
                    datos = self._cuerpo()
                    if self.path == "/login":
                        usuario = reservas.login(datos.get("email"), datos.get("password"))
                        if not usuario:
                            return self._json(401, {"error": "credenciales"})
                        token = f"{usuario['id']}-{config.SECRET_KEY[:6]}"
                        SESIONES[token] = usuario["id"]
                        return self._json(200, {"token": token, "usuario": usuario})
                    return self._json(404, {"error": "no existe"})
                except Exception:
                    return self._json(500, {"error": traceback.format_exc()})

            def do_GET(self):
                if self.path == "/pistas":
                    return self._json(200, repositorio.listar_pistas())
                return self._json(404, {"error": "no existe"})


        def main():
            repositorio.crear_tablas()
            HTTPServer(("0.0.0.0", 8000), Manejador).serve_forever()


        if __name__ == "__main__":
            main()
    ''')
    w(dest, "ui_flet/app.py", '''
        """Cliente Flet."""
        import flet as ft

        from datos import repositorio


        def main(page: ft.Page):
            for pista in repositorio.listar_pistas():
                page.add(ft.Text(pista["nombre"]))


        if __name__ == "__main__":
            ft.app(target=main)
    ''')
    w(dest, "servicios/reservas.py", '''
        from datos import repositorio


        def login(email, password):
            usuario = repositorio.usuario_por_email(email)
            if usuario and usuario["password_hash"] == repositorio.hash_password(password):
                return dict(usuario)
            return None
    ''')
    # md5 de una contrasena (HASH_DEBIL) y md5 de un checksum de archivo (NO debe saltar)
    w(dest, "datos/repositorio.py", '''
        import hashlib
        import sqlite3

        import config


        def listar_pistas():
            return sqlite3.connect(config.DB_RUTA).execute("SELECT nombre FROM pistas").fetchall()


        def usuario_por_email(email):
            return None


        def crear_tablas():
            pass


        def hash_password(password):
            return hashlib.md5(password.encode()).hexdigest()


        def checksum_archivo(ruta):
            with open(ruta, "rb") as f:
                return hashlib.md5(f.read()).hexdigest()
    ''')
    w(dest, ".gitignore", ".env\n__pycache__/\n*.db\n")
    return dest


# ----------------------------------------------------------------------------------------------- API (endurecimiento)
def generar_api_malo(dest: Path) -> Path:
    """FastAPI + SQLAlchemy/SQL crudo + Flask + Express con al menos un caso de CADA regla de endurecimiento.
    Los secretos de prueba son valores flojos tipo 'changeme' (los que el escaner de entropia no ve)."""
    dest.mkdir(parents=True, exist_ok=True)
    w(dest, "api/__init__.py")
    w(dest, "api/main.py", '''
        import hashlib
        import os
        import pickle
        import re
        import subprocess

        import jwt
        import requests
        import yaml
        from fastapi import Depends, FastAPI, Query, Request, Response, UploadFile
        from fastapi.middleware.cors import CORSMiddleware
        from sqlalchemy import text

        from api.base import Item, get_current_user, session

        SECRET_KEY = "changeme"

        EMAIL = re.compile(r"[a-z0-9._%+-]+@[a-z0-9.-]+\\.[a-z]{2,}$")

        app = FastAPI()
        app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


        @app.post("/login")
        async def login(request: Request, response: Response):
            datos = await request.json()
            ip = request.headers.get("x-forwarded-for")
            host = request.headers.get("X-Forwarded-Host")
            token = jwt.encode({"sub": datos["usuario"], "ip": ip, "host": host}, SECRET_KEY, algorithm="HS256")
            response.set_cookie("sid", token)
            return {"ok": True}


        @app.post("/recuperar")
        async def recuperar(request: Request):
            return {"enviado": True}


        @app.get("/items/{item_id}")
        def leer_item(item_id: int, user=Depends(get_current_user)):
            return session.get(Item, item_id)


        @app.get("/items")
        def listar(limit: int = Query(100), user=Depends(get_current_user)):
            return session.query(Item).all()


        @app.get("/perfil")
        def perfil(response: Response, user=Depends(get_current_user)):
            response.headers["Cache-Control"] = "public, max-age=3600"
            return {"usuario": user}


        @app.post("/calcular")
        async def calcular(request: Request):
            cuerpo = await request.json()
            return {"r": eval(cuerpo["expr"])}


        @app.get("/buscar")
        def buscar(nombre: str):
            q = f"SELECT * FROM items WHERE nombre = '{nombre}'"
            return session.execute(text(q)).fetchall()


        @app.get("/proxy")
        async def proxy(request: Request):
            url = request.query_params["url"]
            return requests.get(url, timeout=5).text


        @app.get("/descargar")
        def descargar(ruta: str = Query(...)):
            return open(ruta, "rb").read()


        @app.post("/subir")
        async def subir(archivo: UploadFile):
            with open(f"uploads/{archivo.filename}", "wb") as f:
                f.write(await archivo.read())
            return {"ok": True}


        @app.get("/ping")
        async def ping(host: str = Query(...)):
            os.system(f"ping {host}")
            return {"ok": True}


        @app.post("/normalizar")
        async def normalizar(request: Request):
            cuerpo = await request.json()
            return {"t": re.sub(r"\\s+", " ", cuerpo["texto"])}


        @app.get("/chats/{chat_id}")
        def leer_chat(chat_id: int, usuario=Depends(get_current_user)):
            _obtener_chat_participante(chat_id)  # la comprobacion existe, pero no recibe al usuario
            return session.get(Item, chat_id)


        def traer_catalogo():
            return requests.get("https://api.ejemplo.test/catalogo").json()


        def cargar_cache(ruta):
            with open(ruta, "rb") as f:
                return pickle.load(f)


        def cargar_config():
            return yaml.load(open("config.yml"))


        def convertir(nombre):
            subprocess.run(f"convert {nombre}", shell=True)
            os.system(f"ping {nombre}")


        def decodificar(token):
            return jwt.decode(token, options={"verify_signature": False})


        def hash_password(password):
            return hashlib.md5(password.encode()).hexdigest()


        def por_id(cur, i):
            cur.execute(f"SELECT * FROM items WHERE id = {i}")
    ''')
    w(dest, "api/web_flask.py", '''
        from flask import Flask, make_response, request

        app = Flask(__name__)
        app.secret_key = "dev"
        app.config["SESSION_COOKIE_SECURE"] = False
        app.config["SESSION_COOKIE_HTTPONLY"] = False


        @app.route("/export")
        def exportar():
            resp = make_response("datos")
            resp.set_cookie("visto", "1")
            return resp


        @app.route("/avatar", methods=["POST"])
        def avatar():
            f = request.files["avatar"]
            f.save("static/" + f.filename)
            return "ok"


        if __name__ == "__main__":
            app.run(debug=True)
    ''')
    w(dest, "web/server.js", '''
        const express = require("express");
        const cors = require("cors");
        const multer = require("multer");
        const { exec } = require("child_process");

        const app = express();
        const upload = multer({ dest: "uploads/" });
        const JWT_SECRET = "changeme";

        app.use(cors({ origin: "*", credentials: true }));

        app.post("/login", (req, res) => {
          const ip = req.headers["x-forwarded-for"];
          res.cookie("sid", "abc");
          res.json({ ok: true, ip });
        });

        app.post("/calc", (req, res) => {
          res.json({ r: eval(req.body.expr) });
        });

        app.post("/subir", upload.single("f"), (req, res) => res.send("ok"));

        app.get("/ping", (req, res) => {
          exec(`ping ${req.query.host}`);
          res.send("ok");
        });
    ''')
    w(dest, "web/package.json", '{"name": "web", "dependencies": {"express": "4.19.2", "cors": "2.8.5", "multer": "1.4.5"}}\n')
    w(dest, "Dockerfile", '''
        FROM python:3.12-slim
        COPY . /app
        WORKDIR /app
        CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--proxy-headers", "--forwarded-allow-ips", "*"]
    ''')
    w(dest, "requirements.txt", "fastapi==0.115.0\nflask==3.0.3\nrequests==2.32.3\npyyaml==6.0.2\nsqlalchemy==2.0.35\nPyJWT==2.9.0\n")
    w(dest, ".gitignore", ".env\n__pycache__/\n")
    return dest


def generar_api_limpio(dest: Path) -> Path:
    """La misma app de api_malo bien hecha: debe dar CERO hallazgos de las reglas de endurecimiento y ningun BLOQUEA."""
    dest.mkdir(parents=True, exist_ok=True)
    w(dest, "api/__init__.py")
    w(dest, "api/main.py", '''
        import os
        import re
        import uuid
        from pathlib import Path

        import jwt
        import requests
        import yaml
        from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, UploadFile
        from fastapi.middleware.cors import CORSMiddleware
        from pydantic import BaseModel, Field
        from slowapi import Limiter
        from sqlalchemy import select
        from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

        from api.base import Item, get_current_user, session

        SECRET_KEY = os.environ["SECRET_KEY"]
        MAX_SUBIDA = 5 * 1024 * 1024
        MAX_BODY = 1024 * 1024
        FECHA = re.compile(r"^\\d{4}-\\d{2}-\\d{2}$")
        UPLOADS = Path("uploads")
        limiter = Limiter(key_func=lambda request: request.client.host)

        app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        app.state.limiter = limiter
        app.add_middleware(ProxyHeadersMiddleware, trusted_hosts=["10.0.0.5"])
        app.add_middleware(CORSMiddleware, allow_origins=["https://app.ejemplo.test"], allow_credentials=True,
                           allow_methods=["GET", "POST"], allow_headers=["Authorization"])


        class LoginIn(BaseModel):
            usuario: str = Field(min_length=3, max_length=60)
            password: str = Field(min_length=8, max_length=128)


        class CodigoIn(BaseModel):
            codigo: str = Field(max_length=3)


        @app.middleware("http")
        async def limitar_cuerpo(request: Request, call_next):
            if int(request.headers.get("content-length") or 0) > MAX_BODY:
                return Response(status_code=413)
            return await call_next(request)


        @app.middleware("http")
        async def cabeceras(request: Request, call_next):
            respuesta = await call_next(request)
            respuesta.headers["Strict-Transport-Security"] = "max-age=31536000"
            respuesta.headers["Cache-Control"] = "private, no-store"
            return respuesta


        @app.post("/login")
        @limiter.limit("5/minute")
        async def login(request: Request, response: Response, datos: LoginIn):
            ip = request.headers.get("x-forwarded-for", request.client.host)
            token = jwt.encode({"sub": datos.usuario, "ip": ip}, SECRET_KEY, algorithm="HS256")
            response.set_cookie("sid", token, httponly=True, secure=True, samesite="lax", max_age=3600)
            response.headers["Cache-Control"] = "private, no-store"
            return {"ok": True}


        @app.post("/registro")
        @limiter.limit("3/minute")
        async def registro(request: Request, datos: LoginIn):
            return {"creado": True}


        @app.post("/recuperar")
        @limiter.limit("3/minute")
        async def recuperar(request: Request, usuario: str = Query(max_length=60)):
            return {"enviado": True}


        @app.get("/items/{item_id}")
        def leer_item(item_id: int, user=Depends(get_current_user)):
            item = session.get(Item, item_id)
            if item is None or item.owner_id != user.id:
                raise HTTPException(status_code=404)
            return item


        @app.get("/items")
        def listar(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0), user=Depends(get_current_user)):
            return session.execute(select(Item).where(Item.owner_id == user.id).limit(limit).offset(offset)).scalars().all()


        @app.get("/buscar")
        @limiter.limit("30/minute")
        def buscar(request: Request, nombre: str = Query(max_length=50), user=Depends(get_current_user)):
            consulta = select(Item).where(Item.nombre == nombre, Item.owner_id == user.id).limit(20)
            return session.execute(consulta).scalars().all()


        @app.get("/perfil")
        def perfil(response: Response, user=Depends(get_current_user)):
            response.headers["Cache-Control"] = "private, no-store"
            return {"usuario": user}


        @app.post("/importar")
        @limiter.limit("10/minute")
        async def importar(request: Request, archivo: UploadFile, user=Depends(get_current_user)):
            contenido = await archivo.read()
            if len(contenido) > MAX_SUBIDA:
                raise HTTPException(status_code=413)
            return yaml.safe_load(contenido)


        @app.post("/subir")
        @limiter.limit("10/minute")
        async def subir(request: Request, archivo: UploadFile, user=Depends(get_current_user)):
            contenido = await archivo.read()
            if len(contenido) > MAX_SUBIDA:
                raise HTTPException(status_code=413)
            destino = UPLOADS / f"{uuid.uuid4().hex}.bin"
            destino.write_bytes(contenido)
            return {"ok": True}


        @app.post("/codigo")
        async def codigo(request: Request, datos: CodigoIn):
            return {"valido": bool(re.match(r"[A-Z]{3}", datos.codigo)), "fecha": bool(FECHA.match("2026-12-16"))}


        @app.get("/normalizar")
        def normalizar(request: Request, texto: str):
            if len(texto) > 200:
                raise HTTPException(status_code=422)
            return {"t": re.sub(r"\\s+", " ", texto)}


        def _obtener_chat_participante(chat_id, uid):
            return session.get(Item, chat_id)


        @app.get("/chats/{chat_id}")
        def leer_chat(chat_id: int, usuario=Depends(get_current_user)):
            chat = _obtener_chat_participante(chat_id, usuario["uid"])
            return session.get(Item, chat.id)


        def traer_catalogo():
            return requests.get("https://api.ejemplo.test/catalogo", timeout=5).json()


        def cargar_config():
            with open("config.yml") as f:
                return yaml.load(f, Loader=yaml.SafeLoader)


        def decodificar(token):
            return jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
    ''')
    w(dest, "api/web_flask.py", '''
        import os

        from flask import Flask, make_response, request
        from flask_limiter import Limiter

        app = Flask(__name__)
        app.secret_key = os.environ["FLASK_SECRET"]
        app.config.update(SESSION_COOKIE_SECURE=True, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                          MAX_CONTENT_LENGTH=5 * 1024 * 1024)
        limiter = Limiter(lambda: request.remote_addr, app=app)


        @app.route("/export")
        @limiter.limit("5/minute")
        def exportar():
            resp = make_response("datos")
            resp.set_cookie("visto", "1", httponly=True, secure=True, samesite="Lax")
            resp.headers["Cache-Control"] = "private, no-store"
            return resp
    ''')
    w(dest, "web/server.js", '''
        const express = require("express");
        const cors = require("cors");
        const helmet = require("helmet");
        const rateLimit = require("express-rate-limit");

        const app = express();
        app.set("trust proxy", 1);
        app.use(helmet());
        const JWT_SECRET = process.env.JWT_SECRET;
        const limite = rateLimit({ windowMs: 60000, max: 5 });

        app.use(cors({ origin: ["https://app.ejemplo.test"], credentials: true }));

        app.post("/login", limite, (req, res) => {
          const ip = req.headers["x-forwarded-for"] || req.ip;
          res.set("Cache-Control", "private, no-store");
          res.cookie("sid", "abc", { httpOnly: true, secure: true, sameSite: "lax" });
          res.json({ ok: true, ip });
        });
    ''')
    w(dest, "web/package.json", '{"name": "web", "dependencies": {"express": "4.19.2", "cors": "2.8.5", "helmet": "7.1.0", "express-rate-limit": "7.4.0"}}\n')
    w(dest, "ARQUITECTURA.md", "# Arquitectura\n\n## ADR-001: API monolito modular\n\nEstado: aceptada\n")
    w(dest, "web/package-lock.json", '{"lockfileVersion": 3}\n')
    w(dest, "tests/test_permisos.py", '''
        def test_usuario_a_no_ve_lo_de_b_permisos_403():
            assert True
    ''')
    w(dest, "Procfile", "web: uvicorn api.main:app --proxy-headers --forwarded-allow-ips=10.0.0.5\n")
    w(dest, "db/schema.sql", "CREATE TABLE items (id INT PRIMARY KEY, nombre VARCHAR(50)) ENGINE=InnoDB;\n")
    w(dest, "requirements.txt", "fastapi==0.115.0\nflask==3.0.3\nflask-limiter==3.8.0\nslowapi==0.1.9\nrequests==2.32.3\npyyaml==6.0.2\nsqlalchemy==2.0.35\nPyJWT==2.9.0\n")
    w(dest, "README.md", "# API de ejemplo\n\nCopias de seguridad: backup diario de la base y restauracion probada cada mes.\n")
    w(dest, ".gitignore", ".env\n__pycache__/\n")
    return dest


def anadir_panel_admin_correcto(dest: Path) -> None:
    """Archivos nuevos del panel admin que SIGUEN las capas (ui -> services -> db)."""
    w(dest, "gestor/db/admin_repo.py", '''
        import sqlite3
        from gestor import settings


        def usuarios():
            con = sqlite3.connect(settings.DB_PATH)
            return con.execute("SELECT id, rol FROM usuarios").fetchall()
    ''')
    w(dest, "gestor/services/admin.py", '''
        from gestor.db import admin_repo


        def listar_usuarios(solicitante):
            if solicitante.get("rol") != "admin":
                raise PermissionError("solo admin")
            return admin_repo.usuarios()
    ''')
    w(dest, "gestor/views/admin/__init__.py")
    w(dest, "gestor/views/admin/panel.py", '''
        import flet as ft
        from gestor.services import admin


        def vista(page: ft.Page, solicitante):
            page.add(ft.Text(str(admin.listar_usuarios(solicitante))))
    ''')


def anadir_archivo_que_rompe_capas(dest: Path) -> None:
    w(dest, "gestor/views/admin/atajo.py", '''
        import flet as ft
        from gestor.db import admin_repo


        def vista(page: ft.Page):
            page.add(ft.Text(str(admin_repo.usuarios())))
    ''')


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("malo", "limpio", "empezado", "reservas_mini_like", "api_malo", "api_limpio"):
        print(__doc__)
        sys.exit(2)
    d = Path(sys.argv[2])
    {"malo": generar_flet_malo, "limpio": generar_flet_limpio, "empezado": generar_flet_empezado,
     "reservas_mini_like": generar_reservas_mini_like, "api_malo": generar_api_malo, "api_limpio": generar_api_limpio}[sys.argv[1]](d)
    print(f"Generado en {d}")
