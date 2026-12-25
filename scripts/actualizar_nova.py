"""
Nova Agent - Actualizador oficial v4 (Windows / macOS / Linux)
==============================================================
Creado por Saul Alexander Martinez Rivas (@Luaz2021)

Instala y actualiza Nova cambiando SOLO lo necesario y sin perder nada del usuario:
  - Cada archivo se clasifica por su huella (SHA-256) contra la version que tenias instalada:
      sin retocar           -> se actualiza
      retocado por ti       -> si el oficial no ha cambiado, se deja el tuyo; si ha cambiado, tu version se guarda en
                               backups/<copia>/tus_cambios/ y se te dice
      tuyo                  -> memoria, perfil, claves, configuracion, proyectos y skills propias: no se toca nunca
      retirado de Nova      -> se mueve a la copia (si lo habias retocado, se queda donde esta)
  - Primero se descarga TODO y se comprueba su huella. Si algo falla, no se cambia ni un archivo.
  - Copia previa y registro de cada cambio en ~/.gemini/antigravity/backups/backup_previo_<fecha>/. Si se corta a medias
    (apagon, cierre), la siguiente ejecucion deshace lo que quedo a medias y empieza de nuevo.

Uso:
  python actualizar_nova.py --check             comprobar si hay novedades
  python actualizar_nova.py --ensayo            ensenar que haria, sin cambiar nada
  python actualizar_nova.py                     actualizar (con copia previa)
  python actualizar_nova.py --force             ademas, devolver a su version oficial lo que hayas retocado (con copia)
  python actualizar_nova.py --copias            ver las copias a las que se puede volver
  python actualizar_nova.py --volver [copia]    volver a como estaba antes de la ultima actualizacion (o de esa copia)
  python actualizar_nova.py --instalar CARPETA  lo usan los instaladores: instala desde una carpeta ya descargada

El salto desde versiones viejas: el actualizador de la 3.x solo entiende "Components", y ahi el manifiesto nuevo pone
unicamente este archivo y un puente. El viejo se renueva a si mismo, se relanza y es ESTA version la que hace el resto.
Salida: 0 = bien; 1 = no se pudo consultar o no hay nada que deshacer; 2 = no se aplico (todo sigue como estaba).
"""

from __future__ import annotations

import concurrent.futures
import datetime
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from pathlib import Path

WIN = os.name == "nt"
REPO_RAW_URL = os.environ.get("NOVA_REPO_RAW_URL", "https://raw.githubusercontent.com/Luaz2021/Nova-Agent-Core-Demo/main")
MANIFEST_NAME = "manifest_master.json"
FORMATO = 4  # formato del manifiesto que entiende esta version
GEMINI = Path.home() / ".gemini"
ANTIGRAVITY = GEMINI / "antigravity"
MEMORIA = ANTIGRAVITY / "memory"
LOCAL_MANIFEST = ANTIGRAVITY / MANIFEST_NAME
BACKUPS = ANTIGRAVITY / "backups"
TRABAJO = ANTIGRAVITY / ".nova_actualizacion"
DESCARGAS = TRABAJO / "descargas"
REL_MANIFEST = f"antigravity/{MANIFEST_NAME}"
REL_ACTUALIZADOR = "antigravity/scripts/actualizar_nova.py"
PRUEBAS = bool(os.environ.get("NOVA_PRUEBAS"))  # casa falsa: ni Doctor completo, ni Inicio de Windows, ni servicios

RAICES = ("config/", "antigravity/", "nova_core/")  # el manifiesto no puede escribir en otro sitio
# Datos y ajustes del usuario: el actualizador no los escribe NUNCA, diga lo que diga el manifiesto
INTOCABLES = {"config/secrets.env", "config/hooks.json", "config/config.json", "config/mcp_config.json",
              "config/nova_sync.json", "antigravity/memory/perfil_usuario.json", "antigravity/memory/tasks.md",
              "antigravity/memory/napkin.md", "antigravity/memory/learnings.md"}
# El sincronizador no se quita de quien ya lo tenga, aunque una version deje de traerlo
NO_RETIRAR = re.compile(r"^antigravity/(memory/|scripts/nova_sync[^/]*\.py$|backups/|manifest_master\.json$)")
# Carpetas donde el usuario pone cosas suyas con nombre propio (skills y sub-agentes)
RE_PROPIO = re.compile(r"^(config/skills/[^/]+|antigravity/skills/[^/]+|antigravity/almacen/skills/[^/]+|config/agents/[^/]+)")
SEMILLAS = {"antigravity/memory/tasks.md": "memory_templates/tasks.template.md",
            "antigravity/memory/napkin.md": "memory_templates/napkin.template.md"}


class Parada(Exception):
    """No se puede seguir. Lo que hubiera empezado ya esta deshecho."""

    def __init__(self, texto: str, reintentar: bool = False):
        super().__init__(texto)
        self.reintentar = reintentar  # True = fallo pasajero (red, archivo abierto): el hook puede repetirlo solo


# ------------------------------------------------------------------ archivos
def larga(p: Path | str) -> str:
    """Windows corta en 260 caracteres: las copias (ruta de la copia + ruta del archivo) se pasan con facilidad."""
    s = os.path.abspath(p)
    if WIN and len(s) > 230 and not s.startswith("\\\\"):
        return "\\\\?\\" + s
    return s


def leer(p: Path) -> bytes | None:
    try:
        with open(larga(p), "rb") as f:
            return f.read()
    except (FileNotFoundError, NotADirectoryError):
        return None


def con_lf(datos: bytes) -> bytes:
    return datos if b"\0" in datos[:8000] else datos.replace(b"\r\n", b"\n")


def huella(datos: bytes) -> str:
    """SHA-256 con saltos LF: el mismo archivo da la misma huella en los tres sistemas."""
    return hashlib.sha256(con_lf(datos)).hexdigest().upper()


def huella_archivo(p: Path) -> str | None:
    datos = leer(p)
    return None if datos is None else huella(datos)


def crear_carpeta(p: Path) -> None:
    os.makedirs(larga(p), exist_ok=True)


def escribir(destino: Path, datos: bytes, ejecutable: bool = False, asegurar: bool = True) -> None:
    """De una vez (temporal + cambio de nombre): nunca queda un archivo a medias. Conserva los permisos que tuviera."""
    crear_carpeta(destino.parent)
    ruta, tmp = larga(destino), larga(destino.with_name(destino.name + ".nova_tmp"))
    try:
        modo = stat.S_IMODE(os.stat(ruta).st_mode)
    except OSError:
        modo = None
    with open(tmp, "wb") as f:
        f.write(datos)
        if asegurar:  # en el disco de verdad, por si se va la luz
            f.flush()
            os.fsync(f.fileno())
    try:
        if not WIN:
            if modo is None:
                modo = stat.S_IMODE(os.stat(tmp).st_mode)
            os.chmod(tmp, modo | (0o111 if ejecutable else 0))
        for intento in range(6):  # antivirus o un programa que lo tiene abierto un instante
            try:
                os.replace(tmp, ruta)
                return
            except PermissionError:
                if intento == 5:
                    raise
                if WIN and modo is not None and not modo & stat.S_IWRITE:
                    os.chmod(ruta, modo | stat.S_IWRITE)
                time.sleep(0.2 * (intento + 1))
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def escribir_json(p: Path, datos: dict) -> None:
    escribir(p, (json.dumps(datos, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def leer_json(p: Path) -> dict:
    datos = leer(p)
    try:
        d = json.loads(datos.decode("utf-8-sig")) if datos else {}
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def copiar(origen: Path, destino: Path) -> None:
    escribir(destino, leer(origen) or b"")
    shutil.copystat(larga(origen), larga(destino))


def ahora(formato: str = "%Y-%m-%d %H:%M") -> str:
    return datetime.datetime.now().strftime(formato)


@contextmanager
def candado():
    """Una sola actualizacion a la vez (el hook puede lanzar otra en segundo plano). Lo suelta el sistema si se corta."""
    crear_carpeta(TRABAJO)
    f = open(TRABAJO / "candado", "a+b")
    try:
        try:
            if WIN:
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Parada("ya hay otra actualizacion de Nova en marcha: espera a que termine") from None
        yield
    finally:
        f.close()


# ------------------------------------------------------------------ de donde sale la version nueva
class Origen:
    """GitHub, o una carpeta ya descargada (instaladores y pruebas)."""

    def __init__(self, carpeta: str | None = None):
        self.carpeta = Path(carpeta).resolve() if carpeta else None
        if not carpeta and REPO_RAW_URL.startswith("file://"):  # NOVA_REPO_RAW_URL=file:///ruta/al/repo
            self.carpeta = Path(REPO_RAW_URL[7:].lstrip("/") if WIN else REPO_RAW_URL[7:])
        elif not carpeta and not REPO_RAW_URL.startswith("https://"):
            raise Parada("NOVA_REPO_RAW_URL tiene que empezar por https:// (o file:// en pruebas)")

    def pedir(self, rel: str) -> bytes | None:
        """None = no se pudo traer."""
        if self.carpeta:
            try:
                return leer(self.carpeta / rel)
            except OSError:
                return None
        url = f"{REPO_RAW_URL}/{urllib.parse.quote(rel)}"
        for intento in range(3):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Nova-Agent-Updater"})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    return resp.read()
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
            except (OSError, ValueError):
                pass
            time.sleep(2 * (intento + 1))
        return None

    def manifiesto(self) -> dict | None:
        datos = self.pedir(MANIFEST_NAME)
        try:
            m = json.loads(datos.decode("utf-8-sig")) if datos else None
        except ValueError:
            return None
        return m if isinstance(m, dict) and (m.get("Archivos") or m.get("Components")) else None


# ------------------------------------------------------------------ manifiestos (nuevo y viejos)
def ruta_valida(rel: str) -> bool:
    partes = rel.split("/")
    return (rel.startswith(RAICES) and "\\" not in rel and ":" not in rel
            and not any(p in ("", ".", "..") or p != p.rstrip(". ") for p in partes) and rel.lower() not in INTOCABLES)


def archivos_de(m: dict) -> dict[str, dict]:
    """{destino dentro de ~/.gemini: {Origen, SHA256, ...}} de un manifiesto nuevo o de uno de la 2.x/3.x."""
    salida = {}
    if m.get("Archivos"):
        lista = m["Archivos"]
    else:
        lista = []
        for c in m.get("Components") or []:
            rel = str(c.get("RelativePath") or "").replace("\\", "/")
            dst = str(c.get("TargetRelative") or "").replace("\\", "/")
            sha = c.get("SHA256")
            if c.get("Type") == "Skill":
                rel, dst, sha = f"{rel.rstrip('/')}/SKILL.md", f"{dst.rstrip('/')}/SKILL.md", c.get("SkillSHA256")
            elif c.get("Type") == "Template":
                dst = dst.replace(".template", "_oficial")
            lista.append({"Origen": rel, "Destino": dst, "SHA256": sha, "Conservar": bool(c.get("Preserve"))})
    ajenos = set((m.get("Instalado") or {}).get("Ajenos") or [])
    for a in lista:
        dst, sha = str(a.get("Destino") or ""), str(a.get("SHA256") or "").upper()
        if a.get("Origen") and len(sha) == 64 and ruta_valida(dst) and dst not in ajenos:
            salida[dst] = {**a, "SHA256": sha}
    return salida


def manifiesto_base() -> dict:
    """El manifiesto de lo que hay INSTALADO de verdad. El actualizador 3.x, al dar el salto, ya ha puesto el nuevo en su
    sitio sin instalar los archivos: el bueno lo dejo en su copia (para eso esta el puente)."""
    m = leer_json(LOCAL_MANIFEST)
    if m.get("Instalado") or (m.get("Components") and not m.get("Archivos") and not m.get("Puente")):
        return m
    for copia in sorted(BACKUPS.glob("backup_previo_*"), reverse=True):
        viejo = leer_json(copia / REL_MANIFEST)
        if viejo.get("Instalado") or (viejo.get("Components") and not viejo.get("Archivos") and not viejo.get("Puente")):
            return viejo
    return {}


# ------------------------------------------------------------------ que hay que hacer
def hacer_plan(remoto: dict, base_m: dict, forzar: bool, instalar: bool) -> dict:
    nuevos, base = archivos_de(remoto), archivos_de(base_m)
    retirados = {d: h for d, h in (remoto.get("Retirados") or {}).items() if ruta_valida(d)}
    plan = {"nuevo": [], "actualizar": [], "retocado": [], "respetado": [], "ajeno": [], "retirar": [], "abandonado": [],
            "permiso": []}
    hay = {}
    for dst in nuevos:
        if os.path.isdir(larga(GEMINI / dst)):
            raise Parada(f"{dst} es una carpeta y Nova necesita ahi un archivo: apartala y repite")
        hay[dst] = huella_archivo(GEMINI / dst)
    # Una skill es de Nova si la trajo la version instalada o si tiene dentro algun archivo oficial. Si no, es del usuario
    de_nova = {m.group(1) for d in base if (m := RE_PROPIO.match(d))}
    de_nova |= {m.group(1) for d, a in nuevos.items() if (m := RE_PROPIO.match(d)) and hay[d]
                and (hay[d] == a["SHA256"] or hay[d][:16] in (a.get("Previas") or []))}

    for dst, a in nuevos.items():
        ruta, actual = GEMINI / dst, hay[dst]
        if actual == a["SHA256"]:
            if a.get("Ejecutable") and not WIN and not os.access(ruta, os.X_OK):
                plan["permiso"].append(dst)
            continue
        m = RE_PROPIO.match(dst)
        if m and m.group(1) not in de_nova and os.path.exists(larga(GEMINI / m.group(1))):
            plan["ajeno"].append(dst)
            continue
        if actual is None:
            plan["nuevo"].append(dst)
        elif actual == base.get(dst, {}).get("SHA256") or actual[:16] in (a.get("Previas") or []):
            plan["actualizar"].append(dst)
        elif a.get("Conservar") or dst.startswith("antigravity/memory/"):
            plan["respetado"].append(dst)
        elif not forzar and base.get(dst, {}).get("SHA256") == a["SHA256"]:
            plan["respetado"].append(dst)  # lo retocaste tu y el oficial sigue igual: no hace falta tocarlo
        else:
            plan["retocado"].append(dst)

    en_minusculas = {d.lower(): d for d in nuevos}
    # Solo se retira lo que trajo la version que tienes. Restos de versiones mas viejas se quedan: alguno sigue en uso
    for dst in sorted(base):
        if dst in nuevos or NO_RETIRAR.match(dst) or base[dst].get("Conservar"):
            continue
        ruta = GEMINI / dst
        actual = huella_archivo(ruta) if not os.path.isdir(larga(ruta)) else None
        if actual is None:
            continue
        otro = en_minusculas.get(dst.lower())
        if otro and os.path.exists(GEMINI / otro) and os.path.samefile(ruta, GEMINI / otro):
            continue  # solo cambia de mayusculas en el nombre y este disco no las distingue: es el mismo archivo
        limpio = actual == base[dst]["SHA256"] or actual[:16] in retirados.get(dst, [])
        plan["retirar" if limpio else "abandonado"].append(dst)
    # Copia vieja de las reglas en ~/.gemini/GEMINI.md (Nova 2.x): si no es la oficial, son reglas TUYAS y se quedan
    suelta = huella_archivo(GEMINI / "GEMINI.md")
    reglas = nuevos.get("config/GEMINI.md")
    if suelta and reglas:
        if suelta in (reglas["SHA256"], base.get("config/GEMINI.md", {}).get("SHA256")) or \
                suelta[:16] in (reglas.get("Previas") or []):
            plan["retirar"].append("GEMINI.md")
        else:
            plan["abandonado"].append("GEMINI.md")
    if instalar:
        por_origen = {a["Origen"]: a for a in nuevos.values()}
        plan["semillas"] = {d: por_origen[o] for d, o in SEMILLAS.items()
                            if o in por_origen and not (GEMINI / d).exists()}
    plan["archivos"] = nuevos
    return plan


def cuantos(plan: dict) -> int:
    return sum(len(plan.get(k) or ()) for k in ("nuevo", "actualizar", "retocado", "retirar", "permiso", "semillas"))


def contar_plan(plan: dict, copia: str | None = None) -> str:
    titulos = (
        ("retocado", "RETOCADOS POR TI y con version oficial nueva: se pone la oficial y la tuya queda guardada"
         + (f" en {copia}/tus_cambios/" if copia else " en la copia, en tus_cambios/")),
        ("respetado", "RETOCADOS POR TI que se quedan como los tienes (no hace falta cambiarlos)"),
        ("ajeno", "TUYOS con el mismo nombre que algo nuevo de Nova: se queda lo tuyo y lo de Nova no se instala"),
        ("abandonado", "Ya no son de Nova, pero los habias cambiado tu: se quedan donde estan"),
        ("retirar", "Retirados de Nova: se mueven a la copia"))
    lineas = [f"{len(plan['nuevo'])} nuevos, {len(plan['actualizar'])} actualizados, {len(plan['retocado'])} retocados por ti, "
              f"{len(plan['retirar'])} retirados"]
    for clave, titulo in titulos:
        if plan[clave]:
            lineas.append(f"{titulo}:")
            tope = 15 if copia is None else 10_000
            lineas += [f"   - {d}" for d in plan[clave][:tope]]
            if len(plan[clave]) > tope:
                lineas.append(f"   ... y {len(plan[clave]) - tope} mas")
    return "\n".join(lineas)


# ------------------------------------------------------------------ descargar y comprobar
def descargar(origen: Origen, archivos: list[dict]) -> None:
    """Trae TODO a una carpeta aparte y comprueba cada huella. Lo ya traido en un intento cortado se aprovecha."""
    crear_carpeta(DESCARGAS)
    faltan = {a["SHA256"]: a for a in archivos if huella_archivo(DESCARGAS / a["SHA256"][:32]) != a["SHA256"]}
    necesario = 3 * sum(int(a.get("Bytes") or 0) for a in archivos) + 50_000_000
    if shutil.disk_usage(ANTIGRAVITY).free < necesario:
        raise Parada(f"no hay sitio en el disco: hacen falta unos {necesario // 1_000_000} MB libres")

    def uno(a: dict) -> tuple[str, str] | None:
        datos = origen.pedir(a["Origen"])
        if datos is None:
            return a["Origen"], "red"
        if huella(datos) != a["SHA256"]:
            return a["Origen"], "huella"
        escribir(DESCARGAS / a["SHA256"][:32], con_lf(datos) if a.get("Ejecutable") else datos, asegurar=False)
        return None

    fallos, hechos = [], 0
    with concurrent.futures.ThreadPoolExecutor(8) as hilos:
        for r in hilos.map(uno, faltan.values()):
            hechos += 1
            if r:
                fallos.append(r)
            if not origen.carpeta and hechos % 200 == 0:
                print(f"[INFO] Descargados {hechos} de {len(faltan)}...")
    if fallos:
        malas = [r for r, por in fallos if por == "huella"]
        detalle = "\n".join(f"   - {r}" for r, _ in fallos[:10])
        if malas:
            raise Parada(f"{len(malas)} archivos no coinciden con su huella y no se instalan (puede que se este publicando "
                         f"una version ahora mismo: prueba en unos minutos):\n{detalle}")
        raise Parada(f"{len(fallos)} archivos no se pudieron traer:\n{detalle}", reintentar=True)


# ------------------------------------------------------------------ aplicar y deshacer
def marcar_a_medias(pendientes: list[str]) -> None:
    escribir_json(MEMORIA / "actualizacion_a_medias.json", {"fecha": ahora(), "pendientes": pendientes[:50]})


def limpiar_avisos(version: str) -> None:
    """El hook relanza la actualizacion si ve 'hay' o una marca de a medias: al acabar, ninguna de las dos."""
    (MEMORIA / "actualizacion_a_medias.json").unlink(missing_ok=True)
    escribir_json(MEMORIA / "actualizacion_disponible.json", {"fecha": ahora(), "hay": False, "version": version, "archivos": 0})


def respaldo_memoria(carpeta: Path) -> None:
    """De propina: la memoria no la toca nadie, pero asi la copia sirve para recuperarla."""
    if MEMORIA.is_dir():
        try:
            shutil.copytree(larga(MEMORIA), larga(carpeta / "antigravity" / "memory"), dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("chat_logs", "registros"))
        except (OSError, shutil.Error):
            print("[AVISO] Parte de tu memoria no se pudo copiar (archivo abierto). No importa: no se va a tocar.")


def aplicar(plan: dict, remoto: dict, base_m: dict) -> Path:
    archivos = plan["archivos"]
    escribe = {d: archivos[d] for k in ("nuevo", "actualizar", "retocado", "permiso") for d in plan[k]}
    escribe.update(plan.get("semillas") or {})
    local = {**{k: v for k, v in remoto.items() if k not in ("Components", "Instalado")},
             "Instalado": {"Fecha": ahora(), "Ajenos": plan["ajeno"]}}
    datos_local = (json.dumps(local, ensure_ascii=False) + "\n").encode("utf-8")

    carpeta = BACKUPS / f"backup_previo_{ahora('%Y%m%d_%H%M%S')}"
    n = 1
    while carpeta.exists():
        n += 1
        carpeta = carpeta.with_name(f"{carpeta.name.split('-')[0]}-{n}")
    crear_carpeta(carpeta)
    if not WIN:
        os.chmod(carpeta, 0o700)  # lleva copia de la memoria: solo para ti
    respaldo_memoria(carpeta)
    if base_m and leer_json(LOCAL_MANIFEST) != base_m:  # tras el salto desde la 3.x: que la copia lleve el que era de verdad
        escribir_json(LOCAL_MANIFEST, base_m)
    ops = []
    for dst in [*escribe, *plan["retirar"], REL_MANIFEST]:
        antes = huella_archivo(GEMINI / dst)
        if antes is not None:
            copiar(GEMINI / dst, carpeta / dst)
            if dst in plan["retocado"]:
                copiar(GEMINI / dst, carpeta / "tus_cambios" / dst)
        sha = None if dst in plan["retirar"] else (huella(datos_local) if dst == REL_MANIFEST else escribe[dst]["SHA256"])
        ops.append({"destino": dst, "antes": antes, "despues": sha})
    nuevas = set()
    for dst in escribe:
        p = (GEMINI / dst).parent
        while p != GEMINI and not p.exists():
            nuevas.add(p.relative_to(GEMINI).as_posix())
            p = p.parent
    registro = {"estado": "en_curso", "fecha": ahora(), "de": base_m.get("Version", ""), "a": remoto.get("Version", ""),
                "carpetas_nuevas": sorted(nuevas), "ops": ops}
    # A partir de aqui, si se corta, la siguiente ejecucion lo deshace con este registro
    escribir_json(carpeta / "registro.json", registro)
    marcar_a_medias(["actualizacion cortada"])
    try:
        corte = int(os.environ.get("NOVA_PRUEBAS_CORTE", "0")) if PRUEBAS else 0  # simula un apagon tras N archivos
        for i, (dst, a) in enumerate(escribe.items(), 1):
            datos = leer(DESCARGAS / a["SHA256"][:32])
            if datos is None or huella(datos) != a["SHA256"]:
                raise OSError(f"la descarga de {dst} se ha perdido")
            escribir(GEMINI / dst, datos, bool(a.get("Ejecutable")))
            if i == corte:
                os._exit(9)
        for dst in plan["retirar"]:  # su copia ya esta guardada
            os.unlink(larga(GEMINI / dst))
        for dst, a in escribe.items():
            if huella_archivo(GEMINI / dst) != a["SHA256"]:
                raise OSError(f"{dst} no quedo bien escrito")
        escribir(LOCAL_MANIFEST, datos_local)
    except (OSError, KeyboardInterrupt) as e:
        print("[AVISO] Algo ha fallado a mitad: vuelvo a dejarlo todo como estaba...")
        errores = deshacer(carpeta)
        if errores:
            raise Parada(f"{e}. Y no pude deshacer {len(errores)} archivos (se repetira en la proxima ejecucion): "
                         + ", ".join(errores[:5]), reintentar=True) from None
        raise Parada(f"{str(e) or 'cancelado'}. Todo sigue como estaba", reintentar=isinstance(e, OSError)) from None
    registro["estado"] = "completa"
    escribir_json(carpeta / "registro.json", registro)
    escribir(carpeta / "INFORME.md", (f"# Nova v{registro['de'] or '?'} -> v{registro['a']} ({ahora()})\n\n"
             f"{contar_plan(plan, carpeta.name)}\n\nPara volver atras: python actualizar_nova.py --volver "
             f"{carpeta.name}\n").encode("utf-8"))
    shutil.rmtree(DESCARGAS, ignore_errors=True)
    return carpeta


def deshacer(carpeta: Path) -> list[str]:
    """Deja cada archivo como estaba antes. Vale a mitad de camino y se puede repetir. Lo que hayas editado DESPUES de la
    actualizacion se guarda en editado_despues/. Devuelve lo que no se pudo."""
    registro, errores = leer_json(carpeta / "registro.json"), []
    for op in reversed(registro.get("ops") or []):
        dst, ruta = op["destino"], GEMINI / op["destino"]
        try:
            copia = leer(carpeta / dst) if op["antes"] else None
            if op["antes"] and (copia is None or huella(copia) != op["antes"]):
                errores.append(f"{dst} (su copia no esta o ha cambiado)")
                continue
            datos = leer(ruta)
            if datos == copia:
                continue
            if datos is not None and huella(datos) not in (op["antes"], op["despues"]):
                copiar(ruta, carpeta / "editado_despues" / dst)
            if copia is None:
                os.unlink(larga(ruta))
            else:
                escribir(ruta, copia)
                shutil.copystat(larga(carpeta / dst), larga(ruta))
        except OSError as e:
            errores.append(f"{dst} ({e.__class__.__name__})")
    for c in sorted(registro.get("carpetas_nuevas") or [], reverse=True):
        try:
            os.rmdir(larga(GEMINI / c))  # solo si ha quedado vacia
        except OSError:
            pass
    if not errores:
        registro["estado"] = "revertida"
        escribir_json(carpeta / "registro.json", registro)
    return errores


def copias(estado: str) -> list[Path]:
    """Copias con registro en ese estado, la mas reciente primero."""
    return [c for c in sorted(BACKUPS.glob("backup_previo_*"), reverse=True)
            if leer_json(c / "registro.json").get("estado") == estado]


def recuperar_corte() -> None:
    for c in copias("en_curso"):
        print(f"[RECUPERAR] La actualizacion anterior se corto a medias: deshago lo que dejo ({c.name})...")
        errores = deshacer(c)
        if errores:
            raise Parada("no pude deshacer la actualizacion cortada (cierra Antigravity y repite): " + ", ".join(errores[:5]),
                         reintentar=True)


# ------------------------------------------------------------------ despues de aplicar
def lanzar(script: Path, *args: str) -> None:
    if script.exists():
        subprocess.run([sys.executable, str(script), *args], check=False)


def doctor(*args: str, carpeta: Path | None = None) -> None:
    if PRUEBAS and "--estructura" not in args:
        return
    lanzar((carpeta or ANTIGRAVITY) / "scripts" / "nova_doctor.py", "--reparar", *args)


def reparar_arranque_windows() -> None:
    if not WIN or PRUEBAS or os.environ.get("NOVA_DOCTOR_SIN_PS"):
        return
    vbs = ANTIGRAVITY / "scripts" / "start_session_guard.vbs"
    inicio = Path(os.environ.get("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs/Startup"
    if vbs.is_file() and inicio.is_absolute() and inicio.is_dir():
        shutil.copy2(vbs, inicio / "Nova_SessionGuard.vbs")
        subprocess.Popen(["wscript.exe", str(vbs)], close_fds=True)


def numeros(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", str(version or "")))


def comprobar_que_no_es_vieja(remoto: dict) -> None:
    """Quien prueba una version aun sin publicar no debe volver a la publicada por pedir 'busca actualizaciones'."""
    mia = numeros(manifiesto_base().get("Version", ""))
    if not remoto.get("Archivos") or (mia and numeros(remoto.get("Version", "")) < mia):
        raise Parada(f"la version publicada (v{remoto.get('Version', '?')}) es mas antigua que la tuya: no se cambia nada")


def renovar_actualizador(origen: Origen, remoto: dict) -> bool:
    """Si hay actualizador nuevo, se pone el primero y hace el el resto: asi mandan siempre las reglas de la version nueva."""
    a = archivos_de(remoto).get(REL_ACTUALIZADOR)
    yo = GEMINI / REL_ACTUALIZADOR
    if not a or os.environ.get("NOVA_REEJECUTADO") or Path(__file__).resolve() != yo.resolve() or \
            huella_archivo(yo) == a["SHA256"]:
        return False
    base = archivos_de(manifiesto_base()).get(REL_ACTUALIZADOR, {})
    descargar(origen, [a])
    if huella_archivo(yo) != base.get("SHA256") and (huella_archivo(yo) or "")[:16] not in (a.get("Previas") or []):
        copia = BACKUPS / "actualizador_retocado" / f"actualizar_nova_{ahora('%Y%m%d_%H%M%S')}.py"
        copiar(yo, copia)
        print(f"[INFO] Habias retocado el actualizador: tu version queda en backups/{copia.parent.name}/{copia.name}")
    escribir(yo, leer(DESCARGAS / a["SHA256"][:32]) or b"")
    return True


# ------------------------------------------------------------------ ordenes
def preparar(origen: Origen, forzar: bool, instalar: bool) -> tuple[dict, dict, dict]:
    remoto = origen.manifiesto()
    if remoto is None:
        raise Parada("no encuentro el manifiesto de Nova en esa carpeta (descarga incompleta)" if origen.carpeta else
                     "no se pudo conectar con GitHub para buscar actualizaciones (revisa tu conexion)")
    if int(remoto.get("Formato") or 0) > FORMATO:
        raise Parada("esta version de Nova necesita un actualizador mas nuevo: vuelve a ejecutar el instalador oficial")
    if not instalar:
        comprobar_que_no_es_vieja(remoto)
    if not archivos_de(remoto):
        raise Parada("el manifiesto recibido no trae ningun archivo valido")
    base_m = manifiesto_base()
    return remoto, base_m, hacer_plan(remoto, base_m, forzar, instalar)


def actualizar(forzar: bool = False, carpeta: str | None = None) -> int:
    instalar = carpeta is not None
    try:
        origen = Origen(carpeta)
        with candado():
            recuperar_corte()
            doctor("--estructura", carpeta=origen.carpeta if instalar else None)  # enlaces viejos: si no, se escribiria a traves
            remoto = None if instalar else origen.manifiesto()
            if remoto:
                comprobar_que_no_es_vieja(remoto)
            if not remoto or not renovar_actualizador(origen, remoto):
                return _actualizar(origen, forzar, instalar)
    except Parada as e:
        print(f"[ALTO] {e}")
        if e.reintentar and not instalar:  # el hook reintenta contra GitHub, no contra la carpeta del instalador
            marcar_a_medias([str(e).splitlines()[0]])
        return 1 if any(x in str(e) for x in ("conectar", "en marcha", "mas antigua")) else 2
    print("[INFO] Actualizador renovado: sigo con la version nueva...", flush=True)
    return subprocess.run([sys.executable, str(GEMINI / REL_ACTUALIZADOR), *sys.argv[1:]],
                          env={**os.environ, "NOVA_REEJECUTADO": "1"}, check=False).returncode


def _actualizar(origen: Origen, forzar: bool, instalar: bool) -> int:
    remoto, base_m, plan = preparar(origen, forzar, instalar)
    version, antes = remoto.get("Version", "?"), base_m.get("Version", "")
    (MEMORIA / "actualizacion_pausada.json").unlink(missing_ok=True)  # la pide el usuario: se acabo la pausa
    al_dia = not cuantos(plan)
    if al_dia and base_m.get("Instalado") and base_m.get("Version") == version:
        limpiar_avisos(version)
        print(f"[OK] Ya tienes la version mas reciente de Nova (v{version}).")
        if plan["respetado"]:
            print(f"[INFO] {len(plan['respetado'])} archivos retocados por ti se quedan como los tienes "
                  "(con --force vuelven a la version oficial, con copia).")
        if not instalar:
            doctor()
        return 0
    print(f"[ACTUALIZADOR] Nova v{version}" + (f" (tenias v{antes})" if antes else "") + f": {cuantos(plan)} cambios. "
          "Descargo y compruebo todo antes de tocar nada...", flush=True)
    archivos = plan["archivos"]
    descargar(origen, [archivos[d] for k in ("nuevo", "actualizar", "retocado", "permiso") for d in plan[k]]
              + list((plan.get("semillas") or {}).values()))
    copia = aplicar(plan, remoto, base_m)
    limpiar_avisos(version)
    # El hook lo puede ensenar en el chat: en segundo plano nadie ve lo que se imprime aqui
    escribir_json(MEMORIA / "actualizacion_resultado.json", {
        "fecha": ahora(), "de": antes, "a": version, "copia": copia.name, "avisado": False,
        **{k: plan[k] for k in ("retocado", "respetado", "ajeno", "abandonado")}, "retirados": len(plan["retirar"])})
    if not instalar:  # en la instalacion, de esto se encarga el instalador (con el Python propio de Nova ya montado)
        lanzar(GEMINI / "nova_core" / "instalar_hooks.py")
        reparar_arranque_windows()
        doctor()
    print(f"[OK] Nova v{version} lista: {contar_plan(plan, 'backups/' + copia.name)}")
    print("[SEGURIDAD] Tu memoria, tu perfil, tus claves y tus proyectos no se han tocado.")
    if not instalar:
        print(f"[INFO] Cierra y abre Antigravity. Si algo no te convence: --volver {copia.name}")
    return 0


def ensayo(forzar: bool = False, carpeta: str | None = None) -> int:
    try:
        remoto, base_m, plan = preparar(Origen(carpeta), forzar, carpeta is not None)
    except Parada as e:
        print(f"[ALTO] {e}")
        return 1
    if copias("en_curso"):
        print("[AVISO] Hay una actualizacion cortada a medias: al actualizar, primero se deshace.")
    print(f"[ENSAYO] De v{base_m.get('Version', '?')} a v{remoto.get('Version', '?')}. No se ha cambiado nada.")
    print(contar_plan(plan))
    return 0


def check_updates() -> int:
    try:
        remoto, base_m, plan = preparar(Origen(), False, False)
    except Parada as e:
        escribir_json(MEMORIA / "actualizacion_disponible.json", {"fecha": ahora(), "hay": False, "version": "", "archivos": 0})
        print(f"[AVISO] {str(e)[:1].upper()}{str(e)[1:]}.")
        return 1
    version, n = remoto.get("Version", "?"), cuantos(plan)
    pausada = leer_json(MEMORIA / "actualizacion_pausada.json").get("version") == version
    escribir_json(MEMORIA / "actualizacion_disponible.json",
                  {"fecha": ahora(), "hay": bool(n) and not pausada, "version": version, "archivos": n})
    if not n:
        print(f"[AL_DIA] Tienes la version mas reciente (v{version}).")
    elif pausada:
        print(f"[PAUSADA] Volviste atras desde la v{version}: no se ofrece sola. Para ponerla: python actualizar_nova.py")
    else:
        print(f"[NOVEDAD] Hay parches disponibles: v{version} ({n} archivos). Tu version: v{base_m.get('Version', '?')}.")
    return 0


def ver_copias() -> int:
    lista = [(c, leer_json(c / "registro.json")) for c in sorted(BACKUPS.glob("backup_previo_*"), reverse=True)]
    lista = [(c, r) for c, r in lista if r]
    for c, r in lista:
        print(f"  {c.name}  v{r.get('de') or '?'} -> v{r.get('a')}  {r.get('estado')}  ({len(r.get('ops') or [])} archivos)")
    if not lista:
        print("[INFO] No hay copias a las que volver.")
    return 0


def volver(nombre: str | None = None) -> int:
    try:
        with candado():
            validas = copias("en_curso") + copias("completa")
            if not validas:
                raise Parada("no hay ninguna actualizacion que deshacer")
            if nombre and nombre not in {c.name for c in validas}:
                raise Parada(f"no encuentro la copia {nombre} (mira --copias)")
            # Se deshacen en orden, de la ultima a la pedida: cada copia solo sabe volver al paso anterior
            objetivo, quitada = nombre or validas[0].name, ""
            for c in sorted(validas, reverse=True):
                r = leer_json(c / "registro.json")
                if any(o["destino"] == "nova_core/instalar_hooks.py" and not o["antes"] for o in r["ops"]):
                    lanzar(GEMINI / "nova_core" / "instalar_hooks.py", "--quitar")  # se va Nova entera: sus hooks tambien
                errores = deshacer(c)
                if errores:
                    raise Parada("no se pudo deshacer todo (cierra Antigravity y repite): " + ", ".join(errores[:8]))
                print(f"[OK] Deshecha v{r.get('de') or '?'} -> v{r.get('a')} ({c.name})")
                if (c / "editado_despues").is_dir():
                    print(f"[INFO] Lo que editaste despues de actualizar queda en backups/{c.name}/editado_despues/")
                # Sin esto, el hook veria una copia reciente y volveria a actualizar solo
                quitada = quitada or r.get("a", "")  # la mas nueva es la que se dejaria de ofrecer
                limpiar_avisos(quitada)
                escribir_json(MEMORIA / "actualizacion_pausada.json", {"fecha": ahora(), "version": quitada})
                if c.name == objetivo:
                    break
    except Parada as e:
        print(f"[ALTO] {e}")
        return 1
    lanzar(GEMINI / "nova_core" / "instalar_hooks.py")
    print("[OK] Nova ha vuelto a la version anterior. Cierra y abre Antigravity.")
    return 0


def main(args: list[str]) -> int:
    for salida in (sys.stdout, sys.stderr):
        try:
            salida.reconfigure(errors="replace")  # consolas de Windows sin UTF-8
        except (AttributeError, ValueError):
            pass

    def valor(opcion: str) -> str | None:
        i = args.index(opcion) + 1
        return args[i] if i < len(args) and not args[i].startswith("--") else None

    forzar = "--force" in args
    if "--copias" in args:
        return ver_copias()
    if "--volver" in args:
        return volver(valor("--volver"))
    carpeta = None
    if "--instalar" in args:
        carpeta = valor("--instalar")
        if not carpeta:
            print("[ALTO] Falta la carpeta: --instalar CARPETA")
            return 1
    if "--ensayo" in args:
        return ensayo(forzar, carpeta)
    if "--check" in args:
        return check_updates()
    return actualizar(forzar, carpeta)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
