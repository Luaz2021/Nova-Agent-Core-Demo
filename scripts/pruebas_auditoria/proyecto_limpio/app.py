# Proyecto limpio (Flask)
import os
import subprocess

import jwt
import requests
from datos import User, UserSchema
from flask import Flask, request, redirect, make_response, url_for
from werkzeug.utils import secure_filename

app = Flask(__name__)
BASE = "/srv/archivos"
CLAVE = os.environ["JWT_SECRET"]
PERMITIDOS = {"hora": "https://time.example.com/now"}


@app.post("/users")
def crear():
    payload = UserSchema().load(request.get_json())
    user = User(name=payload["name"], email=payload["email"])
    return user.to_json()


@app.get("/proxy")
def proxy():
    destino = PERMITIDOS[request.args.get("site", "hora")]
    return requests.get(destino, timeout=5).text


@app.get("/go")
def ir():
    return redirect(url_for("home"))


@app.get("/file")
def archivo():
    name = request.args.get("name")
    return open(os.path.join(BASE, secure_filename(name))).read()


@app.get("/claims")
def claims():
    return jwt.decode(request.headers["Authorization"], CLAVE, algorithms=["HS256"])


@app.post("/login")
def login():
    resp = make_response("ok")
    resp.set_cookie("sid", "abc123", httponly=True, secure=True, samesite="Lax")
    return resp


@app.get("/ping")
def ping():
    return subprocess.run(["ping", "-c", "1", "example.com"])
