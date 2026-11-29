"""
Nova Agent - Actualizador Oficial Anti-Roturas v3 (Windows / macOS / Linux)
===========================================================================
Creado por Saul Alexander Martinez Rivas (@Luaz2021)

Trae los parches oficiales desde GitHub (manifest_master.json) SIN tocar lo privado del usuario:
  - Compara archivo por archivo con SHA-256: solo baja lo que cambio (aunque el numero de version no cambie).
  - Verifica el SHA-256 de cada descarga: si no coincide, NO se escribe (nada a medias ni manipulado).
  - Antes de pisar un archivo guarda la copia en ~/.gemini/antigravity/backups/backup_previo_<fecha>/.
  - Nunca toca: memory/ (tasks.md, napkin.md, perfil_usuario.json, lecciones...), claves, hooks.json ni config.json,
    ni archivos marcados "Preserve" que ya existan (p. ej. la memoria de disenos de la biblioteca).
  - Las plantillas de memoria se guardan como *_oficial.md al lado de las del usuario.
  - Si cambian los hooks, vuelve a registrarlos en ~/.gemini/config/hooks.json (sin borrar hooks ajenos).

Compatibilidad con Nova v2.x: el actualizador viejo solo entiende Rule/Config/Script/Skill/Template y se
actualiza a si mismo a esta version; lo demas (tipo "File") lo trae esta version la siguiente vez que se pida.

Uso:
  python actualizar_nova.py --check   (solo comprobar si hay novedades)
  python actualizar_nova.py           (actualizar con copia de seguridad previa)
  python actualizar_nova.py --force   (revisa y repara todos los archivos)
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

REPO_RAW_URL = os.environ.get("NOVA_REPO_RAW_URL", "https://raw.githubusercontent.com/Luaz2021/Nova-Agent-Core-Demo/main")
MANIFEST_NAME = "manifest_master.json"
GEMINI = Path.home() / ".gemini"
ANTIGRAVITY = GEMINI / "antigravity"
LOCAL_MANIFEST = ANTIGRAVITY / MANIFEST_NAME
BACKUPS = ANTIGRAVITY / "backups"
# Nunca se escriben desde el actualizador (datos y ajustes del usuario)
INTOCABLES = {ANTIGRAVITY / "memory" / "perfil_usuario.json", GEMINI / "config" / "secrets.env",
              GEMINI / "config" / "hooks.json", GEMINI / "config" / "config.json", GEMINI / "config" / "mcp_config.json"}


def _get(ruta_relativa: str, timeout: int = 20) -> bytes | None:
    ruta = ruta_relativa.replace("\\", "/").lstrip("/")
    if REPO_RAW_URL.startswith("file://"):  # pruebas locales: NOVA_REPO_RAW_URL=file:///ruta/al/repo
        try:
            return (Path(REPO_RAW_URL[7:].lstrip("/") if os.name == "nt" else REPO_RAW_URL[7:]) / ruta).read_bytes()
        except OSError:
            return None
    import time
    for intento in range(3):  # v3.2: fallos de red puntuales -> se reintenta aqui mismo (antes quedaba "para la proxima vez")
        try:
            req = urllib.request.Request(f"{REPO_RAW_URL}/{ruta}", headers={"User-Agent": "Nova-Agent-Updater"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                if resp.status == 200:
                    return resp.read()
                if resp.status == 404:
                    return None
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except Exception:
            pass
        time.sleep(2 * (intento + 1))
    return None


def fetch_remote_json(endpoint: str) -> dict | None:
    datos = _get(endpoint)
    try:
        return json.loads(datos.decode("utf-8-sig")) if datos else None
    except ValueError:
        return None


def sha256_bytes(datos: bytes) -> str:
    return hashlib.sha256(datos).hexdigest().upper()


def sha256_file(path: Path) -> str:
    try:
        return sha256_bytes(path.read_bytes())
    except OSError:
        return ""


def sha256_file_lf(path: Path) -> str:
    """v3.2: firma con saltos de linea LF (como la calcula el manifiesto). Antes los .ps1/.bat/.vbs, que en Windows
    se guardan con CRLF, nunca coincidian y se volvian a bajar en CADA actualizacion."""
    try:
        datos = path.read_bytes()
    except OSError:
        return ""
    if b"\0" not in datos[:8000]:
        datos = datos.replace(b"\r\n", b"\n")
    return sha256_bytes(datos)


def leer_manifest_local() -> dict:
    try:
        return json.loads(LOCAL_MANIFEST.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def plan_de_componente(comp: dict) -> tuple[str, Path, str, bool] | None:
    """(ruta en el repo, destino local, sha esperado, preservar) de un componente; None si no aplica."""
    tipo = comp.get("Type")
    rel = str(comp.get("RelativePath") or "").replace("\\", "/")
    destino_rel = str(comp.get("TargetRelative") or "").replace("\\", "/")
    esperado = str(comp.get("SHA256") or "").upper()
    if not rel or not destino_rel or Path(destino_rel).is_absolute() or ".." in Path(destino_rel).parts:
        return None
    if tipo == "Skill":  # entrada heredada de v2 (carpeta) -> su SKILL.md; el SHA del SKILL.md va en SkillSHA256
        rel, destino_rel = f"{rel.rstrip('/')}/SKILL.md", f"{destino_rel.rstrip('/')}/SKILL.md"
        esperado = str(comp.get("SkillSHA256") or "").upper()
    elif tipo == "Template":  # nunca pisa la nota del usuario: la version oficial va al lado
        nombre = Path(destino_rel).name
        if nombre == "perfil_usuario.json":
            return None
        destino_rel = str(Path(destino_rel).with_name(nombre.replace(".template", "_oficial"))).replace("\\", "/")
    destino = GEMINI / destino_rel
    if destino in INTOCABLES:
        return None
    return rel, destino, esperado, bool(comp.get("Preserve"))


def comprobar(forzar: bool = False) -> tuple[dict | None, list]:
    """(manifiesto remoto, cambios [(comp, rel, destino, esperado)])."""
    remoto = fetch_remote_json(MANIFEST_NAME)
    if not remoto:
        return None, []
    cambios = []
    for comp in remoto.get("Components", []):
        plan = plan_de_componente(comp)
        if not plan:
            continue
        rel, destino, esperado, preservar = plan
        existe = destino.exists()
        if preservar and existe:
            continue
        if forzar or not existe or (esperado and esperado not in (sha256_file(destino), sha256_file_lf(destino))):
            cambios.append((comp, rel, destino, esperado))
    return remoto, cambios


def respaldar(destino: Path, carpeta: Path) -> None:
    if destino.is_file():
        copia = carpeta / destino.relative_to(GEMINI)
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(destino, copia)


def respaldo_memoria(carpeta: Path) -> None:
    mem = ANTIGRAVITY / "memory"
    if mem.exists():
        shutil.copytree(mem, carpeta / "antigravity" / "memory", dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("chat_logs", "registros"))




def doctor(*args: str) -> None:
    """v3.2: el Nova Doctor multiplataforma repara lo que el parche solo no puede (enlaces viejos, carpeta rota
    de la v3.1, librerias, hooks). Si aun no existe (primer parche), no pasa nada: llega en este mismo parche."""
    script = ANTIGRAVITY / "scripts" / "nova_doctor.py"
    if script.exists():
        subprocess.run([sys.executable, str(script), "--reparar", *args], check=False)


def reparar_arranque_windows() -> None:
    if os.name != 'nt' or os.environ.get("NOVA_DOCTOR_SIN_PS"):  # v3.4: en pruebas no se toca el Inicio ni se lanza nada
        return
    # (v3.2: la carpeta rota de la v3.1 la rescata ahora nova_doctor.py; aqui solo el arranque del guardian)
    vbs = ANTIGRAVITY / 'scripts' / 'start_session_guard.vbs'
    startup = Path(os.environ.get('APPDATA', '')) / 'Microsoft/Windows/Start Menu/Programs/Startup/Nova_SessionGuard.vbs'
    if vbs.is_file() and startup.parent.is_dir():
        shutil.copy2(vbs, startup)
        subprocess.Popen(['wscript.exe', str(vbs)], close_fds=True)


def registrar_hooks() -> None:
    script = GEMINI / "nova_core" / "instalar_hooks.py"
    if script.exists():
        subprocess.run([sys.executable, str(script)], check=False)


def apply_update(forzar: bool = False) -> int:
    doctor("--estructura")  # v3.2: ANTES de bajar: quita enlaces rotos y rescata la carpeta rota (si no, fallan las escrituras)
    remoto, cambios = comprobar(forzar)
    if remoto is None:
        print("[AVISO] No se pudo conectar con GitHub para buscar actualizaciones (revisa tu conexion).")
        return 1
    ver_r, ver_l = remoto.get("Version", "?"), leer_manifest_local().get("Version", "1.0")
    LOCAL_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    if not cambios:
        LOCAL_MANIFEST.write_text(json.dumps(remoto, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[OK] Ya tienes la version mas reciente de Nova Agent (v{ver_r}). No hay parches pendientes.")
        doctor()  # v3.2: aunque no haya parche, se revisa y repara la instalacion
        return 0

    print("----------------------------------------------------------------------")
    print(f"[ACTUALIZADOR] Parche disponible: v{ver_r} (tenias v{ver_l}) | {len(cambios)} archivos nuevos o cambiados")
    print("----------------------------------------------------------------------")
    carpeta = BACKUPS / f"backup_previo_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"
    carpeta.mkdir(parents=True, exist_ok=True)
    respaldo_memoria(carpeta)
    print(f"[OK] Copia de seguridad creada en: backups/{carpeta.name}")

    escritos, fallidos, nuevas_skills, hooks_tocados, auto = 0, [], [], False, False
    for comp, rel, destino, esperado in cambios:
        datos = _get(rel)
        if datos is None:
            fallidos.append(rel)
            continue
        if esperado and esperado not in {sha256_bytes(datos), sha256_bytes(datos.replace(b'\r\n', b'\n')), sha256_bytes(datos.replace(b'\n', b'\r\n'))}:
            fallidos.append(f"{rel} (la firma SHA-256 no coincide: no se instala)")
            continue
        es_nueva = not destino.exists()
        try:
            respaldar(destino, carpeta)
            destino.parent.mkdir(parents=True, exist_ok=True)
            tmp = destino.with_name(destino.name + ".nova_tmp")
            tmp.write_bytes(datos)
            os.replace(tmp, destino)
            escritos += 1
        except OSError as e:
            fallidos.append(f"{rel} ({e})")
            continue
        if comp.get("Type") == "Skill" and es_nueva:
            nuevas_skills.append(comp.get("Name", rel))
        if rel.startswith("nova_core/"):
            hooks_tocados = True
        if rel == "scripts/actualizar_nova.py":
            auto = True

    a_medias = ANTIGRAVITY / "memory" / "actualizacion_a_medias.json"
    if not fallidos:
        LOCAL_MANIFEST.write_text(json.dumps(remoto, indent=2, ensure_ascii=False), encoding="utf-8")
        a_medias.unlink(missing_ok=True)
    else:  # v3.2: el hook de turno la termina SOLO en segundo plano (el usuario ya dijo que si)
        try:
            a_medias.parent.mkdir(parents=True, exist_ok=True)
            a_medias.write_text(json.dumps({"fecha": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                                            "pendientes": fallidos[:50]}), encoding="utf-8")
        except OSError:
            pass
    if hooks_tocados:
        registrar_hooks()
    reparar_arranque_windows()
    if auto and not os.environ.get("NOVA_REEJECUTADO"):
        # v3.2: el actualizador se actualizo a si mismo -> se vuelve a lanzar SOLO con la version nueva (una vez)
        print("[INFO] El actualizador se actualizo a si mismo: sigo con la version nueva...")
        os.environ["NOVA_REEJECUTADO"] = "1"
        return subprocess.run([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]], check=False).returncode
    doctor()  # v3.2: revision y reparacion completa despues del parche

    print(f"[OK] Parche v{ver_r} aplicado: {escritos} archivos actualizados.")
    if nuevas_skills:
        print(f"[INFO] Nuevas skills ({len(nuevas_skills)}): {', '.join(nuevas_skills[:6])}")
    if fallidos:
        print(f"[AVISO] {len(fallidos)} archivos no se pudieron traer: Nova lo reintentara sola en segundo plano:")
        for f in fallidos[:10]:
            print(f"   - {f}")
    if hooks_tocados:
        print("[INFO] Reglas automaticas (hooks) actualizadas: cierra y abre Antigravity para activarlas.")
    if auto:
        print("[INFO] El actualizador se actualizo a si mismo: ejecutalo otra vez para revisar el resto con la version nueva.")
    print("[SEGURIDAD] Tus notas (memory/), tu perfil y tus claves no se han tocado.")
    return 0 if not fallidos else 2


def check_updates() -> int:
    remoto, cambios = comprobar()
    try:  # v3.2: el hook de turno lo lee y Nova ofrece la actualizacion en el chat
        (ANTIGRAVITY / "memory").mkdir(parents=True, exist_ok=True)
        (ANTIGRAVITY / "memory" / "actualizacion_disponible.json").write_text(json.dumps({
            "fecha": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "hay": bool(remoto and cambios),
            "version": (remoto or {}).get("Version", ""), "archivos": len(cambios)}), encoding="utf-8")
    except OSError:
        pass
    if remoto is None:
        print("[AVISO] No se pudo conectar con GitHub para buscar actualizaciones (revisa tu conexion).")
        return 1
    if cambios:
        print(f"[NOVEDAD] Hay parches disponibles: v{remoto.get('Version', '?')} ({len(cambios)} archivos). "
              f"Tu version: v{leer_manifest_local().get('Version', '1.0')}.")
    else:
        print(f"[AL_DIA] Tienes la version mas reciente (v{remoto.get('Version', '?')}).")
    return 0


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(check_updates())
    sys.exit(apply_update(forzar="--force" in sys.argv))
