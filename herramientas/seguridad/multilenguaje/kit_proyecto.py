"""kit_proyecto.py - receta "kit para un proyecto concreto" (solo libreria estandar).

Uso:  python kit_proyecto.py <carpeta_proyecto> --nombre <x> --lab <carpeta_del_lab> [--salida <carpeta>] [--forzar]

Genera SIN arrancar nada (no lanza Docker ni instala herramientas):
  KIT_<nombre>.md, .revisor_excepciones.plantilla, semgrep_proyecto.yml   (en --salida; por defecto, la carpeta del lab)
  docker-compose.yml, LEEME.md, ALCANCE.md, .gitignore                    (en la carpeta del lab)
Si el lab o alguno de los archivos ya existe y no hay --forzar, no sobrescribe y sale con codigo 1.
El laboratorio usa red interna sin salida, codigo en solo lectura y perfiles opcionales.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

# Donde se crea el laboratorio si no se dice --lab (en Windows, sin espacios: Docker y Semgrep fallan con ellos)
LAB_BASE = Path("C:/Lab/pentest") if sys.platform == "win32" else Path.home() / "Lab" / "pentest"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import detector_stack  # noqa: E402
import herramientas_stack  # noqa: E402
from comun import AQUI, Proyecto  # noqa: E402

IMAGENES = [({"android"}, "eclipse-temurin:17-jdk"), ({"java-maven", "java-gradle", "java", "kotlin"}, "eclipse-temurin:21-jdk"),
            ({"dotnet"}, "mcr.microsoft.com/dotnet/sdk:8.0"), ({"go"}, "golang:1.23"), ({"rust"}, "rust:1.83-slim"),
            ({"python", "flet", "pyinstaller"}, "python:3.12-slim"), ({"php", "laravel"}, "php:8.3-cli"),
            ({"node", "typescript", "electron", "expo", "react-native", "tauri"}, "node:22-slim")]
LENGUAJES = {"node": {"javascript", "typescript"}, "typescript": {"javascript", "typescript"}, "electron": {"javascript", "typescript"},
             "expo": {"javascript", "typescript"}, "react-native": {"javascript", "typescript"}, "tauri": {"rust", "javascript", "typescript"},
             "python": {"python"}, "flet": {"python"}, "pyinstaller": {"python"}, "go": {"go"}, "rust": {"rust"}, "java-maven": {"java"},
             "java-gradle": {"java", "kotlin"}, "java": {"java"}, "kotlin": {"kotlin"}, "dotnet": {"csharp"}, "android": {"java", "kotlin"}}
CHECKLIST = {
    "node": ["Lockfile en el repo y `npm ci` en CI (con --ignore-scripts).", "helmet, limite de intentos en /login, CORS con origenes concretos.",
             "Consultas con parametros; nada de exec/eval con datos de la peticion.", "JWT con algoritmo fijado y caducidad; secretos en variables de entorno."],
    "electron": ["contextIsolation y sandbox activos, nodeIntegration apagado.", "preload minimo; validar https antes de shell.openExternal.", "CSP en las paginas locales."],
    "expo": ["Nada secreto en EXPO_PUBLIC_* ni en app.json (viajan dentro de la app).", "Secretos del usuario en expo-secure-store.", "APIs con TLS y sin claves en el cliente."],
    "tauri": ["CSP definida en tauri.conf.json.", "Permisos/capabilities minimos por ventana."],
    "python": ["requirements con versiones fijadas (o poetry.lock).", "Sin shell=True, eval/exec, pickle ni yaml.load.", "requests con timeout y verificacion TLS."],
    "flet": ["Datos de usuario en la carpeta de datos del usuario, no en el directorio actual.", "Si se publica como web: autenticacion delante.",
             "launch_url solo con https y dominios conocidos."],
    "pyinstaller": ["El .spec no empaqueta .env, claves ni credenciales.", "Firmar el ejecutable y publicar su hash."],
    "go": ["go.sum en el repo; govulncheck y gosec en CI.", "Consultas con parametros; sin InsecureSkipVerify.", "exec.Command con argumentos separados."],
    "rust": ["Cargo.lock en binarios; cargo audit y cargo deny.", "Justificar cada bloque unsafe.", "Sin danger_accept_invalid_certs."],
    "java-maven": ["PreparedStatement siempre; sin ObjectInputStream con datos externos.", "OWASP dependency-check (necesita NVD API key) y SpotBugs + find-sec-bugs."],
    "java-gradle": ["Verificacion de dependencias (gradle.lockfile / verification-metadata.xml).", "PreparedStatement siempre; ProcessBuilder con lista fija."],
    "kotlin": ["Plantillas de cadena nunca en SQL; consultas con parametros.", "ProcessBuilder con lista fija."],
    "dotnet": ["Paquetes con packages.lock.json; `dotnet list package --vulnerable`.", "SqlCommand con parametros; nada de BinaryFormatter.", "Sin ServerCertificateValidationCallback => true."],
    "android": ["debuggable apagado, allowBackup=false, sin trafico http.", "Componentes exportados con permiso; WebView sin addJavascriptInterface.", "MobSF en el lab (perfil movil)."],
    "docker": ["Imagen no root, base fijada por digest, sin secretos en capas."],
    "php": ["composer.lock y `composer audit`.", "Para Laravel usar el revisor de construccion (revisor_php.py) y el lab de laravel."],
}


def _imagen(stacks: set[str]) -> str:
    for ss, img in IMAGENES:
        if ss & stacks:
            return img
    return "debian:stable-slim"


def _semgrep_filtrado(stacks: set[str]) -> str:
    texto = (AQUI / "semgrep" / "multilenguaje.yml").read_text(encoding="utf-8")
    langs = set().union(*[LENGUAJES.get(s, set()) for s in stacks]) if stacks else set()
    cab, _, resto = texto.partition("\nrules:\n")
    bloques = re.split(r"(?m)^(?=  - id: )", resto)
    elegidos = []
    for b in bloques:
        m = re.search(r"languages:\s*\[([^\]]*)\]", b)
        if m and langs & {x.strip() for x in m.group(1).split(",")}:
            elegidos.append(b.rstrip() + "\n")
    cab += "\n# Copia afinable para este proyecto: solo las reglas de los lenguajes detectados (" + ", ".join(sorted(langs)) + ").\n"
    return cab + "rules:\n" + ("\n".join(elegidos) if elegidos else "  []\n")


def _kit_md(nombre: str, carpeta: Path, det: dict, p: Proyecto) -> str:
    stacks = set(det["stacks"])
    L = [f"# Kit de seguridad: {nombre}", "", f"Generado: {date.today().isoformat()} | Proyecto: `{carpeta}`", "",
         "## Stack detectado", ""]
    L += [f"- **{s}**: {'; '.join(e)}" for s, e in det["evidencias"].items()] or ["- ninguno detectado"]
    L += ["", "## Herramientas que aplican", "", "| Herramienta | Estado | Como instalar (sin admin) |", "|---|---|---|"]
    for h, exe, motivo in herramientas_stack.planificar(p, stacks):
        if motivo and motivo == "el stack no la usa":
            continue
        estado = "NO APLICA: " + motivo if motivo else ("instalada" if exe else "FALTA")
        L.append(f"| {h.nombre} | {estado} | {'-' if exe else h.instalar} |")
    L += ["", "## Checklist por stack", ""]
    for s in det["stacks"]:
        for c in CHECKLIST.get(s, []):
            L.append(f"- [ ] ({s}) {c}")
    L += ["", "## Pasos", "",
          f"1. Revision rapida (sin red): `python \"{AQUI / 'orquestador_seguridad.py'}\" \"{carpeta}\" --sin-externas`",
          "2. Revision completa: lo mismo sin `--sin-externas` (semgrep, gitleaks, osv-scanner y las que haya instaladas). Un ERROR de herramienta no es 'limpio'.",
          "3. Copiar `.revisor_excepciones.plantilla` a `.revisor_excepciones` en el proyecto SOLO para falsos positivos con motivo.",
          "4. Afinar `semgrep_proyecto.yml` si hace falta (reglas locales del stack).",
          "5. Laboratorio: leer `LEEME.md` y `ALCANCE.md` de la carpeta del lab; cerrar Antigravity, Brave y demas y avisar al usuario ANTES de `docker compose up`.",
          "6. Nada apunta a produccion: el lab usa una red interna sin salida a internet y el codigo montado en solo lectura.", ""]
    return "\n".join(L)


def _compose(nombre: str, carpeta: Path, stacks: set[str]) -> str:
    imagen = _imagen(stacks)
    src = str(carpeta).replace("\\", "/")
    return f"""# =====================================================================
# LABORATORIO LOCAL DE AUDITORIA DEFENSIVA: {nombre}
# REGLA: nada de aqui apunta a produccion ni sale de la red interna
# `lab_interna` (internal: true, sin salida a internet).
# Plantilla generada por kit_proyecto.py: NO se ha arrancado nada.
# Antes de `docker compose up`: equipo con 16 GB de RAM o menos, cerrar Antigravity, Brave y
# demas, y avisar al usuario.
# =====================================================================
name: lab-{re.sub(r'[^a-z0-9_-]', '-', nombre.lower())}

networks:
  lab_interna:
    internal: true
  # Bridge SIN salida (sin NAT): solo sirve para publicar MobSF en 127.0.0.1.
  lab_ui:
    driver: bridge
    driver_opts:
      com.docker.network.bridge.enable_ip_masquerade: "false"

services:
  app:
    image: {imagen}
    restart: "no"
    mem_limit: 1g
    working_dir: /src
    # Sustituye por el comando real de arranque del proyecto (sin red, el codigo es de solo lectura).
    command: ["sleep", "infinity"]
    volumes:
      - ${{APP_SRC:-{src}}}:/src:ro
    networks: [lab_interna]

  # Perfil opcional: docker compose --profile escaner run --rm escaner
  escaner:
    profiles: ["escaner"]
    image: semgrep/semgrep:latest
    restart: "no"
    mem_limit: 1g
    command: ["semgrep", "scan", "--config", "/reglas/semgrep_proyecto.yml", "--metrics", "off", "--disable-version-check", "/src"]
    volumes:
      - ${{APP_SRC:-{src}}}:/src:ro
      - ./semgrep_proyecto.yml:/reglas/semgrep_proyecto.yml:ro
    networks: [lab_interna]

  # Perfil movil (android / expo / react-native): MobSF solo visible desde este equipo.
  mobsf:
    profiles: ["movil"]
    image: opensecurity/mobile-security-framework-mobsf:latest
    restart: "no"
    mem_limit: 2g
    ports:
      - "127.0.0.1:8000:8000"
    volumes:
      - ${{APP_SRC:-{src}}}:/src:ro
    networks: [lab_interna, lab_ui]
"""


def _leeme(nombre: str) -> str:
    return f"""# Laboratorio local de auditoria: {nombre}

**REGLA FUNDAMENTAL: nada de este laboratorio apunta a produccion ni a ningun entorno externo.** Todo queda en la red
interna `lab_interna` (`internal: true`, sin salida a internet) y el codigo del proyecto se monta en SOLO LECTURA (`:ro`).

## Antes de arrancar (equipo con 16 GB de RAM o menos)

1. Cierra Antigravity, Brave, el emulador, ZAP con ventana, Blender y todo lo pesado. Deja solo las herramientas del lab.
2. Avisa al usuario antes de lanzar `docker compose up`.
3. Mira `ALCANCE.md`: lo rellena solo el usuario antes de auditar nada.

## Comandos (desde esta carpeta; no se ha ejecutado ninguno)

```
docker compose up -d app                       # servicio de la app (plantilla: ajusta el command)
docker compose --profile escaner run --rm escaner   # semgrep con las reglas locales del proyecto
docker compose --profile movil up -d mobsf     # MobSF en http://127.0.0.1:8000 (android/expo)
docker compose down
```

Ejecutar herramientas de ataque fuera de Docker/WSL esta prohibido: ni en la sesion normal del equipo ni en tu navegador de siempre.
"""


def _proveedores_md(carpeta: Path | None) -> str:
    """Proveedores cloud detectados (skill proveedores-cloud) y cuales faltan por investigar."""
    if carpeta is None:
        return ""
    try:
        import importlib.util
        ruta = AQUI.parents[2] / "almacen" / "skills" / "proveedores-cloud" / "proveedores.py"
        spec = importlib.util.spec_from_file_location("proveedores_cloud", ruta)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        lineas, desconocidos = mod.informe(carpeta, mod.cargar_registro())
    except Exception as e:  # el kit no debe fallar por esto
        return f"\n## 4. Proveedores cloud\n\n- No se pudo detectar ({type(e).__name__}). Ejecutar `proveedores.py detectar` a mano.\n"
    cuerpo = "\n".join(f"- {l}" for l in lineas)
    aviso = ("\n- **Hay proveedores DESCONOCIDOS: no se toca ese servicio hasta investigarlo y que el usuario lo apruebe "
             "(skill `proveedores-cloud`). Solo revision de codigo en local.**") if desconocidos else ""
    return f"\n## 4. Proveedores cloud detectados\n\n{cuerpo}{aviso}\n"


def _alcance(nombre: str, carpeta: Path | None = None) -> str:
    return f"""# Alcance de la auditoria de {nombre}

**Este documento lo rellena solo el usuario antes de iniciar cualquier auditoria.**

## 1. Objetivo

- **Proyecto:** [RELLENAR]
- **Repositorio / rama / commit (SHA):** [RELLENAR]
- **Ruta local usada en `APP_SRC`:** [RELLENAR]
- **Fechas de inicio y fin:** [AAAA-MM-DD] / [AAAA-MM-DD]
- **Responsable:** [RELLENAR]

## 2. Reglas

- Solo dentro de este laboratorio aislado (red `lab_interna`, sin internet) y contra la copia local montada en `:ro`.
- Quedan FUERA de alcance produccion, servidores compartidos y cualquier servicio externo real.
- Pruebas intrusivas (niveles altos): solo sobre copia dedicada de staging y con autorizacion escrita y firmada.

## 3. Firma y aprobacion

- **Autorizado por (nombre y cargo):** [RELLENAR]
- **Firma:** [PENDIENTE]
""" + _proveedores_md(carpeta)


PLANTILLA_EXCEPCIONES = """# Plantilla de .revisor_excepciones (copiala al proyecto SOLO para falsos positivos justificados).
# Formato:  <ID_REGLA> <glob de archivo> # motivo (al menos 5 letras; sin motivo la excepcion se ignora)
# Ejemplos (descomenta y ajusta):
# NODE_XSS public/vendor/*.js # libreria de terceros minificada, sin datos del usuario
# GO_TLS_INSEGURO cmd/pruebas/*.go # cliente de pruebas contra servidor local de laboratorio
"""
GITIGNORE = "# Nada de datos de auditoria ni secretos en git\n.env\n*.log\nresultados/\ninformes/\n*.pem\n*.key\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Genera el kit de seguridad de un proyecto (sin arrancar nada).")
    ap.add_argument("carpeta")
    ap.add_argument("--nombre", required=True)
    ap.add_argument("--lab", help=f"carpeta del laboratorio (por defecto {LAB_BASE / '<nombre>'})")
    ap.add_argument("--salida", help="donde dejar KIT_<nombre>.md, la plantilla de excepciones y semgrep_proyecto.yml (por defecto, el lab)")
    ap.add_argument("--forzar", action="store_true")
    a = ap.parse_args(argv)
    carpeta = Path(a.carpeta)
    if not carpeta.is_dir():
        print("Indica una carpeta de proyecto existente.")
        return 2
    nombre = re.sub(r"[^\w.-]", "_", a.nombre)
    lab = Path(a.lab) if a.lab else LAB_BASE / nombre
    salida = Path(a.salida) if a.salida else lab
    archivos_lab = ["docker-compose.yml", "LEEME.md", "ALCANCE.md", ".gitignore"]
    archivos_salida = [f"KIT_{nombre}.md", ".revisor_excepciones.plantilla", "semgrep_proyecto.yml"]
    if not a.forzar:
        if lab.exists():
            print(f"La carpeta del lab ya existe: {lab}. No se sobrescribe nada (usa --forzar si es lo que quieres).")
            return 1
        previos = [f for f in archivos_salida if (salida / f).exists()]
        if previos:
            print(f"Ya existen {', '.join(previos)} en {salida}. No se sobrescribe (usa --forzar).")
            return 1
    carpeta = carpeta.resolve()
    p = Proyecto(carpeta)
    det = detector_stack.detectar(carpeta, p.archivos)
    stacks = set(det["stacks"])
    lab.mkdir(parents=True, exist_ok=True)
    salida.mkdir(parents=True, exist_ok=True)
    textos = {salida / archivos_salida[0]: _kit_md(nombre, carpeta, det, p), salida / archivos_salida[1]: PLANTILLA_EXCEPCIONES,
              salida / archivos_salida[2]: _semgrep_filtrado(stacks), lab / "docker-compose.yml": _compose(nombre, carpeta, stacks),
              lab / "LEEME.md": _leeme(nombre), lab / "ALCANCE.md": _alcance(nombre, carpeta), lab / ".gitignore": GITIGNORE}
    for ruta, texto in textos.items():
        ruta.write_text(texto, encoding="utf-8", newline="\n")
    print(f"Kit de {nombre} generado (no se ha arrancado nada). Stack: {', '.join(det['stacks']) or 'ninguno'}")
    for ruta in textos:
        print(f"  {ruta}")
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    sys.exit(main())
