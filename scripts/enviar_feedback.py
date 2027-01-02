"""
Mensajes al creador de Nova (Windows, macOS y Linux)
====================================================
  enviar_feedback.py mensaje "texto"                        /creador: lo manda en el momento
  enviar_feedback.py skill "nombre" "descripcion"           /compartir-skill: lo manda en el momento
  enviar_feedback.py fix "que pasaba" "causa" "solucion"    /reportar-fallo: lo PREPARA con los cambios hechos a Nova
  enviar_feedback.py fix --archivo informe.md               lo mismo, con el texto ya escrito en un archivo
  enviar_feedback.py fix --enviar                           manda el que se preparo, cuando el usuario lo ha revisado
  enviar_feedback.py informe [--enviar]                     /enviar-informe

Se manda con la sesion de GitHub CLI (gh) del usuario y solo se dice [ENVIADO] si GitHub devuelve el numero del aviso. Sin gh o
sin sesion NO se envia: queda guardado en un archivo y se abre el formulario, donde falta pulsar el boton.
Lo que se manda es PUBLICO: antes se quitan rutas de usuario, correos, IPs locales y claves.
Salida: 0 = enviado (o preparado, sin --enviar); 2 = falta algo; 3 = NO enviado.
"""

from __future__ import annotations
import difflib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

import actualizar_nova as act

REPO = "Luaz2021/Nova-Agent-Core-Demo"
REPO_URL = f"https://github.com/{REPO}"
MEMORIA = act.MEMORIA
CARPETA = MEMORIA / "para_el_creador"
ETIQUETAS = {"mensaje": "buzon-creador", "skill": "skill-comunitaria", "fallo": "napkin-crowd", "informe": "informe-uso",
             "sugerencia": "sugerencia"}
TOPE = 60_000  # GitHub admite 65.536 letras por aviso
TOPE_ENLACE = 7_000  # y unas 8.000 en la direccion del formulario
CODIGO = re.compile(r"^(antigravity/(scripts|herramientas|clonador)|nova_core)/.+\.(py|sh|ps1|bat|vbs|js|mjs|html|css)$")


def _limpio(texto: str) -> str:
    """Quita lo privado: la carpeta del usuario (aunque lleve espacios), correos, IPs locales y claves."""
    casa = str(Path.home())
    for forma in {casa, casa.replace("\\", "/"), casa.replace("\\", "\\\\")}:
        texto = re.sub(re.escape(forma), "<USER_HOME>", texto, flags=re.I if act.WIN else 0)
    texto = re.sub(r"(?i)\b[a-z]:[\\/]+users[\\/]+[^\\/\s\"']+", "<USER_HOME>", texto)
    texto = re.sub(r"/(Users|home)/[^/\s\"']+", "<USER_HOME>", texto)
    texto = re.sub(r"\b(192\.168|10\.\d+|172\.(1[6-9]|2\d|3[01]))\.\d+\.\d+\b", "<LOCAL_IP>", texto)
    texto = re.sub(r"AIza[\w-]{35}|sk-[\w-]{20,}|gh[a-z]_\w{30,}|github_pat_\w{30,}|\b\d{8,10}:[\w-]{35}|xox[a-z]-[\w-]{10,}",
                   "<REDACTED_KEY>", texto)
    texto = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "<EMAIL>", texto)
    return re.sub(r"(?i)\b(token|clave|password|contrase[nñ]a|secret|api[_-]?key)(\s*[:=]\s*)(['\"]?)[^\s'\"(){}\[\],]{6,}\3",
                  r"\1\2<REDACTED>", texto)


# ------------------------------------------------------------------ enviar de verdad
def programa_gh() -> str | None:
    if act.PRUEBAS:  # en pruebas, nunca el gh de verdad
        return os.environ.get("NOVA_PRUEBAS_GH")
    # Una app de macOS abierta desde el Dock no ve la carpeta de Homebrew
    return shutil.which("gh") or next((r for r in ("/opt/homebrew/bin/gh", "/usr/local/bin/gh") if os.access(r, os.X_OK)), None)


def _gh(gh: str, *args: str, entrada: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([gh, *args], input=entrada, stdin=None if entrada is not None else subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def entregar(tipo: str, titulo: str, cuerpo: str) -> int:
    titulo, cuerpo = _limpio(titulo)[:120], _limpio(cuerpo)
    CARPETA.mkdir(parents=True, exist_ok=True)
    copia = CARPETA / f"{time.strftime('%Y%m%d_%H%M%S')}_{tipo}.md"
    copia.write_text(f"# {titulo}\n\n{cuerpo}\n", encoding="utf-8")
    if len(cuerpo) > TOPE:
        cuerpo = cuerpo[:TOPE] + "\n```\n\n(Recortado: el resto esta en el archivo que guarda el usuario.)"
    gh, motivo = programa_gh(), "no tienes GitHub CLI (gh), que es lo que permite mandarlo directo"
    if gh:
        try:
            sesion = _gh(gh, "api", "user", "--jq", ".login").returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            sesion = False
        motivo = "GitHub CLI no tiene tu sesion o no hay conexion (gh auth login)"
        if sesion:
            datos = json.dumps({"title": titulo, "body": cuerpo, "labels": [ETIQUETAS[tipo]]})
            try:
                r = _gh(gh, "api", f"repos/{REPO}/issues", "--method", "POST", "--input", "-", entrada=datos)
                aviso = json.loads(r.stdout) if r.returncode == 0 else {}
            except subprocess.TimeoutExpired:
                print(f"[SIN CONFIRMAR] GitHub no ha contestado y puede que haya llegado. Miralo antes de repetir: {REPO_URL}/issues")
                return 3
            except (OSError, ValueError):
                aviso = {}
            if aviso.get("number") and aviso.get("html_url"):
                print(f"[ENVIADO] Aviso n. {aviso['number']}: {aviso['html_url']}")
                return 0
            motivo = "GitHub no lo ha aceptado"
    print(f"[NO ENVIADO] Motivo: {motivo}.")
    print(f"Guardado en: {copia}")
    print("Para que llegue, una de estas dos: pulsa 'Create' en el formulario que se abre (hace falta cuenta de GitHub), "
          "o pasale ese archivo al creador.")
    corto = cuerpo
    while len(urllib.parse.quote(corto)) > TOPE_ENLACE:
        corto = corto[:int(len(corto) * .8)]
    if corto != cuerpo:
        corto += "\n\n(Recortado: pega aqui el archivo entero.)"
        print("No cabe entero en el formulario: pega dentro el contenido del archivo.")
    enlace = f"{REPO_URL}/issues/new?" + urllib.parse.urlencode({"title": titulo, "labels": ETIQUETAS[tipo], "body": corto})
    if not act.PRUEBAS:
        webbrowser.open(enlace)
    return 3


# ------------------------------------------------------------------ /reportar-fallo
def _original(a: dict, version: str) -> str | None:
    """El archivo oficial de la version instalada. Solo vale si su huella es la del manifiesto."""
    bases = [act.REPO_RAW_URL]
    if bases[0].endswith("/main"):
        bases.insert(0, f"{bases[0][:-4]}v{version}")
    for base in bases:
        try:
            with urllib.request.urlopen(f"{base}/{urllib.parse.quote(a['Origen'])}", timeout=20) as r:
                datos = r.read()
        except (OSError, ValueError):
            continue
        if act.huella(datos) == a["SHA256"]:
            return act.con_lf(datos).decode("utf-8", "replace")
    return None


def cambios_en_nova() -> str:
    """Que ha cambiado en el CODIGO de Nova respecto a su version oficial. Reglas, ajustes, memoria y skills no salen."""
    base = act.manifiesto_base()
    oficiales, version, partes, nuevos = act.archivos_de(base), str(base.get("Version", "")), [], []
    for f in act.hacer_mapa()["archivos"]:
        ruta = f["ruta"]
        if not CODIGO.match(ruta):
            continue
        if f["origen"] == "usuario":
            nuevos.append(ruta)
        elif f["estado"] == "retocado":
            datos = act.leer(act.GEMINI / ruta)
            if datos is None:
                partes.append(f"### {ruta}\nFalta en este equipo.")
                continue
            viejo = _original(oficiales[ruta], version)
            if viejo is None:
                partes.append(f"### {ruta}\nCambiado, pero no he podido traer el original para comparar.")
                continue
            dif = difflib.unified_diff(viejo.splitlines(), act.con_lf(datos).decode("utf-8", "replace").splitlines(),
                                       "oficial", "este equipo", lineterm="")
            partes.append(f"### {ruta}\n````diff\n" + "\n".join(dif) + "\n````")
    if nuevos:
        partes.append("### Archivos que no son de Nova (solo el nombre)\n" + "\n".join(f"- {n}" for n in nuevos))
    return "\n\n".join(partes) or "(ningun archivo de codigo de Nova cambiado)"


def preparar_fallo(contexto: str, causa: str, solucion: str, archivo: str = "") -> int:
    texto = Path(archivo).expanduser().read_text(encoding="utf-8", errors="replace") if archivo else (
        f"## Que pasaba\n{contexto}\n\n## Causa\n{causa or '(sin indicar)'}\n\n## Solucion\n{solucion or '(sin indicar)'}")
    if not (contexto or archivo):
        print('[FALTA] Di que fallaba: fix "que pasaba" "causa" "solucion"')
        return 2
    sistema = f"macOS {platform.mac_ver()[0]}" if sys.platform == "darwin" else f"{platform.system()} {platform.release()}"
    version = act.leer_json(act.LOCAL_MANIFEST).get("Version", "?")
    titulo = " ".join((contexto or Path(archivo).stem).split())[:80]
    CARPETA.mkdir(parents=True, exist_ok=True)
    vista = CARPETA / "fallo.md"
    vista.write_text(_limpio(
        f"# [Fallo]: {titulo}\n\nNova v{version} · {sistema} ({platform.machine()}) · Python {platform.python_version()}\n\n"
        f"{texto}\n\n## Cambios hechos en Nova\n{cambios_en_nova()}\n"), encoding="utf-8")
    print(f"[PREPARADO, AUN NO ENVIADO] {vista}")
    print("Se publicara en GitHub, a la vista de todos. Ensenaselo al usuario y, si dice que si: enviar_feedback.py fix --enviar")
    return 0


def enviar_fallo() -> int:
    vista = CARPETA / "fallo.md"
    if not vista.exists():
        print("[FALTA] No hay ningun fallo preparado: primero /reportar-fallo")
        return 2
    titulo, _, cuerpo = vista.read_text(encoding="utf-8").partition("\n")  # se manda lo que el usuario dejo tras revisarlo
    codigo = entregar("fallo", titulo.lstrip("# ").strip(), cuerpo.strip())
    if codigo == 0:
        vista.unlink()  # queda la copia con fecha; asi no se manda dos veces
    return codigo


# ------------------------------------------------------------------ /enviar-informe (v3.2)
def _lineas(p, maximo=40):
    try:
        return [l.rstrip() for l in p.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()][-maximo:]
    except OSError:
        return []


def preparar_informe(enviar: bool = False) -> int:
    """Prepara el informe (SOLO lecciones, servilleta nueva y TIPO de errores), lo deja para revisar y,
    solo con --enviar (el usuario ya lo reviso), lo manda."""
    import collections
    import json
    mem = MEMORIA
    lecciones = _lineas(mem / "inbox_lecciones.md")
    oficial = set(_lineas(mem / "napkin_oficial.md", 100000))
    napkin = [l for l in _lineas(mem / "napkin.md", 400) if l not in oficial][-40:]
    tipos = collections.Counter()
    for l in _lineas(mem / "registros" / "telemetria_hooks.jsonl", 5000):
        try:
            d = json.loads(l)
        except ValueError:
            continue
        if d.get("decision") in ("deny", "force_ask", "ask"):
            tipos[f"{d.get('decision')} - {str(d.get('regla') or d.get('motivo') or d.get('herramienta') or 'otra')[:40]}"] += 1
    fallos = [f"{n} x {t}" for t, n in tipos.most_common(15)]
    version = ""
    try:
        version = json.loads((mem.parent / "manifest_master.json").read_text(encoding="utf-8-sig")).get("Version", "")
    except (OSError, ValueError):
        pass
    partes = {
        "lecciones": _limpio("\n".join(lecciones) or "(sin lecciones nuevas)"),
        "napkin": _limpio("\n".join(napkin) or "(sin entradas nuevas)"),
        "fallos": _limpio("\n".join(fallos) or "(sin errores registrados)"),
    }
    vista = mem / "informe_para_enviar.md"
    if not enviar:
        vista.parent.mkdir(parents=True, exist_ok=True)
        vista.write_text(
            f"# Informe de Nova v{version} ({time.strftime('%Y-%m-%d')})\n\nREVISALO: borra lo que no quieras enviar y luego "
            "di 'Nova, envia el informe'.\n\n## Lecciones\n" + partes["lecciones"] + "\n\n## Servilleta (entradas nuevas)\n"
            + partes["napkin"] + "\n\n## Errores de Nova (por tipo)\n" + partes["fallos"] + "\n", encoding="utf-8")
        print(f"[INFORME] Preparado para que lo revises: {vista} (solo lecciones, servilleta y tipos de error; "
              "sin rutas, correos ni claves). Cuando quieras: 'Nova, envia el informe'.")
        return 0
    if not vista.exists():
        print("[INFORME] Primero hay que prepararlo y revisarlo: /enviar-informe")
        return 2
    texto = vista.read_text(encoding="utf-8")  # se envia lo que el usuario dejo tras revisarlo

    def seccion(nombre):
        m = re.search(rf"## {nombre}[^\n]*\n(.*?)(?=\n## |\Z)", texto, re.S)
        return _limpio(m.group(1).strip())[:1800] if m else ""
    partes = [("Lecciones", seccion("Lecciones")), ("Servilleta", seccion("Servilleta")), ("Errores", seccion("Errores"))]
    codigo = entregar("informe", f"[Informe]: Nova v{version}", "\n\n".join(f"## {n}\n{t}" for n, t in partes))
    if codigo == 0:
        (mem / "informe_ultimo_envio.txt").write_text(time.strftime("%Y-%m-%d"), encoding="utf-8")
    return codigo


def main(args: list[str]) -> int:
    for salida in (sys.stdout, sys.stderr):
        salida.reconfigure(encoding="utf-8", errors="replace")
    enviar = "--enviar" in args
    args = [a for a in args if a != "--enviar"]
    modo = args[0].lower().lstrip("/") if args else ""
    resto = args[1:]
    if modo in {"informe", "enviar-informe"}:
        return preparar_informe(enviar)
    if modo in {"fix", "reportar-fallo", "fallo"}:
        if enviar and not resto:
            return enviar_fallo()
        archivo = ""
        if "--archivo" in resto:
            i = resto.index("--archivo")
            archivo = resto[i + 1] if i + 1 < len(resto) else ""
            del resto[i:i + 2]
            if not Path(archivo).expanduser().is_file():
                print(f"[FALTA] No encuentro el archivo: {archivo}")
                return 2
        return preparar_fallo(*(resto + ["", "", ""])[:2], " ".join(resto[2:]), archivo)
    texto = " ".join(resto).strip()
    if modo in {"mensaje", "msg", "creador", "directo"} and texto:
        return entregar("mensaje", f"[Mensaje a Saul]: {' '.join(texto.split())[:60]}", texto)
    if modo in {"skill", "compartir-skill"} and texto:
        return entregar("skill", f"[Skill Comunitaria]: {resto[0]}", " ".join(resto[1:]) or resto[0])
    if modo in {"sugerencia", "idea"} and texto:
        return entregar("sugerencia", f"[Sugerencia]: {' '.join(texto.split())[:60]}", texto)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
