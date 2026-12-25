"""generar_trampas.py - proyectos de prueba (malo / limpio) por stack para el arnes multilenguaje.

Cada generar_<stack>_malo(dest) escribe un proyecto con fallos sembrados (patrones de codigo inseguro normales) y devuelve
{REGLA: grado esperado}. Cada generar_<stack>_limpio(dest) escribe el mismo proyecto bien hecho (sin BLOQUEA ni AVISA propios).
Los secretos falsos se construyen EN TIEMPO DE EJECUCION (no hay literales de secretos en este archivo).
Uso:  python generar_trampas.py <carpeta_destino>   (genera todas las trampas dentro de la carpeta)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def _w(dest: Path, rel: str, texto: str) -> None:
    ruta = Path(dest) / rel
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8", newline="\n")


def falso(tag: str = "a") -> str:
    """Secreto FALSO con aspecto de secreto (letras, digitos), armado por concatenacion."""
    return "FALSO" + tag + "Valor" + "-9k2Q7" + "mT" + str(4 * 111)


def _lock_npm(nombre: str) -> str:
    return json.dumps({"name": nombre, "version": "1.0.0", "lockfileVersion": 3, "requires": True,
                       "packages": {"": {"name": nombre, "version": "1.0.0"}}}, indent=2)


# ----------------------------------------------------------------------------------- node (express)
def generar_node_malo(dest) -> dict:
    dest = Path(dest)
    _w(dest, "package.json", json.dumps({"name": "api-malo", "version": "1.0.0", "main": "server.js",
                                         "dependencies": {"express": "^4.19.2", "jsonwebtoken": "^9.0.2", "cors": "^2.8.5"}}, indent=2))
    _w(dest, "server.js", f'''const express = require("express");
const {{ exec }} = require("child_process");
const jwt = require("jsonwebtoken");
const cors = require("cors");
const https = require("https");
const db = require("./db");

const app = express();
app.use(express.json());
app.use(cors({{ origin: true, credentials: true }}));

const JWT_SECRET = "{falso("jwt")}";
const config = {{ debug: false }};
const agente = new https.Agent({{ rejectUnauthorized: false }});

app.get("/ping", (req, res) => {{
  exec(`ping -c 1 ${{req.query.host}}`, (e, out) => res.send(out));
}});
app.get("/calc", (req, res) => {{
  res.send(String(eval(req.query.expr)));
}});
app.get("/usuario", (req, res) => {{
  db.query(`SELECT * FROM usuarios WHERE id = ${{req.query.id}}`, (e, filas) => res.json(filas));
}});
app.get("/descarga/:nombre", (req, res) => {{
  res.sendFile(`/srv/archivos/${{req.params.nombre}}`);
}});
app.get("/ir", (req, res) => {{
  res.redirect(req.query.destino);
}});
app.post("/login", (req, res) => {{
  res.json({{ token: jwt.sign({{ u: req.body.usuario }}, JWT_SECRET) }});
}});
app.get("/yo", (req, res) => {{
  const datos = jwt.verify(req.headers.authorization, JWT_SECRET);
  res.json(datos);
}});
app.post("/ajustes", (req, res) => {{
  Object.assign(config, req.body);
  res.json(config);
}});
app.listen(3000);
''')
    _w(dest, "public/app.js", 'const nombre = new URLSearchParams(location.search).get("n");\n'
                              'document.getElementById("saludo").innerHTML = "<b>" + nombre + "</b>";\n')
    return {"NODE_EXEC_SHELL": "BLOQUEA", "NODE_EVAL_DINAMICO": "BLOQUEA", "NODE_SQL_CONCATENADO": "BLOQUEA", "NODE_TLS_DESACTIVADO": "BLOQUEA",
            "NODE_RUTA_ARCHIVO": "BLOQUEA", "NODE_REDIRECCION_ABIERTA": "AVISA", "NODE_CORS_ABIERTO": "BLOQUEA", "NODE_JWT_INSEGURO": "AVISA",
            "NODE_XSS": "AVISA", "NODE_PROTOTIPO": "AVISA", "NODE_SECRETO_HARDCODEADO": "BLOQUEA", "NODE_HELMET_FALTA": "AVISA",
            "NODE_RATE_LIMIT_FALTA": "AVISA", "NODE_LOCKFILE_FALTA": "AVISA"}


def generar_node_limpio(dest) -> dict:
    dest = Path(dest)
    _w(dest, "package.json", json.dumps({"name": "api-limpia", "version": "1.0.0", "main": "server.js",
                                         "dependencies": {"express": "4.19.2", "jsonwebtoken": "9.0.2", "cors": "2.8.5",
                                                          "helmet": "7.1.0", "express-rate-limit": "7.2.0"}}, indent=2))
    _w(dest, "package-lock.json", _lock_npm("api-limpia"))
    _w(dest, "server.js", '''// No usar eval(x) ni exec(`...${x}`): aqui todo va con parametros y listas de argumentos.
const express = require("express");
const helmet = require("helmet");
const rateLimit = require("express-rate-limit");
const { execFile } = require("child_process");
const jwt = require("jsonwebtoken");
const cors = require("cors");
const path = require("path");
const db = require("./db");

const app = express();
app.use(helmet());
app.use(express.json());
app.use(cors({ origin: "https://app.ejemplo.org", credentials: true }));
const limite = rateLimit({ windowMs: 60000, max: 5 });
const config = { debug: false };

app.get("/ping", (req, res) => {
  execFile("ping", ["-c", "1", String(req.query.host)], (e, out) => res.send(out));
});
app.get("/suma", (req, res) => {
  res.send(String(Number(req.query.a) + Number(req.query.b)));
});
app.get("/usuario", (req, res) => {
  db.query("SELECT * FROM usuarios WHERE id = $1", [req.query.id], (e, filas) => res.json(filas));
});
app.get("/descarga/:nombre", (req, res) => {
  const nombre = path.basename(req.params.nombre);
  res.sendFile(nombre, { root: "/srv/archivos" });
});
app.get("/ir", (req, res) => {
  res.redirect("/inicio");
});
app.post("/login", limite, (req, res) => {
  res.json({ token: jwt.sign({ u: req.body.usuario }, process.env.JWT_SECRET) });
});
app.get("/yo", (req, res) => {
  const datos = jwt.verify(req.headers.authorization, process.env.JWT_SECRET, { algorithms: ["HS256"] });
  res.json(datos);
});
app.post("/ajustes", (req, res) => {
  config.debug = Boolean(req.body.debug);
  res.json(config);
});
app.listen(3000);
''')
    _w(dest, "public/app.js", 'const nombre = new URLSearchParams(location.search).get("n");\n'
                              'document.getElementById("saludo").textContent = nombre;\n')
    return {}


# ----------------------------------------------------------------------------------- electron
def generar_electron_malo(dest) -> dict:
    dest = Path(dest)
    _w(dest, "package.json", json.dumps({"name": "escritorio-malo", "version": "1.0.0", "main": "main.js",
                                         "devDependencies": {"electron": "^31.0.0"}}, indent=2))
    _w(dest, "main.js", '''const { app, BrowserWindow, shell, ipcMain } = require("electron");

function crear() {
  const win = new BrowserWindow({
    webPreferences: { nodeIntegration: true, contextIsolation: false, sandbox: false, webSecurity: false },
  });
  win.loadFile("index.html");
}
ipcMain.on("abrir", (e, url) => {
  shell.openExternal(url);
});
app.whenReady().then(crear);
''')
    return {"ELECTRON_NODE_INTEGRATION": "BLOQUEA", "ELECTRON_CONTEXT_ISOLATION": "BLOQUEA", "ELECTRON_SANDBOX_OFF": "AVISA",
            "ELECTRON_WEBSECURITY_OFF": "BLOQUEA", "ELECTRON_OPEN_EXTERNAL": "AVISA", "NODE_LOCKFILE_FALTA": "AVISA"}


def generar_electron_limpio(dest) -> dict:
    dest = Path(dest)
    _w(dest, "package.json", json.dumps({"name": "escritorio-limpio", "version": "1.0.0", "main": "main.js",
                                         "devDependencies": {"electron": "31.0.0"}}, indent=2))
    _w(dest, "package-lock.json", _lock_npm("escritorio-limpio"))
    _w(dest, "main.js", '''const { app, BrowserWindow, shell, ipcMain } = require("electron");
const path = require("path");

function crear() {
  const win = new BrowserWindow({
    webPreferences: { preload: path.join(__dirname, "preload.js"), contextIsolation: true, sandbox: true, nodeIntegration: false },
  });
  win.loadFile("index.html");
}
ipcMain.on("abrir", (e, url) => {
  const u = new URL(url);
  if (u.protocol === "https:") shell.openExternal(u.href);
});
app.whenReady().then(crear);
''')
    return {}


# ----------------------------------------------------------------------------------- expo
def generar_expo_malo(dest) -> dict:
    dest = Path(dest)
    _w(dest, "package.json", json.dumps({"name": "movil-malo", "version": "1.0.0", "main": "App.js",
                                         "dependencies": {"expo": "~51.0.0", "react-native": "0.74.0", "react": "18.2.0"}}, indent=2))
    _w(dest, "app.json", json.dumps({"expo": {"name": "App", "slug": "app", "extra": {"apiSecret": falso("expo")}}}, indent=2))
    _w(dest, ".env", f"EXPO_PUBLIC_API_SECRET={falso('env')}\nEXPO_PUBLIC_API_URL=https://api.ejemplo.org\n")
    _w(dest, "App.js", f'''import React from "react";
const apiKey = "{falso("app")}";
export default function App({{ route }}) {{
  const resultado = eval(route.params.codigo);
  const t = process.env.EXPO_PUBLIC_API_TOKEN;
  return null;
}}
''')
    return {"EXPO_SECRETO_PUBLICO": "BLOQUEA", "NODE_SECRETO_HARDCODEADO": "BLOQUEA", "NODE_LOCKFILE_FALTA": "AVISA", "NODE_EVAL_DINAMICO": "BLOQUEA"}


def generar_expo_limpio(dest) -> dict:
    dest = Path(dest)
    _w(dest, "package.json", json.dumps({"name": "movil-limpio", "version": "1.0.0", "main": "App.js",
                                         "dependencies": {"expo": "51.0.0", "react-native": "0.74.0", "react": "18.2.0",
                                                          "expo-secure-store": "13.0.0"}}, indent=2))
    _w(dest, "package-lock.json", _lock_npm("movil-limpio"))
    _w(dest, "app.json", json.dumps({"expo": {"name": "App", "slug": "app", "extra": {"apiUrl": "https://api.ejemplo.org",
                                                                                    "eas": {"projectId": "00000000-0000-0000-0000-000000000000"}}}}, indent=2))
    _w(dest, ".env", "EXPO_PUBLIC_API_URL=https://api.ejemplo.org\n")
    _w(dest, ".env.example", "EXPO_PUBLIC_API_URL=\n")
    _w(dest, "App.js", '''import React from "react";
import * as SecureStore from "expo-secure-store";
export default function App() {
  const url = process.env.EXPO_PUBLIC_API_URL;
  SecureStore.getItemAsync("sesion");
  return null;
}
''')
    return {}


# ----------------------------------------------------------------------------------- flet / python de escritorio
def generar_flet_malo(dest) -> dict:
    dest = Path(dest)
    _w(dest, "requirements.txt", "flet\nrequests\n")
    _w(dest, "main.py", f'''import hashlib
import pickle
import sqlite3
import subprocess
import tempfile

import flet as ft
import requests

API_KEY = "{falso("flet")}"


def main(page: ft.Page):
    entrada = ft.TextField()
    ruta = ft.TextField()
    url_usuario = ft.TextField()
    clave = ft.TextField(password=True)
    cur = sqlite3.connect("clientes.db").cursor()

    def abrir(e):
        page.launch_url(url_usuario.value)

    def listar(e):
        subprocess.run(f"dir {{ruta.value}}", shell=True)

    def calcular(e):
        entrada.value = str(eval(entrada.value))

    def cargar(e):
        return pickle.loads(bytes.fromhex(entrada.value))

    def buscar(e):
        cur.execute(f"SELECT * FROM clientes WHERE nombre = '{{entrada.value}}'")

    def bajar(e):
        requests.get(url_usuario.value, verify=False)

    def guardar(e):
        return hashlib.md5(clave.value.encode()).hexdigest()

    tmp = tempfile.mktemp()
    with open("datos.json") as f:
        entrada.value = f.read()
    page.add(entrada, ruta, url_usuario, clave)


ft.app(target=main, view=ft.AppView.WEB_BROWSER)
''')
    _w(dest, "app.spec", "a = Analysis(['main.py'], datas=[('.env', '.'), ('assets', 'assets')])\n")
    return {"PY_SUBPROCESS_SHELL": "BLOQUEA", "PY_EVAL_EXEC": "BLOQUEA", "PY_PICKLE_INSEGURO": "BLOQUEA", "PY_SQL_CONCATENADO": "BLOQUEA",
            "PY_TLS_DESACTIVADO": "BLOQUEA", "PY_SECRETO_HARDCODEADO": "BLOQUEA", "PY_RUTA_RELATIVA_CWD": "NOTA", "PY_TEMP_INSEGURO": "AVISA",
            "PY_HASH_DEBIL": "AVISA", "FLET_LAUNCH_URL_VARIABLE": "AVISA", "FLET_WEB_SIN_AUTH": "AVISA", "PYINSTALLER_DATOS_SENSIBLES": "BLOQUEA",
            "PY_REQUESTS_SIN_TIMEOUT": "AVISA", "LOCKFILE_FALTA": "AVISA"}


def generar_flet_limpio(dest) -> dict:
    dest = Path(dest)
    _w(dest, "requirements.txt", "flet==0.28.3\nrequests==2.32.3\n")
    _w(dest, "main.py", '''"""App de escritorio limpia. No usar eval(x) ni subprocess con shell=True."""
import hashlib
import json
import os
import sqlite3
import subprocess
import tempfile
from pathlib import Path

import flet as ft
import requests

API_KEY = os.environ.get("API_KEY", "")


def ruta_datos() -> Path:
    return Path(os.environ.get("APPDATA", str(Path.home()))) / "mi_app" / "datos.json"


def main(page: ft.Page):
    entrada = ft.TextField()
    ruta = ft.TextField()
    clave = ft.TextField(password=True)
    cur = sqlite3.connect(str(ruta_datos().with_suffix(".db"))).cursor()

    def abrir(e):
        page.launch_url("https://ayuda.ejemplo.org")

    def listar(e):
        subprocess.run(["dir", ruta.value], check=False)

    def cargar(e):
        return json.loads(entrada.value)

    def buscar(e):
        cur.execute("SELECT * FROM clientes WHERE nombre = ?", (entrada.value,))

    def bajar(e):
        requests.get("https://api.ejemplo.org/datos", timeout=10)

    def guardar(e):
        return hashlib.pbkdf2_hmac("sha256", clave.value.encode(), b"sal-por-usuario", 200_000).hex()

    fd, tmp = tempfile.mkstemp()
    os.close(fd)
    with open(ruta_datos()) as f:
        entrada.value = f.read()
    page.add(entrada, ruta, clave)


ft.app(target=main)
''')
    _w(dest, "app.spec", "a = Analysis(['main.py'], datas=[('assets', 'assets')])\n")
    return {}


# ----------------------------------------------------------------------------------- go
def generar_go_malo(dest) -> dict:
    dest = Path(dest)
    _w(dest, "go.mod", "module ejemplo.org/app\n\ngo 1.22\n\nrequire github.com/lib/pq v1.10.9\n")
    _w(dest, "main.go", '''package main

import (
	"crypto/tls"
	"database/sql"
	"fmt"
	"net/http"
	"os/exec"
)

func buscar(db *sql.DB, nombre string) {
	db.Query(fmt.Sprintf("SELECT * FROM usuarios WHERE nombre = '%s'", nombre))
}

func cliente() *http.Client {
	return &http.Client{Transport: &http.Transport{TLSClientConfig: &tls.Config{InsecureSkipVerify: true}}}
}

func ejecutar(cmd string) {
	exec.Command("sh", "-c", cmd).Run()
}

func main() {}
''')
    return {"GO_SQL_CONCATENADO": "BLOQUEA", "GO_TLS_INSEGURO": "BLOQUEA", "GO_EXEC_SHELL": "BLOQUEA", "LOCKFILE_FALTA": "NOTA"}


def generar_go_limpio(dest) -> dict:
    dest = Path(dest)
    _w(dest, "go.mod", "module ejemplo.org/app\n\ngo 1.22\n\nrequire github.com/lib/pq v1.10.9\n")
    _w(dest, "go.sum", "github.com/lib/pq v1.10.9 h1:" + "A" * 43 + "=\ngithub.com/lib/pq v1.10.9/go.mod h1:" + "B" * 43 + "=\n")
    _w(dest, "main.go", '''package main

import (
	"database/sql"
	"net/http"
	"os/exec"
)

// No usar InsecureSkipVerify ni exec.Command("sh", "-c", x).
func buscar(db *sql.DB, nombre string) {
	db.Query("SELECT * FROM usuarios WHERE nombre = $1", nombre)
}

func cliente() *http.Client {
	return &http.Client{}
}

func ejecutar(dir string) {
	exec.Command("ls", "-l", dir).Run()
}

func main() {}
''')
    return {}


# ----------------------------------------------------------------------------------- rust
def generar_rust_malo(dest) -> dict:
    dest = Path(dest)
    _w(dest, "Cargo.toml", '[package]\nname = "app"\nversion = "0.1.0"\nedition = "2021"\n\n[dependencies]\nreqwest = "0.12"\n')
    _w(dest, "src/main.rs", '''use std::process::Command;

fn cliente() -> reqwest::Client {
    reqwest::Client::builder().danger_accept_invalid_certs(true).build().unwrap()
}

fn ejecutar(cmd: &str) {
    Command::new("sh").arg("-c").arg(cmd).status().unwrap();
}

fn leer(p: *const u8) -> u8 {
    unsafe { *p }
}

fn main() {}
''')
    return {"RUST_UNSAFE": "NOTA", "RUST_TLS_INSEGURO": "BLOQUEA", "RUST_EXEC_SHELL": "BLOQUEA", "LOCKFILE_FALTA": "NOTA"}


def generar_rust_limpio(dest) -> dict:
    dest = Path(dest)
    _w(dest, "Cargo.toml", '[package]\nname = "app"\nversion = "0.1.0"\nedition = "2021"\n\n[dependencies]\nreqwest = "0.12"\n')
    _w(dest, "Cargo.lock", '# This file is automatically @generated by Cargo.\nversion = 3\n\n[[package]]\nname = "app"\nversion = "0.1.0"\n')
    _w(dest, "src/main.rs", '''use std::process::Command;

fn cliente() -> reqwest::Client {
    reqwest::Client::new()
}

fn ejecutar(dir: &str) {
    Command::new("ls").arg(dir).status().unwrap();
}

fn main() {}
''')
    return {}


# ----------------------------------------------------------------------------------- java
_POM = ('<project xmlns="http://maven.apache.org/POM/4.0.0">\n  <modelVersion>4.0.0</modelVersion>\n'
        '  <groupId>ej</groupId><artifactId>app</artifactId><version>1.0</version>\n</project>\n')


def generar_java_malo(dest) -> dict:
    dest = Path(dest)
    _w(dest, "pom.xml", _POM)
    _w(dest, "src/main/java/ej/App.java", '''package ej;

import java.io.InputStream;
import java.io.ObjectInputStream;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.Statement;

public class App {
    static ResultSet buscar(Connection c, String nombre) throws Exception {
        Statement st = c.createStatement();
        return st.executeQuery("SELECT * FROM usuarios WHERE nombre = '" + nombre + "'");
    }

    static Object leer(InputStream in) throws Exception {
        return new ObjectInputStream(in).readObject();
    }

    static void ejecutar(String cmd) throws Exception {
        Runtime.getRuntime().exec(cmd);
    }
}
''')
    return {"JAVA_SQL_CONCATENADO": "BLOQUEA", "JAVA_DESERIALIZACION": "AVISA", "JAVA_EXEC": "BLOQUEA"}


def generar_java_limpio(dest) -> dict:
    dest = Path(dest)
    _w(dest, "pom.xml", _POM)
    _w(dest, "src/main/java/ej/App.java", '''package ej;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;

public class App {
    static ResultSet buscar(Connection c, String nombre) throws Exception {
        PreparedStatement ps = c.prepareStatement("SELECT * FROM usuarios WHERE nombre = ?");
        ps.setString(1, nombre);
        return ps.executeQuery();
    }

    static void ejecutar(String dir) throws Exception {
        new ProcessBuilder("ls", dir).start();
    }
}
''')
    return {}


# ----------------------------------------------------------------------------------- dotnet
_CSPROJ = ('<Project Sdk="Microsoft.NET.Sdk">\n  <PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net8.0</TargetFramework></PropertyGroup>\n'
           '  <ItemGroup><PackageReference Include="Microsoft.Data.SqlClient" Version="5.2.2" /></ItemGroup>\n</Project>\n')


def generar_dotnet_malo(dest) -> dict:
    dest = Path(dest)
    _w(dest, "App.csproj", _CSPROJ)
    _w(dest, "Program.cs", '''using System.IO;
using System.Net;
using System.Runtime.Serialization.Formatters.Binary;
using Microsoft.Data.SqlClient;

class Program
{
    static void Buscar(SqlConnection c, string nombre)
    {
        var cmd = new SqlCommand("SELECT * FROM Usuarios WHERE Nombre = '" + nombre + "'", c);
    }

    static object Leer(Stream s)
    {
        return new BinaryFormatter().Deserialize(s);
    }

    static void Tls()
    {
        ServicePointManager.ServerCertificateValidationCallback += (a, b, c, d) => true;
    }

    static void Main() { }
}
''')
    return {"CS_SQL_CONCATENADO": "BLOQUEA", "CS_BINARYFORMATTER": "BLOQUEA", "CS_TLS_INSEGURO": "BLOQUEA", "LOCKFILE_FALTA": "NOTA"}


def generar_dotnet_limpio(dest) -> dict:
    dest = Path(dest)
    _w(dest, "App.csproj", _CSPROJ)
    _w(dest, "packages.lock.json", json.dumps({"version": 1, "dependencies": {"net8.0": {}}}, indent=2))
    _w(dest, "Program.cs", '''using System.Data;
using System.IO;
using System.Text.Json;
using Microsoft.Data.SqlClient;

class Program
{
    static void Buscar(SqlConnection c, string nombre)
    {
        var cmd = new SqlCommand("SELECT * FROM Usuarios WHERE Nombre = @n", c);
        cmd.Parameters.Add("@n", SqlDbType.NVarChar).Value = nombre;
    }

    static object Leer(Stream s)
    {
        return JsonSerializer.Deserialize<object>(s);
    }

    static void Main() { }
}
''')
    return {}


# ----------------------------------------------------------------------------------- android
_GRADLE = "plugins {\n    id 'com.android.application'\n}\nandroid {\n    namespace 'ej.app'\n    compileSdk 34\n}\n"


def generar_android_malo(dest) -> dict:
    dest = Path(dest)
    _w(dest, "build.gradle", _GRADLE)
    _w(dest, "app/src/main/AndroidManifest.xml", '''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="ej.app">
    <application android:allowBackup="true" android:debuggable="true" android:usesCleartextTraffic="true" android:label="App">
        <activity android:name=".MainActivity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
        <activity android:name=".CompartirActivity" android:exported="true" />
    </application>
</manifest>
''')
    _w(dest, "app/src/main/java/ej/app/MainActivity.java", '''package ej.app;

import android.app.Activity;
import android.webkit.WebView;

public class MainActivity extends Activity {
    void preparar(WebView webView) {
        webView.getSettings().setJavaScriptEnabled(true);
        webView.addJavascriptInterface(new Object(), "puente");
    }
}
''')
    return {"ANDROID_DEBUGGABLE": "BLOQUEA", "ANDROID_ALLOW_BACKUP": "AVISA", "ANDROID_CLEARTEXT": "AVISA",
            "ANDROID_EXPORTED_SIN_PERMISO": "AVISA", "ANDROID_WEBVIEW_JS_INTERFACE": "AVISA"}


def generar_android_limpio(dest) -> dict:
    dest = Path(dest)
    _w(dest, "build.gradle", _GRADLE)
    _w(dest, "app/src/main/AndroidManifest.xml", '''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android" package="ej.app">
    <!-- android:debuggable="true" android:allowBackup="true" solo en comentario -->
    <application android:allowBackup="false" android:usesCleartextTraffic="false" android:label="App">
        <activity android:name=".MainActivity" android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
        <activity android:name=".CompartirActivity" android:exported="true" android:permission="ej.app.PERMISO_INTERNO" />
        <service android:name=".Servicio" android:exported="false" />
    </application>
</manifest>
''')
    _w(dest, "app/src/main/java/ej/app/MainActivity.java", '''package ej.app;

import android.app.Activity;
import android.webkit.WebView;

public class MainActivity extends Activity {
    void preparar(WebView webView) {
        webView.getSettings().setJavaScriptEnabled(false);
    }
}
''')
    return {}


def generar_con_secreto_falso(dest) -> None:
    """Archivo de configuracion con una clave FALSA con forma de clave de AWS (armada por concatenacion) para gitleaks."""
    clave = "AKIA" + "FALSOEJEMPLO" + "2345"
    _w(Path(dest), "config/credenciales.ini", f"[default]\naws_access_key_id = {clave}\naws_secret_access_key = {falso('aws')}\n")


TRAMPAS = {
    "node": (generar_node_malo, generar_node_limpio),
    "electron": (generar_electron_malo, generar_electron_limpio),
    "expo": (generar_expo_malo, generar_expo_limpio),
    "flet": (generar_flet_malo, generar_flet_limpio),
    "go": (generar_go_malo, generar_go_limpio),
    "rust": (generar_rust_malo, generar_rust_limpio),
    "java": (generar_java_malo, generar_java_limpio),
    "dotnet": (generar_dotnet_malo, generar_dotnet_limpio),
    "android": (generar_android_malo, generar_android_limpio),
}

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Uso: python generar_trampas.py <carpeta_destino>")
        sys.exit(2)
    base = Path(sys.argv[1])
    for nombre, (malo, limpio) in TRAMPAS.items():
        malo(base / f"{nombre}_malo")
        limpio(base / f"{nombre}_limpio")
    print(f"Trampas generadas en {base}")
