"""Detecta los proveedores cloud de un proyecto y dice su estado en el registro.

Uso:
    python proveedores.py detectar <carpeta> [--json]
    python proveedores.py listar

Codigos de salida de `detectar`: 0 = todo lo detectado esta en el registro; 1 = hay algun proveedor
DESCONOCIDO (investigar antes de tocar); 2 = uso incorrecto o registro ilegible.

No hay subcomando para aprobar: el estado "aprobado" lo cambia el usuario a mano en
proveedores.json (ver SKILL.md). Este script solo lee; nunca imprime el contenido de los archivos.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REGISTRO = AQUI / "proveedores.json"

# Archivos de configuracion (nombre en minusculas) -> id de proveedor.
ARCHIVOS = {
    "render.yaml": "render", "render.yml": "render",
    "vercel.json": "vercel", "netlify.toml": "netlify",
    "wrangler.toml": "cloudflare", "wrangler.json": "cloudflare", "wrangler.jsonc": "cloudflare",
    "fly.toml": "fly", "firebase.json": "firebase", ".firebaserc": "firebase",
    "railway.json": "railway", "railway.toml": "railway",
    "amplify.yml": "aws-amplify", "app.yaml": "gcp",
    "azure-pipelines.yml": "azure", "staticwebapp.config.json": "azure",
}
# Carpetas -> id.
CARPETAS = {"supabase": "supabase", ".vercel": "vercel", ".netlify": "netlify"}
# Solo pista (no cuentan como proveedor ni afectan al codigo de salida).
PISTAS = {
    "dockerfile": "Dockerfile: mirar donde se construye y se despliega la imagen",
    "procfile": "Procfile: suele indicar Heroku, Railway o Render",
    "serverless.yml": "Serverless Framework: suele ser AWS, mirar el campo provider",
}
# Paquetes de package.json (prefijo o nombre exacto) -> id.
PAQUETES = [
    ("@supabase/", "supabase"), ("firebase", "firebase"), ("wrangler", "cloudflare"), ("@cloudflare/", "cloudflare"),
    ("vercel", "vercel"), ("@vercel/", "vercel"), ("netlify-cli", "netlify"), ("@netlify/", "netlify"),
    ("aws-amplify", "aws-amplify"), ("@aws-amplify/", "aws-amplify"), ("aws-sdk", "aws"), ("@aws-sdk/", "aws"),
    ("@azure/", "azure"), ("@google-cloud/", "gcp"), ("@neondatabase/", "neon"), ("@planetscale/", "planetscale"),
]
# Dominios en codigo o config -> id. Los ids que no estan en el registro salen como DESCONOCIDO.
DOMINIOS = [
    (r"onrender\.com", "render"), (r"supabase\.(?:co|in|com)", "supabase"), (r"vercel\.app", "vercel"),
    (r"netlify\.app", "netlify"), (r"workers\.dev|pages\.dev", "cloudflare"), (r"fly\.dev", "fly"),
    (r"firebaseapp\.com|firebaseio\.com|web\.app|firebasestorage\.app", "firebase"),
    (r"amplifyapp\.com", "aws-amplify"), (r"amazonaws\.com|cloudfront\.net", "aws"),
    (r"azurewebsites\.net|azurestaticapps\.net|blob\.core\.windows\.net|database\.windows\.net", "azure"),
    (r"run\.app|appspot\.com|cloudfunctions\.net", "gcp"), (r"railway\.app", "railway"),
    (r"herokuapp\.com", "heroku"), (r"neon\.tech", "neon"), (r"psdb\.cloud", "planetscale"),
    (r"digitaloceanspaces\.com|ondigitalocean\.app", "digitalocean"), (r"linodeobjects\.com", "linode"),
    # No investigados todavia: salen como DESCONOCIDO.
    (r"koyeb\.app", "koyeb"), (r"mongodb\.net", "mongodb-atlas"), (r"deno\.dev", "deno-deploy"),
    (r"github\.io", "github-pages"), (r"gitlab\.io", "gitlab-pages"), (r"pythonanywhere\.com", "pythonanywhere"),
    (r"upstash\.io", "upstash"), (r"turso\.io", "turso"), (r"appwrite\.io", "appwrite"),
    (r"scw\.cloud", "scaleway"), (r"aivencloud\.com", "aiven"), (r"cockroachlabs\.cloud", "cockroach"),
]
URL_RE = re.compile(r"(?<![\w.-])(?:[\w-]+\.)+(" + "|".join(f"(?P<g{i}>{p})" for i, (p, _) in enumerate(DOMINIOS)) + r")(?![\w-])", re.I)

EXTENSIONES = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".json", ".yaml", ".yml", ".toml", ".env",
               ".example", ".php", ".go", ".rs", ".java", ".kt", ".cs", ".html", ".vue", ".svelte", ".ini", ".cfg", ".txt", ""}
IGNORAR = {"node_modules", ".git", "dist", "build", "venv", ".venv", "__pycache__", ".next", ".nuxt", "target", "vendor", ".cache"}
MAX_BYTES = 1_000_000
MAX_ARCHIVOS = 8000


def cargar_registro(ruta: Path = REGISTRO) -> dict:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    return {p["id"]: p for p in datos["proveedores"]}


def _paquetes_de(ruta: Path) -> set[str]:
    try:
        datos = json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return set()
    ids = set()
    nombres = []
    for clave in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        d = datos.get(clave) if isinstance(datos, dict) else None
        if isinstance(d, dict):
            nombres += list(d)
    for n in nombres:
        for prefijo, pid in PAQUETES:
            if n == prefijo or (prefijo.endswith("/") and n.startswith(prefijo)):
                ids.add(pid)
    return ids


def _indice_dominio(m: re.Match) -> str | None:
    for i, (_, pid) in enumerate(DOMINIOS):
        if m.group(f"g{i}"):
            return pid
    return None


def detectar(carpeta: Path) -> tuple[dict[str, list[str]], list[str]]:
    """Devuelve ({id: [evidencias]}, [pistas]). Evidencia = ruta relativa y motivo, sin contenido."""
    carpeta = Path(carpeta)
    hallazgos: dict[str, list[str]] = {}
    pistas: list[str] = []

    def anotar(pid: str, texto: str):
        ev = hallazgos.setdefault(pid, [])
        if texto not in ev and len(ev) < 5:
            ev.append(texto)

    contador = 0
    for raiz, dirs, archivos in os.walk(carpeta):
        dirs[:] = [d for d in dirs if d not in IGNORAR]
        rel_raiz = os.path.relpath(raiz, carpeta)
        for d in dirs:
            if d.lower() in CARPETAS:
                anotar(CARPETAS[d.lower()], os.path.normpath(os.path.join(rel_raiz, d)) + "/")
        for nombre in archivos:
            contador += 1
            if contador > MAX_ARCHIVOS:
                break
            bajo = nombre.lower()
            ruta = Path(raiz) / nombre
            rel = os.path.normpath(os.path.join(rel_raiz, nombre))
            if bajo in ARCHIVOS:
                anotar(ARCHIVOS[bajo], rel)
            if bajo in PISTAS and PISTAS[bajo] not in pistas:
                pistas.append(PISTAS[bajo])
            if bajo == "package.json":
                for pid in _paquetes_de(ruta):
                    anotar(pid, rel + " (dependencia)")
            if Path(nombre).suffix.lower() in EXTENSIONES and bajo != "package-lock.json":
                try:
                    if ruta.stat().st_size > MAX_BYTES:
                        continue
                    texto = ruta.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                for m in URL_RE.finditer(texto):
                    pid = _indice_dominio(m)
                    if pid:
                        anotar(pid, rel + " (URL)")
    return hallazgos, pistas


def informe(carpeta: Path, registro: dict) -> tuple[list[str], int]:
    hallazgos, pistas = detectar(carpeta)
    lineas = []
    desconocidos = 0
    for pid in sorted(hallazgos):
        donde = "; ".join(hallazgos[pid])
        p = registro.get(pid)
        if p is None:
            desconocidos += 1
            lineas.append(f"DESCONOCIDO: investigar antes de tocar -> {pid} ({donde})")
        elif p["estado"] == "aprobado":
            lineas.append(f"APROBADO: {pid} ({p['nombre']}) -> {donde}")
        else:
            lineas.append(f"INVESTIGADO (sin aprobar por el usuario): {pid} ({p['nombre']}) -> {donde}")
    for t in pistas:
        lineas.append(f"PISTA: {t}")
    if not hallazgos:
        lineas.append("Sin proveedores cloud detectados.")
    return lineas, desconocidos


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Proveedores cloud de un proyecto frente al registro.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("detectar", help="detecta los proveedores de una carpeta de proyecto")
    d.add_argument("carpeta")
    d.add_argument("--json", action="store_true")
    sub.add_parser("listar", help="lista el registro")
    a = ap.parse_args(argv)
    try:
        registro = cargar_registro()
    except Exception as e:  # registro roto: no seguir a ciegas
        print(f"No se pudo leer el registro {REGISTRO}: {e}")
        return 2
    if a.cmd == "listar":
        for pid, p in registro.items():
            print(f"{p['estado']:<11} {pid:<18} {p['nombre']}")
        return 0
    carpeta = Path(a.carpeta)
    if not carpeta.is_dir():
        print("Indica una carpeta de proyecto existente.")
        return 2
    lineas, desconocidos = informe(carpeta, registro)
    if a.json:
        hallazgos, pistas = detectar(carpeta)
        print(json.dumps({"proveedores": {k: {"en_registro": k in registro, "estado": registro.get(k, {}).get("estado"),
                                              "donde": v} for k, v in hallazgos.items()},
                          "pistas": pistas, "desconocidos": desconocidos}, ensure_ascii=False, indent=2))
    else:
        print("\n".join(lineas))
    return 1 if desconocidos else 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
