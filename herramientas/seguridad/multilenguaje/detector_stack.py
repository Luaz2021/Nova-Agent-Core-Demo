"""detector_stack.py - detecta los stacks de un proyecto por sus archivos (solo libreria estandar).

Uso:  python detector_stack.py <carpeta> [--json]
API:  detectar(carpeta, archivos=None) -> {"carpeta", "stacks": [...], "evidencias": {stack: [pruebas]}}
Ignora node_modules, vendor, .git, target, bin, obj, build, dist, .venv, venv, __pycache__ (ver comun.IGNORAR_DIRS).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import comun  # noqa: E402

ORDEN = ["node", "typescript", "electron", "tauri", "expo", "react-native", "python", "flet", "pyinstaller", "php", "laravel",
         "go", "rust", "java-maven", "java-gradle", "java", "kotlin", "dotnet", "android", "docker"]
MAX_EVID = 6


def _json(ruta: Path) -> dict:
    try:
        d = json.loads(ruta.read_text(encoding="utf-8", errors="ignore"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def detectar(carpeta, archivos: list[str] | None = None) -> dict:
    base = Path(carpeta).resolve()
    archivos = archivos if archivos is not None else comun.listar(base)
    ev: dict[str, list[str]] = {}

    def marca(stack: str, prueba: str):
        lst = ev.setdefault(stack, [])
        if prueba not in lst and len(lst) < MAX_EVID:
            lst.append(prueba)

    for rel in archivos:
        nombre = rel.rsplit("/", 1)[-1]
        bajo = nombre.lower()
        ext = Path(bajo).suffix
        if bajo == "package.json":
            marca("node", rel)
            d = _json(base / rel)
            deps = {}
            for k in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                if isinstance(d.get(k), dict):
                    deps.update(d[k])
            if "electron" in deps:
                marca("electron", f"{rel}: dependencia electron")
            if "expo" in deps:
                marca("expo", f"{rel}: dependencia expo")
            if "react-native" in deps:
                marca("react-native", f"{rel}: dependencia react-native")
            if any(k.startswith("@tauri-apps/") for k in deps):
                marca("tauri", f"{rel}: dependencia @tauri-apps")
            if "typescript" in deps:
                marca("typescript", f"{rel}: dependencia typescript")
        elif re.fullmatch(r"tsconfig(\..+)?\.json", bajo):
            marca("typescript", rel)
        elif ext in (".ts", ".tsx") and not bajo.endswith(".d.ts"):
            marca("typescript", rel)
        elif bajo in ("tauri.conf.json", "tauri.conf.json5") or bajo == "tauri.conf":
            marca("tauri", rel)
        elif bajo in ("app.json", "app.config.json"):
            if isinstance(_json(base / rel).get("expo"), dict):
                marca("expo", f"{rel}: clave expo")
        elif bajo in ("app.config.js", "app.config.ts"):
            if "expo" in (base / rel).read_text(encoding="utf-8", errors="ignore")[:4000].lower():
                marca("expo", rel)
        elif re.fullmatch(r"requirements.*\.txt", bajo) or bajo in ("pyproject.toml", "setup.py", "pipfile", "poetry.lock", "setup.cfg"):
            marca("python", rel)
            txt = (base / rel).read_text(encoding="utf-8", errors="ignore").lower()
            if re.search(r"(?m)^\s*[\"']?flet\b", txt) or "flet" in re.findall(r"[\w.-]+", txt):
                marca("flet", f"{rel}: dependencia flet")
            if "pyinstaller" in txt:
                marca("pyinstaller", f"{rel}: dependencia pyinstaller")
        elif ext == ".py":
            marca("python", rel)
            try:
                if (base / rel).stat().st_size < 300_000:
                    cab = "\n".join((base / rel).read_text(encoding="utf-8", errors="ignore").splitlines()[:400])
                    if re.search(r"(?m)^\s*(?:import|from)\s+flet\b", cab):
                        marca("flet", f"{rel}: import flet")
            except OSError:
                pass
        elif ext == ".spec":
            if "Analysis(" in (base / rel).read_text(encoding="utf-8", errors="ignore"):
                marca("pyinstaller", rel)
        elif bajo == "composer.json":
            marca("php", rel)
            txt = (base / rel).read_text(encoding="utf-8", errors="ignore")
            if "laravel/framework" in txt:
                marca("laravel", f"{rel}: laravel/framework")
        elif ext == ".php":
            marca("php", rel)
        elif bajo == "go.mod":
            marca("go", rel)
        elif ext == ".go":
            marca("go", rel)
        elif bajo == "cargo.toml":
            marca("rust", rel)
        elif ext == ".rs":
            marca("rust", rel)
        elif bajo == "pom.xml":
            marca("java-maven", rel)
        elif bajo in ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts"):
            marca("java-gradle", rel)
            txt = (base / rel).read_text(encoding="utf-8", errors="ignore")
            if "kotlin" in txt.lower():
                marca("kotlin", f"{rel}: plugin kotlin")
        elif ext in (".kt", ".kts") and not bajo.endswith(".gradle.kts"):
            marca("kotlin", rel)
        elif ext == ".java":
            marca("java", rel)
        elif ext in (".csproj", ".sln", ".fsproj", ".vbproj"):
            marca("dotnet", rel)
        elif ext == ".cs":
            marca("dotnet", rel)
        elif bajo == "androidmanifest.xml":
            marca("android", rel)
        elif bajo == "dockerfile" or bajo.startswith("dockerfile.") or ext == ".dockerfile":
            marca("docker", rel)

    # "java" suelto solo si no hay Maven ni Gradle
    if "java" in ev and ("java-maven" in ev or "java-gradle" in ev):
        del ev["java"]
    # Electron/Tauri/Expo/React Native son node aunque falte el package.json en la raiz
    if any(s in ev for s in ("electron", "expo", "react-native", "typescript")) and "node" not in ev and \
            any(a.endswith(".js") or a.endswith(".ts") or a.endswith(".tsx") for a in archivos):
        marca("node", "codigo JS/TS")
    stacks = [s for s in ORDEN if s in ev]
    return {"carpeta": str(base), "stacks": stacks, "evidencias": {s: ev[s] for s in stacks}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Detecta el stack de un proyecto.")
    ap.add_argument("carpeta")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if not Path(a.carpeta).is_dir():
        print("Indica una carpeta existente.")
        return 2
    r = detectar(a.carpeta)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print("Stack: " + (", ".join(r["stacks"]) or "ninguno detectado"))
        for s, e in r["evidencias"].items():
            print(f"  {s}: " + "; ".join(e))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
