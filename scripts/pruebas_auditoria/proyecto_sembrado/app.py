# Proyecto sembrado (Flask) - fallos a proposito
import os
import subprocess

import jwt
import requests
from datos import User
from flask import Flask, request, redirect, make_response

app = Flask(__name__)
DEBUG = True                                                   # viejo: DEBUG activo
BASE = "/srv/archivos"


@app.post("/users")
def crear():
    data = request.get_json()
    user = User(**data)                                        # mass-assign
    return user.to_json()


@app.get("/proxy")
def proxy():
    url = request.args.get("url")
    return requests.get(url).text                              # ssrf


@app.get("/go")
def ir():
    return redirect(request.args.get("next"))                  # open-redirect


@app.get("/file")
def archivo():
    name = request.args.get("name")
    return open(os.path.join(BASE, name)).read()               # path-traversal


@app.get("/claims")
def claims():
    return jwt.decode(request.headers["Authorization"], options={"verify_signature": False})  # jwt-noverify


@app.post("/login")
def login():
    resp = make_response("ok")
    resp.set_cookie("sid", "abc123")                           # cookie-flags
    return resp


@app.get("/ping")
def ping():
    return subprocess.run("ping " + request.args["h"], shell=True)  # viejo: shell=True
