"""Lanza en segundo plano las piezas de Nova, igual en Windows, macOS y Linux, y dice si de verdad han arrancado.

Antes cada .vbs llamaba a "pythonw" a secas: el primero del PATH, que puede no tener las librerias de Nova. La pieza moria al
arrancar y, como no hay consola, nadie se enteraba (aviso 23). Aqui:
  - se usa SIEMPRE el Python de Nova (nova_comun.python_nova);
  - lo que imprime la pieza, tambien si revienta, va a ~/.gemini/antigravity/memory/registros/<pieza>.log;
  - se espera a que responda (el puente, por su puerto) o a que siga viva; si no, se dice por que y sale con 1.

    python nova_lanzar.py brave|vigia|despierta|adjuntos|memoria|voz|aduana|voz_live [--json]
    python nova_lanzar.py vigia --al-iniciar | --quitar     (dejarla puesta al iniciar sesion, o quitarla; LO EJECUTA EL USUARIO)
    python nova_lanzar.py estado          (que piezas estan en marcha; no lanza nada)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nova_comun  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent
VOZ = SCRIPTS.parent / "herramientas" / "voz"
PUERTO_BRAVE = int(os.environ.get("NOVA_BRAVE_PORT", "5005"))
# pieza -> (que es, script, argumentos, modulos que necesita)
PIEZAS = {
    "brave": ("puente del navegador", SCRIPTS / "nova_brave_bridge_v3.py", (), ("aiohttp",)),
    "vigia": ("vigilante de codigo", nova_comun.NOVA_HOME / "nova_core" / "vigia_lint.py", (), ("watchdog",)),
    "despierta": ("equipo despierto en tareas largas", SCRIPTS / "nova_awake_sentinel.py", (), ()),
    "adjuntos": ("puente de adjuntos", SCRIPTS / "nova_puente_capturas.py", ("--daemon",), ()),
    "memoria": ("guardian de memoria", SCRIPTS / "nova_buffer_guardian.py", ("--daemon",), ()),
    "voz": ("voz de Nova", VOZ / "nova_voz.py", (), ()),
    "aduana": ("aduana de adjuntos y claves", VOZ / "nova_voz.py", ("--solo-aduana",), ()),
    "voz_live": ("conversacion por voz", VOZ / "nova_voz_live.py", (), ()),
}
MAX_LOG = 1_000_000


def registro(pieza: str) -> Path:
    try:
        import nova_rutas
        base = nova_rutas.registros_dir(crear=True)
    except Exception:  # noqa: BLE001  un fallo de rutas no puede impedir arrancar
        base = nova_comun.NOVA_HOME / "antigravity" / "memory" / "registros"
        base.mkdir(parents=True, exist_ok=True)
    return Path(base) / f"{pieza}.log"


def _pid_f(pieza: str) -> Path:
    return registro(pieza).with_suffix(".pid")


def puente_responde(puerto: int = PUERTO_BRAVE) -> bool:
    """El puerto lo tiene NUESTRO puente (otro programa en el mismo puerto no cuenta)."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{puerto}/status", timeout=1.5) as r:
            return "Nova Brave" in str(json.loads(r.read().decode("utf-8")).get("protocol", ""))
    except (OSError, ValueError):
        return False


def _es_la_pieza(pid: int, script: Path) -> bool:
    """El numero de proceso guardado sigue siendo esa pieza (los numeros se reutilizan)."""
    if not nova_comun.pid_vivo(pid):
        return False
    try:
        import psutil
        return script.name in " ".join(psutil.Process(pid).cmdline())
    except ImportError:
        return True
    except Exception:  # noqa: BLE001  psutil.Error: ya no esta o no se deja mirar
        return False


def en_marcha(pieza: str) -> bool:
    if pieza == "brave":
        return puente_responde()
    try:
        return _es_la_pieza(int(_pid_f(pieza).read_text(encoding="utf-8")), PIEZAS[pieza][1])
    except (OSError, ValueError):
        return False


def parar(pieza: str) -> bool:
    """Para una pieza lanzada desde aqui (y solo esa: se comprueba que el proceso guardado sigue siendo ella)."""
    f = _pid_f(pieza)
    try:
        pid = int(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    vivo = _es_la_pieza(pid, PIEZAS[pieza][1])
    if vivo:
        nova_comun.matar_arbol(pid)
    f.unlink(missing_ok=True)
    return vivo


def tarea(pieza: str) -> nova_comun.Tarea:
    """Se pone la pieza misma, no este lanzador: systemd cierra lo que deja suelto un programa que termina."""
    _, script, args, _ = PIEZAS[pieza]
    return nova_comun.Tarea(pieza, (nova_comun.python_nova(False), script, *args), al_iniciar=True)


def _faltan(py: Path, modulos: tuple) -> list[str]:
    if not modulos:
        return []
    codigo = ("import importlib.util as u, sys\n"
              "print(','.join(m for m in sys.argv[1:] if u.find_spec(m) is None))")
    r = subprocess.run([str(py), "-c", codigo, *modulos], capture_output=True, text=True, timeout=30, **nova_comun.sin_ventana())
    if r.returncode != 0:
        return ["(ese Python no arranca)"]
    return [m for m in r.stdout.strip().split(",") if m]


def _cola(log: Path, desde: int) -> str:
    try:
        with log.open("rb") as f:
            f.seek(desde)
            lineas = [x for x in f.read().decode("utf-8", "replace").splitlines() if x.strip()]
        return " | ".join(lineas[-3:])[-400:]
    except OSError:
        return ""


def lanzar(pieza: str, espera: float = 12.0) -> dict:
    que, script, args, modulos = PIEZAS[pieza]
    log = registro(pieza)
    fuera = {"pieza": pieza, "registro": str(log)}
    if en_marcha(pieza):
        return {**fuera, "ok": True, "texto": f"{que}: ya estaba en marcha"}
    if not script.is_file():
        return {**fuera, "ok": False, "texto": f"{que}: falta {script} (lo trae: actualizar_nova.py --force)"}
    if log.exists() and log.stat().st_size > MAX_LOG:
        os.replace(log, log.with_suffix(".anterior.log"))
    py = nova_comun.python_nova()
    with log.open("a", encoding="utf-8") as f:
        f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] arranque con {py}\n")
    try:
        if faltan := _faltan(py, modulos):
            raise OSError(f"a {py} le falta {', '.join(faltan)}; lo arregla: nova_doctor.py --reparar")
        desde = log.stat().st_size
        p = nova_comun.lanzar_fondo([py, "-u", script, *args], log, cwd=script.parent)
    except (OSError, subprocess.SubprocessError) as e:
        with log.open("a", encoding="utf-8") as f:
            f.write(f"NO ARRANCA: {e}\n")
        return {**fuera, "ok": False, "texto": f"{que}: no arranca: {e}"}
    _pid_f(pieza).write_text(str(p.pid), encoding="utf-8")
    fin = time.time() + espera
    while time.time() < fin:
        if p.poll() is not None:
            if en_marcha(pieza):  # otro arranque simultaneo gano la carrera
                return {**fuera, "ok": True, "texto": f"{que}: ya estaba en marcha"}
            return {**fuera, "ok": False, "texto": f"{que}: se ha cerrado al arrancar (codigo {p.returncode}): {_cola(log, desde) or 'sin mensaje'}"}
        if pieza == "brave" and puente_responde():
            return {**fuera, "ok": True, "pid": p.pid, "texto": f"{que}: en marcha en 127.0.0.1:{PUERTO_BRAVE}"}
        if pieza != "brave" and time.time() > fin - espera + min(2.0, espera):
            return {**fuera, "ok": True, "pid": p.pid, "texto": f"{que}: en marcha"}
        time.sleep(0.2)
    return {**fuera, "ok": False, "pid": p.pid, "texto": f"{que}: sigue abierto pero no responde en {espera:g} s: {_cola(log, desde) or 'sin mensaje'}"}


def main(argv: list[str]) -> int:
    piezas = [a for a in argv if not a.startswith("--")]
    if piezas == ["estado"]:
        res = [{"pieza": p, "ok": en_marcha(p), "texto": f"{PIEZAS[p][0]}: {'en marcha' if en_marcha(p) else 'parado'}"} for p in PIEZAS]
        codigo = 0
    elif piezas and all(p in PIEZAS for p in piezas) and "--quitar" in argv:
        for p in piezas:
            nova_comun.quitar_tarea(tarea(p))
        res = [{"pieza": p, "ok": True, "texto": f"{PIEZAS[p][0]}: ya no se abre al iniciar sesion"} for p in piezas]
        codigo = 0
    elif piezas and all(p in PIEZAS for p in piezas) and "--al-iniciar" in argv:
        puestas = [nova_comun.instalar_tarea(tarea(p)) for p in piezas]
        res = [{"pieza": p, "ok": bien, "texto": f"{PIEZAS[p][0]}: al iniciar sesion, {detalle}"} for p, (bien, detalle) in zip(piezas, puestas)]
        codigo = 0 if all(bien for bien, _ in puestas) else 1
    elif piezas and all(p in PIEZAS for p in piezas):
        res = [lanzar(p) for p in piezas]
        codigo = 0 if all(r["ok"] for r in res) else 1
    else:
        print(__doc__)
        return 2
    for r in res:
        texto = json.dumps(r, ensure_ascii=False) if "--json" in argv else f"[{'OK' if r['ok'] else '--'}] {r['texto']}"
        if sys.stdout:  # con pythonw no hay consola
            print(texto)
            if not r["ok"] and "registro" in r and "--json" not in argv:
                print(f"     Detalle: {r['registro']}")
    if codigo and "--avisar" in argv:
        nova_comun.notificar("Nova", next(r["texto"] for r in res if not r["ok"])[:200])
    return codigo


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
