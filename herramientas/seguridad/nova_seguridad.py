r"""
NOVA SEGURIDAD · arnes de auditoria barato en tokens (25/11/2026). Sin Qwen.
04/12/2026: convertido en PUERTA de verdad (error != limpio, codigos de salida, modo --puerta).

Primera opinion GRATIS (0 tokens): escaneres en local -> candidatos con archivo:linea y el trozo de codigo.
Despues el modelo solo VERIFICA esos candidatos (no lee el proyecto entero):

  1. Escaneres: nova_auditoria.py (siempre) + reglas propias (nova_seguridad_reglas.py: Firebase, RGPD, IDOR, CORS,
     Actions, clave de cuenta de servicio) + Semgrep CE, gitleaks y OSV-Scanner SI estan instalados.
     Cada escaner deja un ESTADO explicito (estado.json y seccion "## Escáneres" del PAQUETE.md):
        OK | OK (sin dependencias) | HALLAZGOS | ERROR: motivo | NO INSTALADO | SIN REVISAR: motivo | PARCIAL: motivo
     Un ERROR nunca cuenta como limpio. NO INSTALADO, SIN REVISAR y PARCIAL salen en "Lo que NO se pudo revisar".
     PARCIAL = el escaner corrio a medias (p. ej. Semgrep sin red: solo las reglas propias, sin p/default).
  2. PAQUETE.md compacto: candidatos por gravedad con +-3 lineas de contexto (con los secretos tapados).
  3. Verificacion (Nova, en la MISMA conversacion; si es grande, Orchestrator): metodo de la skill
     security-audit-cloudflare: intentar DESMONTAR cada candidato medio/alto/critico (de donde entra el dato hasta
     donde hace dano). Sin prueba no cuenta. Resultado en VERIFICACION.md (marcas: CONFIRMADO, DESCARTADO, ARREGLADO...).
  4. Critico de OTRA familia SOLO para critico/alto o desacuerdo: consulta de ventana con Claude Sonnet 5.5 (bolsa
     aparte de la de Gemini): herramientas/consultas/nova_consulta.py --nivel opus (o Sonnet si el usuario lo elige).

Uso:
  <PYTHON> nova_seguridad.py <carpeta del proyecto> [--max 40] [--nivel 0-10]     (escaneo)
  <PYTHON> nova_seguridad.py <carpeta> --url http://127.0.0.1:PUERTO              (ademas mira la app arrancada desde fuera)
  <PYTHON> nova_seguridad.py --puerta <carpeta de salida de un escaneo>           (la puerta de publicacion)
Salida: <documentos>/seguridad/<proyecto>_<fecha>/ (normalmente antigravity/documentos_generados; con NOVA_TRABAJO, la carpeta elegida). NUNCA escribe dentro del proyecto.
  Archivos: PAQUETE.md, VERIFICACION.md (la puerta lee este), INFORME.md (anexo para el cliente; la puerta NO lo mira),
  candidatos.json, estado.json y evidencias/antes + evidencias/despues.
  22/12: RUTAS.md y rutas.json (quien puede entrar en cada ruta: permisos_rutas.py) y, con --url, FUERA.md (lo que ve un
  visitante sin cuenta: mirar_fuera.py). 24/12: con --permisos receta.json, PERMISOS.md (permisos_dos_usuarios.py). --url solo admite este equipo (localhost, 127.0.0.1, [::1], .localhost, .test).

NIVELES (10/12/2026, escala del usuario): 0 equipo, 1 higiene, 2 fallos clasicos, 3 logica y acceso, 4 ataque encadenado,
5 destruccion y recuperacion, 6 caja blanca (STRIDE/ASVS), 7 fuzzing y abuso de API, 8 infra y nube. Del 1 al 8 SOLO en
Docker/local. 9 (encadenado real) y 10 (semana roja) SOLO contra una COPIA de STAGING con permiso escrito.

REGLA CERO (10/12/2026): sin codigo fuente local no se audita. Antes de escanear se llama a
nova_core/nova_alcance.py:tiene_codigo_fuente(carpeta) (si no se puede importar, un respaldo local equivalente: raiz
con .git + algun archivo de codigo). Niveles 9-10: ademas nova_alcance.requisitos_staging(raiz) (permiso escrito, copia
de staging, alertas de gasto...) y si el modulo no se puede importar, falla CERRADO. Nunca se hace red aqui.

CODIGOS DE SALIDA
  Escaneo:  4 = REGLA CERO: sin codigo fuente local, o (9-10) sin los requisitos de staging; NO se escanea nada
            3 = algun escaner quedo en ERROR (el resultado NO es limpio)
            1 = hay candidatos CRITICA/ALTA (sin verificar por definicion) o la VERIFICACION.md tiene [PENDIENTE]
                (una recien creada siempre los tiene: en la practica el escaneo nunca da 0, es lo esperado)
            0 = ninguno de lo anterior
            2 = error de uso (carpeta que no existe, argumentos)
  --puerta: 0 SOLO si (a) no queda ningun [PENDIENTE], (b) cada candidato CRITICA/ALTA tiene [DESCARTADO: motivo] o
            [ARREGLADO: prueba] (un [CONFIRMADO] sin arreglar bloquea), (c) ningun escaner quedo en ERROR, ni sin
            ejecutar, ni con un estado desconocido y (d) si hay findings.json, valida con validate-findings.cjs.
            1 = bloqueada (imprime el motivo de cada bloqueo)
            Ademas (22/12): todo [DESCARTADO] necesita motivo y prueba (archivo:linea o salida), y cada CRITICA/ALTA de un
            escaneo nuevo ("ficha": 1 en candidatos.json) su ficha: escenario, confianza y refutacion con prueba. Los
            informes anteriores se leen igual (sin ficha), pero su descarte sin prueba tambien bloquea.
            3 = error de herramienta: un escaner en ERROR/sin ejecutar en estado.json, o falta node o el validador
                (el resultado NO es limpio; tiene prioridad sobre el 1, igual que en el escaneo)
            2 = error de uso.
  findings.json (opcional, en la carpeta de salida): lo valida validate-findings.cjs (skill security-audit-cloudflare)
  con el esquema report-schema.json. En Windows node no tiene O_NOFOLLOW y el validador se niega a leer: se lanza con
  `node -r shim_node_win.cjs` (mismo directorio), que solo define esas constantes. Un findings.json valido NO cierra la
  puerta por si mismo; uno invalido, si. Sin findings.json la puerta funciona como siempre.

Variables de entorno: NOVA_HOME (base, por defecto ~/.gemini), NOVA_SEGURIDAD_SALIDA (carpeta de salida),
NOVA_SEMGREP_TMP (temporal de Semgrep, SIN espacios; por defecto la de tmp_semgrep.py).
nova_alcance.py se carga SIEMPRE de ~/.gemini/nova_core/nova_alcance.py (constante ALCANCE_PY; sin variable de entorno ni NOVA_HOME).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tomllib
import sys
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mirar_fuera as MF  # noqa: E402  (la app vista desde fuera; solo este equipo)
import permisos_dos_usuarios as PD  # noqa: E402  (permisos entre dos usuarios; solo este equipo)
import nova_seguridad_reglas as R  # noqa: E402  (reglas propias, mismo directorio)
import permisos_rutas as PR  # noqa: E402  (quien puede entrar en cada ruta)

# La carpeta que contiene herramientas/, scripts/ y almacen/: ~/.gemini/antigravity instalada, o la raiz del repositorio
NOVA = Path(__file__).resolve().parents[2]
AUDITORIA = NOVA / "scripts" / "nova_auditoria.py"
try:
    sys.path.insert(0, str(NOVA / "scripts"))
    import nova_rutas as _nova_rutas

    _DOCS = _nova_rutas.documentos_dir(crear=False)
except Exception:
    _DOCS = Path(os.environ.get("NOVA_HOME") or Path.home() / ".gemini") / "antigravity" / "documentos_generados"
SALIDA_BASE = Path(os.environ.get("NOVA_SEGURIDAD_SALIDA") or (_DOCS / "seguridad"))
SKILL_CF = NOVA / "almacen" / "skills" / "security-audit-cloudflare"
ORDEN = {"CRITICA": 0, "ALTA": 1, "MEDIA": 2, "BAJA": 3, "INFO": 4}
MARCA = "[PENDIENTE]"
# 25/11: Semgrep en Windows se rompe con espacios en las rutas ("C:\Users\Ana Maria"): "rule validation failed" si la carpeta
# temporal tiene espacios e "Invalid scanning root" si la ruta del proyecto los tiene. Arreglo probado: TEMP sin espacios
# (C:\Users\Public\...) y escanear "." desde dentro del proyecto.

if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from tmp_semgrep import tmp_semgrep_por_defecto  # noqa: E402

TMP_SEMGREP = Path(os.environ.get("NOVA_SEMGREP_TMP") or tmp_semgrep_por_defecto())

SIN_PIP_AUDIT = bool(os.environ.get("NOVA_SIN_PIP_AUDIT"))  # prueba: tratar pip-audit como no instalado

# Reglas propias de Semgrep (sin red): se anaden siempre a p/default; si p/default no se puede descargar, corren solas (PARCIAL).
SEMGREP_PROPIAS = Path(__file__).resolve().parents[1] / "construccion" / "semgrep" / "endurecimiento.yml"

PRIORIDAD_ESTADO = ("ERROR", "NO INSTALADO", "SIN REVISAR", "PARCIAL", "HALLAZGOS", "OK")


def _peor(estados: list[str]) -> str:
    """Estado combinado de varias comprobaciones: gana el mas grave (ERROR > NO INSTALADO > SIN REVISAR > PARCIAL > HALLAZGOS > OK)."""
    for p in PRIORIDAD_ESTADO:
        for e in estados:
            if e.startswith(p):
                return e
    return "OK"


def _auditoria_base(carpeta: Path) -> tuple[list[dict], list[str], dict[str, str]]:
    """(candidatos, no_revisado, estados) de nova_auditoria (reglas, estructura, npm audit, pip-audit)."""
    est: dict[str, str] = {}
    try:
        if not AUDITORIA.is_file():
            raise FileNotFoundError(f"no existe {AUDITORIA}")
        spec = importlib.util.spec_from_file_location("nova_auditoria", AUDITORIA)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except Exception as e:  # falta o falla la carga: se anota y el script sigue
        motivo = f"ERROR: no se pudo cargar nova_auditoria ({type(e).__name__}: {str(e)[:120]})"
        est["nova_auditoria"] = motivo
        est["npm-audit"] = "ERROR: nova_auditoria no cargo, dependencias JS SIN revisar"
        est["pip-audit"] = "ERROR: nova_auditoria no cargo, dependencias Python SIN revisar"
        return [], [f"nova_auditoria: {motivo[7:]}: reglas, estructura y dependencias SIN revisar"], est
    mod.IGNORAR = set(getattr(mod, "IGNORAR", ())) | {".director"}  # copias de trabajo del director, no codigo del proyecto
    if SIN_PIP_AUDIT:  # solo para pruebas: simula que pip-audit no esta instalado
        mod._pip_audit_cmd = lambda: None
    try:
        hall = mod.buscar_patrones(carpeta) + mod.revisar_estructura(carpeta)
        est["nova_auditoria"] = "HALLAZGOS" if hall else "OK"
    except Exception as e:
        hall = []
        est["nova_auditoria"] = f"ERROR: {type(e).__name__}: {str(e)[:150]}"
    notas: list[str] = []
    try:
        deps, notas_dep = mod.dependencias(carpeta)
    except Exception as e:
        deps, notas_dep = [], []
        est["npm-audit"] = est["pip-audit"] = f"ERROR: dependencias() fallo ({type(e).__name__}: {str(e)[:120]})"
    else:
        notas += list(notas_dep)
        _estado_dependencias(mod, carpeta, deps, notas_dep, est)
    fijo = getattr(mod, "NO_REVISADO_FIJO", "")
    # 02/12: la linea fija de "lo NO revisado" (logica de negocio, IDOR...) viaja tambien en el PAQUETE.md
    if fijo:
        notas.append(fijo)
    out = [{"herramienta": "nova_auditoria", "sev": h["sev"], "que": h["que"], "donde": h["donde"],
            "prueba": h.get("prueba", ""), "arreglo": h.get("arreglo", "")} for h in hall + deps]
    return out, notas, est


def _estado_dependencias(mod, carpeta: Path, deps: list[dict], notas: list[str], est: dict[str, str]) -> None:
    """Deduce el estado de npm audit y pip-audit a partir de lo que devolvio nova_auditoria.dependencias()."""
    ign = getattr(mod, "IGNORAR", R.IGNORAR)
    buscar = getattr(mod, "_rglob", None) or (lambda c, patron: c.rglob(patron))  # nova_auditoria anterior a la v4

    def hay(patron: str) -> bool:
        return any(not (set(p.relative_to(carpeta).parts) & ign) for p in buscar(carpeta, patron))

    # npm
    if not hay("package.json"):
        est["npm-audit"] = "OK (sin dependencias JS)"
    else:
        parciales = []
        for x in [x for x in notas if "npm" in x or "package-lock" in x]:
            if "npm no instalado" in x:
                parciales.append("NO INSTALADO")
            elif "sin package-lock.json" in x:
                parciales.append("SIN REVISAR: sin package-lock.json ni node_modules (npm install)")
            else:
                parciales.append(f"ERROR: {x[:160]}")
        npm_hall = any(str(d.get("prueba", "")).startswith("npm audit") for d in deps)
        if not parciales:
            parciales.append("HALLAZGOS" if npm_hall else "OK")
        est["npm-audit"] = _peor(parciales)
    # pip-audit
    try:
        cmd = mod._pip_audit_cmd()
    except AttributeError:
        cmd = ["pip-audit"] if _exe("pip-audit") else None
    except Exception:
        cmd = None
    n = [x for x in notas if "pip-audit" in x]
    fallo = next((x for x in n if "no se pudo ejecutar" in x or "no devolvio JSON" in x), None)
    if not cmd or any("pip-audit no instalado" in x for x in n):
        est["pip-audit"] = "NO INSTALADO"
    elif fallo:
        est["pip-audit"] = "ERROR: " + fallo[:160]
    elif not hay("requirements.txt"):
        est["pip-audit"] = "OK (sin requirements.txt)"
    else:
        pip_hall = any(d.get("capa") == 0 and not str(d.get("prueba", "")).startswith("npm audit") for d in deps)
        est["pip-audit"] = "HALLAZGOS" if pip_hall else "OK"


def _correr(cmd: list[str], timeout: int = 600, cwd: Path | None = None, env: dict | None = None) -> tuple[int, str, str]:
    """(codigo, stdout, stderr). -1 si no se pudo ejecutar o se agoto el tiempo (stderr lleva el motivo)."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           cwd=cwd, env=env)
        return p.returncode, p.stdout or "", p.stderr or ""
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, "", str(e)


# v3.3: como se instala cada escaner en cada sistema (Nova lo propone; lo instala solo con OK del usuario)
_WIN, _MAC = os.name == "nt", sys.platform == "darwin"
COMO_INSTALAR = {
    "semgrep": "uv tool install semgrep" if not _MAC else "brew install semgrep (o: uv tool install semgrep)",
    "gitleaks": ("winget install --id Gitleaks.Gitleaks -e" if _WIN else "brew install gitleaks" if _MAC
                 else "descarga el binario de github.com/gitleaks/gitleaks/releases o tu gestor de paquetes"),
    "osv-scanner": ("winget install --id Google.OSVScanner -e" if _WIN else "brew install osv-scanner" if _MAC
                    else "descarga el binario de github.com/google/osv-scanner/releases o tu gestor de paquetes"),
}


def _exe(nombre: str) -> str | None:
    exe = shutil.which(nombre)
    if not exe:  # winget/uv anaden el PATH al usuario: si el proceso viene de antes, buscar en los sitios tipicos
        # 02/12: tambien junto al Python que ejecuta esto (el entorno de Nova no esta en el PATH)
        base = Path(sys.executable).resolve().parent
        for d in (base, base / "Scripts", Path.home() / ".local" / "bin",
                  Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Links",
                  Path("/opt/homebrew/bin"), Path("/usr/local/bin"), Path.home() / "go" / "bin"):  # v3.3: Mac/Linux
            for ext in (".exe", ".cmd", ""):
                if (d / f"{nombre}{ext}").exists():
                    return str(d / f"{nombre}{ext}")
        paquetes = Path.home() / "AppData" / "Local" / "Microsoft" / "WinGet" / "Packages"
        hallado = next(iter(sorted(paquetes.glob(f"*/{nombre}.exe"))), None) if paquetes.is_dir() else None
        if hallado:
            return str(hallado)
    return exe


def _fin(texto: str, n: int = 160) -> str:
    return " ".join((texto or "").split())[-n:]


# Errores de Semgrep que son de UN archivo (no se pudo parsear, tiempo agotado...): revision parcial, no ERROR.
RE_ERROR_ARCHIVO = re.compile(r"(?i)syntax error|lexical error|partial.?pars|timeout|out.?of.?memory|too many match|other syntax")


RE_COLOR = re.compile(r"\x1b\[[0-9;]*m")


def _semgrep(carpeta: Path) -> tuple[list[dict], str, list[str]]:
    """Codigos de Semgrep con --error: 0 sin hallazgos, 1 con hallazgos, otro = fallo. Ademas se mira `errors` del JSON."""
    exe = _exe("semgrep")
    if not exe:
        return [], "NO INSTALADO", ["NO INSTALADO: Semgrep CE (analisis de codigo multi-lenguaje): pedir a el usuario instalarlo."]
    if " " in str(TMP_SEMGREP):
        return [], "ERROR: NOVA_SEMGREP_TMP tiene espacios (Semgrep falla en Windows)", ["Semgrep no se pudo ejecutar: temporal con espacios"]
    TMP_SEMGREP.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TEMP=str(TMP_SEMGREP), TMP=str(TMP_SEMGREP), PYTHONIOENCODING="utf-8")
    configs = ["p/default"] + ([str(SEMGREP_PROPIAS)] if SEMGREP_PROPIAS.is_file() else [])

    def lanzar(cfgs: list[str]):
        args = [exe, "scan"]
        for c in cfgs:
            args += ["--config", c]
        return _correr(args + ["--json", "--quiet", "--error", "--metrics", "off", "--exclude", ".director", "."], cwd=carpeta, env=env)

    rc, out, err = lanzar(configs)
    parcial = ""
    if rc not in (0, 1) and len(configs) > 1:
        # 16/12: p/default se descarga del registro; sin red falla. Se reintenta SOLO con las reglas propias (locales) y el
        # resultado es PARCIAL (nunca OK): el codigo no se ha mirado con las reglas del registro.
        rc2, out2, err2 = lanzar(configs[1:])
        if rc2 in (0, 1):
            parcial = (f"Semgrep: p/default no se pudo cargar (codigo {rc}; probable falta de red); "
                       "solo corrieron las reglas propias (endurecimiento.yml): el resto de reglas SIN revisar.")
            rc, out, err = rc2, out2, err2
    if rc not in (0, 1):
        # 15/12 (prueba en real): sin red, Semgrep sale con 2 tras ~110 s y, con --quiet, SIN NADA en stdout/stderr
        # (no trae reglas locales: p/default se descarga). Sin esta pista el motivo quedaba vacio ("codigo 2:").
        detalle = _fin(err or out) or ("sin salida; causa habitual: sin red para descargar las reglas p/default "
                                       "(Semgrep no trae reglas locales)")
        return [], f"ERROR: Semgrep codigo {rc}: {detalle}", [f"Semgrep fallo (codigo {rc}): codigo SIN analizar con Semgrep"]
    try:
        datos = json.loads(out)
        if not isinstance(datos, dict):
            raise ValueError("no es un objeto JSON")
    except ValueError as e:
        return [], f"ERROR: Semgrep codigo {rc} con salida no JSON ({e}): {_fin(err)}", ["Semgrep: salida ilegible, SIN analizar"]
    notas, fatales, parciales = [], [], 0
    for e in datos.get("errors") or []:
        tipo = json.dumps(e.get("type", ""), ensure_ascii=False)
        if str(e.get("level", "")).lower() == "error" and not RE_ERROR_ARCHIVO.search(tipo):
            fatales.append(f"{tipo[:60]}: {str(e.get('message', ''))[:100]}")
        else:
            parciales += 1
    if fatales:
        return [], f"ERROR: Semgrep reporta {len(fatales)} error(es) fatal(es)/de configuracion: {fatales[0]}", \
            ["Semgrep fallo de configuracion o de descarga de reglas: codigo SIN analizar con Semgrep"]
    if parciales:
        notas.append(f"Semgrep no pudo analizar por completo {parciales} archivo(s) (parseo/tiempo): revision parcial en ellos.")
    sev = {"ERROR": "ALTA", "WARNING": "MEDIA", "INFO": "BAJA"}
    res = [{"herramienta": "semgrep", "sev": sev.get(r["extra"].get("severity", ""), "MEDIA"),
            "que": r["extra"].get("message", r.get("check_id", ""))[:160],
            "donde": f"{r['path']}:{r['start']['line']}", "prueba": R.ocultar(r["extra"].get("lines") or "")[:200],
            "arreglo": ""} for r in datos.get("results", [])]
    if (datos.get("paths") or {}).get("scanned") == [] and not res:  # 24/12: vacio no es limpio
        return [], "SIN REVISAR: Semgrep termino sin mirar ningun archivo", ["Semgrep no encontro archivos que mirar: codigo SIN analizar"] + notas
    if parcial:
        return res, "PARCIAL: solo corrieron las reglas propias de Semgrep (p/default no disponible, probable falta de red)", \
            [parcial] + notas
    return res, "HALLAZGOS" if res else "OK", notas


def _rel(ruta: str, carpeta: Path) -> str:
    try:
        return Path(os.path.relpath(ruta, carpeta)).as_posix() if os.path.isabs(ruta) else ruta.replace("\\", "/")
    except ValueError:
        return ruta


def _gitleaks(carpeta: Path, tmp: Path) -> tuple[list[dict], str, list[str]]:
    """gitleaks: 0 sin fugas, 1 con fugas (en ambos casos hay informe). Otro codigo o informe ausente/ilegible = ERROR."""
    exe = _exe("gitleaks")
    if not exe:
        return [], "NO INSTALADO", ["NO INSTALADO: gitleaks (claves y contrasenas filtradas). Instalar (con OK del usuario): " + COMO_INSTALAR["gitleaks"]]
    rep = tmp / "gitleaks.json"
    try:
        rep.unlink()
    except OSError:
        pass
    rc, out, err = _correr([exe, "detect", "--no-git", "--redact", "-s", str(carpeta), "-r", str(rep), "-f", "json"])
    if rc not in (0, 1):
        return [], f"ERROR: gitleaks codigo {rc}: {_fin(err or out)}", [f"gitleaks fallo (codigo {rc}): secretos SIN revisar con gitleaks"]
    try:
        datos = json.loads(rep.read_text(encoding="utf-8"))
        if not isinstance(datos, list):
            raise ValueError("el informe no es una lista")
    except (OSError, ValueError) as e:
        return [], f"ERROR: gitleaks codigo {rc} sin informe legible ({type(e).__name__})", ["gitleaks: informe ausente o ilegible, SIN revisar"]
    if rc == 1 and not datos:
        return [], "ERROR: gitleaks devolvio 1 (fugas) pero el informe viene vacio", ["gitleaks: resultado incoherente, SIN revisar"]
    if not datos and re.search(r"scanned ~0 bytes", RE_COLOR.sub("", out + err)):  # 24/12: vacio no es limpio
        return [], "SIN REVISAR: gitleaks termino sin leer nada (0 bytes)", ["gitleaks no leyo ningun archivo: secretos SIN revisar"]
    res = []
    for d in datos:
        archivo = _rel(str(d.get("File", "")), carpeta)
        if set(archivo.split("/")) & R.IGNORAR:
            continue
        regla = str(d.get("RuleID", ""))
        servicio = "private-key" in regla and _tiene_servicio(carpeta, archivo)
        res.append({"herramienta": "gitleaks", "sev": "CRITICA" if servicio else "ALTA",
                    "que": f"Secreto expuesto ({regla})", "donde": f"{archivo}:{d.get('StartLine')}", "prueba": "[tapado]",
                    "arreglo": "Quitar del codigo, rotar la clave y cargarla desde el cofre/variables de entorno."})
    return res, "HALLAZGOS" if res else "OK", []


def _tiene_servicio(carpeta: Path, archivo: str) -> bool:
    try:
        t = (carpeta / archivo).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return bool(R.RE_SERVICE_ACCOUNT.search(t) or R.RE_PRIVATE_KEY.search(t))


def _manifiestos_sin_mirar(carpeta: Path) -> list[str]:
    """package.json, composer.json y pyproject.toml que declaran dependencias (los que OSV necesita con su archivo de versiones)."""
    res = []
    for raiz, dirs, nombres in os.walk(carpeta):
        dirs[:] = [d for d in dirs if d not in R.IGNORAR and d not in (".director", "vendor", "node_modules")]
        for n in {"package.json", "composer.json", "pyproject.toml"} & set(nombres):
            f = Path(raiz) / n
            try:
                t = f.read_text(encoding="utf-8", errors="replace")
                if n == "pyproject.toml":
                    d = tomllib.loads(t)
                    tiene = (d.get("project") or {}).get("dependencies") or set((d.get("tool") or {}).get("poetry", {}).get("dependencies") or {}) - {"python"}
                else:
                    d = json.loads(t)
                    tiene = [x for k in ("dependencies", "devDependencies", "require") for x in (d.get(k) or {}) if x != "php" and not x.startswith("ext-")]
            except (OSError, ValueError, AttributeError, TypeError):
                tiene = True  # no se entiende: que lo mire alguien, no darlo por limpio
            if tiene:
                res.append(_rel(str(f), carpeta))
    return sorted(res)


def _osv(carpeta: Path) -> tuple[list[dict], str, list[str]]:
    """OSV-Scanner: 0 sin vulnerabilidades, 1 con vulnerabilidades, 128 sin paquetes que revisar. Otro codigo = ERROR."""
    exe = _exe("osv-scanner")
    if not exe:
        return [], "NO INSTALADO", ["NO INSTALADO: OSV-Scanner (dependencias con vulnerabilidades conocidas; necesita internet). Instalar (con OK del usuario): " + COMO_INSTALAR["osv-scanner"]]
    rc, out, err = _correr([exe, "scan", "source", "-r", "--format", "json", str(carpeta)])
    if rc == 128:
        sueltos = _manifiestos_sin_mirar(carpeta)
        if sueltos:  # 24/12: declara dependencias, pero sin archivo de versiones OSV no mira ninguna
            return [], f"SIN REVISAR: OSV no miro nada y hay dependencias en {', '.join(sueltos[:3])}", [
                f"Dependencias SIN revisar con OSV: falta el archivo de versiones fijadas de {', '.join(sueltos[:5])}"]
        return [], "OK (sin dependencias)", []
    if rc not in (0, 1):
        return [], f"ERROR: osv-scanner codigo {rc}: {_fin(err or out)}", [f"OSV-Scanner fallo (codigo {rc}): dependencias SIN revisar con OSV"]
    try:
        datos = json.loads(out)
        if not isinstance(datos, dict):
            raise ValueError("no es un objeto JSON")
    except ValueError as e:
        return [], f"ERROR: osv-scanner codigo {rc} con JSON invalido ({e})", ["OSV-Scanner: salida ilegible, dependencias SIN revisar"]
    res, vistos, saltados = [], set(), 0
    for r in datos.get("results", []):
        if ".director" in _rel(str(r.get("source", {}).get("path", "")), carpeta).split("/"):
            saltados += 1  # copias de trabajo del director, no codigo del proyecto
            continue
        for pk in r.get("packages", []):
            nombre = str((pk.get("package") or {}).get("name", "")).lower()
            for v in pk.get("vulnerabilities", []):
                ids = {x for x in [v.get("id"), *(v.get("aliases") or [])] if x}
                if any((nombre, i) in vistos for i in ids):
                    continue  # mismo paquete y mismo problema (o un alias CVE compartido)
                vistos.update((nombre, i) for i in ids)
                res.append({"herramienta": "osv-scanner", "sev": "ALTA",
                            "que": f"{pk['package'].get('name')} {pk['package'].get('version')}: {v.get('id')} "
                                   f"{(v.get('summary') or '')[:100]}",
                            "donde": _rel(str(r.get("source", {}).get("path", "")), carpeta), "prueba": v.get("id", ""),
                            "arreglo": "Actualizar la dependencia a una version corregida."})
    if rc == 1 and not res and not saltados:
        return [], "ERROR: osv-scanner devolvio 1 (vulnerabilidades) pero el JSON no trae ninguna", ["OSV-Scanner: resultado incoherente"]
    return res, "HALLAZGOS" if res else "OK", []


def _composer(carpeta: Path) -> tuple[list[dict], str, list[str]]:
    """composer audit --locked --no-dev (17/12, parte PHP). Sin composer.lock: SIN REVISAR si composer.json pide paquetes.
    Sin Composer instalado => PARCIAL, nunca OK. Codigos: 0 limpio, 1 vulnerabilidades (+2 abandonados, +3 ambos)."""
    if not (carpeta / "composer.lock").is_file():
        if "composer.json" in _manifiestos_sin_mirar(carpeta):  # 24/12: vacio no es limpio
            return [], "SIN REVISAR: composer.json declara dependencias y falta composer.lock", ["Dependencias PHP SIN revisar: falta composer.lock"]
        return [], "OK (sin composer.lock)", []
    exe = _exe("composer")
    if not exe:
        return [], "PARCIAL: composer no instalado, dependencias PHP SIN revisar", [
            "PARCIAL: dependencias PHP sin revisar (composer no esta instalado; composer audit --locked --no-dev necesita internet)."]
    rc, out, err = _correr([exe, "audit", "--locked", "--no-dev", "--format=json", "--no-interaction"], cwd=carpeta, timeout=300)
    if rc == -1 or rc >= 4:
        return [], f"ERROR: composer audit codigo {rc}: {_fin(err or out)}", [f"composer audit fallo (codigo {rc}): dependencias PHP SIN revisar"]
    try:
        datos = json.loads(out)
        if not isinstance(datos, dict):
            raise ValueError("no es un objeto JSON")
    except ValueError as e:
        return [], f"ERROR: composer audit codigo {rc} con JSON invalido ({e})", ["composer audit: salida ilegible, dependencias PHP SIN revisar"]
    res = []
    adv = datos.get("advisories") or {}
    for paquete, lista in (adv.items() if isinstance(adv, dict) else []):
        for a in lista if isinstance(lista, list) else []:
            ident = a.get("cve") or a.get("advisoryId") or ""
            sev = {"critical": "CRITICA", "high": "ALTA", "medium": "MEDIA", "low": "BAJA"}.get(str(a.get("severity", "")).lower(), "ALTA")
            res.append({"herramienta": "composer-audit", "sev": sev,
                        "que": f"{paquete}: {ident} {str(a.get('title', ''))[:100]} (afecta a {str(a.get('affectedVersions', ''))[:60]})",
                        "donde": "composer.lock", "prueba": str(ident),
                        "arreglo": "Actualizar el paquete a una version corregida (composer update vendor/paquete)."})
    if rc in (1, 3) and not res:
        return [], "ERROR: composer audit devolvio vulnerabilidades pero el JSON no trae ninguna", ["composer audit: resultado incoherente"]
    return res, "HALLAZGOS" if res else "OK", []


def _contexto(donde: str, carpeta: Path, radio: int = 3) -> str:
    ruta, _, linea = donde.rpartition(":")
    try:
        n = int(linea)
        p = Path(ruta) if Path(ruta).is_absolute() else carpeta / ruta
        lineas = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except (ValueError, OSError):
        return ""
    ini, fin = max(0, n - 1 - radio), min(len(lineas), n + radio)
    return "\n".join(f"{i + 1:>5}{'>' if i + 1 == n else ' '} {R.ocultar(lineas[i])[:160]}" for i in range(ini, fin))


# 02/12: NIVELES de auditoria + plantilla VERIFICACION.md que obliga a rellenar todo.
# 10/12: escala 0-10 (6-8 caja blanca/fuzzing/infra en local; 9-10 solo contra una COPIA de STAGING con permiso escrito).
# Cada punto de los niveles 6-10 pide EVIDENCIA ("peticion -> respuesta" o "archivo:linea") en su propia frase.
NIVEL_MAX = 10
NIVEL_SIN_DECLARAR = 2
NIVEL_STAGING_DESDE = 9
AVISO_SIN_NIVEL = ("Este proyecto no declara nivel. Recomendado: web estatica 2, app con cuentas 3, datos personales/"
                   "pagos/acceso fisico 4 (anadir **Seguridad:** nivel N en AGENTS.md).")
RE_NIVEL_AGENTS = re.compile(r"(?i)seguridad\s*:?\s*\**\s*:?\s*nivel\s*(10|[0-9])\b")


class Nivel(NamedTuple):
    titulo: str
    puntos: list
    nota: str
    herramientas: str
    donde: str  # equipo | local | staging
    resumen: str = ""  # texto de cada nivel para documentos (autorizacion); fuente unica, con tildes


EVID = "evidencia: "
# 04/12 (OK del usuario): puntos de la investigacion ciberataques_2026.md (seccion 6.5, prioridad alta/media/baja).
NIVELES: dict[int, Nivel] = {
    0: Nivel("Tu y tu equipo", ["Cuentas del dueno con passkey (no SMS ni push): GitHub, Google, Supabase, Render, npm/PyPI",
                                "Claves de API con limite de gasto y guardadas en el cofre (no en el repo)",
                                "Navegador del agente separado de las sesiones personales",
                                "Sin tarjetas ni contrasenas guardadas en el navegador",
                                "Extensiones del navegador (trabajo y agente) inventariadas: solo las necesarias"],
             "Se revisa una vez por equipo: basta poner `revisado el <fecha>` o `pendiente`.",
             "revision manual de cuentas y claves", "equipo",
             resumen="Equipo y cuentas: cuentas con doble factor o passkey, claves con límite de gasto, navegador separado para las pruebas. Revisión manual."),
    1: Nivel("Higiene", ["Secretos en el codigo o el historial", "Dependencias con CVE", "Cabeceras de seguridad",
                         "Modo debug apagado", "SRI en los scripts de CDN",
                         "Lockfile con versiones fijas; paquetes nuevos comprobados (existe, mantenedor, antiguedad)",
                         "CI/CD: Actions fijadas por SHA, GITHUB_TOKEN con permisos minimos, instalar con --ignore-scripts"],
             "Lo cubre el escaner; lockfile y CI/CD se revisan a mano en la configuracion.",
             "gitleaks, OSV-Scanner, npm audit, pip-audit, Semgrep", "local",
             resumen="Higiene: secretos en el repositorio, dependencias con fallos conocidos (CVE), cabeceras, modo debug, integridad de recursos, CI/CD."),
    2: Nivel("Fallos clasicos", ["Inyeccion SQL / de comandos", "XSS", "Path traversal", "SSRF", "Redireccion abierta",
                                 "Subida de archivos", "Cookies / JWT", "CORS",
                                 "Errores: sin trazas al cliente y sin fallar en abierto (OWASP A10)",
                                 "Cliente instalable (APK, Electron, Flet, Swing): sin secretos ni autorizacion en el cliente",
                                 "Electron: contextIsolation activado, sin nodeIntegration, sin openExternal con URL del usuario",
                                 "Android: sin debuggable, sin trafico en claro, tokens en Keystore/EncryptedSharedPreferences"],
             "Escaner + verificacion de cada candidato. Cliente instalable: descompilar (jadx, asar) y mirar el trafico con Caido.",
             "Semgrep, reglas propias, jadx, asar, Caido", "local",
             resumen="Fallos clásicos: inyecciones, XSS, path traversal, SSRF, subida de archivos, JWT, CORS, mensajes de error, clientes instalables."),
    3: Nivel("Logica y acceso (usuario malo con cuenta)",
             ["Matriz de acceso: cada ruta, publica o con sesion, y que rol (tabla de abajo)", "IDOR",
              "Mirada desde fuera con la app arrancada en local (`--url http://127.0.0.1:PUERTO`, FUERA.md)",
              "Rutas publicas que CAMBIAN estado", "Condiciones de carrera", "Logica de negocio",
              "Sesiones: caducidad", "Sesiones: revocacion", "Sesiones: cerrar todas", "Sesiones: reautenticacion en acciones sensibles",
              "Sesiones: aviso de nuevo login", "Que puede hacer una cookie robada",
              "Reglas de Firestore probadas con @firebase/rules-unit-testing en el emulador (2 usuarios): leer y escribir lo "
              "de otro DENEGADO, sin `if true` (tabla de candidatos de abajo; " + EVID + "comando + salida del test)",
              "Reglas de Storage probadas con @firebase/rules-unit-testing en el emulador (2 usuarios): leer y subir en la ruta "
              "de otro DENEGADO y tamano/tipo limitados (tabla de candidatos de abajo; " + EVID + "comando + salida del test)",
              "Recuperacion de cuenta: no basta controlar el correo o una llamada; aviso al usuario",
              "Tecnicas T1-T8 y T10-T13 de gemini-owasp-sentinel (filtros, redirecciones, Unicode, cache, WebSocket, subidas, GraphQL, identidad...): "
              "una fila por cada una (" + EVID + "comando + salida, o [NO APLICA: motivo])"],
             "Requiere la app levantada en local (laboratorio en Docker cerrado, Caido, emuladores de Firebase) con 2 usuarios + "
             "admin, o justificar por que no.",
             "Caido, emulador de Firebase, @firebase/rules-unit-testing", "local",
             resumen="Lógica y control de acceso: matriz de permisos, IDOR, sesiones, condiciones de carrera, reglas de base de datos probadas con dos usuarios."),
    4: Nivel("Ataque encadenado (atacante con agente de IA)",
             ["Cadenas de fallos pequenos hasta admin/datos/dinero (IDOR + XSS, SSRF + metadatos, subida + ejecucion...): "
              "una cadena por fila, cada eslabon con archivo:linea",
              "Toma de cuentas", "Robo de sesion probado",
              "RLS de Supabase/Postgres: cada tabla con RLS activada y politicas que filtran por usuario "
              "(" + EVID + "politica archivo:linea o consulta con 2 usuarios: peticion -> respuesta)",
              "Reglas de Firebase encadenadas: lo que una regla permite leer no deja escribir o escalar en otra "
              "(Firestore -> Storage -> Functions; " + EVID + "peticion -> respuesta en el emulador)",
              "Claves de servicio en el cliente: ni service_role, ni cuenta de servicio, ni claves de admin en lo que "
              "llega al navegador/APK (" + EVID + "busqueda en el bundle: comando + salida)",
              "Cadena de suministro",
              "Configuracion del despliegue: variables de entorno", "Configuracion del despliegue: RLS de Supabase",
              "Configuracion del despliegue: URL publica",
              "MCP y skills del proyecto/agente revisados y con version fija",
              "Trifecta letal del agente: que lee de fuera, que datos ve, por donde puede sacarlos (quitar una pata)",
              "Actualizaciones firmadas (APK fuera de Play, escritorio)"],
             "Laboratorio en Docker. Android y Supabase local aun no estan en el laboratorio: esos puntos se revisan "
             "en la configuracion o `[NO HECHO: sin laboratorio]`. La inyeccion de prompt se anade segun el codigo (ver abajo).",
             "Caido, scripts propios, emuladores, psql local", "local",
             resumen="Ataque encadenado: combinar fallos, reglas de acceso a datos encadenadas, claves expuestas en el cliente, cadena de suministro, riesgos de agentes de IA."),
    5: Nivel("Destruccion y recuperacion",
             ["Tumbar la app con peticiones caras (subidas grandes, regex lentas, PDF, memoria, saldo de API)",
              "Peor caso si roban la clave mas poderosa (service_role, admin)",
              "Simulacro: borrar la base del laboratorio y restaurar la copia midiendo el tiempo",
              "Plan de respuesta: revocar todas las sesiones y claves en menos de 1 hora"],
             "Solo laboratorio con limites de recursos; NUNCA produccion.",
             "scripts de carga con limites, copias de seguridad del laboratorio", "local",
             resumen="Destrucción y recuperación: carga con tope para ver dónde cae la aplicación, simulacro de borrado y restauración, plan de respuesta."),
    6: Nivel("Caja blanca: revision de codigo y modelo de amenazas",
             ["Semgrep sobre TODO el codigo (p/default + reglas propias): cada hallazgo triado como CONFIRMADO/DESCARTADO "
              "(" + EVID + "id del hallazgo + archivo:linea)",
              "Bandit sobre el codigo Python (`bandit -r . -f json`): cada hallazgo medio/alto triado "
              "(" + EVID + "comando + salida, o [NO APLICA: sin Python])",
              "Modelo de amenazas STRIDE en Threat Dragon: activos, fronteras de confianza y las 6 categorias "
              "(Suplantacion, Manipulacion, Repudio, Revelacion, Denegacion, Elevacion) por cada frontera "
              "(" + EVID + "ruta del modelo .json + amenaza -> mitigacion con archivo:linea)",
              "ASVS 5.0 nivel 2: V1 inyeccion y escapado, V2 validacion y logica, V4 API, V6 autenticacion, V7 sesiones, "
              "V8 autorizacion, V13 configuracion, V14 datos, una fila "
              "por requisito aplicable (" + EVID + "archivo:linea que lo cumple o [NO APLICA: motivo])",
              "Flujos criticos leidos de extremo a extremo (login, pago, subida, admin): del dato de entrada al sumidero "
              "(" + EVID + "archivo:linea -> archivo:linea)"],
             "Revision de codigo con el codigo delante: nada de adivinar. Cada amenaza del modelo acaba en una mitigacion "
             "con archivo:linea o en un hallazgo.",
             "Semgrep, Bandit, Threat Dragon", "local",
             resumen="Caja blanca: análisis estático de todo el código, modelo de amenazas (STRIDE), verificación ASVS nivel 2, flujos críticos de extremo a extremo."),
    7: Nivel("Fuzzing y abuso de API (contrato OpenAPI)",
             ["Schemathesis contra el OpenAPI de la app en local: sin 500 ni respuestas fuera de contrato "
              "(" + EVID + "comando + salida)",
              "Hypothesis: propiedades de las funciones que parsean entradas (fechas, importes, ids): sin excepciones sin "
              "controlar (" + EVID + "archivo del test + salida)",
              "ffuf solo contra la app LOCAL: rutas y parametros ocultos no listados en el contrato "
              "(" + EVID + "comando + peticion -> respuesta de cada hallazgo)",
              "Abuso de la API con 2 usuarios: ids ajenos, campos de mas (mass assignment), metodos no previstos, saltarse pasos "
              "(" + EVID + "peticion -> respuesta)",
              "Limites: tamano de cuerpo, paginacion, limite de peticiones y tiempo maximo "
              "(" + EVID + "peticion -> respuesta con el codigo 413/429)",
              "Si no hay OpenAPI: generarlo desde las rutas de la matriz de acceso (" + EVID + "ruta del openapi generado) o `[NO HECHO: motivo]`"],
             "Todo contra la copia local en Docker, con limites de recursos. Ninguna prueba contra un servidor real.",
             "Schemathesis, Hypothesis, ffuf", "local",
             resumen="Fuzzing y abuso de API: pruebas automáticas contra la especificación de la API, fuzzing solo contra la copia local, abuso con dos usuarios, límites de tamaño y de peticiones."),
    8: Nivel("Infra y nube: configuracion Firebase/GCP, contenedores y CI/CD",
             ["Trivy sobre el repo y las imagenes (`trivy fs .`, `trivy config .`, `trivy image`): sin CRITICAL/HIGH sin "
              "resolver (" + EVID + "comando + salida)",
              "Checkov sobre Dockerfile, docker-compose, Terraform y workflows: fallos triados "
              "(" + EVID + "comando + salida y archivo:linea de cada correccion)",
              "Configuracion de Firebase/GCP en los archivos del repo (firebase.json, reglas, IAM en Terraform): cuentas de "
              "servicio sin roles de propietario, claves de API restringidas, App Check activado "
              "(" + EVID + "archivo:linea; solo la configuracion, sin entrar en consolas reales)",
              "Contenedores: usuario sin privilegios, sin `--privileged`, sin montar docker.sock, imagen fijada por digest "
              "(" + EVID + "archivo:linea)",
              "CI/CD: permisos minimos del token, secretos solo donde hacen falta, sin pull_request_target con codigo ajeno "
              "(" + EVID + "archivo:linea)",
              "Secretos en las imagenes y en las capas de Docker (" + EVID + "comando + salida)"],
             "Solo configuracion y contenedores locales. NO se entra en la consola de produccion ni de staging.",
             "Trivy, Checkov", "local",
             resumen="Infraestructura y nube (solo configuración): contenedores, infraestructura como código, configuración de la nube que esté en el repositorio, CI/CD. No se entra en consolas reales."),
    9: Nivel("Encadenado real contra lo desplegado (COPIA de STAGING)",
             ["Permiso ESCRITO del dueno con alcance (dominios, ventana horaria, tipos de ataque) archivado "
              "(" + EVID + "ruta del documento firmado)",
              "El objetivo es una COPIA de staging: datos ficticios, proyecto Firebase/GCP distinto del de produccion y claves "
              "distintas (" + EVID + "archivo:linea de la configuracion o peticion -> respuesta que lo demuestre)",
              "Alertas de gasto y cuotas configuradas ANTES de empezar (" + EVID + "captura o ruta de la alerta)",
              "Cada cadena del nivel 4 reproducida contra lo desplegado con Caido/ZAP/scripts "
              "(" + EVID + "peticion -> respuesta de cada eslabon)",
              "Terceros (ImageKit, pasarelas, correo) SIMULADOS, no atacados (" + EVID + "archivo:linea del simulador)",
              "Sin denegacion de servicio contra Google/Firebase y rafagas moderadas con tope fijado "
              "(" + EVID + "tope de peticiones/s y comando usado)",
              "La monitorizacion vio el ataque: alertas y registros (" + EVID + "registro o alerta con la hora)",
              "Datos de prueba limpiados al terminar (" + EVID + "comando + salida)"],
             "SOLO staging, con permiso escrito. Normas: nada de DoS contra Google/Firebase, terceros simulados, rafagas "
             "moderadas y alertas de gasto antes de empezar. Nunca produccion.",
             "Caido, ZAP, scripts propios", "staging",
             resumen="Encadenado real contra lo desplegado: repetir las cadenas del nivel 4 contra el sistema desplegado, con terceros simulados y sin denegación de servicio contra proveedores."),
    10: Nivel("Semana roja en STAGING (7-10 dias, un tipo de ataque por dia)",
              ["Plan escrito dia a dia con UN tipo de ataque por dia (identidad, acceso, inyeccion, subida de archivos, API, "
               "logica de negocio, carga...) (" + EVID + "ruta del plan)",
               "Permiso ESCRITO que cubre toda la semana y alertas de gasto antes del dia 1 "
               "(" + EVID + "ruta del documento y de la alerta)",
               "Parada de emergencia definida y probada: quien la ejecuta y como (" + EVID + "comando + salida de la prueba)",
               "Carga con k6 moderada y con tope (sin DoS contra Google/Firebase) (" + EVID + "script k6 + salida del dia)",
               "Tareas programadas con ventana horaria que lanzan el ataque del dia "
               "(" + EVID + "definicion de la tarea archivo:linea o comando)",
               "Registro diario: ataque, hora, peticion -> respuesta, resultado y si salto alguna alerta "
               "(" + EVID + "ruta del registro de cada dia)",
               "Terceros simulados todos los dias (ImageKit...) (" + EVID + "archivo:linea del simulador)",
               "Cierre: restaurar staging, limpiar datos de prueba y revocar lo creado "
               "(" + EVID + "comando + salida)",
               "Resumen para el dueno: lo encontrado por dia, lo arreglado y lo que sigue abierto "
               "(" + EVID + "ruta del resumen)"],
              "SOLO staging, con permiso escrito. Normas: nada de DoS contra Google/Firebase, terceros simulados, rafagas "
              "moderadas y alertas de gasto antes de empezar. Si algo se sale del alcance, parada de emergencia.",
              "k6, tareas programadas, Caido, scripts propios", "staging",
              resumen="Semana roja: entre 7 y 10 días, un tipo de ataque por día, carga con tope, parada de emergencia preparada y cierre con informe."),
}
PUNTO_PROMPT_IA = ("Inyeccion de prompt (hay IA en el codigo: {fuentes}): texto externo que llega al modelo, herramientas que "
                   "puede llamar y datos que puede sacar (" + EVID + "archivo:linea -> archivo:linea, o prueba peticion -> respuesta)")
PUNTO_PROMPT_SIN_IA = ("Inyeccion de prompt: si no hay IA en el codigo, poner [NO APLICA: motivo] (no se ha detectado "
                       "openai/anthropic/gemini/openrouter/groq en el codigo)")
DONDE_TXT = {"equipo": "equipo y cuentas (sin ejecutar nada)", "local": "SOLO en Docker/local",
             "staging": "SOLO en una COPIA de STAGING con permiso escrito"}
IGNORAR = R.IGNORAR


def nivel_del_proyecto(carpeta: Path) -> int | None:
    """Nivel declarado en AGENTS.md (`**Seguridad:** nivel 4`), insensible a mayusculas y tildes. None si no hay."""
    import unicodedata
    try:
        txt = (carpeta / "AGENTS.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    txt = "".join(c for c in unicodedata.normalize("NFD", txt) if unicodedata.category(c) != "Mn")
    m = RE_NIVEL_AGENTS.search(txt)
    return int(m.group(1)) if m else None


def detectar_rutas(carpeta: Path, tope: int = 200) -> tuple[list[tuple[str, str, str]], bool]:
    """(metodo, ruta, archivo:linea): Express/Flask/FastAPI, Next (app/**/route y pages/api) y Firebase functions. Tope 200."""
    return R.detectar_rutas(carpeta, tope)


def _tabla_candidatos(unicos: list[dict]) -> list[str]:
    L = ["### Candidatos del PAQUETE.md", "", "| id | gravedad | titulo | estado |", "|---|---|---|---|"]
    L += [f"| {c['id']} | {c['sev']} | {c['que'][:70].replace('|', '/')} | {MARCA} |" for c in unicos]
    if not unicos:
        L.append(f"| (ninguno) | - | el escaner no saco candidatos | {MARCA} |")
    L.append("")
    return L


def _reglas_firebase(unicos: list[dict]) -> list[dict]:
    """Candidatos de las reglas de Firestore y Storage (los de analizar_firebase_rules), para la tabla del nivel 3."""
    return [c for c in unicos if c.get("herramienta") == "reglas_propias"
            and c["donde"].rpartition(":")[0].rsplit("/", 1)[-1].lower() in ("firestore.rules", "storage.rules")]


def _tabla_firebase(unicos: list[dict]) -> list[str]:
    """Tabla del nivel 3. El id va en la ULTIMA columna (no en la primera): RE_FILA solo lee la tabla del PAQUETE, asi que
    estas filas no pisan el estado de ese mismo candidato; los [PENDIENTE] de aqui si cuentan para la puerta."""
    fb = _reglas_firebase(unicos)
    L = ["### Candidatos de reglas de Firestore y Storage", "",
         "Prueba cada uno con `@firebase/rules-unit-testing` en el emulador (usuario A contra datos del usuario B). "
         "Evidencia: comando + salida del test, o archivo:linea de la regla corregida.", "",
         "| archivo:linea | almacen | gravedad | problema | candidato | estado |", "|---|---|---|---|---|---|"]
    for c in fb:
        alm = "Storage" if c["donde"].rpartition(":")[0].lower().endswith("storage.rules") else "Firestore"
        L.append(f"| `{c['donde']}` | {alm} | {c['sev']} | {c['que'][:70].replace('|', '/')} | {c['id']} | {MARCA} |")
    if not fb:
        L.append(f"| (ninguno) | - | - | el analizador no saco candidatos en firestore.rules ni storage.rules | - | {MARCA} |")
    L.append("")
    return L


def _punto_prompt(archivos: list[tuple[str, str, str]] | None) -> str:
    fuentes = R.detectar_uso_ia(archivos) if archivos else []
    return PUNTO_PROMPT_IA.format(fuentes=", ".join(fuentes)) if fuentes else PUNTO_PROMPT_SIN_IA


def _fichas_verificacion(unicos: list[dict]) -> list[str]:
    """Una ficha por cada CRITICA/ALTA: obliga a decir como se explotaria y a intentar desmontarlo antes de decidir."""
    graves = [c for c in unicos if c.get("sev") in ("CRITICA", "ALTA")]
    if not graves:
        return []
    L = ["## Fichas de verificacion (CRITICA/ALTA)", "",
         "> Escenario: quien ataca, desde donde y que consigue. Confianza: alta, media o baja (cuanto te fias de la "
         "conclusion). Refutacion: intenta demostrar que es falsa alarma y escribe la prueba (`archivo:linea`, "
         "`peticion -> respuesta` o `salida: ...`), salga como salga.", ""]
    for c in graves:
        L += [f"### Ficha {c['id']} · {c['sev']} · {c['que'][:70]}" + (f" · {c['cwe']}" if c.get("cwe") else ""),
              f"`{c['donde']}`", "",
              f"- Escenario (quien ataca, desde donde y que consigue): {MARCA}",
              f"- Confianza (alta/media/baja): {MARCA}",
              f"- Refutacion (que se probo para desmontarlo y con que prueba): {MARCA}", ""]
    return L


def plantilla_verificacion(carpeta: Path, nivel: int, unicos: list[dict], archivos: list[tuple[str, str, str]] | None = None,
                           permisos: dict | None = None) -> str:
    L = [f"# VERIFICACION · {carpeta.name} · {datetime.now():%Y-%m-%d} · nivel {nivel}", "",
         "> Instrucciones: no borres ninguna seccion. Cada marca PENDIENTE entre corchetes se resuelve sustituyendola "
         "por una de las marcas de abajo. Sin prueba no hay CONFIRMADO ni OK. La lista de puntos detallada esta en "
         "skills/gemini-owasp-sentinel/SKILL.md, por niveles.",
         "> Marcas validas (en su lugar): `[CONFIRMADO]`, `[DESCARTADO: motivo y prueba]`, `[ARREGLADO: prueba]`, "
         "`[NO APLICA: motivo]`, `[OK: prueba]` o `[NO HECHO: motivo]`. Cada candidato CRITICA/ALTA debe acabar en "
         "`[DESCARTADO: motivo y prueba]` o `[ARREGLADO: prueba]` (un `[CONFIRMADO]` sin arreglar bloquea la puerta: "
         "`nova_seguridad.py --puerta <esta carpeta>`).",
         "> EVIDENCIA: cada marca lleva su prueba como `peticion -> respuesta` (la peticion y lo que devolvio) o como "
         "`archivo:linea` (el sitio del codigo o de la configuracion). Una marca sin evidencia no vale.",
         "> FALSOS POSITIVOS: la puerta rechaza un descarte sin motivo y sin prueba escrita (`archivo:linea`, "
         "`peticion -> respuesta` o `salida: ...`).", "",
         f"- Proyecto: {carpeta.name}", f"- Fecha: {datetime.now():%Y-%m-%d %H:%M}", f"- Nivel exigido: {nivel}", ""]
    for n in range(0, nivel + 1):
        niv = NIVELES[n]
        puntos = list(niv.puntos)
        if n == 4:
            puntos.append(_punto_prompt(archivos))
        L += [f"## Nivel {n} · {niv.titulo}", f"_{niv.nota}_", "",
              f"_Herramientas: {niv.herramientas} · Donde: {DONDE_TXT[niv.donde]}_", ""]
        L += [f"- {p}: {MARCA}" for p in puntos]
        L.append("")
        if n == 2:
            L += _tabla_candidatos(unicos)
        if n == 3:
            filas = (permisos or PR.analizar(archivos if archivos is not None else R.leer_proyecto(carpeta), carpeta))["filas"]
            rutas, trunc = filas[:200], len(filas) > 200
            L += ["### Matriz de acceso", "",
                  f"Rutas detectadas automaticamente: {len(rutas)}{' (tope 200: hay mas, completa a mano)' if trunc else ''}. "
                  "Anade a mano las que falten. \"Segun el codigo\" es lo que ha leido la herramienta (detalle en RUTAS.md): "
                  "confirmalo o corrigelo, no lo copies sin mirar.", "",
                  "| metodo | ruta | donde | Segun el codigo | Se comprueba en | Publica | Sesion | Rol |", "|---|---|---|---|---|---|---|---|"]
            L += [f"| {f['met']} | `{PR.celda(f['ruta'])}` | {f['rel']}:{f['n']} | {PR.ETIQUETA[f['acceso']]} | {f['donde'] or '-'} | {MARCA} | {MARCA} | {MARCA} |"
                  for f in rutas]
            if not rutas:
                L.append(f"| ? | (ninguna detectada) | - | - | - | {MARCA} | {MARCA} | {MARCA} |")
            L.append("")
            L += _tabla_firebase(unicos)
    if nivel < 2:  # la puerta necesita la tabla de candidatos aunque el nivel sea 0 o 1
        L += _tabla_candidatos(unicos)
    L += _fichas_verificacion(unicos)
    L += ["## Hallazgos nuevos de la revision manual", "", f"{MARCA}", "",
          "## Que NO se reviso", "", f"{MARCA}", ""]
    return "\n".join(L) + "\n"


# ----------------------------------------------------------------------------------------------------------------------
# INFORME.md: anexo para el cliente (la puerta NO lo mira, solo VERIFICACION.md)
# ----------------------------------------------------------------------------------------------------------------------
INFORME_GRAVEDADES = ("CRITICA", "ALTA", "MEDIA")
RE_N1 = re.compile(r"(?i)secreto|clave|dependenc|cve|vulnerab|npm audit|pip-audit|debug|\bsha\b|action|workflow|"
                   r"cabecera|\bsri\b|gitleaks|osv")
RE_N3 = re.compile(r"(?i)idor|firebase|firestore|storage|\bregla|acceso|sesion|autenticacion")


def nivel_de_candidato(c: dict, nivel: int) -> int:
    """Nivel (1-3) en el que se explica el candidato en el informe: 3 acceso/reglas, 1 higiene, 2 el resto."""
    texto = f"{c.get('que', '')} {c.get('herramienta', '')}"
    n = 3 if RE_N3.search(texto) else 1 if RE_N1.search(texto) else 2
    return min(n, nivel)


def _commit_actual(carpeta: Path) -> str:
    git = _exe("git")
    if not git:
        return "sin git (no se pudo leer el commit)"
    rc, out, _ = _correr([git, "rev-parse", "HEAD"], timeout=20, cwd=carpeta)
    return out.strip() if rc == 0 and out.strip() else "sin commit (la carpeta no es un repositorio git o no tiene commits)"


def plantilla_informe(carpeta: Path, nivel: int, unicos: list[dict], destino: Path | None = None, permisos: dict | None = None,
                      mirada=None) -> str:
    """Texto del INFORME.md. Si se da `destino`, crea ademas evidencias/antes y evidencias/despues dentro."""
    if destino is not None:
        (destino / "evidencias" / "antes").mkdir(parents=True, exist_ok=True)
        (destino / "evidencias" / "despues").mkdir(parents=True, exist_ok=True)
    fichas = [c for c in unicos if c["sev"] in INFORME_GRAVEDADES]
    extra = []
    if permisos and permisos["filas"]:
        malas = sum(1 for f in permisos["filas"] if f["sev"] in INFORME_GRAVEDADES)
        extra += ["## Quién puede entrar en cada ruta", "", f"Se han encontrado {len(permisos['filas'])} rutas (direcciones de la aplicación). {PR.resumen(permisos)}. "
                  f"Hay {malas} que mirar: no comprueban quién entra o no miran de quién es el dato que se pide. La tabla completa está en `RUTAS.md`.", ""]
    if permisos and permisos["no_probado"]:
        extra += ["**NO PROBADO** (sus permisos hay que mirarlos a mano): " + "; ".join(permisos["no_probado"]) + ".", ""]
    if mirada:
        extra += ["## Lo que se ve desde fuera", "", f"Con la aplicación arrancada en local se ha mirado como la vería un visitante sin cuenta: {len(mirada.hallazgos)} "
                  f"cosas que mirar en {mirada.c.hechas} peticiones de solo lectura. El detalle, y lo que no se ha podido probar, está en `FUERA.md`.", ""]
    L = [f"# Informe de seguridad · {carpeta.name}", "",
         f"- **Proyecto:** {carpeta.name}", f"- **Fecha:** {datetime.now():%Y-%m-%d}", f"- **Nivel de auditoria:** {nivel}",
         f"- **Commit revisado:** {_commit_actual(carpeta)}", "",
         "Este documento es el anexo de la auditoría. Cada fallo lleva su ficha: qué pasa, qué gravedad tiene, dónde está "
         "en el código, cómo se arregla y dos pruebas, la de ANTES de arreglarlo y la de DESPUÉS. Las pruebas se guardan en "
         "`evidencias/antes/` y `evidencias/despues/` con el identificador del fallo como nombre. Mientras una prueba diga "
         f"`{MARCA}`, ese punto aún no está demostrado.", "", *extra]
    for n in range(0, nivel + 1):
        niv = NIVELES[n]
        L += [f"## Nivel {n} · {niv.titulo}", "", f"_{niv.nota}_", ""]
        if n == 0:
            L += ["Este nivel no genera fichas: son las cuentas y claves del equipo (ver VERIFICACION.md).", ""]
            continue
        del_nivel = [c for c in fichas if nivel_de_candidato(c, nivel) == n]
        if n > 3:
            L += ["Este nivel se revisa a mano con las listas de VERIFICACION.md; los fallos que salgan se añaden aquí con la "
                  "misma ficha (Fallo, Gravedad, Dónde, Arreglo, Antes, Después).", ""]
            continue
        if not del_nivel:
            L += ["El escáner no ha sacado fallos de gravedad media o superior en este nivel. Lo que se revise a mano se "
                  "añade aquí con la misma ficha.", ""]
        for c in del_nivel:
            cid = c["id"]
            L += [f"### {cid} · {c['que'][:90]}", "",
                  f"- **Fallo:** {c['que']}", f"- **Gravedad:** {c['sev']}", f"- **Dónde:** `{c['donde']}`",
                  *([f"- **CWE:** {c['cwe']}"] if c.get("cwe") else []),
                  f"- **Arreglo:** {c.get('arreglo') or MARCA}",
                  f"- **Antes:** `evidencias/antes/{cid}.*` {MARCA}",
                  f"- **Después:** `evidencias/despues/{cid}.*` {MARCA}",
                  f"- **Estado:** {MARCA}", ""]
    L += ["## Qué cambiar antes de publicar", ""]
    if fichas:
        L += ["Todo lo de esta lista debe quedar ARREGLADO (con su prueba de después) o DESCARTADO con motivo antes de publicar:", ""]
        L += [f"- [ ] {c['id']} ({c['sev']}): {c['que'][:90]} (`{c['donde']}`)" for c in fichas]
    else:
        L.append("El escáner no ha sacado fallos de gravedad media o superior. Queda pendiente lo que salga de la revisión "
                 "manual (VERIFICACION.md).")
    L.append("")
    return "\n".join(L) + "\n"


# ----------------------------------------------------------------------------------------------------------------------
# La puerta
# ----------------------------------------------------------------------------------------------------------------------
RE_FILA = re.compile(r"^\|\s*(C\d{3,})\s*\|(.*)\|\s*$")
RE_RESUELTO = re.compile(r"\[(?:DESCARTADO|ARREGLADO)\s*:\s*[^\]\s][^\]]*\]", re.I)
# Prueba escrita: archivo:linea, "peticion -> respuesta" o "salida:/respuesta:/comando: ...".
RE_ARCHIVO_LINEA = re.compile(r"(?:[\w\[\]()./\\-]*\.[A-Za-z][A-Za-z0-9_]{0,11}|Dockerfile|Makefile):\d+")
RE_SALIDA = re.compile(r"(?i)\S\s*(?:->|→)\s*\S|\b(?:salida|respuesta|comando)\s*:\s*\S")
RE_DESCARTE = re.compile(r"\[\s*DESCARTADO\b", re.I)
RE_FICHA = re.compile(r"(?ms)^### Ficha (C\d{3,})\b[^\n]*\n(.*?)(?=^#|\Z)")
RE_CAMPO = re.compile(r"(?ms)^- (Escenario|Confianza|Refutacion)\b[^:\n]*:(.*?)(?=^- (?:Escenario|Confianza|Refutacion)\b|\Z)")


def tiene_prueba(texto: str) -> bool:
    return bool(RE_ARCHIVO_LINEA.search(texto) or RE_SALIDA.search(texto))


def _letras(texto: str) -> int:
    return sum(ch.isalpha() for ch in texto)


def _marca_completa(lin: str, ini: int) -> str:
    """La marca desde su "[" hasta el "]" que la cierra (admite corchetes dentro, p. ej. app/[id]/route.ts:3)."""
    hondo = 0
    for i in range(ini, len(lin)):
        hondo += {"[": 1, "]": -1}.get(lin[i], 0)
        if not hondo:
            return lin[ini:i + 1]
    return lin[ini:]


def descartes_sin_prueba(txt: str) -> list[str]:
    """Cada [DESCARTADO] del documento (menos las instrucciones ">") sin motivo o sin prueba escrita."""
    malos = []
    for n, lin in enumerate(txt.splitlines(), 1):
        if lin.lstrip().startswith(">"):
            continue
        for m in RE_DESCARTE.finditer(lin):
            marca = _marca_completa(lin, m.start())
            cuerpo = marca[1:-1].partition(":")[2].strip() if marca.endswith("]") else ""
            if not tiene_prueba(cuerpo) or _letras(RE_ARCHIVO_LINEA.sub("", cuerpo)) < 10:
                fila = RE_FILA.match(lin.strip())
                malos.append(f"{fila.group(1) if fila else f'linea {n}'}: descarte sin motivo y prueba ({marca[:60]}); "
                             "hace falta [DESCARTADO: motivo + archivo:linea o salida]")
    return malos


def fallos_ficha(bloque: str | None) -> list[str]:
    """Lo que le falta a una ficha CRITICA/ALTA. [] si esta completa."""
    if bloque is None:
        return ["sin ficha de verificacion"]
    campos = {m.group(1): m.group(2).strip() for m in RE_CAMPO.finditer(bloque)}
    faltan = []
    escenario = campos.get("Escenario", "")
    if MARCA in escenario or escenario.startswith("[NO ") or _letras(escenario) < 20:
        faltan.append("escenario concreto (quien ataca, desde donde, que consigue)")
    if not re.match(r"(?i)[`*]*(alta|media|baja)\b(?!\s*/)", campos.get("Confianza", "")):
        faltan.append("confianza (alta, media o baja)")
    refutacion = campos.get("Refutacion", "")
    if MARCA in refutacion or not tiene_prueba(refutacion) or _letras(RE_ARCHIVO_LINEA.sub("", refutacion)) < 10:
        faltan.append("intento de refutacion con prueba (archivo:linea o salida)")
    return faltan


ESCANERES_ESPERADOS = ("nova_auditoria", "npm-audit", "pip-audit", "reglas_propias", "semgrep", "osv-scanner", "gitleaks")
PREFIJOS_ESTADO = ("OK", "HALLAZGOS", "ERROR", "NO INSTALADO", "SIN REVISAR", "PARCIAL")
SHIM_NODE = Path(__file__).resolve().parent / "shim_node_win.cjs"
VALIDADOR_FINDINGS = "validate-findings.cjs"


def _escaneres_con_error(est: dict) -> list[str]:
    datos = est.get("escaneres", est) if isinstance(est, dict) else {}
    return [f"{k}: {v}" for k, v in datos.items() if str(v).strip().upper().startswith("ERROR")]


def _escaneres_sin_estado_valido(est: dict) -> list[str]:
    """Escaneres que nunca se ejecutaron (falta su clave) o con un estado que no es de los conocidos: no cuentan como limpios."""
    datos = est.get("escaneres") if isinstance(est, dict) else None
    if not isinstance(datos, dict):
        return ["estado.json no trae la seccion 'escaneres'"]
    out = [f"{k}: no se ejecuto (sin estado en estado.json)" for k in ESCANERES_ESPERADOS if k not in datos]
    out += [f"{k}: estado desconocido '{str(v)[:40]}'" for k, v in datos.items()
            if not str(v).strip().startswith(PREFIJOS_ESTADO)]
    return out


def _node() -> str | None:
    exe = shutil.which("node")
    if exe:
        return exe
    for d in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if d and (Path(d) / "nodejs" / "node.exe").is_file():
            return str(Path(d) / "nodejs" / "node.exe")
    return None


def validar_findings(destino: Path) -> tuple[str, str]:
    """('NO_HAY'|'OK'|'INVALIDO'|'ERROR_HERRAMIENTA', motivo) para destino/findings.json con validate-findings.cjs."""
    f = destino / "findings.json"
    if not f.is_file():
        return "NO_HAY", ""
    validador = SKILL_CF / VALIDADOR_FINDINGS
    node = _node()
    if not node:
        return "ERROR_HERRAMIENTA", "findings.json presente pero node no esta instalado: no se puede validar (no es limpio)"
    if not validador.is_file() or not SHIM_NODE.is_file():
        return "ERROR_HERRAMIENTA", f"falta {validador if not validador.is_file() else SHIM_NODE}: no se puede validar findings.json"
    rc, out, err = _correr([node, "-r", str(SHIM_NODE), str(validador), str(f)], timeout=120, cwd=destino)
    if rc == -1:
        return "ERROR_HERRAMIENTA", f"no se pudo ejecutar node para validar findings.json: {_fin(err)}"
    if rc != 0:
        return "INVALIDO", f"findings.json no pasa validate-findings.cjs (codigo {rc}): {_fin(err or out, 220)}"
    return "OK", _fin(out, 80)


def _filas_verificacion(txt: str) -> dict[str, str]:
    filas: dict[str, str] = {}
    for lin in txt.splitlines():
        m = RE_FILA.match(lin.strip())
        if m:
            campos = m.group(2).split("|")
            filas[m.group(1)] = "|".join(campos[2:]).strip() if len(campos) >= 3 else ""
    return filas


def puerta(destino: Path) -> int:
    """rc 0 solo si no hay [PENDIENTE], cada CRITICA/ALTA (TODAS, no solo las del PAQUETE) esta DESCARTADO/ARREGLADO, ningun
    escaner quedo en ERROR o sin ejecutar y findings.json (si existe) es valido. rc 1 bloqueada, 3 error de herramienta."""
    if not destino.is_dir():
        print(f"[PUERTA] No existe la carpeta de salida {destino}")
        return 2
    bloqueos: list[str] = []
    errores_herramienta: list[str] = []
    avisos: list[str] = []
    try:
        txt = (destino / "VERIFICACION.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        txt = ""
        bloqueos.append("falta VERIFICACION.md")
    pend = txt.count(MARCA)
    if pend:
        bloqueos.append(f"VERIFICACION.md tiene {pend} {MARCA} sin resolver")
    filas = _filas_verificacion(txt)
    bloqueos += descartes_sin_prueba(txt)
    fichas = {m.group(1): m.group(2) for m in RE_FICHA.finditer(txt)}
    try:
        cands = json.loads((destino / "candidatos.json").read_text(encoding="utf-8"))
        if not isinstance(cands, list):
            raise ValueError("no es una lista")
    except (OSError, ValueError) as e:
        cands = []
        bloqueos.append(f"candidatos.json ausente o ilegible ({type(e).__name__})")
    for c in cands:
        if c.get("sev") not in ("CRITICA", "ALTA"):
            continue
        cid, etiqueta = c.get("id", "?"), f"{c.get('id', '?')} [{c.get('sev')}] {str(c.get('que', ''))[:60]}"
        estado = filas.get(cid)
        if c.get("ficha") and (faltan := fallos_ficha(fichas.get(cid))):
            bloqueos.append(f"{etiqueta}: ficha incompleta, falta {'; '.join(faltan)}")
        if estado is None:
            bloqueos.append(f"{etiqueta}: no aparece en la tabla de VERIFICACION.md")
        elif RE_RESUELTO.search(estado):
            continue
        elif "[CONFIRMADO" in estado.upper():
            bloqueos.append(f"{etiqueta}: CONFIRMADO sin arreglar (hace falta [ARREGLADO: prueba])")
        elif MARCA not in estado:
            bloqueos.append(f"{etiqueta}: estado '{estado[:40]}' no vale; hace falta [DESCARTADO: motivo] o [ARREGLADO: prueba]")
    try:
        est = json.loads((destino / "estado.json").read_text(encoding="utf-8"))
        if not isinstance(est, dict):
            raise ValueError("no es un objeto")
    except (OSError, ValueError) as e:
        est = {}
        errores_herramienta.append(f"estado.json ausente o ilegible ({type(e).__name__}): no se sabe si los escaneres funcionaron")
    for x in _escaneres_con_error(est):
        errores_herramienta.append(f"escaner en ERROR, el resultado no es limpio: {x}")
    if est:
        for x in _escaneres_sin_estado_valido(est):
            errores_herramienta.append(f"escaner sin ejecutar o sin estado valido, el resultado no es limpio: {x}")
    for k, v in (est.get("escaneres", est) if isinstance(est, dict) else {}).items():
        if str(v).startswith(("NO INSTALADO", "SIN REVISAR", "PARCIAL")):
            avisos.append(f"{k}: {v} (no bloquea, pero esa parte NO esta revisada)")
    veredicto, motivo = validar_findings(destino)
    if veredicto == "INVALIDO":
        bloqueos.append(motivo)
    elif veredicto == "ERROR_HERRAMIENTA":
        errores_herramienta.append(motivo)
    elif veredicto == "OK":
        avisos.append(f"findings.json valido ({motivo}); por si solo no abre ni cierra la puerta")
    for a in avisos:
        print(f"[PUERTA] AVISO {a}")
    for b in errores_herramienta + bloqueos:
        print(f"[PUERTA] BLOQUEADA: {b}")
    if errores_herramienta:
        print(f"[PUERTA] rc 3: {len(errores_herramienta)} error(es) de herramienta y {len(bloqueos)} bloqueo(s): NO es limpio, NO se puede publicar")
        return 3
    if bloqueos:
        print(f"[PUERTA] {len(bloqueos)} bloqueo(s): NO se puede publicar")
        return 1
    print("[PUERTA] ABIERTA: sin pendientes, CRITICA/ALTA resueltas, ningun escaner en ERROR ni sin ejecutar y findings.json valido o ausente")
    return 0


# ----------------------------------------------------------------------------------------------------------------------
# Regla cero: sin codigo fuente local no se audita (niveles 9-10: ademas, requisitos de staging)
# ----------------------------------------------------------------------------------------------------------------------
EXT_CODIGO = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".php", ".java", ".kt", ".vue", ".svelte", ".go", ".rs",
              ".rb", ".cs", ".dart", ".swift", ".html", ".css", ".scss"}
RC_REGLA_CERO = 4
# Ruta FIJA (sin variable de entorno ni NOVA_HOME): nadie puede colar un nova_alcance falso que apruebe staging.
ALCANCE_PY = Path.home() / ".gemini" / "nova_core" / "nova_alcance.py"


def _raiz_git(carpeta: Path) -> Path | None:
    """Carpeta (la dada o un padre) que tiene .git. None si no hay."""
    for d in (carpeta, *carpeta.parents):
        if (d / ".git").exists():
            return d
    return None


def tiene_codigo_fuente_respaldo(carpeta: Path) -> tuple[bool, str]:
    """Respaldo minimo si nova_alcance no se puede importar: raiz con .git (subiendo) + al menos un archivo de codigo."""
    raiz = _raiz_git(carpeta)
    if raiz is None:
        return False, f"{carpeta} no esta dentro de un repositorio git (no hay .git subiendo desde la carpeta)"
    for dirpath, dirs, files in os.walk(carpeta):
        dirs[:] = [d for d in dirs if d not in IGNORAR]
        if any(Path(f).suffix.lower() in EXT_CODIGO for f in files):
            return True, f"codigo fuente en {carpeta} (raiz git: {raiz}) [respaldo local]"
    return False, f"{carpeta} no tiene ningun archivo de codigo (solo binarios, builds o documentos)"


def _cargar_alcance() -> tuple[object | None, str]:
    """(modulo nova_alcance, '') o (None, motivo). Ruta FIJA (ALCANCE_PY), sin variables de entorno ni NOVA_HOME."""
    ruta = ALCANCE_PY
    if not ruta.is_file():
        return None, f"no existe {ruta}"
    try:
        spec = importlib.util.spec_from_file_location("nova_alcance_cargado", ruta)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod, ""
    except Exception as e:
        return None, f"no se pudo importar {ruta} ({type(e).__name__}: {str(e)[:120]})"


def regla_cero(carpeta: Path, nivel: int) -> tuple[bool, list[str]]:
    """(ok, mensajes). Sin red. Niveles 9-10 fallan CERRADOS si nova_alcance no se puede usar."""
    mod, motivo_imp = _cargar_alcance()
    staging = nivel >= NIVEL_STAGING_DESDE
    ok, motivo = False, ""
    usar_real = mod is not None and callable(getattr(mod, "tiene_codigo_fuente", None))
    if usar_real:
        try:
            ok, motivo = mod.tiene_codigo_fuente(carpeta)
        except Exception as e:
            usar_real, motivo_imp = False, f"tiene_codigo_fuente fallo ({type(e).__name__}: {str(e)[:120]})"
    if not usar_real:
        motivo_imp = motivo_imp or "nova_alcance no tiene tiene_codigo_fuente"
        ok, motivo = tiene_codigo_fuente_respaldo(carpeta)
        motivo = f"{motivo} (nova_alcance no disponible: {motivo_imp})"
    if not ok:
        return False, [f"REGLA CERO: sin codigo fuente local no se audita. {motivo}",
                       "Descarga o copia el codigo del proyecto en esta maquina (con su .git) y repite."]
    if staging:
        if mod is None or not callable(getattr(mod, "requisitos_staging", None)):
            return False, [f"REGLA CERO (nivel {nivel}, staging): no se puede comprobar el permiso escrito ni la copia de staging "
                           f"({motivo_imp or 'nova_alcance no tiene requisitos_staging'}). Se falla cerrado."]
        raiz = _raiz_git(carpeta)
        if raiz is None:
            return False, [f"REGLA CERO (nivel {nivel}, staging): {carpeta} no esta dentro de un repositorio git (no hay raiz con .git)."]
        try:
            cumple, faltan = mod.requisitos_staging(raiz)
        except Exception as e:
            return False, [f"REGLA CERO (nivel {nivel}, staging): requisitos_staging fallo ({type(e).__name__}: {str(e)[:120]}). Se falla cerrado."]
        if not cumple:
            return False, [f"REGLA CERO (nivel {nivel}, staging): faltan requisitos para atacar una copia de staging:",
                           *[f"  - {x}" for x in (faltan or ["(el modulo no dice cuales)"])]]
    return True, [f"[SEGURIDAD] regla cero superada: {motivo}"]


# ----------------------------------------------------------------------------------------------------------------------
# Escaneo
# ----------------------------------------------------------------------------------------------------------------------
def _mirar_fuera(url: str | None, permisos: dict, nivel: int, estados: dict, no_revisado: list[str]):
    """La Mirada, o None. Sin --url solo se recuerda desde el nivel 3 y si hay rutas (no bloquea); pedirla y que falle si es ERROR."""
    if not url:
        if nivel >= 3 and permisos["filas"]:
            estados["mirar_fuera"] = "SIN REVISAR: falta arrancar la app en local y pasar --url"
            no_revisado.append("La app vista desde fuera: arrancarla en local y repetir con --url http://127.0.0.1:PUERTO")
        return None
    try:
        m = MF.mirar(url, permisos)
    except ConnectionError:
        estados["mirar_fuera"] = "ERROR: la app no contesta en esa direccion"
        return None
    except Exception as e:
        estados["mirar_fuera"] = f"ERROR: {type(e).__name__}: {str(e)[:120]}"
        return None
    estados["mirar_fuera"] = "ERROR: la app dejo de contestar a mitad" if m.cortada else "HALLAZGOS" if m.hallazgos else "PARCIAL: peticiones sin respuesta, ver FUERA.md" if m.c.perdidas else "OK"
    no_revisado += [f"Desde fuera: {x}" for x in m.no_probado]
    return m


def _permisos_en_vivo(receta: str | None, escrituras: bool, permisos: dict, nivel: int, destino: Path, estados: dict, no_revisado: list[str]) -> list[dict]:
    """Los HUECO entre dos usuarios (permisos_dos_usuarios.py). Sin receta solo se recuerda, desde el nivel 3 y si hay rutas con id."""
    if not receta:
        if nivel >= 3 and PD.rutas_con_id(permisos):
            estados["permisos_dos_usuarios"] = "SIN REVISAR: falta la receta con dos usuarios de prueba (--permisos)"
            no_revisado.append("Permisos entre dos usuarios: sacar la receta con permisos_dos_usuarios.py --plantilla y repetir con --permisos receta.json")
        return []
    try:
        p = PD.probar(PD.leer_receta(receta), escrituras, permisos)
    except ConnectionError:
        estados["permisos_dos_usuarios"] = "ERROR: la app no contesta en esa direccion"
        return []
    except Exception as e:
        estados["permisos_dos_usuarios"] = f"ERROR: {type(e).__name__}: {str(e)[:120]}"
        return []
    (destino / "PERMISOS.md").write_text(PD.informe_md(p), encoding="utf-8")
    estados["permisos_dos_usuarios"] = p.estado
    no_revisado += [f"Permisos entre dos usuarios: {x}" for x in p.no_probado]
    no_revisado += [f"Permisos entre dos usuarios, sin concluir: {f['met']} {f['ruta']} como {f['visitante']}: {f['motivo']}" for f in p.filas if f["resultado"] == PD.NC]
    return p.hallazgos


def _guardar_rutas(destino: Path, carpeta: Path, permisos: dict, mirada, estados: dict, no_revisado: list[str]) -> None:
    faltan = permisos["no_probado"]
    if mirada:
        (destino / "FUERA.md").write_text(MF.informe_md(mirada), encoding="utf-8")
    if not permisos["filas"] and not faltan:
        return
    (destino / "RUTAS.md").write_text(PR.tabla_md(permisos, carpeta.name), encoding="utf-8")
    (destino / "rutas.json").write_text(json.dumps(permisos, ensure_ascii=False, indent=1), encoding="utf-8")
    roto = [x for x in faltan if "fallo al leerlo" in x]
    estados["permisos_rutas"] = (f"ERROR: {'; '.join(roto)}" if roto else f"PARCIAL: NO PROBADO en {len(faltan)} parte(s), ver RUTAS.md" if faltan
                                 else "HALLAZGOS" if any(f["sev"] for f in permisos["filas"]) else "OK")
    no_revisado += [f"Permisos por ruta, NO PROBADO: {x}" for x in faltan]


def main() -> int:
    ap = argparse.ArgumentParser(description="Arnes de auditoria de seguridad de Nova (0 tokens hasta verificar)")
    ap.add_argument("carpeta", nargs="?")
    ap.add_argument("--max", type=int, default=40, help="maximo de candidatos que se pasan al modelo")
    ap.add_argument("--nivel", type=int, choices=range(0, NIVEL_MAX + 1), default=None,
                    help="nivel de auditoria 0-10 (si no, el de AGENTS.md; sin declarar = 2). 9 y 10: solo copia de STAGING")
    ap.add_argument("--puerta", metavar="CARPETA_DE_SALIDA", default=None,
                    help="comprueba la carpeta de salida de un escaneo (rc 0 solo si se puede publicar)")
    ap.add_argument("--url", default=None, help="app arrancada en ESTE equipo (http://127.0.0.1:PUERTO) para mirarla desde fuera")
    ap.add_argument("--permisos", metavar="RECETA", default=None, help="receta json de permisos_dos_usuarios.py: prueba en vivo con dos usuarios de prueba")
    ap.add_argument("--escrituras", action="store_true", help="con --permisos: lanza tambien las que escriben (solo datos creados para la prueba)")
    a = ap.parse_args()
    if a.puerta:
        return puerta(Path(a.puerta).resolve())
    if not a.carpeta:
        ap.error("falta la carpeta del proyecto (o --puerta <carpeta de salida>)")
    carpeta = Path(a.carpeta).resolve()
    if not carpeta.is_dir():
        print(f"[SEGURIDAD] No existe {carpeta}")
        return 2
    if a.url:
        try:
            MF.comprobar_destino(a.url)
        except MF.Candado as e:
            print(f"[SEGURIDAD] --url RECHAZADA: {e}. Un sitio real solo con autorizacion por escrito y decision del usuario.")
            return 2
    declarado = nivel_del_proyecto(carpeta)
    nivel = a.nivel if a.nivel is not None else (declarado if declarado is not None else NIVEL_SIN_DECLARAR)
    aviso_nivel = AVISO_SIN_NIVEL if (a.nivel is None and declarado is None) else ""
    ok_cero, mensajes = regla_cero(carpeta, nivel)  # ANTES de crear nada o escanear
    for m in mensajes:
        print(m if m.startswith("[SEGURIDAD]") else f"[SEGURIDAD] {m}")
    if not ok_cero:
        print(f"[SEGURIDAD] rc {RC_REGLA_CERO}: no se escanea nada")
        return RC_REGLA_CERO
    destino = SALIDA_BASE / f"{carpeta.name}_{datetime.now():%Y%m%d_%H%M}"
    destino.mkdir(parents=True, exist_ok=True)

    candidatos, no_revisado, estados = _auditoria_base(carpeta)
    permisos, mirada = None, None
    try:  # reglas propias (Firebase, RGPD, permisos por ruta, CORS, Actions, clave de servicio)
        archivos_proy = R.leer_proyecto(carpeta)
        permisos = PR.analizar(archivos_proy, carpeta)
        mirada = _mirar_fuera(a.url, permisos, nivel, estados, no_revisado)
        candidatos += mirada.hallazgos if mirada else []
        candidatos += _permisos_en_vivo(a.permisos, a.escrituras, permisos, nivel, destino, estados, no_revisado)
        propios = R.analizar_todo(archivos_proy, permisos)
        _guardar_rutas(destino, carpeta, permisos, mirada, estados, no_revisado)
        candidatos += propios
        estados["reglas_propias"] = "HALLAZGOS" if propios else "OK"
    except Exception as e:
        estados["reglas_propias"] = f"ERROR: {type(e).__name__}: {str(e)[:150]}"
        no_revisado.append("reglas propias (Firebase, RGPD, IDOR, CORS, Actions) fallaron: SIN revisar")
    for nombre, fn in (("semgrep", _semgrep), ("osv-scanner", _osv), ("composer-audit", _composer)):
        r, est, notas = fn(carpeta)
        if nombre == "composer-audit" and est.startswith("OK (sin composer.lock"):
            continue  # proyecto sin PHP: no ensuciar estado.json
        candidatos += r
        estados[nombre] = est
        no_revisado += notas
    r, est, notas = _gitleaks(carpeta, destino)
    candidatos += r
    estados["gitleaks"] = est
    no_revisado += notas
    if estados.get("pip-audit", "").startswith("NO INSTALADO"):
        no_revisado.append("NO INSTALADO: dependencias Python sin revisar (pip-audit no esta instalado).")
    for c in candidatos:  # rutas con / siempre (nova_auditoria las da con \ en Windows)
        c["donde"] = c["donde"].replace("\\", "/")
    try:
        candidatos = R.ajustar_candidatos(candidatos, carpeta)
    except Exception as e:
        estados["reglas_propias"] = f"ERROR: ajuste de gravedad fallo ({type(e).__name__}: {str(e)[:120]})"

    # sin duplicados (mismo sitio y misma idea de dos escaneres) y por gravedad
    vistos, unicos = set(), []
    for c in sorted(candidatos, key=lambda x: ORDEN.get(x["sev"], 5)):
        clave = (c["donde"], c["que"].lower()) if c["herramienta"] == "osv-scanner" or c.get("ruta") else (c["donde"], c["que"][:40].lower())
        if clave not in vistos:
            vistos.add(clave)
            unicos.append(c)
    for i, c in enumerate(unicos, 1):
        c["id"] = f"C{i:03d}"
        if c["sev"] in ("CRITICA", "ALTA"):
            c["ficha"] = 1  # la puerta exige su ficha de verificacion (los escaneres antiguos no la traen)
    (destino / "candidatos.json").write_text(json.dumps(unicos, ensure_ascii=False, indent=1), encoding="utf-8")
    (destino / "estado.json").write_text(json.dumps(
        {"carpeta": str(carpeta), "fecha": datetime.now().isoformat(timespec="seconds"), "escaneres": estados},
        ensure_ascii=False, indent=1), encoding="utf-8")

    # --max recorta SOLO las MEDIA: ninguna CRITICA/ALTA se queda fuera del PAQUETE ni de VERIFICACION/puerta
    altas_ = [c for c in unicos if ORDEN.get(c["sev"], 5) <= 1]
    medias_ = [c for c in unicos if ORDEN.get(c["sev"], 5) == 2]
    a_verificar = altas_ + medias_[: max(0, a.max - len(altas_))]
    resto = len(unicos) - len(a_verificar)
    con_error = [f"{k}: {v}" for k, v in estados.items() if v.startswith("ERROR")]
    L = [f"# Paquete de auditoria · {carpeta.name} · {datetime.now():%Y-%m-%d %H:%M}", "",
         f"Nivel exigido: {nivel}", ""]
    if aviso_nivel:
        L += [f"> AVISO: {aviso_nivel}", ""]
    if declarado is not None and nivel < declarado:
        L += [f"> AVISO: el proyecto declara nivel {declarado} en AGENTS.md y esta auditoria es de nivel {nivel}: "
              "la puerta de publicacion no la dara por buena.", ""]
    if con_error:
        L += [f"> ATENCION: {len(con_error)} escaner(es) en ERROR: este resultado NO es limpio y la puerta no abrira.", ""]
    L += [f"Candidatos: {len(unicos)} · a verificar (media o mas): {len(a_verificar)}"
          + (f" · bajos/sobrantes sin verificar: {resto}" if resto else ""), "",
          "## Escáneres", "", "| escaner | estado |", "|---|---|",
          *[f"| {k} | {v.replace('|', '/')} |" for k, v in estados.items()], "",
          "## Plantilla de verificacion",
          f"- Rellena `VERIFICACION.md` de esta carpeta (nivel 0 a {nivel}): cada {MARCA} se resuelve; ninguno puede quedar.",
          "- Puerta de publicacion: `nova_seguridad.py --puerta <esta carpeta>` (rc 0 solo si todo esta resuelto).",
          "",
          "## Como verificar (Nova)",
          f"- Metodo: `{SKILL_CF / 'SKILL.md'}` (modo orientacion) y su guia del tipo de proyecto.",
          "- Por cada candidato: lee SOLO ese trozo (y lo que necesites seguir), intenta DESMONTARLO: de donde entra el "
          "dato, por donde pasa, donde hace dano. Si no hay camino real, es DESCARTADO. Sin prueba no cuenta.",
          "- Escribe `VERIFICACION.md` en esta carpeta: | id | confirmado/descartado/falta validar | prueba (archivo:linea "
          "-> archivo:linea) | gravedad final | arreglo minimo |.",
          "- Cada CRITICA/ALTA lleva ademas su ficha (escenario, confianza, refutacion con prueba). Un descarte sin motivo "
          "y prueba escrita no pasa la puerta.",
          "- CRITICO o ALTO confirmado, o dudas: segunda opinion de OTRA familia (consulta de ventana a Claude, bolsa "
          "aparte). No pruebes nada contra servidores reales.", ""]
    # 02/12: que herramientas estan instaladas de verdad (pip-audit lo usa nova_auditoria)
    pa = None if SIN_PIP_AUDIT else _exe("pip-audit")
    herramientas = {"semgrep": _exe("semgrep"), "gitleaks": _exe("gitleaks"), "osv-scanner": _exe("osv-scanner"),
                    "pip-audit": pa}
    if (carpeta / "composer.lock").is_file():
        herramientas["composer"] = _exe("composer")
    if not pa and not SIN_PIP_AUDIT:
        mod_pa = importlib.util.find_spec("pip_audit")
        herramientas["pip-audit"] = "python -m pip_audit" if mod_pa else None
    L += ["## Herramientas", *[f"- {k}: {'instalado' if v else 'NO instalado'}" for k, v in herramientas.items()], ""]
    if no_revisado:
        L += ["## Lo que NO se pudo revisar (no cuenta como limpio)", *[f"- {n}" for n in no_revisado], ""]
    L += ["## Candidatos a verificar", ""]
    for c in a_verificar:
        L += [f"### {c['id']} · {c['sev']} · {c['que']}", f"`{c['donde']}` ({c['herramienta']})" + (f" · {c['cwe']}" if c.get("cwe") else "")]
        ctx = _contexto(c["donde"], carpeta)
        if ctx:
            L += ["```", ctx, "```"]
        elif c.get("prueba"):
            L.append(f"Prueba: `{R.ocultar(c['prueba'])[:200]}`")
        if c.get("fuera"):
            L.append(f"Confirmado con la app en marcha: `{c['fuera']}`")
        if c.get("arreglo"):
            L.append(f"Arreglo sugerido: {c['arreglo']}")
        L.append("")
    (destino / "PAQUETE.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    ver = destino / "VERIFICACION.md"
    if permisos is None:
        archivos_proy = None
    if not ver.exists():  # nunca pisar uno existente
        ver.write_text(plantilla_verificacion(carpeta, nivel, unicos, archivos_proy, permisos), encoding="utf-8")
    inf = destino / "INFORME.md"
    if not inf.exists():  # idem; la puerta NO lo mira
        inf.write_text(plantilla_informe(carpeta, nivel, unicos, destino, permisos, mirada), encoding="utf-8")
    else:
        (destino / "evidencias" / "antes").mkdir(parents=True, exist_ok=True)
        (destino / "evidencias" / "despues").mkdir(parents=True, exist_ok=True)
    pendientes = ver.read_text(encoding="utf-8", errors="replace").count(MARCA)
    altos = sum(1 for c in unicos if c["sev"] in ("CRITICA", "ALTA"))
    print(f"[SEGURIDAD] nivel {nivel} · plantilla: {ver} · informe: {inf}")
    print(f"[SEGURIDAD] {len(unicos)} candidatos ({len(a_verificar)} a verificar) · sin revisar: {len(no_revisado)} · "
          f"paquete: {destino / 'PAQUETE.md'}")
    print("[SEGURIDAD] escaneres: " + " · ".join(f"{k}={v.split(':')[0]}" for k, v in estados.items()))
    if con_error:
        print(f"[SEGURIDAD] ERROR en {len(con_error)} escaner(es): " + " | ".join(con_error))
        print("[SEGURIDAD] rc 3: el resultado NO es limpio")
        return 3
    if altos or pendientes:
        print(f"[SEGURIDAD] rc 1: {altos} candidato(s) CRITICA/ALTA sin verificar y {pendientes} {MARCA} en VERIFICACION.md "
              f"(cierra con --puerta {destino})")
        return 1
    return 0


if __name__ == "__main__":
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
