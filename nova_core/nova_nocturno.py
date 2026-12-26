"""15/12 (Claude, plan de automatizaciones, A2): NOCTURNO SIN CUOTA.

Para cada proyecto REAL registrado (nova_reales) cuyo tamano sea M o L (nova_tamano), lanza tres comprobadores, cada uno
con tope de tiempo, y escribe un informe de UNA linea por proyecto y comprobador:
  seguridad  = antigravity\\herramientas\\qa\\seguridad_auto.py   (semgrep, gitleaks, osv-scanner; ausente = NO EJECUTADA)
  despliegue = antigravity\\herramientas\\proyecto\\revisar_despliegue.py
  produccion = antigravity\\herramientas\\proyecto\\revisar_produccion.py
  salud      = nova_core\\nova_produccion.py salud --alertar            (16/12: solo si el proyecto tiene produccion.json con "url")
  vigilar    = nova_core\\nova_ciclo_prod.py vigilar --alertar    (20/12, T-101: solo si el proyecto tiene vigilancia.json)
  backup     = nova_core\\nova_produccion.py backup-verificar --alertar (16/12: solo si produccion.json tiene "backup"; sin Docker = NO EJECUTADA)
Informe: antigravity\\memory\\informes\\nocturno_<fecha>.md. Al final, una linea "EMPEORA" si algo que en el ultimo informe
anterior estaba OK hoy no lo esta. Sin proyectos M/L lo dice y sale bien (0).

No gasta cuota de Gemini: solo lanza scripts locales. Lo unico que sale fuera (16/12, kit de produccion) es lo de salud y
backup: salud consulta la URL publica del proyecto y ambos mandan una alerta por Telegram SI fallan y el bot esta en el cofre.
Tambien guarda la cuota (`agy usage`) en cuota.jsonl. Un comprobador que se cuelga se mata (arbol de procesos) y queda como TOPE; no cuenta como OK.
Resultados por comprobador: OK | FALLA | INCOMPLETO | NO EJECUTADA | TOPE | ERROR.

Donde busca los repos: los registrados por ruta, y los registrados por remoto dentro de las RAICES (por defecto
"raices_proyectos" de nova_hooks_config.json y las carpetas scratch y proyectos de Nova; cambiables con --raices o
NOVA_NOCTURNO_RAICES, separadas por ';').

Uso:  python nova_nocturno.py [--tope SEG] [--salida CARPETA] [--raices R1;R2] [--fecha AAAA-MM-DD]
Salida del proceso: 0 siempre que el informe se escriba (EMPEORA se ve en el informe y en la ultima linea); 1 si no se pudo escribir.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import nova_sistema

CASA = Path(__file__).resolve().parent
GEMINI = CASA.parent
HERR = GEMINI / "antigravity" / "herramientas"
TOPE_POR_DEFECTO = 600  # segundos por comprobador y proyecto
RESULTADOS_BUENOS = ("OK",)
RE_FECHA = re.compile(r"nocturno_(\d{4}-\d{2}-\d{2})\.md$")
RE_LINEA = re.compile(r"^- \[(?P<proy>[^\]]+)\] (?P<comp>\w+): (?P<res>[A-Z ]+?)(?: \||$)")


def _cargar(nombre: str, ruta: Path):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


def _reales():
    sys.path.insert(0, str(CASA))
    import nova_reales
    return nova_reales


def _tamano():
    sys.path.insert(0, str(CASA))
    import nova_tamano
    return nova_tamano


def carpeta_informes(salida: str | None = None) -> Path:
    if salida:
        return Path(salida)
    env = os.environ.get("NOVA_NOCTURNO_SALIDA")
    if env:
        return Path(env)
    try:
        nova_sistema.importar_comun()
        import nova_rutas
        raiz = nova_rutas.trabajo_raiz()
        if raiz is not None:
            return Path(raiz) / "informes"
    except Exception:
        pass
    return GEMINI / "antigravity" / "memory" / "informes"


def raices_de_busqueda(extra: str | None = None) -> list[Path]:
    txt = extra or os.environ.get("NOVA_NOCTURNO_RAICES")
    if txt:
        return [Path(x) for x in txt.split(";") if x.strip()]
    out: list[Path] = []
    try:
        nova_sistema.importar_comun()
        import nova_rutas
        out += [Path(x).expanduser() for x in nova_sistema.ajuste("raices_proyectos", []) or []]
        out += [Path(nova_rutas.scratch_dir(crear=False)), Path(nova_rutas.proyectos_dir(crear=False))]
    except Exception:
        pass
    return out


def _repos_en(raiz: Path, prof: int = 3, tope: int = 3000) -> list[Path]:
    """Carpetas con .git dentro de raiz (hasta 'prof' niveles), sin entrar en node_modules ni en los propios repos."""
    res: list[Path] = []
    if not raiz.is_dir():
        return res
    n = 0
    base = len(raiz.parts)
    for dp, dirs, files in os.walk(raiz):
        n += 1
        if n > tope:
            break
        p = Path(dp)
        if ".git" in dirs or ".git" in files:
            res.append(p)
            dirs[:] = []
            continue
        if len(p.parts) - base >= prof:
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if d not in {"node_modules", "__pycache__", ".venv", "venv", "_backups", "dist", "build"}]
    return res


def proyectos_reales(raices: list[Path]) -> list[Path]:
    """Raices (git) de los proyectos reales encontrados, sin repetir."""
    nr = _reales()
    vistos: dict[str, Path] = {}
    try:
        for x in nr._leer().get("rutas", []):
            r = x.get("ruta") if isinstance(x, dict) else x
            if r and Path(r).is_dir():
                vistos.setdefault(nr._ruta_norm(r), Path(r))
    except Exception:
        pass
    for base in raices:
        for repo in _repos_en(base):
            try:
                if nr.es_real(repo):
                    vistos.setdefault(nr._ruta_norm(repo), repo)
            except Exception:
                continue
    return sorted(vistos.values(), key=lambda p: str(p).lower())


def comprobadores(raiz: Path, carpeta_salida: Path) -> list[tuple[str, list[str]]]:
    """(nombre, argumentos tras el python). Los tests sustituyen esta funcion por comprobadores simulados."""
    return [
        ("seguridad", [str(HERR / "qa" / "seguridad_auto.py"), "--proyecto", str(raiz), "--salida",
                       str(carpeta_salida / "seguridad_detalle" / (raiz.name or "proyecto"))]),
        ("despliegue", [str(HERR / "proyecto" / "revisar_despliegue.py"), str(raiz)]),
        ("produccion", [str(HERR / "proyecto" / "revisar_produccion.py"), str(raiz)]),
    ] + comprobadores_produccion(raiz)


def comprobadores_produccion(raiz: Path) -> list[tuple[str, list[str]]]:
    """16/12 (Claude, kit de produccion): salud y backup-verificar de nova_produccion.py, solo si el proyecto declara en su
    produccion.json una "url" (salud) o un "backup" (backup-verificar). Con --alertar: avisan por Telegram si fallan."""
    res: list[tuple[str, list[str]]] = []
    # 20/12 (T-101): vigilancia programable de nova_ciclo_prod.py, solo si el proyecto tiene vigilancia.json
    if (Path(raiz) / "vigilancia.json").is_file():
        res.append(("vigilar", [str(CASA / "nova_ciclo_prod.py"), "vigilar", "--proyecto", str(raiz), "--alertar"]))
    try:
        cfg = json.loads((Path(raiz) / "produccion.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return res
    if not isinstance(cfg, dict):
        return res
    script = str(CASA / "nova_produccion.py")
    if cfg.get("url"):
        res.append(("salud", [script, "salud", "--proyecto", str(raiz), "--alertar"]))
    if isinstance(cfg.get("backup"), dict):
        res.append(("backup", [script, "backup-verificar", "--proyecto", str(raiz), "--alertar"]))
    return res


def _python() -> str:
    return os.environ.get("NOVA_PYTHON") or sys.executable


def _matar_arbol(p: subprocess.Popen) -> None:
    try:
        nova_sistema.importar_comun()
        import nova_comun
        nova_comun.matar_arbol(p.pid)
    except Exception:
        try:
            p.kill()
        except Exception:
            pass


_COD = {0: "OK", 1: "FALLA", 2: "INCOMPLETO", 3: "NO EJECUTADA"}


def ejecutar(nombre: str, args: list[str], tope: float) -> tuple[str, str]:
    """-> (resultado, detalle de una linea). Nunca lanza."""
    t0 = time.time()
    try:
        p = subprocess.Popen([_python(), *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
    except Exception as ex:
        return "ERROR", f"no se pudo lanzar: {type(ex).__name__}"
    try:
        salida, _ = p.communicate(timeout=tope)
    except subprocess.TimeoutExpired:
        _matar_arbol(p)
        try:
            p.communicate(timeout=10)
        except Exception:
            pass
        return "TOPE", f"mas de {int(tope)} s: se mato el proceso"
    codigo = p.returncode
    lineas = [x.strip() for x in (salida or "").splitlines() if x.strip()]
    if nombre == "seguridad":
        res = _COD.get(codigo, "ERROR")
        det = " ; ".join(x for x in lineas if x.startswith("SEGURIDAD"))[:300]
    elif nombre == "vigilar":  # 20/12 (T-101): nova_ciclo_prod.py vigilar (0 OK, 1 FALLA, 3 NO PROBADO = NO EJECUTADA)
        res = {0: "OK", 1: "FALLA", 3: "NO EJECUTADA"}.get(codigo, "ERROR")
        det = " ; ".join([x for x in lineas if x.startswith("VIGILANCIA:")] + [x for x in lineas if x.startswith("[FALLA]")][:3])[:300]
    elif nombre in ("salud", "backup"):  # 16/12: nova_produccion.py (0 OK, 1 FALLA, 3 NO PROBADO = NO EJECUTADA)
        res = {0: "OK", 1: "FALLA", 3: "NO EJECUTADA"}.get(codigo, "ERROR")
        clave = "SALUD:" if nombre == "salud" else "BACKUP:"
        det = " ; ".join([x for x in lineas if x.startswith(clave)] + [x for x in lineas if "PROBLEMA" in x or "FALLA" in x][:3])[:300]
    else:
        res = "OK" if codigo == 0 else ("FALLA" if codigo == 1 else "ERROR")
        det = (lineas[0] if lineas else "")[:200]
    det = f"{det} ({time.time() - t0:.0f}s)" if det else f"({time.time() - t0:.0f}s)"
    return res, det


# ------------------------------------------------------------------------------------------------ cuota
CUOTA_TOPE = 60  # segundos para `agy usage`
UMBRAL_RITMO = 15.0  # % semanal de Gemini gastado en un dia a partir del cual se avisa


def _agy() -> str:
    return os.environ.get("NOVA_AGY") or shutil.which("agy") or str(GEMINI / "bin" / ("agy.exe" if os.name == "nt" else "agy"))


def leer_cuota(tope: float = 60) -> tuple[dict | None, str]:
    """Lanza `agy usage` (NOVA_AGENTE_EXTERNO=1, con tope) -> (datos, "") o (None, motivo). Nunca lanza.
    Formato real: lineas 'grupo<TAB>limite<TAB>NN%<TAB>reinicio'. Claves: 'gemini_semanal', 'gemini_5h', 'otros_semanal', ... = % RESTANTE."""
    env = dict(os.environ, NOVA_AGENTE_EXTERNO="1")
    try:
        p = subprocess.Popen([_agy(), "usage"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             text=True, encoding="utf-8", errors="replace", env=env)
    except Exception as ex:
        return None, f"no se pudo lanzar agy usage ({type(ex).__name__})"
    try:
        salida, _ = p.communicate(timeout=tope)
    except subprocess.TimeoutExpired:
        _matar_arbol(p)
        try:
            p.communicate(timeout=10)
        except Exception:
            pass
        return None, f"agy usage tardo mas de {int(tope)} s (tope)"
    if p.returncode != 0:
        return None, f"agy usage salio con codigo {p.returncode}"
    d: dict = {}
    for linea in (salida or "").splitlines():
        c = [x.strip() for x in linea.split("\t")]
        if len(c) < 3 or not re.fullmatch(r"\d+(\.\d+)?%", c[2]):
            continue
        grupo = "gemini" if c[0].lower().startswith("gemini") else "otros"
        lim = "semanal" if "weekly" in c[1].lower() else ("5h" if "five" in c[1].lower() else re.sub(r"\W+", "_", c[1].lower()))
        d[f"{grupo}_{lim}"] = float(c[2].rstrip("%"))
        if len(c) > 3 and c[3]:
            d[f"{grupo}_{lim}_reinicio"] = c[3]
    if "gemini_semanal" not in d:
        return None, "agy usage no devolvio el limite semanal de Gemini (formato inesperado)"
    return d, ""


def _leer_cuota_jsonl(f: Path) -> list[dict]:
    out = []
    try:
        for l in f.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                x = json.loads(l)
                if isinstance(x, dict) and x.get("fecha"):
                    out.append(x)
            except ValueError:
                continue
    except OSError:
        pass
    return out


def linea_cuota(carpeta: Path, fecha: str, tope: float | None = None) -> str:
    """Guarda una linea por noche en cuota.jsonl y devuelve la linea del informe. Nunca lanza."""
    try:
        datos, motivo = leer_cuota(CUOTA_TOPE if tope is None else tope)
        if datos is None:
            return f"Cuota: NO COMPROBADA ({motivo})."
        f = carpeta / "cuota.jsonl"
        previas = [x for x in _leer_cuota_jsonl(f) if x["fecha"] < fecha and "gemini_semanal" in x]
        reg = {"fecha": fecha, "hora": dt.datetime.now().strftime("%H:%M"), **datos}
        carpeta.mkdir(parents=True, exist_ok=True)
        resto = [x for x in _leer_cuota_jsonl(f) if x["fecha"] != fecha]  # una por noche: repetir el dia sustituye
        with f.open("w", encoding="utf-8", newline="") as h:
            for x in sorted(resto + [reg], key=lambda x: x["fecha"]):
                h.write(json.dumps(x, ensure_ascii=False) + "\n")
        rest = datos["gemini_semanal"]
        base = f"Cuota Gemini semanal: quedan {rest:g}%"
        if not previas:
            return base + " (primera noche registrada, sin gasto del dia que comparar)."
        ant = previas[-1]["gemini_semanal"]
        gasto = ant - rest
        if gasto < 0:
            return base + f" (antes {ant:g}%: la semana se reinicio, sin gasto comparable)."
        txt = f"{base} | gasto del dia: {gasto:g}% (desde {previas[-1]['fecha']})."
        if gasto > UMBRAL_RITMO:
            txt += f"\nAVISO DE RITMO: {gasto:g}% semanal de Gemini en un dia (umbral {UMBRAL_RITMO:g}%)."
        return txt
    except Exception as ex:
        return f"Cuota: NO COMPROBADA ({type(ex).__name__})."


def _ultimo_anterior(carpeta: Path, fecha: str) -> Path | None:
    cand = []
    try:
        for f in carpeta.glob("nocturno_*.md"):
            m = RE_FECHA.search(f.name)
            if m and m.group(1) < fecha:
                cand.append((m.group(1), f))
    except OSError:
        return None
    return max(cand)[1] if cand else None


def leer_informe(f: Path) -> dict[tuple[str, str], str]:
    out: dict[tuple[str, str], str] = {}
    try:
        for linea in f.read_text(encoding="utf-8", errors="replace").splitlines():
            m = RE_LINEA.match(linea)
            if m:
                out[(m.group("proy"), m.group("comp"))] = m.group("res").strip()
    except OSError:
        pass
    return out


def empeoran(antes: dict, hoy: dict) -> list[str]:
    return [f"{p}/{c} ({antes[(p, c)]} -> {hoy[(p, c)]})" for (p, c) in sorted(hoy)
            if antes.get((p, c)) == "OK" and hoy[(p, c)] != "OK"]


def elegidos_ml(raices: str | None = None) -> list[tuple[Path, str]]:
    """Proyectos reales con tamano M o L: [(raiz, tamano)]. Lo usan correr() y --lista (A7, plantilla mensual)."""
    nt = _tamano()
    salida: list[tuple[Path, str]] = []
    for r in proyectos_reales(raices_de_busqueda(raices)):
        try:
            t = nt.tamano(r)
        except Exception:
            t = ""
        if t in ("M", "L"):
            salida.append((r, t))
    return salida


def correr(tope: float = TOPE_POR_DEFECTO, salida: str | None = None, raices: str | None = None,
           fecha: str | None = None) -> tuple[int, Path | None, str]:
    fecha = fecha or dt.date.today().isoformat()
    carpeta = carpeta_informes(salida)
    elegidos = elegidos_ml(raices)
    L = [f"# Nocturno de Nova ({fecha})", "",
         "_Script sin cuota (nova_nocturno.py): no gasta Gemini; solo salud/backup pueden avisar por Telegram si fallan._", ""]
    hoy: dict[tuple[str, str], str] = {}
    if not elegidos:
        L.append("Sin proyectos reales de tamano M o L: nada que revisar.")
    for raiz, t in elegidos:
        nombre = raiz.name or str(raiz)
        L.append(f"## {nombre} (tamano {t})")
        for comp, args in comprobadores(raiz, carpeta):
            res, det = ejecutar(comp, args, tope)
            hoy[(nombre, comp)] = res
            L.append(f"- [{nombre}] {comp}: {res} | {det}")
        L.append("")
    previo = _ultimo_anterior(carpeta, fecha)
    if previo and hoy:
        malos = empeoran(leer_informe(previo), hoy)
        L.append(f"EMPEORA: {'; '.join(malos)}" if malos else f"Sin empeoramientos respecto a {previo.name}.")
    elif hoy:
        L.append("Sin informe anterior con el que comparar.")
    L.append("")
    L.append(linea_cuota(carpeta, fecha))
    texto = "\n".join(L).rstrip() + "\n"
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        destino = carpeta / f"nocturno_{fecha}.md"
        destino.write_text(texto, encoding="utf-8")
    except OSError as ex:
        return 1, None, f"no se pudo escribir el informe: {ex}"
    ultima = next((x for x in reversed(L) if x.startswith(("EMPEORA", "Sin "))), "")
    return 0, destino, f"Nocturno {fecha}: {len(elegidos)} proyecto(s) M/L. {ultima}".strip()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="nova_nocturno.py", description="Comprobaciones nocturnas sin cuota de los proyectos reales M/L.")
    ap.add_argument("--tope", type=float, default=TOPE_POR_DEFECTO, help="segundos maximos por comprobador y proyecto")
    ap.add_argument("--salida", help="carpeta del informe (por defecto antigravity/memory/informes)")
    ap.add_argument("--raices", help="carpetas donde buscar los repos, separadas por ;")
    ap.add_argument("--fecha", help="AAAA-MM-DD (solo pruebas)")
    ap.add_argument("--lista", action="store_true",
                    help="solo lista los proyectos reales M/L (TAMANO<TAB>ruta), sin comprobar nada ni escribir informe")
    ap.add_argument("--si-falta", action="store_true",
                    help="no hace nada si ya existe el informe de hoy (la tarea salta al iniciar sesion y al desbloquear)")
    a = ap.parse_args(argv)
    if a.si_falta and not a.lista:
        fecha = a.fecha or dt.date.today().isoformat()
        ya = carpeta_informes(a.salida) / f"nocturno_{fecha}.md"
        if ya.exists():
            print(f"Nocturno {fecha}: ya hecho hoy ({ya.name}); nada que hacer.")
            return 0
    if a.lista:
        elegidos = elegidos_ml(a.raices)
        for raiz, t in elegidos:
            print(f"{t}\t{raiz}")
        if not elegidos:
            print("(ningun proyecto real M/L)")
        return 0
    codigo, destino, msg = correr(a.tope, a.salida, a.raices, a.fecha)
    print(msg)
    if destino:
        print(f"Informe: {destino}")
    return codigo


if __name__ == "__main__":
    sys.exit(main())
