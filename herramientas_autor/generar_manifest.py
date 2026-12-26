"""
Genera manifest_master.json (lo que leen los instaladores y "Nova, busca actualizaciones").
Solo lo usa el autor, con los archivos nuevos ya anadidos a git (git add), antes de publicar:

    python herramientas_autor/generar_manifest.py --version 4.0       genera el manifiesto
    python herramientas_autor/generar_manifest.py --comprobar         dice si el que hay esta al dia (no escribe)

Sale lo mismo en Windows, macOS y Linux:
  - La lista de archivos y el permiso de ejecucion salen de git, no del disco (Windows no guarda ese permiso, y un
    archivo que no esta en git no lo sirve GitHub).
  - La huella (SHA-256) se calcula con saltos de linea LF y el orden es el de los bytes del nombre.
  - Falla si dos archivos solo se diferencian en mayusculas o si un nombre no vale en Windows o macOS.

Partes del manifiesto:
  Components   lo UNICO que entiende el actualizador de la 2.x y la 3.x. Lleva el actualizador nuevo (el viejo se renueva
               a si mismo y se relanza) y un puente que le hace guardar en su copia el manifiesto que tenia. NO anadir
               nada mas ahi: el actualizador viejo pisa sin preguntar todo lo que ve en esa lista.
  Archivos     todo Nova, con su destino en ~/.gemini. Lo lee el actualizador nuevo.
  Previas      huellas de versiones anteriores de ese archivo: asi se sabe que el usuario no lo ha retocado.
  Retirados    lo que Nova trajo alguna vez y ya no trae.

El historial (herramientas_autor/huellas_publicadas.json) se completa solo con el manifiesto anterior al generar el nuevo.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
MANIFIESTO = RAIZ / "manifest_master.json"
HISTORIAL = RAIZ / "herramientas_autor" / "huellas_publicadas.json"
PUENTE = "adapters/puente/manifiesto_puente.json"
ACTUALIZADOR = "scripts/actualizar_nova.py"

# Carpeta del repo -> donde se instala dentro de ~/.gemini. Una carpeta nueva se anade AQUI (si no, el generador para)
DESTINOS = {
    "scripts": "antigravity/scripts",
    "memory_templates": "antigravity/memory",
    "nova_core": "nova_core",
    "herramientas": "antigravity/herramientas",
    "clonador": "antigravity/clonador",
    "automatizaciones": "antigravity/automatizaciones",
    "almacen": "antigravity/almacen",
    "agents": "config/agents",
    "skills": "config/skills",
    "GEMINI.md": "config/GEMINI.md",
    "AYUDA.md": "config/AYUDA.md",
}
# Lo que esta en el repo pero no se instala
SOLO_REPO = {
    "adapters", "herramientas_autor", "pruebas", "docs", ".github", ".gitattributes", ".gitignore", ".guardianignore",
    ".env.example", "mcp_config.example.json", "manifest_master.json", "instalar_nova.bat", "instalar_nova.sh",
    "README.md", "CONTRIBUTING.md", "DONDE_PUBLICAR_NOVA_AGENT.md", "ESTRUCTURA_NOVA.txt", "LICENCIA_VOCES.md",
    "LICENSE", "NOTICE", "CHANGELOG.md", "SECURITY.md",
}
EXCLUIR_PARTES = {"__pycache__", "medios_cache", "node_modules", ".DS_Store", ".ruff_cache", ".pytest_cache", ".mypy_cache"}
EXCLUIR_NOMBRES = {"perfil_usuario.json", "memoria_disenos.json", "desktop.ini", "Thumbs.db"}
RE_TEST = re.compile(r"^(nova_core|scripts)/(.*/)?(test_[^/]*|conftest)\.py$")  # al usuario no le sirven
RE_PRIVADO = re.compile(r"(^|/)(secrets?[^/]*\.(json|env)|[^/]*\.(env|clave|pem|key))$", re.I)
# El usuario los va cambiando: si los ha tocado, se queda siempre con los suyos
CONSERVAR = {
    "nova_core/nova_hooks_config.json",
    "herramientas/datos/estudio_web/casos.json",
    "herramientas/diseno/datos/banco_medios/indice.json",
    "clonador/motor/lote.txt",
    "clonador/motor/lote_repetir.txt",
    "clonador/motor/reintentar.txt",
    "clonador/motor/url.txt",
    "clonador/motor/fuentes_google_cache.json",
    "clonador/motor/fuentes_metricas_cache.json",
}
RE_MAL_NOMBRE = re.compile(r'[<>:"|?*\\\x00-\x1f]|[ .]$|^(con|prn|aux|nul|com\d|lpt\d)(\.|$)', re.I)


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(RAIZ), "-c", "core.quotepath=off", *args], capture_output=True, check=True).stdout


def con_lf(datos: bytes) -> bytes:
    return datos if b"\0" in datos[:8000] else datos.replace(b"\r\n", b"\n")


def huella(datos: bytes) -> str:
    """La misma cuenta que hace scripts/actualizar_nova.py."""
    return hashlib.sha256(con_lf(datos)).hexdigest().upper()


def destino_de(rel: str) -> str:
    cabeza, _, resto = rel.partition("/")
    base = DESTINOS[cabeza]
    if cabeza == "memory_templates":  # al lado de las notas del usuario, nunca encima
        resto = resto.replace(".template", "_oficial")
    return f"{base}/{resto}" if resto else base


def leer_historial() -> dict[str, list[str]]:
    try:
        return json.loads(HISTORIAL.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def huellas_de(manifiesto: dict) -> dict[str, str]:
    """{destino: huella corta} de un manifiesto de cualquier version."""
    salida = {a["Destino"]: a["SHA256"][:16] for a in manifiesto.get("Archivos") or []}
    if salida:
        return salida
    for c in manifiesto.get("Components") or []:
        dst, sha = str(c.get("TargetRelative") or "").replace("\\", "/"), c.get("SHA256")
        if c.get("Type") == "Skill":
            dst, sha = f"{dst}/SKILL.md", c.get("SkillSHA256") or sha
        elif c.get("Type") == "Template":
            dst = dst.replace(".template", "_oficial")
        if dst and sha:
            salida[dst] = sha.upper()[:16]
    return salida


def sumar_historial(historial: dict[str, list[str]], manifiesto: dict) -> None:
    for dst, h in huellas_de(manifiesto).items():
        if set(dst.split("/")) & EXCLUIR_PARTES or dst.rsplit("/", 1)[-1] in EXCLUIR_NOMBRES:
            continue
        historial[dst] = sorted({*historial.get(dst, []), h})


def listar() -> list[tuple[str, bool]]:
    """[(ruta en el repo, ejecutable)] de lo que se instala. Para si algo no esta clasificado."""
    problemas, salida, vistos = [], [], {}
    for linea in git("ls-files", "-s", "-z").decode("utf-8").split("\0"):
        if not linea:
            continue
        modo, rel = linea.split(" ", 1)[0], linea.split("\t", 1)[1]
        cabeza, partes = rel.split("/")[0], rel.split("/")
        if cabeza in SOLO_REPO:
            continue
        if cabeza not in DESTINOS:
            problemas.append(f"{cabeza}: no se sabe donde se instala (ponlo en DESTINOS o en SOLO_REPO)")
            continue
        if RE_TEST.match(rel) or set(partes) & EXCLUIR_PARTES or partes[-1] in EXCLUIR_NOMBRES or \
                (partes[-1].startswith(".") and partes[-1].endswith(".json")):
            continue
        if RE_PRIVADO.search(rel):
            problemas.append(f"{rel}: parece un archivo de claves")
        if any(RE_MAL_NOMBRE.search(p) for p in partes) or unicodedata.normalize("NFC", rel) != rel:
            problemas.append(f"{rel}: ese nombre no vale en los tres sistemas")
        if modo not in ("100644", "100755"):
            problemas.append(f"{rel}: es un enlace, y tiene que ser un archivo")
        if not (RAIZ / rel).is_file():
            problemas.append(f"{rel}: esta en git pero no en la carpeta")
        otro = vistos.setdefault(destino_de(rel).lower(), rel)
        if otro != rel:
            problemas.append(f"{rel} y {otro}: en Windows y macOS serian el mismo archivo")
        salida.append((rel, modo == "100755" or rel.endswith((".sh", ".command"))))
    if problemas:
        sys.exit("[ALTO] No se genera el manifiesto:\n" + "\n".join(f"  - {p}" for p in sorted(set(problemas))))
    return sorted(salida)


def generar(version: str, historial: dict[str, list[str]], fecha: str) -> dict:
    archivos = []
    for rel, ejecutable in listar():
        datos = (RAIZ / rel).read_bytes()
        a = {"Origen": rel, "Destino": destino_de(rel), "SHA256": huella(datos), "Bytes": len(con_lf(datos))}
        if ejecutable:
            a["Ejecutable"] = True
        if rel in CONSERVAR:
            a["Conservar"] = True
        previas = [h for h in historial.get(a["Destino"], []) if h != a["SHA256"][:16]]
        if previas:
            a["Previas"] = previas
        archivos.append(a)
    destinos = {a["Destino"] for a in archivos}

    def componente(tipo: str, rel: str, destino: str) -> dict:
        datos = (RAIZ / rel).read_bytes()
        return {"Id": rel, "Name": rel.rsplit("/", 1)[-1], "Type": tipo, "RelativePath": rel, "TargetRelative": destino,
                "SizeBytes": len(con_lf(datos)), "SHA256": huella(datos)}

    return {
        "Version": version, "Formato": 4, "Engine": "NovaManifestGuardian v4", "GeneratedAt": fecha,
        "TotalComponents": len(archivos),
        "Components": [componente("Script", ACTUALIZADOR, destino_de(ACTUALIZADOR)),
                       componente("File", PUENTE, "antigravity/manifest_master.json")],
        "Archivos": archivos,
        "Retirados": {d: h for d, h in sorted(historial.items()) if d not in destinos},
    }


def a_texto(m: dict) -> str:
    """Una linea por archivo: ocupa la mitad y los cambios se leen bien en git."""
    def compacto(x) -> str:
        return json.dumps(x, ensure_ascii=False)
    partes = []
    for k, v in m.items():
        if isinstance(v, list):
            v = "[\n" + ",\n".join(f"  {compacto(x)}" for x in v) + "\n ]"
        elif isinstance(v, dict):
            v = "{\n" + ",\n".join(f"  {compacto(a)}: {compacto(b)}" for a, b in v.items()) + "\n }" if v else "{}"
        else:
            v = compacto(v)
        partes.append(f" {compacto(k)}: {v}")
    return "{\n" + ",\n".join(partes) + "\n}\n"


def guardar(p: Path, texto: str) -> None:
    p.write_text(texto, encoding="utf-8", newline="\n")


def historial_desde_git() -> None:
    """Solo la primera vez: reune las huellas de todos los manifiestos publicados."""
    historial: dict[str, list[str]] = {}
    for c in git("log", "--format=%H", "--", MANIFIESTO.name).decode().split():
        try:
            sumar_historial(historial, json.loads(git("show", f"{c}:{MANIFIESTO.name}").decode("utf-8-sig")))
        except (subprocess.CalledProcessError, ValueError):
            continue  # versiones sin manifiesto o con otro formato
    guardar(HISTORIAL, a_texto(dict(sorted(historial.items()))) if historial else "{}\n")
    print(f"{HISTORIAL.name}: {len(historial)} archivos")


def main() -> int:
    ap = argparse.ArgumentParser(description="Genera o comprueba manifest_master.json")
    que = ap.add_mutually_exclusive_group(required=True)
    que.add_argument("--version", help="p. ej. 4.0")
    que.add_argument("--comprobar", action="store_true")
    que.add_argument("--historial-desde-git", action="store_true")
    args = ap.parse_args()
    if args.historial_desde_git:
        historial_desde_git()
        return 0
    try:
        anterior = json.loads(MANIFIESTO.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        anterior = {}
    historial = leer_historial()
    if args.comprobar:
        m = generar(anterior.get("Version", ""), historial, anterior.get("GeneratedAt", ""))
        if m == anterior:  # por contenido: el formateador del pre-commit puede cambiar los espacios
            print(f"[OK] El manifiesto v{m['Version']} esta al dia.")
            return 0
        antes, despues = huellas_de(anterior), huellas_de(m)
        distintos = sorted(d for d in {*antes, *despues} if antes.get(d) != despues.get(d))
        print(f"[ALTO] El manifiesto no corresponde a los archivos ({len(distintos)} distintos). Genera uno con --version.")
        print("\n".join(f"  - {d}" for d in distintos[:20]))
        return 1
    sumar_historial(historial, anterior)
    guardar(HISTORIAL, a_texto(dict(sorted(historial.items()))) if historial else "{}\n")
    m = generar(args.version, historial, time.strftime("%Y-%m-%d %H:%M:%S"))
    if {**m, "GeneratedAt": anterior.get("GeneratedAt")} == anterior:
        m = anterior  # nada ha cambiado: ni la fecha
    guardar(MANIFIESTO, a_texto(m))
    print(f"manifest_master.json v{args.version}: {m['TotalComponents']} archivos, "
          f"{sum(1 for a in m['Archivos'] if a.get('Previas'))} con versiones anteriores, {len(m['Retirados'])} retirados")
    return 0


if __name__ == "__main__":
    sys.exit(main())
