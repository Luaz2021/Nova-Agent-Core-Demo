"""Orden de la carpeta de Nova y ficha de este equipo. El Doctor llama a revisar(); a mano:

    python nova_estructura.py             que hay fuera de sitio, rutas de otro equipo escritas en el codigo y ficha del equipo
    python nova_estructura.py --ordenar   aparta lo que esta fuera de sitio a antigravity/backups/sueltos_<fecha> (nunca borra)

Lo tuyo que quieras dejar donde esta: apuntalo en antigravity/memory/estructura_mia.json, p. ej. {"niveles": {".": ["mi_carpeta"]}}
"""
from __future__ import annotations

import datetime
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import nova_comun  # noqa: E402
import nova_rutas  # noqa: E402

MAPA = SCRIPTS / "nova_estructura.json"
CODIGO = {".py", ".ps1", ".json", ".bat", ".cmd", ".vbs", ".js", ".mjs", ".toml", ".yml", ".yaml", ".sh"}
ZONAS = ("antigravity/scripts", "antigravity/herramientas", "nova_core", "config/skills", "antigravity/almacen", "antigravity/automatizaciones")
SALTAR = {"__pycache__", "node_modules", ".venv", ".git", ".ruff_cache", "salida_docs"}
RE_CASA = re.compile(r"(?i)(?:\b[a-z]:[\\/]+Users|(?<![\w.~])/(?:Users|home))[\\/]+([^\\/\"'`<>|*?:;,()\[\]{}\r\n%$]+)(?=[\\/])")
# de todos los equipos, o nombres inventados de los ejemplos y tests
DE_NADIE = {"public", "default", "all users", "shared", "runner", "ana", "ana maria", "usuario", "user", "nombre", "nombre apellido", "x", "yo", "pepe",
            "tu_usuario", "..."}


# ------------------------------------------------------------------ sueltos
def leer_mapa(gemini: Path) -> tuple[dict[str, set[str]], list[re.Pattern]]:
    datos = json.loads(MAPA.read_text(encoding="utf-8"))
    niveles = {n: set(v) for n, v in datos["niveles"].items()}
    try:
        mio = json.loads((gemini / "antigravity/memory/estructura_mia.json").read_text(encoding="utf-8-sig"))["niveles"]
        for n, v in mio.items():
            niveles.setdefault(n, set()).update(map(str, v))
    except (OSError, ValueError, KeyError, AttributeError, TypeError):
        pass
    return niveles, [re.compile(x, re.I) for x in datos["ignorar"]]


def sueltos(gemini: Path) -> list[Path]:
    niveles, ignorar = leer_mapa(gemini)
    salida = []
    for nivel, conocidos in niveles.items():
        base, conocidos = gemini / nivel, {c.lower() for c in conocidos}
        if base.is_dir():
            salida += [p for p in sorted(base.iterdir()) if p.name.lower() not in conocidos and not any(r.search(p.name) for r in ignorar)]
    return salida


def ordenar(gemini: Path) -> tuple[Path | None, list[str], list[str]]:
    """Mueve los sueltos a una copia con la misma ruta que tenian. Devuelve (copia, movidos, no movidos)."""
    lista = sueltos(gemini)
    if not lista:
        return None, [], []
    copia = gemini / "antigravity" / "backups" / f"sueltos_{datetime.datetime.now():%Y%m%d_%H%M%S_%f}"
    copia.mkdir(parents=True)
    movidos, no = [], []
    for p in lista:
        rel = p.relative_to(gemini)
        try:
            (copia / rel).parent.mkdir(parents=True, exist_ok=True)
            os.replace(p, copia / rel)  # mismo disco: o se mueve entero o se queda donde estaba
            movidos.append(rel.as_posix())
        except OSError as e:
            no.append(f"{rel.as_posix()} ({e.strerror or e})")
    (copia / "INFORME.txt").write_text("Apartado por nova_estructura.py --ordenar. Misma ruta que tenia dentro de .gemini; para devolverlo, muevelo alli.\n"
                                       + "".join(f"- {m}\n" for m in movidos) + "".join(f"- NO SE PUDO: {m}\n" for m in no), encoding="utf-8")
    return copia, movidos, no


# ------------------------------------------------------------------ rutas de otro equipo
def rutas_de_otro(raices: list[Path], usuario: str = "") -> list[str]:
    """Codigo con la carpeta de OTRA persona escrita (aqui no funciona). Los comentarios y los nombres de ejemplo no cuentan."""
    usuario = (usuario or Path.home().name).lower()
    malas = []
    for raiz in raices:
        for carpeta, dirs, files in os.walk(raiz):
            dirs[:] = [d for d in dirs if d not in SALTAR]
            for f in (Path(carpeta, n) for n in sorted(files)):
                if f.suffix.lower() not in CODIGO or f.name.startswith("test_") or f.name.startswith(".nova"):
                    continue
                try:
                    if f.stat().st_size > 2_000_000:
                        continue
                    texto = f.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                lineas = texto.splitlines() if re.search(r"(?i)[\\/](users|home)[\\/]", texto) else []
                for n, linea in enumerate(lineas, 1):
                    if re.match(r"(?i)\s*(#|//|rem\b|::|\*)", linea):
                        continue
                    if any(m[1].strip().lower() not in DE_NADIE | {usuario} for m in RE_CASA.finditer(linea)):
                        malas.append(f"{f.as_posix()}:{n}")
                        break
    return malas


def node_modules_en_trabajo() -> list[Path]:
    """Miles de archivos que una nube intentaria subir. Solo si el usuario eligio otra carpeta; hasta 4 niveles."""
    raiz = nova_rutas.trabajo_raiz()
    salida = []
    for carpeta, dirs, _ in os.walk(raiz) if raiz else ():
        if "node_modules" in dirs:
            salida.append(Path(carpeta, "node_modules"))
        dirs[:] = [d for d in dirs if d not in SALTAR] if len(Path(carpeta).parts) - len(raiz.parts) < 4 else []
    return salida


# ------------------------------------------------------------------ ficha del equipo
def _salida(*cmd: str) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=15, **nova_comun.sin_ventana()).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def ficha() -> dict:
    sistema = {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, "Linux")
    d = {"sistema": sistema, "procesador": platform.machine(), "rol": "sin saber", "ram_gb": 0, "gpu": "sin GPU NVIDIA", "vram_mb": 0}
    try:
        import psutil
        d["ram_gb"] = round(psutil.virtual_memory().total / 2**30)
        d["rol"] = "portatil" if getattr(psutil, "sensors_battery", lambda: None)() else "sobremesa"
    except Exception:  # noqa: BLE001  sin psutil o sensores raros: la ficha sale a medias
        pass
    if shutil.which("nvidia-smi"):
        m = re.match(r"(.+),\s*(\d+)", _salida("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"))
        if m:
            d["gpu"], d["vram_mb"] = m[1].strip(), int(m[2])
    elif sistema == "macOS" and platform.machine() == "arm64":
        d["gpu"] = "Apple (memoria compartida)"
    return d


def apuntar_equipo(memoria: Path) -> tuple[str, bool]:
    """memory/equipos.json: que equipos usan esta Nova y como son. Solo se escribe si es nuevo o ha cambiado (asi no choca al sincronizar)."""
    f, nombre, ahora = memoria / "equipos.json", nova_rutas.equipo(), ficha()
    try:
        equipos = json.loads(f.read_text(encoding="utf-8-sig"))
        assert isinstance(equipos, dict)
    except FileNotFoundError:
        equipos = {}
    except (OSError, ValueError, AssertionError):
        return "equipos.json no se puede leer: no lo toco", False
    antes = equipos.get(nombre)
    if not isinstance(antes, dict) or {k: antes.get(k) for k in ahora} != ahora:
        equipos[nombre] = {**ahora, "registrado": f"{datetime.datetime.now():%Y-%m-%d %H:%M}"}
        memoria.mkdir(parents=True, exist_ok=True)
        tmp = f.with_name("equipos.json.nova_tmp")
        tmp.write_text(json.dumps(equipos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, f)
    return (f"{nombre} ({ahora['sistema']}, {ahora['rol']}, {ahora['gpu']}, {ahora['ram_gb']} GB de RAM; {len(equipos)} equipo(s) conocidos)",
            antes is None)


# ------------------------------------------------------------------ para el Doctor
def revisar(nota) -> None:
    gemini = nova_comun.NOVA_HOME
    texto, nuevo = apuntar_equipo(gemini / "antigravity" / "memory")
    nota("equipo", "ARREGLADO" if nuevo else "OK", ("equipo nuevo apuntado: " if nuevo else "") + texto)
    lista = [p.relative_to(gemini).as_posix() for p in sueltos(gemini)]
    nota("sueltos", "OK", "nada fuera de sitio" if not lista else
         f"{len(lista)} cosa(s) que no son de Nova ni de Antigravity: {', '.join(lista[:6])} (no molestan; se apartan con nova_estructura.py --ordenar)")
    malas = rutas_de_otro([gemini / z for z in ZONAS])
    nota("rutas", "AVISO" if malas else "OK", "el codigo no lleva rutas de otro equipo" if not malas else
         f"rutas de otro equipo escritas en: {', '.join(malas[:5])} (aqui no funcionan)")
    if nm := node_modules_en_trabajo():
        nota("node_modules", "AVISO", f"hay node_modules en tu carpeta de trabajo ({nm[0]}): compila con 'nova_trabajo.py builds <proyecto>'")
    if (elegida := nova_rutas.trabajo_elegido()) and nova_rutas.trabajo_raiz() is None:
        nota("trabajo", "AVISO", f"no veo tu carpeta de trabajo ({elegida}): mientras, todo se guarda en local")


def main(argv: list[str]) -> int:
    if "--ordenar" in argv:
        copia, movidos, no = ordenar(nova_comun.NOVA_HOME)
        print("Nada fuera de sitio." if copia is None else f"{len(movidos)} apartado(s) en {copia}" + (f"\nNo se pudieron mover: {', '.join(no)}" if no else ""))
        return 1 if no else 0
    revisar(lambda area, estado, texto: print(f"  [{estado}] {area}: {texto}"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
